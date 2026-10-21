import cytoscape, { type Core, type ElementDefinition } from "cytoscape";
import fcose from "cytoscape-fcose";
import {
  forwardRef,
  useEffect,
  useImperativeHandle,
  useRef,
} from "react";
import {
  buildCompoundElements,
  type GraphEdge,
  type GraphGroupBy,
  type GraphNode,
} from "@/ui/adapters/graph/graphGrouping";

cytoscape.use(fcose);

export type GraphCanvasHandle = {
  zoomIn: () => void;
  zoomOut: () => void;
  fit: () => void;
  focus: (nodeId: string) => void;
  runLayout: (name?: "fcose" | "grid" | "breadthfirst" | "concentric") => void;
};

type GraphCanvasProps = {
  nodes: GraphNode[];
  edges: GraphEdge[];
  colors: Record<string, string>;
  selectedId?: string | null;
  groupBy: GraphGroupBy;
  collapsedGroups: Set<string>;
  onNodeClick?: (id: string) => void;
  onGroupDoubleClick?: (groupId: string) => void;
};

function nodeSize(node: GraphNode): number {
  const pr = (node.props?.pagerank ?? node.props?.page_rank) as number | undefined;
  if (typeof pr === "number") return 24 + Math.min(36, pr * 120);
  return node.type === "Api" ? 40 : 28;
}

function toElements(
  nodes: GraphNode[],
  edges: GraphEdge[],
  colors: Record<string, string>,
  groupBy: GraphGroupBy,
  collapsed: Set<string>,
): ElementDefinition[] {
  const { nodes: cyNodes, edges: cyEdges } = buildCompoundElements(nodes, edges, groupBy, collapsed);
  const elements: ElementDefinition[] = [];
  for (const n of cyNodes) {
    const isGroup = Boolean(n.data.isGroup);
    const nodeType = String(n.data.nodeType ?? n.data.type ?? "");
    elements.push({
      data: {
        ...n.data,
        color: colors[nodeType] ?? "#8b949e",
        size: isGroup ? 48 : nodeSize(n.data as GraphNode),
      },
      classes: isGroup ? "group-node" : "entity-node",
    });
  }
  for (const e of cyEdges) {
    elements.push({ data: e.data, classes: "graph-edge" });
  }
  return elements;
}

const GraphCanvas = forwardRef<GraphCanvasHandle, GraphCanvasProps>(function GraphCanvas(
  {
    nodes,
    edges,
    colors,
    selectedId,
    groupBy,
    collapsedGroups,
    onNodeClick,
    onGroupDoubleClick,
  },
  ref,
) {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);

  useImperativeHandle(ref, () => ({
    zoomIn: () => cyRef.current?.zoom(cyRef.current.zoom() * 1.2),
    zoomOut: () => cyRef.current?.zoom(cyRef.current.zoom() / 1.2),
    fit: () => cyRef.current?.fit(undefined, 48),
    focus: (nodeId: string) => {
      const cy = cyRef.current;
      if (!cy) return;
      const ele = cy.getElementById(nodeId);
      if (ele.nonempty()) {
        cy.animate({ center: { eles: ele }, zoom: 1.4 }, { duration: 200 });
        ele.select();
      }
    },
    runLayout: (name = "fcose") => {
      const cy = cyRef.current;
      if (!cy) return;
      const layout =
        name === "fcose"
          ? cy.layout({ name: "fcose", animate: true, randomize: false })
          : cy.layout({ name, animate: true });
      layout.run();
    },
  }));

  useEffect(() => {
    if (!containerRef.current) return;
    const cy = cytoscape({
      container: containerRef.current,
      elements: [],
      style: [
        {
          selector: "node",
          style: {
            label: "data(label)",
            "font-size": 10,
            "text-wrap": "ellipsis",
            "text-max-width": 80,
            color: "var(--foreground)",
            width: "data(size)",
            height: "data(size)",
            "background-color": "data(color)",
          },
        },
        {
          selector: ".group-node",
          style: {
            shape: "round-rectangle",
            "background-opacity": 0.15,
            "border-width": 1,
            "border-color": "var(--border)",
            padding: 12,
          },
        },
        {
          selector: "edge",
          style: {
            width: 1,
            "line-color": "var(--border)",
            "curve-style": "bezier",
            opacity: 0.6,
          },
        },
        {
          selector: "edge:selected",
          style: { label: "data(label)", "font-size": 8, opacity: 1 },
        },
        {
          selector: "node:selected",
          style: { "border-width": 2, "border-color": "var(--color-primary)" },
        },
      ],
      wheelSensitivity: 0.2,
      boxSelectionEnabled: true,
    });
    cy.on("tap", "node", (evt) => {
      const id = evt.target.id();
      if (id.startsWith("group:")) return;
      onNodeClick?.(id);
    });
    cy.on("dbltap", "node", (evt) => {
      const id = evt.target.id();
      if (id.startsWith("group:")) onGroupDoubleClick?.(id);
    });
    cyRef.current = cy;
    return () => {
      cy.destroy();
      cyRef.current = null;
    };
  }, [onGroupDoubleClick, onNodeClick]);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.batch(() => {
      cy.elements().remove();
      cy.add(toElements(nodes, edges, colors, groupBy, collapsedGroups));
    });
    cy.layout({ name: "fcose", animate: false, randomize: false }).run();
  }, [nodes, edges, colors, groupBy, collapsedGroups]);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy || !selectedId) return;
    cy.nodes().unselect();
    const ele = cy.getElementById(selectedId);
    if (ele.nonempty()) ele.select();
  }, [selectedId]);

  return <div ref={containerRef} className="h-full w-full min-h-[400px]" role="img" aria-label="Graph canvas" />;
});

export default GraphCanvas;
