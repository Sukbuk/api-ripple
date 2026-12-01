import type { QueryClient } from "@tanstack/react-query";

export type SsePayload = {
  type?: string;
  job_id?: number;
  kind?: string;
  resources?: string[];
};

export function invalidateForJobEvent(qc: QueryClient, payload: SsePayload): void {
  const type = payload.type ?? "";
  const kind = payload.kind ?? "";

  if (type === "data_changed" && Array.isArray(payload.resources)) {
    for (const r of payload.resources) {
      if (r === "runs" || r === "changes" || r === "stats") qc.invalidateQueries({ queryKey: ["dashboard"] });
      if (r === "sources") qc.invalidateQueries({ queryKey: ["sources"] });
      if (r === "graph" || r === "ontology") {
        qc.invalidateQueries({ queryKey: ["graph"] });
        qc.invalidateQueries({ queryKey: ["ontology"] });
      }
      if (r === "health") qc.invalidateQueries({ queryKey: ["health"] });
      if (r === "cms") qc.invalidateQueries({ queryKey: ["cms"] });
      if (r === "vault") {
        qc.invalidateQueries({ queryKey: ["vault-tree"] });
        qc.invalidateQueries({ queryKey: ["vault-file"] });
        qc.invalidateQueries({ queryKey: ["vault-conflicts"] });
      }
    }
    return;
  }

  const terminal = new Set([
    "job_completed",
    "job_partial",
    "job_failed",
    "job_cancelled",
  ]);
  if (!terminal.has(type)) {
    if (type === "job_started" || type === "job_queued") {
      qc.invalidateQueries({ queryKey: ["jobs"] });
      qc.invalidateQueries({ queryKey: ["health"] });
    }
    return;
  }

  qc.invalidateQueries({ queryKey: ["jobs"] });
  qc.invalidateQueries({ queryKey: ["health"] });

  if (kind === "sync") {
    qc.invalidateQueries({ queryKey: ["dashboard"] });
    qc.invalidateQueries({ queryKey: ["changes"] });
    qc.invalidateQueries({ queryKey: ["sources"] });
    qc.invalidateQueries({ queryKey: ["source-stats"] });
    qc.invalidateQueries({ queryKey: ["vault-tree"] });
    qc.invalidateQueries({ queryKey: ["vault-file"] });
    qc.invalidateQueries({ queryKey: ["vault-conflicts"] });
  }
  if (kind === "graph_rebuild" || kind === "neo4j_sync" || kind === "export") {
    qc.invalidateQueries({ queryKey: ["graph"] });
    qc.invalidateQueries({ queryKey: ["ontology"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  }
  if (kind === "reparse") {
    qc.invalidateQueries({ queryKey: ["graph"] });
    qc.invalidateQueries({ queryKey: ["ontology"] });
  }
  if (kind === "cms_preview" || kind === "cms_push") {
    qc.invalidateQueries({ queryKey: ["cms"] });
  }
}
