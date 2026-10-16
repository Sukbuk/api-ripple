import {
  Badge,
  Button,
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
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  Tile,
  Timestamp,
  Typography,
} from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState, type ChangeEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import {
  fetchChangeRuns,
  fetchChanges,
  fetchChangesSummary,
  fetchVersionDiff,
  type ChangeRecord,
} from "@/api/tasSyncApi";
import DiffView from "@/ui/adapters/DiffView";

const PAGE_SIZE = 40;

type IntervalMode = "latest" | "all" | "custom";

function intervalRuns(
  mode: IntervalMode,
  runs: { id: number }[],
  fromRun: string,
  toRun: string,
): { from?: number; to?: number } {
  if (!runs.length) return {};
  if (mode === "latest") {
    const id = runs[0].id;
    return { from: id, to: id };
  }
  if (mode === "custom" && fromRun && toRun) {
    return { from: Number(fromRun), to: Number(toRun) };
  }
  return {};
}

export default function ChangesPage() {
  useDocumentTitle("Changes");
  const [params, setParams] = useSearchParams();
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [diffMode, setDiffMode] = useState<"semantic" | "unified" | "side-by-side">("semantic");

  const interval = (params.get("interval") ?? "latest") as IntervalMode;
  const fromRun = params.get("from_run") ?? "";
  const toRun = params.get("to_run") ?? "";
  const changeType = params.get("type") ?? "";
  const sourceId = params.get("source") ?? "";
  const severity = params.get("severity") ?? "";
  const q = params.get("q") ?? "";
  const offset = Number(params.get("offset") ?? "0") || 0;

  const { data: runs } = useQuery({
    queryKey: ["change-runs"],
    queryFn: () => fetchChangeRuns(40),
  });

  const bounds = useMemo(
    () => intervalRuns(interval, runs ?? [], fromRun, toRun),
    [interval, runs, fromRun, toRun],
  );

  const { data: summary } = useQuery({
    queryKey: ["changes-summary", bounds.from, bounds.to],
    queryFn: () => fetchChangesSummary(bounds.from, bounds.to),
  });

  const { data, isLoading, error, refetch, isFetching } = useQuery({
    queryKey: ["changes", offset, bounds, changeType, sourceId, severity, q],
    queryFn: () =>
      fetchChanges({
        limit: PAGE_SIZE,
        offset,
        from_run: bounds.from,
        to_run: bounds.to,
        change_type: changeType || undefined,
        source_id: sourceId || undefined,
        severity: severity || undefined,
        q: q || undefined,
      }),
  });

  const selected = useMemo(
    () => (data?.items ?? []).find((c) => c.id === selectedId) ?? null,
    [data?.items, selectedId],
  );

  const pageItems = useMemo(() => {
    const items = data?.items ?? [];
    const map = new Map<string, ChangeRecord[]>();
    for (const c of items) {
      const key = c.page_key;
      const list = map.get(key) ?? [];
      list.push(c);
      map.set(key, list);
    }
    return [...map.entries()];
  }, [data?.items]);

  const semanticItems = useMemo(() => {
    if (!selected) return [];
    const samePage = (data?.items ?? []).filter((c) => c.page_key === selected.page_key);
    return samePage.map((c) => ({
      category: c.change_type,
      message: c.detail?.message ?? c.change_type,
      severity: c.detail?.severity,
      path: c.detail?.path,
      before: c.detail?.before,
      after: c.detail?.after,
    }));
  }, [selected, data?.items]);

  const { data: versionDiff } = useQuery({
    queryKey: ["version-diff", selected?.page_id],
    enabled: Boolean(selected?.page_id && diffMode === "unified"),
    queryFn: async () => {
      const pageId = selected!.page_id!;
      const { fetchPageVersions } = await import("@/api/tasSyncApi");
      const versions = await fetchPageVersions(pageId, 10);
      const list = versions.versions;
      if (list.length < 2) return null;
      const toV = list[0].version_no;
      const fromV = list[1].version_no;
      return fetchVersionDiff(pageId, fromV, toV);
    },
  });

  const setFilter = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "offset") next.set("offset", "0");
    setParams(next);
  };

  const breaking = summary?.by_severity?.breaking ?? 0;

  return (
    <PageFrame
      title="Changes"
      description="Timeline of documentation updates with semantic and markdown diffs."
      actions={
        bounds.to ? (
          <Button variant="outline" size="sm" asChild>
            <a href={`/api/changes/digest/${bounds.to}`} download>Export run digest</a>
          </Button>
        ) : null
      }
      before={(
        <Stack gap="md" className="w-full shrink-0">
        <PageBlock>
        <Stack direction="row" gap="sm" className="flex-wrap">
          <Select
            value={interval}
            onValueChange={(v: string) => setFilter("interval", v === "latest" ? "" : v)}
          >
            <SelectTrigger className="w-44" aria-label="Interval">
              <SelectValue placeholder="Interval" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="latest">Last run</SelectItem>
              <SelectItem value="all">All runs</SelectItem>
              <SelectItem value="custom">Custom run range</SelectItem>
            </SelectContent>
          </Select>
          {interval === "custom" ? (
            <>
              <Select value={fromRun || "pick"} onValueChange={(v: string) => setFilter("from_run", v === "pick" ? "" : v)}>
                <SelectTrigger className="w-36"><SelectValue placeholder="From run" /></SelectTrigger>
                <SelectContent>
                  {(runs ?? []).map((r) => (
                    <SelectItem key={r.id} value={String(r.id)}>From #{r.id}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Select value={toRun || "pick"} onValueChange={(v: string) => setFilter("to_run", v === "pick" ? "" : v)}>
                <SelectTrigger className="w-36"><SelectValue placeholder="To run" /></SelectTrigger>
                <SelectContent>
                  {(runs ?? []).map((r) => (
                    <SelectItem key={r.id} value={String(r.id)}>To #{r.id}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </>
          ) : null}
        </Stack>
        </PageBlock>

        <PageBlock>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <Tile title="Total changes" description={String(summary?.total ?? 0)} className="w-full" />
          <Tile title="Breaking" description={String(breaking)} className="w-full" />
          <Tile title="Categories" description={String(Object.keys(summary?.by_category ?? {}).length)} className="w-full" />
        </div>
        </PageBlock>

        <PageBlock>
        <Stack direction="row" gap="sm" className="flex-wrap items-end">
          <SearchInput
            className="min-w-[12rem] flex-1"
            placeholder="Search pages…"
            value={q}
            onChange={(e: ChangeEvent<HTMLInputElement>) => setFilter("q", e.target.value)}
            aria-label="Search changes"
          />
          <Select value={changeType || "all"} onValueChange={(v: string) => setFilter("type", v === "all" ? "" : v)}>
            <SelectTrigger className="w-36" aria-label="Category">
              <SelectValue placeholder="Category" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All categories</SelectItem>
              <SelectItem value="endpoint">Endpoint</SelectItem>
              <SelectItem value="body">Body</SelectItem>
              <SelectItem value="param">Parameter</SelectItem>
              <SelectItem value="scope">Scope</SelectItem>
              <SelectItem value="prose">Prose</SelectItem>
              <SelectItem value="page">Page</SelectItem>
            </SelectContent>
          </Select>
          <Select value={severity || "all"} onValueChange={(v: string) => setFilter("severity", v === "all" ? "" : v)}>
            <SelectTrigger className="w-36" aria-label="Severity">
              <SelectValue placeholder="Severity" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All severities</SelectItem>
              <SelectItem value="breaking">Breaking</SelectItem>
              <SelectItem value="additive">Additive</SelectItem>
              <SelectItem value="docs">Docs</SelectItem>
            </SelectContent>
          </Select>
        </Stack>
        </PageBlock>
        </Stack>
      )}
    >
        <PageBlock grow scroll={false}>
        <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
          {isFetching && !isLoading ? (
            <Typography variant="body" className="text-sm text-[var(--foreground-muted)]">Updating…</Typography>
          ) : null}
          {(data?.items ?? []).length === 0 ? (
            <Typography variant="body" className="text-[var(--foreground-muted)]">
              No changes in this interval — run a second sync to see diffs.
            </Typography>
          ) : (
            <div className="grid h-full min-h-0 flex-1 grid-cols-1 gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(280px,22rem)]">
              <div className="min-h-0 overflow-auto rounded-md border border-[var(--border)] bg-[var(--surface-100)]">
              <Table className="w-full">
                <TableHeader>
                  <TableRow>
                    <TableHead>Page</TableHead>
                    <TableHead>Changes</TableHead>
                    <TableHead>Run</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {pageItems.map(([pageKey, rows]) => {
                    const head = rows[0];
                    const active = selected?.page_key === pageKey;
                    return (
                      <TableRow
                        key={pageKey}
                        className={active ? "bg-[var(--surface-200)]" : "cursor-pointer"}
                        onClick={() => setSelectedId(head.id)}
                      >
                        <TableCell>
                          <Stack gap="xs">
                            <Typography variant="body">{head.display_name ?? pageKey}</Typography>
                            {head.note_path ? (
                              <Link className="text-xs underline" to={`/vault/${head.note_path.split("/").map(encodeURIComponent).join("/")}`}>
                                Open in vault
                              </Link>
                            ) : null}
                          </Stack>
                        </TableCell>
                        <TableCell>
                          <Stack direction="row" gap="xs" className="flex-wrap">
                            {rows.slice(0, 4).map((r) => (
                              <Badge key={r.id} variant="outline">{r.change_type}</Badge>
                            ))}
                            {rows.length > 4 ? <Badge>+{rows.length - 4}</Badge> : null}
                          </Stack>
                        </TableCell>
                        <TableCell>
                          #{head.run_id}
                          {head.run_started_at ? (
                            <Typography variant="caption" as="span" className="ml-1">
                              <Timestamp date={head.run_started_at} />
                            </Typography>
                          ) : null}
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
              </div>

              <Stack gap="sm" className="min-h-0 overflow-auto rounded border border-[var(--border)] p-3 lg:max-h-full">
                {!selected ? (
                  <Typography variant="body" className="text-[var(--foreground-muted)]">
                    Select a page to inspect diffs.
                  </Typography>
                ) : (
                  <>
                    <Typography variant="label">{selected.display_name ?? selected.page_key}</Typography>
                    <Tabs
                      value={diffMode}
                      onValueChange={(v: string) =>
                        setDiffMode(v as "semantic" | "unified" | "side-by-side")
                      }
                    >
                      <TabsList>
                        <TabsTrigger value="semantic">Semantic</TabsTrigger>
                        <TabsTrigger value="side-by-side">Side by side</TabsTrigger>
                        <TabsTrigger value="unified" disabled={!selected.page_id}>Unified</TabsTrigger>
                      </TabsList>
                      <TabsContent value="semantic">
                        <DiffView items={semanticItems} />
                      </TabsContent>
                      <TabsContent value="side-by-side">
                        <DiffView mode="side-by-side" items={semanticItems} />
                      </TabsContent>
                      <TabsContent value="unified">
                        <DiffView
                          mode="unified"
                          items={[]}
                          unifiedText={versionDiff?.unified_diff ?? "Loading versions…"}
                        />
                      </TabsContent>
                    </Tabs>
                  </>
                )}
              </Stack>
            </div>
          )}
        </StateBoundary>
        </PageBlock>
    </PageFrame>
  );
}
