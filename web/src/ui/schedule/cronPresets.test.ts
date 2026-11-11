import { describe, expect, it } from "vitest";
import { buildDailyCron, buildWeeklyCron, parseCronPreset, parseTimeField } from "@/ui/schedule/cronPresets";

describe("cronPresets", () => {
  it("builds daily and weekly expressions", () => {
    expect(buildDailyCron(6, 30)).toBe("30 6 * * *");
    expect(buildWeeklyCron(9, 0, [1, 3, 5])).toBe("0 9 * * 1,3,5");
  });

  it("parses daily and weekly presets", () => {
    expect(parseCronPreset("30 6 * * *").kind).toBe("daily");
    expect(parseCronPreset("0 9 * * 1,3").kind).toBe("weekly");
    expect(parseCronPreset("0 9 1 * *").kind).toBe("custom");
  });

  it("parses time fields", () => {
    expect(parseTimeField("06:30")).toEqual({ hour: 6, minute: 30 });
    expect(parseTimeField("bad")).toBeNull();
  });
});
