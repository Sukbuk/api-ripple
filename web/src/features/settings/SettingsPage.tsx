import { APP_NAME, TAGLINE } from "@/brand";
import {
  BannerDescription,
  BannerTitle,
  Button,
  Input,
  Switch,
  Stack,
  Typography,
} from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import type { ChangeEvent } from "react";
import { ApiError, api, postEmpty, putJson } from "@/api/client";
import DismissibleBanner from "@/components/DismissibleBanner";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import { FormSection, SectionHeader } from "@/components/layout";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useDirtyGuard } from "@/hooks/useDirtyGuard";
import { appNotify } from "@/lib/notifyApp";
import { useJobAction } from "@/jobs/useJobAction";
import AppearanceSettings from "@/theme/AppearanceSettings";
import GlobalScheduleEditor from "@/features/schedule/GlobalScheduleEditor";
import { useFeatures } from "@/hooks/useFeatures";

const SETTINGS_SECTIONS: [string, string][] = [
  ["general", "General"],
  ["vault", "Vault"],
  ["features", "Sync & features"],
  ["schedule", "Schedule"],
  ["appearance", "Appearance"],
  ["editor", "Editor"],
  ["neo4j", "Graph & Neo4j"],
  ["ai", "AI"],
  ["maintenance", "Maintenance"],
  ["about", "About"],
];

