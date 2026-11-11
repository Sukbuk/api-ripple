import { RadioGroup, RadioGroupItem, Stack, Typography } from "@adsk/weave-shadcn";
import {
  type ScheduleChoice,
  type ScheduleDraft,
  scheduleFromDraft,
  validateDraft,
} from "@/features/registry/scheduleModel";
import ScheduleFirePreview from "@/ui/schedule/ScheduleFirePreview";
import SchedulePicker from "@/ui/schedule/SchedulePicker";

const CHOICES: { value: ScheduleChoice; label: string; hint: string }[] = [
  { value: "inherit", label: "Inherit", hint: "Use the domain schedule, or the global one." },
  { value: "off", label: "Off", hint: "Never run on a timer." },
  { value: "interval", label: "Every N minutes", hint: "At least 15 minutes." },
  { value: "cron", label: "Calendar", hint: "Daily, weekly, or custom cron." },
];

type Props = {
  draft: ScheduleDraft;
  onChange: (next: ScheduleDraft) => void;
  /** Where the schedule comes from while it is inherited, for example "domain". */
  inheritedFrom?: string;
};

export default function ScheduleEditor({ draft, onChange, inheritedFrom }: Props) {
  const problem = validateDraft(draft);
  const schedule = scheduleFromDraft(draft);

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
              <Typography variant="label" className="block">
                {c.label}
              </Typography>
              <Typography variant="caption" className="block text-[var(--foreground-muted)]">
                {c.value === "inherit" && inheritedFrom ? `Currently from ${inheritedFrom}.` : c.hint}
              </Typography>
            </span>
          </label>
        ))}
      </RadioGroup>

      {draft.choice === "interval" ? (
        <SchedulePicker
          kind="interval"
          minutes={draft.minutes}
          onChange={(minutes) => onChange({ ...draft, minutes })}
        />
      ) : null}

      {draft.choice === "cron" ? (
        <SchedulePicker
          kind="cron"
          expr={draft.expr}
          tz={draft.tz}
          onChange={({ expr, tz }) => onChange({ ...draft, expr, tz })}
        />
      ) : null}

      <ScheduleFirePreview schedule={schedule} problem={problem} timeZone={draft.tz} />
    </Stack>
  );
}
