import {
  Button,
  Flyout,
  FlyoutBody,
  FlyoutContent,
  FlyoutTrigger,
  Progress,
  Stack,
  StepIndicator,
  Typography,
} from "@adsk/weave-shadcn";
import { Loader2 } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import SyncOverallProgress from "@/components/SyncOverallProgress";
import {
  formatJobProgress,
  jobKindLabel,
  jobPhaseLabel,
  JOB_PHASES,
} from "@/jobs/jobLabels";
import { useActiveJob, useJobLogTail, useLastTerminalJob } from "@/jobs/useActiveJob";
import { ApiError, postEmpty } from "@/api/client";
import { appNotify } from "@/lib/notifyApp";
import { useJobAction } from "@/jobs/useJobAction";

type JobTrayProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
};

function phaseSteps(kind: string, phaseKey?: string, phaseIndex?: number) {
  const keys = JOB_PHASES[kind] ?? [];
  if (!keys.length) return [];
  let active = phaseIndex ?? 0;
  if (phaseKey) {
    const idx = keys.indexOf(phaseKey);
    if (idx >= 0) active = idx;
  }
  return keys.map((key, i) => ({
    label: jobPhaseLabel(key),
    status: i < active ? "complete" as const : i === active ? "active" as const : "pending" as const,
  }));
}

export default function JobTray({ open, onOpenChange }: JobTrayProps) {
  const navigate = useNavigate();
  const active = useActiveJob();
  const lastTerminal = useLastTerminalJob();
  const logTail = useJobLogTail(active?.id);
  const syncJob = useJobAction("sync");

  const running =
    active && (active.status === "running" || active.status === "queued");

  const cancel = async () => {
    if (!active) return;
    try {
      await postEmpty(`/api/jobs/${active.id}/cancel`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Cancel failed";
      appNotify({ variant: "error", title: "Cancel failed", description: msg });
    }
  };

  const chipLabel = () => {
    if (running && active) {
      const phase = jobPhaseLabel(active.phase_key ?? active.progress?.phase_key);
      const prog = formatJobProgress(active.progress);
      return `${jobKindLabel(active.kind)} · ${phase}${prog ? ` ${prog}` : ""}`;
    }
    if (lastTerminal?.finished_at) {
      const ago = new Date(lastTerminal.finished_at).toLocaleString();
      return `Last: ${jobKindLabel(lastTerminal.kind)} (${lastTerminal.status}) · ${ago}`;
    }
    return "No active jobs";
  };

  const steps = active ? phaseSteps(active.kind, active.phase_key, active.phase_index) : [];
  const pct = active?.progress?.pct;
  const showSyncOverall = running && active?.kind === "sync";

  return (
    <Flyout open={open} onOpenChange={onOpenChange}>
      <FlyoutTrigger asChild>
        <Button
          variant="outline"
          size="sm"
          className="max-w-[min(20rem,40vw)] truncate"
          aria-label={`Job tray: ${chipLabel()}`}
          aria-expanded={open}
        >
          {running ? (
            <Loader2 className="mr-2 size-4 shrink-0 animate-spin" aria-hidden />
          ) : null}
          <span className="truncate">{chipLabel()}</span>
        </Button>
      </FlyoutTrigger>
      <FlyoutContent panelWidth="xl" align="end" className="min-w-0 p-0">
        <FlyoutBody className="min-w-0 p-4">
          <Stack gap="md">
            <Typography variant="label">Background jobs</Typography>
            {running && active ? (
              <>
                <Typography variant="body">
                  {jobKindLabel(active.kind)} — {active.status}
                </Typography>
                {steps.length > 0 ? (
                  <StepIndicator steps={steps} orientation="vertical" className="w-full" />
                ) : null}
                {showSyncOverall ? (
                  <SyncOverallProgress progress={active.progress} />
                ) : typeof pct === "number" ? (
                  <Progress value={pct} aria-label="Job progress" />
                ) : (
                  <Progress value={undefined} aria-label="Job progress" />
                )}
                {logTail.length > 0 ? (
                  <Stack gap="xs" className="rounded border border-border p-2 font-mono text-xs">
                    {logTail.map((line, i) => (
                      <div key={i}>{line}</div>
                    ))}
                  </Stack>
                ) : null}
                <Stack direction="row" gap="sm">
                  <Button size="sm" variant="outline" onClick={() => void cancel()}>
                    Cancel
                  </Button>
                  <Button
                    size="sm"
                    variant="solid"
                    onClick={() => {
                      onOpenChange(false);
                      navigate(`/jobs?job=${active.id}`);
                    }}
                  >
                    Open full log
                  </Button>
                </Stack>
              </>
            ) : (
              <Stack gap="sm">
                <Typography variant="body" className="text-[var(--foreground-muted)]">
                  Start a sync or graph task from Overview or the command palette.
                </Typography>
                <Button
                  size="sm"
                  variant="solid"
                  onClick={() => void syncJob.start()}
                  disabled={syncJob.isStarting}
                >
                  Run sync
                </Button>
                <Button size="sm" variant="outline" asChild>
                  <Link to="/jobs" onClick={() => onOpenChange(false)}>View job history</Link>
                </Button>
              </Stack>
            )}
          </Stack>
        </FlyoutBody>
      </FlyoutContent>
    </Flyout>
  );
}
