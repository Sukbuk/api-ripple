import { api, patchJson, postJson, putJson } from "@/api/client";
import type {
  ChangeRecord,
  ChangesPage,
  ChangesSummary,
  JobRecord,
  PageVersionDiff,
  PageVersions,
  ResolveTargetResponse,
  SourceRecord,
  VaultConflictList,
  VaultFile,
  VaultTreeResponse,
} from "@/api/generated/models";

export function fetchChanges(params: {
  limit?: number;
  offset?: number;
  run_id?: number;
  from_run?: number;
  to_run?: number;
  change_type?: string;
  source_id?: string;
  severity?: string;
  q?: string;
}): Promise<ChangesPage> {
  const search = new URLSearchParams();
  if (params.limit != null) search.set("limit", String(params.limit));
  if (params.offset != null) search.set("offset", String(params.offset));
  if (params.run_id != null) search.set("run_id", String(params.run_id));
  if (params.from_run != null) search.set("from_run", String(params.from_run));
  if (params.to_run != null) search.set("to_run", String(params.to_run));
  if (params.change_type) search.set("change_type", params.change_type);
  if (params.source_id) search.set("source_id", params.source_id);
  if (params.severity) search.set("severity", params.severity);
  if (params.q) search.set("q", params.q);
  const qs = search.toString();
  return api(`/api/changes${qs ? `?${qs}` : ""}`);
}

export function fetchChangesSummary(from_run?: number, to_run?: number): Promise<ChangesSummary> {
  const search = new URLSearchParams();
  if (from_run != null) search.set("from_run", String(from_run));
  if (to_run != null) search.set("to_run", String(to_run));
  const qs = search.toString();
  return api(`/api/changes/summary${qs ? `?${qs}` : ""}`);
}

export function fetchChangeRuns(limit = 30): Promise<{ id: number; started_at: string; status: string }[]> {
  return api(`/api/changes/runs?limit=${limit}`);
}

export function fetchPageVersions(pageId: string, limit = 50): Promise<PageVersions> {
  return api(`/api/changes/versions?page_id=${encodeURIComponent(pageId)}&limit=${limit}`);
}

export function fetchVersionDiff(
  pageId: string,
  fromVersion: number,
  toVersion: number,
): Promise<PageVersionDiff> {
  const sp = new URLSearchParams({
    page_id: pageId,
    from_version: String(fromVersion),
    to_version: String(toVersion),
  });
  return api(`/api/changes/diff?${sp.toString()}`);
}

export function fetchSources(): Promise<SourceRecord[]> {
  return api("/api/sources");
}

export function fetchSourceStats(): Promise<
  { source_id: string; pages: number; endpoints: number; title?: string; enabled?: boolean }[]
> {
  return api("/api/sources/stats");
}

export function fetchJobs(limit = 50): Promise<JobRecord[]> {
  return api(`/api/jobs?limit=${limit}`);
}

export function resolveTarget(url: string): Promise<ResolveTargetResponse> {
  return postJson("/api/targets/resolve", { url });
}

export function fetchVaultTree(
  path = "",
  depth = 1,
  offset = 0,
  limit = 200,
): Promise<VaultTreeResponse> {
  const sp = new URLSearchParams({
    depth: String(depth),
    offset: String(offset),
    limit: String(limit),
  });
  if (path) sp.set("path", path);
  return api(`/api/vault/tree?${sp.toString()}`);
}

export function fetchVaultFile(path: string): Promise<VaultFile> {
  return api(`/api/vault/file?path=${encodeURIComponent(path)}`);
}

export function putVaultFile(path: string, content: string, ifMatch?: string): Promise<{ path: string; etag: string }> {
  return putJson("/api/vault/file", { path, content, if_match: ifMatch });
}

export function fetchVaultConflicts(): Promise<VaultConflictList> {
  return api("/api/vault/conflicts");
}

export function createVaultFile(path: string, content = "# New note\n\n"): Promise<{ path: string; etag: string }> {
  return postJson("/api/vault/file", { path, content });
}

export function moveVaultFile(
  fromPath: string,
  toPath: string,
  rewriteLinks = true,
): Promise<{ path: string; rewritten_notes: string[] }> {
  return patchJson("/api/vault/file", {
    from_path: fromPath,
    to_path: toPath,
    rewrite_links: rewriteLinks,
  });
}

