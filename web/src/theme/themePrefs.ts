import { STORAGE_KEYS } from "@/brand";
import type { Density, ThemeName } from "@adsk/weave-shadcn";

export const STORAGE_KEY = STORAGE_KEYS.theme.key;
export const PREF_KEY = "theme";

export type AppearanceMode = "light" | "dark" | "system";
export type DarkColorPalette = "gray" | "blue";
/** Scheme family: ADSK Light/Black (default) or the Autodesk HIG schemes. */
export type SchemeFamily = "adsk" | "hig";
/** Accent: the APIRipple yellow (default) or weave's Autodesk blue. */
export type BrandChoice = "apiripple" | "hig";

export interface ThemePrefs {
  appearance: AppearanceMode;
  darkColor: DarkColorPalette;
  density: Density;
  family: SchemeFamily;
  brand: BrandChoice;
}

export const DEFAULT_THEME_PREFS: ThemePrefs = {
  appearance: "system",
  darkColor: "gray",
  density: "medium",
  family: "adsk",
  brand: "apiripple",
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

/** Prefs stored before v4 have no family or brand; they get the new defaults. */
export function parseThemePrefs(raw: unknown): ThemePrefs | null {
  if (!raw || typeof raw !== "object") return null;
  const o = raw as Record<string, unknown>;
  if (!isAppearance(o.appearance) || !isDarkColor(o.darkColor) || !isDensity(o.density)) {
    return null;
  }
  return {
    appearance: o.appearance,
    darkColor: o.darkColor,
    density: o.density,
    family: o.family === "hig" ? "hig" : DEFAULT_THEME_PREFS.family,
    brand: o.brand === "hig" ? "hig" : DEFAULT_THEME_PREFS.brand,
  };
}

/** Legacy localStorage values from the first theme switcher. */
function migrateLegacyThemeValue(raw: string): ThemePrefs {
  if (raw === "system") return { ...DEFAULT_THEME_PREFS, appearance: "system" };
  if (raw === "light-gray-medium") {
    return { ...DEFAULT_THEME_PREFS, appearance: "light" };
  }
  if (raw === "dark-gray-medium") {
    return { ...DEFAULT_THEME_PREFS, appearance: "dark" };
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

/**
 * ADSK family: light is ADSK Light, dark is ADSK Black (the dark palette choice does not apply).
 * HIG family: light-gray, plus dark-gray or dark-blue.
 * Keep in sync with the pre-paint script in index.html.
 */
export function resolveThemeName(prefs: ThemePrefs, prefersDark = false): ThemeName {
  const { density, darkColor, family } = prefs;
  const dark = prefs.appearance === "dark" || (prefs.appearance === "system" && prefersDark);
  if (family === "adsk") {
    return `${dark ? "adsk-black" : "adsk-light"}-${density}`;
  }
  if (!dark) return `light-gray-${density}`;
  return `${darkColor === "blue" ? "dark-blue" : "dark-gray"}-${density}`;
}

export function themeNameToDocumentClass(themeName: ThemeName): string {
  return `hig-${themeName}`;
}

export function isDarkThemeName(themeName: ThemeName): boolean {
  return themeName.startsWith("dark-") || themeName.startsWith("adsk-black-");
}
