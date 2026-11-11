import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { api } from "@/api/client";
import {
  appendJobLogLine,
  getJobEventsState,
  patchActiveJob,
  setActiveJob,
  setJobEventsConnected,
  setLastTerminalJob,
  type ActiveJob,
} from "@/jobs/jobEventsStore";
import { getJobToastContext } from "@/jobs/jobToastBridge";
import { toastForTerminalJob } from "@/jobs/jobToasts";
import { invalidateForJobEvent, type SsePayload } from "@/jobs/queryInvalidation";
import {
  isSseLeaderTab,
  publishSseConnected,
  publishSseMessage,
  releaseSseLeader,
  subscribeSseBroadcast,
} from "@/jobs/sseLeader";

const SSE_EVENT_TYPES = [
  "snapshot",
  "job_queued",
  "job_started",
  "job_phase",
  "job_progress",
  "job_log",
  "job_completed",
  "job_partial",
  "job_failed",
  "job_cancelled",
  "data_changed",
  "job_updated",
  "job_cancel_requested",
];

async function refreshActiveJob(): Promise<ActiveJob | null> {
  try {
    const data = await api<{ job: ActiveJob | null }>("/api/jobs/active");
    setActiveJob(data.job);
    return data.job;
  } catch {
    setActiveJob(null);
    return null;
  }
}

async function loadJob(jobId: number): Promise<ActiveJob | null> {
  try {
    return await api<ActiveJob>(`/api/jobs/${jobId}`);
  } catch {
    return null;
  }
}

export default function JobEventsProvider({ children }: { children: React.ReactNode }) {
  const qc = useQueryClient();

  useEffect(() => {
    void refreshActiveJob();
    const poll = window.setInterval(() => {
      if (!getJobEventsState().connected) {
        void refreshActiveJob();
      }
    }, 2000);
    return () => window.clearInterval(poll);
  }, []);

  useEffect(() => {
    const handleTerminal = async (jobId: number, status: string, kind?: string) => {
      const job = await loadJob(jobId);
      if (job) {
        setLastTerminalJob({
          id: job.id,
          kind: job.kind,
          status: job.status,
          finished_at: job.finished_at,
          result: job.result,
          error: job.error,
        });
        toastForTerminalJob(job, getJobToastContext());
      } else if (kind) {
        toastForTerminalJob(
          { id: jobId, kind, status, error: undefined },
          getJobToastContext(),
        );
      }
      setActiveJob(null);
      invalidateForJobEvent(qc, { type: `job_${status}`, job_id: jobId, kind });
    };

    const onPayload = (raw: string, eventName?: string) => {
      try {
        const payload = JSON.parse(raw) as SsePayload & Record<string, unknown>;
        const type = payload.type ?? eventName ?? "";

        if (type === "snapshot") {
          const snap = payload as SsePayload & { job?: ActiveJob | null };
          setActiveJob(snap.job ?? null);
          return;
        }

        invalidateForJobEvent(qc, payload);

        if (type === "job_log" && payload.job_id) {
          const level = String(payload.level ?? "info");
          const message = String(payload.message ?? "");
          appendJobLogLine(payload.job_id, `[${level}] ${message}`);
        }

        if (type === "job_phase" && payload.job_id) {
          patchActiveJob({
            phase_key: String(payload.phase_key ?? ""),
            phase_index: typeof payload.index === "number" ? payload.index : undefined,
            phase_count: typeof payload.count === "number" ? payload.count : undefined,
          });
        }

        if (type === "job_progress" && payload.job_id) {
          patchActiveJob({
            progress: {
              done: payload.done as number | undefined,
              total: payload.total as number | undefined,
              unit: payload.unit as string | undefined,
              pct: payload.pct as number | undefined,
              overall_pct: payload.overall_pct as number | undefined,
              sources_total: payload.sources_total as number | undefined,
              sources_done: payload.sources_done as number | undefined,
              current_source: payload.current_source as string | undefined,
              eta_s: payload.eta_s as number | undefined,
              message: payload.message as string | undefined,
            },
            message: typeof payload.message === "string" ? payload.message : undefined,
          });
        }

        if (type === "job_started" || type === "job_queued") {
          void refreshActiveJob();
          return;
        }

        if (
          type === "job_completed" ||
          type === "job_partial" ||
          type === "job_failed" ||
          type === "job_cancelled"
        ) {
          const jobId = payload.job_id;
          const kind = payload.kind as string | undefined;
          if (typeof jobId === "number") {
            const status =
              type === "job_completed"
                ? "completed"
                : type === "job_partial"
                  ? "partial"
                  : type === "job_failed"
                    ? "failed"
                    : "cancelled";
            void handleTerminal(jobId, status, kind);
          }
          return;
        }

        if (type?.startsWith("job_")) {
          void refreshActiveJob();
        }
      } catch {
        /* ignore malformed */
      }
    };

    const unsubBroadcast = subscribeSseBroadcast(onPayload, (value) => {
      setJobEventsConnected(value);
    });

    const leader = isSseLeaderTab();
    if (!leader) {
      return () => {
        unsubBroadcast();
      };
    }

    // Same origin: the session cookie authenticates the stream, so no token goes in the URL.
    const es = new EventSource("/api/events");

    const forwardPayload = (raw: string, eventName?: string) => {
      publishSseMessage(raw, eventName);
      onPayload(raw, eventName);
    };

    es.onopen = () => {
      setJobEventsConnected(true);
      publishSseConnected(true);
    };
    es.onerror = () => {
      setJobEventsConnected(false);
      publishSseConnected(false);
    };

    for (const name of SSE_EVENT_TYPES) {
      es.addEventListener(name, (ev) => {
        const message = ev as MessageEvent<string>;
        forwardPayload(message.data, name);
      });
    }

    es.onmessage = (ev) => forwardPayload(ev.data);

    return () => {
      es.close();
      setJobEventsConnected(false);
      publishSseConnected(false);
      releaseSseLeader();
      unsubBroadcast();
    };
  }, [qc]);

  return children;
}
