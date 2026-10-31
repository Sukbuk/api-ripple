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
  Stack,
  Typography,
} from "@adsk/weave-shadcn";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type ChangeEvent } from "react";
import {
  createWatchlist,
  deleteWatchlist,
  fetchWatchlistsFull,
  markWatchlistSeen,
  updateWatchlist,
  type WatchlistFull,
} from "@/api/endpoints";
import {
  FILTER_KEYS,
  RULE_LABELS,
  SELECTOR_KEYS,
  draftFromRules,
  hasAnyRule,
  rulesFromDraft,
  type RuleDraft,
} from "./inboxModel";

type Props = { open: boolean; onOpenChange: (open: boolean) => void };

export default function WatchlistDialog({ open, onOpenChange }: Props) {
  const queryClient = useQueryClient();
  const [editingId, setEditingId] = useState<number | "new" | null>(null);
  const [name, setName] = useState("");
  const [draft, setDraft] = useState<RuleDraft>(draftFromRules(undefined));
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);
  const [error, setError] = useState("");

  const lists = useQuery({ queryKey: ["watchlists-full"], queryFn: fetchWatchlistsFull, enabled: open });
  const items = lists.data?.items ?? [];

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["watchlists-full"] });
    void queryClient.invalidateQueries({ queryKey: ["watchlists"] });
    void queryClient.invalidateQueries({ queryKey: ["inbox"] });
  };
  const fail = (e: unknown) => setError(e instanceof Error ? e.message : "The watchlist was not saved.");

  const save = useMutation({
    mutationFn: () => {
      const rules = rulesFromDraft(draft);
      return editingId === "new" ? createWatchlist(name, rules) : updateWatchlist(editingId as number, { name, rules });
    },
    onSuccess: () => {
      setEditingId(null);
      setError("");
      refresh();
    },
    onError: fail,
  });
  const remove = useMutation({
    mutationFn: (id: number) => deleteWatchlist(id),
    onSuccess: () => {
      setConfirmDeleteId(null);
      refresh();
    },
    onError: fail,
  });
  const seen = useMutation({ mutationFn: (id: number) => markWatchlistSeen(id), onSuccess: refresh });

  useEffect(() => {
    if (!open) {
      setEditingId(null);
      setConfirmDeleteId(null);
      setError("");
    }
  }, [open]);

  const startEdit = (w: WatchlistFull) => {
    setEditingId(w.id);
    setName(w.name);
    setDraft(draftFromRules(w.rules));
    setError("");
  };
  const startNew = () => {
    setEditingId("new");
    setName("");
    setDraft(draftFromRules(undefined));
    setError("");
  };
  const canSave = name.trim().length > 0 && hasAnyRule(draft) && !save.isPending;

  const field = (key: keyof RuleDraft) => (
    <FormControl key={key} label={RULE_LABELS[key].label} helperText={RULE_LABELS[key].help} htmlFor={`wl-${key}`}>
      <Input
        id={`wl-${key}`}
        aria-describedby={`wl-${key}-helper`}
        value={draft[key]}
        onChange={(e: ChangeEvent<HTMLInputElement>) => setDraft({ ...draft, [key]: e.target.value })}
      />
    </FormControl>
  );

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[85vh] max-w-2xl overflow-auto">
        <DialogHeader>
          <DialogTitle>Watchlists</DialogTitle>
          <DialogDescription>
            A watchlist says which changes matter to you. It never changes what is fetched or stored.
          </DialogDescription>
        </DialogHeader>

        {editingId === null ? (
          <Stack gap="sm">
            {items.length === 0 ? (
              <Typography variant="body">No watchlists yet. Create one to see unread counts.</Typography>
            ) : (
              <ul className="m-0 list-none p-0" aria-label="Your watchlists">
                {items.map((w) => (
                  <li key={w.id} className="flex flex-wrap items-center gap-2 border-b border-[var(--border)] py-2">
                    <Typography variant="body" className="flex-1">
                      {w.name} <Typography variant="caption" as="span">({w.unread} unread)</Typography>
                    </Typography>
                    <Button size="sm" variant="outline" onClick={() => seen.mutate(w.id)} aria-label={`Mark ${w.name} as seen`}>
                      Mark seen
                    </Button>
                    <Button size="sm" variant="outline" onClick={() => startEdit(w)} aria-label={`Edit ${w.name}`}>
                      Edit
                    </Button>
                    {confirmDeleteId === w.id ? (
                      <span role="group" aria-label={`Confirm deleting ${w.name}`} className="flex items-center gap-2">
                        <Typography variant="caption" as="span">
                          Delete only this watchlist. Changes and insights are kept.
                        </Typography>
                        <Button size="sm" onClick={() => remove.mutate(w.id)}>
                          Delete watchlist
                        </Button>
                        <Button size="sm" variant="outline" onClick={() => setConfirmDeleteId(null)}>
                          Cancel
                        </Button>
                      </span>
                    ) : (
                      <Button size="sm" variant="outline" onClick={() => setConfirmDeleteId(w.id)} aria-label={`Delete ${w.name}`}>
                        Delete
                      </Button>
                    )}
                  </li>
                ))}
              </ul>
            )}
            <div>
              <Button size="sm" onClick={startNew}>
                New watchlist
              </Button>
            </div>
          </Stack>
        ) : (
          <Stack gap="sm">
            <FormControl label="Name" htmlFor="wl-name">
              <Input id="wl-name" value={name} onChange={(e: ChangeEvent<HTMLInputElement>) => setName(e.target.value)} />
            </FormControl>
            <Typography variant="body">
              <strong>Where.</strong> A change matches if it fits any of these. Leave them all empty to look
              everywhere.
            </Typography>
            {SELECTOR_KEYS.map(field)}
            <Typography variant="body">
              <strong>Narrow by.</strong> A change must fit every filled field below, and any value inside a
              field.
            </Typography>
            {FILTER_KEYS.map(field)}
            {!hasAnyRule(draft) ? (
              <Typography variant="caption">Add at least one rule. A watchlist with no rule matches nothing.</Typography>
            ) : null}
          </Stack>
        )}

        <Typography variant="caption" role="alert">
          {error}
        </Typography>
        <DialogFooter>
          {editingId !== null ? (
            <>
              <Button variant="outline" onClick={() => setEditingId(null)}>
                Back to list
              </Button>
              <Button disabled={!canSave} onClick={() => save.mutate()}>
                Save watchlist
              </Button>
            </>
          ) : (
            <Button variant="outline" onClick={() => onOpenChange(false)}>
              Close
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
