import {
  Button,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  FormControl,
  Input,
  Stack,
  Typography,
} from "@adsk/weave-shadcn";
import { useMutation } from "@tanstack/react-query";
import { useState, type ChangeEvent } from "react";
import { ApiError, postJson } from "@/api/client";
import type { ResolveTargetResponse } from "@/api/generated/models";
import { resolveTarget } from "@/api/tasSyncApi";
import { appNotify } from "@/lib/notifyApp";
import { useJobAction } from "@/jobs/useJobAction";

type AddFromUrlDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onAdded?: () => void;
};

export default function AddFromUrlDialog({ open, onOpenChange, onAdded }: AddFromUrlDialogProps) {
  const [url, setUrl] = useState("");
  const [resolved, setResolved] = useState<ResolveTargetResponse | null>(null);
  const syncJob = useJobAction("sync");

  const resolveMutation = useMutation({
    mutationFn: () => resolveTarget(url.trim()),
    onSuccess: (data) => setResolved(data),
    onError: (err: unknown) => {
      const msg = err instanceof ApiError ? err.message : "Could not resolve URL";
      appNotify({ variant: "error", title: "Resolve failed", description: msg });
      setResolved(null);
    },
  });

  const addSource = async () => {
    if (!resolved) return;
    try {
      await postJson("/api/sources", {
        id: resolved.source_id,
        title: resolved.title,
        enabled: true,
        scope: resolved.scope,
      });
      appNotify({ title: "Source added", description: resolved.source_id });
      onOpenChange(false);
      setUrl("");
      setResolved(null);
      onAdded?.();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Create failed";
      appNotify({ variant: "error", title: "Could not add source", description: msg });
    }
  };

  const syncNow = async () => {
    if (!resolved) return;
    await syncJob.start({ scope: resolved.scope });
    onOpenChange(false);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Add from URL</DialogTitle>
          <DialogDescription>
            Paste an APS documentation portal URL, CDN page URL, or source id. We resolve scope before syncing.
          </DialogDescription>
        </DialogHeader>
        <Stack gap="md">
          <FormControl label="Documentation URL">
            <Input
              value={url}
              placeholder="https://aps.autodesk.com/en/docs/acc/v1/..."
              onChange={(e: ChangeEvent<HTMLInputElement>) => {
                setUrl(e.target.value);
                setResolved(null);
              }}
            />
          </FormControl>
          <Button
            variant="outline"
            disabled={!url.trim() || resolveMutation.isPending}
            onClick={() => resolveMutation.mutate()}
          >
            Preview scope
          </Button>
          {resolved ? (
            <Stack gap="sm" className="rounded border border-[var(--border)] p-3 text-sm">
              <Typography variant="label">{resolved.title}</Typography>
              <Typography variant="body">
                Source <strong>{resolved.source_id}</strong> · {resolved.scope_kind} · ~{resolved.page_count} pages
              </Typography>
              <ul className="list-disc pl-5 text-[var(--foreground-muted)]">
                {resolved.preview.slice(0, 8).map((p, i) => (
                  <li key={i}>{p.title ?? p.page_key ?? "Page"}</li>
                ))}
              </ul>
            </Stack>
          ) : null}
        </Stack>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button variant="outline" disabled={!resolved} onClick={() => void syncNow()}>Sync now</Button>
          <Button variant="solid" disabled={!resolved} onClick={() => void addSource()}>Add to sources</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
