import {
  Badge,
  Button,
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  Stack,
  Typography,
} from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ApiError, api, postEmpty, postJson } from "@/api/client";
import { appNotify } from "@/lib/notifyApp";
import { jobKindLabel, jobPhaseLabel } from "@/jobs/jobLabels";
import type { ActiveJob } from "@/jobs/jobEventsStore";

type JobDetail = ActiveJob & {
  params?: Record<string, unknown>;
  result?: Record<string, unknown>;
  run_id?: number | null;
};

function formatJobResult(result: Record<string, unknown>, runId?: number | null): string {
  const plan = result.plan;
  if (plan && typeof plan === "object") {
    const p = plan as Record<string, unknown>;
    const writes = p.writes ?? p.write_count;
    const archives = p.archives ?? p.archive_count;
    const conflicts = p.conflicts ?? p.conflict_count;
    if (writes != null || archives != null) {
      return `Plan: ${writes ?? "?"} writes · ${archives ?? 0} archives · ${conflicts ?? 0} conflicts`;
    }
  }
  if (result.exit_code != null) {
    return `Finished (exit ${String(result.exit_code)})${runId ? ` · run #${runId}` : ""}`;
  }
  return "";
}

type JobDetailSheetProps = {
  jobId: number | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onClosed?: () => void;
};

export default function JobDetailSheet({
  jobId,
  open,
  onOpenChange,
  onClosed,
}: JobDetailSheetProps) {
  const { data: job, refetch: refetchJob } = useQuery({
    queryKey: ["job", jobId],
    enabled: open && jobId != null,
    queryFn: () => api<JobDetail>(`/api/jobs/${jobId}`),
    refetchInterval: open ? 2000 : false,
  });

  const { data: logs, refetch: refetchLogs } = useQuery({
    queryKey: ["job-logs", jobId],
    enabled: open && jobId != null,
    queryFn: () => api<{ logs: { id: number; level: string; message: string; ts: string }[] }>(
      `/api/jobs/${jobId}/logs?limit=500`,
    ),
    refetchInterval: open ? 2000 : false,
  });

  const cancel = async () => {
    if (!jobId) return;
    try {
      await postEmpty(`/api/jobs/${jobId}/cancel`);
      void refetchJob();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Cancel failed";
      appNotify({ variant: "error", title: "Cancel failed", description: msg });
    }
  };

  const retry = async () => {
    if (!job?.kind) return;
    try {
      await postJson("/api/jobs", { kind: job.kind, params: job.params ?? {} });
      appNotify({ variant: "info", title: "Job queued", description: jobKindLabel(job.kind) });
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Could not retry";
      appNotify({ variant: "error", title: "Retry failed", description: msg });
    }
  };

  return (
    <Sheet
      open={open}
      onOpenChange={(v: boolean) => {
        onOpenChange(v);
        if (!v) onClosed?.();
      }}
    >
      <SheetContent side="right" className="flex w-full flex-col overflow-hidden sm:max-w-lg">
        <SheetHeader>
          <SheetTitle>
            Job #{jobId ?? "—"} {job ? `· ${jobKindLabel(job.kind)}` : ""}
          </SheetTitle>
        </SheetHeader>
        {job ? (
          <Stack gap="md" className="min-h-0 flex-1 overflow-y-auto py-4">
            <Stack direction="row" gap="sm" className="flex-wrap items-center">
              <Badge variant="outline">{job.status}</Badge>
              {job.phase_key ? (
                <Typography variant="body" className="text-sm">
                  {jobPhaseLabel(job.phase_key)}
                </Typography>
              ) : null}
            </Stack>
            {job.error ? (
              <Typography variant="body" className="text-destructive text-sm">
                {job.error.message}
                {job.error.hint ? ` — ${job.error.hint}` : ""}
              </Typography>
            ) : null}
            {job.result && typeof job.result === "object" ? (
              <Typography variant="body" className="text-sm text-[var(--foreground-muted)]">
                {formatJobResult(job.result as Record<string, unknown>, job.run_id)}
              </Typography>
            ) : null}
            {job.kind === "sync" && job.run_id ? (
              <Button size="sm" variant="outline" asChild>
                <Link to={`/changes?run_id=${job.run_id}`}>View run changes</Link>
              </Button>
            ) : null}
            <div className="max-h-64 overflow-y-auto rounded border border-border p-2 font-mono text-xs">
              {(logs?.logs ?? []).map((line) => (
                <div key={line.id} className="py-0.5">
                  <span className="text-[var(--foreground-muted)]">{line.ts}</span> [{line.level}] {line.message}
                </div>
              ))}
              {(logs?.logs ?? []).length === 0 ? (
                <Typography variant="body" className="text-[var(--foreground-muted)]">No log lines yet.</Typography>
              ) : null}
            </div>
            <Stack direction="row" gap="sm">
              {(job.status === "running" || job.status === "queued") && (
                <Button size="sm" variant="outline" onClick={() => void cancel()}>
                  Cancel
                </Button>
              )}
              {(job.status === "failed" || job.status === "partial" || job.status === "interrupted") && (
                <Button size="sm" variant="solid" onClick={() => void retry()}>
                  Retry
                </Button>
              )}
              <Button size="sm" variant="ghost" onClick={() => { void refetchLogs(); void refetchJob(); }}>
                Refresh
              </Button>
            </Stack>
          </Stack>
        ) : (
          <Typography variant="body" className="py-4 text-[var(--foreground-muted)]">Loading…</Typography>
        )}
      </SheetContent>
    </Sheet>
  );
}
