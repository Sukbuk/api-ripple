import { STORAGE_KEYS } from "@/brand";
import type { Density, ThemeName } from "@adsk/weave-shadcn";

export const STORAGE_KEY = STORAGE_KEYS.theme.key;
export const PREF_KEY = "theme";

export type AppearanceMode = "light" | "dark" | "system";
export type DarkColorPalette = "gray" | "blue";

export interface ThemePrefs {
  appearance: AppearanceMode;
  darkColor: DarkColorPalette;
  density: Density;
}

export const DEFAULT_THEME_PREFS: ThemePrefs = {
  appearance: "system",
  darkColor: "gray",
  density: "medium",
};

function isDensity(value: unknown): value is Density {
  return value === "low" || value === "medium" || value === "high";
}

function isAppearance(value: unknown): value is AppearanceMode {
  return value === "light" || value === "dark" || value === "system";
}

function isDarkColor(value: unknown): value is DarkColorPalette {
  return value === "gray" || value === "blue";
}

export function parseThemePrefs(raw: unknown): ThemePrefs | null {
  if (!raw || typeof raw !== "object") return null;
  const o = raw as Record<string, unknown>;
  if (!isAppearance(o.appearance) || !isDarkColor(o.darkColor) || !isDensity(o.density)) {
    return null;
  }
  return { appearance: o.appearance, darkColor: o.darkColor, density: o.density };
}

/** Legacy localStorage values from the first theme switcher. */
function migrateLegacyThemeValue(raw: string): ThemePrefs {
  if (raw === "system") return { ...DEFAULT_THEME_PREFS, appearance: "system" };
  if (raw === "light-gray-medium") {
    return { appearance: "light", darkColor: "gray", density: "medium" };
  }
  if (raw === "dark-gray-medium") {
    return { appearance: "dark", darkColor: "gray", density: "medium" };
  }
  return DEFAULT_THEME_PREFS;
}

export function readStoredThemePrefs(): ThemePrefs {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULT_THEME_PREFS;
    if (raw.startsWith("{")) {
      const parsed = parseThemePrefs(JSON.parse(raw));
      return parsed ?? DEFAULT_THEME_PREFS;
    }
    return migrateLegacyThemeValue(raw);
  } catch {
    return DEFAULT_THEME_PREFS;
  }
}

export function persistThemePrefs(prefs: ThemePrefs): void {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(prefs));
}

export function resolveThemeName(prefs: ThemePrefs, prefersDark = false): ThemeName {
  const { density, darkColor } = prefs;
  if (prefs.appearance === "light") {
    return `light-gray-${density}`;
  }
  const darkScheme = darkColor === "blue" ? "dark-blue" : "dark-gray";
  if (prefs.appearance === "dark") {
    return `${darkScheme}-${density}`;
  }
  if (!prefersDark) {
    return `light-gray-${density}`;
  }
  return `${darkScheme}-${density}`;
}

export function themeNameToDocumentClass(themeName: ThemeName): string {
  return `hig-${themeName}`;
}

export function isDarkThemeName(themeName: ThemeName): boolean {
  return themeName.startsWith("dark-");
}
