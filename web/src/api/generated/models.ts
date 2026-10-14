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

export type SourceRecord = {
  id: string;
  title: string;
  enabled: boolean;
  scope?: Record<string, unknown> | null;
};

export type JobRecord = {
  id: number;
  kind: string;
  status: string;
  message?: string | null;
  params?: Record<string, unknown>;
  run_id?: number | null;
};
