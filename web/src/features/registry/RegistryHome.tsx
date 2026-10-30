import { Button, Stack, Typography } from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "@/api/client";
import type { GlobalOverview } from "@/api/generated/models";
import { PageBlock } from "@/components/PageFrame";
import HealthBadge from "@/features/registry/HealthBadge";
import { When } from "@/features/registry/time";

function Kpi({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="rounded-md border border-[var(--border)] p-3">
      <Typography variant="caption" className="block text-[var(--foreground-muted)]">
        {label}
      </Typography>
      <Typography variant="title" as="p">
        {children}
      </Typography>
    </div>
  );
}

/** UX4-10: nothing is enabled and nothing has run. Explain the three ideas, then let the user pick. */
function FirstRun() {
  return (
    <PageBlock title="Get started">
      <Stack gap="md">
        <Typography variant="body">
          A <strong>domain</strong> groups sources that share a vault folder. A <strong>source</strong> is
          one set of documents read by one connector. Nothing runs until you enable a source.
        </Typography>
        <Stack direction="row" gap="sm" className="flex-wrap">
          <Button variant="solid" asChild>
            <Link to="/d/aps">Review the APS sources</Link>
          </Button>
          <Button variant="outline" asChild>
            <Link to="/d/aps/sources/new">Add a source</Link>
          </Button>
          <Button variant="outline" asChild>
            <Link to="/domains/new">Import a config file</Link>
          </Button>
        </Stack>
      </Stack>
    </PageBlock>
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
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Kpi label="Domains">{t.domains}</Kpi>
        <Kpi label="Sources healthy">
          {t.healthy} of {t.enabled}
        </Kpi>
        <Kpi label="Documents">{t.documents}</Kpi>
        <Kpi label="Changes, 7 days">{t.changes_7d}</Kpi>
        <Kpi label="Next run">
          <When iso={t.next_run_time} empty="Not scheduled" />
        </Kpi>
      </div>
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
