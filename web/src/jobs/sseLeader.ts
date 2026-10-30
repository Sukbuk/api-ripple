import { SSE_CHANNEL, STORAGE_KEYS, TAB_ID_KEY } from "@/brand";
const LEADER_KEY = STORAGE_KEYS.sseLeaderTab.key;

type LeaderMessage =
  | { type: "payload"; raw: string; eventName?: string }
  | { type: "connected"; value: boolean };

let channel: BroadcastChannel | null = null;

function getTabId(): string {
  const key = TAB_ID_KEY;
  let id = sessionStorage.getItem(key);
  if (!id) {
    id = crypto.randomUUID();
    sessionStorage.setItem(key, id);
  }
  return id;
}

function getChannel(): BroadcastChannel | null {
  if (typeof BroadcastChannel === "undefined") {
    return null;
  }
  if (!channel) {
    channel = new BroadcastChannel(SSE_CHANNEL);
  }
  return channel;
}

/** One browser keeps the EventSource; other tabs listen on BroadcastChannel. */
export function isSseLeaderTab(): boolean {
  if (typeof localStorage === "undefined") {
    return true;
  }
  const tabId = getTabId();
  const leader = localStorage.getItem(LEADER_KEY);
  if (!leader) {
    localStorage.setItem(LEADER_KEY, tabId);
    return true;
  }
  return leader === tabId;
}

export function releaseSseLeader(): void {
  if (typeof localStorage === "undefined") {
    return;
  }
  if (localStorage.getItem(LEADER_KEY) === getTabId()) {
    localStorage.removeItem(LEADER_KEY);
  }
}

export function publishSseMessage(raw: string, eventName?: string): void {
  getChannel()?.postMessage({ type: "payload", raw, eventName } satisfies LeaderMessage);
}

export function publishSseConnected(value: boolean): void {
  getChannel()?.postMessage({ type: "connected", value } satisfies LeaderMessage);
}

export function subscribeSseBroadcast(
  onPayload: (raw: string, eventName?: string) => void,
  onConnected: (value: boolean) => void,
): () => void {
  const bc = getChannel();
  if (!bc) {
    return () => undefined;
  }
  const handler = (ev: MessageEvent<LeaderMessage>) => {
    const msg = ev.data;
    if (!msg || typeof msg !== "object") {
      return;
    }
    if (msg.type === "payload") {
      onPayload(msg.raw, msg.eventName);
    }
    if (msg.type === "connected") {
      onConnected(msg.value);
    }
  };
  bc.addEventListener("message", handler);
  return () => bc.removeEventListener("message", handler);
}
