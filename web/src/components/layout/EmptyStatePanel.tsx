import { EmptyState, type EmptyStateProps } from "@adsk/weave-shadcn";

/** Consistent empty list / panel state. */
export default function EmptyStatePanel(props: EmptyStateProps) {
  return (
    <div className="flex min-h-[12rem] flex-1 items-center justify-center p-[var(--space-panel)]">
      <EmptyState {...props} />
    </div>
  );
}
