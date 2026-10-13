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
  Textarea,
} from "@adsk/weave-shadcn";
import { useState } from "react";
import type { ChangeEvent } from "react";
import { ApiError, postJson } from "@/api/client";
import PageHeader from "@/components/PageHeader";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";

const EXAMPLES = [
  { label: "Scopes sample", query: "MATCH (n:Scope) RETURN n.caption AS scope LIMIT 25" },
  {
    label: "API resources",
    query: "MATCH (a:Api)-[:HAS_RESOURCE]->(r:Resource) RETURN a.caption, r.caption LIMIT 20",
  },
];

export default function CypherPage() {
  useDocumentTitle("Cypher");
  const [query, setQuery] = useState(EXAMPLES[0].query);
  const [rows, setRows] = useState<Record<string, unknown>[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  const run = async () => {
    setError(null);
    setRunning(true);
    try {
      const res = await postJson<{ rows: Record<string, unknown>[] }>("/api/cypher", { query });
      setRows(res.rows);
    } catch (e) {
      setError(e instanceof ApiError ? `${e.message}${e.hint ? ` — ${e.hint}` : ""}` : "Query failed");
      setRows([]);
    } finally {
      setRunning(false);
    }
  };

  const columns = rows[0] ? Object.keys(rows[0]) : [];

  return (
    <Stack gap="md">
      <PageHeader
        title="Cypher"
        description="Read-only Neo4j console for power users."
      />
      <Card>
        <CardHeader><CardTitle>Query</CardTitle></CardHeader>
        <CardContent>
          <Stack gap="sm">
            <Textarea value={query} onChange={(e: ChangeEvent<HTMLTextAreaElement>) => setQuery(e.target.value)} rows={6} />
            <Stack direction="row" gap="sm" className="flex-wrap">
              <Button variant="solid" onClick={() => void run()} disabled={running} aria-busy={running}>
                Run
              </Button>
              {EXAMPLES.map((ex) => (
                <Button key={ex.label} variant="outline" size="sm" onClick={() => setQuery(ex.query)}>
                  {ex.label}
                </Button>
              ))}
            </Stack>
            {error ? <Banner variant="error" title="Query failed" description={error} /> : null}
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
