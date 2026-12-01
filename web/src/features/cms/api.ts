import { api, postJson } from "@/api/client";

export type BreakingChange = {
  sourceId: string;
  title: string;
  portalUrl: string;
  message: string;
};

export type SuggestedMapping = { sourceId: string; slug: string; snippet: string };

export type CmsSummary = {
  mode?: string;
  bundle?: { runId?: number; generatedAt?: string; manifestSha256?: string; counts?: Record<string, number> };
  diff?: { added?: string[]; changed?: string[]; unchanged?: string[]; orphaned?: string[] };
  changes?: { total?: number; byRisk?: Record<string, number>; breaking?: BreakingChange[] };
  reconciliation?: { unmapped?: string[]; missingRecord?: string[]; unhydrated?: string[] };
  suggestedMappings?: SuggestedMapping[];
  coverage?: { endpointRecords?: number; operations?: number };
  cms?: { branch?: string | null; head?: string | null; generatedDirty?: boolean | null; fingerprint?: string | null };
};

export type CmsRecord = {
  id: number;
  kind: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  bundle_run_id: number | null;
  manifest_sha256: string | null;
  files_added: number;
  files_changed: number;
  breaking_count: number;
  unmapped_count: number;
  acknowledged: boolean;
  summary: CmsSummary;
  pr_markdown: string;
  actor: string;
  error_code: string | null;
  error_message: string | null;
};

export type CmsStatus = {
  configured: boolean;
  busy: boolean;
  lastPreview: CmsRecord | null;
  lastPush: CmsRecord | null;
};

export type CmsHealth = { ok: boolean; checks: { name: string; ok: boolean; detail: string }[] };

export type CmsInbox = {
  unmapped: string[];
  missingRecord: string[];
  unhydrated: string[];
  breaking: BreakingChange[];
  suggestedMappings: SuggestedMapping[];
  generatedDirty: boolean | null;
};

export const fetchCmsStatus = () => api<CmsStatus>("/api/cms/status");
export const fetchCmsHealth = () => api<CmsHealth>("/api/cms/health");
export const fetchCmsInbox = () => api<CmsInbox>("/api/cms/inbox");
export const fetchCmsHistory = () => api<{ history: CmsRecord[] }>("/api/cms/history");

export const startCmsPreview = () => postJson<{ job?: { id: number } }>("/api/cms/preview", {});
export const startCmsPush = (acknowledge: boolean) =>
  postJson<{ job?: { id: number } }>("/api/cms/push", { acknowledge });
