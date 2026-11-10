import {
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Typography,
} from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "@/api/client";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";

type LinkEdge = { src: string; dst: string };

export default function LinksPage() {
  useDocumentTitle("Links");
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["link-graph"],
    queryFn: () => api<{ edges: LinkEdge[]; count: number }>("/api/links/graph?limit=500"),
  });

  const edges = data?.edges ?? [];

  return (
    <PageFrame
      title="Links"
      description="Wikilinks between vault notes (from note index, no graph plugin required)."
    >
      <PageBlock grow>
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        {edges.length === 0 ? (
          <Typography variant="body" className="text-[var(--foreground-muted)]">
            No wikilinks indexed yet — sync notes or open vault files to populate links.
          </Typography>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>From</TableHead>
                <TableHead>To</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {edges.map((e) => (
                <TableRow key={`${e.src}-${e.dst}`}>
                  <TableCell>
                    <Link className="underline text-sm" to={`/library/${e.src.split("/").map(encodeURIComponent).join("/")}`}>
                      {e.src}
                    </Link>
                  </TableCell>
                  <TableCell>
                    <Link className="underline text-sm" to={`/library/${e.dst.split("/").map(encodeURIComponent).join("/")}`}>
                      {e.dst}
                    </Link>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
        <Stack className="pt-2">
          <Typography variant="caption" className="text-[var(--foreground-muted)]">
            Showing {edges.length} edge(s). For entity graphs, enable Explore → Graph.
          </Typography>
        </Stack>
      </StateBoundary>
      </PageBlock>
    </PageFrame>
  );
}
