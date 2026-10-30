import {
  Button,
  Checkbox,
  FormControl,
  Input,
  Stack,
  Switch,
  Textarea,
  Typography,
} from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ApiError, api, patchJson, postJson } from "@/api/client";
import type { AdapterInfo, DomainRecord } from "@/api/generated/models";
import PageFrame, { PageBlock } from "@/components/PageFrame";
import ScheduleEditor from "@/features/registry/ScheduleEditor";
import {
  type ScheduleDraft,
  draftFromSchedule,
  scheduleFromDraft,
  validateDraft,
} from "@/features/registry/scheduleModel";
import {
  EMPTY_DRAFT,
  type Preview,
  STEPS,
  type SourceDraft,
  adapterConfigFor,
  hostsFor,
  previewKey,
  slugify,
  stepProblem,
  targetsFor,
} from "@/features/registry/wizardModel";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useBreadcrumbs } from "@/layout/breadcrumbs";
import { appNotify } from "@/lib/notifyApp";

export default function AddSourcePage() {
  const { domainId = "" } = useParams();
  const navigate = useNavigate();
  useDocumentTitle("Add source");
  const [step, setStep] = useState(0);
  const [draft, setDraft] = useState<SourceDraft>(EMPTY_DRAFT);
  const [idTouched, setIdTouched] = useState(false);
  const [preview, setPreview] = useState<{ key: string; value: Preview } | null>(null);
  const [checking, setChecking] = useState(false);
  const [schedule, setSchedule] = useState<ScheduleDraft>(draftFromSchedule(null));
  const [enableNow, setEnableNow] = useState(false);
  const [creating, setCreating] = useState(false);
  const headingRef = useRef<HTMLHeadingElement>(null);

  const domain = useQuery({
    queryKey: ["domain", domainId],
    queryFn: () => api<DomainRecord>(`/api/registry/domains/${domainId}`),
  });
  const adapters = useQuery({
    queryKey: ["adapters"],
    queryFn: () => api<AdapterInfo[]>("/api/registry/adapters"),
  });
  useBreadcrumbs([
    { label: "Domains", to: "/domains" },
    { label: domain.data?.display_name ?? domainId, to: `/d/${domainId}` },
    { label: "Add source" },
  ]);
  useEffect(() => headingRef.current?.focus(), [step]);

  const current = preview && preview.key === previewKey(draft) ? preview.value : null;
  const stepName = STEPS[step];
  const problem = stepProblem(stepName, draft, current);
  const hosts = hostsFor(draft);

  const patch = (changes: Partial<SourceDraft>) => setDraft((d) => ({ ...d, ...changes }));

  const runCheck = async () => {
    setChecking(true);
    try {
      const value = await postJson<Preview>("/api/registry/sources/preview", {
        adapter: draft.adapter,
        adapter_config: adapterConfigFor(draft),
        targets: targetsFor(draft),
        allowed_hosts: draft.consented,
      });
      setPreview({ key: previewKey(draft), value });
    } catch (err) {
      appNotify({
        variant: "error",
        title: "The check could not run",
        description: err instanceof Error ? err.message : "",
      });
    } finally {
      setChecking(false);
    }
  };

  const create = async () => {
    const scheduleProblem = validateDraft(schedule);
    if (scheduleProblem) {
      appNotify({ variant: "error", title: "Check the schedule", description: scheduleProblem });
      return;
    }
    setCreating(true);
    try {
      // Created disabled; it is enabled only after everything else is saved.
      await postJson(`/api/registry/domains/${domainId}/sources`, {
        id: draft.id,
        display_name: draft.name.trim(),
        adapter: draft.adapter,
        vault_subfolder: draft.name.trim(),
        adapter_config: adapterConfigFor(draft),
        allowed_hosts: draft.consented,
        schedule: scheduleFromDraft(schedule),
        enabled: false,
      });
      for (const t of targetsFor(draft)) {
        await postJson(`/api/registry/sources/${draft.id}/targets`, t);
      }
      if (enableNow) {
        const created = await api<{ revision: number }>(`/api/registry/sources/${draft.id}`);
        await patchJson(`/api/registry/sources/${draft.id}`, {
          revision: created.revision,
          enabled: true,
        });
      }
      appNotify({
        title: "Source created",
        description: enableNow ? "It is enabled. Run a sync when you are ready." : "It is disabled until you enable it.",
      });
      navigate(`/d/${domainId}/s/${draft.id}`);
    } catch (err) {
      const text = err instanceof ApiError ? err.message : err instanceof Error ? err.message : "";
      appNotify({ variant: "error", title: "Could not create the source", description: text });
    } finally {
      setCreating(false);
    }
  };

  return (
    <PageFrame
      title="Add source"
      description="A source is one set of documents read by one connector. It stays disabled until you enable it."
    >
      <nav aria-label="Steps">
        <ol className="flex flex-wrap gap-4">
          {STEPS.map((s, i) => (
            <li
              key={s}
              aria-current={i === step ? "step" : undefined}
              className={i === step ? "font-semibold" : "text-[var(--foreground-muted)]"}
            >
              {i + 1}. {s}
            </li>
          ))}
        </ol>
      </nav>

      <PageBlock>
        <Stack gap="md">
          <Typography variant="title" as="h2">
            <span ref={headingRef} tabIndex={-1} className="outline-none">
              {stepName}
            </span>
          </Typography>

          {stepName === "Connector" ? (
            <Stack gap="sm">
              {(adapters.data ?? []).map((a) => (
                <label
                  key={a.kind}
                  className="flex cursor-pointer items-start gap-3 rounded-md border border-[var(--border)] p-3"
                >
                  <input
                    type="radio"
                    name="adapter"
                    value={a.kind}
                    checked={draft.adapter === a.kind}
                    onChange={() => patch({ adapter: a.kind })}
                  />
                  <span>
                    <Typography variant="label" className="block">
                      {a.title || a.kind}
                    </Typography>
                    <Typography variant="body" className="text-[var(--foreground-muted)]">
                      {a.summary || `Targets: ${a.target_roles.join(", ")}`}
                    </Typography>
                  </span>
                </label>
              ))}
              <Typography variant="caption" className="text-[var(--foreground-muted)]">
                The connector cannot be changed later; add a new source to use a different one.
              </Typography>
            </Stack>
          ) : null}

          {stepName === "Targets" ? (
            <Stack gap="md">
              <FormControl label="Name">
                <Input
                  aria-label="Name"
                  value={draft.name}
                  onChange={(e: ChangeEvent<HTMLInputElement>) =>
                    patch({
                      name: e.target.value,
                      ...(idTouched ? {} : { id: slugify(e.target.value) }),
                    })
                  }
                />
              </FormControl>
              <FormControl label="ID (cannot be changed later)">
                <Input
                  aria-label="ID"
                  value={draft.id}
                  onChange={(e: ChangeEvent<HTMLInputElement>) => {
                    setIdTouched(true);
                    patch({ id: e.target.value });
                  }}
                />
              </FormControl>
              {draft.adapter === "openapi" ? (
                <>
                  <FormControl label="Spec URL (OpenAPI 3.0 or 3.1, JSON or YAML)">
                    <Input
                      aria-label="Spec URL"
                      placeholder="https://…/openapi.yaml"
                      value={draft.specUrl}
                      onChange={(e: ChangeEvent<HTMLInputElement>) => patch({ specUrl: e.target.value })}
                    />
                  </FormControl>
                  <label className="flex items-center gap-2">
                    <Switch
                      checked={draft.useOasdiff}
                      onCheckedChange={(v: boolean) => patch({ useOasdiff: v })}
                      aria-label="Use oasdiff when it is installed"
                    />
                    <span>Use oasdiff when it is installed (optional; the built-in comparison is the fallback)</span>
                  </label>
                </>
              ) : null}
              {draft.adapter === "feed" ? (
                <FormControl label="Feed URL (RSS, Atom or GitHub releases)">
                  <Input
                    aria-label="Feed URL"
                    placeholder="https://…/releases.atom"
                    value={draft.feedUrl}
                    onChange={(e: ChangeEvent<HTMLInputElement>) => patch({ feedUrl: e.target.value })}
                  />
                </FormControl>
              ) : null}
              {draft.adapter === "url_list" ? (
                <>
                  <FormControl label="Page addresses, one per line (at most 100)">
                    <Textarea
                      aria-label="Page addresses"
                      rows={6}
                      value={draft.pageUrls}
                      onChange={(e: ChangeEvent<HTMLTextAreaElement>) => patch({ pageUrls: e.target.value })}
                    />
                  </FormControl>
                  <FormControl label="Parts of the page to ignore, one CSS selector per line (optional)">
                    <Textarea
                      aria-label="Ignore selectors"
                      rows={3}
                      value={draft.ignoreSelectors}
                      onChange={(e: ChangeEvent<HTMLTextAreaElement>) =>
                        patch({ ignoreSelectors: e.target.value })
                      }
                    />
                  </FormControl>
                </>
              ) : null}
              {draft.adapter === "aps_toc" ? (
                <>
                  <FormControl label="Contents URL">
                    <Input
                      aria-label="Contents URL"
                      placeholder="https://…/toc/my_api_v1.json"
                      value={draft.tocUrl}
                      onChange={(e: ChangeEvent<HTMLInputElement>) => patch({ tocUrl: e.target.value })}
                    />
                  </FormControl>
                  <FormControl label="Page base URL">
                    <Input
                      aria-label="Page base URL"
                      placeholder="https://…/pages"
                      value={draft.pageBase}
                      onChange={(e: ChangeEvent<HTMLInputElement>) => patch({ pageBase: e.target.value })}
                    />
                  </FormControl>
                  <FormControl label="Portal base URL">
                    <Input
                      aria-label="Portal base URL"
                      placeholder="https://…/en/docs"
                      value={draft.portalBase}
                      onChange={(e: ChangeEvent<HTMLInputElement>) => patch({ portalBase: e.target.value })}
                    />
                  </FormControl>
                </>
              ) : null}
            </Stack>
          ) : null}

          {stepName === "Check" ? (
            <Stack gap="md">
              <fieldset className="space-y-2">
                <legend className="font-medium">Hosts this source may read from</legend>
                <Typography variant="caption" className="block text-[var(--foreground-muted)]">
                  Nothing is fetched from a host until you allow it here. Private and local addresses
                  are always refused.
                </Typography>
                {hosts.map((h) => (
                  <label key={h} className="flex items-center gap-2">
                    <Checkbox
                      aria-label={`Allow ${h}`}
                      checked={draft.consented.includes(h)}
                      onCheckedChange={(v: boolean | "indeterminate") =>
                        patch({
                          consented: v === true ? [...draft.consented, h] : draft.consented.filter((x) => x !== h),
                        })
                      }
                    />
                    <span>{h}</span>
                  </label>
                ))}
              </fieldset>
              <Stack direction="row" gap="sm">
                <Button
                  variant="outline"
                  onClick={() => void runCheck()}
                  disabled={checking || hosts.some((h) => !draft.consented.includes(h))}
                >
                  {checking ? "Checking…" : "Check targets"}
                </Button>
              </Stack>
              <div aria-live="polite">
                {current ? (
                  current.ok ? (
                    <Stack gap="xs">
                      <Typography variant="body">
                        Found {current.candidates} document(s). First titles:
                      </Typography>
                      <ul className="list-disc pl-5">
                        {current.samples.map((s) => (
                          <li key={s}>{s}</li>
                        ))}
                      </ul>
                    </Stack>
                  ) : (
                    <ul className="list-disc pl-5 text-[var(--status-danger,#d13438)]">
                      {current.issues.map((i) => (
                        <li key={i}>{i}</li>
                      ))}
                    </ul>
                  )
                ) : null}
              </div>
            </Stack>
          ) : null}

          {stepName === "Schedule" ? (
            <ScheduleEditor
              draft={schedule}
              onChange={setSchedule}
              inheritedFrom={`the domain or the global schedule`}
            />
          ) : null}

          {stepName === "Review" ? (
            <Stack gap="sm">
              <dl className="grid grid-cols-[10rem_1fr] gap-y-1">
                <dt>Name</dt>
                <dd>{draft.name}</dd>
                <dt>ID</dt>
                <dd>
                  <code>{draft.id}</code>
                </dd>
                <dt>Connector</dt>
                <dd>{draft.adapter}</dd>
                <dt>{targetsFor(draft).length === 1 ? "Address" : "Addresses"}</dt>
                <dd>{targetsFor(draft).map((t) => t.url).join(", ")}</dd>
                <dt>Allowed hosts</dt>
                <dd>{draft.consented.join(", ")}</dd>
                <dt>Documents found</dt>
                <dd>{current?.candidates ?? 0}</dd>
              </dl>
              <label className="flex items-center gap-2">
                <Switch
                  checked={enableNow}
                  onCheckedChange={(v: boolean) => setEnableNow(v)}
                  aria-label="Enable now"
                />
                <span>{enableNow ? "Enable it now" : "Leave it disabled for now"}</span>
              </label>
            </Stack>
          ) : null}

          {problem && stepName !== "Review" ? (
            <Typography variant="caption" className="text-[var(--foreground-muted)]">
              {problem}
            </Typography>
          ) : null}

          <Stack direction="row" gap="sm">
            {step > 0 ? (
              <Button variant="outline" onClick={() => setStep(step - 1)}>
                Back
              </Button>
            ) : (
              <Button variant="outline" asChild>
                <Link to={`/d/${domainId}`}>Cancel</Link>
              </Button>
            )}
            {step < STEPS.length - 1 ? (
              <Button variant="solid" disabled={problem !== null} onClick={() => setStep(step + 1)}>
                Next
              </Button>
            ) : (
              <Button variant="solid" disabled={creating} onClick={() => void create()}>
                Create source
              </Button>
            )}
          </Stack>
        </Stack>
      </PageBlock>
    </PageFrame>
  );
}
