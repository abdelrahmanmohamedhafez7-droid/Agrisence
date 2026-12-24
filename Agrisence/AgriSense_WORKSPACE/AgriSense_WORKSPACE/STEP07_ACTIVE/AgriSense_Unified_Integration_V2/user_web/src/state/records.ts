/**
 * One reading of everything the farm recorded about one plot in one period.
 *
 * The report and the history are written from the same reading, so they cannot say different things
 * about the same plot. Every part keeps its own answer: a part that was refused or could not be
 * read stays a failure, and the others stand. It only uses reads the farm already authorises.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { Result } from "../api/client";
import type {
  AlertView, CaptureHistoryRow, CaptureHistoryView, CropSessionView, FarmRecordView, IrrigationStatusView,
  ObservationHistoryView, PlotRecordView, PumpOperationView, VentilationStatusView
} from "../api/contract";
import { knownZone } from "./places";
import { orderReadings } from "./history";
import { spanOf, within } from "./period";
import type { Period, Span } from "./period";
import type { KeptJourney } from "./lastJourney";

/** The most rows the bridge passes on for one plot. A list this long may go on, and says so. */
export const MOST_WATERINGS = 200;
export const MOST_PHOTOS = 100;

export type Season = { id: string; crop: string | null; from: string; to: string | null };
export type Records = {
  at: string;
  farm: string; plot: string;
  period: Period; span: Span; zone: string;
  /** False when the farm names no usable time zone and this device's own is used instead. */
  zoneKnown: boolean;
  record: Result<FarmRecordView | null>;
  seasons: Result<{ cropSessions: CropSessionView[] }>;
  water: Result<IrrigationStatusView>;
  windows: Record<"a" | "b", Result<VentilationStatusView>>;
  photos: Result<CaptureHistoryView>;
  readings: Result<ObservationHistoryView>;
  alerts: Result<{ alerts: AlertView[] }>;
};

/**
 * The farm's timestamps, in whatever unit it recorded them: G01 stores epoch seconds, G03 and G04
 * record ISO instants. Anything below 1e11 is seconds.
 */
export function asInstant(value: string | number | null | undefined): string | null {
  if (value === null || value === undefined || value === "") return null;
  if (typeof value === "string" && /[T:-]/.test(value)) {
    const parsed = new Date(value);
    return Number.isNaN(parsed.getTime()) ? null : parsed.toISOString();
  }
  const number = Number(value);
  if (!Number.isFinite(number) || number <= 0) return null;
  return new Date(number < 1e11 ? number * 1000 : number).toISOString();
}

/** Null when the session ended while this was being read: there is no reader to write it for. */
async function readRecords(farm: string, plot: string, period: Period): Promise<Records | null> {
  const place = { farm, plot };
  // The farm's own time zone decides where its days begin, so its record comes first.
  const farms = await api.farms();
  const record: Records["record"] = farms.state === "ok"
    ? { state: "ok", data: (farms.data.farms ?? []).find((entry) => entry.farm === farm) ?? null } : farms;
  const named = record.state === "ok" ? record.data?.timezone : null;
  // It also decides where the chosen days begin, and so what is asked. The pages say whose zone it is.
  const zone = knownZone(named) ?? Intl.DateTimeFormat().resolvedOptions().timeZone;
  const span = spanOf(period, Date.now(), zone);
  const [seasons, water, a, b, photos, readings, alerts] = await Promise.all([
    api.cropSessions(place), api.irrigationStatus(place, undefined, MOST_WATERINGS), api.ventilationStatus(place, "a"),
    api.ventilationStatus(place, "b"), api.captureHistory(place, MOST_PHOTOS), api.observations(place, span), api.alerts(place)
  ]);
  if ([farms, seasons, water, a, b, photos, readings, alerts].some((entry) => entry.state === "unauthenticated")) return null;
  return { at: new Date().toISOString(), farm, plot, period, span, zone, zoneKnown: Boolean(named) && zone === named, record, seasons, water, windows: { a, b }, photos, readings, alerts };
}

/**
 * The newest reading for exactly this account, plot and period. `key` holds all three; a reply to an
 * older question is dropped, and nothing read under another key is returned, not even once.
 */
export function useRecords(key: string, farm: string, plot: string, period: Period, ended: () => void):
  { records: Records | null; reading: boolean; again: () => void } {
  const [state, setState] = useState<{ key: string; records: Records } | null>(null);
  const [round, setRound] = useState(0);
  const [reading, setReading] = useState(true);
  const latest = useRef({ period, ended });
  latest.current = { period, ended };
  useEffect(() => {
    let gone = false;
    setReading(true);
    void readRecords(farm, plot, latest.current.period).then((records) => {
      if (gone) return;
      setReading(false);
      if (records) setState({ key, records }); else latest.current.ended();
    });
    return () => { gone = true; };
  }, [key, farm, plot, round]);
  return { records: state?.key === key ? state.records : null, reading, again: useCallback(() => setRound((value) => value + 1), []) };
}

/* ------------------------------------------------------------ what the reading says */

export const plotOf = (records: Records): PlotRecordView | null =>
  (records.record.state === "ok" ? records.record.data?.plots?.find((entry) => entry.plot === records.plot) : null) ?? null;

/** This plot's crop seasons, oldest first. A season with no recorded start is not placed in time. */
export function seasonsOf(records: Records): Season[] {
  if (records.seasons.state !== "ok") return [];
  return (records.seasons.data.cropSessions ?? []).filter((entry) => entry.farm === records.farm && entry.plot === records.plot)
    .flatMap((entry) => {
      const from = asInstant(entry.startedAt);
      const to = asInstant(entry.endedAt);
      // An ended season whose end was not recorded cannot be said to cover any day after its start.
      return from ? [{ id: entry.cropSessionId, crop: entry.crop, from, to: entry.status === "ACTIVE" ? null : to ?? from }] : [];
    }).sort((one, two) => Date.parse(one.from) - Date.parse(two.from));
}

