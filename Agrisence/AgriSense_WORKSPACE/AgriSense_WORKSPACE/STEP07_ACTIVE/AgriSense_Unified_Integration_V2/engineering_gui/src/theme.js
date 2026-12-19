/**
 * Light/dark theme control.
 *
 * The stored preference lives in sessionStorage only, so a reload inside a
 * session keeps the choice while the fixture data stays session-local.
 */

export const THEMES = Object.freeze({ light: "light", dark: "dark" });

export const THEME_MESSAGES = Object.freeze({
  light: { en: "Light", ar: "فاتح" },
  dark: { en: "Dark", ar: "داكن" }
});

export function preferredTheme() {
  if (typeof window === "undefined" || !window.matchMedia) return THEMES.light;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? THEMES.dark : THEMES.light;
}

export function readStoredTheme(storage = globalThis.sessionStorage ?? null) {
  try {
    const stored = storage?.getItem("agrisense.theme");
    return stored === THEMES.dark || stored === THEMES.light ? stored : null;
  } catch {
    return null;
  }
}

export function applyTheme(theme, { persist = true, storage = globalThis.sessionStorage ?? null } = {}) {
  if (!THEMES[theme]) throw new Error(`unsupported theme: ${theme}`);
  if (typeof document !== "undefined") {
    document.documentElement.dataset.theme = theme;
  }
  if (persist && storage) {
    try { storage.setItem("agrisense.theme", theme); } catch { /* ignore */ }
  }
  return theme;
}

export class ThemeController {
  #theme;
  #storage;
  constructor(initial, storage = globalThis.sessionStorage ?? null) {
    this.#theme = THEMES[initial] ?? THEMES.light;
    this.#storage = storage;
  }
  get theme() { return this.#theme; }
  toggle() {
    const next = this.#theme === THEMES.dark ? THEMES.light : THEMES.dark;
    this.#theme = applyTheme(next, { storage: this.#storage });
    return next;
  }
  set(theme) {
    this.#theme = applyTheme(theme, { storage: this.#storage });
    return this.#theme;
  }
  label(locale = "en") { return THEME_MESSAGES[this.#theme][locale] ?? THEME_MESSAGES[this.#theme].en; }
}
