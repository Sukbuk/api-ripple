import { Button, Input, Stack, Switch, Typography } from "@adsk/weave-shadcn";
import { appNotify } from "@/lib/notifyApp";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import type { ChangeEvent } from "react";
import { ApiError, api, putJson } from "@/api/client";
import PageHeader from "@/components/PageHeader";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";

export default function SchedulePage() {
  useDocumentTitle("Schedule");
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["schedule"],
    queryFn: () =>
      api<{ mode: string; interval_minutes: number; cron: string; enabled: boolean; next_run_time: string | null }>(
        "/api/schedule",
      ),
  });
  const [preview, setPreview] = useState<string[]>([]);
  const [state, setState] = useState({
    mode: "interval",
    interval_minutes: 10080,
    cron: "0 3 * * 1",
    enabled: false,
  });

  useEffect(() => {
    if (data) {
      setState({
        mode: data.mode,
        interval_minutes: data.interval_minutes,
        cron: data.cron,
        enabled: data.enabled,
      });
    }
  }, [data]);

  const save = async () => {
    try {
      await putJson("/api/schedule", state);
      appNotify({ title: "Saved", description: "Schedule updated." });
      void refetch();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Save failed";
      appNotify({ variant: "error", title: "Could not save schedule", description: msg });
    }
  };

  const loadPreview = async () => {
    try {
      const q =
        state.mode === "cron"
          ? `mode=cron&cron=${encodeURIComponent(state.cron)}`
          : `mode=interval&interval_minutes=${state.interval_minutes}`;
      const res = await api<{ next_runs: string[] }>(`/api/schedule/preview?${q}`);
      setPreview(res.next_runs);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Preview failed";
      appNotify({ variant: "error", title: "Preview failed", description: msg });
    }
  };

  return (
    <>
      <PageHeader title="Schedule" description="Automatic sync interval or cron expression." />
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        <Stack gap="md" className="max-w-md">
          <Stack direction="row" gap="sm" className="items-center">
            <Switch checked={state.enabled} onCheckedChange={(v: boolean) => setState({ ...state, enabled: v })} />
            <Typography>Enabled</Typography>
          </Stack>
          <label>
            Interval (minutes)
            <Input
              type="number"
              value={state.interval_minutes}
              onChange={(e: ChangeEvent<HTMLInputElement>) => setState({ ...state, interval_minutes: Number(e.target.value), mode: "interval" })}
            />
          </label>
          <label>
            Cron
            <Input value={state.cron} onChange={(e: ChangeEvent<HTMLInputElement>) => setState({ ...state, cron: e.target.value, mode: "cron" })} />
          </label>
          <Stack direction="row" gap="sm">
            <Button variant="solid" onClick={() => void save()}>Save</Button>
            <Button variant="outline" onClick={() => void loadPreview()}>Preview</Button>
          </Stack>
          <Typography variant="body">Next run: {data?.next_run_time ?? "—"}</Typography>
          {preview.length > 0 && (
            <Stack gap="xs">
              {preview.map((t) => (
                <Typography key={t} variant="body">{t}</Typography>
              ))}
            </Stack>
          )}
        </Stack>
      </StateBoundary>
    </>
  );
}
