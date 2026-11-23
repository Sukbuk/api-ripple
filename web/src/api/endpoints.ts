import { api, patchJson, postJson, putJson } from "@/api/client";
import type {
  PostmanEndpointPage,
  PostmanListRow,
  PostmanPreview,
  PostmanSaved,
  PostmanSpec,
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
  include_baseline?: boolean;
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
  if (params.include_baseline) search.set("include_baseline", "true");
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

export type InboxEvidence = {
  change_id: number;
  evidence_available: boolean;
  before_text: string;
  after_text: string;
  unified_diff: string;
  mode: string;
};

export function fetchInboxEvidence(changeId: number): Promise<InboxEvidence> {
  return api(`/api/inbox/${changeId}/evidence`);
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
  note_path: string | null;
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

export type {
  PostmanEndpoint,
  PostmanEndpointPage,
  PostmanItemState,
  PostmanListRow,
  PostmanPreview,
  PostmanSaved,
  PostmanSpec,
  PostmanVariableRow,
  PostmanVariableSpec,
} from "@/api/generated/models";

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

export type CoachingSlide = {
  role: string;
  title: string;
  bullets?: string[];
  code_block?: string;
  gap?: boolean;
};

export type CoachingBriefPayload = {
  audience?: string;
  learner_level?: string;
  goal: string;
  session_minutes?: number;
  language?: string;
  detail?: string;
  page_ids: string[];
  postman_collection_id?: number | null;
  source_id?: string;
};

export function fetchCoachingTemplates(): Promise<{ items: Array<{ id: number; name: string }> }> {
  return api("/api/coaching/templates");
}

export function fetchCoachingDecks(): Promise<{ items: Array<{ id: number; name: string; updated_at: string }> }> {
  return api("/api/coaching/decks");
}

export function fetchCoachingDeck(id: number): Promise<{ deck: { id: number; name: string; brief: CoachingBriefPayload; outline: CoachingSlide[]; template_profile_id: number | null } }> {
  return api(`/api/coaching/decks/${id}`);
}

export function previewCoachingOutline(body: { brief: CoachingBriefPayload }): Promise<{ outline: CoachingSlide[] }> {
  return postJson("/api/coaching/outline", body);
}

export function saveCoachingDeck(body: {
  name: string;
  brief: CoachingBriefPayload;
  outline: CoachingSlide[];
  template_profile_id: number | null;
  deck_id: number | null;
}): Promise<{ deck: { id: number } }> {
  return postJson("/api/coaching/decks", body);
}

export async function uploadCoachingTemplate(file: File, name: string): Promise<void> {
  const data = new FormData();
  data.append("file", file);
  data.append("name", name);
  const res = await fetch("/api/coaching/templates", { method: "POST", body: data });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || "Upload failed");
  }
}

export function coachingDeckExportUrl(id: number, part: "pptx" | "zip" = "pptx"): string {
  return `/api/coaching/decks/${id}/export?part=${part}`;
}
