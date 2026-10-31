/** Add-source wizard state (UX4-6): pure functions so the rules are testable without a browser. */

export const STEPS = ["Connector", "Targets", "Check", "Schedule", "Review"] as const;
export type Step = (typeof STEPS)[number];

export type SourceDraft = {
  adapter: string;
  name: string;
  id: string;
  tocUrl: string;
  pageBase: string;
  portalBase: string;
  specUrl: string;
  /** One page address per line (url_list). */
  pageUrls: string;
  feedUrl: string;
  useOasdiff: boolean;
  /** One CSS selector per line (url_list). */
  ignoreSelectors: string;
  consented: string[];
};

export type Preview = {
  ok: boolean;
  candidates: number;
  samples: string[];
  hosts_required: string[];
  hosts_allowed: string[];
  issues: string[];
};

export const EMPTY_DRAFT: SourceDraft = {
  adapter: "",
  name: "",
  id: "",
  tocUrl: "",
  pageBase: "",
  portalBase: "",
  specUrl: "",
  pageUrls: "",
  feedUrl: "",
  useOasdiff: false,
  ignoreSelectors: "",
  consented: [],
};

export function slugify(name: string): string {
  return name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 48);
}

export function isSlug(id: string): boolean {
  return /^[a-z0-9][a-z0-9._-]{0,63}$/.test(id);
}

export function hostOf(url: string): string | null {
  try {
    const u = new URL(url);
    return u.protocol === "https:" || u.protocol === "http:" ? u.hostname.toLowerCase() : null;
  } catch {
    return null;
  }
}

const lines = (text: string): string[] =>
  text
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);

export function targetsFor(draft: SourceDraft): { role: string; url: string }[] {
  switch (draft.adapter) {
    case "openapi":
      return draft.specUrl.trim() ? [{ role: "spec", url: draft.specUrl.trim() }] : [];
    case "url_list":
      return [...new Set(lines(draft.pageUrls))].map((url) => ({ role: "page", url }));
    case "feed":
      return draft.feedUrl.trim() ? [{ role: "feed", url: draft.feedUrl.trim() }] : [];
    default:
      return draft.tocUrl.trim() ? [{ role: "toc", url: draft.tocUrl.trim() }] : [];
  }
}

export function adapterConfigFor(draft: SourceDraft): Record<string, unknown> {
  switch (draft.adapter) {
    case "openapi":
      return { use_oasdiff: draft.useOasdiff };
    case "url_list":
      return { ignore_selectors: lines(draft.ignoreSelectors) };
    case "feed":
      return {};
    default: {
      const toc = draft.tocUrl.trim();
      return {
        toc_base_url: toc.includes("/") ? toc.slice(0, toc.lastIndexOf("/")) : toc,
        page_base_url: draft.pageBase.trim().replace(/\/+$/, ""),
        portal_base_url: draft.portalBase.trim().replace(/\/+$/, ""),
      };
    }
  }
}

/** Every host the draft would read from, in a stable order. */
export function hostsFor(draft: SourceDraft): string[] {
  const urls =
    draft.adapter === "aps_toc"
      ? [draft.tocUrl, draft.pageBase, draft.portalBase]
      : targetsFor(draft).map((t) => t.url);
  const hosts = urls.map((u) => (u ? hostOf(u) : null)).filter((h): h is string => h !== null);
  return [...new Set(hosts)].sort();
}

/** Why the draft cannot leave this step, or `null` when it can. */
export function stepProblem(step: Step, draft: SourceDraft, preview: Preview | null): string | null {
  switch (step) {
    case "Connector":
      return draft.adapter ? null : "Choose a connector.";
    case "Targets": {
      if (!draft.name.trim()) return "Give the source a name.";
      if (!isSlug(draft.id)) return "The ID may use lowercase letters, digits, dot, dash and underscore.";
      const required: (readonly [string, string])[] =
        draft.adapter === "openapi"
          ? [["Spec URL", draft.specUrl]]
          : draft.adapter === "feed"
            ? [["Feed URL", draft.feedUrl]]
            : draft.adapter === "url_list"
              ? lines(draft.pageUrls).map((u, i) => [`Page ${i + 1}`, u] as const)
              : [
                  ["Contents URL", draft.tocUrl],
                  ["Page base URL", draft.pageBase],
                  ["Portal base URL", draft.portalBase],
                ];
      if (required.length === 0) return "Add at least one address.";
      if (draft.adapter === "url_list" && required.length > 100) return "Add at most 100 pages.";
      for (const [label, url] of required) {
        if (!hostOf(url)) return `${label} must be a full http or https address.`;
      }
      return null;
    }
    case "Check": {
      const missing = hostsFor(draft).filter((h) => !draft.consented.includes(h));
      if (missing.length > 0) return `Allow ${missing.join(", ")} to continue.`;
      if (!preview) return "Run the check first.";
      return preview.ok ? null : (preview.issues[0] ?? "The check did not pass.");
    }
    default:
      return null;
  }
}

/** The check only counts for the draft it was run against; any edit invalidates it. */
export function previewKey(draft: SourceDraft): string {
  return JSON.stringify([
    draft.adapter,
    draft.tocUrl,
    draft.pageBase,
    draft.portalBase,
    draft.specUrl,
    draft.pageUrls,
    draft.feedUrl,
    draft.useOasdiff,
    draft.ignoreSelectors,
    [...draft.consented].sort(),
  ]);
}
