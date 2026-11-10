import {
  Badge,
  Button,
  Checkbox,
  SearchInput,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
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
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { fetchPostmanEndpoints, fetchSources } from "@/api/endpoints";
import StateBoundary from "@/components/StateBoundary";
import {
  MAX_ITEMS,
  moveItem,
  selectionOf,
  stateText,
  toggleItems,
  type BasketItem,
} from "./postmanModel";

const PAGE = 25;
const ALL = "__all__";
const METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"];
const AUTHS: [string, string][] = [
  ["user context", "User token"],
  ["app only", "App token"],
  ["optional", "User token optional"],
  ["no security", "No authentication"],
];

type Props = { items: BasketItem[]; onChange: (items: BasketItem[]) => void };

export default function EndpointsStep({ items, onChange }: Props) {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const source = params.get("source") ?? "";
  const method = params.get("method") ?? "";
  const auth = params.get("auth") ?? "";
  const offset = Math.max(0, Number(params.get("offset") ?? 0) || 0);
  const [qInput, setQInput] = useState(q);

  // Every filter lives in the URL; this keeps `step` and the rest as they are.
  const setFilter = (changes: Record<string, string>) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        for (const [key, value] of Object.entries(changes)) {
          if (value) next.set(key, value);
          else next.delete(key);
        }
        if (!("offset" in changes)) next.delete("offset");
        return next;
      },
      { replace: true },
    );

  useEffect(() => {
    if (qInput === q) return;
    const timer = setTimeout(() => setFilter({ q: qInput.trim() }), 300);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [qInput]);

  const sources = useQuery({ queryKey: ["sources"], queryFn: fetchSources });
  const catalogue = useQuery({
    queryKey: ["postman-endpoints", q, source, method, auth, offset],
    queryFn: () =>
      fetchPostmanEndpoints({ q, source_id: source, method, auth, limit: PAGE, offset }),
  });
  const rows = catalogue.data?.items ?? [];
  const total = catalogue.data?.total ?? 0;
  const here = selectionOf(items, rows);
  const filtered = Boolean(q || source || method || auth);
  const full = items.length >= MAX_ITEMS;

  return (
    <div className="grid gap-[var(--space-section)] lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <Stack gap="md">
        <Stack direction="row" gap="sm" className="flex-wrap">
          <SearchInput
            aria-label="Search endpoints"
            placeholder="Search by name, path or API"
            value={qInput}
            onChange={(e: React.ChangeEvent<HTMLInputElement>) => setQInput(e.target.value)}
          />
          <Select value={source || ALL} onValueChange={(v: string) => setFilter({ source: v === ALL ? "" : v })}>
            <SelectTrigger aria-label="Source" className="w-48">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>All sources</SelectItem>
              {(sources.data ?? []).map((s) => (
                <SelectItem key={s.id} value={s.id}>
                  {s.title}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Select value={method || ALL} onValueChange={(v: string) => setFilter({ method: v === ALL ? "" : v })}>
            <SelectTrigger aria-label="Method" className="w-36">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>All methods</SelectItem>
              {METHODS.map((m) => (
                <SelectItem key={m} value={m}>
                  {m}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Select value={auth || ALL} onValueChange={(v: string) => setFilter({ auth: v === ALL ? "" : v })}>
            <SelectTrigger aria-label="Authentication" className="w-48">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>Any authentication</SelectItem>
              {AUTHS.map(([value, label]) => (
                <SelectItem key={value} value={value}>
                  {label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Stack>

        <StateBoundary
          isLoading={catalogue.isLoading}
          error={catalogue.error}
          onRetry={() => void catalogue.refetch()}
        >
          {rows.length === 0 ? (
            <Typography variant="body" className="text-[var(--foreground-muted)]">
              {filtered
                ? "No endpoints match these filters. Clear them to see every endpoint."
                : "There are no HTTP endpoints yet. Sync a source that documents an API, then come back."}
            </Typography>
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-10">
                      <Checkbox
                        aria-label="Select all endpoints on this page"
                        checked={here === "all" ? true : here === "some" ? "indeterminate" : false}
                        disabled={full && here === "none"}
                        onCheckedChange={(v: boolean | "indeterminate") =>
                          onChange(toggleItems(items, rows, v === true))
                        }
                      />
                    </TableHead>
                    <TableHead>Endpoint</TableHead>
                    <TableHead>API</TableHead>
                    <TableHead>Authentication</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => {
                    const picked = items.some((i) => i.page_id === row.page_id);
                    return (
                      <TableRow key={row.page_id} data-state={picked ? "selected" : undefined}>
                        <TableCell>
                          <Checkbox
                            aria-label={`Select ${row.title ?? row.page_id}`}
                            checked={picked}
                            disabled={full && !picked}
                            onCheckedChange={(v: boolean | "indeterminate") =>
                              onChange(toggleItems(items, [row], v === true))
                            }
                          />
                        </TableCell>
                        <TableCell>
                          <span className="font-medium">{row.title ?? row.page_id}</span>
                          <Typography variant="caption" className="block break-all text-[var(--foreground-muted)]">
                            {row.method} {row.path}
                          </Typography>
                        </TableCell>
                        <TableCell>{row.api_title ?? row.source_id}</TableCell>
                        <TableCell>{row.auth_context || "Not stated"}</TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
              <Stack direction="row" gap="sm" className="items-center">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={offset === 0}
                  onClick={() => setFilter({ offset: String(Math.max(0, offset - PAGE)) })}
                >
                  Previous page
                </Button>
                <Typography variant="caption">
                  {`${offset + 1} to ${Math.min(offset + PAGE, total)} of ${total}`}
                </Typography>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={offset + PAGE >= total}
                  onClick={() => setFilter({ offset: String(offset + PAGE) })}
                >
                  Next page
                </Button>
              </Stack>
            </>
          )}
        </StateBoundary>
        {full ? (
          <Typography variant="caption" role="status">
            A collection can hold at most {MAX_ITEMS} endpoints.
          </Typography>
        ) : null}
      </Stack>

      <Stack gap="sm" aria-label="Selected endpoints" role="region">
        <Stack direction="row" gap="sm" className="items-center justify-between">
          <Typography variant="title" as="h3" aria-live="polite">
            {items.length === 1 ? "1 endpoint selected" : `${items.length} endpoints selected`}
          </Typography>
          {items.length > 0 ? (
            <Button size="sm" variant="outline" onClick={() => onChange([])}>
              Clear all
            </Button>
          ) : null}
        </Stack>
        {items.length === 0 ? (
          <Typography variant="body" className="text-[var(--foreground-muted)]">
            Tick endpoints in the table. They appear here in the order they will have in the collection.
          </Typography>
        ) : (
          <ol className="m-0 flex list-none flex-col gap-2 p-0">
            {items.map((item, index) => {
              const label = item.title ?? item.page_id;
              const note = stateText(item.state);
              return (
                <li
                  key={item.page_id}
                  className="flex items-center justify-between gap-2 rounded border border-[var(--border)] p-2"
                >
                  <span className="min-w-0">
                    <span className="block break-words font-medium">{label}</span>
                    <Typography variant="caption" className="block text-[var(--foreground-muted)]">
                      {item.api_title ?? item.source_id}
                    </Typography>
                    {note ? (
                      <Badge variant={item.state === "missing" ? "destructive" : "warning"}>{note}</Badge>
                    ) : null}
                  </span>
                  <Stack direction="row" gap="xs" className="shrink-0">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={index === 0}
                      onClick={() => onChange(moveItem(items, item.page_id, -1))}
                    >
                      Up<span className="sr-only"> {label}</span>
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={index === items.length - 1}
                      onClick={() => onChange(moveItem(items, item.page_id, 1))}
                    >
                      Down<span className="sr-only"> {label}</span>
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => onChange(toggleItems(items, [item], false))}
                    >
                      Remove<span className="sr-only"> {label}</span>
                    </Button>
                  </Stack>
                </li>
              );
            })}
          </ol>
        )}
      </Stack>
    </div>
  );
}
