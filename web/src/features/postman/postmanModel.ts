/** Postman builder state (A9): pure functions so the rules are testable without a browser. */
import type {
  PostmanEndpoint,
  PostmanItemState,
  PostmanSaved,
  PostmanSpec,
  PostmanVariableSpec,
} from "@/api/endpoints";

export const STEPS = ["endpoints", "settings", "review"] as const;
export type Step = (typeof STEPS)[number];

export const STEP_LABELS: Record<Step, string> = {
  endpoints: "Endpoints",
  settings: "Settings",
  review: "Review and download",
};

export const MAX_ITEMS = 1000;
export const MAX_NAME = 120;

export type BasketItem = PostmanEndpoint & {
  folder?: string;
  name?: string;
  state?: PostmanItemState;
};

export type Draft = {
  name: string;
  description: string;
  folder_strategy: PostmanSpec["folder_strategy"];
  auth: PostmanSpec["auth"];
  chain_ids: boolean;
  variables: PostmanVariableSpec[];
  items: BasketItem[];
};

export const EMPTY_DRAFT: Draft = {
  name: "",
  description: "",
  folder_strategy: "by_api_resource",
  auth: "auto",
  chain_ids: false,
  variables: [],
  items: [],
};

export const FOLDER_LABELS: Record<Draft["folder_strategy"], string> = {
  by_api_resource: "By API, then resource",
  by_api: "By API",
  flat: "No folders",
};

export const AUTH_LABELS: Record<Draft["auth"], string> = {
  auto: "Work it out from the endpoints",
  "2lo": "App token (2-legged) for everything",
  "3lo": "User token (3-legged) for everything",
  bearer_only: "A token I paste in myself",
};

export const AUTH_MODE_LABELS: Record<string, string> = {
  none: "No authentication",
  "3lo": "User token (3-legged), set up with Postman's OAuth 2.0 helper",
  "2lo": "App token (2-legged), fetched by a script",
  bearer_only: "A token you paste in",
  mixed: "Both: user token where needed, app token for the rest",
};

export function parseStep(value: string | null): Step {
  return (STEPS as readonly string[]).includes(value ?? "") ? (value as Step) : "endpoints";
}

/** Add the rows that are not in the basket yet (at the end), or take them out. */
export function toggleItems(items: BasketItem[], rows: PostmanEndpoint[], on: boolean): BasketItem[] {
  if (!on) {
    const drop = new Set(rows.map((r) => r.page_id));
    return items.filter((i) => !drop.has(i.page_id));
  }
  const have = new Set(items.map((i) => i.page_id));
  const added = rows.filter((r) => !have.has(r.page_id));
  return [...items, ...added].slice(0, MAX_ITEMS);
}

export function moveItem(items: BasketItem[], pageId: string, delta: -1 | 1): BasketItem[] {
  const from = items.findIndex((i) => i.page_id === pageId);
  const to = from + delta;
  if (from < 0 || to < 0 || to >= items.length) return items;
  const next = [...items];
  [next[from], next[to]] = [next[to]!, next[from]!];
  return next;
}

/** "none", "some" or "all" of the rows are in the basket (for the select-all checkbox). */
export function selectionOf(items: BasketItem[], rows: PostmanEndpoint[]): "none" | "some" | "all" {
  if (rows.length === 0) return "none";
  const have = new Set(items.map((i) => i.page_id));
  const n = rows.filter((r) => have.has(r.page_id)).length;
  return n === 0 ? "none" : n === rows.length ? "all" : "some";
}

export function toSpec(draft: Draft): PostmanSpec {
  return {
    name: draft.name.trim(),
    description: draft.description.trim(),
    folder_strategy: draft.folder_strategy,
    auth: draft.auth,
    chain_ids: draft.chain_ids,
    variables: draft.variables.map((v) => ({
      name: v.name,
      value: v.secret ? "" : v.value,
      secret: v.secret,
      description: v.description,
      rename_to: v.rename_to ? v.rename_to : null,
    })),
    items: draft.items.map((i) => ({
      page_id: i.page_id,
      folder: i.folder?.trim() ? i.folder.trim() : null,
      name: i.name?.trim() ? i.name.trim() : null,
    })),
  };
}

