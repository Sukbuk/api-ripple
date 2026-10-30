import { STORAGE_KEYS } from "@/brand";
const STORAGE_KEY = STORAGE_KEYS.overviewAlertsDismissed.key;

function readDismissedKeys(): string[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    return Array.isArray(parsed) ? parsed.filter((k): k is string => typeof k === "string") : [];
  } catch {
    return [];
  }
}

export function isOverviewAlertDismissed(alertKey: string): boolean {
  return readDismissedKeys().includes(alertKey);
}

export function dismissOverviewAlert(alertKey: string): void {
  try {
    const keys = readDismissedKeys();
    if (keys.includes(alertKey)) return;
    localStorage.setItem(STORAGE_KEY, JSON.stringify([...keys, alertKey]));
  } catch {
    /* ignore */
  }
}

export function loadOverviewAlertDismissedKeys(): string[] {
  return readDismissedKeys();
}
