import {
  Button,
  FormControl,
  Input,
  Switch,
  Stack,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  Typography,
} from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import type { ChangeEvent } from "react";
import { ApiError, api, postEmpty, putJson } from "@/api/client";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { appNotify } from "@/lib/notifyApp";
import { useJobAction } from "@/jobs/useJobAction";
import AppearanceSettings from "@/theme/AppearanceSettings";

export default function SettingsPage() {
  useDocumentTitle("Settings");
  const reparseJob = useJobAction("reparse");
  const graphJob = useJobAction("graph_rebuild");
  const neoJob = useJobAction("neo4j_sync");

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["config"],
    queryFn: () => api<{ settings: Record<string, unknown> }>("/api/config"),
  });

  const [form, setForm] = useState({
    max_concurrency: 8,
    requests_per_second: 4,
    sdk_member_limit: 500,
    vault_dir: "",
    neo4j_uri: "",
    neo4j_user: "",
    neo4j_database: "",
    feature_graph: true,
    feature_neo4j: false,
  });
  const [editorPrefs, setEditorPrefs] = useState({ wrap: true, fontSize: 14, autosave: true });
  const [neoTest, setNeoTest] = useState<string | null>(null);

  useEffect(() => {
    const s = data?.settings;
    if (!s) return;
    setForm({
      max_concurrency: Number(s.max_concurrency ?? 8),
      requests_per_second: Number(s.requests_per_second ?? 4),
      sdk_member_limit: Number(s.sdk_member_limit ?? 500),
      vault_dir: String(s.vault_dir ?? ""),
      neo4j_uri: String(s.neo4j_uri ?? ""),
      neo4j_user: String(s.neo4j_user ?? ""),
      neo4j_database: String(s.neo4j_database ?? ""),
      feature_graph: Boolean(s.feature_graph ?? true),
      feature_neo4j: Boolean(s.feature_neo4j ?? false),
    });
  }, [data]);

  useEffect(() => {
    void api<{ value?: Record<string, unknown> }>("/api/ui-prefs/editor")
      .then((res) => {
        const v = res.value ?? {};
        setEditorPrefs({
          wrap: Boolean(v.wrap ?? true),
          fontSize: Number(v.fontSize ?? 14),
          autosave: Boolean(v.autosave ?? true),
        });
      })
      .catch(() => undefined);
  }, []);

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

  const testNeo4j = async () => {
    setNeoTest(null);
    try {
      const res = await postEmpty<{ ok?: boolean; error?: string }>("/api/config/neo4j/test");
      setNeoTest(res.ok ? "Connected" : `Offline: ${String(res.error ?? "unknown")}`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Test failed";
      setNeoTest(msg);
    }
  };

  return (
    <PageFrame title="Settings" description="Paths, performance, Neo4j, and maintenance tasks.">
      <PageBlock grow>
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        <Tabs defaultValue="general" className="flex h-full min-h-0 w-full flex-col">
          <TabsList>
            <TabsTrigger value="general">General</TabsTrigger>
            <TabsTrigger value="vault">Vault</TabsTrigger>
            <TabsTrigger value="features">Features</TabsTrigger>
            <TabsTrigger value="appearance">Appearance</TabsTrigger>
            <TabsTrigger value="editor">Editor</TabsTrigger>
            <TabsTrigger value="neo4j">Neo4j</TabsTrigger>
            <TabsTrigger value="maintenance">Maintenance</TabsTrigger>
            <TabsTrigger value="about">About</TabsTrigger>
          </TabsList>
          <TabsContent value="general">
            <Stack gap="md" className="pt-4">
              <FormControl label="Max concurrency">
                <Input
                  type="number"
                  value={form.max_concurrency}
                  onChange={(e: ChangeEvent<HTMLInputElement>) =>
                    setForm({ ...form, max_concurrency: Number(e.target.value) })
                  }
                />
              </FormControl>
              <FormControl label="Requests per second">
                <Input
                  type="number"
                  value={form.requests_per_second}
                  onChange={(e: ChangeEvent<HTMLInputElement>) =>
                    setForm({ ...form, requests_per_second: Number(e.target.value) })
                  }
                />
              </FormControl>
              <FormControl label="SDK member limit">
                <Input
                  type="number"
                  value={form.sdk_member_limit}
                  onChange={(e: ChangeEvent<HTMLInputElement>) =>
                    setForm({ ...form, sdk_member_limit: Number(e.target.value) })
                  }
                />
              </FormControl>
              <Button variant="solid" onClick={() => void save()}>Save</Button>
            </Stack>
          </TabsContent>
          <TabsContent value="vault">
            <Stack gap="md" className="pt-4">
              <FormControl label="Vault directory" helperText="Obsidian vault path (must be tool-owned or empty).">
                <Input
                  value={form.vault_dir}
                  onChange={(e: ChangeEvent<HTMLInputElement>) => setForm({ ...form, vault_dir: e.target.value })}
                />
              </FormControl>
              <Button variant="solid" onClick={() => void save()}>Save</Button>
            </Stack>
          </TabsContent>
          <TabsContent value="features">
            <Stack gap="md" className="pt-4">
              <FormControl label="Knowledge graph (SQLite projection)" helperText="Explore → Graph, Ontology, exports">
                <Switch
                  checked={form.feature_graph}
                  onCheckedChange={(v: boolean) => setForm({ ...form, feature_graph: v })}
                />
              </FormControl>
              <FormControl label="Neo4j + Cypher console" helperText="Requires Neo4j service and password">
                <Switch
                  checked={form.feature_neo4j}
                  onCheckedChange={(v: boolean) => setForm({ ...form, feature_neo4j: v })}
                  disabled={!form.feature_graph}
                />
              </FormControl>
              <Typography variant="body" className="text-sm text-[var(--foreground-muted)]">
                Restart the dashboard after changing feature flags. Links view stays available without the graph plugin.
              </Typography>
              <Button variant="solid" onClick={() => void save()}>Save</Button>
            </Stack>
          </TabsContent>
          <TabsContent value="appearance">
            <AppearanceSettings />
          </TabsContent>
          <TabsContent value="editor">
            <Stack gap="md" className="pt-4">
              <FormControl label="Font size (px)">
                <Input
                  type="number"
                  value={editorPrefs.fontSize}
                  onChange={(e: ChangeEvent<HTMLInputElement>) =>
                    setEditorPrefs({ ...editorPrefs, fontSize: Number(e.target.value) })
                  }
                />
              </FormControl>
              <Button
                variant="solid"
                onClick={() =>
                  void putJson("/api/ui-prefs/editor", { value: editorPrefs }).then(() =>
                    appNotify({ title: "Editor preferences saved" }),
                  )
                }
              >
                Save editor prefs
              </Button>
            </Stack>
          </TabsContent>
          <TabsContent value="neo4j">
            <Stack gap="md" className="pt-4">
              <FormControl label="Neo4j URI">
                <Input
                  value={form.neo4j_uri}
                  onChange={(e: ChangeEvent<HTMLInputElement>) => setForm({ ...form, neo4j_uri: e.target.value })}
                />
              </FormControl>
              <FormControl label="User">
                <Input
                  value={form.neo4j_user}
                  onChange={(e: ChangeEvent<HTMLInputElement>) => setForm({ ...form, neo4j_user: e.target.value })}
                />
              </FormControl>
              <FormControl label="Database">
                <Input
                  value={form.neo4j_database}
                  onChange={(e: ChangeEvent<HTMLInputElement>) => setForm({ ...form, neo4j_database: e.target.value })}
                />
              </FormControl>
              <Typography variant="body" className="text-sm text-[var(--foreground-muted)]">
                Password is set via environment (`TAS_NEO4J_PASSWORD`), not stored in the UI.
              </Typography>
              <Stack direction="row" gap="sm">
                <Button variant="solid" onClick={() => void save()}>Save</Button>
                <Button variant="outline" onClick={() => void testNeo4j()}>Test connection</Button>
              </Stack>
              {neoTest ? <Typography variant="body">{neoTest}</Typography> : null}
            </Stack>
          </TabsContent>
          <TabsContent value="maintenance">
            <Stack gap="md" className="pt-4">
              <Typography variant="body" className="text-[var(--foreground-muted)]">
                Long tasks run in the job queue — track them in the job tray.
              </Typography>
              <Button variant="outline" onClick={() => void reparseJob.start()} disabled={reparseJob.isStarting}>
                Re-process stored pages
              </Button>
              <Button variant="outline" onClick={() => void graphJob.start()} disabled={graphJob.isStarting}>
                Rebuild knowledge graph
              </Button>
              <Button variant="outline" onClick={() => void neoJob.start()} disabled={neoJob.isStarting}>
                Publish to Neo4j
              </Button>
              <Stack direction="row" gap="sm" className="flex-wrap">
                {["graphml", "jsonld", "turtle", "cypher"].map((fmt) => (
                  <Button key={fmt} variant="outline" size="sm" asChild>
                    <a href={`/api/export/${fmt}`}>Export {fmt}</a>
                  </Button>
                ))}
              </Stack>
            </Stack>
          </TabsContent>
          <TabsContent value="about">
            <Stack gap="sm" className="pt-4 text-sm text-[var(--foreground-muted)]">
              <p>TAS Sync — weekly APS documentation sync, Markdown vault, and knowledge graph.</p>
              <p>See repository README and `docs/plan/` for architecture and operations.</p>
            </Stack>
          </TabsContent>
        </Tabs>
      </StateBoundary>
      </PageBlock>
    </PageFrame>
  );
}
