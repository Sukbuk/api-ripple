import { describe, expect, it } from "vitest";
import {
  DEFAULT_THEME_PREFS,
  isDarkThemeName,
  parseThemePrefs,
  resolveThemeName,
  themeNameToDocumentClass,
} from "@/theme/themePrefs";

describe("themePrefs", () => {
  it("resolves light appearance", () => {
    expect(
      resolveThemeName({ appearance: "light", darkColor: "gray", density: "high" }, false),
    ).toBe("light-gray-high");
  });

  it("resolves dark blue with density", () => {
    expect(
      resolveThemeName({ appearance: "dark", darkColor: "blue", density: "low" }, true),
    ).toBe("dark-blue-low");
  });

  it("resolves system from prefersDark", () => {
    expect(resolveThemeName(DEFAULT_THEME_PREFS, false)).toBe("light-gray-medium");
    expect(resolveThemeName(DEFAULT_THEME_PREFS, true)).toBe("dark-gray-medium");
  });

  it("parses stored prefs object", () => {
    const parsed = parseThemePrefs({
      appearance: "dark",
      darkColor: "blue",
      density: "medium",
    });
    expect(parsed).toEqual({
      appearance: "dark",
      darkColor: "blue",
      density: "medium",
    });
  });

  it("maps theme name to document class", () => {
    expect(themeNameToDocumentClass("dark-gray-medium")).toBe("hig-dark-gray-medium");
    expect(isDarkThemeName("dark-gray-medium")).toBe(true);
    expect(isDarkThemeName("light-gray-medium")).toBe(false);
  });
});
