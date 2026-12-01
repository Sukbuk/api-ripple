import { Button, Input, Stack, Switch, Typography } from "@adsk/weave-shadcn";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { ApiError, api, putJson } from "@/api/client";
import { SectionHeader } from "@/components/layout";
import { appNotify } from "@/lib/notifyApp";
import { isTauriShell, pickVaultDirectory } from "@/desktop/tauri";
import { fetchCmsHealth } from "@/features/cms/api";

type Form = {
  feature_cms_push: boolean;
  hydration_repo_path: string;
  cms_repo_path: string;
  node_path: string;
};

function fromApi(s: Record<string, unknown> | undefined): Form {
  return {
    feature_cms_push: Boolean(s?.feature_cms_push ?? false),
    hydration_repo_path: String(s?.hydration_repo_path ?? ""),
    cms_repo_path: String(s?.cms_repo_path ?? ""),
    node_path: String(s?.node_path ?? ""),
  };
}

/**
 * Self-contained CMS-push settings. Kept out of the main settings form because its path fields have
 * their own server-side validator (not the directory-ownership rule the rest of the paths use).
 */
export default function CmsPushSettings() {
  const qc = useQueryClient();
  const { data } = useQuery({
    queryKey: ["config"],
    queryFn: () => api<{ settings: Record<string, unknown> }>("/api/config"),
  });
  const [form, setForm] = useState<Form>(fromApi(undefined));
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (data?.settings) setForm(fromApi(data.settings));
  }, [data]);

  const set = <K extends keyof Form>(key: K, value: Form[K]) =>
    setForm((f) => ({ ...f, [key]: value }));

  const browse = async (key: "hydration_repo_path" | "cms_repo_path") => {
    const picked = await pickVaultDirectory();
    if (picked) set(key, picked);
  };

  const save = async () => {
    setSaving(true);
    try {
      await putJson("/api/config", form);
      appNotify({ variant: "success", title: "Saved", description: "CMS push settings updated." });
      qc.invalidateQueries({ queryKey: ["config"] });
      qc.invalidateQueries({ queryKey: ["features"] });
      qc.invalidateQueries({ queryKey: ["cms"] });
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not save settings";
      appNotify({ variant: "error", title: "Save failed", description: message });
    } finally {
      setSaving(false);
    }
  };

  const test = async () => {
    try {
      const health = await fetchCmsHealth();
      const failed = health.checks.filter((c) => !c.ok);
      if (health.ok) {
        appNotify({ variant: "success", title: "Connection OK", description: "The tool responded." });
      } else {
        appNotify({
          variant: "error",
          title: "Connection problem",
          description: failed.map((c) => `${c.name}: ${c.detail}`).join("; "),
        });
      }
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Health check failed";
      appNotify({ variant: "error", title: "Connection problem", description: message });
    }
  };

  return (
    <Stack gap="md" className="pt-2">
      <SectionHeader
        title="CMS push"
        description="Preview and push machine-sourced data into the aps-platform-solutions CMS."
      />

      <label className="flex items-center justify-between gap-4">
        <span>
          <Typography>Enable the Pipeline page</Typography>
          <Typography variant="caption">Shows the Pipeline destination and its API.</Typography>
        </span>
        <Switch
          checked={form.feature_cms_push}
          onCheckedChange={(v: boolean) => set("feature_cms_push", v)}
        />
      </label>

      <PathField
        label="aps-hydration repo path"
        hint="The checkout containing src/cli.mjs."
        value={form.hydration_repo_path}
        onChange={(v) => set("hydration_repo_path", v)}
        onBrowse={() => void browse("hydration_repo_path")}
      />
      <PathField
        label="CMS repo path"
        hint="The aps-platform-solutions checkout (has content/apis and data/generated)."
        value={form.cms_repo_path}
        onChange={(v) => set("cms_repo_path", v)}
        onBrowse={() => void browse("cms_repo_path")}
      />
      <PathField
        label="Node path (optional)"
        hint="A specific Node 22.5+ binary. Empty uses node on PATH."
        value={form.node_path}
        onChange={(v) => set("node_path", v)}
      />

      <div className="flex gap-2">
        <Button onClick={() => void save()} disabled={saving}>
          {saving ? "Saving…" : "Save"}
        </Button>
        <Button variant="outline" onClick={() => void test()} disabled={!form.feature_cms_push}>
          Test connection
        </Button>
      </div>
    </Stack>
  );
}

function PathField({
  label,
  hint,
  value,
  onChange,
  onBrowse,
}: {
  label: string;
  hint: string;
  value: string;
  onChange: (v: string) => void;
  onBrowse?: () => void;
}) {
  return (
    <Stack gap="xs">
      <Typography>{label}</Typography>
      <div className="flex gap-2">
        <Input value={value} onChange={(e) => onChange(e.target.value)} placeholder="Not set" />
        {onBrowse && isTauriShell() ? (
          <Button variant="outline" onClick={onBrowse}>
            Browse…
          </Button>
        ) : null}
      </div>
      <Typography variant="caption">{hint}</Typography>
    </Stack>
  );
}
