/**
 * What happened on one plot, in order. Pure: it only arranges what one reading of the farm brought.
 *
 * Every entry keeps the word for how far it got. A request is not a delivery, a run is not an
 * amount, and a result nobody confirmed stays uncertain however it ended.
 */
import type { AlertView, CaptureHistoryRow, PumpOperationView } from "../api/contract";
import type { KeptJourney } from "./lastJourney";
import { sourceOf } from "./history";
import type { Source } from "./history";
import { dayOf, within } from "./period";
import { alertsIn, answersIn, asInstant, photosIn, plotOf, readingsIn, seasonAt, seasonsOf, wateringsIn } from "./records";
import type { Records, Scope, Season } from "./records";

export const CATEGORIES = ["readings", "answers", "seasons", "water", "windows", "photos", "alerts"] as const;
export type Category = (typeof CATEGORIES)[number];

/** How far something got. `noted` is a plain record: nothing was asked for and nothing is pending. */
export type Stage = "noted" | "advice" | "requested" | "accepted" | "running" | "waiting" | "confirmed" | "uncertain"
  | "failed" | "cancelled" | "unknown" | "active" | "seen" | "solved";

export type Range = { feature: string; unit: string | null; low: number; high: number };
type Base = { id: string; at: string; stage: Stage; /** The season open at that moment, if the farm recorded one. */ season: Season | null };
export type Entry = Base & (
  | { kind: "readings"; source: Source; count: number; from: string; ranges: Range[] }
  | { kind: "answers"; kept: KeptJourney }
  | { kind: "seasons"; what: "started" | "ended"; of: Season }
  | { kind: "water"; operation: PumpOperationView }
  | { kind: "windows"; window: "a" | "b"; what: "set" | "confirmed" | "movement"; position: "open" | "closed" | null; status: string | null }
  | { kind: "photos"; photo: CaptureHistoryRow }
  | { kind: "alerts"; what: "raised" | "seen" | "solved"; alert: AlertView });

/** The farm records a stop a moment after the time it allowed. */
const GRACE_MS = 2_000;

/** How far a watering had got when the farm was read. A run past its time has no known result. */
export function stageOf(row: PumpOperationView, readAt: string | null): Stage {
  const uncertain = (row.uncertainMl ?? 0) > 0;
  switch (row.status) {
    case "command_created": return "requested";
    case "command_acknowledged": return "accepted";
    case "simulated_running": {
      const from = Date.parse(row.startedAtUtc ?? ""), read = Date.parse(readAt ?? "");
      const inTime = row.authorizedRunS !== null && from && read && read <= from + row.authorizedRunS * 1000 + GRACE_MS;
      return inTime ? "running" : "unknown";
    }
    case "awaiting_confirmation": return "waiting";
    case "confirmed": case "delivery_confirmed": return "confirmed";
    case "cancelled": return uncertain ? "uncertain" : "cancelled";
    case "failed": return uncertain ? "uncertain" : "failed";
    default: return "unknown";
  }
}

const MOVEMENT: Record<string, Stage> = { awaiting_ack: "requested", acknowledged: "accepted", moving: "running", result_pending: "waiting" };
/** How far an open window movement had got. */
export const movementStage = (status: string | null): Stage => MOVEMENT[status ?? ""] ?? "unknown";

const CHECK: Record<string, Stage> = { PENDING: "waiting", RETRY_PENDING: "waiting", CLAIMED_OR_RUNNING: "running", SUCCEEDED: "noted",
  INCONCLUSIVE: "uncertain", UNAVAILABLE_OR_DEGRADED: "failed", TERMINAL_FAILURE: "failed" };
/** How far the check of a stored photo got. A stored photo is not a result. */
export const photoStage = (photo: CaptureHistoryRow): Stage => (photo.jobState ? CHECK[photo.jobState] ?? "unknown" : "noted");

