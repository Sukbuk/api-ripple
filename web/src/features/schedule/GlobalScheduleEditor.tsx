import { Button, FormControl, Stack, Switch, ToggleGroup, ToggleGroupItem, Typography } from "@adsk/weave-shadcn";
import { useEffect, useMemo, useState } from "react";
import { ApiError, api, putJson } from "@/api/client";
import { scheduleFromDraft, validateDraft, type ScheduleDraft } from "@/features/registry/scheduleModel";
import { defaultTimeZone } from "@/ui/schedule/cronPresets";
import ScheduleFirePreview from "@/ui/schedule/ScheduleFirePreview";
import SchedulePicker from "@/ui/schedule/SchedulePicker";
import { appNotify } from "@/lib/notifyApp";
import { scheduleSchema } from "@/features/schedule/scheduleSchema";

type ApiSchedule = {
  mode: string;
  interval_minutes: number;
  cron: string;
  enabled: boolean;
  next_run_time: string | null;
  timezone?: string;
};

function draftFromGlobal(data: ApiSchedule): { draft: ScheduleDraft; enabled: boolean } {
  const tz = data.timezone?.trim() || defaultTimeZone();
  const enabled = Boolean(data.enabled);
  if (data.mode === "interval") {
    return {
      enabled,
      draft: {
        choice: "interval",
        minutes: data.interval_minutes,
        expr: "0 6 * * 1",
        tz,
      },
    };
  }
  return {
    enabled,
    draft: {
      choice: "cron",
      minutes: 1440,
      expr: data.cron,
      tz,
    },
  };
}

function payloadFromDraft(draft: ScheduleDraft, enabled: boolean) {
  const problem = validateDraft(draft);
  if (problem) throw new Error(problem);
  if (!enabled) {
    return { mode: "interval" as const, interval_minutes: 10080, cron: "0 3 * * 1", enabled: false };
  }
  if (draft.choice === "interval") {
    return {
      mode: "interval" as const,
      interval_minutes: draft.minutes,
      cron: "0 3 * * 1",
      enabled: true,
    };
  }
  return {
    mode: "cron" as const,
    interval_minutes: 10080,
    cron: draft.expr.trim(),
    enabled: true,
  };
}

type Props = {
  showActions?: boolean;
  onSaved?: () => void;
};

/** Global default schedule (`/api/schedule`) for sources that inherit. */
export default function GlobalScheduleEditor({ showActions = true, onSaved }: Props) {
  const [loading, setLoading] = useState(true);
  const [enabled, setEnabled] = useState(false);
  const [draft, setDraft] = useState<ScheduleDraft>({
    choice: "cron",
    minutes: 10080,
    expr: "0 3 * * 0",
    tz: defaultTimeZone(),
  });
  const [mode, setMode] = useState<"interval" | "cron">("cron");
  const [nextRun, setNextRun] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);

  useEffect(() => {
    let live = true;
    setLoading(true);
    api<ApiSchedule>("/api/schedule")
      .then((data) => {
        if (!live) return;
        const mapped = draftFromGlobal(data);
        setEnabled(mapped.enabled);
        setDraft(mapped.draft);
        setMode(data.mode === "interval" ? "interval" : "cron");
        setNextRun(data.next_run_time);
        setDirty(false);
      })
      .finally(() => {
        if (live) setLoading(false);
      });
    return () => {
      live = false;
    };
  }, []);

  const scheduleJson = useMemo(() => {
    if (!enabled) return { mode: "disabled" as const };
    if (mode === "interval") return scheduleFromDraft({ ...draft, choice: "interval" });
    return scheduleFromDraft({ ...draft, choice: "cron" });
  }, [draft, enabled, mode]);

  const problem = enabled ? validateDraft({ ...draft, choice: mode }) : null;

  const save = async () => {
    try {
      const body = payloadFromDraft({ ...draft, choice: mode }, enabled);
      const parsed = scheduleSchema.safeParse(body);
      if (!parsed.success) {
        appNotify({
          variant: "error",
          title: "Invalid schedule",
          description: parsed.error.issues[0]?.message ?? "Check fields",
        });
        return;
      }
      const res = await putJson<{ next_run_time?: string | null }>("/api/schedule", parsed.data);
      appNotify({ title: "Saved", description: "Global schedule updated." });
      setNextRun(res.next_run_time ?? null);
      setDirty(false);
      onSaved?.();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : err instanceof Error ? err.message : "Save failed";
      appNotify({ variant: "error", title: "Could not save schedule", description: msg });
    }
  };

  if (loading) {
    return (
      <Typography variant="body" className="text-[var(--foreground-muted)]">
        Loading schedule…
      </Typography>
    );
  }

  return (
    <Stack gap="md">
      <Stack direction="row" gap="sm" className="items-center">
        <Switch checked={enabled} onCheckedChange={(v: boolean) => { setEnabled(v); setDirty(true); }} />
        <Typography>Automatic sync enabled</Typography>
      </Stack>
      {enabled ? (
        <>
          <ToggleGroup
            type="single"
            value={mode}
            onValueChange={(v: string) => {
              if (v === "interval" || v === "cron") {
                setMode(v);
                setDirty(true);
              }
            }}
          >
            <ToggleGroupItem value="interval">Interval</ToggleGroupItem>
            <ToggleGroupItem value="cron">Calendar</ToggleGroupItem>
          </ToggleGroup>
          {mode === "interval" ? (
            <SchedulePicker
              kind="interval"
              minutes={draft.minutes}
              onChange={(minutes) => {
                setDraft((d) => ({ ...d, minutes }));
                setDirty(true);
              }}
            />
          ) : (
            <SchedulePicker
              kind="cron"
              expr={draft.expr}
              tz={draft.tz}
              onChange={({ expr, tz }) => {
                setDraft((d) => ({ ...d, expr, tz }));
                setDirty(true);
              }}
            />
          )}
        </>
      ) : (
        <Typography variant="caption" className="text-[var(--foreground-muted)]">
          Sources without their own schedule will not run on a timer.
        </Typography>
      )}

      <ScheduleFirePreview
        schedule={scheduleJson ?? null}
        problem={problem}
        timeZone={draft.tz}
      />

      <Typography variant="body">
        Next scheduled run: {nextRun ? new Date(nextRun).toLocaleString() : "—"}
      </Typography>

      {showActions ? (
        <FormControl>
          <Stack direction="row" gap="sm">
            <Button variant="solid" onClick={() => void save()} disabled={!dirty || Boolean(problem)}>
              Save schedule
            </Button>
          </Stack>
        </FormControl>
      ) : null}
    </Stack>
  );
}
