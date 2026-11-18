import { Button, KpiStrip, StatCard, Stack, Typography } from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "@/api/client";
import type { GlobalOverview } from "@/api/generated/models";
import { PageBlock } from "@/components/PageFrame";
import HealthBadge from "@/features/registry/HealthBadge";
import { When } from "@/features/registry/time";

/** UX4-10: nothing is enabled and nothing has run. Explain the three ideas, then let the user pick. */
function FirstRun() {
  return (
    <PageBlock title="Get started">
      <Stack gap="md">
        <Typography variant="body">
          A <strong>domain</strong> groups sources that share a vault folder. A <strong>source</strong> is
          one connector over a slice of documentation. Enable only the families you follow — a first sync of
          all APS sources can take hours.
        </Typography>
        <Typography variant="body" className="text-[var(--foreground-muted)]">
          Pick two or three sources (for example ACC, Data Management, Model Derivative), run sync once, then
          read changes on <strong>Today</strong> after the next sync.
        </Typography>
        <Stack direction="row" gap="sm" className="flex-wrap">
          <Button variant="solid" asChild>
            <Link to="/d/aps">Review APS sources</Link>
          </Button>
          <Button variant="outline" asChild>
            <Link to="/settings#vault">Vault folder</Link>
          </Button>
          <Button variant="outline" asChild>
            <Link to="/settings#schedule">Weekly schedule</Link>
          </Button>
          <Button variant="outline" asChild>
            <Link to="/d/aps/sources/new">Add a source</Link>
          </Button>
        </Stack>
      </Stack>
    </PageBlock>
  );
}

function OverviewKpis({
  totals: t,
  syncLabel,
}: {
  totals: GlobalOverview["totals"];
  syncLabel?: string;
}) {
  return (
    <KpiStrip aria-label="Totals" className="w-full min-w-0 flex-wrap">
      <StatCard label="Domains" value={t.domains} />
      <StatCard label="Sync status" value={syncLabel ?? "—"} />
      <StatCard label="Sources healthy" value={`${t.healthy} of ${t.enabled}`} />
      <StatCard label="Documents" value={t.documents} />
      <StatCard label="Changes, 7 days" value={t.changes_7d} />
      <StatCard label="Next run" value={<When iso={t.next_run_time} empty="Not scheduled" />} />
    </KpiStrip>
  );
}

export default function RegistryHome() {
  const { data } = useQuery({
    queryKey: ["registry-overview"],
    queryFn: () => api<GlobalOverview>("/api/registry/overview"),
  });
  if (!data) return null;
  if (data.first_run) return <FirstRun />;
  const t = data.totals;
  return (
    <Stack gap="md">
      <OverviewKpis totals={t} syncLabel={data.sync_health?.label} />
      {data.needs_attention.length > 0 ? (
        <PageBlock title="Needs attention">
          <ul className="space-y-1">
            {data.needs_attention.map((a) => (
              <li key={a.source_id} className="flex items-center gap-3">
                <HealthBadge health={a.health} />
                <Link
                  className="underline-offset-2 hover:underline"
                  to={`/d/${a.domain_id}/s/${a.source_id}`}
                >
                  {a.display_name}
                </Link>
                <span className="text-[var(--foreground-muted)]">
                  <When iso={a.last_run_at} />
                </span>
              </li>
            ))}
          </ul>
        </PageBlock>
      ) : null}
      <PageBlock
        title="Domains"
        action={
          <Button size="sm" variant="outline" asChild>
            <Link to="/domains/new">Add domain</Link>
          </Button>
        }
      >
        <ul className="grid gap-3 md:grid-cols-2">
          {data.domains.map((d) => (
            <li key={d.id} className="rounded-md border border-[var(--border)] p-3">
              <Link className="font-medium underline-offset-2 hover:underline" to={`/d/${d.id}`}>
                {d.display_name}
              </Link>
              <Typography variant="caption" className="block text-[var(--foreground-muted)]">
                {d.healthy} of {d.enabled} sources healthy · {d.documents} documents ·{" "}
                {d.changes_7d} changes in 7 days · last run <When iso={d.last_run_at} />
              </Typography>
            </li>
          ))}
        </ul>
      </PageBlock>
    </Stack>
  );
}
