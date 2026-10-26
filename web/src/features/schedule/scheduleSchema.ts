import { z } from "zod";

export const scheduleSchema = z.object({
  mode: z.enum(["interval", "cron"]),
  interval_minutes: z.number().int().min(15).max(525600),
  cron: z.string().min(1).max(120),
  enabled: z.boolean(),
});

export type ScheduleForm = z.infer<typeof scheduleSchema>;
