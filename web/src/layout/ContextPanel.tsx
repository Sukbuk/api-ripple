import {
  Button,
  SearchInput,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Typography,
} from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link, useMatch, useNavigate } from "react-router-dom";
import { api } from "@/api/client";
import type { DomainOverview, DomainRecord } from "@/api/generated/models";
import HealthBadge from "@/features/registry/HealthBadge";

const VISIBLE_CAP = 200;

/** The domain and source browser (UX4 §3). Shown only inside the Domains section. */
type ContextPanelProps = { width: number; onResize: (px: number) => void; onCollapse: () => void };

/** A separator inside the panel's own landmark: drag it, or use the arrow keys. */
function ResizeHandle({ width, onResize }: { width: number; onResize: (px: number) => void }) {
  const onPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    e.preventDefault();
    const startX = e.clientX;
    const start = width;
    const move = (ev: PointerEvent) => onResize(start + ev.clientX - startX);
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };
  return (
    <div
      role="separator"
      aria-orientation="vertical"
      aria-label="Resize the domain panel"
      aria-valuenow={width}
      aria-valuemin={200}
      aria-valuemax={480}
      tabIndex={0}
      onPointerDown={onPointerDown}
      onKeyDown={(e) => {
        if (e.key === "ArrowLeft") onResize(width - 16);
        if (e.key === "ArrowRight") onResize(width + 16);
      }}
      className="absolute inset-y-0 right-0 w-1.5 cursor-col-resize bg-[var(--divider-heavyweight)] hover:bg-[var(--color-primary)] focus-visible:bg-[var(--color-primary)]"
    />
  );
}

export default function ContextPanel({ width, onResize, onCollapse }: ContextPanelProps) {
  const navigate = useNavigate();
  const match = useMatch("/d/:domainId/*");
  const domainId = match?.params.domainId ?? "";
  const sourceMatch = useMatch("/d/:domainId/s/:sourceId/*");
  const activeSource = sourceMatch?.params.sourceId;
  const [filter, setFilter] = useState("");

  const domains = useQuery({
    queryKey: ["domains"],
    queryFn: () => api<DomainRecord[]>("/api/registry/domains"),
  });
  const selected = domainId || domains.data?.[0]?.id || "";
  const overview = useQuery({
    queryKey: ["domain-overview", selected],
    enabled: Boolean(selected),
    queryFn: () => api<DomainOverview>(`/api/registry/domains/${selected}/overview`),
  });

  const sources = useMemo(() => {
    const q = filter.trim().toLowerCase();
    const all = overview.data?.sources ?? [];
    return q ? all.filter((s) => s.display_name.toLowerCase().includes(q) || s.id.includes(q)) : all;
  }, [overview.data, filter]);

  return (
    <aside
      aria-label="Domains and sources"
      style={{ width }}
      className="relative flex h-full min-h-0 shrink-0 flex-col gap-3 overflow-hidden p-3 pr-4"
    >
      <ResizeHandle width={width} onResize={onResize} />
      <div className="flex items-center justify-between gap-2">
        <Typography variant="label">Domain</Typography>
        <Button size="sm" variant="ghost" aria-label="Hide the domain panel ([)" onClick={onCollapse}>
          Hide
        </Button>
      </div>
      <Select value={selected} onValueChange={(v: string) => navigate(`/d/${v}`)}>
        <SelectTrigger aria-label="Domain">
          <SelectValue placeholder="Choose a domain" />
        </SelectTrigger>
        <SelectContent>
          {(domains.data ?? []).map((d) => (
            <SelectItem key={d.id} value={d.id}>
              {d.display_name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <Button size="sm" variant="outline" asChild>
        <Link to="/domains/new">Add domain</Link>
      </Button>

      <Typography variant="label">
        Sources ({overview.data?.sources.length ?? 0})
      </Typography>
      <SearchInput
        aria-label="Filter sources"
        placeholder="Filter sources"
        value={filter}
        onChange={(e: React.ChangeEvent<HTMLInputElement>) => setFilter(e.target.value)}
      />
      <ul className="min-h-0 flex-1 space-y-1 overflow-y-auto" aria-label="Sources">
        {sources.slice(0, VISIBLE_CAP).map((s) => (
          <li key={s.id}>
            <Link
              to={`/d/${selected}/s/${s.id}`}
              aria-current={s.id === activeSource ? "page" : undefined}
              className={`block rounded px-2 py-1 text-sm hover:bg-[var(--surface-200)] ${
                s.id === activeSource ? "bg-[var(--surface-200)] font-medium" : ""
              }`}
            >
              <span className="block truncate">{s.display_name}</span>
              <span className="text-xs text-[var(--foreground-muted)]">
                <HealthBadge health={s.health} />
              </span>
            </Link>
          </li>
        ))}
        {sources.length === 0 ? (
          <li className="px-2 text-sm text-[var(--foreground-muted)]">
            {filter ? "No sources match." : "No sources yet."}
          </li>
        ) : null}
        {sources.length > VISIBLE_CAP ? (
          <li className="px-2 text-sm text-[var(--foreground-muted)]">
            Showing {VISIBLE_CAP} of {sources.length}. Type to narrow the list.
          </li>
        ) : null}
      </ul>
      {selected ? (
        <Button size="sm" variant="outline" asChild>
          <Link to={`/d/${selected}/sources/new`}>Add source</Link>
        </Button>
      ) : null}
    </aside>
  );
}
