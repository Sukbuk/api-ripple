import {
  Banner,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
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
import { api } from "@/api/client";
import PageHeader from "@/components/PageHeader";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useJobAction } from "@/jobs/useJobAction";

export default function OverviewPage() {
  useDocumentTitle("Overview");
  const syncJob = useJobAction("sync");
  const graphJob = useJobAction("graph_rebuild");
  const neoJob = useJobAction("neo4j_sync");

  const { data, isLoading, error, refetch, isFetching } = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api<Record<string, unknown>>("/api/dashboard"),
  });

  const rebuildNeeded = Boolean(data?.rebuild_needed);
  const byApi = (data?.by_api as { source_id: string; n: number }[]) ?? [];

  return (
    <Stack gap="lg">
      <PageHeader
        title="Overview"
        description="Sync health, coverage, and quick actions for APS documentation."
        actions={(
          <>
            <Button
              variant="solid"
              onClick={() => void syncJob.start()}
              disabled={syncJob.isStarting}
              aria-busy={syncJob.isStarting}
            >
              Run sync
            </Button>
            <Button variant="outline" onClick={() => void graphJob.start()} disabled={graphJob.isStarting}>
              Rebuild graph
            </Button>
            <Button variant="outline" onClick={() => void neoJob.start()} disabled={neoJob.isStarting}>
              Push Neo4j
            </Button>
          </>
        )}
      />
      {isFetching && !isLoading ? (
        <Banner variant="info" title="Refreshing" description="Updating dashboard data…" />
      ) : null}
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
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
      </StateBoundary>
    </Stack>
  );
}
