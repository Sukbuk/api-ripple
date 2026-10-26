import { Typography } from "@adsk/weave-shadcn";
import type { ReactNode } from "react";

type FormSectionProps = {
  label: string;
  description?: ReactNode;
  children: ReactNode;
  className?: string;
};

/** Settings-style label column + control column (max 640px control). */
export default function FormSection({
  label,
  description,
  children,
  className = "",
}: FormSectionProps) {
  return (
    <div
      className={`grid max-w-3xl gap-4 border-b border-border py-4 last:border-b-0 sm:grid-cols-[minmax(0,12rem)_1fr] ${className}`.trim()}
    >
      <div className="space-y-1">
        <Typography variant="label" as="label">
          {label}
        </Typography>
        {description ? (
          <Typography variant="body" className="text-sm text-foreground-muted">
            {description}
          </Typography>
        ) : null}
      </div>
      <div className="min-w-0 max-w-[40rem]">{children}</div>
    </div>
  );
}
