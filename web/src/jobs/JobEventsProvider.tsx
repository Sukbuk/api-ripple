import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { api } from "@/api/client";
import { invalidateForJobEvent, type SsePayload } from "@/jobs/queryInvalidation";
import { setActiveJob, setJobEventsConnected } from "@/jobs/jobEventsStore";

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

async function refreshActiveJob(): Promise<void> {
  try {
    const data = await api<{ job: ActiveJob | null }>("/api/jobs/active");
    setActiveJob(data.job);
  } catch {
    setActiveJob(null);
  }
}

type ActiveJob = import("@/jobs/jobEventsStore").ActiveJob;

export default function JobEventsProvider({ children }: { children: React.ReactNode }) {
  const qc = useQueryClient();

  useEffect(() => {
    void refreshActiveJob();
  }, []);

  useEffect(() => {
    const es = new EventSource("/api/events");

    const onPayload = (raw: string) => {
      try {
        const payload = JSON.parse(raw) as SsePayload;
        if (payload.type === "snapshot") {
          const snap = payload as SsePayload & { job?: ActiveJob | null };
          setActiveJob(snap.job ?? null);
          return;
        }
        invalidateForJobEvent(qc, payload);
        if (payload.type?.startsWith("job_")) {
          void refreshActiveJob();
        }
      } catch {
        /* ignore malformed */
      }
    };

    es.onopen = () => setJobEventsConnected(true);
    es.onerror = () => setJobEventsConnected(false);

    for (const name of SSE_EVENT_TYPES) {
      es.addEventListener(name, (ev) => {
        const message = ev as MessageEvent<string>;
        onPayload(message.data);
      });
    }

    es.onmessage = (ev) => onPayload(ev.data);

    return () => {
      es.close();
      setJobEventsConnected(false);
    };
  }, [qc]);

  return children;
}
