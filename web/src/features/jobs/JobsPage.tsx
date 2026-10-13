import { Button, Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { ApiError, api, postEmpty } from "@/api/client";
import PageHeader from "@/components/PageHeader";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { notify } from "@adsk/weave-shadcn";

type JobRow = {
  id: number;
  kind: string;
  status: string;
  message?: string;
  phase_key?: string;
};

export default function JobsPage() {
  useDocumentTitle("Jobs");
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["jobs"],
    queryFn: () => api<JobRow[]>("/api/jobs"),
    refetchInterval: 3000,
  });

  const cancel = async (id: number) => {
    try {
      await postEmpty(`/api/jobs/${id}/cancel`);
      void refetch();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Cancel failed";
      notify({ variant: "error", title: "Cancel failed", description: msg });
    }
  };

  return (
    <>
      <PageHeader title="Jobs" description="Background tasks and progress for sync, graph, and exports." />
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>ID</TableHead>
              <TableHead>Kind</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Phase</TableHead>
              <TableHead>Message</TableHead>
              <TableHead />
            </TableRow>
          </TableHeader>
          <TableBody>
            {(data ?? []).map((j) => (
              <TableRow key={j.id}>
                <TableCell>{j.id}</TableCell>
                <TableCell>{j.kind}</TableCell>
                <TableCell>{j.status}</TableCell>
                <TableCell>{j.phase_key ?? "—"}</TableCell>
                <TableCell>{j.message ?? ""}</TableCell>
                <TableCell>
                  {(j.status === "running" || j.status === "queued") && (
                    <Button size="sm" variant="outline" onClick={() => void cancel(j.id)}>
                      Cancel
                    </Button>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </StateBoundary>
    </>
  );
}
