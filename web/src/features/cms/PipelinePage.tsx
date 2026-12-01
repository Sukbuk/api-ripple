import {
  Badge,
  Button,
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
  Typography,
} from "@adsk/weave-shadcn";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError } from "@/api/client";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { appNotify } from "@/lib/notifyApp";
import {
  type CmsRecord,
  fetchCmsHealth,
  fetchCmsHistory,
  fetchCmsInbox,
  fetchCmsStatus,
  startCmsPreview,
  startCmsPush,
} from "@/features/cms/api";
import { NEXT_ACTION_LABEL, needsAcknowledgement, nextAction } from "@/features/cms/pipeline";

const RISK_LABEL: Record<string, string> = {
  potential_breaking: "Potentially breaking",
  non_breaking: "Non-breaking",
  docs_only: "Docs only",
  unknown: "Unclassified",
};

function day(iso: string | null | undefined): string {
  return iso ? iso.slice(0, 10) : "—";
}

export default function PipelinePage() {
  useDocumentTitle("Pipeline");
  const qc = useQueryClient();
  const [ack, setAck] = useState(false);

  const statusQuery = useQuery({ queryKey: ["cms", "status"], queryFn: fetchCmsStatus });
  const status = statusQuery.data;
  const preview = status?.lastPreview ?? null;
  const action = nextAction(status);
  const mustAck = needsAcknowledgement(preview);

  const refresh = () => qc.invalidateQueries({ queryKey: ["cms"] });

  const previewMutation = useMutation({
    mutationFn: startCmsPreview,
    onSuccess: () => {
      appNotify({ variant: "info", title: "Preview started", description: "Reading the store and verifying." });
      refresh();
    },
    onError: (err) => notifyError(err, "Could not start the preview"),
  });

  const pushMutation = useMutation({
    mutationFn: () => startCmsPush(ack),
    onSuccess: () => {
      appNotify({ variant: "info", title: "Push started", description: "Writing into the CMS." });
      setAck(false);
      refresh();
    },
    onError: (err) => notifyError(err, "Could not start the push"),
  });

  const busy = Boolean(status?.busy) || previewMutation.isPending || pushMutation.isPending;

  return (
    <PageFrame
      title="Pipeline"
      description="Preview and push machine-sourced documentation data into the CMS. Writes files only; you commit."
      actions={
        <Button variant="outline" size="sm" onClick={refresh}>
          Refresh
        </Button>
      }
    >
      <StateBoundary isLoading={statusQuery.isLoading} error={statusQuery.error} onRetry={refresh}>
        <Tabs defaultValue="overview">
          <TabsList>
            <TabsTrigger value="overview">Overview</TabsTrigger>
            <TabsTrigger value="preview">Preview &amp; push</TabsTrigger>
            <TabsTrigger value="inbox">Needs attention</TabsTrigger>
            <TabsTrigger value="history">History</TabsTrigger>
            <TabsTrigger value="health">Health</TabsTrigger>
          </TabsList>

          <TabsContent value="overview">
            <PageBlock title="Pipeline state">
              <Stack gap="sm">
                <Typography>
                  Next: <strong>{NEXT_ACTION_LABEL[action]}</strong>
                </Typography>
                <Typography variant="caption">
                  {status?.configured
                    ? "CMS and tool configured."
                    : "Set the aps-hydration and CMS paths in Settings → CMS push."}
                </Typography>
                <StageList preview={preview} lastPushAt={status?.lastPush?.finished_at ?? null} />
                <div>
                  <Button
                    disabled={!status?.configured || busy}
                    onClick={() => previewMutation.mutate()}
                  >
                    {busy ? "Working…" : "Preview an update"}
                  </Button>
                </div>
              </Stack>
            </PageBlock>
          </TabsContent>

          <TabsContent value="preview">
            <PageBlock title="Latest preview">
              {!preview ? (
                <Typography variant="caption">No preview yet. Run one from the Overview tab.</Typography>
              ) : (
                <Stack gap="sm">
                  <Typography>
                    Run {preview.bundle_run_id ?? "—"} · {preview.files_added} added ·{" "}
                    {preview.files_changed} changed · {day(preview.finished_at)}
                  </Typography>
                  <RiskRow preview={preview} />
                  {preview.breaking_count > 0 ? (
                    <BreakingList preview={preview} />
                  ) : null}
                  {mustAck ? (
                    <label className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={ack}
                        onChange={(e) => setAck(e.target.checked)}
                      />
                      <span>
                        I have reviewed {preview.breaking_count} potentially breaking change(s) and{" "}
                        {preview.unmapped_count} unmapped source(s).
                      </span>
                    </label>
                  ) : null}
                  <div>
                    <Button
                      disabled={busy || preview.status !== "completed" || (mustAck && !ack)}
                      onClick={() => pushMutation.mutate()}
                    >
                      Push to CMS
                    </Button>
                  </div>
                  <Typography variant="caption">
                    Push writes only data/generated/ in the CMS working tree. Review with{" "}
                    <code>git diff</code> and commit there.
                  </Typography>
                </Stack>
              )}
            </PageBlock>
          </TabsContent>

          <TabsContent value="inbox">
            <InboxTab />
          </TabsContent>

          <TabsContent value="history">
            <HistoryTab />
          </TabsContent>

          <TabsContent value="health">
            <HealthTab />
          </TabsContent>
        </Tabs>
      </StateBoundary>
    </PageFrame>
  );
}

