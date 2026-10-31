import type { InboxGroup, InboxItem, RuleKey, WatchlistRules } from "@/api/endpoints";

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
  return target.closest('[role="combobox"], [role="listbox"], [role="menu"], [role="option"], [role="dialog"], [role="alertdialog"]') !== null;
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

// -- Watchlist rules -----------------------------------------------------------------------

export const SELECTOR_KEYS: RuleKey[] = ["domains", "sources", "page_keys", "tags"];
export const FILTER_KEYS: RuleKey[] = ["path_prefixes", "methods", "scopes", "risks", "ops"];

export const RULE_LABELS: Record<RuleKey, { label: string; help: string }> = {
  domains: { label: "Domains", help: "Domain ids, separated by commas." },
  sources: { label: "Sources", help: "Source ids, separated by commas." },
  page_keys: { label: "Pages", help: "Page keys, separated by commas." },
  tags: { label: "Domain tags", help: "Tags on a domain, separated by commas." },
  path_prefixes: { label: "Path prefixes", help: "For example /data/v1, separated by commas." },
  methods: { label: "HTTP methods", help: "For example GET, POST." },
  scopes: { label: "OAuth scopes", help: "For example data:read." },
  risks: {
    label: "Risks",
    help: "breaking, potential_breaking, non_breaking, docs_only or unknown.",
  },
  ops: { label: "Operations", help: "added, modified, removed or info." },
};

export function parseTokens(text: string): string[] {
  return [...new Set(text.split(/[\n,]/).map((t) => t.trim()).filter(Boolean))];
}

export function formatTokens(values: string[] | undefined): string {
  return (values ?? []).join(", ");
}

export type RuleDraft = Record<RuleKey, string>;

export function draftFromRules(rules: Partial<WatchlistRules> | undefined): RuleDraft {
  const out = {} as RuleDraft;
  for (const key of [...SELECTOR_KEYS, ...FILTER_KEYS]) out[key] = formatTokens(rules?.[key]);
  return out;
}

export function rulesFromDraft(draft: RuleDraft): Partial<WatchlistRules> {
  const out: Partial<WatchlistRules> = {};
  for (const key of [...SELECTOR_KEYS, ...FILTER_KEYS]) out[key] = parseTokens(draft[key]);
  return out;
}

/** A watchlist with no rule matches nothing, so the editor refuses to save one. */
export function hasAnyRule(draft: RuleDraft): boolean {
  return Object.values(draft).some((v) => parseTokens(v).length > 0);
}

// -- Groups and mutes ----------------------------------------------------------------------

const RISK_PHRASE: Record<string, string> = {
  breaking: "breaking",
  potential_breaking: "may-break",
  non_breaking: "compatible",
  docs_only: "docs",
  unknown: "unclassified",
};

export function groupTitle(group: InboxGroup): string {
  const noun = group.count === 1 ? "change" : "changes";
  const where = group.source_id ? ` in ${group.source_id}` : "";
  return `${group.count} ${RISK_PHRASE[group.technical_risk] ?? "unclassified"} ${group.change_type} ${noun}${where}`;
}

export function groupSummary(group: InboxGroup): string {
  return `Run ${group.run_id}, ${group.pages} ${group.pages === 1 ? "page" : "pages"}`;
}

export function muteExpiry(expiresAt: string): string {
  return expiresAt.slice(0, 10);
}

export function muteScopeLabel(kind: string): string {
  return { page_key: "Page", entity_ref: "Entity", rule: "Rule" }[kind] ?? kind;
}
