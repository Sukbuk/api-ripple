import { ThemeProvider, type Density, type ThemeName } from "@adsk/weave-shadcn";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { api, putJson } from "@/api/client";
import {
  DEFAULT_THEME_PREFS,
  PREF_KEY,
  parseThemePrefs,
  persistThemePrefs,
  readStoredThemePrefs,
  resolveThemeName,
  STORAGE_KEY,
  type BrandChoice,
  type DarkColorPalette,
  type AppearanceMode,
  type SchemeFamily,
  type ThemePrefs,
} from "@/theme/themePrefs";

type ThemePrefsContextValue = {
  prefs: ThemePrefs;
  themeName: ThemeName;
  setAppearance: (appearance: AppearanceMode) => void;
  setDarkColor: (darkColor: DarkColorPalette) => void;
  setDensity: (density: Density) => void;
  setFamily: (family: SchemeFamily) => void;
  setBrand: (brand: BrandChoice) => void;
  setPrefs: (prefs: ThemePrefs) => void;
};

const ThemePrefsContext = createContext<ThemePrefsContextValue | null>(null);

export function useThemePrefs(): ThemePrefsContextValue {
  const ctx = useContext(ThemePrefsContext);
  if (!ctx) {
    throw new Error("useThemePrefs must be used within AppThemeProvider");
  }
  return ctx;
}

export default function AppThemeProvider({ children }: { children: ReactNode }) {
  const [prefs, setPrefsState] = useState<ThemePrefs>(() => readStoredThemePrefs());
  const [prefersDark, setPrefersDark] = useState(() =>
    window.matchMedia("(prefers-color-scheme: dark)").matches,
  );

  useEffect(() => {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw?.startsWith("{")) return;
    void api<{ value?: unknown }>(`/api/ui-prefs/${PREF_KEY}`)
      .then((res) => {
        const remote = parseThemePrefs(res.value);
        if (remote) setPrefsState(remote);
      })
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    if (prefs.appearance !== "system") return undefined;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => setPrefersDark(mq.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, [prefs.appearance]);

  const themeName = useMemo(
    () => resolveThemeName(prefs, prefersDark),
    [prefs, prefersDark],
  );

  const setPrefs = useCallback((next: ThemePrefs) => {
    setPrefsState(next);
    persistThemePrefs(next);
    void putJson(`/api/ui-prefs/${PREF_KEY}`, { value: next }).catch(() => undefined);
  }, []);

  const setAppearance = useCallback(
    (appearance: AppearanceMode) => {
      setPrefs({ ...prefs, appearance });
    },
    [prefs, setPrefs],
  );

  const setDarkColor = useCallback(
    (darkColor: DarkColorPalette) => {
      setPrefs({ ...prefs, darkColor });
    },
    [prefs, setPrefs],
  );

  const setDensity = useCallback(
    (density: Density) => {
      setPrefs({ ...prefs, density });
    },
    [prefs, setPrefs],
  );

  const setFamily = useCallback(
    (family: SchemeFamily) => {
      setPrefs({ ...prefs, family });
    },
    [prefs, setPrefs],
  );

  const setBrand = useCallback(
    (brand: BrandChoice) => {
      setPrefs({ ...prefs, brand });
    },
    [prefs, setPrefs],
  );

  useEffect(() => {
    document.documentElement.dataset.appearance = prefs.appearance;
  }, [prefs.appearance]);

  useEffect(() => {
    document.documentElement.dataset.density = prefs.density;
  }, [prefs.density]);

  const contextValue = useMemo(
    () => ({
      prefs,
      themeName,
      setAppearance,
      setDarkColor,
      setDensity,
      setFamily,
      setBrand,
      setPrefs,
    }),
    [prefs, themeName, setAppearance, setDarkColor, setDensity, setFamily, setBrand, setPrefs],
  );

  return (
    <ThemePrefsContext.Provider value={contextValue}>
      <ThemeProvider
        theme={themeName}
        brand={prefs.brand}
        onThemeChange={() => undefined}
        applyToDocument
      >
        {children}
      </ThemeProvider>
    </ThemePrefsContext.Provider>
  );
}

export { DEFAULT_THEME_PREFS, PREF_KEY, STORAGE_KEY };
