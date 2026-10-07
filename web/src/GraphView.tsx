import { useEffect, useRef } from "react";
import Graph from "graphology";
import type { Attributes } from "graphology-types";
import forceAtlas2 from "graphology-layout-forceatlas2";
import Sigma from "sigma";

type GraphPayload = {
  nodes: { id: string; type: string; label: string }[];
  edges: { id: string; source: string; target: string; type: string }[];
};

const COLORS: Record<string, string> = {
  Api: "#4e9eff",
  Endpoint: "#7ee787",
  Scope: "#f778ba",
  Guide: "#d2a8ff",
  StatusCode: "#ffa657",
  ExternalRef: "#8b949e",
};

function seedCircularLayout(graph: Graph<Attributes, Attributes, Attributes>) {
  const n = graph.order;
  let i = 0;
  graph.forEachNode((node) => {
    const angle = (2 * Math.PI * i) / Math.max(1, n);
    const r = 50 + (i % 7) * 8;
    graph.setNodeAttribute(node, "x", Math.cos(angle) * r);
    graph.setNodeAttribute(node, "y", Math.sin(angle) * r);
    i += 1;
  });
}

function ensureFinitePositions(graph: Graph<Attributes, Attributes, Attributes>) {
  graph.forEachNode((node) => {
    const x = graph.getNodeAttribute(node, "x");
    const y = graph.getNodeAttribute(node, "y");
    if (!Number.isFinite(x) || !Number.isFinite(y)) {
      graph.setNodeAttribute(node, "x", (Math.random() - 0.5) * 200);
      graph.setNodeAttribute(node, "y", (Math.random() - 0.5) * 200);
    }
  });
}

export default function GraphView({ data }: { data: GraphPayload | null }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const sigmaRef = useRef<Sigma | null>(null);

  useEffect(() => {
    if (!containerRef.current || !data) return;
    // Allow parallel edges (same node pair, different relation types / contexts).
    const graph = new Graph({ multi: true });
    for (const node of data.nodes) {
      if (graph.hasNode(node.id)) continue;
      graph.addNode(node.id, {
        label: node.label,
        size: node.type === "Api" ? 8 : 4,
        color: COLORS[node.type] ?? "#c9d1d9",
      });
    }
    for (const edge of data.edges) {
      if (
        graph.hasNode(edge.source) &&
        graph.hasNode(edge.target) &&
        !graph.hasEdge(edge.id)
      ) {
        try {
          graph.addEdgeWithKey(edge.id, edge.source, edge.target, {
            size: 0.5,
            color: "#3d444d",
            // Sigma reserves `type` for its edge renderer programs (line, arrow, etc.).
            relation: edge.type,
          });
        } catch {
          // Skip malformed or duplicate-key edges from partial API payloads.
        }
      }
    }
    if (graph.order === 0) {
      sigmaRef.current?.kill();
      sigmaRef.current = null;
      return;
    }

    seedCircularLayout(graph);
    if (graph.size > 0) {
      try {
        forceAtlas2.assign(graph, { iterations: 80 });
      } catch {
        seedCircularLayout(graph);
      }
    }
    ensureFinitePositions(graph);

    sigmaRef.current?.kill();
    sigmaRef.current = new Sigma(graph, containerRef.current, { renderLabels: true });
    return () => {
      sigmaRef.current?.kill();
      sigmaRef.current = null;
    };
  }, [data]);

  return <div id="graph" ref={containerRef} />;
}
