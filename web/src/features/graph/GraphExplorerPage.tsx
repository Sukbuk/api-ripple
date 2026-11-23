import {
  BannerDescription,
  BannerTitle,
  Box,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  IconButton,
  Input,
  PropertyEditorGroup,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  SkeletonItem,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  TextLink,
  Toolbar,
  ToolbarSection,
  ToolbarSeparator,
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
  TreeView,
  type TreeNode,
  Typography,
} from "@adsk/weave-shadcn";
import {
  LayoutPanelLeft,
  PanelRight,
  Maximize2,
  Minimize2,
  Minus,
  Plus,
  RefreshCw,
  Shrink,
  Table2,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ApiError, api, postJson } from "@/api/client";
import DismissibleBanner from "@/components/DismissibleBanner";
import PageFrame from "@/components/PageFrame";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@adsk/weave-shadcn";
import GraphViewSettings from "@/features/graph/GraphViewSettings";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useJobAction } from "@/jobs/useJobAction";
import { useGraphViewStore } from "@/stores/graphViewStore";
import GraphCanvas, { type GraphCanvasHandle } from "@/ui/adapters/GraphCanvas";
import type { GraphGroupBy } from "@/ui/adapters/graph/graphGrouping";

type GraphPayload = {
  nodes: {
    id: string;
    type: string;
    label: string;
    api_id?: string | null;
    category?: string;
    note_path?: string | null;
    props?: Record<string, unknown>;
  }[];
  edges: { id: string; type: string; source: string; target: string }[];
};
type Ontology = { node_types: Record<string, { category: string; color: string; lod: number }> };

