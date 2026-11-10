import { SkeletonItem, Stack } from "@adsk/weave-shadcn";

/** Placeholder while a lazily loaded page downloads. */
export default function RouteFallback() {
  return (
    <div className="p-[var(--space-page)]" role="status" aria-label="Loading page">
      <Stack gap="md">
        <SkeletonItem className="h-8 w-48" />
        <SkeletonItem className="h-32 w-full" />
      </Stack>
    </div>
  );
}