export function fromSaved(saved: PostmanSaved): Draft {
  return {
    name: saved.name,
    description: saved.description,
    folder_strategy: saved.folder_strategy,
    auth: saved.auth,
    chain_ids: saved.chain_ids,
    variables: saved.variables,
    items: saved.items.map((i) => {
      const page = saved.pages[i.page_id];
      return {
        page_id: i.page_id,
        source_id: page?.source_id ?? "",
        api_title: page?.api_title ?? null,
        title: page?.title ?? i.page_id,
        method: page?.method ?? null,
        path: page?.path ?? null,
        auth_context: page?.auth_context ?? null,
        scopes: page?.scopes ?? [],
        folder: i.folder ?? undefined,
        name: i.name ?? undefined,
        state: i.state,
      };
    }),
  };
}

/** Why the user cannot leave this step yet, or null. */
export function stepProblem(step: Step, draft: Draft): string | null {
  if (step === "endpoints" && draft.items.length === 0) return "Select at least one endpoint.";
  if (step === "settings") {
    if (!draft.name.trim()) return "Name the collection.";
    if (draft.name.trim().length > MAX_NAME) return `The name can be at most ${MAX_NAME} characters.`;
  }
  return null;
}

/** The first step that is not complete, so a deep link cannot skip ahead. */
export function furthestStep(draft: Draft): Step {
  if (stepProblem("endpoints", draft)) return "endpoints";
  if (stepProblem("settings", draft)) return "settings";
  return "review";
}

export function isDirty(draft: Draft, savedSpecJson: string): boolean {
  return JSON.stringify(toSpec(draft)) !== savedSpecJson;
}

const NAME_RE = /^[A-Za-z_][A-Za-z0-9_.-]*$/;
export const isVariableName = (name: string): boolean => NAME_RE.test(name);

/** Change one override, creating it when the variable has none yet; empty overrides are dropped. */
export function setVariable(
  variables: PostmanVariableSpec[],
  name: string,
  patch: Partial<Omit<PostmanVariableSpec, "name">>,
): PostmanVariableSpec[] {
  const current = variables.find((v) => v.name === name) ?? {
    name,
    value: "",
    secret: false,
    description: "",
    rename_to: null,
  };
  const next = { ...current, ...patch };
  const rest = variables.filter((v) => v.name !== name);
  const empty = !next.value && !next.secret && !next.description && !next.rename_to;
  return empty ? rest : [...rest, next].sort((a, b) => a.name.localeCompare(b.name));
}

export function removeVariable(variables: PostmanVariableSpec[], name: string): PostmanVariableSpec[] {
  return variables.filter((v) => v.name !== name);
}

/** Problems the server would raise for a new custom variable, found before asking it. */
export function customVariableProblem(name: string, taken: string[]): string | null {
  if (!name) return "Give the variable a name.";
  if (!isVariableName(name)) return "Use letters, digits, underscore, dot or hyphen, and start with a letter or underscore.";
  if (taken.includes(name)) return `There is already a variable called ${name}.`;
  return null;
}

/** Folder and request tree from a built collection, as plain rows for display. */
export type TreeRow = { depth: number; name: string; method?: string };
/** A folder or request in a built collection: folders have `item`, requests have `request`. */
export type TreeNode = { name: string; item?: TreeNode[]; request?: { method: string } };
export function treeRows(nodes: TreeNode[], depth = 0): TreeRow[] {
  const rows: TreeRow[] = [];
  for (const node of nodes) {
    rows.push({ depth, name: node.name, method: node.request?.method });
    if (node.item) {
      rows.push(...treeRows(node.item, depth + 1));
    }
  }
  return rows;
}

export function stateText(state: PostmanItemState | undefined): string | null {
  if (state === "changed") return "Changed since the last download";
  if (state === "missing") return "No longer in the documentation";
  return null;
}
