import { describe, expect, it } from "vitest";
import {
  EMPTY_DRAFT,
  adapterConfigFor,
  hostsFor,
  previewKey,
  slugify,
  stepProblem,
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
