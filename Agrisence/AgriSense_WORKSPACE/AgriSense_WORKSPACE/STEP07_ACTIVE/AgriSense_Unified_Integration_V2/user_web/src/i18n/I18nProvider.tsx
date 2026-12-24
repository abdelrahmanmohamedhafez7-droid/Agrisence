import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { DIRECTION, INTL_LOCALE, LOCALES, translate } from "./catalogue";
import type { Locale, MessageKey } from "./catalogue";

/**
 * Language is a *preference*, and the only place it is written is this browser's own
 * localStorage. It is never sent to the service, and the service never decides it: a
 * session's language is a display choice, not an authority.
 */
const STORAGE_KEY = "agrisense.notebook.locale";

function readStoredLocale(): Locale | null {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (raw && (LOCALES as readonly string[]).includes(raw)) return raw as Locale;
  } catch {
    /* a browser with storage disabled still gets a working notebook */
  }
  return null;
}

function browserLocale(): Locale {
  const languages = navigator.languages?.length ? navigator.languages : [navigator.language];
  return languages.some((tag) => tag?.toLowerCase().startsWith("ar")) ? "ar" : "en";
}

type I18nValue = {
  locale: Locale;
  dir: "ltr" | "rtl";
  setLocale: (locale: Locale) => void;
  t: (key: MessageKey, vars?: Record<string, string | number>) => string;
  formatNumber: (value: number, options?: Intl.NumberFormatOptions) => string;
  formatDateTime: (iso: string | null | undefined) => string;
};

const I18nContext = createContext<I18nValue | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>(() => readStoredLocale() ?? browserLocale());
  const dir = DIRECTION[locale];

  useEffect(() => {
    const root = document.documentElement;
    root.lang = locale;
    root.dir = dir;
    // The tab, a bookmark and a screen reader name the page by this.
    document.title = translate(locale, "brand.title");
  }, [locale, dir]);

  const setLocale = useCallback((next: Locale) => {
    setLocaleState(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      /* preference is best-effort; the interface still switches */
    }
  }, []);

  const value = useMemo<I18nValue>(() => ({
    locale,
    dir,
    setLocale,
    t: (key, vars) => translate(locale, key, vars),
    formatNumber: (value, options) => new Intl.NumberFormat(INTL_LOCALE[locale], options).format(value),
    formatDateTime: (iso) => {
      if (!iso) return "—";
      const date = new Date(iso);
      if (Number.isNaN(date.getTime())) return "—";
      return new Intl.DateTimeFormat(INTL_LOCALE[locale], {
        dateStyle: "medium",
        timeStyle: "short"
      }).format(date);
    }
  }), [locale, dir, setLocale]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nValue {
  const value = useContext(I18nContext);
  if (!value) throw new Error("useI18n must be used inside I18nProvider");
  return value;
}
