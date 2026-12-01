import {
  Button,
  Checkbox,
  FormControl,
  Input,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Stack,
  Switch,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Textarea,
  Typography,
} from "@adsk/weave-shadcn";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type ChangeEvent } from "react";
import { ApiError, api, patchJson, postJson } from "@/api/client";
import type {
  DiscoverySettings,
  DiscoveryStatus,
  DomainRecord,
  ScanReport,
  SourceCandidateRecord,
  SourceSummary,
} from "@/api/generated/models";
import { PageBlock } from "@/components/PageFrame";
import { When } from "@/features/registry/time";
import { useFeatures } from "@/hooks/useFeatures";
import { appNotify } from "@/lib/notifyApp";

const MAX_PER_SCAN = 100;

type Bounds = { include: string; exclude: string; max: string };

function boundsOf(s: DiscoverySettings): Bounds {
  return {
    include: (s.include_prefixes ?? []).join("\n"),
    exclude: (s.exclude_prefixes ?? []).join("\n"),
    max: String(s.max_new_per_scan),
  };
}

function lines(text: string): string[] {
  return text
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean);
}

/** Null when the bounds are valid, otherwise what to fix. */
function boundsProblem(b: Bounds): string | null {
  const prefixes = [...lines(b.include), ...lines(b.exclude)];
  if (prefixes.some((p) => !p.startsWith("/") || /\s/.test(p))) {
    return "Each folder must start with / and contain no spaces.";
  }
  if (lines(b.include).length > 20 || lines(b.exclude).length > 20) return "Use at most 20 folders per list.";
  const max = Number(b.max);
  if (!Number.isInteger(max) || max < 1 || max > MAX_PER_SCAN) {
    return `New suggestions per scan must be a whole number from 1 to ${MAX_PER_SCAN}.`;
  }
  return null;
}

function failure(err: unknown, fallback: string, staleOn409 = false): { title: string; description: string } {
  if (staleOn409 && err instanceof ApiError && err.status === 409) {
    return { title: "Someone else changed this domain", description: "Reload to see the latest settings." };
  }
  return { title: fallback, description: err instanceof ApiError ? err.message : "" };
}

function scanSummary(r: ScanReport): string {
  const parts = [
    `${r.pages_scanned} page(s) read`,
    `${r.links_seen} link(s) seen`,
    `${r.new_suggestions} new suggestion(s)`,
    `${r.out_of_bounds} outside the bounds`,
    `${r.already_known} already tracked or decided`,
  ];
  return `${parts.join(", ")}.`;
}

