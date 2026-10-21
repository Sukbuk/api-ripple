import { describe, expect, it } from "vitest";
import type { FileTreeNode } from "@/ui/adapters/FileTree";
import { mergeChildrenAtPath, mergeRootListing } from "./vaultTreeMerge";

const folder = (path: string, children?: FileTreeNode[]): FileTreeNode => ({
  id: path,
  path,
  label: path,
  kind: "folder",
  children,
});

const note = (path: string): FileTreeNode => ({
  id: path,
  path,
  label: path,
  kind: "note",
});

describe("mergeRootListing", () => {
  it("preserves loaded children for matching folders", () => {
    const prev = [folder("APS", [note("APS/a.md")])];
    const fresh = [folder("APS"), folder("Notes")];
    const merged = mergeRootListing(prev, fresh);
    expect(merged[0].children).toHaveLength(1);
    expect(merged[1].path).toBe("Notes");
  });
});

describe("mergeChildrenAtPath", () => {
  it("attaches fetched children under the target folder", () => {
    const tree = [folder("root")];
    const next = mergeChildrenAtPath(tree, "root", [note("root/a.md")]);
    expect(next[0].children).toHaveLength(1);
    expect(next[0].children?.[0].path).toBe("root/a.md");
  });
});
