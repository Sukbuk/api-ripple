import { Banner, Button, SkeletonItem, Stack } from "@adsk/weave-shadcn";
import type { ReactNode } from "react";
import { ApiError } from "@/api/client";

type StateBoundaryProps = {
  isLoading: boolean;
  error: unknown;
  onRetry?: () => void;
  skeleton?: ReactNode;
  children: ReactNode;
};

function errorMessage(error: unknown): { title: string; description: string } {
  if (error instanceof ApiError) {
    return {
      title: error.message,
      description: error.hint ?? `HTTP ${error.status}`,
    };
  }
  if (error instanceof Error) {
    return { title: "Something went wrong", description: error.message };
  }
  return { title: "Something went wrong", description: "Unknown error" };
}

export default function StateBoundary({
  isLoading,
  error,
  onRetry,
  skeleton,
  children,
}: StateBoundaryProps) {
  if (isLoading) {
    return (
      skeleton ?? (
        <Stack gap="md">
          <SkeletonItem className="h-8 w-48" />
          <SkeletonItem className="h-32 w-full" />
        </Stack>
      )
    );
  }
  if (error) {
    const { title, description } = errorMessage(error);
    return (
      <Stack gap="sm">
        <Banner variant="error" title={title} description={description} />
        {onRetry ? (
          <Button variant="outline" size="sm" onClick={onRetry}>Retry</Button>
        ) : null}
      </Stack>
    );
  }
  return children;
}
