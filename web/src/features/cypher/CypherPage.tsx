import { STORAGE_KEYS } from "@/brand";
import {
  BannerDescription,
  BannerTitle,
  Button,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Textarea,
  Typography,
} from "@adsk/weave-shadcn";
import { useCallback, useState } from "react";
import type { ChangeEvent, KeyboardEvent } from "react";
import { ApiError, postJson } from "@/api/client";
import DismissibleBanner from "@/components/DismissibleBanner";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";

const HISTORY_KEY = STORAGE_KEYS.cypherHistory.key;
const MAX_HISTORY = 20;

const EXAMPLES = [
  {
    label: "Top endpoints by PageRank",
    query: "MATCH (n:Endpoint) WHERE n.pagerank IS NOT NULL RETURN n.caption AS name, n.pagerank AS rank ORDER BY rank DESC LIMIT 10",
  },
  {
    label: "API resources",
    query: "MATCH (a:Api)-[:HAS_RESOURCE]->(r:Resource) RETURN a.caption, r.caption LIMIT 20",
  },
];

type CypherResult = {
  rows: Record<string, unknown>[];
  elapsed_ms?: number;
  truncated?: boolean;
};

function loadHistory(): string[] {
  try {
    const raw = localStorage.getItem(HISTORY_KEY);
    return raw ? (JSON.parse(raw) as string[]) : [];
  } catch {
    return [];
  }
}

function pushHistory(query: string): void {
  const trimmed = query.trim();
  if (!trimmed) return;
  const prev = loadHistory().filter((q) => q !== trimmed);
  const next = [trimmed, ...prev].slice(0, MAX_HISTORY);
  localStorage.setItem(HISTORY_KEY, JSON.stringify(next));
}

export default function CypherPage() {
  useDocumentTitle("Cypher");
  const [query, setQuery] = useState(EXAMPLES[0].query);
  const [rows, setRows] = useState<Record<string, unknown>[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [elapsed, setElapsed] = useState<number | null>(null);
  const [history, setHistory] = useState<string[]>(() => loadHistory());

  const run = useCallback(async () => {
    setError(null);
    setRunning(true);
    const t0 = performance.now();
    try {
      const res = await postJson<CypherResult>("/api/cypher", { query });
      setRows(res.rows ?? []);
      setElapsed(res.elapsed_ms ?? Math.round(performance.now() - t0));
      pushHistory(query);
      setHistory(loadHistory());
    } catch (e) {
      setError(e instanceof ApiError ? `${e.message}${e.hint ? ` — ${e.hint}` : ""}` : "Query failed");
      setRows([]);
      setElapsed(null);
    } finally {
      setRunning(false);
    }
  }, [query]);

  const columns = rows[0] ? Object.keys(rows[0]) : [];

  return (
    <PageFrame
      title="Cypher"
      description="Read-only Neo4j console for power users (Ctrl+Enter to run)."
      before={(
        <DismissibleBanner
          variant="informational"
          bannerKey="cypher-readonly-hint"
          notifyTitle="Cypher is read-only"
          notifyDescription="Writes are rejected. Results capped at 500 rows with a 30s timeout."
        >
          <BannerTitle>Read-only</BannerTitle>
          <BannerDescription>Writes are rejected. Results capped at 500 rows with a 30s timeout.</BannerDescription>
        </DismissibleBanner>
      )}
    >
      <PageBlock title="Query" className="shrink-0">
          <Stack gap="sm">
            <Textarea
              value={query}
              onChange={(e: ChangeEvent<HTMLTextAreaElement>) => setQuery(e.target.value)}
              rows={8}
              className="font-mono text-sm"
              onKeyDown={(e: KeyboardEvent<HTMLTextAreaElement>) => {
                if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
                  e.preventDefault();
                  void run();
                }
              }}
            />
            <Stack direction="row" gap="sm" className="flex-wrap items-center">
              <Button variant="solid" onClick={() => void run()} disabled={running} aria-busy={running}>
                Run
              </Button>
              {elapsed != null ? (
                <Typography variant="body" className="text-sm text-[var(--foreground-muted)]">
                  {rows.length} rows · {elapsed} ms
                </Typography>
              ) : null}
              {EXAMPLES.map((ex) => (
                <Button key={ex.label} variant="outline" size="sm" onClick={() => setQuery(ex.query)}>
                  {ex.label}
                </Button>
              ))}
            </Stack>
            {error ? (
              <DismissibleBanner
                variant="error"
                role="alert"
                resetKey={error}
                notifyTitle="Query failed"
                notifyDescription={error}
              >
                <BannerTitle>Query failed</BannerTitle>
                <BannerDescription>{error}</BannerDescription>
              </DismissibleBanner>
            ) : null}
            {history.length > 0 ? (
              <Stack gap="xs">
                <Typography variant="label">History</Typography>
                {history.slice(0, 5).map((h) => (
                  <Button key={h} variant="ghost" size="sm" className="h-auto justify-start font-mono text-xs" onClick={() => setQuery(h)}>
                    {h.slice(0, 80)}{h.length > 80 ? "…" : ""}
                  </Button>
                ))}
              </Stack>
            ) : null}
          </Stack>
      </PageBlock>
      <PageBlock grow title="Results">
      <Table className="w-full">
        <TableHeader>
          <TableRow>{columns.map((c) => <TableHead key={c}>{c}</TableHead>)}</TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row, i) => (
            <TableRow key={i}>
              {columns.map((c) => <TableCell key={c}>{formatCell(row[c])}</TableCell>)}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      </PageBlock>
    </PageFrame>
  );
}

function formatCell(value: unknown): string {
  if (value === null || value === undefined) return "null";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}
