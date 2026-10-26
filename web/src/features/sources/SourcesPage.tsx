import {
  Button,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  FormControl,
  Input,
  Switch,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Stack,
} from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import type { ChangeEvent } from "react";
import { ApiError, api, postJson } from "@/api/client";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { appNotify } from "@/lib/notifyApp";
import AddFromUrlDialog from "@/features/sources/AddFromUrlDialog";
import ScopeEditorDialog from "@/features/sources/ScopeEditorDialog";
import { sourceCreateSchema } from "@/features/sources/sourceSchema";
import { useJobAction } from "@/jobs/useJobAction";

function scopeSummary(scope: Record<string, unknown> | null | undefined): string {
  if (!scope || Object.keys(scope).length === 0) return "Whole API";
  const mode = String(scope.mode ?? scope.kind ?? "whole");
  if (mode === "pages") return "Pages";
  if (mode === "subtree") return "Subtree";
  return "Scoped";
}

export default function SourcesPage() {
  useDocumentTitle("Sources");
  const syncJob = useJobAction("sync");
  const [addOpen, setAddOpen] = useState(false);
  const [urlOpen, setUrlOpen] = useState(false);
  const [deleteId, setDeleteId] = useState<string | null>(null);
  const [scopeSourceId, setScopeSourceId] = useState<string | null>(null);
  const [draft, setDraft] = useState({ id: "", title: "", enabled: true });

  const { data: sources, isLoading, error, refetch } = useQuery({
    queryKey: ["sources"],
    queryFn: () => api<{ id: string; title: string; enabled: boolean; scope?: Record<string, unknown> }[]>("/api/sources"),
  });
  const { data: stats } = useQuery({
    queryKey: ["source-stats"],
    queryFn: () =>
      api<{ source_id: string; pages: number; endpoints: number; title?: string; enabled?: boolean }[]>(
        "/api/sources/stats",
      ),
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

  const createSource = async () => {
    const parsed = sourceCreateSchema.safeParse(draft);
    if (!parsed.success) {
      appNotify({
        variant: "error",
        title: "Invalid source",
        description: parsed.error.issues[0]?.message ?? "Check id and title",
      });
      return;
    }
    try {
      await postJson("/api/sources", parsed.data);
      appNotify({ title: "Source added", description: parsed.data.id });
      setAddOpen(false);
      setDraft({ id: "", title: "", enabled: true });
      void refetch();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Create failed";
      appNotify({ variant: "error", title: "Could not add source", description: msg });
    }
  };

  const removeSource = async (id: string) => {
    try {
      await api(`/api/sources/${id}`, { method: "DELETE" });
      appNotify({ title: "Source removed", description: id });
      setDeleteId(null);
      void refetch();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Delete failed";
      appNotify({ variant: "error", title: "Could not delete source", description: msg });
    }
  };

  return (
    <>
      <PageFrame
        title="Sources"
        description="TOC sources included in each sync run."
        actions={(
          <Stack direction="row" gap="sm">
            <Button variant="solid" size="sm" onClick={() => setUrlOpen(true)}>
              Add from URL
            </Button>
            <Button variant="outline" size="sm" onClick={() => setAddOpen(true)}>
              Add manually
            </Button>
          </Stack>
        )}
      >
      <PageBlock grow>
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        {(sources ?? []).length === 0 ? (
          <p className="text-[var(--foreground-muted)]">No sources — add one or restore defaults in config.</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Source</TableHead>
                <TableHead>Title</TableHead>
                <TableHead>Scope</TableHead>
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
                    <TableCell>{scopeSummary(s.scope)}</TableCell>
                    <TableCell>{st?.pages ?? 0}</TableCell>
                    <TableCell>{st?.endpoints ?? 0}</TableCell>
                    <TableCell>
                      <Switch checked={s.enabled} onCheckedChange={(v: boolean) => void toggle(s.id, v)} />
                    </TableCell>
                    <TableCell>
                      <Stack direction="row" gap="sm" className="flex-wrap">
                        <Button size="sm" variant="outline" onClick={() => setScopeSourceId(s.id)}>
                          Scope
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => void syncJob.start({ sources: [s.id] })}
                          disabled={syncJob.isStarting}
                        >
                          Sync now
                        </Button>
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
                        <Button size="sm" variant="ghost" onClick={() => setDeleteId(s.id)}>
                          Delete
                        </Button>
                      </Stack>
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        )}
      </StateBoundary>
      </PageBlock>
      </PageFrame>

      <AddFromUrlDialog open={urlOpen} onOpenChange={setUrlOpen} onAdded={() => void refetch()} />

      <ScopeEditorDialog
        sourceId={scopeSourceId}
        scope={(sources ?? []).find((s) => s.id === scopeSourceId)?.scope}
        open={scopeSourceId != null}
        onOpenChange={(o) => !o && setScopeSourceId(null)}
        onSaved={() => void refetch()}
      />

      <Dialog open={addOpen} onOpenChange={setAddOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Add source</DialogTitle>
          </DialogHeader>
          <FormControl label="Source id" helperText="Lowercase, e.g. acc_v1">
            <Input
              value={draft.id}
              onChange={(e: ChangeEvent<HTMLInputElement>) => setDraft({ ...draft, id: e.target.value })}
            />
          </FormControl>
          <FormControl label="Title">
            <Input
              value={draft.title}
              onChange={(e: ChangeEvent<HTMLInputElement>) => setDraft({ ...draft, title: e.target.value })}
            />
          </FormControl>
          <DialogFooter>
            <Button variant="outline" onClick={() => setAddOpen(false)}>Cancel</Button>
            <Button variant="solid" onClick={() => void createSource()}>Create</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={deleteId != null} onOpenChange={(o: boolean) => !o && setDeleteId(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete source {deleteId}?</DialogTitle>
            <DialogDescription>
              Removes the source from sync configuration. Existing pages in the database are not deleted.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDeleteId(null)}>Cancel</Button>
            <Button variant="solid" onClick={() => deleteId && void removeSource(deleteId)}>
              Delete
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
