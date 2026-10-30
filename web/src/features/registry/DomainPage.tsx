import {
  Button,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Typography,
} from "@adsk/weave-shadcn";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError, api, postJson } from "@/api/client";
import type { DomainOverview } from "@/api/generated/models";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";
import { useBreadcrumbs } from "@/layout/breadcrumbs";
import HealthBadge from "@/features/registry/HealthBadge";
import { describeSchedule, type ScheduleJson } from "@/features/registry/scheduleModel";
import { When } from "@/features/registry/time";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { appNotify } from "@/lib/notifyApp";

type SyncResult = { queued: string[]; skipped: { source_id: string; reason: string }[] };

function Kpi({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="rounded-md border border-[var(--border)] p-3">
      <Typography variant="caption" className="block text-[var(--foreground-muted)]">
        {label}
      </Typography>
      <Typography variant="title" as="p">
        {value}
      </Typography>
    </div>
  );
}

export default function DomainPage() {
  const { domainId = "" } = useParams();
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false);
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["domain-overview", domainId],
    queryFn: () => api<DomainOverview>(`/api/registry/domains/${domainId}/overview`),
  });
  useDocumentTitle(data?.domain.display_name ?? "Domain");
  useBreadcrumbs([
    { label: "Domains", to: "/domains" },
    { label: data?.domain.display_name ?? domainId },
  ]);

  const syncAll = async () => {
    setBusy(true);
    try {
      const res = await postJson<SyncResult>(`/api/registry/domains/${domainId}/sync`, {});
      const skipped = res.skipped.length ? ` ${res.skipped.length} skipped.` : "";
      appNotify({
        title: `${res.queued.length} source(s) queued`,
        description: `Each source runs on its own.${skipped}`,
      });
      void qc.invalidateQueries({ queryKey: ["domain-overview", domainId] });
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Sync failed";
      appNotify({ variant: "error", title: "Could not queue runs", description: msg });
    } finally {
      setBusy(false);
    }
  };

  const k = data?.kpis;
  return (
    <PageFrame
      title={data?.domain.display_name ?? "Domain"}
      description={data?.domain.description || undefined}
      actions={
        <Stack direction="row" gap="sm">
          <Button variant="outline" asChild>
            <Link to={`/d/${domainId}/sources/new`}>Add source</Link>
          </Button>
          <Button variant="solid" onClick={() => void syncAll()} disabled={busy || !k?.enabled}>
            Sync all
          </Button>
        </Stack>
      }
    >
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        {data ? (
          <>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
              <Kpi label="Sources" value={`${k?.enabled} of ${k?.sources} enabled`} />
              <Kpi label="Healthy" value={`${k?.healthy} of ${k?.enabled}`} />
              <Kpi label="Documents" value={k?.documents} />
              <Kpi label="Changes, 7 days" value={k?.changes_7d} />
              <Kpi label="Next run" value={<When iso={k?.next_run_time} empty="Not scheduled" />} />
            </div>
            {data.needs_attention.length > 0 ? (
              <PageBlock title="Needs attention">
                <Typography variant="body">
                  {data.needs_attention.length} source(s) failed or finished with warnings:{" "}
                  {data.needs_attention.join(", ")}.
                </Typography>
              </PageBlock>
            ) : null}
            <PageBlock title="Sources">
              {data.sources.length === 0 ? (
                <Typography variant="body" className="text-[var(--foreground-muted)]">
                  No sources in this domain yet.
                </Typography>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Source</TableHead>
                      <TableHead>Status</TableHead>
                      <TableHead>Adapter</TableHead>
                      <TableHead>Schedule</TableHead>
                      <TableHead>Last success</TableHead>
                      <TableHead>Documents</TableHead>
                      <TableHead>Changes, 7d</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.sources.map((s) => (
                      <TableRow key={s.id}>
                        <TableCell>
                          <Link
                            className="font-medium underline-offset-2 hover:underline"
                            to={`/d/${domainId}/s/${s.id}`}
                          >
                            {s.display_name}
                          </Link>
                        </TableCell>
                        <TableCell>
                          <HealthBadge health={s.health} />
                        </TableCell>
                        <TableCell>{s.adapter}</TableCell>
                        <TableCell>
                          {describeSchedule(s.schedule as ScheduleJson, s.schedule_origin)}
                        </TableCell>
                        <TableCell>
                          <When iso={s.last_success_at} />
                        </TableCell>
                        <TableCell>{s.documents}</TableCell>
                        <TableCell>{s.changes_7d}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </PageBlock>
          </>
        ) : null}
      </StateBoundary>
    </PageFrame>
  );
}

export function DomainsIndexPage() {
  useDocumentTitle("Domains");
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["domains"],
    queryFn: () => api<DomainOverview["domain"][]>("/api/registry/domains"),
  });
  return (
    <PageFrame
      title="Domains"
      description="Each domain groups sources that share a vault folder and defaults."
      actions={
        <Button variant="solid" asChild>
          <Link to="/domains/new">Add domain</Link>
        </Button>
      }
    >
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        <PageBlock>
          {data && data.length === 0 ? (
            <Typography variant="body" className="text-[var(--foreground-muted)]">
              No domains yet.
            </Typography>
          ) : (
            <Stack gap="sm">
              {(data ?? []).map((d) => (
                <Link key={d.id} to={`/d/${d.id}`} className="underline-offset-2 hover:underline">
                  <Typography variant="label">{d.display_name}</Typography>{" "}
                  <span className="text-[var(--foreground-muted)]">/{d.vault_folder}</span>
                </Link>
              ))}
            </Stack>
          )}
        </PageBlock>
      </StateBoundary>
    </PageFrame>
  );
}
