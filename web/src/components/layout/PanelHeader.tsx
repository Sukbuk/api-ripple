import { Typography } from "@adsk/weave-shadcn";
import type { ReactNode } from "react";

type PanelHeaderProps = {
  title?: ReactNode;
  actions?: ReactNode;
  className?: string;
};

export default function PanelHeader({ title, actions, className = "" }: PanelHeaderProps) {
  return (
    <div
      className={`flex h-[var(--panel-header-h)] shrink-0 items-center justify-between gap-2 border-b border-border px-[var(--space-panel)] ${className}`.trim()}
    >
      {title ? (
        <Typography variant="label" as="h2" className="truncate">
          {title}
        </Typography>
      ) : (
        <span />
      )}
      {actions ? <div className="flex shrink-0 items-center gap-2">{actions}</div> : null}
    </div>
  );
}
