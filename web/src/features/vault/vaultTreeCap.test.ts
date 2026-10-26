import { describe, expect, it } from "vitest";
import { appendLoadMoreRow, isVaultTreeLoadMorePath, loadMoreNodeId } from "./vaultTreeCap";

describe("appendLoadMoreRow", () => {
  it("adds a load-more row when remaining > 0", () => {
    const nodes = [{ id: "a", path: "a.md", label: "a.md", kind: "note" }];
    const out = appendLoadMoreRow(nodes, 12, "Bulk");
    expect(out).toHaveLength(2);
    expect(isVaultTreeLoadMorePath(out[1].path)).toBe(true);
    expect(out[1].label).toContain("12");
    expect(loadMoreNodeId("Bulk")).toBe(out[1].path);
  });
});
