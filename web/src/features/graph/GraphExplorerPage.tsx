import {
  Banner,
  Box,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  PropertyEditor,
  PropertyEditorGroup,
  ResizableHandle,
  ResizablePanel,
  ResizablePanelGroup,
  SkeletonItem,
  Stack,
  TextLink,
  TreeView,
  Typography,
} from "@adsk/weave-shadcn";
import { InteractiveNvlWrapper } from "@neo4j-nvl/react";
import type { Node, Relationship } from "@neo4j-nvl/base";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ApiError, api, postJson } from "@/api/client";
import PageHeader from "@/components/PageHeader";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";

type GraphPayload = { nodes: { id: string; type: string; label: string; props?: Record<string, unknown> }[]; edges: { id: string; type: string; source: string; target: string }[] };
type Ontology = { node_types: Record<string, { category: string; color: string; lod: number }> };

function toNvl(data: GraphPayload, ontology: Ontology | null): { nodes: Node[]; rels: Relationship[] } {
  const nodes: Node[] = data.nodes.map((n) => ({
    id: n.id,
    caption: n.label,
    color: ontology?.node_types[n.type]?.color ?? "#8b949e",
    size: n.type === "Api" ? 12 : 6,
  }));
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
  const [loading, setLoading] = useState(true);

  const loadOverview = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, ont] = await Promise.all([
        api<GraphPayload>("/api/graph/overview?limit=200&edge_limit=1200"),
        api<Ontology>("/api/ontology"),
      ]);
      setGraph(ov);
      setOntology(ont);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Graph unavailable");
      setGraph(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadOverview();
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

  if (loading) {
    return (
      <Stack gap="md">
        <PageHeader title="Graph" description="Explore the knowledge graph mirror in Neo4j." />
        <SkeletonItem className="h-96 w-full" />
      </Stack>
    );
  }
  if (error) {
    return (
      <Stack gap="md">
        <PageHeader title="Graph" description="Explore the knowledge graph mirror in Neo4j." />
        <EmptyState
          title="Neo4j graph unavailable"
          description={error}
          actions={<Button variant="solid" onClick={loadOverview}>Retry</Button>}
        />
      </Stack>
    );
  }

  return (
    <Stack gap="md" className="h-[calc(100vh-8rem)]">
      <PageHeader title="Graph" description="Explore the knowledge graph mirror in Neo4j." />
      <Stack direction="row" gap="sm">
        <Button variant="outline" size="sm" onClick={loadOverview}>Refresh LOD view</Button>
        <Button variant="outline" size="sm" onClick={expandSelection} disabled={!selected}>
          Expand selection
        </Button>
      </Stack>
      <ResizablePanelGroup direction="horizontal" className="min-h-0 flex-1 rounded border">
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
          <Box className="h-full min-h-[400px] w-full">
            {nvl.nodes.length === 0 ? (
              <Banner title="No nodes" description="Push graph to Neo4j after rebuild." />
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
          <Card className="h-full border-0 shadow-none overflow-auto">
            <CardHeader><CardTitle>Inspector</CardTitle></CardHeader>
            <CardContent>
              {!detail && <Typography variant="body">Select a node</Typography>}
              {detail && (
                <PropertyEditor>
                  <PropertyEditorGroup title="Entity">
                    <div className="text-sm">{String(detail.label)}</div>
                    <div className="text-xs text-muted-foreground">{String(detail.entity_type)}</div>
                  </PropertyEditorGroup>
                  {detail.props && typeof detail.props === "object" && (
                    <PropertyEditorGroup title="Properties">
                      {Object.entries(detail.props as Record<string, unknown>).map(([k, v]) => (
                        <div key={k} className="flex justify-between gap-2 text-xs">
                          <span>{k}</span>
                          <span className="truncate">{String(v)}</span>
                        </div>
                      ))}
                    </PropertyEditorGroup>
                  )}
                  {typeof detail.portal_url === "string" && detail.portal_url && (
                    <TextLink href={detail.portal_url as string} external>Open in portal</TextLink>
                  )}
                </PropertyEditor>
              )}
            </CardContent>
          </Card>
        </ResizablePanel>
      </ResizablePanelGroup>
    </Stack>
  );
}
