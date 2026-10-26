import { Textarea } from "@adsk/weave-shadcn";
import { lazy, Suspense } from "react";

const CmMarkdownEditor = lazy(() => import("@/ui/adapters/CmMarkdownEditor"));

export type MarkdownEditorProps = {
  value: string;
  onChange: (value: string) => void;
  readOnly?: boolean;
  readOnlyRanges?: Array<{ start: number; end: number }>;
  placeholder?: string;
  className?: string;
};

export default function MarkdownEditor(props: MarkdownEditorProps) {
  return (
    <Suspense
      fallback={
        <Textarea
          className={props.className ?? "min-h-[320px] font-mono text-sm"}
          value={props.value}
          readOnly={props.readOnly}
          placeholder={props.placeholder}
          onChange={(e) => props.onChange(e.target.value)}
        />
      }
    >
      <CmMarkdownEditor {...props} />
    </Suspense>
  );
}