export function deleteVaultFile(path: string, ifMatch?: string): Promise<{ trash_key: string; original_path: string }> {
  const headers = ifMatch ? { "If-Match": ifMatch } : undefined;
  return api(`/api/vault/file?path=${encodeURIComponent(path)}`, {
    method: "DELETE",
    headers,
  });
}

export function createVaultFolder(parentPath: string, name: string): Promise<{ path: string }> {
  return postJson("/api/vault/folder", { path: parentPath, name });
}

export function restoreVaultTrash(trashKey: string, originalPath: string): Promise<{ path: string }> {
  return postJson("/api/vault/trash/restore", { trash_key: trashKey, original_path: originalPath });
}

export type { ChangeRecord };

// -- Review inbox (A6) ---------------------------------------------------------------------

export type InboxItem = {
  id: number;
  run_id: number;
  page_key: string;
  page_id: string | null;
  change_type: string;
  display_name: string | null;
  portal_url: string | null;
  source_id: string | null;
  operation: string | null;
  technical_risk: string;
  risk_label: string;
  risk_basis: string | null;
  detector: string | null;
  review_status: string;
  review_reason: string | null;
  insight_note: string | null;
  before_no: number | null;
  after_no: number | null;
  evidence_available: boolean;
  detail: { message?: string | null; path?: string | null };
};

export type InboxPage = { items: InboxItem[]; total: number; limit: number; offset: number };
export type Watchlist = { id: number; name: string; unread: number };

export function fetchInbox(params: {
  status: string;
  risk?: string;
  source_id?: string;
  run_id?: number;
  watchlist_id?: number;
  limit?: number;
}): Promise<InboxPage> {
  const search = new URLSearchParams({ status: params.status, limit: String(params.limit ?? 100) });
  if (params.risk) search.set("risk", params.risk);
  if (params.source_id) search.set("source_id", params.source_id);
  if (params.run_id != null) search.set("run_id", String(params.run_id));
  if (params.watchlist_id != null) search.set("watchlist_id", String(params.watchlist_id));
  return api(`/api/inbox?${search.toString()}`);
}

export function fetchWatchlists(): Promise<{ items: Watchlist[] }> {
  return api("/api/watchlists");
}

export function reviewChanges(
  ids: number[],
  status: string,
  reason?: string,
): Promise<{ updated: number; previous: Record<string, string> }> {
  return postJson("/api/inbox/review", { ids, status, reason });
}

export function undoReview(previous: Record<string, string>): Promise<{ restored: number }> {
  return postJson("/api/inbox/undo", { previous });
}

export function muteChange(pageKey: string, days: number): Promise<{ id: number; expires_at: string }> {
  return postJson("/api/inbox/mutes", { scope_kind: "page_key", scope_value: pageKey, days });
}

export function createInsight(changeIds: number[], title: string): Promise<{ path: string }> {
  return postJson("/api/insights", { change_ids: changeIds, title });
}

// -- Inbox: watchlists, groups, mutes (A6) -------------------------------------------------

export const RULE_KEYS = [
  "domains",
  "sources",
  "page_keys",
  "tags",
  "path_prefixes",
  "methods",
  "scopes",
  "risks",
  "ops",
] as const;
export type RuleKey = (typeof RULE_KEYS)[number];
export type WatchlistRules = Record<RuleKey, string[]>;
export type WatchlistFull = {
  id: number;
  name: string;
  notes: string;
  rules: WatchlistRules;
  unread: number;
};
export type InboxGroup = {
  run_id: number;
  source_id: string | null;
  change_type: string;
  technical_risk: string;
  count: number;
  pages: number;
  first_id: number;
  last_id: number;
};
export type ChangeMute = {
  id: number;
  scope_kind: string;
  scope_value: string;
  reason: string;
  expires_at: string;
};

export function fetchWatchlistsFull(): Promise<{ items: WatchlistFull[] }> {
  return api("/api/watchlists");
}

export function createWatchlist(name: string, rules: Partial<WatchlistRules>, notes = ""): Promise<WatchlistFull> {
  return postJson("/api/watchlists", { name, rules, notes });
}

export function updateWatchlist(
  id: number,
  patch: { name?: string; rules?: Partial<WatchlistRules>; notes?: string },
): Promise<WatchlistFull> {
  return patchJson(`/api/watchlists/${id}`, patch);
}

