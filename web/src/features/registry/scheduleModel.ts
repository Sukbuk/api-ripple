/** Schedule editor model: the four choices from UX4-5 and the JSON the API stores. */

export type ScheduleChoice = "inherit" | "off" | "interval" | "cron";

export type ScheduleDraft = {
  choice: ScheduleChoice;
  minutes: number;
  expr: string;
  tz: string;
};

export type ScheduleJson = {
  mode: "disabled" | "interval" | "cron";
  minutes?: number;
  expr?: string;
  tz?: string;
} | null;

export const MIN_INTERVAL_MINUTES = 15;

export function draftFromSchedule(schedule: ScheduleJson | undefined): ScheduleDraft {
  const base: ScheduleDraft = { choice: "inherit", minutes: 1440, expr: "0 6 * * *", tz: "UTC" };
  if (!schedule) return base;
  if (schedule.mode === "disabled") return { ...base, choice: "off" };
  if (schedule.mode === "interval") {
    return { ...base, choice: "interval", minutes: schedule.minutes ?? base.minutes };
  }
  return { ...base, choice: "cron", expr: schedule.expr ?? base.expr, tz: schedule.tz ?? "UTC" };
}

/** `null` means "inherit" (the API stores no schedule). */
export function scheduleFromDraft(draft: ScheduleDraft): ScheduleJson {
  switch (draft.choice) {
    case "inherit":
      return null;
    case "off":
      return { mode: "disabled" };
    case "interval":
      return { mode: "interval", minutes: draft.minutes };
    case "cron":
      return { mode: "cron", expr: draft.expr.trim(), tz: draft.tz };
  }
}

/** First problem with the draft, or `null`. The server validates again. */
export function validateDraft(draft: ScheduleDraft): string | null {
  if (draft.choice === "interval") {
    if (!Number.isInteger(draft.minutes) || draft.minutes < MIN_INTERVAL_MINUTES) {
      return `Run at most every ${MIN_INTERVAL_MINUTES} minutes.`;
    }
  }
  if (draft.choice === "cron") {
    if (draft.expr.trim().split(/\s+/).length !== 5) {
      return "A cron expression has 5 fields, for example 0 6 * * *.";
    }
    if (!draft.tz.trim()) return "Pick a time zone.";
  }
  return null;
}

export function describeSchedule(schedule: ScheduleJson | undefined, origin?: string): string {
  const from = origin && origin !== "none" ? ` (from ${origin})` : "";
  if (!schedule) return origin === "none" || !origin ? "Not scheduled" : `Not scheduled${from}`;
  if (schedule.mode === "interval") {
    const m = schedule.minutes ?? 0;
    const text = m % 1440 === 0 ? `Every ${m / 1440} day(s)` : m % 60 === 0 ? `Every ${m / 60} hour(s)` : `Every ${m} min`;
    return text + from;
  }
  if (schedule.mode === "cron") return `Cron ${schedule.expr} ${schedule.tz ?? "UTC"}${from}`;
  return `Off${from}`;
}

export type Health = "healthy" | "warning" | "failing" | "never_run" | "disabled";

const HEALTH_TEXT: Record<Health, string> = {
  healthy: "Healthy",
  warning: "Warnings",
  failing: "Failing",
  never_run: "Not synced yet",
  disabled: "Disabled",
};

/** Status is a word as well as a colour (WCAG 1.4.1). */
export function healthLabel(health: string): string {
  return HEALTH_TEXT[health as Health] ?? health;
}
