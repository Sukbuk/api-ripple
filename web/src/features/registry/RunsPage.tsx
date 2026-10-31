import {
  Badge,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Typography,
} from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api } from "@/api/client";
import type { RunDetail, RunRow } from "@/api/generated/models";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";
import { When } from "@/features/registry/time";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useBreadcrumbs } from "@/layout/breadcrumbs";

export function RunsTable({ runs, showSource = true }: { runs: RunRow[]; showSource?: boolean }) {
  if (runs.length === 0) {
    return (
      <Typography variant="body" className="text-[var(--foreground-muted)]">
        No runs yet.
      </Typography>
    );
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Run</TableHead>
          {showSource ? <TableHead>Source</TableHead> : null}
          <TableHead>Started</TableHead>
          <TableHead>Trigger</TableHead>
          <TableHead>Result</TableHead>
          <TableHead>Pages</TableHead>
          <TableHead>Published</TableHead>
          <TableHead>Notes</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {runs.map((r) => (
          <TableRow key={r.id}>
            <TableCell>
              <Link className="underline-offset-2 hover:underline" to={`/runs/${r.id}`}>
                #{r.id}
              </Link>
            </TableCell>
            {showSource ? <TableCell>{r.source_name ?? r.source_id ?? "All sources"}</TableCell> : null}
            <TableCell>
              <When iso={r.started_at} />
            </TableCell>
            <TableCell>{r.trigger ?? "manual"}</TableCell>
            <TableCell>
              <Badge variant="outline">{r.status}</Badge>
            </TableCell>
            <TableCell>
              {r.pages_ok ?? 0} ok, {r.pages_not_modified ?? 0} unchanged, {r.pages_failed ?? 0} failed
            </TableCell>
            <TableCell>{r.published ? "Yes" : "No"}</TableCell>
            <TableCell>{r.gate || r.errors[0] || ""}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

function RunDetailView({ id }: { id: string }) {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["run", id],
    queryFn: () => api<RunDetail>(`/api/registry/runs/${id}`),
  });
  useDocumentTitle(`Run #${id}`);
  useBreadcrumbs([{ label: "Runs", to: "/runs" }, { label: `Run #${id}` }]);
  const stages = data
    ? [
        ["Discovered", data.pages_total ?? 0],
        ["Fetched", data.pages_ok ?? 0],
        ["Unchanged (304)", data.pages_not_modified ?? 0],
        ["Failed", data.pages_failed ?? 0],
      ]
    : [];
  return (
    <PageFrame
      title={`Run #${id}`}
      description={data ? `${data.source_name ?? "All sources"} · ${data.trigger ?? "manual"}` : undefined}
    >
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        {data ? (
          <Stack gap="md">
            <PageBlock title="Result">
              <Stack gap="xs">
                <Typography variant="body">
                  <Badge variant="outline">{data.status}</Badge> started <When iso={data.started_at} />,
                  finished <When iso={data.finished_at} empty="not finished" />. Published:{" "}
                  {data.published ? "yes" : "no"}.
                </Typography>
                {data.gate ? <Typography variant="body">Why: {data.gate}</Typography> : null}
                <dl className="grid max-w-md grid-cols-2 gap-y-1">
                  {stages.map(([k, v]) => (
                    <div key={k} className="contents">
                      <dt>{k}</dt>
                      <dd>{v}</dd>
                    </div>
                  ))}
                </dl>
              </Stack>
            </PageBlock>
            {data.notices.length > 0 ? (
              <PageBlock title="Worth knowing">
                <ul className="list-disc pl-5">
                  {data.notices.map((n) => (
                    <li key={n}>{n}</li>
                  ))}
                </ul>
              </PageBlock>
            ) : null}
            {data.errors.length > 0 ? (
              <PageBlock title="Errors">
                <ul className="list-disc pl-5">
                  {data.errors.map((e, i) => (
                    <li key={`${i}-${e}`}>{e}</li>
                  ))}
                </ul>
              </PageBlock>
            ) : null}
            {Object.keys(data.missing).length > 0 ? (
              <PageBlock title="Missing documents">
                <Typography variant="body">
                  Flagged {String(data.missing.flagged ?? 0)}, seen again {String(data.missing.cleared ?? 0)},
                  confirmed gone {String(data.missing.confirmed ?? 0)}.
                </Typography>
              </PageBlock>
            ) : null}
            <PageBlock title="Config snapshot (redacted)">
              {data.config ? (
                <pre className="max-h-96 overflow-auto rounded-md bg-[var(--surface-200)] p-3 text-xs">
                  {JSON.stringify(data.config, null, 2)}
                </pre>
              ) : (
                <Typography variant="body" className="text-[var(--foreground-muted)]">
                  This run started before snapshots were recorded.
                </Typography>
              )}
            </PageBlock>
          </Stack>
        ) : null}
      </StateBoundary>
    </PageFrame>
  );
}

export default function RunsPage() {
  const { runId } = useParams();
  if (runId) return <RunDetailView id={runId} />;
  return <RunsList />;
}

function RunsList() {
  useDocumentTitle("Runs");
  useBreadcrumbs([{ label: "Runs" }]);
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["runs"],
    queryFn: () => api<RunRow[]>("/api/registry/runs?limit=100"),
  });
  return (
    <PageFrame title="Runs" description="Every sync, one row per source.">
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        <PageBlock>
          <RunsTable runs={data ?? []} />
        </PageBlock>
      </StateBoundary>
    </PageFrame>
  );
}
