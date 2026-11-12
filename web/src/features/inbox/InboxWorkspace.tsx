import {
  Badge,
  Button,
  DiffView,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Stack,
  Typography,
  OperationBadge,
  RiskBadge,
} from "@adsk/weave-shadcn";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";
import { api } from "@/api/client";
import {
  createInsight,
  fetchInbox,
  fetchInboxEvidence,
  fetchVersionDiff,
  fetchWatchlists,
  markWatchlistSeen,
  type InboxGroup,
  muteChange,
  reviewChanges,
  undoReview,
  type InboxItem,
} from "@/api/endpoints";
import { InboxGroups, InsightPreview, MutesPanel } from "./InboxPanels";
import ExplainChangeButton from "@/features/ai/ExplainChangeButton";
import WatchlistDialog from "./WatchlistDialog";
import { evidenceText, isTypingTarget, keyAction, moveSelection, weaveRisk } from "./inboxModel";

const ALL = "all";

type InboxWorkspaceProps = {
  embedded?: boolean;
};

function obsidianUri(vaultDir: string, notePath: string): string {
  const vault = vaultDir.replace(/[/\\]+$/, "").split(/[/\\]/).pop() ?? vaultDir;
  const file = notePath.replace(/\\/g, "/");
  return `obsidian://open?vault=${encodeURIComponent(vault)}&file=${encodeURIComponent(file)}`;
}

