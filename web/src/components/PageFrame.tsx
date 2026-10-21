import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@adsk/weave-shadcn";
import type { ReactNode } from "react";
import PageHeader from "@/components/PageHeader";

type PageFrameProps = {
  title: string;
  description?: string;
  actions?: ReactNode;
  /** Full-width strips above the main body (banners, onboarding, toolbars). */
  before?: ReactNode;
  /**
   * Fill the viewport and clip overflow (vault, graph). Default: page scrolls vertically
   * through `before` + body inside the main column.
   */
  fill?: boolean;
  children: ReactNode;
};

/** Page column: fills shell main; children use full-width blocks, not one scrolling card. */
export default function PageFrame({
  title,
  description,
  actions,
  before,
  fill = false,
  children,
}: PageFrameProps) {
  const bodyClass = fill
    ? "flex min-h-0 min-w-0 flex-1 flex-col gap-[var(--space-section)] overflow-hidden"
    : "flex min-h-0 min-w-0 flex-1 flex-col gap-[var(--space-section)] overflow-y-auto overflow-x-hidden overscroll-y-contain";

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-[var(--space-section)] overflow-hidden">
      <PageHeader title={title} description={description} actions={actions} />
      <div className={bodyClass}>
        {before}
        {children}
      </div>
    </div>
  );
}

type PageBlockProps = {
  title?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  /** Grow to use remaining viewport height; scroll inside content only when needed. */
  grow?: boolean;
  /** Content area scrolls when grow is true (default). Set false for custom overflow. */
  scroll?: boolean;
};

/** Full-width panel — same width as Setup checklist and weave Banners. */
export function PageBlock({
  title,
  action,
  children,
  className = "",
  grow = false,
  scroll = true,
}: PageBlockProps) {
  const growClass = grow
    ? "flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden"
    : "w-full shrink-0";
  const contentClass = [
    grow ? "flex min-h-0 flex-1 flex-col" : "",
    scroll ? "overflow-auto" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <Card className={`border-border ${growClass} ${scroll && !grow ? "overflow-hidden" : ""} ${className}`.trim()}>
      {title ? (
        <CardHeader className="flex flex-row items-center justify-between gap-2 space-y-0 pb-2">
          <CardTitle className="text-base">{title}</CardTitle>
          {action}
        </CardHeader>
      ) : null}
      <CardContent className={contentClass || undefined}>
        {children}
      </CardContent>
    </Card>
  );
}

/** @deprecated Use PageBlock */
export function PageInsetSection({
  title,
  action,
  children,
  className,
}: {
  title: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <PageBlock title={title} action={action} className={className}>
      {children}
    </PageBlock>
  );
}
