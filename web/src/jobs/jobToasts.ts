import { appNotify } from "@/lib/notifyApp";
import { jobKindLabel } from "@/jobs/jobLabels";
import type { ActiveJob } from "@/jobs/jobEventsStore";

const toasted = new Set<string>();

function shouldToast(jobId: number, status: string): boolean {
  const key = `${jobId}:${status}`;
  if (toasted.has(key)) return false;
  toasted.add(key);
  if (toasted.size > 200) {
    const first = toasted.values().next().value;
    if (first) toasted.delete(first);
  }
  return true;
}

export function resetJobToastDedupe(): void {
  toasted.clear();
}

type ToastContext = {
  pathname: string;
  openJobId?: number;
  onViewJob: (id: number) => void;
  onViewChanges: () => void;
  onRetry: () => void;
};

export function toastForTerminalJob(
  job: ActiveJob,
  navigate: Pick<ToastContext, "pathname" | "openJobId" | "onViewJob" | "onViewChanges" | "onRetry">,
): void {
  const onJobsDetail =
    navigate.pathname === "/jobs" && navigate.openJobId === job.id;
  if (onJobsDetail) return;

  const status = job.status;
  if (!shouldToast(job.id, status)) return;

  const label = jobKindLabel(job.kind);

  if (status === "completed") {
    const summary = summarizeResult(job);
    appNotify({
      variant: "success",
      title: `${label} completed`,
      description: summary,
      duration: 6000,
      action: job.kind === "sync"
        ? { label: "View changes", onClick: navigate.onViewChanges }
        : { label: "View", onClick: () => navigate.onViewJob(job.id) },
    });
    return;
  }

  if (status === "partial") {
    appNotify({
      variant: "warning",
      title: `${label} finished with issues`,
      description: job.error?.message ?? "Some steps did not complete successfully.",
      duration: Infinity,
      action: { label: "View errors", onClick: () => navigate.onViewJob(job.id) },
    });
    return;
  }

  if (status === "failed") {
    const hint = job.error?.hint;
    appNotify({
      variant: "error",
      title: `${label} failed`,
      description: hint ? `${job.error?.message ?? "Failed"} — ${hint}` : job.error?.message ?? "Failed",
      duration: Infinity,
      action: job.error?.retryable !== false
        ? { label: "Retry", onClick: () => navigate.onRetry() }
        : { label: "View log", onClick: () => navigate.onViewJob(job.id) },
    });
    return;
  }

  if (status === "cancelled") {
    appNotify({
      variant: "info",
      title: `${label} cancelled`,
      duration: 4000,
    });
  }
}

export function toastJobStarted(
  jobId: number,
  kind: string,
  ctx: Pick<ToastContext, "pathname" | "onViewJob">,
): void {
  if (ctx.pathname === "/jobs") return;
  if (!shouldToast(jobId, "started")) return;
  appNotify({
    variant: "info",
    title: `${jobKindLabel(kind)} started`,
    description: "Track progress in the job tray.",
    duration: 3000,
    record: false,
    action: { label: "View", onClick: () => ctx.onViewJob(jobId) },
  });
}

function summarizeResult(job: ActiveJob): string {
  const r = job.result;
  if (!r) return "Finished successfully.";
  const parts: string[] = [];
  if (typeof r.pages_ok === "number") parts.push(`${r.pages_ok} pages`);
  if (typeof r.change_count === "number") parts.push(`${r.change_count} changes`);
  return parts.length ? parts.join(" · ") : "Finished successfully.";
}
