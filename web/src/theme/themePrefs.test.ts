import { describe, expect, it } from "vitest";
import {
  DEFAULT_THEME_PREFS,
  isDarkThemeName,
  parseThemePrefs,
  resolveThemeName,
  themeNameToDocumentClass,
  type ThemePrefs,
} from "@/theme/themePrefs";

const hig = (over: Partial<ThemePrefs>): ThemePrefs => ({
  ...DEFAULT_THEME_PREFS,
  family: "hig",
  brand: "hig",
  ...over,
});

describe("themePrefs", () => {
  it("follows the OS with ADSK Light and ADSK Black by default", () => {
    expect(resolveThemeName(DEFAULT_THEME_PREFS, false)).toBe("adsk-light-medium");
    expect(resolveThemeName(DEFAULT_THEME_PREFS, true)).toBe("adsk-black-medium");
  });

  it("ignores the dark palette choice in the ADSK family", () => {
    expect(
      resolveThemeName({ ...DEFAULT_THEME_PREFS, appearance: "dark", darkColor: "blue" }, false),
    ).toBe("adsk-black-medium");
  });

  it("resolves explicit appearance regardless of the OS", () => {
    expect(resolveThemeName({ ...DEFAULT_THEME_PREFS, appearance: "light" }, true)).toBe(
      "adsk-light-medium",
    );
  });

  it("still resolves the HIG schemes", () => {
    expect(resolveThemeName(hig({ appearance: "light", density: "high" }), false)).toBe(
      "light-gray-high",
    );
    expect(resolveThemeName(hig({ appearance: "dark", darkColor: "blue", density: "low" }), true)).toBe(
      "dark-blue-low",
    );
    expect(resolveThemeName(hig({}), true)).toBe("dark-gray-medium");
  });

  it("gives prefs stored before v4 the new defaults", () => {
    expect(
      parseThemePrefs({ appearance: "dark", darkColor: "blue", density: "medium" }),
    ).toEqual({ ...DEFAULT_THEME_PREFS, appearance: "dark", darkColor: "blue" });
  });

  it("keeps an explicit HIG choice", () => {
    expect(
      parseThemePrefs({
        appearance: "light",
        darkColor: "gray",
        density: "low",
        family: "hig",
        brand: "hig",
      }),
    ).toEqual({ appearance: "light", darkColor: "gray", density: "low", family: "hig", brand: "hig" });
  });

  it("rejects malformed prefs", () => {
    expect(parseThemePrefs({ appearance: "neon" })).toBeNull();
    expect(parseThemePrefs(null)).toBeNull();
  });

  it("maps theme name to document class and darkness", () => {
    expect(themeNameToDocumentClass("adsk-black-medium")).toBe("hig-adsk-black-medium");
    expect(isDarkThemeName("dark-gray-medium")).toBe(true);
    expect(isDarkThemeName("adsk-black-high")).toBe(true);
    expect(isDarkThemeName("adsk-light-high")).toBe(false);
    expect(isDarkThemeName("light-gray-medium")).toBe(false);
  });
});
