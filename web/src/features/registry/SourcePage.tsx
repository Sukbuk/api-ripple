import {
  Badge,
  BannerDescription,
  BannerTitle,
  Button,
  KpiStrip,
  StatCard,
  Stack,
  Switch,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  Typography,
} from "@adsk/weave-shadcn";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ApiError, api, patchJson } from "@/api/client";
import type { RunRow, SourceOverview } from "@/api/generated/models";
import DismissibleBanner from "@/components/DismissibleBanner";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";
import { useBreadcrumbs } from "@/layout/breadcrumbs";
import DocumentsTab from "@/features/registry/DocumentsTab";
import HealthBadge from "@/features/registry/HealthBadge";
import { RunsTable } from "@/features/registry/RunsPage";
import ScheduleEditor from "@/features/registry/ScheduleEditor";
import {
  type ScheduleDraft,
  type ScheduleJson,
  describeSchedule,
  draftFromSchedule,
  scheduleFromDraft,
  validateDraft,
} from "@/features/registry/scheduleModel";
import { When } from "@/features/registry/time";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useFeatures } from "@/hooks/useFeatures";
import { useJobAction } from "@/jobs/useJobAction";
import { appNotify } from "@/lib/notifyApp";

const TABS = ["overview", "changes", "documents", "graph", "runs", "settings"] as const;
type Tab = (typeof TABS)[number];
const TAB_LABEL: Record<Tab, string> = {
  overview: "Overview",
  changes: "Changes",
  documents: "Documents",
  graph: "Graph",
  runs: "Runs",
  settings: "Settings",
};

