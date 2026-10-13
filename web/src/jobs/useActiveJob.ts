import { useSyncExternalStore } from "react";
import { getJobEventsState, subscribeJobEvents } from "@/jobs/jobEventsStore";

export function useActiveJob() {
  return useSyncExternalStore(subscribeJobEvents, () => getJobEventsState().activeJob);
}

export function useJobEventsConnected() {
  return useSyncExternalStore(subscribeJobEvents, () => getJobEventsState().connected);
}
