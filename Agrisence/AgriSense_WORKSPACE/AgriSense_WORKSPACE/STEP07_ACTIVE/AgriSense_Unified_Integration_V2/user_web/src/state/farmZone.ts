import { useMemo } from "react";
import { useI18n } from "../i18n/I18nProvider";
import { INTL_LOCALE } from "../i18n/catalogue";
import { knownZone, zoneName } from "./places";

type Moment = string | number | null | undefined;
type Style = Intl.DateTimeFormatOptions;
const DAY_AND_TIME: Style = { dateStyle: "medium", timeStyle: "short" };
/** Set apart, so that a Latin zone name does not turn an Arabic line around. */
const apart = (text: string) => `\u2068${text}\u2069`;

/**
 * Writes moments in the farm's own time and names that zone. The device's zone is never used: a farm
 * without a usable zone gets UTC, marked as such, and the reader is told that the farm's is not known.
 * This only writes text. The moment itself is not changed.
 *
 * `zone` is the zone on the farm's record, null when the record has none or could not be read, and
 * undefined while it is still being read: then it is UTC, marked, and nothing is said about the farm.
 */
export function useFarmZone(zone: string | null | undefined, practice = false) {
  const { t, locale } = useI18n();
  return useMemo(() => {
    const own = knownZone(zone);
    const name = own ? t("time.name", { zone: apart(zoneName(own, locale)) })
      : zone === undefined ? t("time.name.utc") : t(practice ? "time.name.practice" : "time.name.none");
    /** Only for a place where `name` or `line` stands beside it. */
    const bare = (at: Moment, style: Style = DAY_AND_TIME): string => {
      const moment = new Date(at ?? NaN);
      return Number.isNaN(moment.getTime()) ? "—" : new Intl.DateTimeFormat(INTL_LOCALE[locale], { ...style, timeZone: own ?? "UTC" }).format(moment);
    };
    const when = (at: Moment, style?: Style): string => {
      const time = bare(at, style);
      return time === "—" ? time : own ? t("time.at", { time, name }) : t("time.at.utc", { time, name });
    };
    return { when, bare, name, line: t("time.line", { name }), known: own !== null };
  }, [locale, practice, t, zone]);
}
export type When = ReturnType<typeof useFarmZone>["when"];

/**
 * The same for a moment that belongs to the account and to no farm, such as the end of the session:
 * the viewer's own zone, named as this device's. A device that gives no usable zone gets UTC, marked.
 */
export function useDeviceTime(): (at: Moment) => string {
  const { t, locale } = useI18n();
  return (at) => {
    const moment = new Date(at ?? NaN);
    if (Number.isNaN(moment.getTime())) return "—";
    const said = Intl.DateTimeFormat().resolvedOptions().timeZone;
    // Some browsers answer this when they could not find out.
    const own = said === "Etc/Unknown" ? null : knownZone(said);
    const time = new Intl.DateTimeFormat(INTL_LOCALE[locale], { ...DAY_AND_TIME, timeZone: own ?? "UTC" }).format(moment);
    return own ? t("time.device", { time, zone: apart(zoneName(own, locale)) }) : t("time.device.none", { time });
  };
}
