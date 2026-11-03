import {
  Button,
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
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/api/client";
import type { DocumentsPage } from "@/api/generated/models";
import StateBoundary from "@/components/StateBoundary";
import { When } from "@/features/registry/time";

const PAGE = 50;
const ALL = "__all__";

export default function DocumentsTab({ sourceId, synced }: { sourceId: string; synced: boolean }) {
  const [q, setQ] = useState("");
  const [kind, setKind] = useState(ALL);
  const [offset, setOffset] = useState(0);

  const params = new URLSearchParams({ limit: String(PAGE), offset: String(offset) });
  if (q.trim()) params.set("q", q.trim());
  if (kind !== ALL) params.set("kind", kind);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["source-documents", sourceId, q, kind, offset],
    queryFn: () => api<DocumentsPage>(`/api/registry/sources/${sourceId}/documents?${params}`),
  });

  const filtered = q.trim() !== "" || kind !== ALL;
  return (
    <Stack gap="md">
      <Stack direction="row" gap="sm" className="flex-wrap">
        <SearchInput
          aria-label="Search documents"
          placeholder="Search by title or path"
          value={q}
          onChange={(e: React.ChangeEvent<HTMLInputElement>) => {
            setQ(e.target.value);
            setOffset(0);
          }}
        />
        <Select
          value={kind}
          onValueChange={(v: string) => {
            setKind(v);
            setOffset(0);
          }}
        >
          <SelectTrigger aria-label="Kind" className="w-48">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>All kinds</SelectItem>
            {(data?.kinds ?? []).map((k) => (
              <SelectItem key={k} value={k}>
                {k}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </Stack>
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        {data && data.items.length === 0 ? (
          <Typography variant="body" className="text-[var(--foreground-muted)]">
            {filtered
              ? "No documents match these filters. Clear them to see all documents."
              : synced
                ? "This source has no documents."
                : "Run a sync to read this source's documents."}
          </Typography>
        ) : (
          <>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Title</TableHead>
                  <TableHead>Kind</TableHead>
                  <TableHead>Last changed</TableHead>
                  <TableHead>Links</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(data?.items ?? []).map((d) => (
                  <TableRow key={d.page_id}>
                    <TableCell>{d.display_name ?? d.page_id}</TableCell>
                    <TableCell>{d.kind ?? ""}</TableCell>
                    <TableCell>
                      <When iso={d.last_changed} />
                    </TableCell>
                    <TableCell>
                      <Stack direction="row" gap="sm">
                        {d.note_path ? (
                          <Link className="underline" to={`/library/${d.note_path}`}>
                            Note
                          </Link>
                        ) : null}
                        {d.portal_url ? (
                          <a
                            className="underline"
                            href={d.portal_url}
                            target="_blank"
                            rel="noreferrer noopener"
                          >
                            Source
                            <span className="sr-only"> (opens in a new tab)</span>
                          </a>
                        ) : null}
                      </Stack>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <Stack direction="row" gap="sm" className="items-center">
              <Button
                size="sm"
                variant="outline"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - PAGE))}
              >
                Previous
              </Button>
              <Typography variant="caption">
                {data && data.total > 0
                  ? `${offset + 1} to ${Math.min(offset + PAGE, data.total)} of ${data.total}`
                  : ""}
              </Typography>
              <Button
                size="sm"
                variant="outline"
                disabled={!data || offset + PAGE >= data.total}
                onClick={() => setOffset(offset + PAGE)}
              >
                Next
              </Button>
            </Stack>
          </>
        )}
      </StateBoundary>
    </Stack>
  );
}