export default function SettingsPage() {
  const features = useFeatures();
  useDocumentTitle("Settings");
  const reparseJob = useJobAction("reparse");
  const graphJob = useJobAction("graph_rebuild");
  const neoJob = useJobAction("neo4j_sync");

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["config"],
    queryFn: () => api<{ settings: Record<string, unknown> }>("/api/config"),
  });

  const { data: health } = useQuery({
    queryKey: ["health"],
    queryFn: () => api<Record<string, unknown>>("/api/system/health"),
    refetchInterval: 15000,
  });
  const neoOk = (health?.neo4j as { ok?: boolean } | undefined)?.ok;

  const [form, setForm] = useState({
    max_concurrency: 8,
    requests_per_second: 4,
    sdk_member_limit: 500,
    vault_dir: "",
    neo4j_uri: "",
    neo4j_user: "",
    neo4j_password: "",
    neo4j_password_set: false,
    neo4j_password_locked: false,
    neo4j_database: "",
    feature_graph: true,
    feature_neo4j: false,
    feature_ai: false,
  });
  const [editorPrefs, setEditorPrefs] = useState({ wrap: true, fontSize: 14, autosave: true });
  const [neoTest, setNeoTest] = useState<string | null>(null);
  const [section, setSection] = useState(() => window.location.hash.replace("#", "") || "general");

  const visibleSections = useMemo(() => {
    return SETTINGS_SECTIONS.filter(([id]) => {
      if (id === "ai" && !features.ai) return false;
      if (id === "neo4j" && !features.neo4j) return false;
      return true;
    });
  }, [features.ai, features.neo4j]);

  useEffect(() => {
    if (!visibleSections.some(([id]) => id === section)) {
      const fallback = visibleSections[0]?.[0] ?? "general";
      setSection(fallback);
      window.location.hash = fallback;
    }
  }, [section, visibleSections]);

  const serverBaseline = useMemo(
    () => ({
      max_concurrency: Number(data?.settings?.max_concurrency ?? 8),
      requests_per_second: Number(data?.settings?.requests_per_second ?? 4),
      sdk_member_limit: Number(data?.settings?.sdk_member_limit ?? 500),
      vault_dir: String(data?.settings?.vault_dir ?? ""),
      neo4j_uri: String(data?.settings?.neo4j_uri ?? ""),
      neo4j_user: String(data?.settings?.neo4j_user ?? ""),
      neo4j_password_set: Boolean(data?.settings?.neo4j_password_set ?? false),
      neo4j_password_locked: Boolean(data?.settings?.neo4j_password_locked ?? false),
      neo4j_database: String(data?.settings?.neo4j_database ?? ""),
      feature_graph: Boolean(data?.settings?.feature_graph ?? true),
      feature_neo4j: Boolean(data?.settings?.feature_neo4j ?? false),
      feature_ai: Boolean(data?.settings?.feature_ai ?? false),
    }),
    [data?.settings],
  );
  const dirtyComparable = useMemo(() => {
    const { neo4j_password, ...rest } = form;
    return neo4j_password ? { ...rest, neo4j_password } : rest;
  }, [form]);
  const { dirty, resetToBaseline } = useDirtyGuard(serverBaseline, dirtyComparable);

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
      neo4j_password: "",
      neo4j_password_set: Boolean(s.neo4j_password_set ?? false),
      neo4j_password_locked: Boolean(s.neo4j_password_locked ?? false),
      neo4j_database: String(s.neo4j_database ?? ""),
      feature_graph: Boolean(s.feature_graph ?? true),
      feature_neo4j: Boolean(s.feature_neo4j ?? false),
      feature_ai: Boolean(s.feature_ai ?? false),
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
      const {
        neo4j_password,
        neo4j_password_set: _set,
        neo4j_password_locked: _locked,
        ...payload
      } = form;
      const body: Record<string, unknown> = { ...payload };
      if (neo4j_password) {
        body.neo4j_password = neo4j_password;
      }
      await putJson("/api/config", body);
      setForm((prev) => ({ ...prev, neo4j_password: "" }));
      appNotify({ title: "Saved", description: "Settings updated." });
      await refetch();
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
        <div className="flex min-h-0 flex-1 gap-6">
          <nav className="hidden w-44 shrink-0 flex-col gap-1 md:flex" aria-label="Settings sections">
            {visibleSections.map(([id, label]) => (
              <Button
                key={id}
                variant={section === id ? "solid" : "ghost"}
                size="sm"
                className="justify-start"
                onClick={() => {
                  setSection(id);
                  window.location.hash = id;
                }}
              >
                {label}
              </Button>
            ))}
          </nav>
          <div className="min-w-0 flex-1">
          {section === "general" ? (
            <Stack gap="md" className="pt-2">
              <SectionHeader title="General" description="Sync throughput and SDK limits." />
              <FormSection label="Max concurrency" description="Parallel page fetches during sync.">
                <Input
                  type="number"
                  value={form.max_concurrency}
                  onChange={(e: ChangeEvent<HTMLInputElement>) =>
                    setForm({ ...form, max_concurrency: Number(e.target.value) })
                  }
                />
              </FormSection>
              <FormSection label="Requests per second">
                <Input
                  type="number"
                  value={form.requests_per_second}
                  onChange={(e: ChangeEvent<HTMLInputElement>) =>
                    setForm({ ...form, requests_per_second: Number(e.target.value) })
                  }
                />
              </FormSection>
              <FormSection label="SDK member limit">
                <Input
                  type="number"
                  value={form.sdk_member_limit}
                  onChange={(e: ChangeEvent<HTMLInputElement>) =>
                    setForm({ ...form, sdk_member_limit: Number(e.target.value) })
                  }
                />
              </FormSection>
            </Stack>
          ) : null}
          {section === "vault" ? (
            <Stack gap="md" className="pt-2">
              <SectionHeader title="Vault" description="Obsidian vault directory on disk." />
              <FormSection label="Vault directory">
                <Input
                  value={form.vault_dir}
                  onChange={(e: ChangeEvent<HTMLInputElement>) => setForm({ ...form, vault_dir: e.target.value })}
                />
              </FormSection>
            </Stack>
          ) : null}
          {section === "schedule" ? (
            <Stack gap="md" className="pt-2">
              <SectionHeader
                title="Schedule"
                description="Default automatic sync for sources that inherit the global timer."
              />
              <GlobalScheduleEditor />
            </Stack>
          ) : null}
          {section === "features" ? (
            <Stack gap="md" className="pt-2">
              <SectionHeader title="Sync & features" />
              <FormSection label="Knowledge graph">
                <Switch
                  checked={form.feature_graph}
                  onCheckedChange={(v: boolean) => setForm({ ...form, feature_graph: v })}
                />
              </FormSection>
              <FormSection label="Neo4j + Cypher">
                <Switch
                  checked={form.feature_neo4j}
                  onCheckedChange={(v: boolean) => setForm({ ...form, feature_neo4j: v })}
                  disabled={!form.feature_graph}
                />
              </FormSection>
            </Stack>
          ) : null}
          {section === "appearance" ? <AppearanceSettings /> : null}
          {section === "editor" ? (
            <Stack gap="md" className="pt-2">
              <SectionHeader title="Editor" />
              <FormSection label="Font size (px)">
                <Input
                  type="number"
                  value={editorPrefs.fontSize}
                  onChange={(e: ChangeEvent<HTMLInputElement>) =>
                    setEditorPrefs({ ...editorPrefs, fontSize: Number(e.target.value) })
                  }
                />
              </FormSection>
              <FormSection label="Line wrap">
                <Switch
                  checked={editorPrefs.wrap}
                  onCheckedChange={(v: boolean) => setEditorPrefs({ ...editorPrefs, wrap: v })}
                />
              </FormSection>
              <FormSection label="Autosave">
                <Switch
                  checked={editorPrefs.autosave}
                  onCheckedChange={(v: boolean) => setEditorPrefs({ ...editorPrefs, autosave: v })}
                />
              </FormSection>
              <Button
                variant="outline"
                onClick={() =>
                  void putJson("/api/ui-prefs/editor", { value: editorPrefs }).then(() =>
                    appNotify({ title: "Editor preferences saved" }),
                  )
                }
              >
                Save editor preferences
              </Button>
            </Stack>
          ) : null}
          {section === "ai" ? (
            <Stack gap="md" className="pt-2">
              <SectionHeader
                title="Optional AI (Claude)"
                description="Off by default. Your key stays in the environment — never in settings.yaml."
              />
              <DismissibleBanner
                variant="informational"
                bannerKey="settings-ai-byok"
                notifyTitle="Bring your own key"
                notifyDescription="Set APIRIPPLE_ANTHROPIC_API_KEY in the environment, then enable AI in settings."
              >
                <BannerTitle>Bring your own key</BannerTitle>
                <BannerDescription>
                  Set <code>APIRIPPLE_ANTHROPIC_API_KEY</code> in your shell or service environment,
                  then enable the toggle below. Restart the server after adding the key. Generated
                  text is marked as draft; APIRipple never uses AI to set technical risk labels.
                </BannerDescription>
              </DismissibleBanner>
              <FormSection label="Enable AI features">
                <Switch
                  checked={form.feature_ai}
                  onCheckedChange={(v: boolean) => setForm({ ...form, feature_ai: v })}
                />
              </FormSection>
              <Typography variant="caption" className="text-[var(--foreground-muted)]">
                Draft brief, explain change, and ask-the-vault run only when the key is present and
                this toggle is on.
              </Typography>
            </Stack>
          ) : null}
          {section === "neo4j" ? (
            <Stack gap="md" className="pt-2">
              <SectionHeader title="Graph & Neo4j" />
              {!neoOk ? (
                <DismissibleBanner
                  variant="informational"
                  bannerKey="settings-neo4j-offline"
                  notifyTitle="Neo4j not connected"
                  notifyDescription="Optional — set a password and start Neo4j for Cypher and graph publish."
                >
                  <BannerTitle>Neo4j not connected</BannerTitle>
                  <BannerDescription>
                    Optional — set a password below and start the Neo4j service for Cypher and graph publish.
                  </BannerDescription>
                </DismissibleBanner>
              ) : null}
              <FormSection label="Neo4j URI">
                <Input
                  value={form.neo4j_uri}
                  onChange={(e: ChangeEvent<HTMLInputElement>) => setForm({ ...form, neo4j_uri: e.target.value })}
                />
              </FormSection>
              <FormSection label="User">
                <Input
                  value={form.neo4j_user}
                  onChange={(e: ChangeEvent<HTMLInputElement>) => setForm({ ...form, neo4j_user: e.target.value })}
                />
              </FormSection>
              <FormSection
                label="Password"
                description={
                  form.neo4j_password_locked
                    ? "Locked by the APIRIPPLE_NEO4J_PASSWORD environment variable."
                    : form.neo4j_password_set
                      ? "A password is saved in .env. Leave blank to keep the current value."
                      : "Stored in .env only (not settings.yaml). Used by sync and docker compose."
                }
              >
                <Input
                  type="password"
                  autoComplete="new-password"
                  value={form.neo4j_password}
                  disabled={form.neo4j_password_locked}
                  placeholder={form.neo4j_password_set ? "••••••••" : ""}
                  onChange={(e: ChangeEvent<HTMLInputElement>) =>
                    setForm({ ...form, neo4j_password: e.target.value })
                  }
                />
              </FormSection>
              <FormSection label="Database">
                <Input
                  value={form.neo4j_database}
                  onChange={(e: ChangeEvent<HTMLInputElement>) => setForm({ ...form, neo4j_database: e.target.value })}
                />
              </FormSection>
              <Button variant="outline" onClick={() => void testNeo4j()}>Test connection</Button>
              {neoTest ? <Typography variant="body">{neoTest}</Typography> : null}
            </Stack>
          ) : null}
          {section === "maintenance" ? (
            <Stack gap="md" className="pt-2">
              <SectionHeader title="Maintenance" description="Destructive or long-running operations." />
              <Button variant="outline" onClick={() => void reparseJob.start()} disabled={reparseJob.isStarting}>
                Re-process stored pages
              </Button>
              {features.graph ? (
                <Button variant="outline" onClick={() => void graphJob.start()} disabled={graphJob.isStarting}>
                  Rebuild knowledge graph
                </Button>
              ) : null}
              {features.neo4j ? (
                <Button variant="outline" onClick={() => void neoJob.start()} disabled={neoJob.isStarting}>
                  Publish to Neo4j
                </Button>
              ) : null}
            </Stack>
          ) : null}
          {section === "about" ? (
            <Stack gap="sm" className="pt-2 text-sm text-foreground-muted">
              <SectionHeader title="About" />
              <p>
                {APP_NAME} — {TAGLINE}
              </p>
            </Stack>
          ) : null}
          </div>
        </div>
        {dirty ? (
          <div className="sticky bottom-0 mt-4 flex items-center justify-between gap-3 rounded-md border border-border bg-[var(--surface-100)] p-3">
            <Typography variant="body">You have unsaved changes</Typography>
            <Stack direction="row" gap="sm">
              <Button
                variant="outline"
                onClick={() => {
                  resetToBaseline();
                  setForm({ ...serverBaseline, neo4j_password: "" });
                }}
              >
                Discard
              </Button>
              <Button variant="solid" onClick={() => void save()}>Save</Button>
            </Stack>
          </div>
        ) : null}
      </StateBoundary>
      </PageBlock>
    </PageFrame>
  );
}
