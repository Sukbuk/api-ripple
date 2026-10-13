import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import PageHeader from "@/components/PageHeader";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";

export default function ChangesPage() {
  useDocumentTitle("Changes");
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["changes"],
    queryFn: () =>
      api<{ id: number; change_type: string; display_name: string; page_key: string; run_id: number }[]>(
        "/api/changes?limit=200",
      ),
  });

  return (
    <>
      <PageHeader
        title="Changes"
        description="Semantic diffs recorded on each sync run."
      />
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Run</TableHead>
              <TableHead>Type</TableHead>
              <TableHead>Page</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {(data ?? []).map((c) => (
              <TableRow key={c.id}>
                <TableCell>{c.run_id}</TableCell>
                <TableCell>{c.change_type}</TableCell>
                <TableCell>{c.display_name ?? c.page_key}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </StateBoundary>
    </>
  );
}
