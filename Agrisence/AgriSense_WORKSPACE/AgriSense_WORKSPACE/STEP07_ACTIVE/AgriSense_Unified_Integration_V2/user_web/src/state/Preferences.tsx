import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

export type ThemeChoice = "light" | "dark" | "system";

const THEME_KEY = "agrisense.notebook.theme";
const MOTION_KEY = "agrisense.notebook.reducedMotion";

function read(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    /* best-effort preference */
  }
}

type PreferencesValue = {
  theme: ThemeChoice;
  setTheme: (theme: ThemeChoice) => void;
  reducedMotion: boolean;
  setReducedMotion: (value: boolean) => void;
  systemPrefersReducedMotion: boolean;
};

const PreferencesContext = createContext<PreferencesValue | null>(null);

export function PreferencesProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<ThemeChoice>(() => {
    const stored = read(THEME_KEY);
    return stored === "light" || stored === "dark" || stored === "system" ? stored : "system";
  });
  const [reducedMotion, setReducedMotionState] = useState<boolean>(() => read(MOTION_KEY) === "true");
  const [systemPrefersReducedMotion, setSystemPrefersReducedMotion] = useState<boolean>(() =>
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    document.documentElement.dataset.reducedMotion = String(reducedMotion);
  }, [reducedMotion]);

  useEffect(() => {
    const query = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    if (!query) return undefined;
    const listener = (event: MediaQueryListEvent) => setSystemPrefersReducedMotion(event.matches);
    query.addEventListener("change", listener);
    return () => query.removeEventListener("change", listener);
  }, []);

  const setTheme = useCallback((next: ThemeChoice) => {
    setThemeState(next);
    write(THEME_KEY, next);
  }, []);

  const setReducedMotion = useCallback((next: boolean) => {
    setReducedMotionState(next);
    write(MOTION_KEY, String(next));
  }, []);

  const value = useMemo(() => ({
    theme, setTheme, reducedMotion, setReducedMotion, systemPrefersReducedMotion
  }), [theme, setTheme, reducedMotion, setReducedMotion, systemPrefersReducedMotion]);

  return <PreferencesContext.Provider value={value}>{children}</PreferencesContext.Provider>;
}

export function usePreferences(): PreferencesValue {
  const value = useContext(PreferencesContext);
  if (!value) throw new Error("usePreferences must be used inside PreferencesProvider");
  return value;
}
