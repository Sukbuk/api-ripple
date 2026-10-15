import {
  Button,
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  FormControl,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Stack,
  Textarea,
} from "@adsk/weave-shadcn";
import { useEffect, useState } from "react";
import type { ChangeEvent } from "react";
import { ApiError, api } from "@/api/client";
import { appNotify } from "@/lib/notifyApp";

type ScopeMode = "whole" | "subtree" | "pages";

type ScopeDraft = {
  mode: ScopeMode;
  include_prefixes: string;
  exclude_prefixes: string;
  page_url_paths: string;
};

function linesToList(text: string): string[] {
  return text
    .split("\n")
    .map((s) => s.trim())
    .filter(Boolean);
}

function listToLines(items: string[] | undefined): string {
  return (items ?? []).join("\n");
}

function fromApiScope(scope: Record<string, unknown> | null | undefined): ScopeDraft {
  if (!scope || Object.keys(scope).length === 0) {
    return { mode: "whole", include_prefixes: "", exclude_prefixes: "", page_url_paths: "" };
  }
  const mode = String(scope.mode ?? "whole") as ScopeMode;
  return {
    mode: mode === "subtree" || mode === "pages" ? mode : "whole",
    include_prefixes: listToLines(scope.include_prefixes as string[] | undefined),
    exclude_prefixes: listToLines(scope.exclude_prefixes as string[] | undefined),
    page_url_paths: listToLines(scope.page_url_paths as string[] | undefined),
  };
}

function toApiScope(draft: ScopeDraft): Record<string, unknown> | null {
  if (draft.mode === "whole") return null;
  return {
    mode: draft.mode,
    include_prefixes: linesToList(draft.include_prefixes),
    exclude_prefixes: linesToList(draft.exclude_prefixes),
    page_url_paths: linesToList(draft.page_url_paths),
  };
}

type Props = {
  sourceId: string | null;
  scope: Record<string, unknown> | null | undefined;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved: () => void;
};

export default function ScopeEditorDialog({ sourceId, scope, open, onOpenChange, onSaved }: Props) {
  const [draft, setDraft] = useState<ScopeDraft>(() => fromApiScope(scope));

  useEffect(() => {
    if (open) setDraft(fromApiScope(scope));
  }, [open, scope]);

  const save = async () => {
    if (!sourceId) return;
    try {
      await api(`/api/sources/${sourceId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scope: toApiScope(draft) }),
      });
      appNotify({ title: "Scope updated", description: sourceId });
      onOpenChange(false);
      onSaved();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Save failed";
      appNotify({ variant: "error", title: "Could not save scope", description: msg });
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>Sync scope — {sourceId}</DialogTitle>
        </DialogHeader>
        <Stack gap="md">
          <FormControl label="Mode">
            <Select
              value={draft.mode}
              onValueChange={(value) => setDraft({ ...draft, mode: value as ScopeMode })}
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="whole">Whole API (default)</SelectItem>
                <SelectItem value="subtree">Subtree prefixes</SelectItem>
                <SelectItem value="pages">Explicit pages</SelectItem>
              </SelectContent>
            </Select>
          </FormControl>
          {draft.mode === "subtree" ? (
            <FormControl
              label="Include prefixes"
              helperText="One url_path prefix per line (e.g. acc/reference/http/assets)"
            >
              <Textarea
                rows={4}
                value={draft.include_prefixes}
                onChange={(e: ChangeEvent<HTMLTextAreaElement>) =>
                  setDraft({ ...draft, include_prefixes: e.target.value })
                }
              />
            </FormControl>
          ) : null}
          {draft.mode === "pages" ? (
            <FormControl label="Page url paths" helperText="One page url_path per line">
              <Textarea
                rows={4}
                value={draft.page_url_paths}
                onChange={(e: ChangeEvent<HTMLTextAreaElement>) =>
                  setDraft({ ...draft, page_url_paths: e.target.value })
                }
              />
            </FormControl>
          ) : null}
          <FormControl label="Exclude prefixes (optional)" helperText="Applied for any mode">
            <Textarea
              rows={3}
              value={draft.exclude_prefixes}
              onChange={(e: ChangeEvent<HTMLTextAreaElement>) =>
                setDraft({ ...draft, exclude_prefixes: e.target.value })
              }
            />
          </FormControl>
        </Stack>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button variant="solid" onClick={() => void save()}>Save scope</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
