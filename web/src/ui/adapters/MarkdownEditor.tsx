import { Textarea } from "@adsk/weave-shadcn";

export type MarkdownEditorProps = {
  value: string;
  onChange: (value: string) => void;
  readOnly?: boolean;
  readOnlyRanges?: Array<{ start: number; end: number }>;
  placeholder?: string;
  className?: string;
};

/**
 * Editor adapter (CodeMirror 6 in R7). `readOnlyRanges` reserved for generated-region locking.
 */
export default function MarkdownEditor({
  value,
  onChange,
  readOnly = false,
  placeholder,
  className,
}: MarkdownEditorProps) {
  return (
    <Textarea
      className={className ?? "min-h-[320px] font-mono text-sm"}
      value={value}
      readOnly={readOnly}
      placeholder={placeholder}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}
