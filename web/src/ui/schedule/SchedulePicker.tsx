import {
  Checkbox,
  FormControl,
  Input,
  NumericInput,
  Stack,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  ToggleGroup,
  ToggleGroupItem,
  Typography,
} from "@adsk/weave-shadcn";
import { useMemo, useState, type ChangeEvent } from "react";
import {
  INTERVAL_QUICK_MINUTES,
  WEEKDAY_OPTIONS,
  buildDailyCron,
  buildWeeklyCron,
  defaultTimeZone,
  formatTimeField,
  parseCronPreset,
  parseTimeField,
  type CronPresetKind,
  type WeeklyDay,
} from "@/ui/schedule/cronPresets";

export type SchedulePickerCronProps = {
  kind: "cron";
  expr: string;
  tz: string;
  onChange: (next: { expr: string; tz: string }) => void;
};

export type SchedulePickerIntervalProps = {
  kind: "interval";
  minutes: number;
  onChange: (minutes: number) => void;
};

type Props = SchedulePickerCronProps | SchedulePickerIntervalProps;

function CronFields({ expr, tz, onChange }: Omit<SchedulePickerCronProps, "kind">) {
  const parsed = useMemo(() => parseCronPreset(expr), [expr]);
  const [tab, setTab] = useState<CronPresetKind>(parsed.kind);

  const timeValue = formatTimeField(parsed.hour, parsed.minute);
  const zone = tz.trim() || defaultTimeZone();

  const apply = (kind: CronPresetKind, hour: number, minute: number, days: WeeklyDay[], customExpr?: string) => {
    const nextExpr =
      kind === "custom"
        ? (customExpr ?? expr).trim()
        : kind === "daily"
          ? buildDailyCron(hour, minute)
          : buildWeeklyCron(hour, minute, days);
    onChange({ expr: nextExpr, tz: zone });
    setTab(kind);
  };

  const toggleDay = (day: WeeklyDay, checked: boolean) => {
    const set = new Set(parsed.days);
    if (checked) set.add(day);
    else set.delete(day);
    const next = [...set] as WeeklyDay[];
    apply("weekly", parsed.hour, parsed.minute, next.length ? next : [day]);
  };

  return (
    <Stack gap="md">
      <Tabs value={tab} onValueChange={(v) => setTab(v as CronPresetKind)}>
        <TabsList aria-label="Schedule pattern">
          <TabsTrigger value="weekly">Weekly</TabsTrigger>
          <TabsTrigger value="daily">Daily</TabsTrigger>
          <TabsTrigger value="custom">Cron</TabsTrigger>
        </TabsList>
        <TabsContent value="weekly" className="mt-3">
          <Stack gap="sm">
            <FormControl label="Time of day">
              <Input
                type="time"
                aria-label="Weekly run time"
                value={timeValue}
                onChange={(e: ChangeEvent<HTMLInputElement>) => {
                  const t = parseTimeField(e.target.value);
                  if (!t) return;
                  apply("weekly", t.hour, t.minute, parsed.days);
                }}
              />
            </FormControl>
            <fieldset className="m-0 border-0 p-0">
              <legend className="mb-2 text-sm font-medium">Days</legend>
              <div className="flex flex-wrap gap-3">
                {WEEKDAY_OPTIONS.map((d) => (
                  <label key={d.value} className="flex items-center gap-2 text-sm">
                    <Checkbox
                      checked={parsed.days.includes(d.value)}
                      onCheckedChange={(v: boolean) => toggleDay(d.value, Boolean(v))}
                      aria-label={d.label}
                    />
                    {d.label}
                  </label>
                ))}
              </div>
            </fieldset>
          </Stack>
        </TabsContent>
        <TabsContent value="daily" className="mt-3">
          <FormControl label="Time of day">
            <Input
              type="time"
              aria-label="Daily run time"
              value={timeValue}
              onChange={(e: ChangeEvent<HTMLInputElement>) => {
                const t = parseTimeField(e.target.value);
                if (!t) return;
                apply("daily", t.hour, t.minute, parsed.days);
              }}
            />
          </FormControl>
        </TabsContent>
        <TabsContent value="custom" className="mt-3">
          <Stack gap="sm">
            <FormControl label="Cron expression" helperText="Five fields: minute hour day month weekday">
              <Input
                aria-label="Cron expression"
                value={expr}
                onChange={(e: ChangeEvent<HTMLInputElement>) =>
                  onChange({ expr: e.target.value, tz: zone })
                }
              />
            </FormControl>
          </Stack>
        </TabsContent>
      </Tabs>

      <FormControl label="Time zone (IANA)" helperText="Runs are interpreted in this zone">
        <Input
          aria-label="Time zone (IANA)"
          value={zone}
          onChange={(e: ChangeEvent<HTMLInputElement>) => onChange({ expr, tz: e.target.value })}
        />
      </FormControl>

      <Typography variant="caption" className="text-[var(--foreground-muted)]">
        Expression: <code className="text-xs">{expr.trim() || "—"}</code>
      </Typography>
    </Stack>
  );
}

function IntervalFields({ minutes, onChange }: Omit<SchedulePickerIntervalProps, "kind">) {
  const quick = INTERVAL_QUICK_MINUTES.find((q) => q.minutes === minutes);
  return (
    <Stack gap="md">
      <FormControl label="Run every">
        <ToggleGroup
          type="single"
          value={quick ? String(quick.minutes) : "custom"}
          onValueChange={(v: string) => {
            if (!v || v === "custom") return;
            onChange(Number(v));
          }}
          className="flex flex-wrap justify-start gap-2"
        >
          {INTERVAL_QUICK_MINUTES.map((q) => (
            <ToggleGroupItem key={q.minutes} value={String(q.minutes)} aria-label={q.label}>
              {q.label}
            </ToggleGroupItem>
          ))}
          <ToggleGroupItem value="custom" aria-label="Custom interval">
            Custom
          </ToggleGroupItem>
        </ToggleGroup>
      </FormControl>
      <FormControl label="Minutes between runs" helperText="At least 15 minutes">
        <NumericInput
          aria-label="Minutes between runs"
          min={15}
          value={minutes}
          onChange={(v) => onChange(Math.max(15, Math.round(v)))}
        />
      </FormControl>
    </Stack>
  );
}

/** Date/time-friendly scheduling UI; maps to cron or interval minutes. */
export default function SchedulePicker(props: Props) {
  if (props.kind === "interval") {
    return <IntervalFields minutes={props.minutes} onChange={props.onChange} />;
  }
  return <CronFields expr={props.expr} tz={props.tz} onChange={props.onChange} />;
}