export function deleteWatchlist(id: number): Promise<void> {
  return api(`/api/watchlists/${id}`, { method: "DELETE" });
}

export function markWatchlistSeen(id: number): Promise<void> {
  return postJson(`/api/watchlists/${id}/seen`);
}

export function fetchInboxGroups(status: string): Promise<{ groups: InboxGroup[] }> {
  return api(`/api/inbox/groups?status=${encodeURIComponent(status)}`);
}

export function fetchMutes(): Promise<{ items: ChangeMute[] }> {
  return api("/api/inbox/mutes");
}

export function deleteMute(id: number): Promise<void> {
  return api(`/api/inbox/mutes/${id}`, { method: "DELETE" });
}

// -- Postman collection builder (A9) -------------------------------------------------------

export type PostmanEndpoint = {
  page_id: string;
  source_id: string;
  api_title: string | null;
  title: string | null;
  method: string | null;
  path: string | null;
  auth_context: string | null;
  scopes: string[];
};
export type PostmanEndpointPage = {
  items: PostmanEndpoint[];
  total: number;
  limit: number;
  offset: number;
};
export type PostmanItemState = "ok" | "changed" | "missing";
export type PostmanVariableSpec = {
  name: string;
  value: string;
  secret: boolean;
  description: string;
  rename_to: string | null;
};
export type PostmanSpec = {
  name: string;
  description: string;
  folder_strategy: "by_api_resource" | "by_api" | "flat";
  auth: "auto" | "2lo" | "3lo" | "bearer_only";
  variables: PostmanVariableSpec[];
  items: { page_id: string; folder: string | null; name: string | null }[];
};
export type PostmanSaved = Omit<PostmanSpec, "items"> & {
  id: number;
  created_at: string;
  updated_at: string;
  last_exported_at: string | null;
  items: (PostmanSpec["items"][number] & { state: PostmanItemState })[];
  pages: Record<string, PostmanEndpoint>;
};
export type PostmanListRow = {
  id: number;
  name: string;
  description: string;
  updated_at: string;
  last_exported_at: string | null;
  items: number;
  changed: number;
  missing: number;
};
export type PostmanVariableRow = {
  name: string;
  value: string;
  secret: boolean;
  description: string;
  used_by: number;
  custom: boolean;
};
export type PostmanFolderNode = {
  name: string;
  item?: PostmanFolderNode[];
  request?: { method: string };
};
export type PostmanPreview = {
  collection: { info: { name: string }; item: PostmanFolderNode[] } & Record<string, unknown>;
  environment: Record<string, unknown>;
  warnings: string[];
  missing: string[];
  summary: {
    requests: number;
    folders: number;
    auth_mode: "none" | "3lo" | "2lo" | "bearer_only" | "mixed";
    scopes_2lo: string[];
    scopes_3lo: string[];
    variables: PostmanVariableRow[];
  };
};

export function fetchPostmanEndpoints(params: {
  q?: string;
  source_id?: string;
  method?: string;
  auth?: string;
  limit?: number;
  offset?: number;
}): Promise<PostmanEndpointPage> {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  return api(`/api/postman/endpoints?${search.toString()}`);
}

export function fetchPostmanCollections(): Promise<{ items: PostmanListRow[] }> {
  return api("/api/postman/collections");
}

export function fetchPostmanCollection(id: number): Promise<PostmanSaved> {
  return api(`/api/postman/collections/${id}`);
}

export function createPostmanCollection(spec: PostmanSpec): Promise<PostmanSaved> {
  return postJson("/api/postman/collections", spec);
}

export function updatePostmanCollection(id: number, spec: PostmanSpec): Promise<PostmanSaved> {
  return putJson(`/api/postman/collections/${id}`, spec);
}

export function deletePostmanCollection(id: number): Promise<void> {
  return api(`/api/postman/collections/${id}`, { method: "DELETE" });
}

export function previewPostman(spec: PostmanSpec, collectionId: number | null): Promise<PostmanPreview> {
  return postJson("/api/postman/preview", { spec, collection_id: collectionId });
}

export function postmanExportUrl(id: number, part: "zip" | "collection" | "environment" = "zip"): string {
  return `/api/postman/collections/${id}/export?part=${part}`;
}
