import { describe, expect, it } from "vitest";
import { layoutOptions, wheelZoomFactor } from "@/ui/adapters/graph/graphView";
import { defaultGraphViewState, useGraphViewStore } from "@/stores/graphViewStore";

describe("graphView helpers", () => {
  it("layoutOptions scales fcose spacing", () => {
    const low = layoutOptions("fcose", 0.5) as { idealEdgeLength: number };
    const high = layoutOptions("fcose", 2) as { idealEdgeLength: number };
    expect(high.idealEdgeLength).toBeGreaterThan(low.idealEdgeLength);
  });

  it("wheelZoomFactor is monotonic and clamped", () => {
    const zoomIn = wheelZoomFactor(-100, 1);
    const zoomOut = wheelZoomFactor(100, 1);
    expect(zoomIn).toBeGreaterThan(1);
    expect(zoomOut).toBeLessThan(1);
    expect(wheelZoomFactor(0, 1)).toBe(1);
    expect(wheelZoomFactor(-10000, 3)).toBeLessThanOrEqual(2);
    expect(wheelZoomFactor(10000, 3)).toBeGreaterThanOrEqual(0.5);
  });
});

describe("graphViewStore", () => {
  it("reset restores defaults", () => {
    useGraphViewStore.setState({ spacing: 2, labelMode: "always", filtersOpen: false });
    useGraphViewStore.getState().reset();
    const s = useGraphViewStore.getState();
    expect(s.spacing).toBe(defaultGraphViewState.spacing);
    expect(s.labelMode).toBe(defaultGraphViewState.labelMode);
    expect(s.filtersOpen).toBe(defaultGraphViewState.filtersOpen);
  });
});
