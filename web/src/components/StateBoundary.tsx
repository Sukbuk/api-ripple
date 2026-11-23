import { BannerDescription, BannerTitle, Button, SkeletonItem, Stack } from "@adsk/weave-shadcn";
import { type ReactNode, useEffect, useMemo, useState } from "react";
import { ApiError } from "@/api/client";
import DismissibleBanner from "@/components/DismissibleBanner";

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
    return (
      <StateBoundaryError error={error} onRetry={onRetry} />
    );
  }
  return children;
}

function StateBoundaryError({
  error,
  onRetry,
}: {
  error: unknown;
  onRetry?: () => void;
}) {
  const { title, description } = useMemo(() => errorMessage(error), [error]);
  const [hidden, setHidden] = useState(false);

  useEffect(() => {
    setHidden(false);
  }, [title, description]);

  return (
    <Stack gap="sm">
      {!hidden ? (
        <DismissibleBanner
          variant="error"
          resetKey={`${title}:${description}`}
          notifyTitle={title}
          notifyDescription={description}
          onDismiss={() => setHidden(true)}
        >
          <BannerTitle>{title}</BannerTitle>
          <BannerDescription>{description}</BannerDescription>
        </DismissibleBanner>
      ) : null}
      {onRetry ? (
        <Button variant="outline" size="sm" onClick={onRetry}>Retry</Button>
      ) : null}
    </Stack>
  );
}
