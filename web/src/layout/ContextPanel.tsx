import {
  Button,
  MasterList,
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

  const items = useMemo(() => {
    const q = filter.trim().toLowerCase();
    const all = overview.data?.sources ?? [];
    const shown = q
      ? all.filter((s) => s.display_name.toLowerCase().includes(q) || s.id.includes(q))
      : all;
    return shown.map((s) => ({
      id: s.id,
      title: s.display_name,
      label: s.display_name,
      trailing: <HealthBadge health={s.health} />,
    }));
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

      <MasterList
        title={`Sources (${overview.data?.sources.length ?? 0})`}
        className="min-h-0 flex-1"
        items={items}
        selectedId={activeSource}
        onSelect={(id) => navigate(`/d/${selected}/s/${id}`)}
        query={filter}
        onQueryChange={setFilter}
        searchLabel="Filter sources"
        emptyMessage={filter ? "No sources match." : "No sources yet."}
        listHeight={480}
        rowHeight={52}
      />
      {selected ? (
        <Button size="sm" variant="outline" asChild>
          <Link to={`/d/${selected}/sources/new`}>Add source</Link>
        </Button>
      ) : null}
    </aside>
  );
}
