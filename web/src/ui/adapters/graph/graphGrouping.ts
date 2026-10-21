export type GraphGroupBy = "none" | "api" | "category" | "type";

export type GraphNode = {
  id: string;
  type: string;
  label: string;
  api_id?: string | null;
  category?: string;
  props?: Record<string, unknown>;
};

export type GraphEdge = {
  id: string;
  type: string;
  source: string;
  target: string;
};

export type CyElement = { data: Record<string, unknown> };

export function groupKey(node: GraphNode, groupBy: GraphGroupBy): string | null {
  if (groupBy === "none") return null;
  if (groupBy === "api") return node.api_id ?? "unknown";
  if (groupBy === "category") return node.category ?? "General";
  return node.type;
}

export function buildCompoundElements(
  nodes: GraphNode[],
  edges: GraphEdge[],
  groupBy: GraphGroupBy,
  collapsed: Set<string>,
): { nodes: CyElement[]; edges: CyElement[] } {
  if (groupBy === "none") {
    return {
      nodes: nodes.map((n) => ({ data: { id: n.id, label: n.label, nodeType: n.type, ...n } })),
      edges: edges.map((e) => ({
        data: { id: e.id, source: e.source, target: e.target, label: e.type },
      })),
    };
  }
  const cyNodes: CyElement[] = [];
  const parentIds = new Set<string>();
  for (const n of nodes) {
    const key = groupKey(n, groupBy) ?? "other";
    const parentId = `group:${groupBy}:${key}`;
    if (!parentIds.has(parentId)) {
      parentIds.add(parentId);
      const isCollapsed = collapsed.has(parentId);
      cyNodes.push({
        data: {
          id: parentId,
          label: isCollapsed ? `${key} (${countGroup(nodes, groupBy, key)})` : key,
          isGroup: true,
        },
      });
    }
    if (!collapsed.has(parentId)) {
      cyNodes.push({
        data: { id: n.id, label: n.label, parent: parentId, nodeType: n.type, ...n },
      });
    }
  }
  const visibleIds = new Set(cyNodes.map((n) => String(n.data.id)));
  const cyEdges = edges
    .filter((e) => visibleIds.has(e.source) && visibleIds.has(e.target))
    .map((e) => ({ data: { id: e.id, source: e.source, target: e.target, label: e.type } }));
  return { nodes: cyNodes, edges: cyEdges };
}

function countGroup(nodes: GraphNode[], groupBy: GraphGroupBy, key: string): number {
  return nodes.filter((n) => groupKey(n, groupBy) === key).length;
}
