import {
  Button,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  EmptyState,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Typography,
} from "@adsk/weave-shadcn";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  deletePostmanCollection,
  fetchPostmanCollections,
  postmanExportUrl,
  type PostmanListRow,
} from "@/api/endpoints";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";
import { When } from "@/features/registry/time";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";

function Status({ row }: { row: PostmanListRow }) {
  if (row.changed === 0 && row.missing === 0) return <span>Up to date</span>;
  return (
    <span>
      {row.changed > 0 ? `${row.changed} changed` : null}
      {row.changed > 0 && row.missing > 0 ? ", " : null}
      {row.missing > 0 ? `${row.missing} no longer in the documentation` : null}
    </span>
  );
}

export default function PostmanListPage() {
  useDocumentTitle("Postman collections");
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [doomed, setDoomed] = useState<PostmanListRow | null>(null);
  const [error, setError] = useState("");

  const list = useQuery({ queryKey: ["postman-collections"], queryFn: fetchPostmanCollections });
  const remove = useMutation({
    mutationFn: (id: number) => deletePostmanCollection(id),
    onSuccess: () => {
      setDoomed(null);
      setError("");
      void queryClient.invalidateQueries({ queryKey: ["postman-collections"] });
    },
    onError: (e) => setError(e instanceof Error ? e.message : "The collection was not deleted."),
  });

  const rows = list.data?.items ?? [];
  const newButton = (
    <Button variant="solid" onClick={() => navigate("/postman/new")}>
      New collection
    </Button>
  );

  return (
    <PageFrame
      title="Postman collections"
      description="Pick endpoints from the documentation you have synced and download them as a Postman collection with its environment."
      actions={rows.length > 0 ? newButton : undefined}
    >
      <PageBlock>
        <StateBoundary isLoading={list.isLoading} error={list.error} onRetry={() => void list.refetch()}>
          {rows.length === 0 ? (
            <EmptyState
              title="No collections yet"
              description="A collection is a saved set of endpoints. You can download it again after the documentation changes."
              action={newButton}
            />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Name</TableHead>
                  <TableHead className="text-right">Endpoints</TableHead>
                  <TableHead>Last downloaded</TableHead>
                  <TableHead>Documentation</TableHead>
                  <TableHead>Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((row) => (
                  <TableRow key={row.id}>
                    <TableCell>
                      <Link className="underline" to={`/postman/${row.id}`}>
                        {row.name}
                      </Link>
                      {row.description ? (
                        <Typography variant="caption" className="block text-[var(--foreground-muted)]">
                          {row.description}
                        </Typography>
                      ) : null}
                    </TableCell>
                    <TableCell className="text-right">{row.items}</TableCell>
                    <TableCell>
                      <When iso={row.last_exported_at} />
                    </TableCell>
                    <TableCell>
                      <Status row={row} />
                    </TableCell>
                    <TableCell>
                      <Stack direction="row" gap="sm">
                        <Button asChild size="sm" variant="outline">
                          <a href={postmanExportUrl(row.id)} download>
                            Download<span className="sr-only"> {row.name} as a zip</span>
                          </a>
                        </Button>
                        <Button asChild size="sm" variant="outline">
                          <Link to={`/postman/${row.id}`}>
                            Edit<span className="sr-only"> {row.name}</span>
                          </Link>
                        </Button>
                        <Button size="sm" variant="outline" onClick={() => setDoomed(row)}>
                          Delete<span className="sr-only"> {row.name}</span>
                        </Button>
                      </Stack>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </StateBoundary>
      </PageBlock>

      <Dialog open={doomed !== null} onOpenChange={(open) => !open && setDoomed(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete this collection?</DialogTitle>
            <DialogDescription>
              {doomed ? `"${doomed.name}" is removed from this app. ` : ""}Files you already
              downloaded are not affected, and the documentation is not changed.
            </DialogDescription>
          </DialogHeader>
          {error ? (
            <Typography variant="body" role="alert" className="text-[var(--destructive)]">
              {error}
            </Typography>
          ) : null}
          <DialogFooter>
            <Button variant="outline" onClick={() => setDoomed(null)}>
              Keep it
            </Button>
            <Button
              variant="destructive"
              disabled={remove.isPending}
              onClick={() => doomed && remove.mutate(doomed.id)}
            >
              Delete collection
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </PageFrame>
  );
}
