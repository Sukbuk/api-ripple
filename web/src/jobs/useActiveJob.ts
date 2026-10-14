import { useSyncExternalStore } from "react";
import { getJobEventsState, subscribeJobEvents } from "@/jobs/jobEventsStore";

export function useActiveJob() {
  return useSyncExternalStore(subscribeJobEvents, () => getJobEventsState().activeJob);
}

export function useJobEventsConnected() {
  return useSyncExternalStore(subscribeJobEvents, () => getJobEventsState().connected);
}

export function useLastTerminalJob() {
  return useSyncExternalStore(subscribeJobEvents, () => getJobEventsState().lastTerminalJob);
}

const EMPTY_LOG_TAIL: string[] = [];

export function useJobLogTail(jobId: number | undefined): string[] {
  return useSyncExternalStore(subscribeJobEvents, () => {
    const tail = getJobEventsState().logTail;
    if (!jobId || tail.jobId !== jobId) return EMPTY_LOG_TAIL;
    return tail.lines;
  });
}
