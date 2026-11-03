import { Button, RiskBadge, Stack, Typography } from "@adsk/weave-shadcn";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { lazy, Suspense } from "react";
import { Link } from "react-router-dom";
import { deleteMute, fetchInboxGroups, fetchMutes, fetchVaultFile, type InboxGroup } from "@/api/endpoints";
import { groupSummary, groupTitle, muteExpiry, muteScopeLabel, weaveRisk } from "./inboxModel";

const MarkdownPreview = lazy(() => import("@/ui/adapters/MarkdownPreview"));

export function InboxGroups({
  status,
  onDrill,
}: {
  status: string;
  onDrill: (group: InboxGroup) => void;
}) {
  const groups = useQuery({ queryKey: ["inbox-groups", status], queryFn: () => fetchInboxGroups(status) });
  const items = groups.data?.groups ?? [];
  if (groups.isLoading) return <Typography variant="body">Loading groups…</Typography>;
  if (items.length === 0) {
    return <Typography variant="body">No groups to show. Run a sync, or widen the filters.</Typography>;
  }
  return (
    <ul className="m-0 min-h-0 list-none overflow-auto rounded-md border border-[var(--border)] bg-[var(--surface-100)] p-0" aria-label="Change groups">
      {items.map((g) => (
        <li key={`${g.run_id}-${g.source_id}-${g.change_type}-${g.technical_risk}`} className="border-b border-[var(--border)] px-3 py-2">
          <Stack direction="row" gap="sm" className="flex-wrap items-center">
            <RiskBadge risk={weaveRisk(g.technical_risk)} />
            <Typography variant="body" className="flex-1">
              {groupTitle(g)}
              <Typography variant="caption" as="span" className="ml-2">
                {groupSummary(g)}
              </Typography>
            </Typography>
            <Button size="sm" variant="outline" onClick={() => onDrill(g)} aria-label={`Show all: ${groupTitle(g)}`}>
              Show all
            </Button>
          </Stack>
        </li>
      ))}
    </ul>
  );
}

export function MutesPanel({ onChanged }: { onChanged: () => void }) {
  const queryClient = useQueryClient();
  const mutes = useQuery({ queryKey: ["inbox-mutes"], queryFn: fetchMutes });
  const remove = useMutation({
    mutationFn: (id: number) => deleteMute(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["inbox-mutes"] });
      onChanged();
    },
  });
  const items = mutes.data?.items ?? [];
  return (
    <section aria-label="Active mutes" className="rounded-md border border-[var(--border)] p-3">
      <Typography variant="title" as="h2">
        Active mutes
      </Typography>
      {items.length === 0 ? (
        <Typography variant="body">Nothing is muted. A mute always has an end date.</Typography>
      ) : (
        <ul className="m-0 list-none p-0">
          {items.map((m) => (
            <li key={m.id} className="flex flex-wrap items-center gap-2 border-b border-[var(--border)] py-2">
              <Typography variant="body" className="flex-1">
                {muteScopeLabel(m.scope_kind)}: {m.scope_value}
                <Typography variant="caption" as="span" className="ml-2">
                  Until {muteExpiry(m.expires_at)}
                  {m.reason ? ` · ${m.reason}` : ""}
                </Typography>
              </Typography>
              <Button
                size="sm"
                variant="outline"
                onClick={() => remove.mutate(m.id)}
                aria-label={`Remove mute on ${m.scope_value}`}
              >
                Remove mute
              </Button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function InsightPreview({ path }: { path: string }) {
  const file = useQuery({ queryKey: ["insight-file", path], queryFn: () => fetchVaultFile(path) });
  return (
    <section aria-label="Insight preview" className="rounded-md border border-[var(--border)] p-2">
      <Stack direction="row" gap="sm" className="items-center">
        <Typography variant="title" as="h3" className="flex-1">
          Insight
        </Typography>
        <Link className="text-sm underline" to={`/library/${path.split("/").map(encodeURIComponent).join("/")}`}>
          Open in vault
        </Link>
      </Stack>
      {file.isLoading ? <Typography variant="body">Loading the note…</Typography> : null}
      {file.error ? <Typography variant="body">The note could not be read.</Typography> : null}
      {file.data ? (
        <Suspense fallback={<Typography variant="body">Loading the note…</Typography>}>
          <MarkdownPreview markdown={file.data.content} className="weave-prose max-w-none text-sm" />
        </Suspense>
      ) : null}
    </section>
  );
}
