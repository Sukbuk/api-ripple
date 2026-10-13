import { Button, FormControl, Input, Stack } from "@adsk/weave-shadcn";
import { appNotify } from "@/lib/notifyApp";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import type { ChangeEvent } from "react";
import { ApiError, api, putJson } from "@/api/client";
import PageHeader from "@/components/PageHeader";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";

export default function SettingsPage() {
  useDocumentTitle("Settings");
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["config"],
    queryFn: () => api<{ settings: Record<string, unknown> }>("/api/config"),
  });
  const [form, setForm] = useState({
    max_concurrency: 8,
    requests_per_second: 4,
    sdk_member_limit: 500,
    neo4j_uri: "",
  });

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
    try {
      await putJson("/api/config", form);
      appNotify({ title: "Saved", description: "Settings updated." });
      void refetch();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Save failed";
      appNotify({ variant: "error", title: "Could not save settings", description: msg });
    }
  };

  return (
    <>
      <PageHeader title="Settings" description="Pipeline, Neo4j, and export options." />
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        <Stack gap="md" className="max-w-lg">
          <FormControl label="Max concurrency">
            <Input
              type="number"
              value={form.max_concurrency}
              onChange={(e: ChangeEvent<HTMLInputElement>) => setForm({ ...form, max_concurrency: Number(e.target.value) })}
            />
          </FormControl>
          <FormControl label="Requests per second">
            <Input
              type="number"
              value={form.requests_per_second}
              onChange={(e: ChangeEvent<HTMLInputElement>) => setForm({ ...form, requests_per_second: Number(e.target.value) })}
            />
          </FormControl>
          <FormControl label="SDK member limit">
            <Input
              type="number"
              value={form.sdk_member_limit}
              onChange={(e: ChangeEvent<HTMLInputElement>) => setForm({ ...form, sdk_member_limit: Number(e.target.value) })}
            />
          </FormControl>
          <FormControl label="Neo4j URI">
            <Input value={form.neo4j_uri} onChange={(e: ChangeEvent<HTMLInputElement>) => setForm({ ...form, neo4j_uri: e.target.value })} />
          </FormControl>
          <Button variant="solid" onClick={() => void save()}>Save settings</Button>
          <Stack direction="row" gap="sm" className="flex-wrap">
            {["graphml", "jsonld", "turtle", "cypher"].map((fmt) => (
              <Button key={fmt} variant="outline" size="sm" asChild>
                <a href={`/api/export/${fmt}`}>Export {fmt}</a>
              </Button>
            ))}
          </Stack>
        </Stack>
      </StateBoundary>
    </>
  );
}