export const seasonsIn = (seasons: Season[], span: Span): Season[] => seasons.filter((season) =>
  Date.parse(season.from) <= Date.parse(span.to) && (season.to === null || Date.parse(season.to) >= Date.parse(span.from)));

/** The season a moment belongs to: the one that had begun last and had not ended. */
export const seasonAt = (seasons: Season[], at: string): Season | null => seasons.filter((season) =>
  Date.parse(season.from) <= Date.parse(at) && (season.to === null || Date.parse(at) <= Date.parse(season.to))).pop() ?? null;

export type Scope = {
  /** The season the document is about, or null when the period holds none. */
  season: Season | null;
  /** The part of the period the document covers: the whole of it, or only its one season. */
  span: Span;
  /** The seasons a reader can choose between. */
  choices: Season[];
  /** True when the period was narrowed to one season. */
  narrowed: boolean;
};

/**
 * One document is about one season at most. A period with several seasons in it is narrowed to one:
 * the reader's choice, or the newest. A period with one season keeps the days before it began.
 */
export function scopeOf(records: Records, wanted: string | null): Scope {
  const choices = seasonsIn(seasonsOf(records), records.span);
  const chosen = choices.find((entry) => entry.id === wanted) ?? null;
  const season = chosen ?? choices[choices.length - 1] ?? null;
  if (!season || (!chosen && choices.length < 2)) return { season, span: records.span, choices, narrowed: false };
  const later = (one: string, two: string) => (Date.parse(one) > Date.parse(two) ? one : two);
  const from = later(season.from, records.span.from);
  const to = season.to && Date.parse(season.to) < Date.parse(records.span.to) ? season.to : records.span.to;
  return { season, span: { from, to }, choices, narrowed: from !== records.span.from || to !== records.span.to };
}

export const wateringsIn = (data: IrrigationStatusView, span: Span): PumpOperationView[] =>
  (data.history ?? []).filter((row) => within(asInstant(row.createdAtUtc), span));

/** The list was cut before it reached the beginning of the period, so older waterings are missing. */
export const wateringsCut = (data: IrrigationStatusView, span: Span): boolean => {
  const rows = data.history ?? [];
  const oldest = asInstant(rows[rows.length - 1]?.createdAtUtc);
  return data.operationsRead !== false && (data.operationCount ?? 0) > rows.length && (oldest === null || Date.parse(oldest) >= Date.parse(span.from));
};

export const photosIn = (data: CaptureHistoryView, span: Span): CaptureHistoryRow[] =>
  (data.captures ?? []).filter((row) => within(row.admittedAtUtc, span));
export const photosCut = (data: CaptureHistoryView, span: Span): boolean => {
  const rows = data.captures ?? [];
  return rows.length >= MOST_PHOTOS && within(rows[rows.length - 1]?.admittedAtUtc ?? null, { from: span.from, to: "9999-12-31T00:00:00Z" });
};

/** An alert is about the period when it was raised or still seen in it, or was open through it. */
export const alertsIn = (alerts: AlertView[] | undefined, span: Span): AlertView[] => (alerts ?? []).filter((alert) => {
  const first = asInstant(alert.firstSeenUtc);
  if (first === null) return true; // an alert with no time is never quietly dropped
  if (Date.parse(first) >= Date.parse(span.to) + 1000) return false;
  const last = asInstant(alert.resolvedUtc) ?? (alert.state === "RESOLVED" ? asInstant(alert.lastSeenUtc) : null);
  return last === null || Date.parse(last) >= Date.parse(span.from);
});

/** The readings of the covered part only, in order, one row for one instant. */
export function readingsIn(data: ObservationHistoryView, span: Span): ObservationHistoryView {
  const points = orderReadings((data.points ?? []).filter((point) => within(point.observedAtUtc, span)));
  return { ...data, points, count: points.length };
}

export const answersIn = (kept: KeptJourney[], span: Span): KeptJourney[] => kept.filter((entry) => within(entry.binding.savedAt, span));

/** A part of the document that is not all there, and why. */
export type Gap = { part: "place" | "seasons" | "readings" | "water" | "windowA" | "windowB" | "photos" | "alerts";
                    why: "denied" | "unread" | "cut" };

/** Everything that was asked for and did not arrive whole. An empty list is the only "complete". */
export function gapsOf(records: Records, span: Span): Gap[] {
  const gaps: Gap[] = [];
  const read = (part: Gap["part"], result: Result<unknown>) => {
    if (result.state === "ok") return true;
    gaps.push({ part, why: result.state === "denied" ? "denied" : "unread" });
    return false;
  };
  read("place", records.record);
  read("seasons", records.seasons);
  if (read("readings", records.readings) && records.readings.state === "ok" && records.readings.data.readTo) gaps.push({ part: "readings", why: "cut" });
  if (read("water", records.water) && records.water.state === "ok") {
    if (records.water.data.operationsRead === false) gaps.push({ part: "water", why: "unread" });
    else if (wateringsCut(records.water.data, span)) gaps.push({ part: "water", why: "cut" });
  }
  if (plotOf(records)?.environment !== "open_field") {
    read("windowA", records.windows.a);
    read("windowB", records.windows.b);
  }
  if (read("photos", records.photos) && records.photos.state === "ok" && photosCut(records.photos.data, span)) gaps.push({ part: "photos", why: "cut" });
  read("alerts", records.alerts);
  return gaps;
}
