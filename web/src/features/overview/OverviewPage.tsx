import {
  Badge,
  Banner,
  BannerDescription,
  BannerTitle,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Progress,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Tile,
  Timestamp,
  Typography,
} from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { useMemo, useState } from "react";
import { api } from "@/api/client";
import { fetchChangesSummary, fetchVaultConflicts } from "@/api/tasSyncApi";
import PageHeader from "@/components/PageHeader";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useJobAction } from "@/jobs/useJobAction";
import { useActiveJob } from "@/jobs/useActiveJob";
import { formatJobProgress, jobKindLabel, jobPhaseLabel } from "@/jobs/jobLabels";
import SetupChecklist from "@/features/overview/SetupChecklist";

type RunRow = {
  id: number;
  status: string;
  started_at: string;
  finished_at?: string;
  pages_ok?: number;
  pages_total?: number;
  summary_json?: string;
};

type ChangeRow = {
  id: number;
  change_type: string;
  display_name?: string;
  page_key: string;
  run_id: number;
};

function parseSummary(raw?: string): { change_count?: number } {
  if (!raw) return {};
  try {
    return JSON.parse(raw) as { change_count?: number };
  } catch {
    return {};
  }
}

function runDuration(run: RunRow): string {
  if (!run.finished_at) return "—";
  const a = new Date(run.started_at).getTime();
  const b = new Date(run.finished_at).getTime();
  if (!Number.isFinite(a) || !Number.isFinite(b)) return "—";
  const sec = Math.max(0, Math.round((b - a) / 1000));
  if (sec < 60) return `${sec}s`;
  return `${Math.floor(sec / 60)}m ${sec % 60}s`;
}

