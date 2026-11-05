import {
  Button,
  IconButton,
  Stack,
  Typography,
} from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronUp, Copy } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type PointerEvent } from "react";
import { api } from "@/api/client";
import { appNotify } from "@/lib/notifyApp";
import { useShellUiStore } from "@/stores/shellUiStore";

type LogLine = {
  seq: number;
  ts: string;
  level: string;
  logger: string;
  message: string;
};

type LogFilter = "all" | "warn" | "error";

type DiagnosticsDrawerProps = {
  logPath?: string;
};

const LEVEL_RANK: Record<string, number> = {
  DEBUG: 10,
  INFO: 20,
  WARNING: 30,
  WARN: 30,
  ERROR: 40,
  CRITICAL: 50,
};

function passesFilter(level: string, filter: LogFilter): boolean {
  const rank = LEVEL_RANK[level.toUpperCase()] ?? 20;
  if (filter === "all") return true;
  if (filter === "warn") return rank >= 30;
  return rank >= 40;
}

export default function DiagnosticsDrawer({ logPath }: DiagnosticsDrawerProps) {
  const open = useShellUiStore((s) => s.diagnosticsOpen);
  const setOpen = useShellUiStore((s) => s.setDiagnosticsOpen);
  const height = useShellUiStore((s) => s.diagnosticsHeight);
  const setHeight = useShellUiStore((s) => s.setDiagnosticsHeight);

  const [filter, setFilter] = useState<LogFilter>("all");
  const [lines, setLines] = useState<LogLine[]>([]);
  const afterSeqRef = useRef(0);
  const scrollRef = useRef<HTMLDivElement>(null);
  const stickToBottomRef = useRef(true);

  useEffect(() => {
    if (!open) return;
    afterSeqRef.current = 0;
    setLines([]);
    stickToBottomRef.current = true;
  }, [open]);

  useQuery({
    queryKey: ["system-logs-recent", open],
    enabled: open,
    refetchInterval: open ? 1500 : false,
    queryFn: async () => {
      const res = await api<{ lines: LogLine[]; max_seq: number }>(
        `/api/system/logs/recent?after_seq=${afterSeqRef.current}&limit=200`,
      );
      if (res.lines.length) {
        setLines((prev) => {
          const merged = [...prev];
          for (const row of res.lines) {
            if (merged.some((m) => m.seq === row.seq)) continue;
            merged.push(row);
          }
          return merged.slice(-2000);
        });
        afterSeqRef.current = res.max_seq;
      }
      return res;
    },
  });

  const visible = useMemo(
    () => lines.filter((row) => passesFilter(row.level, filter)),
    [lines, filter],
  );

  useEffect(() => {
    if (!open || !stickToBottomRef.current || !scrollRef.current) return;
    scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
  }, [visible, open]);

  const onScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 48;
    stickToBottomRef.current = nearBottom;
  };

  const copyVisible = async () => {
    const text = visible
      .map((row) => `${row.ts} ${row.level} ${row.logger} ${row.message}`)
      .join("\n");
    try {
      await navigator.clipboard.writeText(text || "(no log lines)");
      appNotify({ variant: "success", title: "Copied diagnostics log" });
    } catch {
      appNotify({ variant: "error", title: "Could not copy to clipboard" });
    }
  };

  const copyLogPath = async () => {
    if (!logPath) return;
    try {
      await navigator.clipboard.writeText(logPath);
      appNotify({ variant: "success", title: "Log file path copied" });
    } catch {
      appNotify({ variant: "error", title: "Could not copy path" });
    }
  };

  const startResize = useCallback(
    (e: PointerEvent<HTMLDivElement>) => {
      e.preventDefault();
      const startY = e.clientY;
      const startH = height;
      const onMove = (ev: PointerEvent) => {
        const delta = startY - ev.clientY;
        setHeight(startH + delta);
      };
      const onUp = () => {
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
      };
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
    },
    [height, setHeight],
  );

  if (!open) return null;

  return (
    <section
      className="flex shrink-0 flex-col border-t border-[var(--border-subtle)] bg-[var(--surface-elevated)]"
      style={{ height }}
      aria-label="Diagnostics log"
    >
      <div
        role="separator"
        aria-orientation="horizontal"
        aria-label="Resize diagnostics panel"
        className="flex h-2 cursor-row-resize items-center justify-center border-b border-[var(--border-subtle)]"
        onPointerDown={startResize}
      >
        <span className="h-0.5 w-10 rounded-full bg-[var(--border-strong)]" />
      </div>
      <Stack
        direction="row"
        gap="sm"
        className="items-center justify-between px-3 py-1.5"
      >
        <Typography variant="label">Diagnostics</Typography>
        <Stack direction="row" gap="xs" className="items-center">
          {(["all", "warn", "error"] as const).map((key) => (
            <Button
              key={key}
              size="sm"
              variant={filter === key ? "solid" : "ghost"}
              onClick={() => setFilter(key)}
            >
              {key === "all" ? "All" : key === "warn" ? "Warning+" : "Error"}
            </Button>
          ))}
          {logPath ? (
            <Button variant="ghost" size="sm" onClick={() => void copyLogPath()}>
              Copy log path
            </Button>
          ) : null}
          <IconButton variant="ghost" size="sm" aria-label="Copy visible log lines" onClick={() => void copyVisible()}>
            <Copy className="size-4" />
          </IconButton>
          <IconButton
            variant="ghost"
            size="sm"
            aria-label="Close diagnostics log"
            onClick={() => setOpen(false)}
          >
            <ChevronDown className="size-4" />
          </IconButton>
        </Stack>
      </Stack>
      <div
        ref={scrollRef}
        onScroll={onScroll}
        className="min-h-0 flex-1 overflow-auto px-3 pb-2 font-mono text-xs leading-relaxed"
        role="log"
        aria-live="polite"
      >
        {visible.length === 0 ? (
          <p className="text-[var(--foreground-muted)]">Waiting for log output…</p>
        ) : (
          visible.map((row) => (
            <div key={row.seq} className="whitespace-pre-wrap break-all">
              <span className="text-[var(--foreground-muted)]">{row.ts} </span>
              <span
                className={
                  row.level === "ERROR" || row.level === "CRITICAL"
                    ? "text-[var(--status-error)]"
                    : row.level === "WARNING"
                      ? "text-[var(--status-warning)]"
                      : ""
                }
              >
                {row.level}
              </span>{" "}
              <span className="text-[var(--foreground-muted)]">{row.logger}</span> {row.message}
            </div>
          ))
        )}
      </div>
    </section>
  );
}

export function DiagnosticsToggleButton() {
  const open = useShellUiStore((s) => s.diagnosticsOpen);
  const toggle = useShellUiStore((s) => s.toggleDiagnostics);
  return (
    <Button
      variant="ghost"
      size="sm"
      className="hidden sm:inline-flex"
      aria-label={open ? "Hide diagnostics log" : "Show diagnostics log, Ctrl Shift J"}
      aria-expanded={open}
      onClick={toggle}
    >
      {open ? (
        <ChevronDown className="mr-1 size-4" aria-hidden />
      ) : (
        <ChevronUp className="mr-1 size-4" aria-hidden />
      )}
      <span className="text-[var(--foreground-muted)]">Logs</span>
    </Button>
  );
}
