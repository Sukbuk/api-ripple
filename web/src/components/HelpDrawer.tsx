import {
  Button,
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  Stack,
  Typography,
} from "@adsk/weave-shadcn";

type HelpDrawerProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onShowSetup?: () => void;
  onShowDiagnostics?: () => void;
};

const SHORTCUTS = [
  { keys: "Ctrl K", action: "Command palette" },
  { keys: "Alt J", action: "Toggle job tray" },
  { keys: "Ctrl Shift J", action: "Toggle diagnostics log" },
  { keys: "g then o", action: "Go to Overview" },
  { keys: "g then c", action: "Go to Changes" },
  { keys: "g then j", action: "Go to Jobs" },
];

const GLOSSARY = [
  { term: "Sync", def: "Fetches APS documentation into your local vault and records changes." },
  { term: "Knowledge graph", def: "Entities and links derived from stored pages for exploration." },
  { term: "Neo4j mirror", def: "Optional publish of the graph to Neo4j for Cypher queries." },
];

export default function HelpDrawer({ open, onOpenChange, onShowSetup, onShowDiagnostics }: HelpDrawerProps) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent
        side="right"
        className="overflow-y-auto !w-[min(24rem,calc(100vw-2rem))] !max-w-[min(24rem,calc(100vw-2rem))]"
      >
        <SheetHeader>
          <SheetTitle>Help & shortcuts</SheetTitle>
          <SheetDescription>
            Weekly sync → Markdown vault → change digests and a browsable knowledge graph.
          </SheetDescription>
        </SheetHeader>
        <Stack gap="lg" className="mt-4">
          {onShowSetup ? (
            <Button variant="outline" size="sm" onClick={onShowSetup}>
              Show setup checklist
            </Button>
          ) : null}
          {onShowDiagnostics ? (
            <Button variant="outline" size="sm" onClick={onShowDiagnostics}>
              Open diagnostics log
            </Button>
          ) : null}
          <div>
            <Typography variant="label">Advanced</Typography>
            <p className="mt-1 text-sm text-[var(--foreground-muted)]">
              Background jobs and sync progress stay in the job tray. The diagnostics log is for
              support and troubleshooting — most users can ignore it.
            </p>
          </div>
          <div>
            <Typography variant="label">Keyboard</Typography>
            <ul className="mt-2 space-y-1 text-sm">
              {SHORTCUTS.map((s) => (
                <li key={s.keys}>
                  <kbd className="rounded border px-1">{s.keys}</kbd> — {s.action}
                </li>
              ))}
            </ul>
          </div>
          <div>
            <Typography variant="label">Glossary</Typography>
            <ul className="mt-2 space-y-2 text-sm">
              {GLOSSARY.map((g) => (
                <li key={g.term}>
                  <strong>{g.term}</strong> — {g.def}
                </li>
              ))}
            </ul>
          </div>
        </Stack>
      </SheetContent>
    </Sheet>
  );
}
