import { Button, Stack, Typography } from "@adsk/weave-shadcn";
import { Link } from "react-router-dom";
import PageHeader from "@/components/PageHeader";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";

export default function NotFoundPage() {
  useDocumentTitle("Not found");
  return (
    <Stack gap="md">
      <PageHeader title="Page not found" description="That route does not exist in the dashboard." />
      <Button variant="solid" asChild>
        <Link to="/">Go to Overview</Link>
      </Button>
      <Typography variant="body" className="text-foreground-muted">
        Tip: press <kbd className="rounded border px-1">Ctrl</kbd>+<kbd className="rounded border px-1">K</kbd> to open the command palette.
      </Typography>
    </Stack>
  );
}
