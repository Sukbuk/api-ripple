import { Stack, Typography } from "@adsk/weave-shadcn";
import { useEffect, useState } from "react";
import { postJson } from "@/api/client";
import type { ScheduleJson } from "@/features/registry/scheduleModel";

type FireTime = { at_utc: string; at_local: string; utc_offset: string };

type Props = {
  schedule: ScheduleJson | null;
  problem: string | null;
  timeZone?: string;
};

export default function ScheduleFirePreview({ schedule, problem, timeZone = "UTC" }: Props) {
  const [times, setTimes] = useState<FireTime[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!schedule || schedule.mode === "disabled" || problem) {
      setTimes([]);
      setError(problem);
      return;
    }
    let live = true;
    const id = setTimeout(() => {
      postJson<{ fire_times: FireTime[] }>("/api/registry/schedules/preview", {
        schedule,
        count: 5,
      })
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
  }, [schedule, problem]);

  return (
    <div aria-live="polite">
      {error ? (
        <Typography variant="caption" className="text-[var(--status-danger,#d13438)]">
          {error}
        </Typography>
      ) : times.length > 0 ? (
        <Stack gap="xs">
          <Typography variant="label">Next runs</Typography>
          <ul className="m-0 list-none space-y-1 p-0">
            {times.map((t) => (
              <li key={t.at_utc}>
                <Typography variant="caption">
                  {new Date(t.at_local).toLocaleString(undefined, { timeZone: timeZone || "UTC" })}{" "}
                  (UTC{t.utc_offset})
                </Typography>
              </li>
            ))}
          </ul>
        </Stack>
      ) : null}
    </div>
  );
}
