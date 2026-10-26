import { Stack, Typography } from "@adsk/weave-shadcn";
import type { ReactNode } from "react";

type PageHeaderProps = {
  title: string;
  description?: string;
  actions?: ReactNode;
};

export default function PageHeader({ title, description, actions }: PageHeaderProps) {
  return (
    <Stack
      direction="row"
      gap="md"
      className="shrink-0 flex-wrap items-start justify-between"
    >
      <Stack gap="xs">
        <Typography variant="title" as="h1">{title}</Typography>
        {description ? (
          <Typography variant="body" className="text-foreground-muted">
            {description}
          </Typography>
        ) : null}
      </Stack>
      {actions ? <Stack direction="row" gap="sm" className="shrink-0">{actions}</Stack> : null}
    </Stack>
  );
}
