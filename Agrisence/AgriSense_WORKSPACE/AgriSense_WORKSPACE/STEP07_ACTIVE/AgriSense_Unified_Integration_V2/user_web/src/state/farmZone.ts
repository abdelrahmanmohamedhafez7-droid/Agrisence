import { useCallback } from "react";
import { knownZone } from "../components/Chart";
import { useI18n } from "../i18n/I18nProvider";
import { INTL_LOCALE } from "../i18n/catalogue";
import { zoneName } from "./places";

/**
 * Writes a moment in the farm's own time and names that zone. The device's zone is never used: a farm
 * without a usable zone gets UTC, marked as such, and the reader is told that the farm's is not known.
 * This only writes text. The moment itself is not changed.
 */
export function useFarmZone(zone: string | null | undefined) {
  const { t, locale } = useI18n();
  return useCallback((at: string | number | null | undefined, style: Intl.DateTimeFormatOptions = { dateStyle: "medium", timeStyle: "short" }): string => {
    const moment = new Date(at ?? NaN);
    if (Number.isNaN(moment.getTime())) return "—";
    const own = knownZone(zone);
    const time = new Intl.DateTimeFormat(INTL_LOCALE[locale], { ...style, timeZone: own ?? "UTC" }).format(moment);
    // Set apart, so that a Latin zone name does not turn an Arabic line around.
    return own ? t("sim.time", { time, zone: `\u2068${zoneName(own, locale)}\u2069` }) : t("sim.time.noZone", { time });
  }, [locale, t, zone]);
}
