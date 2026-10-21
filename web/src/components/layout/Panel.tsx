import type { ReactNode } from "react";

type PanelProps = {
  children: ReactNode;
  className?: string;
  grow?: boolean;
};

/** Bordered surface with token padding — use with PanelHeader / footer slots. */
export default function Panel({ children, className = "", grow = false }: PanelProps) {
  const growClass = grow ? "flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden" : "";
  return (
    <div
      className={`rounded-md border border-border bg-[var(--surface-100)] ${growClass} ${className}`.trim()}
    >
      {children}
    </div>
  );
}

type PanelBodyProps = {
  children: ReactNode;
  className?: string;
  scroll?: boolean;
};

export function PanelBody({ children, className = "", scroll = true }: PanelBodyProps) {
  const scrollClass = scroll ? "overflow-auto" : "overflow-hidden";
  return (
    <div
      className={`min-h-0 flex-1 p-[var(--space-panel)] ${scrollClass} ${className}`.trim()}
    >
      {children}
    </div>
  );
}

export function PanelFooter({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div
      className={`shrink-0 border-t border-border px-[var(--space-panel)] py-2 ${className}`.trim()}
    >
      {children}
    </div>
  );
}
