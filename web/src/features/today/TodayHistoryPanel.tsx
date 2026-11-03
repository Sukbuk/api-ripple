import {
  Badge,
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
import { useSearchParams } from "react-router-dom";
import { fetchChanges } from "@/api/endpoints";
import { PageBlock } from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";

const PAGE_SIZE = 50;

export default function TodayHistoryPanel() {
  const [params] = useSearchParams();
  const severity = params.get("severity") ?? "";
  const offset = Number(params.get("offset") ?? "0") || 0;

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["changes", "history", offset, severity],
    queryFn: () =>
      fetchChanges({
        limit: PAGE_SIZE,
        offset,
        include_baseline: true,
        severity: severity || undefined,
      }),
  });

  const items = data?.items ?? [];

  return (
    <PageBlock grow scroll={false}>
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        <Stack gap="sm">
          <Typography variant="body" className="text-sm text-[var(--foreground-muted)]">
            All recorded changes, including baseline rows excluded from the Feed.
          </Typography>
          {items.length === 0 ? (
            <Typography variant="body" className="text-[var(--foreground-muted)]">
              No changes recorded yet.
            </Typography>
          ) : (
            <Table className="w-full table-fixed">
              <TableHeader>
                <TableRow>
                  <TableHead className="w-[6rem]">Run</TableHead>
                  <TableHead className="w-[8rem]">Type</TableHead>
                  <TableHead>Page</TableHead>
                  <TableHead className="w-[8rem]">Severity</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.map((c) => (
                  <TableRow key={c.id}>
                    <TableCell>#{c.run_id}</TableCell>
                    <TableCell>
                      <Badge variant="outline">{c.change_type}</Badge>
                    </TableCell>
                    <TableCell className="truncate">{c.display_name ?? c.page_key}</TableCell>
                    <TableCell>{c.detail?.severity ?? "—"}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
          {data && data.total > offset + items.length ? (
            <Typography variant="caption">
              Showing {offset + 1}–{offset + items.length} of {data.total}. Open Changes for full filters and diffs.
            </Typography>
          ) : null}
        </Stack>
      </StateBoundary>
    </PageBlock>
  );
}
