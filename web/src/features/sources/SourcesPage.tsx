import { Button, Switch, Table, TableBody, TableCell, TableHead, TableHeader, TableRow, notify } from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { api, postJson } from "@/api/client";

export default function SourcesPage() {
  const { data: sources, refetch } = useQuery({
    queryKey: ["sources"],
    queryFn: () => api<{ id: string; title: string; enabled: boolean }[]>("/api/sources"),
  });
  const { data: stats } = useQuery({
    queryKey: ["source-stats"],
    queryFn: () => api<{ source_id: string; pages: number; endpoints: number }[]>("/api/sources/stats"),
  });

  const statMap = new Map((stats ?? []).map((s) => [s.source_id, s]));

  const toggle = async (id: string, enabled: boolean) => {
    await api(`/api/sources/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ enabled }) });
    refetch();
  };

  return (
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
                <Switch checked={s.enabled} onCheckedChange={(v) => toggle(s.id, v)} />
              </TableCell>
              <TableCell>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    postJson<{ ok?: boolean; error?: string | null; status?: number }>(`/api/sources/${s.id}/validate`, {})
                      .then((res) =>
                        notify({
                          title: res.ok ? "Source OK" : "Validation issue",
                          description: res.error ? String(res.error) : `${s.id} (HTTP ${String(res.status ?? "—")})`,
                        }),
                      )
                      .catch((err) => notify({ title: "Validate failed", description: String(err) }))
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
  );
}
