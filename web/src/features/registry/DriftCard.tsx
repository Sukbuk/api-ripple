import { Stack, Typography } from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { DriftReport } from "@/api/generated/models";
import { PageBlock } from "@/components/PageFrame";

/** Docs against spec for a domain that has both. It states facts and claims no risk. */
export default function DriftCard({ domainId }: { domainId: string }) {
  const { data } = useQuery({
    queryKey: ["drift", domainId],
    queryFn: () => api<DriftReport>(`/api/registry/domains/${domainId}/drift`),
  });
  if (!data || !data.applicable) return null;
  const c = data.counts;
  const clean = c.spec_only === 0 && c.docs_only === 0 && c.mismatched === 0;
  return (
    <PageBlock title="Docs and spec">
      <Stack gap="sm">
        <Typography variant="body">
          {c.matched} of {c.spec_operations} spec operations match a documentation page.{" "}
          {clean
            ? "No differences found."
            : `${c.spec_only} are not documented, ${c.docs_only} documented operations are not in the spec, and ${c.mismatched} differ in their parameters.`}
        </Typography>
        {data.mismatches.slice(0, 10).map((m) => (
          <details key={m.operation}>
            <summary>
              {m.operation} ({m.notes.length} difference{m.notes.length === 1 ? "" : "s"})
            </summary>
            <ul className="list-disc pl-5">
              {m.notes.map((n) => (
                <li key={n}>{n}</li>
              ))}
            </ul>
          </details>
        ))}
        {data.spec_only.length > 0 ? (
          <details>
            <summary>In the spec, not in the docs ({c.spec_only})</summary>
            <ul className="list-disc pl-5">
              {data.spec_only.slice(0, 50).map((o) => (
                <li key={o.operation}>{o.operation}</li>
              ))}
            </ul>
          </details>
        ) : null}
        {data.docs_only.length > 0 ? (
          <details>
            <summary>In the docs, not in the spec ({c.docs_only})</summary>
            <ul className="list-disc pl-5">
              {data.docs_only.slice(0, 50).map((o) => (
                <li key={`${o.source_id}-${o.operation}`}>
                  {o.operation} {o.page ? `(${o.page})` : ""}
                </li>
              ))}
            </ul>
          </details>
        ) : null}
        <Typography variant="caption" className="text-[var(--foreground-muted)]">
          This compares what each side says. It does not say which side is right.
        </Typography>
      </Stack>
    </PageBlock>
  );
}
