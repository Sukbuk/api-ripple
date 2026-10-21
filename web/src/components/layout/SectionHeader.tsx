import { Typography } from "@adsk/weave-shadcn";
import type { ReactNode } from "react";

type SectionHeaderProps = {
  title: string;
  description?: ReactNode;
  className?: string;
};

export default function SectionHeader({ title, description, className = "" }: SectionHeaderProps) {
  return (
    <header className={`space-y-1 ${className}`.trim()}>
      <Typography variant="title" as="h2" className="text-lg">
        {title}
      </Typography>
      {description ? (
        <Typography variant="body" className="text-sm text-foreground-muted">
          {description}
        </Typography>
      ) : null}
    </header>
  );
}
