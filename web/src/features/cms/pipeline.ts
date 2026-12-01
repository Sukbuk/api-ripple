import type { CmsStatus } from "@/features/cms/api";

/** The single most useful next step, computed from pipeline state. Drives the overview's primary button. */
export type NextAction = "connect" | "busy" | "preview" | "review-push" | "commit";

export function nextAction(status: CmsStatus | undefined): NextAction {
  if (!status || !status.configured) return "connect";
  if (status.busy) return "busy";
  const preview = status.lastPreview;
  if (!preview || preview.status !== "completed") return "preview";
  // A completed preview with changes is ready to push; a no-op preview suggests committing what is there.
  const changed = (preview.files_added ?? 0) + (preview.files_changed ?? 0);
  if (changed === 0) return "commit";
  return "review-push";
}

export const NEXT_ACTION_LABEL: Record<NextAction, string> = {
  connect: "Connect the CMS",
  busy: "A pipeline job is running",
  preview: "Preview an update",
  "review-push": "Review and push",
  commit: "Open the CMS to commit",
};

/** Whether a push needs an explicit acknowledgement (breaking changes or unmapped sources). */
export function needsAcknowledgement(preview: CmsStatus["lastPreview"]): boolean {
  if (!preview) return false;
  return (preview.breaking_count ?? 0) > 0 || (preview.unmapped_count ?? 0) > 0;
}
