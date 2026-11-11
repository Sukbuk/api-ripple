import {
  Badge,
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
import { useCallback, useMemo, useState } from "react";
import {
  dismissOverviewAlert,
  loadOverviewAlertDismissedKeys,
} from "@/features/overview/overviewAlertDismiss";
import { api } from "@/api/client";
import { fetchChangesSummary, fetchVaultConflicts } from "@/api/endpoints";
import DismissibleBanner from "@/components/DismissibleBanner";
import SyncOverallProgress from "@/components/SyncOverallProgress";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";
import { useJobAction } from "@/jobs/useJobAction";
import { useActiveJob } from "@/jobs/useActiveJob";
import { formatJobProgress, jobKindLabel, jobPhaseLabel } from "@/jobs/jobLabels";
import SetupChecklist from "@/features/overview/SetupChecklist";
import RegistryHome from "@/features/registry/RegistryHome";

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

type OverviewDashboardProps = {
  /** When true, omit the outer PageFrame (used inside Today). */
  embedded?: boolean;
  isFetchingBanner?: boolean;
};

export default function OverviewDashboard({ embedded = false, isFetchingBanner }: OverviewDashboardProps) {
  const [, setOnboardingTick] = useState(0);
  const [dismissedAlertKeys, setDismissedAlertKeys] = useState(loadOverviewAlertDismissedKeys);
  const dismissAlert = useCallback((alertKey: string) => {
    dismissOverviewAlert(alertKey);
    setDismissedAlertKeys((prev) => (prev.includes(alertKey) ? prev : [...prev, alertKey]));
  }, []);
  const isAlertDismissed = useCallback(
    (alertKey: string) => dismissedAlertKeys.includes(alertKey),
    [dismissedAlertKeys],
  );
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

  const { data: sources } = useQuery({
    queryKey: ["sources"],
    queryFn: () => api<{ id: string; title: string }[]>("/api/sources"),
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
  const titleBySourceId = useMemo(
    () => new Map((sources ?? []).map((s) => [s.id, s.title])),
    [sources],
  );
  const rebuildNeeded = Boolean(data?.rebuild_needed);
  const isSuccessfulRun = (status: string) => status === "success" || status === "completed";
  const hasCompletedSync = runs.some((r) => isSuccessfulRun(r.status));
  const lastSuccess = runs.find((r) => isSuccessfulRun(r.status));
  const lastRun = runs[0];
  const vaultDir = health?.vault_dir as string | undefined;
  const sched = health?.scheduler as { next_run?: string; enabled?: boolean } | undefined;

  const running =
    active && (active.status === "running" || active.status === "queued");

  const syncHealth = health?.sync_health as { state?: string; label?: string } | undefined;

  const healthLabel = useMemo(() => {
    const state = syncHealth?.state ?? (running ? "running" : undefined);
    const label =
      syncHealth?.label
      ?? (running ? "Sync in progress" : "Not synced yet");
    const variant =
      state === "healthy"
        ? "success"
        : state === "running"
          ? "info"
          : state === "never_synced"
            ? "inactive"
            : "warning";
    return {
      text: label,
      variant: variant as "success" | "info" | "inactive" | "warning",
    };
  }, [running, syncHealth]);

  const successRatio =
    lastSuccess && lastSuccess.pages_total
      ? `${Math.round(((lastSuccess.pages_ok ?? 0) / lastSuccess.pages_total) * 100)}%`
      : "—";

  const showFetching = isFetchingBanner ?? (isFetching && !isLoading);

  const alertBanners = !isLoading && data ? (
    <>
      {health?.workspace_migration_pending === true && !isAlertDismissed("workspace-migration") ? (
        <DismissibleBanner
          variant="informational"
          bannerKey="workspace-migration"
          notifyTitle="Workspace folder still has the old name"
          notifyDescription="Run apiripple workspace migrate (preview, then --apply) when you are ready to relocate data."
          onDismiss={() => dismissAlert("workspace-migration")}
        >
          <BannerTitle>Workspace folder still has the old name</BannerTitle>
          <BannerDescription>
            Your data is safe and in use. To move it to the new location, stop the app and run{" "}
            <code>apiripple workspace migrate</code> to preview, then add <code>--apply</code>.
          </BannerDescription>
        </DismissibleBanner>
      ) : null}
      {rebuildNeeded && !isAlertDismissed(`rebuild:${String(data.ontology_version)}:${String(data.stored_ontology_version)}`) ? (
        <DismissibleBanner
          variant="warning"
          bannerKey={`rebuild:${String(data.ontology_version)}:${String(data.stored_ontology_version)}`}
          notifyTitle="Knowledge graph out of date"
          notifyDescription={`Ontology v${String(data.ontology_version)} vs stored v${String(data.stored_ontology_version)}`}
          onDismiss={() => dismissAlert(`rebuild:${String(data.ontology_version)}:${String(data.stored_ontology_version)}`)}
          actions={(
            <Button size="sm" variant="outline" onClick={() => void graphJob.start()} disabled={graphJob.isStarting}>
              Rebuild
            </Button>
          )}
        >
          <BannerTitle>Knowledge graph out of date</BannerTitle>
          <BannerDescription>
            Ontology v{String(data.ontology_version)} vs stored v{String(data.stored_ontology_version)}
          </BannerDescription>
        </DismissibleBanner>
      ) : null}
      {lastRun && (lastRun.status === "failed" || lastRun.status === "partial") && !isAlertDismissed(`run-failed:${lastRun.id}`) ? (
        <DismissibleBanner
          variant="warning"
          bannerKey={`run-failed:${lastRun.id}`}
          notifyTitle="Last run did not fully succeed"
          notifyDescription={`Run #${lastRun.id} ended with status ${lastRun.status}.`}
          onDismiss={() => dismissAlert(`run-failed:${lastRun.id}`)}
          actions={(
            <Button size="sm" variant="outline" asChild>
              <Link to="/sources">View sources</Link>
            </Button>
          )}
        >
          <BannerTitle>Last run did not fully succeed</BannerTitle>
          <BannerDescription>Run #{lastRun.id} ended with status {lastRun.status}.</BannerDescription>
        </DismissibleBanner>
      ) : null}
      {(changeSummary?.by_severity?.breaking ?? 0) > 0
        && latestRunId != null
        && !isAlertDismissed(`breaking:${latestRunId}:${changeSummary?.by_severity?.breaking}`) ? (
        <DismissibleBanner
          variant="warning"
          bannerKey={`breaking:${latestRunId}:${changeSummary?.by_severity?.breaking}`}
          notifyTitle="Breaking changes in latest run"
          notifyDescription={`${changeSummary?.by_severity?.breaking} breaking item(s) — open History for details.`}
          onDismiss={() => dismissAlert(`breaking:${latestRunId}:${changeSummary?.by_severity?.breaking}`)}
          actions={(
            <Button size="sm" variant="outline" asChild>
              <Link to="/?tab=history&severity=breaking">Review in History</Link>
            </Button>
          )}
        >
          <BannerTitle>Breaking changes in latest run</BannerTitle>
          <BannerDescription>
            {changeSummary?.by_severity?.breaking} breaking item(s) — open History for details and diffs.
          </BannerDescription>
        </DismissibleBanner>
      ) : null}
    </>
  ) : null;

  const before = (
    <>
      {showFetching ? (
        <DismissibleBanner variant="informational" notifyOnDismiss={false} resetKey={showFetching ? 1 : 0}>
          <BannerTitle>Refreshing</BannerTitle>
          <BannerDescription>Updating dashboard data…</BannerDescription>
        </DismissibleBanner>
      ) : null}
      <SetupChecklist
        vaultDir={vaultDir}
        hasCompletedSync={hasCompletedSync}
        onDismiss={() => setOnboardingTick((n) => n + 1)}
      />
      <RegistryHome />
      {alertBanners}
    </>
  );

  const body = (
    <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
      <div className="flex flex-col gap-3">
        <Card className="w-full shrink-0 border-[var(--border)]">
          <CardHeader className="pb-2">
            <CardTitle className="text-base">Sync health</CardTitle>
          </CardHeader>
          <CardContent>
            <Stack gap="md">
              <Stack
                direction="row"
                gap="md"
                className="flex-wrap items-center justify-between"
              >
                <Badge variant={healthLabel.variant === "success" ? "default" : "outline"}>
                  {healthLabel.text}
                </Badge>
                <Stack direction="row" gap="md" className="flex-wrap items-center text-sm text-[var(--foreground-muted)]">
                  {lastSuccess ? (
                    <span>
                      Last success: <Timestamp date={lastSuccess.finished_at ?? lastSuccess.started_at} />
                    </span>
                  ) : null}
                  {sched?.enabled && sched.next_run ? (
                    <span>
                      Next run: <Timestamp date={sched.next_run} />
                    </span>
                  ) : null}
                  <span>Success ratio: {successRatio}</span>
                </Stack>
              </Stack>
              {vaultDir ? (
                <Stack direction="row" gap="sm" className="flex-wrap items-center justify-between">
                  <Typography variant="body" className="text-sm">
                    Vault: <code className="text-xs">{vaultDir}</code>
                  </Typography>
                  <Stack direction="row" gap="sm" className="items-center">
                    <Button variant="outline" size="sm" asChild>
                      <Link to="/library">Open Workspace</Link>
                    </Button>
                    {(vaultConflicts?.items?.length ?? 0) > 0 ? (
                      <Typography variant="body" className="text-sm text-[var(--status-warning)]">
                        {vaultConflicts!.items.length} conflict(s)
                      </Typography>
                    ) : null}
                  </Stack>
                </Stack>
              ) : null}
              {running && active ? (
                <Stack gap="sm">
                  <Typography variant="body">
                    {jobKindLabel(active.kind)} — {jobPhaseLabel(active.phase_key)}
                    {active.kind !== "sync" && formatJobProgress(active.progress)
                      ? ` · ${formatJobProgress(active.progress)}`
                      : ""}
                  </Typography>
                  {active.kind === "sync" ? (
                    <SyncOverallProgress progress={active.progress} />
                  ) : (
                    <Progress value={active.progress?.pct ?? 0} aria-label="Active job progress" />
                  )}
                </Stack>
              ) : null}
            </Stack>
          </CardContent>
        </Card>

        <Card className="w-full shrink-0 border-[var(--border)]">
          <CardContent className="pt-6">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
              <Tile title="Pages tracked" description={String(data?.pages ?? 0)} className="h-full w-full" />
              <Tile
                title="Changes (last run)"
                description={String(changeSummary?.total ?? parseSummary(lastRun?.summary_json).change_count ?? "—")}
                className="h-full w-full"
              />
              <Tile
                title="Breaking (last run)"
                description={String(changeSummary?.by_severity?.breaking ?? 0)}
                className="h-full w-full"
              />
              <Tile
                title="Vault conflicts"
                description={String(vaultConflicts?.items?.length ?? 0)}
                className="h-full w-full"
              />
              <Tile
                title="Sources enabled"
                description={String(data?.enabled_sources ?? 0)}
                className="h-full w-full"
              />
            </div>
          </CardContent>
        </Card>

        <div className="grid gap-3 lg:grid-cols-2">
          <PageBlock
            title="Recent changes"
            action={(
              <Button variant="ghost" size="sm" asChild>
                <Link to="/?tab=history">View all</Link>
              </Button>
            )}
          >
            {(recentChanges ?? []).length === 0 ? (
              <Typography variant="body" className="text-[var(--foreground-muted)]">
                No changes yet — they appear after your second sync.
              </Typography>
            ) : (
              <Table className="w-full table-fixed">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-[8rem]">Type</TableHead>
                    <TableHead>Page</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {(recentChanges ?? []).map((c) => (
                    <TableRow key={c.id}>
                      <TableCell>
                        <Badge variant="outline">{c.change_type}</Badge>
                      </TableCell>
                      <TableCell className="truncate">{c.display_name ?? c.page_key}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </PageBlock>

          <PageBlock title="Recent runs">
            <Table className="w-full table-fixed">
              <TableHeader>
                <TableRow>
                  <TableHead className="w-[9rem]">When</TableHead>
                  <TableHead className="w-[6rem]">Status</TableHead>
                  <TableHead className="w-[4rem] text-right">Pages</TableHead>
                  <TableHead className="w-[5rem] text-right">Changes</TableHead>
                  <TableHead className="w-[5rem] text-right">Duration</TableHead>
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
                      <TableCell className="text-right">{run.pages_ok ?? 0}</TableCell>
                      <TableCell className="text-right">{summary.change_count ?? "—"}</TableCell>
                      <TableCell className="text-right">{runDuration(run)}</TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </PageBlock>
        </div>

        <PageBlock title="Coverage by API">
          <Table className="w-full table-fixed">
            <TableHeader>
              <TableRow>
                <TableHead>Title</TableHead>
                <TableHead>Source</TableHead>
                <TableHead className="w-[6rem] text-right">Pages</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {byApi.sort((a, b) => titleBySourceId.get(a.source_id)?.localeCompare(titleBySourceId.get(b.source_id) ?? "") ?? 0).map((row) => (
                <TableRow key={row.source_id}>
                  <TableCell className="truncate">
                    {titleBySourceId.get(row.source_id) ?? "—"}
                  </TableCell>
                  <TableCell className="truncate">{row.source_id}</TableCell>
                  <TableCell className="text-right">{row.n}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </PageBlock>
      </div>
    </StateBoundary>
  );

  if (embedded) {
    return (
      <>
        {before}
        {body}
      </>
    );
  }

  return (
    <PageFrame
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
      before={before}
    >
      {body}
    </PageFrame>
  );
}
