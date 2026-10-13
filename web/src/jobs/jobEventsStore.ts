export type ActiveJob = {
  id: number;
  kind: string;
  status: string;
  message?: string;
  phase_key?: string;
  progress?: Record<string, unknown>;
};

type JobEventsState = {
  activeJob: ActiveJob | null;
  connected: boolean;
};

let state: JobEventsState = { activeJob: null, connected: false };
const listeners = new Set<() => void>();

function emit(): void {
  listeners.forEach((l) => l());
}

export function getJobEventsState(): JobEventsState {
  return state;
}

export function subscribeJobEvents(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function setJobEventsConnected(connected: boolean): void {
  state = { ...state, connected };
  emit();
}

export function setActiveJob(job: ActiveJob | null): void {
  state = { ...state, activeJob: job };
  emit();
}
