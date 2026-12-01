import { APP_NAME, TAGLINE } from "@/brand";
import {
  BannerDescription,
  BannerTitle,
  Button,
  Input,
  Switch,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Stack,
  Typography,
} from "@adsk/weave-shadcn";
import { useQuery, useQueryClient } from "@tanstack/react-query";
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
import CmsPushSettings from "@/features/cms/CmsPushSettings";
import { useFeatures } from "@/hooks/useFeatures";
import { isTauriShell, pickVaultDirectory } from "@/desktop/tauri";

type SettingsComparable = {
  max_concurrency: number;
  requests_per_second: number;
  sdk_member_limit: number;
  vault_dir: string;
  neo4j_uri: string;
  neo4j_user: string;
  neo4j_password_set: boolean;
  neo4j_password_locked: boolean;
  neo4j_database: string;
  feature_graph: boolean;
  feature_neo4j: boolean;
  feature_ai: boolean;
  feature_experimental: boolean;
  feature_coaching_decks: boolean;
  feature_discovery: boolean;
  ai_provider: string;
  ai_model: string;
  claude_cli_path: string;
  ai_disclosure_acknowledged: boolean;
  ai_cli_visible_on_failure: boolean;
};

function settingsComparableFromApi(s: Record<string, unknown> | undefined): SettingsComparable {
  return {
    max_concurrency: Number(s?.max_concurrency ?? 8),
    requests_per_second: Number(s?.requests_per_second ?? 4),
    sdk_member_limit: Number(s?.sdk_member_limit ?? 500),
    vault_dir: String(s?.vault_dir ?? ""),
    neo4j_uri: String(s?.neo4j_uri ?? ""),
    neo4j_user: String(s?.neo4j_user ?? ""),
    neo4j_password_set: Boolean(s?.neo4j_password_set ?? false),
    neo4j_password_locked: Boolean(s?.neo4j_password_locked ?? false),
    neo4j_database: String(s?.neo4j_database ?? ""),
    feature_graph: Boolean(s?.feature_graph ?? true),
    feature_neo4j: Boolean(s?.feature_neo4j ?? false),
    feature_ai: Boolean(s?.feature_ai ?? false),
    feature_experimental: Boolean(s?.feature_experimental ?? false),
    feature_coaching_decks: Boolean(s?.feature_coaching_decks ?? false),
    feature_discovery: Boolean(s?.feature_discovery ?? false),
    ai_provider: String(s?.ai_provider ?? "off"),
    ai_model: String(s?.ai_model ?? ""),
    claude_cli_path: String(s?.claude_cli_path ?? ""),
    ai_disclosure_acknowledged: Boolean(s?.ai_disclosure_acknowledged ?? false),
    ai_cli_visible_on_failure: Boolean(s?.ai_cli_visible_on_failure ?? false),
  };
}

function settingsFormFromApi(s: Record<string, unknown> | undefined) {
  const base = settingsComparableFromApi(s);
  return { ...base, neo4j_password: "" };
}

function formComparable(form: SettingsComparable & { neo4j_password?: string }): SettingsComparable {
  return settingsComparableFromApi(form as unknown as Record<string, unknown>);
}

const SETTINGS_SECTIONS: [string, string][] = [
  ["general", "General"],
  ["vault", "Vault"],
  ["features", "Sync & features"],
  ["schedule", "Schedule"],
  ["appearance", "Appearance"],
  ["editor", "Editor"],
  ["neo4j", "Graph & Neo4j"],
  ["ai", "AI"],
  ["cms", "CMS push"],
  ["maintenance", "Maintenance"],
  ["about", "About"],
];

