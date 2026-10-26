import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import { markdown, markdownLanguage } from "@codemirror/lang-markdown";
import { syntaxHighlighting, defaultHighlightStyle } from "@codemirror/language";
import { searchKeymap } from "@codemirror/search";
import { EditorState, RangeSetBuilder, type Extension } from "@codemirror/state";
import {
  Decoration,
  EditorView,
  ViewPlugin,
  type DecorationSet,
  type ViewUpdate,
  keymap,
  lineNumbers,
} from "@codemirror/view";
import { useEffect, useRef } from "react";
import "./cm-editor.css";

export type CmMarkdownEditorProps = {
  value: string;
  onChange: (value: string) => void;
  readOnly?: boolean;
  readOnlyRanges?: { start: number; end: number }[];
  className?: string;
  placeholder?: string;
};

function protectedRangesExtension(ranges: { start: number; end: number }[]): Extension {
  return EditorState.changeFilter.of((tr) => {
    if (!tr.docChanged || ranges.length === 0) return true;
    let allowed = true;
    tr.changes.iterChanges((fromA, toA) => {
      for (const range of ranges) {
        if (fromA < range.end && toA > range.start) allowed = false;
      }
    });
    return allowed;
  });
}

function protectedHighlight(ranges: { start: number; end: number }[]): Extension {
  return ViewPlugin.fromClass(
    class {
      decorations: DecorationSet;
      constructor(view: EditorView) {
        this.decorations = this.build(view);
      }
      update(update: ViewUpdate) {
        if (update.docChanged || update.viewportChanged) {
          this.decorations = this.build(update.view);
        }
      }
      build(view: EditorView) {
        const builder = new RangeSetBuilder<Decoration>();
        for (const range of ranges) {
          builder.add(
            range.start,
            Math.min(range.end, view.state.doc.length),
            Decoration.mark({ class: "cm-protected-region" }),
          );
        }
        return builder.finish();
      }
    },
    { decorations: (v) => v.decorations },
  );
}

export default function CmMarkdownEditor({
  value,
  onChange,
  readOnly = false,
  readOnlyRanges = [],
  className,
}: CmMarkdownEditorProps) {
  const hostRef = useRef<HTMLDivElement>(null);
  const viewRef = useRef<EditorView | null>(null);
  const onChangeRef = useRef(onChange);
  const programmaticRef = useRef(false);
  const rangesRef = useRef(readOnlyRanges);

  useEffect(() => {
    onChangeRef.current = onChange;
  }, [onChange]);

  useEffect(() => {
    rangesRef.current = readOnlyRanges;
  }, [readOnlyRanges]);

  useEffect(() => {
    if (!hostRef.current) return;
    const extensions: Extension[] = [
      lineNumbers(),
      history(),
      markdown({ base: markdownLanguage }),
      syntaxHighlighting(defaultHighlightStyle, { fallback: true }),
      keymap.of([...defaultKeymap, ...historyKeymap, ...searchKeymap]),
      EditorView.lineWrapping,
      EditorView.updateListener.of((update) => {
        if (update.docChanged && !programmaticRef.current) {
          onChangeRef.current(update.state.doc.toString());
        }
      }),
      EditorState.readOnly.of(readOnly),
      protectedRangesExtension(rangesRef.current),
      protectedHighlight(rangesRef.current),
    ];
    const state = EditorState.create({ doc: value, extensions });
    const view = new EditorView({ state, parent: hostRef.current });
    viewRef.current = view;
    return () => {
      view.destroy();
      viewRef.current = null;
    };
  }, []);

  useEffect(() => {
    const view = viewRef.current;
    if (!view) return;
    const current = view.state.doc.toString();
    if (current !== value) {
      programmaticRef.current = true;
      view.dispatch({
        changes: { from: 0, to: current.length, insert: value },
      });
      programmaticRef.current = false;
    }
  }, [value]);

  return (
    <div
      ref={hostRef}
      className={`vault-cm-host overflow-hidden rounded border border-border text-sm ${className ?? ""}`}
    />
  );
}