/** Suggest-only page discovery for the domain's Web pages sources (ROADMAP §11, D-23). */
export default function DiscoveryCard({
  domain,
  sources,
}: {
  domain: DomainRecord;
  sources: SourceSummary[];
}) {
  const features = useFeatures();
  const qc = useQueryClient();
  const webSources = sources.filter((s) => s.adapter === "url_list" && !s.archived);
  const on = features.discovery && webSources.length > 0;

  const status = useQuery({
    queryKey: ["discovery", domain.id],
    queryFn: () => api<DiscoveryStatus>(`/api/registry/domains/${domain.id}/discovery`),
    enabled: on,
  });
  const candidates = useQuery({
    queryKey: ["candidates", domain.id],
    queryFn: () => api<SourceCandidateRecord[]>(`/api/registry/domains/${domain.id}/candidates`),
    enabled: on,
  });

  const settings = status.data?.settings;
  const [bounds, setBounds] = useState<Bounds>({ include: "", exclude: "", max: "25" });
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [chosen, setChosen] = useState<Record<number, string>>({});

  useEffect(() => {
    if (settings) setBounds(boundsOf(settings));
  }, [settings]);

  if (!features.discovery) return null;
  if (webSources.length === 0) {
    return (
      <PageBlock title="Page discovery">
        <Typography variant="body" className="text-[var(--foreground-muted)]">
          Page discovery suggests new pages for Web pages sources. This domain has none yet.
        </Typography>
      </PageBlock>
    );
  }
  if (!settings) return null;

  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["discovery", domain.id] });
    void qc.invalidateQueries({ queryKey: ["candidates", domain.id] });
    void qc.invalidateQueries({ queryKey: ["domain-overview", domain.id] });
  };

  const save = async (next: DiscoverySettings, done: string) => {
    setBusy(true);
    try {
      await patchJson(`/api/registry/domains/${domain.id}`, { revision: domain.revision, discovery: next });
      appNotify({ title: done });
      refresh();
    } catch (err) {
      appNotify({ variant: "error", ...failure(err, "Could not save page discovery", true) });
    } finally {
      setBusy(false);
    }
  };

  const saveBounds = () => {
    const problem = boundsProblem(bounds);
    if (problem) {
      appNotify({ variant: "error", title: "Check the bounds", description: problem });
      return;
    }
    void save(
      {
        enabled: settings.enabled,
        include_prefixes: lines(bounds.include),
        exclude_prefixes: lines(bounds.exclude),
        max_new_per_scan: Number(bounds.max),
      },
      "Bounds saved",
    );
  };

  const scan = async () => {
    setBusy(true);
    try {
      const r = await postJson<ScanReport>(`/api/registry/domains/${domain.id}/discovery/scan`, {});
      appNotify({ title: `${r.new_suggestions} new page(s) suggested`, description: scanSummary(r) });
      refresh();
    } catch (err) {
      appNotify({ variant: "error", ...failure(err, "Scan failed") });
    } finally {
      setBusy(false);
    }
  };

  const review = async (ids: number[], action: "accept" | "dismiss") => {
    const rows = (candidates.data ?? []).filter((c) => ids.includes(c.id));
    const groups = new Map<string, number[]>();
    for (const c of rows) {
      const key = action === "accept" ? (chosen[c.id] ?? c.source_id) : "";
      groups.set(key, [...(groups.get(key) ?? []), c.id]);
    }
    setBusy(true);
    let done = 0;
    try {
      for (const [sourceId, group] of groups) {
        await postJson<SourceCandidateRecord[]>("/api/registry/candidates/review", {
          ids: group,
          action,
          ...(sourceId ? { source_id: sourceId } : {}),
        });
        done += group.length;
      }
      appNotify({
        title: action === "accept" ? `${done} page(s) added` : `${done} suggestion(s) dismissed`,
        description: action === "accept" ? "They are read on the next sync." : undefined,
      });
    } catch (err) {
      const prefix = done ? `${done} done before this failed. ` : "";
      const f = failure(err, action === "accept" ? "Could not add the pages" : "Could not dismiss");
      appNotify({ variant: "error", title: f.title, description: `${prefix}${f.description}` });
    } finally {
      setSelected(new Set());
      setBusy(false);
      refresh();
    }
  };

  const rows = candidates.data ?? [];
  const allSelected = rows.length > 0 && rows.every((c) => selected.has(c.id));
  const toggleRow = (id: number, v: boolean) => {
    const next = new Set(selected);
    if (v) next.add(id);
    else next.delete(id);
    setSelected(next);
  };
  const nameOf = (id: string) => webSources.find((s) => s.id === id)?.display_name ?? id;
  const last = status.data?.last_scan;
  const fence = status.data?.fence ?? [];
  const usingDefault = (settings.include_prefixes ?? []).length === 0;

  return (
    <PageBlock title="Page discovery">
      <Stack gap="md">
        <label className="flex items-center gap-2">
          <Switch
            aria-label="Page discovery for this domain"
            checked={settings.enabled}
            disabled={busy}
            onCheckedChange={(v: boolean) =>
              void save({ ...settings, enabled: v }, v ? "Page discovery on" : "Page discovery off")
            }
          />
          <span>
            {settings.enabled
              ? "On: after each sync, links in tracked pages are checked against the bounds below."
              : "Off: nothing is scanned or suggested."}
          </span>
        </label>
        <Typography variant="caption" className="block text-[var(--foreground-muted)]">
          Discovery reads pages already synced and makes no requests. It only suggests pages; nothing is added
          until you accept it, and only on hosts the source may already read.
        </Typography>

        <details>
          <summary>Bounds</summary>
          <Stack gap="sm" className="pt-2">
            <Typography variant="body">
              {usingDefault ? "Default bounds: pages in the same folder as the tracked pages." : "Custom bounds."}
            </Typography>
            {usingDefault && fence.length > 0 ? (
              <ul className="list-disc pl-5">
                {fence.map((f) => (
                  <li key={`${f.source_id}-${f.host}-${f.prefix}`}>
                    <span className="font-mono">
                      {f.host}
                      {f.prefix}
                    </span>{" "}
                    ({nameOf(f.source_id)})
                  </li>
                ))}
              </ul>
            ) : null}
            <FormControl label="Only these folders, one per line (leave empty for the default)">
              <Textarea
                id="discovery-include"
                aria-label="Only these folders"
                rows={3}
                placeholder="/docs/v2/"
                value={bounds.include}
                onChange={(e: ChangeEvent<HTMLTextAreaElement>) => setBounds({ ...bounds, include: e.target.value })}
              />
            </FormControl>
            <FormControl label="Never these folders, one per line">
              <Textarea
                id="discovery-exclude"
                aria-label="Never these folders"
                rows={3}
                placeholder="/docs/archive/"
                value={bounds.exclude}
                onChange={(e: ChangeEvent<HTMLTextAreaElement>) => setBounds({ ...bounds, exclude: e.target.value })}
              />
            </FormControl>
            <FormControl label={`New suggestions per scan (1 to ${MAX_PER_SCAN})`}>
              <Input
                id="discovery-max"
                aria-label="New suggestions per scan"
                type="number"
                min={1}
                max={MAX_PER_SCAN}
                value={bounds.max}
                onChange={(e: ChangeEvent<HTMLInputElement>) => setBounds({ ...bounds, max: e.target.value })}
              />
            </FormControl>
            <div>
              <Button
                variant="outline"
                onClick={saveBounds}
                disabled={busy || JSON.stringify(bounds) === JSON.stringify(boundsOf(settings))}
              >
                Save bounds
              </Button>
            </div>
          </Stack>
        </details>

        <Stack direction="row" gap="sm" className="items-center">
          <Button variant="outline" onClick={() => void scan()} disabled={busy || !settings.enabled}>
            Scan now
          </Button>
          <Typography variant="caption" className="text-[var(--foreground-muted)]">
            {last ? (
              <>
                Last scan <When iso={last.scanned_at} />: {scanSummary(last)}
                {last.capped ? " The per-scan limit was reached; scan again for more." : ""}
                {last.pages_missing_raw
                  ? ` ${last.pages_missing_raw} page(s) had no stored copy yet and were skipped.`
                  : ""}
              </>
            ) : (
              "Not scanned yet."
            )}
          </Typography>
        </Stack>

        {rows.length === 0 ? (
          <Typography variant="body" className="text-[var(--foreground-muted)]">
            No suggestions waiting.
          </Typography>
        ) : (
          <Stack gap="sm">
            <Stack direction="row" gap="sm" className="items-center">
              <Typography variant="label">{rows.length} suggestion(s)</Typography>
              <Button
                variant="solid"
                onClick={() => void review([...selected], "accept")}
                disabled={busy || selected.size === 0}
              >
                Add selected
              </Button>
              <Button
                variant="outline"
                onClick={() => void review([...selected], "dismiss")}
                disabled={busy || selected.size === 0}
              >
                Dismiss selected
              </Button>
            </Stack>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>
                    <Checkbox
                      aria-label="Select all suggestions"
                      checked={allSelected}
                      onCheckedChange={(v: boolean | "indeterminate") =>
                        setSelected(v === true ? new Set(rows.map((c) => c.id)) : new Set())
                      }
                    />
                  </TableHead>
                  <TableHead>Page</TableHead>
                  <TableHead>Link text</TableHead>
                  <TableHead>Linked from</TableHead>
                  <TableHead>Add to</TableHead>
                  <TableHead>Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((c) => (
                  <TableRow key={c.id}>
                    <TableCell>
                      <Checkbox
                        aria-label={`Select ${c.url}`}
                        checked={selected.has(c.id)}
                        onCheckedChange={(v: boolean | "indeterminate") => toggleRow(c.id, v === true)}
                      />
                    </TableCell>
                    <TableCell className="font-mono break-all">{c.url}</TableCell>
                    <TableCell>{c.label || "—"}</TableCell>
                    <TableCell title={c.seen_from.join("\n")}>
                      {c.inlinks} page{c.inlinks === 1 ? "" : "s"}
                    </TableCell>
                    <TableCell>
                      {webSources.length > 1 ? (
                        <Select
                          value={chosen[c.id] ?? c.source_id}
                          onValueChange={(v: string) => setChosen({ ...chosen, [c.id]: v })}
                        >
                          <SelectTrigger aria-label={`Source for ${c.url}`} className="w-48">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            {webSources.map((s) => (
                              <SelectItem key={s.id} value={s.id}>
                                {s.display_name}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      ) : (
                        nameOf(c.source_id)
                      )}
                    </TableCell>
                    <TableCell>
                      <Stack direction="row" gap="sm">
                        <Button
                          variant="outline"
                          aria-label={`Add ${c.url}`}
                          onClick={() => void review([c.id], "accept")}
                          disabled={busy}
                        >
                          Add
                        </Button>
                        <Button
                          variant="ghost"
                          aria-label={`Dismiss ${c.url}`}
                          onClick={() => void review([c.id], "dismiss")}
                          disabled={busy}
                        >
                          Dismiss
                        </Button>
                      </Stack>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Stack>
        )}
      </Stack>
    </PageBlock>
  );
}
