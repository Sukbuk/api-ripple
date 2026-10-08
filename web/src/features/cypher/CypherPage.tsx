import { Button, Card, CardContent, CardHeader, CardTitle, Stack, Textarea, Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@adsk/weave-shadcn";
import { useState } from "react";
import { postJson } from "@/api/client";

const EXAMPLES = [
  "MATCH (n:Scope) RETURN n.caption AS scope LIMIT 25",
  "MATCH (a:Api)-[:HAS_RESOURCE]->(r:Resource) RETURN a.caption, r.caption LIMIT 20",
];

export default function CypherPage() {
  const [query, setQuery] = useState(EXAMPLES[0]);
  const [rows, setRows] = useState<Record<string, unknown>[]>([]);
  const [error, setError] = useState<string | null>(null);

  const run = async () => {
    setError(null);
    try {
      const res = await postJson<{ rows: Record<string, unknown>[] }>("/api/cypher", { query });
      setRows(res.rows);
    } catch (e) {
      setError(String(e));
      setRows([]);
    }
  };

  const columns = rows[0] ? Object.keys(rows[0]) : [];

  return (
    <Stack gap="md">
      <Card>
        <CardHeader><CardTitle>Cypher console (read-only)</CardTitle></CardHeader>
        <CardContent>
          <Stack gap="sm">
            <Textarea value={query} onChange={(e) => setQuery(e.target.value)} rows={6} />
            <Stack direction="row" gap="sm">
              <Button variant="solid" onClick={run}>Run</Button>
              {EXAMPLES.map((ex) => (
                <Button key={ex} variant="outline" size="sm" onClick={() => setQuery(ex)}>Example</Button>
              ))}
            </Stack>
            {error && <p className="text-sm text-red-600">{error}</p>}
          </Stack>
        </CardContent>
      </Card>
      <Table>
        <TableHeader>
          <TableRow>{columns.map((c) => <TableHead key={c}>{c}</TableHead>)}</TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row, i) => (
            <TableRow key={i}>
              {columns.map((c) => <TableCell key={c}>{String(row[c])}</TableCell>)}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Stack>
  );
}
