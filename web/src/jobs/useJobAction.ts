import { notify } from "@adsk/weave-shadcn";
import { useCallback, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError, postJson } from "@/api/client";
import { useActiveJob } from "@/jobs/useActiveJob";

export function useJobAction(kind: string) {
  const [isStarting, setIsStarting] = useState(false);
  const navigate = useNavigate();
  const activeJob = useActiveJob();

  const start = useCallback(
    async (params: Record<string, unknown> = {}) => {
      setIsStarting(true);
      try {
        await postJson<{ status: string; job?: { id: number } }>("/api/jobs", { kind, params });
        notify({
          title: "Job started",
          description: `${kind.replace(/_/g, " ")} — open Jobs for progress.`,
        });
      } catch (err) {
        if (err instanceof ApiError && err.status === 409) {
          notify({
            variant: "warning",
            title: "Already running",
            description: err.hint ?? "Another job is in progress. Open Jobs for details.",
          });
          navigate("/jobs");
          return { ok: false as const, reason: "busy" as const };
        }
        const message = err instanceof ApiError ? err.message : "Could not start job";
        const hint = err instanceof ApiError ? err.hint : undefined;
        notify({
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
