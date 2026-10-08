import {
  Banner,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  SkeletonItem,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Tile,
} from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { api, postJson } from "@/api/client";

export default function OverviewPage() {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api<Record<string, unknown>>("/api/dashboard"),
  });

  if (isLoading) return <SkeletonItem className="h-32 w-full" />;
  if (error) {
    return <Banner variant="error" title="Failed to load dashboard" description={String(error)} />;
  }

  const rebuildNeeded = Boolean(data?.rebuild_needed);
  const byApi = (data?.by_api as { source_id: string; n: number }[]) ?? [];

  return (
    <Stack gap="lg">
      {rebuildNeeded && (
        <Banner
          variant="warning"
          title="Graph rebuild recommended"
          description={`Ontology v${String(data?.ontology_version)} — stored v${String(data?.stored_ontology_version)}`}
        />
      )}
      <Stack direction="row" gap="md" className="flex-wrap">
        <Tile title="Pages" description={String(data?.pages ?? 0)} />
        <Tile title="Entities" description={String(data?.entities ?? 0)} />
        <Tile title="Edges" description={String(data?.edges ?? 0)} />
        <Tile title="Sources enabled" description={String(data?.enabled_sources ?? 0)} />
      </Stack>
      <Stack direction="row" gap="sm">
        <Button variant="solid" onClick={() => postJson("/api/jobs", { kind: "sync", params: {} }).then(refetch)}>
          Run sync
        </Button>
        <Button variant="outline" onClick={() => postJson("/api/jobs", { kind: "graph_rebuild", params: {} }).then(refetch)}>
          Rebuild graph
        </Button>
        <Button variant="outline" onClick={() => postJson("/api/jobs", { kind: "neo4j_sync", params: {} })}>
          Push Neo4j
        </Button>
      </Stack>
      <Card>
        <CardHeader><CardTitle>Pages by API</CardTitle></CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Source</TableHead>
                <TableHead>Pages</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {byApi.slice(0, 20).map((row) => (
                <TableRow key={row.source_id}>
                  <TableCell>{row.source_id}</TableCell>
                  <TableCell>{row.n}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </Stack>
  );
}
