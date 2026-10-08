import { Button, FormControl, Input, Stack, Typography } from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, putJson } from "@/api/client";

export default function SettingsPage() {
  const { data, refetch } = useQuery({
    queryKey: ["config"],
    queryFn: () => api<{ settings: Record<string, unknown> }>("/api/config"),
  });
  const [form, setForm] = useState({ max_concurrency: 8, requests_per_second: 4, sdk_member_limit: 500, neo4j_uri: "" });

  useEffect(() => {
    const s = data?.settings;
    if (!s) return;
    setForm({
      max_concurrency: Number(s.max_concurrency ?? 8),
      requests_per_second: Number(s.requests_per_second ?? 4),
      sdk_member_limit: Number(s.sdk_member_limit ?? 500),
      neo4j_uri: String(s.neo4j_uri ?? ""),
    });
  }, [data]);

  const save = async () => {
    await putJson("/api/config", form);
    refetch();
  };

  return (
    <Stack gap="md" className="max-w-lg">
      <Typography variant="heading">Pipeline settings</Typography>
      <FormControl label="Max concurrency">
        <Input type="number" value={form.max_concurrency} onChange={(e) => setForm({ ...form, max_concurrency: Number(e.target.value) })} />
      </FormControl>
      <FormControl label="Requests per second">
        <Input type="number" value={form.requests_per_second} onChange={(e) => setForm({ ...form, requests_per_second: Number(e.target.value) })} />
      </FormControl>
      <FormControl label="SDK member limit">
        <Input type="number" value={form.sdk_member_limit} onChange={(e) => setForm({ ...form, sdk_member_limit: Number(e.target.value) })} />
      </FormControl>
      <FormControl label="Neo4j URI">
        <Input value={form.neo4j_uri} onChange={(e) => setForm({ ...form, neo4j_uri: e.target.value })} />
      </FormControl>
      <Button variant="solid" onClick={save}>Save settings</Button>
      <Stack direction="row" gap="sm">
        {["graphml", "jsonld", "turtle", "cypher"].map((fmt) => (
          <Button key={fmt} variant="outline" size="sm" asChild>
            <a href={`/api/export/${fmt}`} download>Export {fmt}</a>
          </Button>
        ))}
      </Stack>
    </Stack>
  );
}
