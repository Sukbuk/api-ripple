/** Hand-maintained API models aligned with FastAPI (regenerate via `npm run generate:api`). */

export type ChangeDetail = {
  message?: string;
  severity?: string;
  path?: string;
  before?: unknown;
  after?: unknown;
  event?: string;
  origin?: string;
};

export type ChangeRecord = {
  id: number;
  run_id: number;
  page_key: string;
  page_id?: string | null;
  note_path?: string | null;
  change_type: string;
  detail: ChangeDetail;
  display_name?: string | null;
  portal_url?: string | null;
  source_id?: string | null;
  run_started_at?: string | null;
  run_finished_at?: string | null;
};

export type ChangesPage = {
  items: ChangeRecord[];
  total: number;
  limit: number;
  offset: number;
};

export type ChangesSummary = {
  total: number;
  by_category: Record<string, number>;
  by_severity: Record<string, number>;
  from_run_id?: number | null;
  to_run_id?: number | null;
};

export type PageVersion = {
  id: number;
  page_id: string;
  version_no: number;
  run_id?: number | null;
  created_at?: string | null;
};

export type PageVersions = {
  page_id: string;
  versions: PageVersion[];
};

export type PageVersionDiff = {
  page_id: string;
  from_version: number;
  to_version: number;
  unified_diff: string;
  markdown_before: string;
  markdown_after: string;
};

export type SourceRecord = {
  id: string;
  title: string;
  enabled: boolean;
  scope?: Record<string, unknown> | null;
};

export type ResolveTargetResponse = {
  source_id: string;
  title: string;
  scope_kind: string;
  node_path: string;
  page_count: number;
  preview: { title?: string; page_key?: string }[];
  scope: Record<string, unknown>;
};

export type JobRecord = {
  id: number;
  kind: string;
  status: string;
  message?: string | null;
  params?: Record<string, unknown>;
  run_id?: number | null;
  result?: Record<string, unknown> | null;
};

export type VaultTreeNode = {
  id: string;
  path: string;
  label: string;
  kind: string;
  owner?: string;
  page_id?: string | null;
  openable?: boolean;
  size?: number | null;
  children?: VaultTreeNode[] | null;
};

export type VaultTreeResponse = {
  path: string;
  nodes: VaultTreeNode[];
  total: number;
  next_offset: number | null;
  truncated?: boolean;
};

export type VaultResolvedLink = {
  raw: string;
  path: string | null;
};

export type VaultFile = {
  path: string;
  content: string;
  etag: string;
  owner: string;
  page_id?: string | null;
  frontmatter: Record<string, unknown>;
  generated: string;
  user_region: string;
  has_markers: boolean;
  links?: VaultResolvedLink[];
  backlinks?: string[];
  backlinks_count?: number;
  generated_range?: { start: number; end: number } | null;
};

export type VaultConflictList = {
  items: {
    id: number;
    note_path: string;
    page_id?: string | null;
    detected_at: string;
    saved_path: string;
    resolved: number;
  }[];
};
