import {
  Badge,
  Button,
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
import type { RunSummary, SourceOverview } from "@/api/generated/models";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";
import { useBreadcrumbs } from "@/layout/breadcrumbs";
import HealthBadge from "@/features/registry/HealthBadge";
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
import { useJobAction } from "@/jobs/useJobAction";
import { appNotify } from "@/lib/notifyApp";

const TABS = ["overview", "runs", "settings"] as const;
type Tab = (typeof TABS)[number];
const TAB_LABEL: Record<Tab, string> = { overview: "Overview", runs: "Runs", settings: "Settings" };

function Kpi({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="rounded-md border border-[var(--border)] p-3">
      <Typography variant="caption" className="block text-[var(--foreground-muted)]">
        {label}
      </Typography>
      <Typography variant="title" as="p">
        {children}
      </Typography>
    </div>
  );
}

function RunsTable({ runs }: { runs: RunSummary[] }) {
  if (runs.length === 0) {
    return (
      <Typography variant="body" className="text-[var(--foreground-muted)]">
        This source has not run yet.
      </Typography>
    );
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Run</TableHead>
          <TableHead>Started</TableHead>
          <TableHead>Trigger</TableHead>
          <TableHead>Result</TableHead>
          <TableHead>Pages</TableHead>
          <TableHead>Published</TableHead>
          <TableHead>Notes</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {runs.map((r) => (
          <TableRow key={r.id}>
            <TableCell>#{r.id}</TableCell>
            <TableCell>
              <When iso={r.started_at} />
            </TableCell>
            <TableCell>{r.trigger ?? "manual"}</TableCell>
            <TableCell>
              <Badge variant="outline">{r.status}</Badge>
            </TableCell>
            <TableCell>
              {r.pages_ok ?? 0} ok, {r.pages_not_modified ?? 0} unchanged, {r.pages_failed ?? 0} failed
            </TableCell>
            <TableCell>{r.published ? "Yes" : "No"}</TableCell>
            <TableCell>{r.gate || r.errors[0] || ""}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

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
  const active: Tab = (TABS as readonly string[]).includes(tab ?? "") ? (tab as Tab) : "overview";

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["source-overview", sourceId],
    queryFn: () => api<SourceOverview>(`/api/registry/sources/${sourceId}/overview`),
  });
  const runs = useQuery({
    queryKey: ["source-runs", sourceId],
    queryFn: () => api<RunSummary[]>(`/api/registry/sources/${sourceId}/runs`),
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
          <Tabs
            value={active}
            onValueChange={(v: string) =>
              navigate(`/d/${domainId}/s/${sourceId}${v === "overview" ? "" : `/${v}`}`)
            }
          >
            <TabsList>
              {TABS.map((t) => (
                <TabsTrigger key={t} value={t}>
                  {TAB_LABEL[t]}
                </TabsTrigger>
              ))}
            </TabsList>

            <TabsContent value="overview">
              <Stack gap="md">
                <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
                  <Kpi label="Status">
                    <HealthBadge health={s.health} />
                  </Kpi>
                  <Kpi label="Last sync">
                    <When iso={s.last_run_at} empty="Not synced yet" />
                  </Kpi>
                  <Kpi label="Next sync">
                    <When iso={s.next_run_time} empty="Not scheduled" />
                  </Kpi>
                  <Kpi label="Documents">{s.documents}</Kpi>
                  <Kpi label="Changes, 7 days">{s.changes_7d}</Kpi>
                </div>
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

            <TabsContent value="runs">
              <PageBlock>
                <StateBoundary
                  isLoading={runs.isLoading}
                  error={runs.error}
                  onRetry={() => void runs.refetch()}
                >
                  <RunsTable runs={runs.data ?? []} />
                </StateBoundary>
              </PageBlock>
            </TabsContent>

            <TabsContent value="settings">
              <SettingsTab data={data} onSaved={reload} />
            </TabsContent>
          </Tabs>
        ) : null}
      </StateBoundary>
    </PageFrame>
  );
}
