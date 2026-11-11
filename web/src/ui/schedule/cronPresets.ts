/** Build and parse five-field cron strings for the schedule picker (APScheduler / v4 registry). */

export type CronPresetKind = "daily" | "weekly" | "custom";

export type WeeklyDay = 0 | 1 | 2 | 3 | 4 | 5 | 6;

/** Cron DOW: 0 = Sunday, 1 = Monday, … 6 = Saturday. */
export const WEEKDAY_OPTIONS: { value: WeeklyDay; label: string }[] = [
  { value: 1, label: "Monday" },
  { value: 2, label: "Tuesday" },
  { value: 3, label: "Wednesday" },
  { value: 4, label: "Thursday" },
  { value: 5, label: "Friday" },
  { value: 6, label: "Saturday" },
  { value: 0, label: "Sunday" },
];

export const INTERVAL_QUICK_MINUTES = [
  { label: "1 hour", minutes: 60 },
  { label: "6 hours", minutes: 360 },
  { label: "12 hours", minutes: 720 },
  { label: "Daily", minutes: 1440 },
  { label: "Weekly", minutes: 10080 },
] as const;

export function defaultTimeZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  } catch {
    return "UTC";
  }
}

export function parseTimeField(value: string): { hour: number; minute: number } | null {
  const m = /^(\d{1,2}):(\d{2})$/.exec(value.trim());
  if (!m) return null;
  const hour = Number(m[1]);
  const minute = Number(m[2]);
  if (!Number.isInteger(hour) || !Number.isInteger(minute)) return null;
  if (hour < 0 || hour > 23 || minute < 0 || minute > 59) return null;
  return { hour, minute };
}

export function formatTimeField(hour: number, minute: number): string {
  return `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;
}

export function buildDailyCron(hour: number, minute: number): string {
  return `${minute} ${hour} * * *`;
}

export function buildWeeklyCron(hour: number, minute: number, days: WeeklyDay[]): string {
  const sorted = [...new Set(days)].sort((a, b) => a - b);
  const dow = sorted.length > 0 ? sorted.join(",") : "*";
  return `${minute} ${hour} * * ${dow}`;
}

export type ParsedCron = {
  kind: CronPresetKind;
  hour: number;
  minute: number;
  days: WeeklyDay[];
  expr: string;
};

/** Best-effort parse of a five-field cron into daily / weekly / custom. */
export function parseCronPreset(expr: string): ParsedCron {
  const trimmed = expr.trim().replace(/\s+/g, " ");
  const parts = trimmed.split(" ");
  if (parts.length !== 5) {
    return { kind: "custom", hour: 6, minute: 0, days: [1], expr: trimmed || "0 6 * * 1" };
  }
  const [min, hour, dom, month, dow] = parts;
  const hourN = Number(hour);
  const minN = Number(min);
  if (
    dom === "*" &&
    month === "*" &&
    /^\d+$/.test(min) &&
    /^\d+$/.test(hour) &&
    dow === "*"
  ) {
    return {
      kind: "daily",
      hour: hourN,
      minute: minN,
      days: [1],
      expr: trimmed,
    };
  }
  if (
    dom === "*" &&
    month === "*" &&
    /^\d+$/.test(min) &&
    /^\d+$/.test(hour) &&
    /^[\d,]+$/.test(dow)
  ) {
    const days = dow
      .split(",")
      .map((d) => Number(d))
      .filter((d) => d >= 0 && d <= 6) as WeeklyDay[];
    return {
      kind: "weekly",
      hour: hourN,
      minute: minN,
      days: days.length ? days : [1],
      expr: trimmed,
    };
  }
  return {
    kind: "custom",
    hour: Number.isFinite(hourN) ? hourN : 6,
    minute: Number.isFinite(minN) ? minN : 0,
    days: [1],
    expr: trimmed,
  };
}
