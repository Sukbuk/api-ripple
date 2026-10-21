import { Toolbar, type ToolbarProps } from "@adsk/weave-shadcn";

/** App-level toolbar with consistent height. */
export default function AppToolbar({ className, ...props }: ToolbarProps) {
  return (
    <Toolbar
      className={`min-h-[var(--toolbar-h)] shrink-0 px-[var(--space-panel)] ${className ?? ""}`.trim()}
      {...props}
    />
  );
}