export default function GraphExplorerPage() {
  useDocumentTitle("Graph");
  const [params, setParams] = useSearchParams();
  const [graph, setGraph] = useState<GraphPayload | null>(null);
  const [ontology, setOntology] = useState<Ontology | null>(null);
  const [selected, setSelected] = useState<string | null>(params.get("focus"));
  const [typeFilter, setTypeFilter] = useState<string | null>(null);
  const [detail, setDetail] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [neo4jDown, setNeo4jDown] = useState(false);
  const [loading, setLoading] = useState(true);
  const [viewMode, setViewMode] = useState<"canvas" | "table">("canvas");
  const [collapsedGroups, setCollapsedGroups] = useState<Set<string>>(() => new Set());
  const [graphSearch, setGraphSearch] = useState("");
  const [filterExpanded, setFilterExpanded] = useState<string[]>([]);
  const canvasRef = useRef<GraphCanvasHandle>(null);

  const graphView = useGraphViewStore();
  const {
    filtersOpen,
    inspectorOpen,
    focusMode,
    panelSizes,
    groupBy,
    showLegend,
    layout,
    spacing,
    labelMode,
    labelSize,
    edgeLabels,
    zoomSpeed,
    setGraphView,
    toggleFilters,
    toggleInspector,
    toggleFocusMode,
  } = graphView;

  const graphJob = useJobAction("graph_rebuild");
  const neoJob = useJobAction("neo4j_sync");

  const loadOverview = useCallback(async () => {
    setLoading(true);
    setError(null);
    setNeo4jDown(false);
    try {
      const ont = await api<Ontology>("/api/ontology");
      setOntology(ont);
      const cats = new Set<string>();
      for (const meta of Object.values(ont.node_types)) cats.add(meta.category);
      setFilterExpanded([...cats]);
      try {
        const ov = await api<GraphPayload>("/api/graph/overview?limit=200&edge_limit=1200");
        setGraph(ov);
      } catch (e) {
        if (e instanceof ApiError && e.status === 503) {
          setNeo4jDown(true);
          const sqlite = await api<GraphPayload>("/api/graph?limit=250");
          setGraph(sqlite);
        } else {
          throw e;
        }
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Graph unavailable");
      setGraph(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  useEffect(() => {
    if (!selected) {
      setDetail(null);
      return;
    }
    api<Record<string, unknown>>(`/api/graph/entity/${encodeURIComponent(selected)}`)
      .then(setDetail)
      .catch(() => setDetail(null));
  }, [selected]);

  const typeCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const n of graph?.nodes ?? []) {
      counts[n.type] = (counts[n.type] ?? 0) + 1;
    }
    return counts;
  }, [graph]);

  const displayGraph = useMemo(() => {
    if (!graph || !typeFilter || !ontology) return graph;
    const isCategory = Object.values(ontology.node_types).some((t) => t.category === typeFilter);
    const allowed = new Set(
      isCategory
        ? Object.entries(ontology.node_types)
            .filter(([, meta]) => meta.category === typeFilter)
            .map(([name]) => name)
        : [typeFilter],
    );
    const nodes = graph.nodes.filter((n) => allowed.has(n.type));
    const ids = new Set(nodes.map((n) => n.id));
    const edges = graph.edges.filter((e) => ids.has(e.source) && ids.has(e.target));
    return { nodes, edges };
  }, [graph, typeFilter, ontology]);

  const colorMap = useMemo(() => {
    const map: Record<string, string> = {};
    if (ontology) {
      for (const [name, meta] of Object.entries(ontology.node_types)) {
        map[name] = meta.color;
      }
    }
    return map;
  }, [ontology]);

  const onNodeSelect = useCallback(
    (id: string) => {
      setSelected(id);
      setParams({ focus: id });
      canvasRef.current?.focus(id);
    },
    [setParams],
  );

  useEffect(() => {
    const focus = params.get("focus");
    if (focus) canvasRef.current?.focus(focus);
  }, [params, displayGraph]);

  const typeTree = useMemo((): TreeNode[] => {
    if (!ontology) return [];
    const byCat: Record<string, string[]> = {};
    for (const [name, meta] of Object.entries(ontology.node_types)) {
      byCat[meta.category] = byCat[meta.category] ?? [];
      byCat[meta.category].push(name);
    }
    return Object.entries(byCat).map(([cat, types]) => ({
      id: cat,
      label: cat,
      children: types.map((t) => ({
        id: t,
        label: `${t} (${typeCounts[t] ?? 0})`,
        icon: (
          <span
            className="size-2 shrink-0 rounded-full"
            style={{ background: ontology.node_types[t]?.color ?? "#8b949e" }}
            aria-hidden
          />
        ),
      })),
    }));
  }, [ontology, typeCounts]);

  const expandSelection = async () => {
    if (!selected) return;
    const more = await postJson<GraphPayload>("/api/graph/expand", {
      ids: [selected],
      direction: "both",
      limit: 120,
    });
    const ids = new Set(graph?.nodes.map((n) => n.id));
    const mergedNodes = [...(graph?.nodes ?? [])];
    for (const n of more.nodes) {
      if (!ids.has(n.id)) mergedNodes.push(n);
    }
    const edgeIds = new Set(graph?.edges.map((e) => e.id));
    const mergedEdges = [...(graph?.edges ?? [])];
    for (const e of more.edges) {
      if (!edgeIds.has(e.id)) mergedEdges.push(e);
    }
    setGraph({ nodes: mergedNodes, edges: mergedEdges });
  };

  const neighborsByRelation = useMemo(() => {
    const raw = detail?.neighbors as { edge_type?: string; label?: string; id?: string }[] | undefined;
    if (!Array.isArray(raw)) return [];
    const map = new Map<string, { edge_type?: string; label?: string; id?: string }[]>();
    for (const n of raw) {
      const key = n.edge_type ?? "related";
      const list = map.get(key) ?? [];
      list.push(n);
      map.set(key, list);
    }
    return [...map.entries()];
  }, [detail]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || (e.target as HTMLElement)?.isContentEditable) return;
      if (e.key === "+" || e.key === "=") {
        e.preventDefault();
        canvasRef.current?.zoomIn();
      } else if (e.key === "-" || e.key === "_") {
        e.preventDefault();
        canvasRef.current?.zoomOut();
      } else if (e.key === "0") {
        e.preventDefault();
        canvasRef.current?.fit();
      } else if (e.key === "f" || e.key === "F") {
        e.preventDefault();
        toggleFocusMode();
      } else if (e.key === "Escape" && focusMode) {
        setGraphView({ focusMode: false });
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [focusMode, setGraphView, toggleFocusMode]);

  const toolbar = (
    <Toolbar orientation="horizontal" bordered={false} className="shrink-0 flex-wrap gap-1">
      <ToolbarSection direction="row" className="flex-wrap gap-1">
        <Button variant="outline" size="sm" onClick={() => void loadOverview()}>Refresh</Button>
        <Button variant="outline" size="sm" onClick={() => void expandSelection()} disabled={!selected}>
          Expand selection
        </Button>
      </ToolbarSection>
      <ToolbarSeparator orientation="vertical" />
      <ToolbarSection direction="row" className="gap-0.5">
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger asChild>
              <IconButton variant="outline" size="sm" aria-label="Zoom in" onClick={() => canvasRef.current?.zoomIn()}>
                <Plus className="size-4" />
              </IconButton>
            </TooltipTrigger>
            <TooltipContent>Zoom in (+)</TooltipContent>
          </Tooltip>
          <Tooltip>
            <TooltipTrigger asChild>
              <IconButton variant="outline" size="sm" aria-label="Zoom out" onClick={() => canvasRef.current?.zoomOut()}>
                <Minus className="size-4" />
              </IconButton>
            </TooltipTrigger>
            <TooltipContent>Zoom out (−)</TooltipContent>
          </Tooltip>
          <Tooltip>
            <TooltipTrigger asChild>
              <IconButton variant="outline" size="sm" aria-label="Fit graph" onClick={() => canvasRef.current?.fit()}>
                <Shrink className="size-4" />
              </IconButton>
            </TooltipTrigger>
            <TooltipContent>Fit (0)</TooltipContent>
          </Tooltip>
          <Tooltip>
            <TooltipTrigger asChild>
              <IconButton
                variant="outline"
                size="sm"
                aria-label="Re-run layout"
                onClick={() => canvasRef.current?.runLayout(layout)}
              >
                <RefreshCw className="size-4" />
              </IconButton>
            </TooltipTrigger>
            <TooltipContent>Re-run layout</TooltipContent>
          </Tooltip>
        </TooltipProvider>
      </ToolbarSection>
      <ToolbarSeparator orientation="vertical" />
      <ToolbarSection direction="row" className="flex-wrap items-center gap-1">
        <Select value={groupBy} onValueChange={(v) => setGraphView({ groupBy: v as GraphGroupBy })}>
          <SelectTrigger className="h-8 w-[9.5rem]">
            <SelectValue placeholder="Group by" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="none">No grouping</SelectItem>
            <SelectItem value="api">Group by API</SelectItem>
            <SelectItem value="category">Group by category</SelectItem>
            <SelectItem value="type">Group by type</SelectItem>
          </SelectContent>
        </Select>
        <Input
          className="h-8 w-44"
          placeholder="Find node…"
          value={graphSearch}
          onChange={(e) => setGraphSearch(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && displayGraph?.nodes.length) {
              const q = graphSearch.toLowerCase();
              const hit = displayGraph.nodes.find(
                (n) => n.label.toLowerCase().includes(q) || n.id.toLowerCase().includes(q),
              );
              if (hit) onNodeSelect(hit.id);
            }
          }}
        />
        <Button
          variant="outline"
          size="sm"
          onClick={() => setViewMode((m) => (m === "canvas" ? "table" : "canvas"))}
        >
          <Table2 className="mr-1 size-4 inline" />
          {viewMode === "canvas" ? "Table" : "Canvas"}
        </Button>
        <Button variant="ghost" size="sm" onClick={() => setGraphView({ showLegend: !showLegend })}>
          {showLegend ? "Hide legend" : "Show legend"}
        </Button>
      </ToolbarSection>
      <ToolbarSeparator orientation="vertical" />
      <ToolbarSection direction="row" className="gap-0.5">
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger asChild>
              <IconButton
                variant={filtersOpen ? "solid" : "outline"}
                size="sm"
                aria-label="Toggle filters panel"
                onClick={() => toggleFilters()}
              >
                <LayoutPanelLeft className="size-4" />
              </IconButton>
            </TooltipTrigger>
            <TooltipContent>Filters panel</TooltipContent>
          </Tooltip>
          <Tooltip>
            <TooltipTrigger asChild>
              <IconButton
                variant={inspectorOpen ? "solid" : "outline"}
                size="sm"
                aria-label="Toggle inspector panel"
                onClick={() => toggleInspector()}
              >
                <PanelRight className="size-4" />
              </IconButton>
            </TooltipTrigger>
            <TooltipContent>Inspector panel</TooltipContent>
          </Tooltip>
          <GraphViewSettings canvasRef={canvasRef} />
          <Tooltip>
            <TooltipTrigger asChild>
              <IconButton
                variant={focusMode ? "solid" : "outline"}
                size="sm"
                aria-label="Focus mode"
                onClick={() => toggleFocusMode()}
              >
                {focusMode ? <Minimize2 className="size-4" /> : <Maximize2 className="size-4" />}
              </IconButton>
            </TooltipTrigger>
            <TooltipContent>Focus mode (F)</TooltipContent>
          </Tooltip>
        </TooltipProvider>
      </ToolbarSection>
      <ToolbarSeparator orientation="vertical" />
      <ToolbarSection direction="row">
        <Button variant="outline" size="sm" onClick={() => void graphJob.start()} disabled={graphJob.isStarting}>
          Rebuild graph
        </Button>
        <Button variant="outline" size="sm" onClick={() => void neoJob.start()} disabled={neoJob.isStarting}>
          Publish to Neo4j
        </Button>
      </ToolbarSection>
    </Toolbar>
  );

  const graphLayoutSizes = useMemo(() => {
    const sizes: number[] = [];
    if (filtersOpen) sizes.push(panelSizes.filters);
    sizes.push(panelSizes.canvas);
    if (inspectorOpen) sizes.push(panelSizes.inspector);
    return sizes;
  }, [filtersOpen, inspectorOpen, panelSizes]);

  const workspace = (
    <ResizablePanelGroup
      direction="horizontal"
      className="min-h-0 flex-1 rounded border border-[var(--border)]"
      layoutSizes={graphLayoutSizes}
      onLayout={(sizes) => {
        const names: ("filters" | "canvas" | "inspector")[] = [];
        if (filtersOpen) names.push("filters");
        names.push("canvas");
        if (inspectorOpen) names.push("inspector");
        if (names.length === sizes.length) {
          const next = { ...panelSizes };
          names.forEach((name, i) => {
            next[name] = sizes[i];
          });
          setGraphView({ panelSizes: next });
        }
      }}
    >
      {filtersOpen ? (
        <>
          <ResizablePanel defaultSize={panelSizes.filters} minSize={14} maxSize={40}>
            <Card className="flex h-full min-h-0 flex-col border-0 shadow-none">
              <CardHeader className="shrink-0 flex-row items-center justify-between space-y-0 pb-2">
                <CardTitle>Filters</CardTitle>
                {typeFilter ? (
                  <Button variant="ghost" size="sm" onClick={() => setTypeFilter(null)}>Clear</Button>
                ) : null}
              </CardHeader>
              <CardContent className="min-h-0 flex-1 overflow-auto">
                <TreeView
                  guidelines
                  nodes={typeTree}
                  selected={typeFilter ?? undefined}
                  expanded={filterExpanded}
                  onExpandedChange={setFilterExpanded}
                  onSelect={(id: string) => setTypeFilter(id)}
                />
              </CardContent>
            </Card>
          </ResizablePanel>
          <ResizableHandle />
        </>
      ) : null}
      <ResizablePanel defaultSize={panelSizes.canvas} minSize={30}>
        <Box className="relative h-full min-h-0 w-full">
          {loading ? <SkeletonItem className="absolute inset-0 z-10 opacity-80" /> : null}
          {viewMode === "table" ? (
            <div className="h-full overflow-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Label</TableHead>
                    <TableHead>Type</TableHead>
                    <TableHead>API</TableHead>
                    <TableHead>Category</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {(displayGraph?.nodes ?? [])
                    .filter((n) =>
                      !graphSearch.trim()
                        ? true
                        : n.label.toLowerCase().includes(graphSearch.toLowerCase()) ||
                          n.type.toLowerCase().includes(graphSearch.toLowerCase()),
                    )
                    .map((n) => (
                      <TableRow key={n.id} className="cursor-pointer" onClick={() => onNodeSelect(n.id)}>
                        <TableCell>{n.label}</TableCell>
                        <TableCell>{n.type}</TableCell>
                        <TableCell>{n.api_id ?? "—"}</TableCell>
                        <TableCell>{n.category ?? "—"}</TableCell>
                      </TableRow>
                    ))}
                </TableBody>
              </Table>
            </div>
          ) : (displayGraph?.nodes.length ?? 0) === 0 ? (
            <DismissibleBanner
              variant="informational"
              bannerKey="graph-empty-hint"
              notifyTitle="No nodes to display"
              notifyDescription="Run sync and rebuild the knowledge graph, or publish to Neo4j."
            >
              <BannerTitle>No nodes to display</BannerTitle>
              <BannerDescription>Run sync and rebuild the knowledge graph, or publish to Neo4j.</BannerDescription>
            </DismissibleBanner>
          ) : (
            <GraphCanvas
              ref={canvasRef}
              nodes={displayGraph?.nodes ?? []}
              edges={displayGraph?.edges ?? []}
              colors={colorMap}
              selectedId={selected}
              groupBy={groupBy}
              collapsedGroups={collapsedGroups}
              layout={layout}
              spacing={spacing}
              labelMode={labelMode}
              labelSize={labelSize}
              edgeLabels={edgeLabels}
              zoomSpeed={zoomSpeed}
              onNodeClick={onNodeSelect}
              onGroupDoubleClick={(groupId) => {
                setCollapsedGroups((prev) => {
                  const next = new Set(prev);
                  if (next.has(groupId)) next.delete(groupId);
                  else next.add(groupId);
                  return next;
                });
              }}
            />
          )}
          {showLegend && ontology && viewMode === "canvas" ? (
            <div
              className="pointer-events-none absolute bottom-2 left-2 z-20 max-h-[40%] max-w-[min(100%,28rem)] overflow-auto rounded-md border border-[var(--border)] bg-[color-mix(in_srgb,var(--surface-100)_88%,transparent)] p-2 text-xs shadow-sm backdrop-blur-sm"
            >
              <Stack direction="row" gap="sm" className="flex-wrap">
                {Object.entries(ontology.node_types).map(([name, meta]) => (
                  <span key={name} className="inline-flex items-center gap-1">
                    <span className="size-2 rounded-full" style={{ background: meta.color }} aria-hidden />
                    {name}
                  </span>
                ))}
              </Stack>
            </div>
          ) : null}
        </Box>
      </ResizablePanel>
      {inspectorOpen ? (
        <>
          <ResizableHandle />
          <ResizablePanel defaultSize={panelSizes.inspector} minSize={14} maxSize={40}>
            <Card className="flex h-full min-h-0 flex-col border-0 shadow-none">
              <CardHeader className="shrink-0"><CardTitle>Inspector</CardTitle></CardHeader>
              <CardContent className="min-h-0 flex-1 overflow-auto">
                {!detail && <Typography variant="body">Select a node</Typography>}
                {detail && (
                  <Stack gap="sm">
                    <PropertyEditorGroup label="Entity">
                      <div className="text-sm">{String(detail.label)}</div>
                      <div className="text-xs text-[var(--foreground-muted)]">{String(detail.entity_type)}</div>
                    </PropertyEditorGroup>
                    {neighborsByRelation.length > 0 ? (
                      <PropertyEditorGroup label="Neighbors">
                        {neighborsByRelation.map(([rel, items]) => (
                          <div key={rel} className="mb-2">
                            <div className="text-xs font-medium">{rel}</div>
                            <ul className="text-xs">
                              {items.map((n) => (
                                <li key={n.id}>
                                  <button
                                    type="button"
                                    className="text-left underline"
                                    onClick={() => n.id && onNodeSelect(String(n.id))}
                                  >
                                    {n.label ?? n.id}
                                  </button>
                                </li>
                              ))}
                            </ul>
                          </div>
                        ))}
                      </PropertyEditorGroup>
                    ) : null}
                    {detail.props && typeof detail.props === "object" ? (
                      <PropertyEditorGroup label="Properties">
                        {Object.entries(detail.props as Record<string, unknown>).map(([k, v]) => (
                          <div key={k} className="flex justify-between gap-2 text-xs">
                            <span>{k}</span>
                            <span className="truncate">{String(v)}</span>
                          </div>
                        ))}
                      </PropertyEditorGroup>
                    ) : null}
                    {typeof detail.portal_url === "string" && detail.portal_url ? (
                      <TextLink href={detail.portal_url} external>Open in portal</TextLink>
                    ) : null}
                  </Stack>
                )}
              </CardContent>
            </Card>
          </ResizablePanel>
        </>
      ) : null}
    </ResizablePanelGroup>
  );

  if (error && !graph) {
    return (
      <PageFrame
        fill
        title="Graph explorer"
        description="Explore entities and relationships from synced documentation."
      >
        <EmptyState
          title="Graph unavailable"
          description={error}
          action={<Button variant="solid" onClick={() => void loadOverview()}>Retry</Button>}
        />
      </PageFrame>
    );
  }

  const body = focusMode ? (
    <div className="fixed inset-0 z-50 flex flex-col bg-[var(--surface-100)] p-[var(--space-panel)]">
      <Stack gap="sm" className="flex min-h-0 flex-1 flex-col">
        {toolbar}
        {workspace}
      </Stack>
    </div>
  ) : (
    <Stack gap="sm" className="flex min-h-0 flex-1 flex-col">
      {toolbar}
      {workspace}
    </Stack>
  );

  return (
    <PageFrame
      fill
      title="Graph explorer"
      description="Knowledge graph from stored pages. Neo4j mirror powers layout at scale."
      before={neo4jDown ? (
        <DismissibleBanner
          variant="warning"
          bannerKey="graph-neo4j-offline"
          notifyTitle="Neo4j offline — showing SQLite subset"
          notifyDescription="Set APIRIPPLE_NEO4J_PASSWORD, start Neo4j, then publish for the full canvas."
          actions={(
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="outline" asChild>
                <Link to="/settings">Settings</Link>
              </Button>
              <Button size="sm" variant="solid" onClick={() => void neoJob.start()} disabled={neoJob.isStarting}>
                Publish to Neo4j
              </Button>
            </div>
          )}
        >
          <BannerTitle>Neo4j offline — showing SQLite subset</BannerTitle>
          <BannerDescription>
            Set `APIRIPPLE_NEO4J_PASSWORD`, run `docker compose up neo4j`, then publish to Neo4j for the full canvas.
          </BannerDescription>
        </DismissibleBanner>
      ) : null}
    >
      {body}
    </PageFrame>
  );
}
