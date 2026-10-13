import {
  Badge,
  SearchInput,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  TextLink,
  Typography,
} from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { useState, type ChangeEvent } from "react";
import { Link } from "react-router-dom";
import { api } from "@/api/client";
import PageHeader from "@/components/PageHeader";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";

type SearchHit = {
  kind: "entity" | "page";
  id: string;
  label: string;
  subtitle?: string;
  portal_url?: string;
};

export default function SearchPage() {
  useDocumentTitle("Search");
  const [q, setQ] = useState("");

  const { data, isLoading, error, refetch, isFetching } = useQuery({
    queryKey: ["search", q],
    enabled: q.trim().length >= 2,
    queryFn: () => api<{ items: SearchHit[]; count: number }>(`/api/search?q=${encodeURIComponent(q.trim())}&limit=50`),
    staleTime: 15_000,
  });

  const entities = (data?.items ?? []).filter((h) => h.kind === "entity");
  const pages = (data?.items ?? []).filter((h) => h.kind === "page");

  return (
    <>
      <PageHeader title="Search" description="Full-text search across entities and documentation pages." />
      <Stack gap="md">
        <SearchInput
          placeholder="Search entities and pages (min 2 characters)…"
          value={q}
          onChange={(e: ChangeEvent<HTMLInputElement>) => setQ(e.target.value)}
          aria-label="Search query"
        />
        {q.trim().length < 2 ? (
          <Typography variant="body" className="text-[var(--foreground-muted)]">
            Type at least two characters to search.
          </Typography>
        ) : (
          <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
            {isFetching && !isLoading ? (
              <Typography variant="body" className="text-sm text-[var(--foreground-muted)]">Searching…</Typography>
            ) : null}
            {(data?.items ?? []).length === 0 ? (
              <Typography variant="body" className="text-[var(--foreground-muted)]">
                No results for &ldquo;{q}&rdquo;.
              </Typography>
            ) : (
              <Stack gap="lg">
                {entities.length > 0 ? (
                  <div>
                    <Typography variant="label">Entities</Typography>
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>Name</TableHead>
                          <TableHead>Type</TableHead>
                          <TableHead />
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {entities.map((hit) => (
                          <TableRow key={hit.id}>
                            <TableCell>{hit.label}</TableCell>
                            <TableCell>
                              <Badge variant="outline">{hit.subtitle ?? "entity"}</Badge>
                            </TableCell>
                            <TableCell>
                              <Link className="text-sm underline" to={`/graph?focus=${encodeURIComponent(hit.id)}`}>
                                Open in graph
                              </Link>
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                ) : null}
                {pages.length > 0 ? (
                  <div>
                    <Typography variant="label">Pages</Typography>
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>Title</TableHead>
                          <TableHead>Source</TableHead>
                          <TableHead />
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {pages.map((hit) => (
                          <TableRow key={hit.id}>
                            <TableCell>{hit.label}</TableCell>
                            <TableCell>{hit.subtitle ?? "—"}</TableCell>
                            <TableCell>
                              {hit.portal_url ? (
                                <TextLink href={hit.portal_url} external>Portal</TextLink>
                              ) : (
                                <Link className="text-sm underline" to={`/graph?focus=${encodeURIComponent(hit.id)}`}>
                                  Graph
                                </Link>
                              )}
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                ) : null}
              </Stack>
            )}
          </StateBoundary>
        )}
      </Stack>
    </>
  );
}
