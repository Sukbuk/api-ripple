import {
  Button,
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  Stack,
} from "@adsk/weave-shadcn";
type ConflictDialogProps = {
  open: boolean;
  yours: string;
  onDisk: string;
  onReload: () => void;
  onOverwrite: () => void;
  onClose: () => void;
};

export default function ConflictDialog({
  open,
  yours,
  onDisk,
  onReload,
  onOverwrite,
  onClose,
}: ConflictDialogProps) {
  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-4xl">
        <DialogHeader>
          <DialogTitle>Save conflict</DialogTitle>
        </DialogHeader>
        <Stack gap="md">
          <p className="text-sm text-foreground-muted">
            The note changed on disk while you were editing. Compare versions below.
          </p>
          <div className="grid gap-3 md:grid-cols-2">
            <div>
              <p className="mb-1 text-xs font-medium text-foreground-muted">Yours</p>
              <pre className="max-h-64 overflow-auto rounded border border-border p-2 text-xs">{yours}</pre>
            </div>
            <div>
              <p className="mb-1 text-xs font-medium text-foreground-muted">On disk</p>
              <pre className="max-h-64 overflow-auto rounded border border-border p-2 text-xs">{onDisk}</pre>
            </div>
          </div>
        </Stack>
        <DialogFooter>
          <Button variant="outline" onClick={onReload}>Reload from disk</Button>
          <Button variant="solid" onClick={onOverwrite}>Overwrite disk</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
