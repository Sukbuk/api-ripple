import { FormControl, Input, RadioGroup, RadioGroupItem, Stack, Typography } from "@adsk/weave-shadcn";
import { useEffect, useState, type ChangeEvent } from "react";
import { postJson } from "@/api/client";
import {
  type ScheduleChoice,
  type ScheduleDraft,
  scheduleFromDraft,
  validateDraft,
} from "@/features/registry/scheduleModel";

type FireTime = { at_utc: string; at_local: string; utc_offset: string };

const CHOICES: { value: ScheduleChoice; label: string; hint: string }[] = [
  { value: "inherit", label: "Inherit", hint: "Use the domain schedule, or the global one." },
  { value: "off", label: "Off", hint: "Never run on a timer." },
  { value: "interval", label: "Every N minutes", hint: "At least 15 minutes." },
  { value: "cron", label: "Cron", hint: "Five fields, in the time zone below." },
];

type Props = {
  draft: ScheduleDraft;
  onChange: (next: ScheduleDraft) => void;
  /** Where the schedule comes from while it is inherited, for example "domain". */
  inheritedFrom?: string;
};

export default function ScheduleEditor({ draft, onChange, inheritedFrom }: Props) {
  const [times, setTimes] = useState<FireTime[]>([]);
  const [error, setError] = useState<string | null>(null);
  const problem = validateDraft(draft);

  useEffect(() => {
    const schedule = scheduleFromDraft(draft);
    if (!schedule || schedule.mode === "disabled" || problem) {
      setTimes([]);
      setError(problem);
      return;
    }
    let live = true;
    const id = setTimeout(() => {
      postJson<{ fire_times: FireTime[] }>("/api/registry/schedules/preview", { schedule, count: 3 })
        .then((r) => {
          if (live) {
            setTimes(r.fire_times);
            setError(null);
          }
        })
        .catch((e: unknown) => {
          if (live) setError(e instanceof Error ? e.message : "Preview failed");
        });
    }, 300);
    return () => {
      live = false;
      clearTimeout(id);
    };
  }, [draft, problem]);

  return (
    <Stack gap="md">
      <RadioGroup
        aria-label="Schedule"
        value={draft.choice}
        onValueChange={(v: string) => onChange({ ...draft, choice: v as ScheduleChoice })}
      >
        {CHOICES.map((c) => (
          <label key={c.value} className="flex items-start gap-2">
            <RadioGroupItem value={c.value} aria-label={c.label} />
            <span>
              <Typography variant="label" className="block">{c.label}</Typography>
              <Typography variant="caption" className="block text-[var(--foreground-muted)]">
                {c.value === "inherit" && inheritedFrom ? `Currently from ${inheritedFrom}.` : c.hint}
              </Typography>
            </span>
          </label>
        ))}
      </RadioGroup>

      {draft.choice === "interval" ? (
        <FormControl label="Minutes between runs">
          <Input
            type="number"
            aria-label="Minutes between runs"
            min={15}
            value={draft.minutes}
            onChange={(e: ChangeEvent<HTMLInputElement>) =>
              onChange({ ...draft, minutes: Number(e.target.value) })
            }
          />
        </FormControl>
      ) : null}

      {draft.choice === "cron" ? (
        <Stack gap="sm">
          <FormControl label="Cron expression">
            <Input
              aria-label="Cron expression"
              value={draft.expr}
              onChange={(e: ChangeEvent<HTMLInputElement>) => onChange({ ...draft, expr: e.target.value })}
            />
          </FormControl>
          <FormControl label="Time zone (IANA)">
            <Input
              aria-label="Time zone (IANA)"
              value={draft.tz}
              onChange={(e: ChangeEvent<HTMLInputElement>) => onChange({ ...draft, tz: e.target.value })}
            />
          </FormControl>
        </Stack>
      ) : null}

      <div aria-live="polite">
        {error ? (
          <Typography variant="caption" className="text-[var(--status-danger,#d13438)]">{error}</Typography>
        ) : times.length > 0 ? (
          <Stack gap="xs">
            <Typography variant="label">Next runs</Typography>
            {times.map((t) => (
              <Typography key={t.at_utc} variant="caption">
                {new Date(t.at_local).toLocaleString(undefined, { timeZone: draft.tz || "UTC" })} (UTC{t.utc_offset})
              </Typography>
            ))}
          </Stack>
        ) : null}
      </div>
    </Stack>
  );
}