/** Every entry of the covered part, newest first. */
export function timelineOf(records: Records, scope: Scope, kept: KeptJourney[]): Entry[] {
  const { span } = scope;
  const seasons = seasonsOf(records);
  const at = (time: string) => seasonAt(seasons, time);
  const out: Entry[] = [];

  if (records.readings.state === "ok") {
    // Readings arrive every few minutes, so one day of one source is one entry. Sources never share one.
    const days = new Map<string, Extract<Entry, { kind: "readings" }>>();
    for (const point of readingsIn(records.readings.data, span).points) {
      for (const [feature, value] of Object.entries(point.values ?? {})) {
        if (typeof value !== "number" || !Number.isFinite(value)) continue;
        const source = sourceOf({ ...point, provenance: point.provenance ?? {} }, feature);
        const id = `readings:${dayOf(Date.parse(point.observedAtUtc), records.zone)}:${source}`;
        const day = days.get(id) ?? { id, kind: "readings", stage: "noted", at: point.observedAtUtc, from: point.observedAtUtc, season: null, source, count: 0, ranges: [] };
        if (day.at !== point.observedAtUtc || !day.count) day.count += 1;
        day.at = point.observedAtUtc;
        const unit = point.units?.[feature] ?? null;
        const range = day.ranges.find((entry) => entry.feature === feature && entry.unit === unit);
        if (range) { range.low = Math.min(range.low, value); range.high = Math.max(range.high, value); }
        else day.ranges.push({ feature, unit, low: value, high: value });
        days.set(id, day);
      }
    }
    for (const day of days.values()) out.push({ ...day, season: at(day.at) });
  }

  for (const entry of answersIn(kept, span)) {
    out.push({ id: `answers:${entry.binding.savedAt}:${entry.binding.scenario}`, kind: "answers", stage: "advice", at: entry.binding.savedAt,
               season: at(entry.binding.savedAt), kept: entry });
  }

  for (const season of seasons) {
    if (within(season.from, span)) out.push({ id: `seasons:${season.id}:from`, kind: "seasons", what: "started", stage: "noted", at: season.from, season, of: season });
    if (season.to && season.to !== season.from && within(season.to, span)) {
      out.push({ id: `seasons:${season.id}:to`, kind: "seasons", what: "ended", stage: "noted", at: season.to, season, of: season });
    }
  }

  if (records.water.state === "ok") {
    const readAt = records.water.data.readAtUtc ?? records.at;
    for (const row of wateringsIn(records.water.data, span)) {
      const time = asInstant(row.createdAtUtc)!;
      out.push({ id: `water:${row.operationId}`, kind: "water", stage: stageOf(row, readAt), at: time, season: at(time), operation: row });
    }
  }

  if (plotOf(records)?.environment !== "open_field") {
    for (const window of ["a", "b"] as const) {
      const read = records.windows[window];
      if (read.state !== "ok") continue;
      const { state, activeOperation: open } = read.data;
      const time = asInstant(state?.lastConfirmedAtUtc) ?? asInstant(state?.initializationTimestamp);
      const position = state?.reportedState === "open" || state?.reportedState === "closed" ? state.reportedState : null;
      if (time && position && state?.state !== "uninitialized" && within(time, span)) {
        out.push({ id: `windows:${window}:position`, kind: "windows", window, what: state?.lastConfirmedAtUtc ? "confirmed" : "set",
                   stage: state?.lastConfirmedAtUtc ? "confirmed" : "noted", at: time, season: at(time), position, status: null });
      }
      const began = asInstant(open?.createdAtUtc);
      if (open && began && within(began, span)) {
        out.push({ id: `windows:${window}:${open.operationId}`, kind: "windows", window, what: "movement", stage: movementStage(open.status),
                   at: began, season: at(began), position: open.desiredState === "open" || open.desiredState === "closed" ? open.desiredState : null, status: open.status });
      }
    }
  }

  if (records.photos.state === "ok") {
    for (const photo of photosIn(records.photos.data, span)) {
      out.push({ id: `photos:${photo.captureId}`, kind: "photos", stage: photoStage(photo), at: photo.admittedAtUtc!, season: at(photo.admittedAtUtc!), photo });
    }
  }

  if (records.alerts.state === "ok") {
    for (const alert of alertsIn(records.alerts.data.alerts, span)) {
      for (const [what, stage, value] of [["raised", "active", alert.firstSeenUtc], ["seen", "seen", alert.ackedUtc], ["solved", "solved", alert.resolvedUtc]] as const) {
        const time = asInstant(value);
        if (time && within(time, span)) out.push({ id: `alerts:${alert.alertId}:${what}`, kind: "alerts", what, stage, at: time, season: at(time), alert });
      }
    }
  }
  return out.sort((one, two) => Date.parse(two.at) - Date.parse(one.at) || one.id.localeCompare(two.id));
}
