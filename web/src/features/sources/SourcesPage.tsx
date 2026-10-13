import { Button, Switch, Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@adsk/weave-shadcn";
import { appNotify } from "@/lib/notifyApp";
import { useQuery } from "@tanstack/react-query";
import { ApiError, api, postJson } from "@/api/client";
import PageHeader from "@/components/PageHeader";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";

export default function SourcesPage() {
  useDocumentTitle("Sources");
  const { data: sources, isLoading, error, refetch } = useQuery({
    queryKey: ["sources"],
    queryFn: () => api<{ id: string; title: string; enabled: boolean }[]>("/api/sources"),
  });
  const { data: stats } = useQuery({
    queryKey: ["source-stats"],
    queryFn: () => api<{ source_id: string; pages: number; endpoints: number }[]>("/api/sources/stats"),
  });

  const statMap = new Map((stats ?? []).map((s) => [s.source_id, s]));

  const toggle = async (id: string, enabled: boolean) => {
    try {
      await api(`/api/sources/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled }),
      });
      void refetch();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Update failed";
      appNotify({ variant: "error", title: "Could not update source", description: msg });
    }
  };

  return (
    <>
      <PageHeader title="Sources" description="TOC sources included in each sync run." />
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Source</TableHead>
              <TableHead>Title</TableHead>
              <TableHead>Pages</TableHead>
              <TableHead>Endpoints</TableHead>
              <TableHead>Enabled</TableHead>
              <TableHead />
            </TableRow>
          </TableHeader>
          <TableBody>
            {(sources ?? []).map((s) => {
              const st = statMap.get(s.id);
              return (
                <TableRow key={s.id}>
                  <TableCell>{s.id}</TableCell>
                  <TableCell>{s.title}</TableCell>
                  <TableCell>{st?.pages ?? 0}</TableCell>
                  <TableCell>{st?.endpoints ?? 0}</TableCell>
                  <TableCell>
                    <Switch checked={s.enabled} onCheckedChange={(v: boolean) => void toggle(s.id, v)} />
                  </TableCell>
                  <TableCell>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        postJson<{ ok?: boolean; error?: string | null; status?: number }>(
                          `/api/sources/${s.id}/validate`,
                          {},
                        )
                          .then((res) =>
                            appNotify({
                              title: res.ok ? "Source OK" : "Validation issue",
                              description: res.error
                                ? String(res.error)
                                : `${s.id} (HTTP ${String(res.status ?? "—")})`,
                            }),
                          )
                          .catch((err) => {
                            const msg = err instanceof ApiError ? err.message : "Validate failed";
                            appNotify({ variant: "error", title: "Validate failed", description: msg });
                          })
                      }
                    >
                      Validate
                    </Button>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </StateBoundary>
    </>
  );
}
