import { describe, expect, it } from "vitest";
import type { FileTreeNode } from "@/ui/adapters/FileTree";
import { findNodeByPath, isVaultFilePath, vaultPathFromRoute } from "./vaultPaths";

const sample: FileTreeNode[] = [
  {
    id: "APS",
    path: "APS",
    label: "APS",
    kind: "folder",
    children: [
      {
        id: "APS/Parameters API",
        path: "APS/Parameters API",
        label: "Parameters API",
        kind: "folder",
      },
      {
        id: "APS/Overview.md",
        path: "APS/Overview.md",
        label: "Overview.md",
        kind: "note",
      },
    ],
  },
];

describe("vaultPaths", () => {
  it("decodes route segments", () => {
    expect(vaultPathFromRoute("/vault/APS%2FOverview.md")).toBe("APS/Overview.md");
    expect(vaultPathFromRoute("/library/APS%2FOverview.md")).toBe("APS/Overview.md");
  });

  it("treats folders as non-file paths", () => {
    expect(isVaultFilePath("APS", sample)).toBe(false);
    expect(isVaultFilePath("APS/Parameters API", sample)).toBe(false);
    expect(isVaultFilePath("APS/Overview.md", sample)).toBe(true);
  });

  it("allows deep markdown paths not present in a shallow tree", () => {
    expect(isVaultFilePath("APS/Deep/Nested/Page.md", [])).toBe(true);
    expect(isVaultFilePath("APS/Deep/Nested", [])).toBe(false);
  });

  it("findNodeByPath walks children", () => {
    expect(findNodeByPath(sample, "APS/Overview.md")?.kind).toBe("note");
  });
});
