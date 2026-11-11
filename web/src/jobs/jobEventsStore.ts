export type JobProgress = {
  done?: number;
  total?: number;
  unit?: string;
  pct?: number;
  overall_pct?: number;
  sources_total?: number;
  sources_done?: number;
  current_source?: string;
  eta_s?: number;
  message?: string;
  phase_key?: string;
};

export type ActiveJob = {
  id: number;
  kind: string;
  status: string;
  message?: string;
  phase_key?: string;
  phase_index?: number;
  phase_count?: number;
  progress?: JobProgress;
  started_at?: string;
  finished_at?: string;
  error?: { code?: string; message?: string; hint?: string; retryable?: boolean };
  result?: Record<string, unknown>;
};

export type TerminalJobSnapshot = {
  id: number;
  kind: string;
  status: string;
  finished_at?: string;
  result?: Record<string, unknown>;
  error?: ActiveJob["error"];
};

type JobEventsState = {
  activeJob: ActiveJob | null;
  connected: boolean;
  lastTerminalJob: TerminalJobSnapshot | null;
  logTail: { jobId: number; lines: string[] };
};

let state: JobEventsState = {
  activeJob: null,
  connected: false,
  lastTerminalJob: null,
  logTail: { jobId: 0, lines: [] },
};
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

export function patchActiveJob(patch: Partial<ActiveJob>): void {
  const current = state.activeJob;
  if (!current) return;
  state = { ...state, activeJob: { ...current, ...patch } };
  emit();
}

export function setLastTerminalJob(job: TerminalJobSnapshot | null): void {
  state = { ...state, lastTerminalJob: job };
  emit();
}

export function appendJobLogLine(jobId: number, line: string): void {
  const prev = state.logTail;
  const base = prev.jobId === jobId ? prev.lines : [];
  const next = [...base, line].slice(-5);
  state = { ...state, logTail: { jobId, lines: next } };
  emit();
}
