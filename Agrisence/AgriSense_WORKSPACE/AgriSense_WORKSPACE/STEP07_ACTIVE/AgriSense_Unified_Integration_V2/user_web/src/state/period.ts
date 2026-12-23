/**
 * The time a report or a history is about.
 *
 * A choice ("last 7 days", or two dates) becomes two instants once, when the farm is read, and the
 * document keeps those two instants. Dates are the farm's own days, in the farm's time zone.
 */
export type Preset = "24h" | "7d" | "30d";
export type Period = { kind: Preset } | { kind: "dates"; from: string; to: string };
/** Two instants, both included. */
export type Span = { from: string; to: string };

export const PRESETS: readonly Preset[] = ["24h", "7d", "30d"];
export const DEFAULT_PERIOD: Period = { kind: "7d" };
const DAY = 86_400_000;
/** The farm answers a range of readings up to this long. */
export const LONGEST_DAYS = 31;
const HOURS: Record<Preset, number> = { "24h": 24, "7d": 7 * 24, "30d": 30 * 24 };
const DATE = /^\d{4}-\d{2}-\d{2}$/;

const iso = (at: number) => new Date(Math.floor(at / 1000) * 1000).toISOString().replace(".000Z", "Z");
const real = (date: string) => DATE.test(date) && !Number.isNaN(Date.parse(`${date}T00:00:00Z`))
  && new Date(`${date}T00:00:00Z`).toISOString().startsWith(date);

/** The calendar day at the farm, as `2026-12-20`. */
export function dayOf(at: number, zone: string | undefined): string {
  const parts = new Intl.DateTimeFormat("en-US", { timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(at);
  const of = (type: string) => parts.find((part) => part.type === type)!.value;
  return `${of("year")}-${of("month")}-${of("day")}`;
}

/** How far the farm's clock is ahead of UTC at one instant, in milliseconds. */
function ahead(at: number, zone: string | undefined): number {
  const parts = new Intl.DateTimeFormat("en-US", { timeZone: zone, hourCycle: "h23", year: "numeric", month: "numeric",
    day: "numeric", hour: "numeric", minute: "numeric", second: "numeric" }).formatToParts(at);
  const of = (type: string) => Number(parts.find((part) => part.type === type)!.value);
  return Date.UTC(of("year"), of("month") - 1, of("day"), of("hour"), of("minute"), of("second")) - Math.floor(at / 1000) * 1000;
}

/** When a day begins at the farm. Where the clock skips midnight, it is the first moment that exists. */
export function dayStart(date: string, zone: string | undefined): number {
  const midnight = Date.parse(`${date}T00:00:00Z`);
  let at = midnight - ahead(midnight, zone);
  at = midnight - ahead(at, zone);
  // A skipped midnight lands on the day before. Its first real moment is one skipped hour later.
  return dayOf(at, zone) < date ? at + 3_600_000 : at;
}

const nextDay = (date: string) => new Date(Date.parse(`${date}T00:00:00Z`) + DAY).toISOString().slice(0, 10);

/** Why two dates cannot be a period, or null when they can. */
export function wrongDates(from: string, to: string, today: string): "missing" | "order" | "future" | "long" | null {
  if (!real(from) || !real(to)) return "missing";
  if (from > to) return "order";
  if (to > today) return "future";
  return (Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / DAY + 1 > LONGEST_DAYS ? "long" : null;
}

/** The two instants of a choice. The end is never after now: nothing was recorded later than that. */
export function spanOf(period: Period, now: number, zone: string | undefined): Span {
  if (period.kind !== "dates") return { from: iso(now - HOURS[period.kind] * 3_600_000), to: iso(now) };
  const from = dayStart(period.from, zone);
  const end = Math.min(dayStart(nextDay(period.to), zone) - 1000, now);
  // 31 days with a clock change in them can be an hour longer than the farm's longest range.
  return { from: iso(Math.max(from, end - LONGEST_DAYS * DAY)), to: iso(Math.max(from, end)) };
}

export const within = (at: string | null, span: Span): boolean => {
  const time = at === null ? NaN : Date.parse(at);
  return time >= Date.parse(span.from) && time < Date.parse(span.to) + 1000;
};

/** The choice in the page address, so that a refresh or a bookmark asks for the same thing. */
export function periodIn(search: string): Period {
  const params = new URLSearchParams(search);
  const from = params.get("from") ?? "", to = params.get("to") ?? "";
  if (real(from) && real(to) && from <= to && wrongDates(from, to, "9999-12-31") === null) return { kind: "dates", from, to };
  const kind = params.get("period") as Preset;
  return PRESETS.includes(kind) ? { kind } : DEFAULT_PERIOD;
}

export function keepPeriod(period: Period, season: string | null): void {
  const params = new URLSearchParams(period.kind === "dates" ? { from: period.from, to: period.to } : { period: period.kind });
  if (season) params.set("season", season);
  window.history.replaceState(window.history.state, "", `${window.location.pathname}?${params}`);
}
