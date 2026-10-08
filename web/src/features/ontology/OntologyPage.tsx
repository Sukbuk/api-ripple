import { Card, CardContent, CardHeader, CardTitle, Stack, Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";

export default function OntologyPage() {
  const { data } = useQuery({
    queryKey: ["ontology"],
    queryFn: () => api<{ version: number; node_types: Record<string, { description: string; category: string; color: string; lod: number }> }>("/api/ontology"),
  });
  const { data: meta } = useQuery({
    queryKey: ["meta-graph"],
    queryFn: () => api<{ nodes: { label: string; count?: number }[] }>("/api/ontology/meta-graph"),
  });

  const types = data ? Object.entries(data.node_types) : [];

  return (
    <Stack gap="md">
      <Card>
        <CardHeader><CardTitle>Ontology v{data?.version ?? "—"}</CardTitle></CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Type</TableHead>
                <TableHead>Category</TableHead>
                <TableHead>LOD</TableHead>
                <TableHead>Count</TableHead>
                <TableHead>Description</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {types.map(([name, t]) => {
                const count = meta?.nodes.find((n) => n.label === name)?.count;
                return (
                  <TableRow key={name}>
                    <TableCell><span style={{ color: t.color }}>{name}</span></TableCell>
                    <TableCell>{t.category}</TableCell>
                    <TableCell>{t.lod}</TableCell>
                    <TableCell>{count ?? "—"}</TableCell>
                    <TableCell>{t.description}</TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </Stack>
  );
}