export default function SettingsPage() {
  const features = useFeatures();
  const queryClient = useQueryClient();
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
    feature_experimental: false,
    feature_coaching_decks: false,
    feature_discovery: false,
    ai_provider: "off",
    ai_model: "",
    claude_cli_path: "",
    ai_disclosure_acknowledged: false,
    ai_cli_visible_on_failure: false,
  });
  const [agentsSnippet, setAgentsSnippet] = useState<string | null>(null);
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
    () => settingsComparableFromApi(data?.settings),
    [data?.settings],
  );
  const dirtyComparable = useMemo(() => formComparable(form), [form]);
  const { dirty: formDirty, resetToBaseline, markBaseline } = useDirtyGuard(
    serverBaseline,
    dirtyComparable,
  );
  const dirty = formDirty || form.neo4j_password.trim().length > 0;

  useEffect(() => {
    if (!data?.settings) return;
    setForm(settingsFormFromApi(data.settings));
  }, [data]);

  const { data: aiStatus } = useQuery({
    queryKey: ["ai-status"],
    queryFn: () => api<Record<string, unknown>>("/api/ai/status"),
    enabled: section === "ai",
  });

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
      const body: Record<string, unknown> = {};
      (Object.keys(serverBaseline) as (keyof typeof serverBaseline)[]).forEach((key) => {
        const next = payload[key as keyof typeof payload];
        const prev = serverBaseline[key];
        if (next === undefined) return;
        if (typeof prev === "number") {
          if (Number(next) !== prev) body[key] = next;
          return;
        }
        if (typeof prev === "boolean") {
          if (Boolean(next) !== prev) body[key] = next;
          return;
        }
        if (String(next) !== String(prev)) body[key] = next;
      });
      if (neo4j_password) {
        body.neo4j_password = neo4j_password;
      }
      // Restart-only fields are persisted via settings.yaml, not dashboard PUT (SEC-2).
      for (const key of [
        "ui_bind_host",
        "config_dir",
        "data_dir",
        "staging_dir",
        "neo4j_uri",
        "user_agent",
      ]) {
        delete body[key];
      }
      const res = await putJson<{ restart_required?: boolean; restart_fields?: string[] }>(
        "/api/config",
        body,
      );
      setForm((prev) => ({ ...prev, neo4j_password: "" }));
      if (res.restart_required) {
        const fields = (res.restart_fields ?? []).join(", ") || "path settings";
        appNotify({
          title: "Saved — restart required",
          description: `Restart APIRipple for ${fields} to take effect.`,
          duration: 12000,
        });
      } else {
        appNotify({ title: "Saved", description: "Settings updated." });
      }
      const refreshed = await refetch();
      if (refreshed.data?.settings) {
        const snap = settingsComparableFromApi(refreshed.data.settings);
        setForm(settingsFormFromApi(refreshed.data.settings));
        markBaseline(snap);
      }
      await queryClient.invalidateQueries({ queryKey: ["features"] });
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
      <PageBlock grow scroll={false} className="min-h-0">
      <StateBoundary isLoading={isLoading} error={error} onRetry={() => void refetch()}>
        <div className="flex min-h-0 flex-1 flex-col">
        <div className="flex min-h-0 flex-1 gap-6 overflow-y-auto pb-4">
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
              <DismissibleBanner
                variant="informational"
                bannerKey="settings-vault-restart"
                notifyTitle="Vault path"
                notifyDescription="Changing the vault directory requires an app restart before sync and Library use the new folder."
              >
                <BannerTitle>Restart after changing the vault path</BannerTitle>
                <BannerDescription>
                  The running server keeps the previous vault until you quit and reopen APIRipple (or
                  restart <code className="text-xs">apiripple serve</code>).
                </BannerDescription>
              </DismissibleBanner>
              <FormSection label="Vault directory">
                <Stack gap="sm" className="flex-row flex-wrap items-end">
                  <Input
                    className="min-w-[16rem] flex-1"
                    value={form.vault_dir}
                    onChange={(e: ChangeEvent<HTMLInputElement>) => setForm({ ...form, vault_dir: e.target.value })}
                  />
                  {isTauriShell() ? (
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => {
                        void pickVaultDirectory().then((picked) => {
                          if (picked) setForm({ ...form, vault_dir: picked });
                        });
                      }}
                    >
                      Browse…
                    </Button>
                  ) : null}
                </Stack>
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
              <FormSection
                label="Experimental (alpha+)"
                description="Brief builder, customer manifests, and deadlines APIs. Off by default."
              >
                <Switch
                  checked={form.feature_experimental}
                  onCheckedChange={(v: boolean) => setForm({ ...form, feature_experimental: v })}
                />
              </FormSection>
              <FormSection
                label="Coaching decks"
                description="Source-grounded PowerPoint export from synced HTTP docs. Off by default."
              >
                <Switch
                  checked={form.feature_coaching_decks}
                  onCheckedChange={(v: boolean) => setForm({ ...form, feature_coaching_decks: v })}
                />
              </FormSection>
              <FormSection
                label="Page discovery"
                description="Suggest new pages for Web pages sources from links in pages already synced. Each domain also has its own switch. Off by default."
              >
                <Switch
                  aria-label="Page discovery"
                  checked={form.feature_discovery}
                  onCheckedChange={(v: boolean) => setForm({ ...form, feature_discovery: v })}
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
                description="Off by default. Use Claude Code CLI (corporate SSO) or a BYOK Anthropic API key."
              />
              <DismissibleBanner
                variant="informational"
                bannerKey="settings-ai-disclosure"
                notifyTitle="Data disclosure"
                notifyDescription="AI requests may include change metadata, doc excerpts, and customer manifest scope."
              >
                <BannerTitle>What leaves this machine</BannerTitle>
                <BannerDescription>
                  Public APS documentation excerpts, change metadata, and diff excerpts. With a customer
                  selected, the customer name and manifest JSON are included. User-authored vault notes are
                  never sent. Generated text is draft only — APIRipple never uses AI to set technical risk.
                </BannerDescription>
              </DismissibleBanner>
              <FormSection label="Enable AI features">
                <Switch
                  checked={form.feature_ai}
                  onCheckedChange={(v: boolean) => setForm({ ...form, feature_ai: v })}
                />
              </FormSection>
              <FormSection label="Provider">
                <Select
                  value={form.ai_provider}
                  onValueChange={(v: string) => setForm({ ...form, ai_provider: v })}
                >
                  <SelectTrigger className="w-64" aria-label="AI provider">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="off">Off</SelectItem>
                    <SelectItem value="claude_cli">Claude Code CLI (corporate session)</SelectItem>
                    <SelectItem value="anthropic_api">Anthropic API (BYOK)</SelectItem>
                  </SelectContent>
                </Select>
              </FormSection>
              <Typography variant="caption" className="text-[var(--foreground-muted)]">
                CLI: {aiStatus?.cli_available ? `found (${String(aiStatus.cli_version ?? "")})` : "not detected"}
                {aiStatus?.key_set ? " · API key set" : ""}
                {aiStatus?.available ? " · ready" : " · not ready"}
              </Typography>
              <FormSection label="Claude CLI path (optional)">
                <Input
                  value={form.claude_cli_path}
                  onChange={(e: ChangeEvent<HTMLInputElement>) =>
                    setForm({ ...form, claude_cli_path: e.target.value })
                  }
                  placeholder="Leave empty to search PATH"
                />
              </FormSection>
              <FormSection label="Model override (optional)">
                <Input
                  value={form.ai_model}
                  onChange={(e: ChangeEvent<HTMLInputElement>) => setForm({ ...form, ai_model: e.target.value })}
                />
              </FormSection>
              <FormSection label="Acknowledge disclosure">
                <Switch
                  checked={form.ai_disclosure_acknowledged}
                  onCheckedChange={(v: boolean) => setForm({ ...form, ai_disclosure_acknowledged: v })}
                />
              </FormSection>
              <FormSection label="Open terminal hint on CLI failure">
                <Switch
                  checked={form.ai_cli_visible_on_failure}
                  onCheckedChange={(v: boolean) => setForm({ ...form, ai_cli_visible_on_failure: v })}
                />
              </FormSection>
              <Typography variant="caption" className="text-[var(--foreground-muted)]">
                For BYOK: set <code>APIRIPPLE_ANTHROPIC_API_KEY</code> in the environment, choose Anthropic API,
                and restart the server after adding the key.
              </Typography>
              <Stack direction="row" gap="sm" className="flex-wrap">
                <Button
                  variant="outline"
                  type="button"
                  onClick={() =>
                    void api<{ mcp_add?: string }>("/api/ai/agents-setup").then((res) =>
                      setAgentsSnippet(res.mcp_add ?? ""),
                    )
                  }
                >
                  Show Claude Code MCP snippet
                </Button>
              </Stack>
              {agentsSnippet ? (
                <Typography variant="caption" className="font-mono text-xs">
                  {agentsSnippet}
                </Typography>
              ) : null}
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
          {section === "cms" ? <CmsPushSettings /> : null}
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
          <div
            role="region"
            aria-label="Unsaved settings"
            className="shrink-0 flex items-center justify-between gap-3 border-t border-border bg-[var(--surface-100)] px-4 py-3"
          >
            <Typography variant="body">You have unsaved changes</Typography>
            <Stack direction="row" gap="sm">
              <Button
                variant="outline"
                onClick={() => {
                  resetToBaseline();
                  setForm(settingsFormFromApi(data?.settings));
                }}
              >
                Discard
              </Button>
              <Button variant="solid" onClick={() => void save()}>Save</Button>
            </Stack>
          </div>
        ) : null}
        </div>
      </StateBoundary>
      </PageBlock>
    </PageFrame>
  );
}
