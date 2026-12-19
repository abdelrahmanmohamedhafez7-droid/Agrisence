import { useEffect, useState } from "react";
import { usePreferences } from "./Preferences";

/**
 * Resolving "system" honestly: the notebook asks the media query, listens for a change,
 * and reports what the page is *actually* rendering with. Nothing guesses.
 */
export function useTheme() {
  const { theme } = usePreferences();
  const [systemDark, setSystemDark] = useState<boolean>(() =>
    window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false);

  useEffect(() => {
    const query = window.matchMedia?.("(prefers-color-scheme: dark)");
    if (!query) return undefined;
    const listener = (event: MediaQueryListEvent) => setSystemDark(event.matches);
    query.addEventListener("change", listener);
    return () => query.removeEventListener("change", listener);
  }, []);

  const resolved: "light" | "dark" = theme === "system" ? (systemDark ? "dark" : "light") : theme;
  return { choice: theme, resolved };
}
