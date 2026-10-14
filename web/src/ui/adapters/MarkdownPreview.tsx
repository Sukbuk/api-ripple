import { Typography } from "@adsk/weave-shadcn";

export type MarkdownPreviewProps = {
  markdown: string;
  className?: string;
};

/** Lightweight preview until weave Prose / full GFM pipeline lands (R7). */
export default function MarkdownPreview({ markdown, className }: MarkdownPreviewProps) {
  return (
    <article className={className ?? "weave-prose max-w-none p-4"}>
      <Typography variant="body" as="div">
        <pre className="whitespace-pre-wrap font-[family-name:var(--font-family-main)] text-sm">
          {markdown}
        </pre>
      </Typography>
    </article>
  );
}
