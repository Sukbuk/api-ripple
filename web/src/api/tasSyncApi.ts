import { api, postJson, putJson } from "@/api/client";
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

export type { ChangeRecord };
