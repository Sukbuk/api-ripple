import { describe, expect, it } from "vitest";
import { formatSyncOverallLabel, syncOverallPercent } from "@/jobs/syncProgress";

describe("syncProgress", () => {
  it("prefers overall_pct for the bar", () => {
    expect(syncOverallPercent({ overall_pct: 42, pct: 10, sources_total: 3 })).toBe(42);
  });

  it("formats source and page detail", () => {
    const label = formatSyncOverallLabel({
      sources_total: 4,
      sources_done: 1,
      current_source: "acc_v1",
      done: 5,
      total: 10,
      overall_pct: 37.5,
    });
    expect(label).toContain("Sources 1 of 4");
    expect(label).toContain("acc_v1");
    expect(label).toContain("37.5% overall");
  });
});
