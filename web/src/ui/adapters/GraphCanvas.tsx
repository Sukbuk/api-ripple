import cytoscape, { type Core, type ElementDefinition } from "cytoscape";
import fcose from "cytoscape-fcose";
import {
  forwardRef,
  useEffect,
  useImperativeHandle,
  useRef,
} from "react";
import type { GraphLabelMode, GraphLayoutName } from "@/stores/graphViewStore";
import {
  applyLabelModeClasses,
  buildStylesheet,
  layoutOptions,
  resolveThemeTokens,
  wheelZoomFactor,
} from "@/ui/adapters/graph/graphView";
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
  runLayout: (name?: GraphLayoutName) => void;
};

type GraphCanvasProps = {
  nodes: GraphNode[];
  edges: GraphEdge[];
  colors: Record<string, string>;
  selectedId?: string | null;
  groupBy: GraphGroupBy;
  collapsedGroups: Set<string>;
  layout: GraphLayoutName;
  spacing: number;
  labelMode: GraphLabelMode;
  labelSize: number;
  edgeLabels: boolean;
  zoomSpeed: number;
  onNodeClick?: (id: string) => void;
  onGroupDoubleClick?: (groupId: string) => void;
};

const ZOOM_BUTTON_FACTOR = 1.5;
const MIN_ZOOM = 0.08;
const MAX_ZOOM = 4;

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
    layout,
    spacing,
    labelMode,
    labelSize,
    edgeLabels,
    zoomSpeed,
    onNodeClick,
    onGroupDoubleClick,
  },
  ref,
) {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);
  const hoveredRef = useRef<string | null>(null);
  const onNodeClickRef = useRef(onNodeClick);
  const onGroupDoubleClickRef = useRef(onGroupDoubleClick);
  const zoomSpeedRef = useRef(zoomSpeed);
  const layoutRef = useRef(layout);
  const spacingRef = useRef(spacing);
  const labelModeRef = useRef(labelMode);
  const selectedIdRef = useRef(selectedId);
  const labelSizeRef = useRef(labelSize);
  const edgeLabelsRef = useRef(edgeLabels);

  onNodeClickRef.current = onNodeClick;
  onGroupDoubleClickRef.current = onGroupDoubleClick;
  zoomSpeedRef.current = zoomSpeed;
  layoutRef.current = layout;
  spacingRef.current = spacing;
  labelModeRef.current = labelMode;
  selectedIdRef.current = selectedId;
  labelSizeRef.current = labelSize;
  edgeLabelsRef.current = edgeLabels;

  const runCurrentLayout = (cy: Core) => {
    const opts = layoutOptions(layoutRef.current, spacingRef.current);
    cy.layout(opts as unknown as cytoscape.LayoutOptions).run();
  };

  useImperativeHandle(ref, () => ({
    zoomIn: () => {
      const cy = cyRef.current;
      if (!cy) return;
      const z = Math.min(MAX_ZOOM, cy.zoom() * ZOOM_BUTTON_FACTOR);
      cy.animate({ zoom: z }, { duration: 150 });
    },
    zoomOut: () => {
      const cy = cyRef.current;
      if (!cy) return;
      const z = Math.max(MIN_ZOOM, cy.zoom() / ZOOM_BUTTON_FACTOR);
      cy.animate({ zoom: z }, { duration: 150 });
    },
    fit: () => cyRef.current?.fit(undefined, 48),
    focus: (nodeId: string) => {
      const cy = cyRef.current;
      if (!cy) return;
      const ele = cy.getElementById(nodeId);
      if (ele.nonempty()) {
        cy.animate({ center: { eles: ele }, zoom: Math.min(1.4, MAX_ZOOM) }, { duration: 200 });
        ele.select();
      }
    },
    runLayout: (name) => {
      const cy = cyRef.current;
      if (!cy) return;
      if (name) layoutRef.current = name;
      runCurrentLayout(cy);
    },
  }));

  useEffect(() => {
    if (!containerRef.current) return;
    const theme = resolveThemeTokens();
    const cy = cytoscape({
      container: containerRef.current,
      elements: [],
      style: buildStylesheet(theme, {
        labelMode: labelModeRef.current,
        labelSize: labelSizeRef.current,
        edgeLabels: edgeLabelsRef.current,
      }),
      minZoom: MIN_ZOOM,
      maxZoom: MAX_ZOOM,
      wheelSensitivity: 0,
      boxSelectionEnabled: true,
    });

    const onWheel = (evt: WheelEvent) => {
      evt.preventDefault();
      const factor = wheelZoomFactor(evt.deltaY, zoomSpeedRef.current);
      const rect = containerRef.current?.getBoundingClientRect();
      if (!rect) return;
      const x = evt.clientX - rect.left;
      const y = evt.clientY - rect.top;
      const oldZoom = cy.zoom();
      const newZoom = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, oldZoom * factor));
      cy.zoom({
        level: newZoom,
        renderedPosition: { x, y },
      });
    };

    containerRef.current.addEventListener("wheel", onWheel, { passive: false });

    cy.on("tap", "node", (evt) => {
      const id = evt.target.id();
      if (id.startsWith("group:")) return;
      onNodeClickRef.current?.(id);
    });
    cy.on("dbltap", "node", (evt) => {
      const id = evt.target.id();
      if (id.startsWith("group:")) onGroupDoubleClickRef.current?.(id);
    });
    cy.on("mouseover", "node", (evt) => {
      const id = evt.target.id();
      hoveredRef.current = id;
      if (labelModeRef.current === "selected") {
        applyLabelModeClasses(cy, labelModeRef.current, selectedIdRef.current, id);
      }
    });
    cy.on("mouseout", "node", () => {
      hoveredRef.current = null;
      if (labelModeRef.current === "selected") {
        applyLabelModeClasses(cy, labelModeRef.current, selectedIdRef.current, null);
      }
    });

    cyRef.current = cy;

    const ro = new ResizeObserver(() => {
      cy.resize();
    });
    ro.observe(containerRef.current);

    const themeObserver = new MutationObserver(() => {
      const t = resolveThemeTokens();
      cy.style(
        buildStylesheet(t, {
          labelMode: labelModeRef.current,
          labelSize: labelSizeRef.current,
          edgeLabels: edgeLabelsRef.current,
        }),
      );
    });
    themeObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class", "data-theme", "data-density"],
    });

    return () => {
      containerRef.current?.removeEventListener("wheel", onWheel);
      ro.disconnect();
      themeObserver.disconnect();
      cy.destroy();
      cyRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- init once
  }, []);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    const theme = resolveThemeTokens();
    cy.style(buildStylesheet(theme, { labelMode, labelSize, edgeLabels }));
    applyLabelModeClasses(cy, labelMode, selectedId, hoveredRef.current);
  }, [labelMode, labelSize, edgeLabels, selectedId]);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.batch(() => {
      cy.elements().remove();
      cy.add(toElements(nodes, edges, colors, groupBy, collapsedGroups));
    });
    runCurrentLayout(cy);
    requestAnimationFrame(() => cy.resize());
  }, [nodes, edges, colors, groupBy, collapsedGroups]);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    runCurrentLayout(cy);
  }, [layout, spacing]);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy || !selectedId) return;
    cy.nodes().unselect();
    const ele = cy.getElementById(selectedId);
    if (ele.nonempty()) ele.select();
    applyLabelModeClasses(cy, labelMode, selectedId, hoveredRef.current);
  }, [selectedId, labelMode]);

  return (
    <div
      ref={containerRef}
      className="h-full w-full min-h-0"
      role="img"
      aria-label="Graph canvas"
    />
  );
});

export default GraphCanvas;
