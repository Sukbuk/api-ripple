import { describe, expect, it } from "vitest";
import { vaultLayoutFromPercentages, vaultLayoutPercentages } from "@/components/layout/resizableLayout";

describe("vaultLayoutPercentages", () => {
  it("sums to 100 with three panels", () => {
    const s = vaultLayoutPercentages(true, true, 22, 24);
    expect(s.length).toBe(3);
    expect(s.reduce((a, b) => a + b, 0)).toBe(100);
  });

  it("maps onLayout back to explorer and inspector", () => {
    const patch = vaultLayoutFromPercentages([20, 60, 20], true, true);
    expect(patch).toEqual({ explorerSize: 20, inspectorSize: 20 });
  });
});
