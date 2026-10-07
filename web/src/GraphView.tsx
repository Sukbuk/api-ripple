import { useEffect, useRef } from "react";
import Graph from "graphology";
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

export default function GraphView({ data }: { data: GraphPayload | null }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const sigmaRef = useRef<Sigma | null>(null);

  useEffect(() => {
    if (!containerRef.current || !data) return;
    const graph = new Graph();
    for (const node of data.nodes) {
      graph.addNode(node.id, {
        label: node.label,
        size: node.type === "Api" ? 8 : 4,
        color: COLORS[node.type] ?? "#c9d1d9",
      });
    }
    for (const edge of data.edges) {
      if (graph.hasNode(edge.source) && graph.hasNode(edge.target) && !graph.hasEdge(edge.id)) {
        graph.addEdgeWithKey(edge.id, edge.source, edge.target, { size: 0.5, color: "#3d444d" });
      }
    }
    forceAtlas2.assign(graph, { iterations: 80 });
    sigmaRef.current?.kill();
    sigmaRef.current = new Sigma(graph, containerRef.current, { renderLabels: true });
    return () => {
      sigmaRef.current?.kill();
      sigmaRef.current = null;
    };
  }, [data]);

  return <div id="graph" ref={containerRef} />;
}
