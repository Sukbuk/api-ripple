import {
  Banner,
  BannerDescription,
  BannerTitle,
  Button,
  FormControl,
  Input,
  Stack,
  Switch,
  ToggleGroup,
  ToggleGroupItem,
  Typography,
} from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState, type ChangeEvent } from "react";
import { useForm } from "react-hook-form";
import { ApiError, api, putJson } from "@/api/client";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { appNotify } from "@/lib/notifyApp";
import { scheduleSchema, type ScheduleForm } from "@/features/schedule/scheduleSchema";

export default function SchedulePage() {
  useDocumentTitle("Schedule");
  const [preview, setPreview] = useState<string[]>([]);
  const [dirty, setDirty] = useState(false);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["schedule"],
    queryFn: () =>
      api<{ mode: string; interval_minutes: number; cron: string; enabled: boolean; next_run_time: string | null }>(
        "/api/schedule",
      ),
  });

  const form = useForm<ScheduleForm>({
    defaultValues: {
      mode: "interval",
      interval_minutes: 10080,
      cron: "0 3 * * 1",
      enabled: false,
    },
  });

  useEffect(() => {
    if (!data) return;
    form.reset({
      mode: data.mode === "cron" ? "cron" : "interval",
      interval_minutes: data.interval_minutes,
      cron: data.cron,
      enabled: data.enabled,
    });
    setDirty(false);
  }, [data, form]);

  const values = form.watch();
  useEffect(() => {
    const sub = form.watch(() => setDirty(true));
    return () => sub.unsubscribe();
  }, [form]);

  const save = async () => {
    const parsed = scheduleSchema.safeParse(values);
    if (!parsed.success) {
      appNotify({
        variant: "error",
        title: "Invalid schedule",
        description: parsed.error.issues[0]?.message ?? "Check fields",
      });
      return;
    }
    try {
      await putJson("/api/schedule", parsed.data);
      appNotify({ title: "Saved", description: "Schedule updated." });
      setDirty(false);
      void refetch();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Save failed";
      appNotify({ variant: "error", title: "Could not save schedule", description: msg });
    }
  };

  const loadPreview = async () => {
    try {
      const q =
        values.mode === "cron"
          ? `mode=cron&cron=${encodeURIComponent(values.cron)}`
          : `mode=interval&interval_minutes=${values.interval_minutes}`;
      const res = await api<{ next_runs: string[] }>(`/api/schedule/preview?${q}`);
      setPreview(res.next_runs);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Preview failed";
      appNotify({ variant: "error", title: "Preview failed", description: msg });
    }
  };

  return (
    <PageFrame
      title="Schedule"
      description="Automatic sync on an interval or cron expression (local timezone)."
      actions={dirty ? (
        <Stack direction="row" gap="sm">
          <Button variant="outline" size="sm" onClick={() => form.reset()}>Discard</Button>
          <Button variant="solid" size="sm" onClick={() => void save()}>Save</Button>
        </Stack>
      ) : null}
    >
      <PageBlock className="w-full max-w-2xl">
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        <Stack gap="md">
          <Stack direction="row" gap="sm" className="items-center">
            <Switch
              checked={values.enabled}
              onCheckedChange={(v: boolean) => form.setValue("enabled", v, { shouldDirty: true })}
            />
            <Typography>Enabled</Typography>
          </Stack>
          <ToggleGroup
            type="single"
            value={values.mode}
            onValueChange={(v: string) => {
              if (v === "interval" || v === "cron") form.setValue("mode", v, { shouldDirty: true });
            }}
          >
            <ToggleGroupItem value="interval">Every N hours</ToggleGroupItem>
            <ToggleGroupItem value="cron">Cron</ToggleGroupItem>
          </ToggleGroup>
          {values.mode === "interval" ? (
            <FormControl label="Interval (minutes)">
              <Input
                type="number"
                value={values.interval_minutes}
                onChange={(e: ChangeEvent<HTMLInputElement>) =>
                  form.setValue("interval_minutes", Number(e.target.value), { shouldDirty: true })
                }
              />
            </FormControl>
          ) : (
            <FormControl label="Cron expression" helperText="Five-field cron in local timezone">
              <Input
                value={values.cron}
                onChange={(e: ChangeEvent<HTMLInputElement>) => form.setValue("cron", e.target.value, { shouldDirty: true })}
              />
            </FormControl>
          )}
          <Stack direction="row" gap="sm">
            <Button variant="solid" onClick={() => void save()} disabled={!dirty}>Save</Button>
            <Button variant="outline" onClick={() => void loadPreview()}>Preview next runs</Button>
          </Stack>
          <Typography variant="body">Next scheduled: {data?.next_run_time ?? "—"}</Typography>
          {preview.length > 0 ? (
            <Banner variant="informational">
              <BannerTitle>Upcoming runs</BannerTitle>
              <BannerDescription>
                <ul className="mt-1 list-disc pl-4">
                  {preview.map((t) => (
                    <li key={t}>{t}</li>
                  ))}
                </ul>
              </BannerDescription>
            </Banner>
          ) : null}
        </Stack>
      </StateBoundary>
      </PageBlock>
    </PageFrame>
  );
}
