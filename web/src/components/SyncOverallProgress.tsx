import { Progress, Stack, Typography } from "@adsk/weave-shadcn";
import type { JobProgress } from "@/jobs/jobEventsStore";
import { formatJobProgress } from "@/jobs/jobLabels";
import { formatSyncOverallLabel, syncOverallPercent } from "@/jobs/syncProgress";

type Props = {
  progress?: JobProgress;
  /** Show per-source page counts when overall is unavailable. */
  fallbackToPages?: boolean;
  className?: string;
};

/** Overall sync bar plus the current source’s page progress (when available). */
export default function SyncOverallProgress({ progress, fallbackToPages = true, className }: Props) {
  const overall = syncOverallPercent(progress);
  const barValue =
    overall ??
    (fallbackToPages && typeof progress?.pct === "number" && !(progress.sources_total && progress.sources_total > 1)
      ? progress.pct
      : undefined);

  if (barValue == null && !progress?.message) return null;

  const label = formatSyncOverallLabel(progress);
  const pageDetail =
    progress && (progress.sources_total ?? 0) > 1 && typeof progress.done === "number" && typeof progress.total === "number"
      ? formatJobProgress(progress)
      : "";

  return (
    <Stack gap="xs" className={className}>
      <Stack direction="row" gap="sm" className="flex-wrap items-center justify-between">
        <Typography variant="body" className="text-sm">
          {label || "Sync in progress"}
        </Typography>
        {pageDetail && pageDetail !== label ? (
          <Typography variant="caption" className="text-[var(--foreground-muted)]">
            {pageDetail}
          </Typography>
        ) : null}
      </Stack>
      <Progress
        value={barValue ?? undefined}
        aria-label={typeof overall === "number" ? `Overall sync ${overall}%` : "Sync progress"}
      />
    </Stack>
  );
}
