import {
  Button,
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
import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { fetchCoachingDecks } from "@/api/endpoints";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useFeatures } from "@/hooks/useFeatures";

export default function CoachingListPage() {
  useDocumentTitle("Coaching decks");
  const navigate = useNavigate();
  const features = useFeatures();
  const list = useQuery({
    queryKey: ["coaching-decks"],
    queryFn: fetchCoachingDecks,
    enabled: features.coaching_decks,
  });

  if (!features.coaching_decks) {
    return (
      <PageFrame title="Coaching decks" description="Turn synced API documentation into source-grounded slide decks.">
        <PageBlock>
          <Typography variant="body">
            Enable <strong>Coaching decks</strong> under Settings → Sync &amp; features, then restart if prompted.
          </Typography>
        </PageBlock>
      </PageFrame>
    );
  }

  const rows = list.data?.items ?? [];

  return (
    <PageFrame
      title="Coaching decks"
      description="Build editable PowerPoint coaching decks from synced HTTP documentation, with optional Postman pairing."
      actions={
        <Button variant="solid" onClick={() => navigate("/coaching/new")}>
          New deck
        </Button>
      }
    >
      <PageBlock>
        <StateBoundary isLoading={list.isLoading} error={list.error} onRetry={() => void list.refetch()}>
          {rows.length === 0 ? (
            <EmptyState
              title="No coaching decks yet"
              description="Create a deck from selected endpoints and a PowerPoint template profile."
              action={
                <Button variant="solid" onClick={() => navigate("/coaching/new")}>
                  New deck
                </Button>
              }
            />
          ) : (
            <Stack gap="md">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Name</TableHead>
                    <TableHead>Updated</TableHead>
                    <TableHead />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => (
                    <TableRow key={row.id}>
                      <TableCell>{row.name}</TableCell>
                      <TableCell>{row.updated_at}</TableCell>
                      <TableCell>
                        <Link className="text-sm underline" to={`/coaching/${row.id}`}>
                          Edit
                        </Link>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Stack>
          )}
        </StateBoundary>
      </PageBlock>
    </PageFrame>
  );
}