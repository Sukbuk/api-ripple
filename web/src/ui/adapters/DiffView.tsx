import { Badge, Stack, Typography } from "@adsk/weave-shadcn";

export type DiffLine = {
  category: string;
  path?: string;
  message: string;
  severity?: string;
  before?: unknown;
  after?: unknown;
};

export type DiffViewProps = {
  mode?: "semantic" | "unified";
  items: DiffLine[];
  unifiedText?: string;
  className?: string;
};

export default function DiffView({ mode = "semantic", items, unifiedText, className }: DiffViewProps) {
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
