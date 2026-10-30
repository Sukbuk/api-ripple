import { Button, FormControl, Input, Stack, Textarea, Typography } from "@adsk/weave-shadcn";
import { useQueryClient } from "@tanstack/react-query";
import { useState, type ChangeEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ApiError, postJson } from "@/api/client";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import ScheduleEditor from "@/features/registry/ScheduleEditor";
import {
  type ScheduleDraft,
  draftFromSchedule,
  scheduleFromDraft,
  validateDraft,
} from "@/features/registry/scheduleModel";
import { isSlug, slugify } from "@/features/registry/wizardModel";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useBreadcrumbs } from "@/layout/breadcrumbs";
import { appNotify } from "@/lib/notifyApp";

type ImportReport = {
  domains_created: string[];
  sources_created: string[];
  targets_created: number;
  skipped_existing: string[];
  needs_host_consent: string[];
  errors: string[];
};

function ReportView({ report, applied }: { report: ImportReport; applied: boolean }) {
  return (
    <Stack gap="xs" aria-live="polite">
      <Typography variant="label">{applied ? "Imported" : "Dry run: nothing has been saved"}</Typography>
      <Typography variant="body">
        {report.domains_created.length} domain(s), {report.sources_created.length} source(s),{" "}
        {report.targets_created} target(s) {applied ? "created" : "would be created"};{" "}
        {report.skipped_existing.length} already exist and are left as they are.
      </Typography>
      {report.needs_host_consent.length > 0 ? (
        <Typography variant="body">
          Needs your consent before it can read: {report.needs_host_consent.join("; ")}. Sources are
          created disabled and hosts are never added by an import.
        </Typography>
      ) : null}
      {report.errors.length > 0 ? (
        <ul className="list-disc pl-5 text-[var(--status-danger,#d13438)]">
          {report.errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      ) : null}
    </Stack>
  );
}

export default function AddDomainPage() {
  useDocumentTitle("Add domain");
  useBreadcrumbs([{ label: "Domains", to: "/domains" }, { label: "Add domain" }]);
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [id, setId] = useState("");
  const [idTouched, setIdTouched] = useState(false);
  const [folder, setFolder] = useState("");
  const [folderTouched, setFolderTouched] = useState(false);
  const [description, setDescription] = useState("");
  const [tags, setTags] = useState("");
  const [schedule, setSchedule] = useState<ScheduleDraft>(draftFromSchedule(null));
  const [saving, setSaving] = useState(false);

  const [yamlText, setYamlText] = useState("");
  const [report, setReport] = useState<{ value: ImportReport; applied: boolean } | null>(null);

  const problem = !name.trim()
    ? "Give the domain a name."
    : !isSlug(id)
      ? "The ID may use lowercase letters, digits, dot, dash and underscore."
      : !folder.trim()
        ? "Choose a vault folder."
        : validateDraft(schedule);

  const create = async () => {
    setSaving(true);
    try {
      await postJson("/api/registry/domains", {
        id,
        display_name: name.trim(),
        vault_folder: folder.trim(),
        description: description.trim(),
        tags: tags
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
        schedule: scheduleFromDraft(schedule),
      });
      void qc.invalidateQueries({ queryKey: ["domains"] });
      appNotify({ title: "Domain created", description: "Add a source to start reading documents." });
      navigate(`/d/${id}`);
    } catch (err) {
      appNotify({
        variant: "error",
        title: "Could not create the domain",
        description: err instanceof ApiError ? err.message : "",
      });
    } finally {
      setSaving(false);
    }
  };

  const runImport = async (apply: boolean) => {
    try {
      const value = await postJson<ImportReport>(
        `/api/registry/config/import?dry_run=${apply ? "false" : "true"}`,
        { text: yamlText },
      );
      setReport({ value, applied: apply });
      if (apply) void qc.invalidateQueries({ queryKey: ["domains"] });
    } catch (err) {
      appNotify({
        variant: "error",
        title: "Import failed",
        description: err instanceof ApiError ? err.message : "",
      });
    }
  };

  return (
    <PageFrame
      title="Add domain"
      description="A domain groups sources that share a vault folder, a schedule and limits."
    >
      <PageBlock title="New domain">
        <Stack gap="md" className="max-w-xl">
          <FormControl label="Name">
            <Input
              aria-label="Name"
              value={name}
              onChange={(e: ChangeEvent<HTMLInputElement>) => {
                setName(e.target.value);
                if (!idTouched) setId(slugify(e.target.value));
                if (!folderTouched) setFolder(e.target.value);
              }}
            />
          </FormControl>
          <FormControl label="ID (cannot be changed later)">
            <Input
              aria-label="ID"
              value={id}
              onChange={(e: ChangeEvent<HTMLInputElement>) => {
                setIdTouched(true);
                setId(e.target.value);
              }}
            />
          </FormControl>
          <FormControl label="Vault folder (cannot be changed later)">
            <Input
              aria-label="Vault folder"
              value={folder}
              onChange={(e: ChangeEvent<HTMLInputElement>) => {
                setFolderTouched(true);
                setFolder(e.target.value);
              }}
            />
          </FormControl>
          <FormControl label="Description">
            <Input
              aria-label="Description"
              value={description}
              onChange={(e: ChangeEvent<HTMLInputElement>) => setDescription(e.target.value)}
            />
          </FormControl>
          <FormControl label="Tags (comma separated)">
            <Input
              aria-label="Tags"
              value={tags}
              onChange={(e: ChangeEvent<HTMLInputElement>) => setTags(e.target.value)}
            />
          </FormControl>
          <Typography variant="label">Default schedule for its sources</Typography>
          <ScheduleEditor draft={schedule} onChange={setSchedule} inheritedFrom="the global schedule" />
          {problem ? (
            <Typography variant="caption" className="text-[var(--foreground-muted)]">
              {problem}
            </Typography>
          ) : null}
          <Stack direction="row" gap="sm">
            <Button variant="outline" asChild>
              <Link to="/domains">Cancel</Link>
            </Button>
            <Button variant="solid" disabled={problem !== null || saving} onClick={() => void create()}>
              Create domain
            </Button>
          </Stack>
        </Stack>
      </PageBlock>

      <PageBlock title="Import from YAML">
        <Stack gap="sm" className="max-w-xl">
          <Typography variant="body" className="text-[var(--foreground-muted)]">
            Paste a file made by <code>apiripple config export</code>. Importing only adds what is
            missing, creates sources disabled and never allows a host.
          </Typography>
          <Textarea
            aria-label="Registry YAML"
            rows={8}
            value={yamlText}
            onChange={(e: ChangeEvent<HTMLTextAreaElement>) => {
              setYamlText(e.target.value);
              setReport(null);
            }}
          />
          <Stack direction="row" gap="sm">
            <Button variant="outline" disabled={!yamlText.trim()} onClick={() => void runImport(false)}>
              Check (dry run)
            </Button>
            <Button
              variant="solid"
              disabled={!report || report.applied || report.value.errors.length > 0}
              onClick={() => void runImport(true)}
            >
              Import
            </Button>
          </Stack>
          {report ? <ReportView report={report.value} applied={report.applied} /> : null}
        </Stack>
      </PageBlock>
    </PageFrame>
  );
}
