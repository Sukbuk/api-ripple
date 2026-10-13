import { ThemeProvider } from "@adsk/weave-shadcn";
import { useCallback, useEffect, useState } from "react";
import { putJson } from "@/api/client";

const STORAGE_KEY = "tas-sync-theme";
const PREF_KEY = "theme";

export type ThemeMode = "light-gray-medium" | "dark-gray-medium" | "system";

function readStoredTheme(): ThemeMode {
  const raw = localStorage.getItem(STORAGE_KEY);
  if (raw === "light-gray-medium" || raw === "dark-gray-medium" || raw === "system") {
    return raw;
  }
  return "system";
}

function resolveTheme(mode: ThemeMode): "light-gray-medium" | "dark-gray-medium" {
  if (mode === "system") {
    return window.matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark-gray-medium"
      : "light-gray-medium";
  }
  return mode;
}

export function useThemeMode(): [ThemeMode, (mode: ThemeMode) => void] {
  const [mode, setModeState] = useState<ThemeMode>(() => readStoredTheme());

  const setMode = useCallback((next: ThemeMode) => {
    setModeState(next);
    localStorage.setItem(STORAGE_KEY, next);
    void putJson("/api/ui-prefs/theme", { value: next }).catch(() => undefined);
  }, []);

  return [mode, setMode];
}

export default function AppThemeProvider({ children }: { children: React.ReactNode }) {
  const [mode] = useThemeMode();
  const [resolved, setResolved] = useState(() => resolveTheme(mode));

  useEffect(() => {
    setResolved(resolveTheme(mode));
    if (mode !== "system") return undefined;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => setResolved(resolveTheme("system"));
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, [mode]);

  useEffect(() => {
    document.documentElement.dataset.tasTheme = mode;
  }, [mode]);

  return (
    <ThemeProvider key={resolved} defaultTheme={resolved} applyToDocument>
      {children}
    </ThemeProvider>
  );
}

export { PREF_KEY, STORAGE_KEY };
