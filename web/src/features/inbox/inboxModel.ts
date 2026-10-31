import type { InboxItem } from "@/api/endpoints";

export type WeaveRisk = "breaking" | "potential" | "compatible" | "docs" | "unknown";

const RISK_MAP: Record<string, WeaveRisk> = {
  breaking: "breaking",
  potential_breaking: "potential",
  non_breaking: "compatible",
  docs_only: "docs",
};

export function weaveRisk(technicalRisk: string): WeaveRisk {
  return RISK_MAP[technicalRisk] ?? "unknown";
}

/** The keys the inbox listens to (docs/plan/v4/33 section 6). */
export type InboxKey = "next" | "previous" | "save" | "reviewed" | "dismiss" | "insight" | "open";

const KEYS: Record<string, InboxKey> = {
  j: "next",
  k: "previous",
  s: "save",
  r: "reviewed",
  d: "dismiss",
  i: "insight",
  o: "open",
};

export function keyAction(event: { key: string; ctrlKey: boolean; metaKey: boolean; altKey: boolean }): InboxKey | null {
  if (event.ctrlKey || event.metaKey || event.altKey) return null;
  return KEYS[event.key.toLowerCase()] ?? null;
}

/** True when typing in a field, so a shortcut must not fire. */
export function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return true;
  // Dropdowns and menus use letters for type-ahead, so they own the keys while focused.
  return target.closest('[role="combobox"], [role="listbox"], [role="menu"], [role="option"]') !== null;
}

export function moveSelection(items: InboxItem[], currentId: number | null, step: 1 | -1): number | null {
  if (!items.length) return null;
  const index = items.findIndex((i) => i.id === currentId);
  if (index < 0) return items[0].id;
  const next = Math.min(items.length - 1, Math.max(0, index + step));
  return items[next].id;
}

/** The evidence sentence: a diff is shown only when both versions are stored. */
export function evidenceText(item: InboxItem): string {
  if (item.evidence_available && item.before_no && item.after_no) {
    return `Version ${item.before_no} to ${item.after_no}`;
  }
  return "Evidence unavailable";
}
