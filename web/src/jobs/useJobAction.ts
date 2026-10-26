import { useCallback, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError, postJson } from "@/api/client";
import { appNotify } from "@/lib/notifyApp";
import { getJobToastContext } from "@/jobs/jobToastBridge";
import { toastJobStarted } from "@/jobs/jobToasts";
import { useActiveJob } from "@/jobs/useActiveJob";

export function useJobAction(kind: string) {
  const [isStarting, setIsStarting] = useState(false);
  const navigate = useNavigate();
  const activeJob = useActiveJob();

  const start = useCallback(
    async (params: Record<string, unknown> = {}) => {
      setIsStarting(true);
      try {
        const res = await postJson<{ status?: string; job?: { id: number; kind?: string } }>(
          "/api/jobs",
          { kind, params },
        );
        const jobId = res.job?.id;
        if (typeof jobId === "number") {
          toastJobStarted(jobId, kind, getJobToastContext());
        } else {
          appNotify({
            variant: "info",
            title: "Job started",
            description: "Track progress in the job tray.",
            duration: 3000,
            action: { label: "View", onClick: () => navigate("/jobs") },
          });
        }
      } catch (err) {
        if (err instanceof ApiError && err.status === 409) {
          appNotify({
            variant: "warning",
            title: "Already running",
            description: err.hint ?? "Another job is in progress.",
            action: { label: "Open jobs", onClick: () => navigate("/jobs") },
          });
          navigate("/jobs");
          return { ok: false as const, reason: "busy" as const };
        }
        const message = err instanceof ApiError ? err.message : "Could not start job";
        const hint = err instanceof ApiError ? err.hint : undefined;
        appNotify({
          variant: "error",
          title: "Job failed to start",
          description: hint ? `${message} — ${hint}` : message,
        });
        return { ok: false as const, reason: "error" as const };
      } finally {
        setIsStarting(false);
      }
      return { ok: true as const };
    },
    [kind, navigate],
  );

  return { start, isStarting, activeJob };
}
