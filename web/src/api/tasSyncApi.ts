import { api } from "@/api/client";
import type { ChangesPage, JobRecord, SourceRecord } from "@/api/generated/models";

export function fetchChanges(params: {
  limit?: number;
  offset?: number;
  run_id?: number;
  change_type?: string;
  source_id?: string;
  q?: string;
}): Promise<ChangesPage> {
  const search = new URLSearchParams();
  if (params.limit != null) search.set("limit", String(params.limit));
  if (params.offset != null) search.set("offset", String(params.offset));
  if (params.run_id != null) search.set("run_id", String(params.run_id));
  if (params.change_type) search.set("change_type", params.change_type);
  if (params.source_id) search.set("source_id", params.source_id);
  if (params.q) search.set("q", params.q);
  const qs = search.toString();
  return api(`/api/changes${qs ? `?${qs}` : ""}`);
}

export function fetchSources(): Promise<SourceRecord[]> {
  return api("/api/sources");
}

export function fetchJobs(limit = 50): Promise<JobRecord[]> {
  return api(`/api/jobs?limit=${limit}`);
}
