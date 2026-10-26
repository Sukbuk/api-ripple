import { describe, expect, it } from "vitest";
import type { FileTreeNode } from "@/ui/adapters/FileTree";
import { shouldFetchFolderChildren } from "./vaultTreeLoad";

describe("shouldFetchFolderChildren", () => {
  it("loads empty placeholder folders", () => {
    const loaded = new Set<string>();
    const node: FileTreeNode = { id: "a", path: "a", label: "a", kind: "folder", children: [] };
    expect(shouldFetchFolderChildren(node, loaded)).toBe(true);
  });

  it("skips APS with API folder list already present", () => {
    const loaded = new Set<string>();
    const node: FileTreeNode = {
      id: "APS",
      path: "APS",
      label: "APS",
      kind: "folder",
      children: [
        { id: "APS/X", path: "APS/X", label: "X", kind: "folder", children: [] },
        { id: "APS/Y", path: "APS/Y", label: "Y", kind: "folder", children: [] },
      ],
    };
    expect(shouldFetchFolderChildren(node, loaded)).toBe(false);
    expect(loaded.has("APS")).toBe(true);
  });

  it("loads API Reference when only one empty subfolder is listed", () => {
    const loaded = new Set<string>();
    const node: FileTreeNode = {
      id: "ref",
      path: "APS/P/API Reference",
      label: "API Reference",
      kind: "folder",
      children: [
        { id: "http", path: "APS/P/API Reference/HTTP", label: "HTTP", kind: "folder", children: [] },
      ],
    };
    expect(shouldFetchFolderChildren(node, loaded)).toBe(true);
  });
});
