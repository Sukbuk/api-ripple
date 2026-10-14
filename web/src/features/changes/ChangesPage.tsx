import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
  Badge,
  Button,
  Pagination,
  PaginationContent,
  PaginationItem,
  PaginationLink,
  PaginationNext,
  PaginationPrevious,
  SearchInput,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  TextLink,
  Timestamp,
  Typography,
} from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { useMemo, type ChangeEvent, type MouseEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "@/api/client";
import PageHeader from "@/components/PageHeader";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";

type ChangeItem = {
  id: number;
  run_id: number;
  change_type: string;
  display_name?: string;
  page_key: string;
  portal_url?: string;
  source_id?: string;
  run_started_at?: string;
  detail?: Record<string, unknown>;
};

type ChangesResponse = {
  items: ChangeItem[];
  total: number;
  limit: number;
  offset: number;
};

const PAGE_SIZE = 25;

export default function ChangesPage() {
  useDocumentTitle("Changes");
  const [params, setParams] = useSearchParams();

  const offset = Number(params.get("offset") ?? "0") || 0;
  const runId = params.get("run_id") ?? "";
  const changeType = params.get("type") ?? "";
  const sourceId = params.get("source") ?? "";
  const q = params.get("q") ?? "";

  const queryKey = ["changes", offset, runId, changeType, sourceId, q];

  const { data, isLoading, error, refetch, isFetching } = useQuery({
    queryKey,
    queryFn: () => {
      const sp = new URLSearchParams({
        limit: String(PAGE_SIZE),
        offset: String(offset),
      });
      if (runId) sp.set("run_id", runId);
      if (changeType) sp.set("change_type", changeType);
      if (sourceId) sp.set("source_id", sourceId);
      if (q) sp.set("q", q);
      return api<ChangesResponse>(`/api/changes?${sp.toString()}`);
    },
  });

  const { data: runs } = useQuery({
    queryKey: ["change-runs"],
    queryFn: () => api<{ id: number; started_at: string; status: string }[]>("/api/changes/runs"),
  });

  const grouped = useMemo(() => {
    const items = data?.items ?? [];
    const map = new Map<number, ChangeItem[]>();
    for (const c of items) {
      const list = map.get(c.run_id) ?? [];
      list.push(c);
      map.set(c.run_id, list);
    }
    return [...map.entries()].sort((a, b) => b[0] - a[0]);
  }, [data?.items]);

  const setFilter = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    next.set("offset", "0");
    setParams(next);
  };

  const page = Math.floor(offset / PAGE_SIZE) + 1;
  const totalPages = Math.max(1, Math.ceil((data?.total ?? 0) / PAGE_SIZE));

  const goPage = (p: number) => {
    const next = new URLSearchParams(params);
    next.set("offset", String((p - 1) * PAGE_SIZE));
    setParams(next);
  };

  return (
    <>
      <PageHeader
        title="Changes"
        description="Documentation diffs grouped by sync run."
      />
      <Stack gap="md">
        <Stack direction="row" gap="sm" className="flex-wrap items-end">
          <SearchInput
            className="min-w-[12rem] flex-1"
            placeholder="Search pages…"
            value={q}
            onChange={(e: ChangeEvent<HTMLInputElement>) => setFilter("q", e.target.value)}
            aria-label="Search changes"
          />
          <Select value={changeType || "all"} onValueChange={(v: string) => setFilter("type", v === "all" ? "" : v)}>
            <SelectTrigger className="w-36" aria-label="Change type">
              <SelectValue placeholder="Type" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All types</SelectItem>
              <SelectItem value="page">Page</SelectItem>
              <SelectItem value="endpoint">Endpoint</SelectItem>
              <SelectItem value="status">Status code</SelectItem>
              <SelectItem value="scope">Scope</SelectItem>
              <SelectItem value="param">Parameter</SelectItem>
              <SelectItem value="body">Body</SelectItem>
              <SelectItem value="sample">Sample</SelectItem>
              <SelectItem value="prose">Prose</SelectItem>
            </SelectContent>
          </Select>
          <Select value={runId || "all"} onValueChange={(v: string) => setFilter("run_id", v === "all" ? "" : v)}>
            <SelectTrigger className="w-40" aria-label="Run">
              <SelectValue placeholder="Run" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All runs</SelectItem>
              {(runs ?? []).map((r) => (
                <SelectItem key={r.id} value={String(r.id)}>
                  Run #{r.id}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {(q || changeType || runId || sourceId) ? (
            <Button variant="outline" size="sm" onClick={() => setParams({})}>
              Clear filters
            </Button>
          ) : null}
        </Stack>

        <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
          {isFetching && !isLoading ? (
            <Typography variant="body" className="text-sm text-[var(--foreground-muted)]">Updating…</Typography>
          ) : null}
          {(data?.items ?? []).length === 0 ? (
            <Typography variant="body" className="text-[var(--foreground-muted)]">
              No changes yet — they appear after your second sync.
            </Typography>
          ) : (
            <Stack gap="lg">
              {grouped.map(([run, items]) => {
                const started = items[0]?.run_started_at;
                return (
                  <div key={run}>
                    <Typography variant="label" className="sticky top-0 z-10 bg-background py-1">
                      Run #{run}
                      {started ? <> · <Timestamp date={started} /></> : null}
                    </Typography>
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>Type</TableHead>
                          <TableHead>Page</TableHead>
                          <TableHead>Source</TableHead>
                          <TableHead />
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {items.map((c) => (
                          <TableRow key={c.id}>
                            <TableCell>
                              <Badge variant="outline">{c.change_type}</Badge>
                            </TableCell>
                            <TableCell>{c.display_name ?? c.page_key}</TableCell>
                            <TableCell>{c.source_id ?? "—"}</TableCell>
                            <TableCell>
                              <Stack direction="row" gap="sm">
                                {c.portal_url ? (
                                  <TextLink href={c.portal_url} external>Portal</TextLink>
                                ) : null}
                                <Link className="text-sm underline" to={`/graph?focus=${encodeURIComponent(c.page_key)}`}>
                                  Graph
                                </Link>
                              </Stack>
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                    <Accordion type="single" collapsible className="mt-2">
                      {items
                        .filter((c) => c.detail && Object.keys(c.detail).length > 0)
                        .slice(0, 5)
                        .map((c) => (
                          <AccordionItem key={`d-${c.id}`} value={`d-${c.id}`}>
                            <AccordionTrigger>Detail — {c.display_name ?? c.page_key}</AccordionTrigger>
                            <AccordionContent>
                              <pre className="max-h-48 overflow-auto rounded border p-2 text-xs">
                                {JSON.stringify(c.detail, null, 2)}
                              </pre>
                            </AccordionContent>
                          </AccordionItem>
                        ))}
                    </Accordion>
                  </div>
                );
              })}
            </Stack>
          )}

          {totalPages > 1 ? (
            <Pagination>
              <PaginationContent>
                <PaginationItem>
                  <PaginationPrevious
                    href="#"
                    onClick={(e: MouseEvent) => {
                      e.preventDefault();
                      if (page > 1) goPage(page - 1);
                    }}
                  />
                </PaginationItem>
                <PaginationItem>
                  <PaginationLink href="#" isActive onClick={(e: MouseEvent) => e.preventDefault()}>
                    {page} / {totalPages}
                  </PaginationLink>
                </PaginationItem>
                <PaginationItem>
                  <PaginationNext
                    href="#"
                    onClick={(e: MouseEvent) => {
                      e.preventDefault();
                      if (page < totalPages) goPage(page + 1);
                    }}
                  />
                </PaginationItem>
              </PaginationContent>
            </Pagination>
          ) : null}
        </StateBoundary>
      </Stack>
    </>
  );
}