function SettingsTab({ data, onSaved }: { data: SourceOverview; onSaved: () => void }) {
  const src = data.source;
  const [draft, setDraft] = useState<ScheduleDraft>(draftFromSchedule(src.schedule as ScheduleJson));
  const [enabled, setEnabled] = useState(src.enabled);
  const initial = draftFromSchedule(src.schedule as ScheduleJson);
  const dirty = JSON.stringify(draft) !== JSON.stringify(initial) || enabled !== src.enabled;

  useEffect(() => {
    setDraft(draftFromSchedule(src.schedule as ScheduleJson));
    setEnabled(src.enabled);
  }, [src.revision, src.schedule, src.enabled]);

  const save = async () => {
    const problem = validateDraft(draft);
    if (problem) {
      appNotify({ variant: "error", title: "Check the schedule", description: problem });
      return;
    }
    try {
      await patchJson(`/api/registry/sources/${src.id}`, {
        revision: src.revision,
        schedule: scheduleFromDraft(draft),
        enabled,
      });
      appNotify({ title: "Saved", description: "Settings updated." });
      onSaved();
    } catch (err) {
      const stale = err instanceof ApiError && err.status === 409;
      appNotify({
        variant: "error",
        title: stale ? "Someone else changed this source" : "Could not save",
        description: stale ? "Reload to see the latest settings." : err instanceof Error ? err.message : "",
      });
    }
  };

  return (
    <Stack gap="md">
      <PageBlock title="Schedule">
        <ScheduleEditor
          draft={draft}
          onChange={setDraft}
          inheritedFrom={data.summary.schedule_origin !== "source" ? data.summary.schedule_origin : undefined}
        />
      </PageBlock>
      <PageBlock title="Status">
        <label className="flex items-center gap-2">
          <Switch checked={enabled} onCheckedChange={(v: boolean) => setEnabled(v)} aria-label="Enabled" />
          <span>{enabled ? "Enabled" : "Disabled: no runs, no schedule"}</span>
        </label>
      </PageBlock>
      <PageBlock title="Limits">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Setting</TableHead>
              <TableHead>Value</TableHead>
              <TableHead>Comes from</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.policy.map((p) => (
              <TableRow key={p.key}>
                <TableCell>{p.key.replaceAll("_", " ")}</TableCell>
                <TableCell>
                  {p.value}
                  {p.clamped ? " (capped by a safety ceiling)" : ""}
                </TableCell>
                <TableCell>{p.origin}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </PageBlock>
      <PageBlock title="Advanced">
        <Typography variant="body">
          Vault folder: <code>{data.source.vault_subfolder}</code> (fixed once created). Adapter:{" "}
          <code>{data.source.adapter}</code> (fixed once created).
        </Typography>
      </PageBlock>
      {dirty ? (
        <div role="region" aria-label="Unsaved changes" className="sticky bottom-0 flex justify-end gap-2 bg-[var(--background)] p-2">
          <Button
            variant="outline"
            onClick={() => {
              setDraft(initial);
              setEnabled(src.enabled);
            }}
          >
            Discard
          </Button>
          <Button variant="solid" onClick={() => void save()}>
            Save
          </Button>
        </div>
      ) : null}
    </Stack>
  );
}

export default function SourcePage() {
  const { domainId = "", sourceId = "", tab } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const syncJob = useJobAction("sync");
  const features = useFeatures();
  const visibleTabs = TABS.filter((t) => t !== "graph" || features.graph);
  const active: Tab = (TABS as readonly string[]).includes(tab ?? "") ? (tab as Tab) : "overview";

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["source-overview", sourceId],
    queryFn: () => api<SourceOverview>(`/api/registry/sources/${sourceId}/overview`),
  });
  const runs = useQuery({
    queryKey: ["source-runs", sourceId],
    queryFn: () => api<RunRow[]>(`/api/registry/runs?source_id=${sourceId}&limit=30`),
    enabled: active === "runs",
  });
  useDocumentTitle(data?.source.display_name ?? "Source");
  useBreadcrumbs([
    { label: "Domains", to: "/domains" },
    { label: data?.domain_name ?? domainId, to: `/d/${domainId}` },
    { label: data?.source.display_name ?? sourceId, to: `/d/${domainId}/s/${sourceId}` },
    { label: TAB_LABEL[active] },
  ]);

  const reload = () => {
    void qc.invalidateQueries({ queryKey: ["source-overview", sourceId] });
    void qc.invalidateQueries({ queryKey: ["domain-overview", domainId] });
  };

  const s = data?.summary;
  return (
    <PageFrame
      title={data?.source.display_name ?? "Source"}
      description={data ? `${data.domain_name} · adapter ${data.source.adapter}` : undefined}
      actions={
        <Button
          variant="solid"
          disabled={syncJob.isStarting || !data?.source.enabled}
          onClick={() => void syncJob.start({ sources: [sourceId], trigger: "manual" })}
        >
          Run sync
        </Button>
      }
    >
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        {data && s ? (
          <>
          {(data.runs[0]?.notices ?? []).length > 0 ? (
            <DismissibleBanner
              variant="warning"
              className="mb-3"
              bannerKey={`source-notices:${sourceId}:${data.runs[0]?.id ?? 0}`}
              resetKey={data.runs[0]?.id}
              notifyTitle="Worth knowing about the last run"
              notifyDescription={(data.runs[0].notices ?? []).join(" · ")}
            >
              <BannerTitle>Worth knowing about the last run</BannerTitle>
              <BannerDescription>
                <ul className="list-disc pl-5">
                  {data.runs[0].notices.map((n) => (
                    <li key={n}>{n}</li>
                  ))}
                </ul>
              </BannerDescription>
            </DismissibleBanner>
          ) : null}
          <Tabs
            value={active}
            onValueChange={(v: string) =>
              navigate(`/d/${domainId}/s/${sourceId}${v === "overview" ? "" : `/${v}`}`)
            }
          >
            <TabsList>
              {visibleTabs.map((t) => (
                <TabsTrigger key={t} value={t}>
                  {TAB_LABEL[t]}
                </TabsTrigger>
              ))}
            </TabsList>

            <TabsContent value="overview">
              <Stack gap="md">
                <KpiStrip aria-label="Source totals">
                  <StatCard label="Status" value={<HealthBadge health={s.health} />} />
                  <StatCard label="Last sync" value={<When iso={s.last_run_at} empty="Not synced yet" />} />
                  <StatCard
                    label="Next sync"
                    value={<When iso={s.next_run_time} empty="Not scheduled" />}
                  />
                  <StatCard label="Documents" value={s.documents} />
                  <StatCard label="Changes, 7 days" value={s.changes_7d} />
                </KpiStrip>
                <PageBlock title="Recent changes">
                  {data.recent_changes.length === 0 ? (
                    <Typography variant="body" className="text-[var(--foreground-muted)]">
                      {s.last_run_at ? "No changes recorded for this source." : "Run a sync to see changes."}
                    </Typography>
                  ) : (
                    <Stack gap="xs">
                      {data.recent_changes.map((c) => (
                        <Typography key={c.id} variant="body">
                          <Badge variant="outline">{c.change_type}</Badge> {c.display_name ?? ""}{" "}
                          {c.message}
                        </Typography>
                      ))}
                      <Link className="underline" to={`/changes?source=${sourceId}`}>
                        All changes for this source
                      </Link>
                    </Stack>
                  )}
                </PageBlock>
                <PageBlock title="Targets">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Role</TableHead>
                        <TableHead>URL</TableHead>
                        <TableHead>Enabled</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {data.targets.map((t) => (
                        <TableRow key={t.id}>
                          <TableCell>{t.role}</TableCell>
                          <TableCell>{t.url}</TableCell>
                          <TableCell>{t.enabled ? "Yes" : "No"}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </PageBlock>
                <Typography variant="caption" className="text-[var(--foreground-muted)]">
                  Schedule: {describeSchedule(s.schedule as ScheduleJson, s.schedule_origin)}
                </Typography>
              </Stack>
            </TabsContent>

            <TabsContent value="changes">
              <PageBlock title="Recent changes">
                <Stack gap="sm">
                  {data.recent_changes.length === 0 ? (
                    <Typography variant="body" className="text-[var(--foreground-muted)]">
                      {s.last_run_at ? "No changes recorded for this source." : "Run a sync to see changes."}
                    </Typography>
                  ) : (
                    data.recent_changes.map((c) => (
                      <Typography key={c.id} variant="body">
                        <Badge variant="outline">{c.change_type}</Badge> {c.display_name ?? ""} {c.message}{" "}
                        (<When iso={c.at} />)
                      </Typography>
                    ))
                  )}
                  <Link className="underline" to={`/changes?source=${sourceId}`}>
                    Open the full change list for this source
                  </Link>
                </Stack>
              </PageBlock>
            </TabsContent>

            <TabsContent value="documents">
              <PageBlock>
                <DocumentsTab sourceId={sourceId} synced={Boolean(s.last_run_at)} />
              </PageBlock>
            </TabsContent>

            <TabsContent value="graph">
              <PageBlock title="Knowledge graph">
                <Typography variant="body">
                  The graph is explored across all documents.{" "}
                  <Link className="underline" to="/explore/graph">
                    Open the graph explorer
                  </Link>
                  .
                </Typography>
              </PageBlock>
            </TabsContent>

            <TabsContent value="runs">
              <PageBlock>
                <StateBoundary
                  isLoading={runs.isLoading}
                  error={runs.error}
                  onRetry={() => void runs.refetch()}
                >
                  <RunsTable runs={runs.data ?? []} showSource={false} />
                </StateBoundary>
              </PageBlock>
            </TabsContent>

            <TabsContent value="settings">
              <SettingsTab data={data} onSaved={reload} />
            </TabsContent>
          </Tabs>
          </>
        ) : null}
      </StateBoundary>
    </PageFrame>
  );
}
