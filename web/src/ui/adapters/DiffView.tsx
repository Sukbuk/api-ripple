import { Badge, Stack, Typography } from "@adsk/weave-shadcn";

export type DiffLine = {
  category: string;
  path?: string | null;
  message: string;
  severity?: string | null;
  before?: unknown;
  after?: unknown;
};

export type DiffViewProps = {
  mode?: "semantic" | "unified" | "side-by-side";
  items: DiffLine[];
  unifiedText?: string;
  className?: string;
};

function formatValue(value: unknown): string {
  if (value === undefined || value === null) return "—";
  if (typeof value === "string") return value;
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

export default function DiffView({ mode = "semantic", items, unifiedText, className }: DiffViewProps) {
  if (mode === "side-by-side") {
    return (
      <div className={className ?? "grid gap-3 md:grid-cols-2"}>
        {items.length === 0 ? (
          <Typography variant="body">No differences</Typography>
        ) : (
          items.map((item, idx) => (
            <div key={`${item.path ?? item.message}-${idx}`} className="contents">
              <div className="rounded border border-[var(--border)] bg-[var(--diff-del-bg,var(--muted))] p-2 text-xs font-mono whitespace-pre-wrap">
                <Typography variant="caption" className="mb-1 block">{item.path ?? item.category}</Typography>
                {formatValue(item.before)}
              </div>
              <div className="rounded border border-[var(--border)] bg-[var(--diff-add-bg,var(--muted))] p-2 text-xs font-mono whitespace-pre-wrap">
                <Typography variant="caption" className="mb-1 block">{item.path ?? item.category}</Typography>
                {formatValue(item.after)}
              </div>
            </div>
          ))
        )}
      </div>
    );
  }

  if (mode === "unified" && unifiedText) {
    return (
      <pre className={className ?? "overflow-auto rounded border border-[var(--border)] p-3 text-xs"}>
        {unifiedText}
      </pre>
    );
  }

  return (
    <Stack gap="sm" className={className}>
      {items.length === 0 ? (
        <Typography variant="body">No differences</Typography>
      ) : (
        items.map((item, idx) => (
          <div
            key={`${item.path ?? item.message}-${idx}`}
            className="rounded border border-[var(--border)] p-2 text-sm"
          >
            <Stack direction="row" gap="sm" className="items-center">
              <Badge variant="outline">{item.category}</Badge>
              {item.severity ? <Badge>{item.severity}</Badge> : null}
              {item.path ? (
                <Typography variant="caption" as="span">{item.path}</Typography>
              ) : null}
            </Stack>
            <Typography variant="body" as="p" className="mt-1">{item.message}</Typography>
          </div>
        ))
      )}
    </Stack>
  );
}
