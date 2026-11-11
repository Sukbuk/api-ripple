import type { JobProgress } from "@/jobs/jobEventsStore";

export function syncOverallPercent(progress?: JobProgress): number | undefined {
  if (!progress) return undefined;
  if (typeof progress.overall_pct === "number") return progress.overall_pct;
  if (typeof progress.pct === "number" && (progress.sources_total ?? 0) > 0) return progress.pct;
  return undefined;
}

export function formatSyncOverallLabel(progress?: JobProgress): string {
  if (!progress) return "";
  const overall = syncOverallPercent(progress);
  const sourcesTotal = progress.sources_total;
  const sourcesDone = progress.sources_done ?? 0;
  const parts: string[] = [];
  if (typeof sourcesTotal === "number" && sourcesTotal > 0) {
    parts.push(`Sources ${Math.min(sourcesDone, sourcesTotal)} of ${sourcesTotal}`);
  }
  if (progress.current_source && typeof progress.done === "number" && typeof progress.total === "number" && progress.total > 0) {
    parts.push(`${progress.current_source}: ${progress.done.toLocaleString()}/${progress.total.toLocaleString()} pages`);
  } else if (progress.message) {
    parts.push(progress.message);
  }
  if (typeof overall === "number") {
    parts.push(`${overall}% overall`);
  }
  return parts.join(" · ");
}
