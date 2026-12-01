const KIND_LABELS: Record<string, string> = {
  sync: "Sync",
  reparse: "Re-process pages",
  graph_rebuild: "Rebuild knowledge graph",
  neo4j_sync: "Publish to Neo4j",
  export: "Export",
  cms_preview: "Preview CMS update",
  cms_push: "Push to CMS",
};

const PHASE_LABELS: Record<string, string> = {
  discover: "Discover sources",
  fetch: "Fetch pages",
  parse_render: "Parse & render",
  sdk: "SDK repos",
  swap: "Vault swap",
  graph: "Update graph",
  reparse: "Re-process",
  project: "Project entities",
  metrics: "PageRank",
  load: "Load graph",
  index: "Search index",
  neo4j: "Neo4j",
  connect: "Connect",
  constraints: "Constraints",
  nodes: "Push nodes",
  edges: "Push edges",
  prune: "Prune",
  collect: "Collect",
  write: "Write file",
  produce: "Read the store",
  verify: "Verify the bundle",
  stage: "Stage the diff",
  apply: "Write into the CMS",
  finalize: "Finish",
};

export const JOB_PHASES: Record<string, string[]> = {
  sync: ["discover", "fetch", "parse_render", "sdk", "swap", "graph"],
  reparse: ["reparse"],
  graph_rebuild: ["project", "metrics", "load", "index", "neo4j"],
  neo4j_sync: ["connect", "constraints", "nodes", "edges", "prune"],
  export: ["collect", "write"],
  cms_preview: ["produce", "verify", "stage"],
  cms_push: ["verify", "apply", "finalize"],
};

export function jobKindLabel(kind: string): string {
  return KIND_LABELS[kind] ?? kind.replace(/_/g, " ");
}

export function jobPhaseLabel(phaseKey: string | undefined): string {
  if (!phaseKey) return "—";
  return PHASE_LABELS[phaseKey] ?? phaseKey.replace(/_/g, " ");
}

export function formatJobProgress(progress?: {
  done?: number;
  total?: number;
  unit?: string;
  pct?: number;
}): string {
  if (!progress) return "";
  const { done, total, pct } = progress;
  if (typeof done === "number" && typeof total === "number" && total > 0) {
    const p = pct ?? Math.round((100 * done) / total);
    return `${done.toLocaleString()}/${total.toLocaleString()} · ${p}%`;
  }
  if (typeof pct === "number") return `${pct}%`;
  return "";
}
