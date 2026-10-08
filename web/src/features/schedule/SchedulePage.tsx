import { Button, Input, Stack, Switch, Typography } from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, putJson } from "@/api/client";

export default function SchedulePage() {
  const { data, refetch } = useQuery({
    queryKey: ["schedule"],
    queryFn: () => api<{ mode: string; interval_minutes: number; cron: string; enabled: boolean; next_run_time: string | null }>("/api/schedule"),
  });
  const [preview, setPreview] = useState<string[]>([]);

  const [state, setState] = useState({
    mode: "interval",
    interval_minutes: 10080,
    cron: "0 3 * * 1",
    enabled: false,
  });

  useEffect(() => {
    if (data) setState({ mode: data.mode, interval_minutes: data.interval_minutes, cron: data.cron, enabled: data.enabled });
  }, [data]);

  const save = async () => {
    await putJson("/api/schedule", state);
    refetch();
  };

  const loadPreview = async () => {
    const q = state.mode === "cron"
      ? `mode=cron&cron=${encodeURIComponent(state.cron)}`
      : `mode=interval&interval_minutes=${state.interval_minutes}`;
    const res = await api<{ next_runs: string[] }>(`/api/schedule/preview?${q}`);
    setPreview(res.next_runs);
  };

  return (
    <Stack gap="md" className="max-w-md">
      <Stack direction="row" gap="sm" className="items-center">
        <Switch checked={state.enabled} onCheckedChange={(v) => setState({ ...state, enabled: v })} />
        <Typography>Enabled</Typography>
      </Stack>
      <label>
        Interval (minutes)
        <Input type="number" value={state.interval_minutes} onChange={(e) => setState({ ...state, interval_minutes: Number(e.target.value), mode: "interval" })} />
      </label>
      <label>
        Cron
        <Input value={state.cron} onChange={(e) => setState({ ...state, cron: e.target.value, mode: "cron" })} />
      </label>
      <Stack direction="row" gap="sm">
        <Button variant="solid" onClick={save}>Save</Button>
        <Button variant="outline" onClick={loadPreview}>Preview</Button>
      </Stack>
      <Typography variant="body">Next run: {data?.next_run_time ?? "—"}</Typography>
      <ul className="text-sm">{preview.map((t) => <li key={t}>{t}</li>)}</ul>
    </Stack>
  );
}
