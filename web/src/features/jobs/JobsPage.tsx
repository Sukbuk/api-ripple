import { Button, Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { api, postJson } from "@/api/client";

export default function JobsPage() {
  const { data, refetch } = useQuery({
    queryKey: ["jobs"],
    queryFn: () => api<{ id: number; kind: string; status: string; message: string }[]>("/api/jobs"),
    refetchInterval: 3000,
  });

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>ID</TableHead>
          <TableHead>Kind</TableHead>
          <TableHead>Status</TableHead>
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
            <TableCell>{j.message}</TableCell>
            <TableCell>
              {j.status === "running" && (
                <Button size="sm" variant="outline" onClick={() => postJson(`/api/jobs/${j.id}/cancel`, {}).then(refetch)}>
                  Cancel
                </Button>
              )}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
