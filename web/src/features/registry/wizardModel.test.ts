import { describe, expect, it } from "vitest";
import {
  EMPTY_DRAFT,
  adapterConfigFor,
  hostsFor,
  previewKey,
  slugify,
  stepProblem,
  targetsFor,
  type Preview,
  type SourceDraft,
} from "./wizardModel";

const draft: SourceDraft = {
  ...EMPTY_DRAFT,
  adapter: "aps_toc",
  name: "Auth API",
  id: "auth_v2",
  tocUrl: "https://cdn.example.com/toc/auth_v2.json",
  pageBase: "https://cdn.example.com/pages/",
  portalBase: "https://aps.example.com/en/docs",
};
const good: Preview = {
  ok: true,
  candidates: 3,
  samples: [],
  hosts_required: [],
  hosts_allowed: [],
  issues: [],
};

describe("wizard rules", () => {
  it("makes a slug from a name", () => {
    expect(slugify("  Data Exchange (GraphQL)! ")).toBe("data_exchange_graphql");
  });

  it("lists each host once, sorted", () => {
    expect(hostsFor(draft)).toEqual(["aps.example.com", "cdn.example.com"]);
  });

  it("derives the connector config from the contents URL", () => {
    expect(adapterConfigFor(draft)).toEqual({
      toc_base_url: "https://cdn.example.com/toc",
      page_base_url: "https://cdn.example.com/pages",
      portal_base_url: "https://aps.example.com/en/docs",
    });
  });

  it("will not leave Targets with a bad id or a non-http address", () => {
    expect(stepProblem("Targets", { ...draft, id: "Bad Id" }, null)).toMatch(/ID may use/);
    expect(stepProblem("Targets", { ...draft, tocUrl: "ftp://x/y" }, null)).toMatch(/Contents URL/);
    expect(stepProblem("Targets", draft, null)).toBeNull();
  });

  it("blocks the check until every host is allowed and the preview passed", () => {
    expect(stepProblem("Check", draft, good)).toMatch(/Allow aps.example.com, cdn.example.com/);
    const allowed = { ...draft, consented: hostsFor(draft) };
    expect(stepProblem("Check", allowed, null)).toBe("Run the check first.");
    expect(stepProblem("Check", allowed, { ...good, ok: false, issues: ["No documents."] })).toBe(
      "No documents.",
    );
    expect(stepProblem("Check", allowed, good)).toBeNull();
  });

  it("invalidates the check when the draft changes", () => {
    const a = previewKey(draft);
    expect(previewKey({ ...draft, tocUrl: "https://cdn.example.com/toc/other.json" })).not.toBe(a);
    expect(previewKey({ ...draft, consented: ["cdn.example.com"] })).not.toBe(a);
    expect(previewKey({ ...draft, name: "Renamed" })).toBe(a);
  });
});

describe("wizard rules for the other connectors", () => {
  it("openapi has one spec target and its own setting", () => {
    const d: SourceDraft = {
      ...EMPTY_DRAFT,
      adapter: "openapi",
      name: "Items",
      id: "items",
      specUrl: "https://api.example.com/openapi.yaml",
      useOasdiff: true,
    };
    expect(targetsFor(d)).toEqual([{ role: "spec", url: "https://api.example.com/openapi.yaml" }]);
    expect(adapterConfigFor(d)).toEqual({ use_oasdiff: true });
    expect(hostsFor(d)).toEqual(["api.example.com"]);
    expect(stepProblem("Targets", d, null)).toBeNull();
    expect(stepProblem("Targets", { ...d, specUrl: "" }, null)).toMatch(/Spec URL must be a full http or https address/);
  });

  it("url_list takes one page per line, drops blanks and repeats, and caps at 100", () => {
    const d: SourceDraft = {
      ...EMPTY_DRAFT,
      adapter: "url_list",
      name: "Guides",
      id: "guides",
      pageUrls: "https://a.example.com/x\n\n https://a.example.com/x \nhttps://b.example.com/y",
      ignoreSelectors: ".cookie\n#menu",
    };
    expect(targetsFor(d).map((t) => t.url)).toEqual(["https://a.example.com/x", "https://b.example.com/y"]);
    expect(hostsFor(d)).toEqual(["a.example.com", "b.example.com"]);
    expect(adapterConfigFor(d)).toEqual({ ignore_selectors: [".cookie", "#menu"] });
    expect(stepProblem("Targets", { ...d, pageUrls: "https://a.example.com/x\nnot a url" }, null)).toMatch(
      /Page 2 must be a full http or https address/,
    );
    const many = Array.from({ length: 101 }, (_, i) => `https://a.example.com/${i}`).join("\n");
    expect(stepProblem("Targets", { ...d, pageUrls: many }, null)).toBe("Add at most 100 pages.");
  });

  it("feed has one feed target", () => {
    const d: SourceDraft = { ...EMPTY_DRAFT, adapter: "feed", name: "N", id: "n", feedUrl: "https://x.test/r.atom" };
    expect(targetsFor(d)).toEqual([{ role: "feed", url: "https://x.test/r.atom" }]);
    expect(adapterConfigFor(d)).toEqual({});
  });

  it("any new field invalidates the check", () => {
    const d: SourceDraft = { ...EMPTY_DRAFT, adapter: "openapi", specUrl: "https://a.test/o.yaml" };
    const key = previewKey(d);
    expect(previewKey({ ...d, specUrl: "https://a.test/other.yaml" })).not.toBe(key);
    expect(previewKey({ ...d, useOasdiff: true })).not.toBe(key);
    expect(previewKey({ ...d, pageUrls: "x" })).not.toBe(key);
    expect(previewKey({ ...d, ignoreSelectors: "x" })).not.toBe(key);
  });
});
