import { describe, expect, it } from "vitest";
import type { PostmanEndpoint, PostmanSaved } from "@/api/endpoints";
import {
  EMPTY_DRAFT,
  customVariableProblem,
  fromSaved,
  furthestStep,
  isDirty,
  moveItem,
  parseStep,
  removeVariable,
  selectionOf,
  setVariable,
  stateText,
  stepProblem,
  toSpec,
  toggleItems,
  treeRows,
  MAX_ITEMS,
} from "./postmanModel";

const row = (id: string, extra: Partial<PostmanEndpoint> = {}): PostmanEndpoint => ({
  page_id: id,
  source_id: "s",
  api_title: "API",
  title: `GET ${id}`,
  method: "GET",
  path: `/${id}`,
  auth_context: "user context required",
  scopes: [],
  ...extra,
});

describe("postman builder model", () => {
  it("reads the step from the URL and falls back to the first", () => {
    expect(parseStep("settings")).toBe("settings");
    expect(parseStep("nope")).toBe("endpoints");
    expect(parseStep(null)).toBe("endpoints");
  });

  it("adds new rows at the end, ignores ones already there, and removes them", () => {
    const one = toggleItems([], [row("a"), row("b")], true);
    expect(one.map((i) => i.page_id)).toEqual(["a", "b"]);
    expect(toggleItems(one, [row("b"), row("c")], true).map((i) => i.page_id)).toEqual(["a", "b", "c"]);
    expect(toggleItems(one, [row("a")], false).map((i) => i.page_id)).toEqual(["b"]);
  });

  it("stops at the item limit", () => {
    const many = Array.from({ length: MAX_ITEMS + 5 }, (_, i) => row(`p${i}`));
    expect(toggleItems([], many, true)).toHaveLength(MAX_ITEMS);
  });

  it("moves an item up or down and stays put at the ends", () => {
    const items = toggleItems([], [row("a"), row("b"), row("c")], true);
    expect(moveItem(items, "c", -1).map((i) => i.page_id)).toEqual(["a", "c", "b"]);
    expect(moveItem(items, "a", -1)).toBe(items);
    expect(moveItem(items, "c", 1)).toBe(items);
    expect(moveItem(items, "zzz", 1)).toBe(items);
  });

  it("tells none, some and all of a page of rows apart", () => {
    const rows = [row("a"), row("b")];
    expect(selectionOf([], rows)).toBe("none");
    expect(selectionOf(toggleItems([], [row("a")], true), rows)).toBe("some");
    expect(selectionOf(toggleItems([], rows, true), rows)).toBe("all");
    expect(selectionOf([], [])).toBe("none");
  });

  it("builds the spec the API takes: trimmed, nulls for blanks, no secret values", () => {
    const draft = {
      ...EMPTY_DRAFT,
      name: "  Mine ",
      description: " d ",
      items: [{ ...row("a"), folder: " Setup ", name: "" }, row("b")],
      variables: [
        { name: "client_secret", value: "oops", secret: true, description: "", rename_to: "" },
        { name: "projectId", value: "b.1", secret: false, description: "", rename_to: "project" },
      ],
    };
    expect(toSpec(draft)).toEqual({
      name: "Mine",
      description: "d",
      folder_strategy: "by_api_resource",
      auth: "auto",
      chain_ids: false,
      variables: [
        { name: "client_secret", value: "", secret: true, description: "", rename_to: null },
        { name: "projectId", value: "b.1", secret: false, description: "", rename_to: "project" },
      ],
      items: [
        { page_id: "a", folder: "Setup", name: null },
        { page_id: "b", folder: null, name: null },
      ],
    });
  });

  it("restores a draft from a saved collection, including a page that is gone", () => {
    const saved: PostmanSaved = {
      id: 4,
      name: "Saved",
      description: "",
      folder_strategy: "flat",
      auth: "2lo",
      chain_ids: true,
      variables: [],
      created_at: "",
      updated_at: "",
      last_exported_at: null,
      items: [
        { page_id: "a", folder: "F", name: null, state: "changed" },
        { page_id: "gone", folder: null, name: "Old", state: "missing" },
      ],
      pages: { a: row("a") },
    };
    const draft = fromSaved(saved);
    expect(draft.chain_ids).toBe(true);
    expect(draft.items[0]).toMatchObject({ page_id: "a", folder: "F", state: "changed", method: "GET" });
    expect(draft.items[1]).toMatchObject({ page_id: "gone", title: "gone", state: "missing", name: "Old" });
    expect(isDirty(draft, JSON.stringify(toSpec(draft)))).toBe(false);
    expect(isDirty({ ...draft, name: "Other" }, JSON.stringify(toSpec(draft)))).toBe(true);
  });

  it("says why a step cannot be left, and does not let a link skip ahead", () => {
    expect(stepProblem("endpoints", EMPTY_DRAFT)).toBe("Select at least one endpoint.");
    const picked = { ...EMPTY_DRAFT, items: toggleItems([], [row("a")], true) };
    expect(stepProblem("endpoints", picked)).toBeNull();
    expect(stepProblem("settings", picked)).toBe("Name the collection.");
    expect(stepProblem("settings", { ...picked, name: "x".repeat(121) })).toMatch(/at most 120/);
    expect(furthestStep(EMPTY_DRAFT)).toBe("endpoints");
    expect(furthestStep(picked)).toBe("settings");
    expect(furthestStep({ ...picked, name: "Ok" })).toBe("review");
  });

  it("keeps overrides sorted, drops empty ones, and removes by name", () => {
    let vars = setVariable([], "b", { value: "1" });
    vars = setVariable(vars, "a", { rename_to: "alpha" });
    expect(vars.map((v) => v.name)).toEqual(["a", "b"]);
    expect(setVariable(vars, "b", { value: "" }).map((v) => v.name)).toEqual(["a"]);
    expect(setVariable(vars, "a", { secret: true })[0]).toMatchObject({ name: "a", secret: true });
    expect(removeVariable(vars, "a").map((v) => v.name)).toEqual(["b"]);
  });

  it("checks a custom variable name before asking the server", () => {
    expect(customVariableProblem("", [])).toMatch(/name/);
    expect(customVariableProblem("has space", [])).toMatch(/letters/);
    expect(customVariableProblem("1abc", [])).toMatch(/letters/);
    expect(customVariableProblem("base_url", ["base_url"])).toMatch(/already/);
    expect(customVariableProblem("team.id-2", [])).toBeNull();
  });

  it("flattens the built folder tree for display", () => {
    const rows = treeRows([
      { name: "API", item: [{ name: "Items", item: [{ name: "GET one", request: { method: "GET" } }] }] },
      { name: "POST loose", request: { method: "POST" } },
    ]);
    expect(rows).toEqual([
      { depth: 0, name: "API", method: undefined },
      { depth: 1, name: "Items", method: undefined },
      { depth: 2, name: "GET one", method: "GET" },
      { depth: 0, name: "POST loose", method: "POST" },
    ]);
  });

  it("words the item states as text", () => {
    expect(stateText("changed")).toMatch(/Changed/);
    expect(stateText("missing")).toMatch(/No longer/);
    expect(stateText("ok")).toBeNull();
    expect(stateText(undefined)).toBeNull();
  });
});