function StageList({
  preview,
  lastPushAt,
}: {
  preview: CmsRecord | null;
  lastPushAt: string | null;
}) {
  return (
    <Stack gap="xs">
      <Typography variant="caption">
        Last preview: {preview ? `${preview.status}, ${day(preview.finished_at)}` : "none"}
      </Typography>
      <Typography variant="caption">Last push: {lastPushAt ? day(lastPushAt) : "none"}</Typography>
    </Stack>
  );
}

function RiskRow({ preview }: { preview: CmsRecord }) {
  const byRisk = preview.summary.changes?.byRisk ?? {};
  const keys = Object.keys(RISK_LABEL);
  return (
    <div className="flex flex-wrap gap-2">
      {keys.map((k) => (
        <Badge key={k} variant={k === "potential_breaking" ? "destructive" : "secondary"}>
          {RISK_LABEL[k]}: {byRisk[k] ?? 0}
        </Badge>
      ))}
    </div>
  );
}

function BreakingList({ preview }: { preview: CmsRecord }) {
  const breaking = preview.summary.changes?.breaking ?? [];
  return (
    <Stack gap="xs">
      <Typography>Potentially breaking</Typography>
      <ul>
        {breaking.slice(0, 15).map((c, i) => (
          <li key={`${c.sourceId}-${i}`}>
            <a href={c.portalUrl} target="_blank" rel="noreferrer">
              {c.title}
            </a>{" "}
            — {c.message}
          </li>
        ))}
      </ul>
    </Stack>
  );
}

function InboxTab() {
  const { data, isLoading, error } = useQuery({ queryKey: ["cms", "inbox"], queryFn: fetchCmsInbox });
  return (
    <PageBlock title="Needs attention">
      <StateBoundary isLoading={isLoading} error={error}>
        {!data ? null : (
          <Stack gap="sm">
            <Section title="Unmapped sources (likely new APS APIs)" items={data.unmapped} />
            {data.suggestedMappings.length > 0 ? (
              <Stack gap="xs">
                <Typography>Suggested mappings</Typography>
                {data.suggestedMappings.map((m) => (
                  <code key={m.sourceId}>{m.snippet}</code>
                ))}
              </Stack>
            ) : null}
            <Section title="Mappings with no CMS record" items={data.missingRecord} />
            <Section title="CMS records with no source" items={data.unhydrated} />
            {data.generatedDirty ? (
              <Typography variant="caption">
                The CMS has an uncommitted previous push in data/generated/.
              </Typography>
            ) : null}
          </Stack>
        )}
      </StateBoundary>
    </PageBlock>
  );
}

function Section({ title, items }: { title: string; items: string[] }) {
  return (
    <Stack gap="xs">
      <Typography>{title}</Typography>
      {items.length === 0 ? (
        <Typography variant="caption">None.</Typography>
      ) : (
        <ul>
          {items.map((it) => (
            <li key={it}>{it}</li>
          ))}
        </ul>
      )}
    </Stack>
  );
}

function HistoryTab() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["cms", "history"],
    queryFn: fetchCmsHistory,
  });
  return (
    <PageBlock title="History">
      <StateBoundary isLoading={isLoading} error={error}>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>When</TableHead>
              <TableHead>Kind</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Run</TableHead>
              <TableHead>Files</TableHead>
              <TableHead>Breaking</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {(data?.history ?? []).map((r) => (
              <TableRow key={r.id}>
                <TableCell>{day(r.started_at)}</TableCell>
                <TableCell>{r.kind}</TableCell>
                <TableCell>{r.status}</TableCell>
                <TableCell>{r.bundle_run_id ?? "—"}</TableCell>
                <TableCell>
                  {r.files_added}+/{r.files_changed}~
                </TableCell>
                <TableCell>{r.breaking_count}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </StateBoundary>
    </PageBlock>
  );
}

function HealthTab() {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["cms", "health"],
    queryFn: fetchCmsHealth,
  });
  return (
    <PageBlock
      title="Health"
      action={
        <Button variant="outline" size="sm" onClick={() => refetch()}>
          Re-check
        </Button>
      }
    >
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => refetch()}>
        <Stack gap="xs">
          {(data?.checks ?? []).map((c) => (
            <Typography key={c.name}>
              {c.ok ? "✓" : "✗"} {c.name} — {c.detail}
            </Typography>
          ))}
        </Stack>
      </StateBoundary>
    </PageBlock>
  );
}

function notifyError(err: unknown, fallback: string) {
  const message = err instanceof ApiError ? err.message : fallback;
  const code =
    err instanceof ApiError && err.detail && typeof err.detail === "object"
      ? (err.detail as Record<string, unknown>).code
      : undefined;
  appNotify({
    variant: "error",
    title: fallback,
    description: typeof code === "string" ? `${message} (${code})` : message,
  });
}
