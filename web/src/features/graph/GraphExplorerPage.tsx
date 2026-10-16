import {
  Banner,
  BannerDescription,
  BannerTitle,
  Box,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  PropertyEditorGroup,
  ResizableHandle,
  ResizablePanel,
  ResizablePanelGroup,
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
  TreeView,
  Typography,
} from "@adsk/weave-shadcn";
import { InteractiveNvlWrapper } from "@neo4j-nvl/react";
import type { Node, Relationship } from "@neo4j-nvl/base";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ApiError, api, postJson } from "@/api/client";
import PageFrame from "@/components/PageFrame";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useJobAction } from "@/jobs/useJobAction";

type GraphPayload = {
  nodes: { id: string; type: string; label: string; props?: Record<string, unknown> }[];
  edges: { id: string; type: string; source: string; target: string }[];
};
type Ontology = { node_types: Record<string, { category: string; color: string; lod: number }> };

function toNvl(data: GraphPayload, ontology: Ontology | null): { nodes: Node[]; rels: Relationship[] } {
  const nodes: Node[] = data.nodes.map((n) => {
    const pr = (n.props?.pagerank ?? n.props?.page_rank) as number | undefined;
    const size = typeof pr === "number" ? 6 + Math.min(14, pr * 40) : n.type === "Api" ? 12 : 6;
    return {
      id: n.id,
      caption: n.label,
      color: ontology?.node_types[n.type]?.color ?? "var(--foreground-muted)",
      size,
    };
  });
  const rels: Relationship[] = data.edges.map((e) => ({
    id: e.id,
    from: e.source,
    to: e.target,
    caption: e.type,
  }));
  return { nodes, rels };
}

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
  const [showLegend, setShowLegend] = useState(true);

  const graphJob = useJobAction("graph_rebuild");
  const neoJob = useJobAction("neo4j_sync");

  const loadOverview = useCallback(async () => {
    setLoading(true);
    setError(null);
    setNeo4jDown(false);
    try {
      const ont = await api<Ontology>("/api/ontology");
      setOntology(ont);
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

  const nvl = useMemo(
    () => (displayGraph ? toNvl(displayGraph, ontology) : { nodes: [], rels: [] }),
    [displayGraph, ontology],
  );

  const onNodeClick = useCallback(
    (node: Node) => {
      setSelected(node.id);
      setParams({ focus: node.id });
    },
    [setParams],
  );

  const mouseEventCallbacks = useMemo(() => ({ onNodeClick }), [onNodeClick]);

  const typeTree = useMemo(() => {
    if (!ontology) return [];
    const byCat: Record<string, string[]> = {};
    for (const [name, meta] of Object.entries(ontology.node_types)) {
      byCat[meta.category] = byCat[meta.category] ?? [];
      byCat[meta.category].push(name);
    }
    return Object.entries(byCat).map(([cat, types]) => ({
      id: cat,
      label: cat,
      children: types.map((t) => ({ id: t, label: t })),
    }));
  }, [ontology]);

  const expandSelection = async () => {
    if (!selected || neo4jDown) return;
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

  if (loading) {
    return (
      <PageFrame
        fill
        title="Graph explorer"
        description="Explore entities and relationships from synced documentation."
      >
        <SkeletonItem className="min-h-0 flex-1 w-full" />
      </PageFrame>
    );
  }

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

  return (
    <PageFrame
      fill
      title="Graph explorer"
      description="Knowledge graph from stored pages. Neo4j mirror powers layout at scale."
      before={neo4jDown ? (
        <Banner variant="warning">
          <BannerTitle>Neo4j offline — showing SQLite subset</BannerTitle>
          <BannerDescription>
            Set `TAS_NEO4J_PASSWORD`, run `docker compose up neo4j`, then publish to Neo4j for the full canvas.
          </BannerDescription>
          <div className="mt-2 flex flex-wrap gap-2">
            <Button size="sm" variant="outline" asChild>
              <Link to="/settings">Settings</Link>
            </Button>
            <Button size="sm" variant="solid" onClick={() => void neoJob.start()} disabled={neoJob.isStarting}>
              Publish to Neo4j
            </Button>
          </div>
        </Banner>
      ) : null}
    >
      <Stack gap="md" className="flex min-h-0 flex-1 flex-col">
      <Toolbar className="shrink-0">
        <ToolbarSection>
          <Button variant="outline" size="sm" onClick={() => void loadOverview()}>Refresh</Button>
          <Button variant="outline" size="sm" onClick={() => void expandSelection()} disabled={!selected || neo4jDown}>
            Expand selection
          </Button>
          <Button variant="outline" size="sm" onClick={() => setViewMode((m) => (m === "canvas" ? "table" : "canvas"))}>
            {viewMode === "canvas" ? "Table view" : "Canvas view"}
          </Button>
          <Button variant="ghost" size="sm" onClick={() => setShowLegend((v) => !v)}>
            {showLegend ? "Hide legend" : "Show legend"}
          </Button>
        </ToolbarSection>
        <ToolbarSection>
          <Button variant="outline" size="sm" onClick={() => void graphJob.start()} disabled={graphJob.isStarting}>
            Rebuild graph
          </Button>
          <Button variant="outline" size="sm" onClick={() => void neoJob.start()} disabled={neoJob.isStarting}>
            Publish to Neo4j
          </Button>
        </ToolbarSection>
      </Toolbar>
      {showLegend && ontology ? (
        <Stack direction="row" gap="sm" className="flex-wrap text-xs">
          {Object.entries(ontology.node_types).slice(0, 12).map(([name, meta]) => (
            <span key={name} className="inline-flex items-center gap-1">
              <span className="size-2 rounded-full" style={{ background: meta.color }} aria-hidden />
              {name}
            </span>
          ))}
        </Stack>
      ) : null}
      <ResizablePanelGroup direction="horizontal" className="min-h-0 flex-1 rounded border border-[var(--border)]">
        <ResizablePanel defaultSize={22} minSize={15}>
          <Card className="h-full border-0 shadow-none">
            <CardHeader><CardTitle>Filters</CardTitle></CardHeader>
            <CardContent>
              <TreeView
                nodes={typeTree}
                selected={typeFilter ?? undefined}
                onSelect={(id: string) => setTypeFilter(id)}
              />
            </CardContent>
          </Card>
        </ResizablePanel>
        <ResizableHandle />
        <ResizablePanel defaultSize={56} minSize={30}>
          <Box className="relative h-full min-h-[400px] w-full">
            {viewMode === "table" ? (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Label</TableHead>
                    <TableHead>Type</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {(displayGraph?.nodes ?? []).map((n) => (
                    <TableRow
                      key={n.id}
                      className="cursor-pointer"
                      onClick={() => {
                        setSelected(n.id);
                        setParams({ focus: n.id });
                      }}
                    >
                      <TableCell>{n.label}</TableCell>
                      <TableCell>{n.type}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            ) : nvl.nodes.length === 0 ? (
              <Banner variant="informational">
                <BannerTitle>No nodes to display</BannerTitle>
                <BannerDescription>Run sync and rebuild the knowledge graph, or publish to Neo4j.</BannerDescription>
              </Banner>
            ) : (
              <InteractiveNvlWrapper
                nodes={nvl.nodes}
                rels={nvl.rels}
                mouseEventCallbacks={mouseEventCallbacks}
                style={{ width: "100%", height: "100%" }}
              />
            )}
          </Box>
        </ResizablePanel>
        <ResizableHandle />
        <ResizablePanel defaultSize={22} minSize={15}>
          <Card className="h-full overflow-auto border-0 shadow-none">
            <CardHeader><CardTitle>Inspector</CardTitle></CardHeader>
            <CardContent>
              {!detail && <Typography variant="body">Select a node</Typography>}
              {detail && (
                <Stack gap="sm">
                  <PropertyEditorGroup label="Entity">
                    <div className="text-sm">{String(detail.label)}</div>
                    <div className="text-xs text-[var(--foreground-muted)]">{String(detail.entity_type)}</div>
                  </PropertyEditorGroup>
                  {neighborsByRelation.length > 0 ? (
                    <PropertyEditorGroup label="Neighbours">
                      {neighborsByRelation.map(([rel, items]) => (
                        <div key={rel} className="mb-2">
                          <div className="text-xs font-medium">{rel}</div>
                          <ul className="text-xs">
                            {items.map((n) => (
                              <li key={n.id}>
                                <button
                                  type="button"
                                  className="text-left underline"
                                  onClick={() => n.id && onNodeClick({ id: n.id } as Node)}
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
      </ResizablePanelGroup>
      </Stack>
    </PageFrame>
  );
}