export default function OverviewPage() {
  useDocumentTitle("Overview");
  const [, setOnboardingTick] = useState(0);
  const syncJob = useJobAction("sync");
  const graphJob = useJobAction("graph_rebuild");
  const active = useActiveJob();

  const { data: health } = useQuery({
    queryKey: ["health"],
    queryFn: () => api<Record<string, unknown>>("/api/system/health"),
    refetchInterval: 15000,
  });

  const { data, isLoading, error, refetch, isFetching } = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api<Record<string, unknown>>("/api/dashboard"),
  });

  const { data: recentChangesPage } = useQuery({
    queryKey: ["changes", "overview"],
    queryFn: () => api<{ items: ChangeRow[] }>("/api/changes?limit=5&offset=0"),
  });
  const recentChanges = recentChangesPage?.items;

  const runs = (data?.runs as RunRow[]) ?? [];
  const latestRunId = runs[0]?.id;
  const { data: changeSummary } = useQuery({
    queryKey: ["changes-summary", "overview", latestRunId],
    enabled: latestRunId != null,
    queryFn: () => fetchChangesSummary(latestRunId, latestRunId),
  });

  const { data: vaultConflicts } = useQuery({
    queryKey: ["vault-conflicts"],
    queryFn: fetchVaultConflicts,
  });
  const byApi = (data?.by_api as { source_id: string; n: number }[]) ?? [];
  const rebuildNeeded = Boolean(data?.rebuild_needed);
  const isSuccessfulRun = (status: string) => status === "success" || status === "completed";
  const hasCompletedSync = runs.some((r) => isSuccessfulRun(r.status));
  const lastSuccess = runs.find((r) => isSuccessfulRun(r.status));
  const lastRun = runs[0];
  const vaultDir = health?.vault_dir as string | undefined;
  const neo = health?.neo4j as { ok?: boolean } | undefined;
  const sched = health?.scheduler as { next_run?: string; enabled?: boolean } | undefined;

  const running =
    active && (active.status === "running" || active.status === "queued");

  const healthLabel = useMemo(() => {
    if (running) return { text: "Sync in progress", variant: "info" as const };
    if (lastRun?.status === "failed" || lastRun?.status === "partial") {
      return { text: "Needs attention", variant: "warning" as const };
    }
    if (hasCompletedSync) return { text: "Healthy", variant: "success" as const };
    return { text: "Not synced yet", variant: "inactive" as const };
  }, [running, lastRun, hasCompletedSync]);

  const successRatio =
    lastSuccess && lastSuccess.pages_total
      ? `${Math.round(((lastSuccess.pages_ok ?? 0) / lastSuccess.pages_total) * 100)}%`
      : "—";

  return (
    <Stack gap="lg">
      <PageHeader
        title="Overview"
        description="What changed in APS docs and whether sync is healthy."
        actions={(
          <Button
            variant="solid"
            onClick={() => void syncJob.start()}
            disabled={syncJob.isStarting || Boolean(running)}
            aria-busy={syncJob.isStarting}
          >
            Run sync
          </Button>
        )}
      />

      {isFetching && !isLoading ? (
        <Banner variant="informational">
          <BannerTitle>Refreshing</BannerTitle>
          <BannerDescription>Updating dashboard data…</BannerDescription>
        </Banner>
      ) : null}

      <SetupChecklist
        vaultDir={vaultDir}
        hasCompletedSync={hasCompletedSync}
        onDismiss={() => setOnboardingTick((n) => n + 1)}
      />

      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        <Card>
          <CardHeader>
            <CardTitle>Sync health</CardTitle>
          </CardHeader>
          <CardContent>
            <Stack gap="md">
              <Stack direction="row" gap="md" className="flex-wrap items-center">
                <Badge variant={healthLabel.variant === "success" ? "default" : "outline"}>
                  {healthLabel.text}
                </Badge>
                {lastSuccess ? (
                  <Typography variant="body" className="text-sm text-[var(--foreground-muted)]">
                    Last success: <Timestamp date={lastSuccess.finished_at ?? lastSuccess.started_at} />
                  </Typography>
                ) : null}
                {sched?.enabled && sched.next_run ? (
                  <Typography variant="body" className="text-sm text-[var(--foreground-muted)]">
                    Next run: <Timestamp date={sched.next_run} />
                  </Typography>
                ) : null}
                <Typography variant="body" className="text-sm text-[var(--foreground-muted)]">
                  Success ratio: {successRatio}
                </Typography>
              </Stack>
              {vaultDir ? (
                <Typography variant="body" className="text-sm">
                  Vault: <code className="text-xs">{vaultDir}</code>
                </Typography>
              ) : null}
              {running && active ? (
                <Stack gap="sm">
                  <Typography variant="body">
                    {jobKindLabel(active.kind)} — {jobPhaseLabel(active.phase_key)}
                    {formatJobProgress(active.progress) ? ` · ${formatJobProgress(active.progress)}` : ""}
                  </Typography>
                  <Progress value={active.progress?.pct ?? 0} aria-label="Active job progress" />
                </Stack>
              ) : null}
            </Stack>
          </CardContent>
        </Card>

        {rebuildNeeded ? (
          <Banner
            variant="warning"
            actions={(
              <Button size="sm" variant="outline" onClick={() => void graphJob.start()} disabled={graphJob.isStarting}>
                Rebuild
              </Button>
            )}
          >
            <BannerTitle>Knowledge graph out of date</BannerTitle>
            <BannerDescription>
              Ontology v{String(data?.ontology_version)} vs stored v{String(data?.stored_ontology_version)}
            </BannerDescription>
          </Banner>
        ) : null}

        {!neo?.ok ? (
          <Banner
            variant="informational"
            actions={(
              <Button size="sm" variant="outline" asChild>
                <Link to="/settings">Set up</Link>
              </Button>
            )}
          >
            <BannerTitle>Neo4j not connected</BannerTitle>
            <BannerDescription>
              Optional — set a password in Settings and start the Neo4j service for Cypher.
            </BannerDescription>
          </Banner>
        ) : null}

        {lastRun && (lastRun.status === "failed" || lastRun.status === "partial") ? (
          <Banner
            variant="warning"
            actions={(
              <Button size="sm" variant="outline" asChild>
                <Link to="/jobs">View log</Link>
              </Button>
            )}
          >
            <BannerTitle>Last run did not fully succeed</BannerTitle>
            <BannerDescription>Run #{lastRun.id} ended with status {lastRun.status}.</BannerDescription>
          </Banner>
        ) : null}

        <Stack direction="row" gap="md" className="flex-wrap">
          <Tile title="Pages tracked" description={String(data?.pages ?? 0)} />
          <Tile
            title="Changes (last run)"
            description={String(changeSummary?.total ?? parseSummary(lastRun?.summary_json).change_count ?? "—")}
          />
          <Tile
            title="Breaking (last run)"
            description={String(changeSummary?.by_severity?.breaking ?? 0)}
          />
          <Tile title="Vault conflicts" description={String(vaultConflicts?.items?.length ?? 0)} />
          <Tile title="Sources enabled" description={String(data?.enabled_sources ?? 0)} />
        </Stack>

        {(changeSummary?.by_severity?.breaking ?? 0) > 0 ? (
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>Breaking changes</CardTitle>
              <Button variant="ghost" size="sm" asChild>
                <Link to="/changes?severity=breaking">Review in Changes</Link>
              </Button>
            </CardHeader>
            <CardContent>
              <Typography variant="body" className="text-[var(--foreground-muted)]">
                {changeSummary?.by_severity?.breaking} breaking item(s) in the latest run — open Changes for details and diffs.
              </Typography>
            </CardContent>
          </Card>
        ) : null}

        {vaultDir ? (
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>Vault</CardTitle>
              <Button variant="ghost" size="sm" asChild>
                <Link to="/vault">Open workspace</Link>
              </Button>
            </CardHeader>
            <CardContent>
              <Typography variant="body" className="text-sm">
                <code className="text-xs">{vaultDir}</code>
                {(vaultConflicts?.items?.length ?? 0) > 0 ? (
                  <span className="ml-2 text-[var(--status-warning)]">
                    {vaultConflicts!.items.length} conflict(s) need attention
                  </span>
                ) : null}
              </Typography>
            </CardContent>
          </Card>
        ) : null}

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Recent changes</CardTitle>
            <Button variant="ghost" size="sm" asChild>
              <Link to="/changes">View all</Link>
            </Button>
          </CardHeader>
          <CardContent>
            {(recentChanges ?? []).length === 0 ? (
              <Typography variant="body" className="text-[var(--foreground-muted)]">
                No changes yet — they appear after your second sync.
              </Typography>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Type</TableHead>
                    <TableHead>Page</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {(recentChanges ?? []).map((c) => (
                    <TableRow key={c.id}>
                      <TableCell>
                        <Badge variant="outline">{c.change_type}</Badge>
                      </TableCell>
                      <TableCell>{c.display_name ?? c.page_key}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Recent runs</CardTitle></CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>When</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Pages</TableHead>
                  <TableHead>Changes</TableHead>
                  <TableHead>Duration</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {runs.slice(0, 8).map((run) => {
                  const summary = parseSummary(run.summary_json);
                  return (
                    <TableRow key={run.id}>
                      <TableCell>
                        <Timestamp date={run.started_at} />
                      </TableCell>
                      <TableCell>
                        <Badge variant="outline">{run.status}</Badge>
                      </TableCell>
                      <TableCell>{run.pages_ok ?? 0}</TableCell>
                      <TableCell>{summary.change_count ?? "—"}</TableCell>
                      <TableCell>{runDuration(run)}</TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Coverage by API</CardTitle></CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Source</TableHead>
                  <TableHead>Pages</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {byApi.map((row) => (
                  <TableRow key={row.source_id}>
                    <TableCell>{row.source_id}</TableCell>
                    <TableCell>{row.n}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </StateBoundary>
    </Stack>
  );
}