export default function InboxWorkspace({ embedded = false }: InboxWorkspaceProps) {
  const queryClient = useQueryClient();
  const [searchParams] = useSearchParams();
  const [status, setStatus] = useState("open");
  const [risk, setRisk] = useState(ALL);
  const [watchlist, setWatchlist] = useState(ALL);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [lastReview, setLastReview] = useState<Record<string, string> | null>(null);
  const [message, setMessage] = useState("");
  const [view, setView] = useState<"list" | "groups">("list");
  const [sourceFilter, setSourceFilter] = useState<string | undefined>(undefined);
  const [runFilter, setRunFilter] = useState<number | undefined>(undefined);
  const [watchlistsOpen, setWatchlistsOpen] = useState(false);

  const config = useQuery({
    queryKey: ["config"],
    queryFn: () => api<{ settings: Record<string, unknown> }>("/api/config"),
  });
  const vaultDir = String(config.data?.settings?.vault_dir ?? "");

  const watchlists = useQuery({ queryKey: ["watchlists"], queryFn: fetchWatchlists });
  const inbox = useQuery({
    queryKey: ["inbox", status, risk, watchlist, sourceFilter, runFilter],
    queryFn: () =>
      fetchInbox({
        status,
        risk: risk === ALL ? undefined : risk,
        source_id: sourceFilter,
        run_id: runFilter,
        watchlist_id: watchlist === ALL ? undefined : Number(watchlist),
      }),
  });
  const items = useMemo(() => inbox.data?.items ?? [], [inbox.data]);
  const selected = items.find((i) => i.id === selectedId) ?? null;

  useEffect(() => {
    const raw = searchParams.get("change");
    if (!raw || !/^\d+$/.test(raw)) return;
    const id = Number(raw);
    if (items.some((i) => i.id === id)) {
      setSelectedId(id);
    }
  }, [searchParams, items]);

  const refresh = useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: ["inbox"] });
    void queryClient.invalidateQueries({ queryKey: ["inbox-groups"] });
    void queryClient.invalidateQueries({ queryKey: ["inbox-mutes"] });
    void queryClient.invalidateQueries({ queryKey: ["watchlists"] });
  }, [queryClient]);

  const drillDown = (g: InboxGroup) => {
    setSourceFilter(g.source_id ?? undefined);
    setRunFilter(g.run_id);
    setRisk(g.technical_risk);
    setView("list");
    setMessage(`Showing every change in this group (run ${g.run_id}).`);
  };
  const clearDrill = () => {
    setSourceFilter(undefined);
    setRunFilter(undefined);
    setRisk(ALL);
  };
  const chooseWatchlist = (value: string) => {
    setWatchlist(value);
    if (value !== ALL) {
      void markWatchlistSeen(Number(value)).then(() =>
        queryClient.invalidateQueries({ queryKey: ["watchlists"] }),
      );
    }
  };

  const review = useMutation({
    mutationFn: (v: { item: InboxItem; status: string; reason?: string }) =>
      reviewChanges([v.item.id], v.status, v.reason),
    onSuccess: (res, v) => {
      setLastReview(res.previous);
      setMessage(`Marked ${v.status}. Press undo to take it back.`);
      refresh();
    },
    onError: (e) => setMessage(e instanceof Error ? e.message : "The change was not updated."),
  });
  const undo = useMutation({
    mutationFn: () => undoReview(lastReview ?? {}),
    onSuccess: () => {
      setLastReview(null);
      setMessage("Undone.");
      refresh();
    },
  });
  const mute = useMutation({
    mutationFn: (item: InboxItem) => muteChange(item.page_key, 7),
    onSuccess: (res) => {
      setMessage(`Muted this page until ${res.expires_at.slice(0, 10)}. Mutes always expire.`);
      refresh();
    },
  });
  const insight = useMutation({
    mutationFn: (item: InboxItem) =>
      createInsight([item.id], (item.display_name ?? item.page_key).slice(0, 100)),
    onSuccess: (res) => {
      setMessage(`Insight draft created at ${res.path}.`);
      refresh();
    },
    onError: (e) => setMessage(e instanceof Error ? e.message : "The insight was not created."),
  });

  const diff = useQuery({
    queryKey: ["inbox-evidence", selected?.id],
    enabled: Boolean(selected?.evidence_available),
    queryFn: async () => {
      const passage = await fetchInboxEvidence(selected!.id);
      if (passage.unified_diff) return { unified_diff: passage.unified_diff };
      if (selected?.page_id && selected.before_no && selected.after_no) {
        const full = await fetchVersionDiff(selected.page_id, selected.before_no, selected.after_no);
        return { unified_diff: full.unified_diff };
      }
      return { unified_diff: "" };
    },
  });

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (isTypingTarget(event.target)) return;
      const action = keyAction(event);
      if (!action) return;
      if (action === "next" || action === "previous") {
        event.preventDefault();
        setSelectedId((id) => moveSelection(items, id, action === "next" ? 1 : -1));
        return;
      }
      if (!selected) return;
      event.preventDefault();
      if (action === "save") review.mutate({ item: selected, status: "saved" });
      if (action === "reviewed") review.mutate({ item: selected, status: "reviewed" });
      if (action === "dismiss") review.mutate({ item: selected, status: "dismissed", reason: "irrelevant" });
      if (action === "insight") insight.mutate(selected);
      if (action === "open" && selected.portal_url) window.open(selected.portal_url, "_blank", "noopener");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [items, selected, review, insight]);

  const filters = (
    <PageBlock>
      <Stack direction="row" gap="sm" className="flex-wrap items-center">
        <Select value={status} onValueChange={setStatus}>
          <SelectTrigger className="w-40" aria-label="Review state">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="open">Open</SelectItem>
            <SelectItem value="saved">Saved</SelectItem>
            <SelectItem value="reviewed">Reviewed</SelectItem>
            <SelectItem value="dismissed">Dismissed</SelectItem>
            <SelectItem value="all">All</SelectItem>
          </SelectContent>
        </Select>
        <Select value={risk} onValueChange={setRisk}>
          <SelectTrigger className="w-44" aria-label="Risk">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Any risk</SelectItem>
            <SelectItem value="breaking">Breaking</SelectItem>
            <SelectItem value="potential_breaking">May break</SelectItem>
            <SelectItem value="non_breaking">Compatible</SelectItem>
            <SelectItem value="docs_only">Docs</SelectItem>
            <SelectItem value="unknown">Unclassified</SelectItem>
          </SelectContent>
        </Select>
        <Select value={watchlist} onValueChange={chooseWatchlist}>
          <SelectTrigger className="w-52" aria-label="Watchlist">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Everything</SelectItem>
            {(watchlists.data?.items ?? []).map((w) => (
              <SelectItem key={w.id} value={String(w.id)}>
                {w.name} ({w.unread} unread)
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Button variant="outline" size="sm" onClick={() => setWatchlistsOpen(true)}>
          Manage watchlists
        </Button>
        <Button
          variant="outline"
          size="sm"
          aria-pressed={view === "groups"}
          onClick={() => setView(view === "groups" ? "list" : "groups")}
        >
          {view === "groups" ? "Show list" : "Group changes"}
        </Button>
        {sourceFilter || runFilter != null ? (
          <Button variant="outline" size="sm" onClick={clearDrill}>
            Clear group filter
          </Button>
        ) : null}
        <Button variant="outline" size="sm" disabled={!lastReview} onClick={() => undo.mutate()}>
          Undo
        </Button>
        <Typography variant="caption" role="status" aria-live="polite">
          {message || `${inbox.data?.total ?? 0} changes`}
        </Typography>
      </Stack>
    </PageBlock>
  );

  const workspace = (
    <>
      {embedded ? filters : null}
      <PageBlock grow scroll={false}>
        <StateBoundary isLoading={inbox.isLoading} error={inbox.error} onRetry={() => void inbox.refetch()}>
          {view === "groups" ? (
            <InboxGroups status={status} onDrill={drillDown} />
          ) : items.length === 0 ? (
            <Typography variant="body" className="text-[var(--foreground-muted)]">
              Nothing to review here. Run a sync, or widen the filters.
            </Typography>
          ) : (
            <div className="grid h-full min-h-0 flex-1 grid-cols-1 gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(300px,26rem)]">
              <ul
                className="min-h-0 list-none overflow-auto rounded-md border border-[var(--border)] bg-[var(--surface-100)] p-0"
                aria-label="Changes to review"
              >
                {items.map((item) => (
                  <li key={item.id}>
                    <button
                      type="button"
                      aria-current={item.id === selectedId ? "true" : undefined}
                      onClick={() => setSelectedId(item.id)}
                      className={`flex w-full flex-col gap-1 border-b border-[var(--border)] px-3 py-2 text-left ${
                        item.id === selectedId ? "bg-[var(--surface-200)]" : ""
                      }`}
                    >
                      <span className="flex flex-wrap items-center gap-2">
                        <RiskBadge risk={weaveRisk(item.technical_risk)} />
                        {item.operation === "added" || item.operation === "removed" || item.operation === "modified" ? (
                          <OperationBadge operation={item.operation} />
                        ) : null}
                        {item.review_status !== "new" ? <Badge variant="outline">{item.review_status}</Badge> : null}
                      </span>
                      <Typography variant="body">{item.display_name ?? item.page_key}</Typography>
                      <Typography variant="caption">{item.detail.message ?? item.change_type}</Typography>
                    </button>
                  </li>
                ))}
              </ul>
              <aside aria-label="Evidence" className="min-h-0 overflow-auto rounded-md border border-[var(--border)] p-3">
                {selected ? (
                  <Stack gap="sm">
                    <Typography variant="title" as="h2">{selected.display_name ?? selected.page_key}</Typography>
                    <Typography variant="body">{selected.detail.message}</Typography>
                    <Typography variant="caption">
                      {evidenceText(selected)} · detector {selected.detector ?? "unknown"} ·{" "}
                      {selected.risk_basis ?? "no rule"}
                    </Typography>
                    {diff.data ? <DiffView mode="unified" items={[]} unifiedText={diff.data.unified_diff} /> : null}
                    <Stack direction="row" gap="xs" className="flex-wrap">
                      <Button size="sm" variant="outline" onClick={() => review.mutate({ item: selected, status: "saved" })}>
                        Save
                      </Button>
                      <Button size="sm" onClick={() => review.mutate({ item: selected, status: "reviewed" })}>
                        Mark reviewed
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => review.mutate({ item: selected, status: "dismissed", reason: "irrelevant" })}
                      >
                        Dismiss
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => insight.mutate(selected)}>
                        Create insight
                      </Button>
                      <ExplainChangeButton changeId={selected.id} />
                      {selected.note_path && vaultDir ? (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => {
                            window.location.href = obsidianUri(vaultDir, selected.note_path!);
                          }}
                        >
                          Open in Obsidian
                        </Button>
                      ) : null}
                      <Button size="sm" variant="outline" onClick={() => mute.mutate(selected)}>
                        Mute page for 7 days
                      </Button>
                    </Stack>
                    <Typography variant="caption">
                      Reviewed means you checked the source and the wording. It is not approval or verification
                      of customer impact.
                    </Typography>
                    {selected.insight_note ? <InsightPreview path={selected.insight_note} /> : null}
                  </Stack>
                ) : (
                  <Typography variant="body" className="text-[var(--foreground-muted)]">
                    Select a change, or press j.
                  </Typography>
                )}
              </aside>
            </div>
          )}
        </StateBoundary>
      </PageBlock>
      <PageBlock>
        <MutesPanel onChanged={refresh} />
      </PageBlock>
      <WatchlistDialog open={watchlistsOpen} onOpenChange={setWatchlistsOpen} />
    </>
  );

  if (embedded) {
    return workspace;
  }

  return (
    <PageFrame
      title="Inbox"
      description="Review what changed, ordered by what the detector proved. Keys: j and k move, s save, r reviewed, d dismiss, i insight, o open the source."
      before={filters}
    >
      {workspace}
    </PageFrame>
  );
}
