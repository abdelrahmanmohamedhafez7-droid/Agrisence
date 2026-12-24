/**
 * The practice plot: what it is called, the limits it declares, and the two requests that carry
 * the soil moisture a reader typed.
 *
 * Both requests mean the same quantity: volumetric water content in %VWC, 0–100. Rule 1 reads it
 * as `soil_moisture`, Rule 4 as `moisturePct`. One typed value therefore goes to both.
 */
import { asking, hearFarm } from "./farmClock";
import { api } from "../api/client";
import type { Failure, Result } from "../api/client";
import type { IrrigationStatusView, PumpOperationView } from "../api/contract";
import { readNumber } from "../i18n/number";
import { dropOpening, keepOpening, newAttempt, openingAt } from "./opening";
import type { Attempt } from "./opening";

export const BENCH_FARM = "synthetic-lab";
export const BENCH_PLOT = "bench-1";
export const BENCH = { farm: BENCH_FARM, plot: BENCH_PLOT };
/**
 * The bench's own declared limits. They are this bench's numbers, not the farm's policy.
 *
 * A bench is exercised repeatedly, so its allowance is sized for a demonstration day while
 * staying finite: the farm still enforces it, the accounting still accumulates across runs,
 * and a bench that has spent its allowance is refused with the farm's own sentence.
 */
export const BENCH_LIMITS = { maxDailyMl: 5000, maxCycleMl: 1000, maxRunS: 300, flowMlPerMin: 105 };
/** The dose this bench asks for. The farm may authorise less. */
export const BENCH_DOSE_ML = 150;
/** The farm refuses moisture outside these bounds ("moisture is out of range"). */
export const MOISTURE = { min: 0, max: 100 };

/** The typed moisture as a number the farm accepts, or null. Nothing is clamped or guessed. */
/** The practice tank, unless a practice says otherwise. */
export const BENCH_TANK_PCT = 80;

export function moistureOf(text: string): number | null {
  const value = readNumber(text);
  return value !== null && value >= MOISTURE.min && value <= MOISTURE.max ? value : null;
}

export function soilBlock(moisturePct: number): Record<string, unknown> {
  return {
    timestamp: new Date().toISOString(),
    measurements: { ph: 6.4, ec: 1150, soil_moisture: moisturePct, soil_temperature: 21,
                    nitrogen: 45, phosphorus: 30, potassium: 180 }
  };
}

export function irrigationBody(moisturePct: number, tankLevelPct = BENCH_TANK_PCT): Record<string, unknown> {
  return {
    ...BENCH, stage: "vegetative", medium: "mineral_soil",
    moistureMethod: "capacitive_calibrated", moisturePct, doseMl: BENCH_DOSE_ML,
    tankLevelPct, ...BENCH_LIMITS
  };
}

/** The states in which the farm still holds a watering open. */
export const OPEN_STATES: readonly string[] =
  ["command_created", "command_acknowledged", "simulated_running", "awaiting_confirmation"];
export const isOpen = (operation: PumpOperationView): boolean => OPEN_STATES.includes(operation.status ?? "");

/** One plot, named in full. Every read, step and readback below stays on the plot it was given. */
export type Plot = { farm: string; plot: string };

/** What the farm holds for a plot now: its last watering and the day's totals. */
export type BenchRecord = { last: PumpOperationView | null; /** The newest waterings the farm listed, newest first. */ recent?: PumpOperationView[]; totals: IrrigationStatusView["accounting"]; readAtUtc: string | null };
export async function readBench(place: Plot = BENCH, signal?: AbortSignal): Promise<Result<BenchRecord>> {
  const asked = asking();
  const result = await api.irrigationStatus(place, signal);
  if (result.state !== "ok") return result;
  hearFarm(result.data.readAtUtc, asked);
  // The day's totals can be readable while the list is not; "no list" is not "no watering".
  if (result.data.operationsRead === false) return { state: "unavailable", detail: "" };
  return { state: "ok", data: { last: result.data.lastOperation ?? null, recent: result.data.history ?? [], totals: result.data.accounting ?? null,
                                readAtUtc: result.data.readAtUtc ?? null } };
}

/**
 * How a practice watering stands when the page stops moving it.
 *   ended    the farm closed it: confirmed, failed or cancelled
 *   open     the farm still holds it; only a person moves it on from here
 *   refused  the farm opened nothing
 *   unknown  the farm could not be read back, so nothing is claimed
 *   left     the page was left; nothing more was sent
 */
export type CycleEnd =
  | { kind: "ended"; operation: PumpOperationView; failure: Failure | null }
  | { kind: "open"; operation: PumpOperationView; failure: Failure | null; /** Opened by this very request. */ fresh?: true }
  | { kind: "refused"; failure: Failure | null }
  | { kind: "unknown"; failure: Failure | null; /** Absent when nothing had been asked for. */ about?: About }
  | { kind: "left" };

/** Which watering an answer is about: its id, or, when no id ever came back, the request that asked for it. */
export type About = { id: string } | Attempt;

/** A reply that may hide a request the farm did carry out. */
export const unsure = (failure: Failure) => ["disconnected", "degraded", "unavailable", "error"].includes(failure.state);
/** The farm's own machine refused the connection, so the request was never handed over. A timeout is no such proof. */
const neverSent = (failure: Failure) => failure.state === "degraded" && failure.code === "FARM_REFUSED_CONNECTION";

type Shown = Exclude<CycleEnd, { kind: "left" }>;
const aboutOf = ({ operationId: id }: PumpOperationView): About | undefined => (id === null ? undefined : { id });
const stands = (operation: PumpOperationView, failure: Failure | null = null): Shown => ({ kind: isOpen(operation) ? "open" : "ended", operation, failure });

/**
 * What a new reading of the plot says about the watering on the page. A watering the farm holds
 * open is always shown. Otherwise only the same watering answers for itself: an earlier or a later
 * one never stands for it. A request whose answer was lost is known by the id it carried: a list
 * without it proves nothing, because the farm may still be about to record it.
 */
export function reconcile(now: Shown | null, { last, recent }: Pick<BenchRecord, "last" | "recent">): Shown | null {
  if (last && isOpen(last)) return stands(last);
  if (now === null || now.kind === "refused") return now;
  const about = now.kind === "unknown" ? now.about : aboutOf(now.operation);
  if (!about) return now.kind === "unknown" ? null : now.kind === "ended" ? now : { kind: "unknown", failure: null };
  const list = recent?.length ? recent : last ? [last] : [];
  if (about.id !== null) {
    const same = list.find((row) => row.operationId === about.id);
    return same ? stands(same) : now.kind === "ended" ? now : { kind: "unknown", failure: null, about };
  }
  const made = list.find((row) => row.attempt === about.attempt);
  return made ? stands(made) : { kind: "unknown", failure: null, about };
}

/** An opening this account asked for here and never heard of again, as a page starts with it. */
export function lostOpening(place: Plot = BENCH): Shown | null {
  const about = openingAt(place);
  return about ? { kind: "unknown", failure: null, about } : null;
}

/** The same, when the plot could not be read. What had ended stays ended; what had not is not known. */
export function unread(now: Shown | null, failure: Failure | null): Shown | null {
  if (now === null || now.kind === "ended" || now.kind === "refused") return now;
  return { kind: "unknown", failure, about: now.kind === "open" ? aboutOf(now.operation) : now.about };
}

/** Read the same operation back after a step went wrong. Nothing is sent again. */
async function settle(place: Plot, about: About | undefined, failure: Failure | null): Promise<CycleEnd> {
  if (failure?.state === "unauthenticated") return { kind: "unknown", failure, about };
  const record = await readBench(place);
  if (record.state !== "ok") return { kind: "unknown", failure: record, about };
  const now = reconcile({ kind: "unknown", failure, about }, record.data) ?? { kind: "unknown" as const, failure };
  return now.failure ? now : { ...now, failure };
}

/**
 * The practice result: from the start the farm recorded to the stop it recorded, times the flow it
 * authorised, never above what it set aside, rounded down to a tenth. It is a fixture for a plot
 * with no pump, and it is sent labelled as one. The record's updated time is not used: any later
 * step moves it. Without a recorded stop there is no result to work out.
 */
export function practiceAmount(operation: PumpOperationView): number | null {
  if (operation.status !== "awaiting_confirmation") return null;
  const from = Date.parse(operation.startedAtUtc ?? "");
  const to = Date.parse(operation.stoppedAtUtc ?? "");
  const flow = operation.flowMlPerMin ?? null;
  if (!(to > from) || flow === null || operation.reservedMl === null) return null;
  return Math.floor(Math.min(operation.reservedMl, ((to - from) / 60_000) * flow) * 10) / 10;
}

export type PumpStep = "acknowledge" | "start" | "stop" | "confirm" | "cancel";

/** One step on one plot's watering, then the record the farm answers with. */
export async function movePump(place: Plot, operation: PumpOperationView, eventType: PumpStep,
                               evidence: { tankLevelPct?: number; deliveredMl?: number } = {}, lost?: () => void): Promise<CycleEnd> {
  const asked = asking();
  const moved = await api.irrigationStep({ farm: place.farm, plot: place.plot, operationId: operation.operationId, eventType, ...evidence });
  // Until it is read back, nobody knows how far the watering got.
  const about = aboutOf(operation);
  if (moved.state !== "ok") { if (unsure(moved)) lost?.(); return settle(place, about, moved); }
  hearFarm(moved.data.readAtUtc, asked);
  const now = moved.data.operation;
  if (!now) { lost?.(); return settle(place, about, null); }
  return { kind: isOpen(now) ? "open" : "ended", operation: now, failure: null };
}

/** The same step on the practice plot, whose tank and result are fixtures. */
export async function moveBench(operation: PumpOperationView, eventType: PumpStep, tankLevelPct = BENCH_TANK_PCT, lost?: () => void): Promise<CycleEnd> {
  const amount = eventType === "confirm" ? practiceAmount(operation) : null;
  if (eventType === "confirm" && amount === null) return { kind: "open", operation, failure: null };
  return movePump(BENCH, operation, eventType, { tankLevelPct, ...(amount === null ? {} : { deliveredMl: amount }) }, lost);
}

/**
 * Open one watering. The farm is read first, so a watering it still holds is shown instead of a
 * second one being asked for; and a reply that was lost is answered by reading, never by asking again.
 * While an earlier request has no answer, this one is not sent: it could become the second of two.
 */
export async function openPump(place: Plot, body: Record<string, unknown>, here: () => boolean = () => true, lost?: () => void): Promise<CycleEnd> {
  const before = await readBench(place);
  const waiting = lostOpening(place);
  if (before.state !== "ok") return unread(waiting, before) ?? { kind: "unknown", failure: before };
  if (waiting) return reconcile(waiting, before.data) ?? waiting;
  if (before.data.last && isOpen(before.data.last)) return { kind: "open", operation: before.data.last, failure: null };
  if (!here()) return { kind: "left" };

  const about: Attempt = { id: null, attempt: newAttempt() };
  keepOpening(place, about.attempt);
  const created = await api.irrigationSimulate({ ...body, attempt: about.attempt });
  if (created.state !== "ok") {
    if (!unsure(created) || neverSent(created)) {
      dropOpening(about.attempt);
      return created.state === "unauthenticated" ? { kind: "unknown", failure: created } : { kind: "refused", failure: created };
    }
    lost?.();
    return settle(place, about, created);
  }
  if (created.data.operation) dropOpening(about.attempt);
  if (created.data.operation) return { kind: "open", operation: created.data.operation, failure: null, fresh: true };
  lost?.();
  return settle(place, about, null);
}

/**
 * One practice watering, from its opening to its recorded end.
 *
 * `on.running` is called only after the farm accepted `start`, and `on.stopped` only after it
 * accepted `stop`; `on.lost` when a reply did not come, before the farm is read back. The wait between them is this page's; the farm holds the run to its own limit
 * whatever this page does. When a step fails, the same operation is read back and the walk ends:
 * nothing is repeated, and nothing is sent once `on.here` says the reader has left.
 */
export async function runCycle(moisturePct: number,
  on: { running?: (seconds: number) => void; stopped?: () => void; lost?: () => void; here?: () => boolean } = {}, tankLevelPct = BENCH_TANK_PCT): Promise<CycleEnd> {
  const here = on.here ?? (() => true);
  const opened = await openPump(BENCH, irrigationBody(moisturePct, tankLevelPct), here, on.lost);
  // A watering that was already open is not walked on: only a person moves it from here.
  if (opened.kind !== "open" || opened.failure || !opened.fresh) return opened;
  let operation = opened.operation;
  for (const step of ["acknowledge", "start", "stop", "confirm"] as const) {
    if (step === "stop") {
      // Stop a little before the farm's own limit, so the answer arrives inside it. A short
      // allowance is never stretched: the farm then decides whether it could measure the run.
      const allowed = operation.authorizedRunS ?? operation.estimatedRunS;
      if (allowed === null) return { kind: "open", operation, failure: null };
      const seconds = allowed - Math.min(allowed * 0.12, Math.max(1.5, allowed * 0.05));
      on.running?.(seconds);
      await new Promise((resolve) => { setTimeout(resolve, seconds * 1000); });
    }
    if (!here()) return { kind: "left" };
    const now = await moveBench(operation, step, tankLevelPct, on.lost);
    if (now.kind !== "open" || now.failure) return now;
    // The same state again means the step did not take; a person decides what happens next.
    if (now.operation.status === operation.status) return now;
    operation = now.operation;
    if (step === "stop") on.stopped?.();
  }
  return { kind: "open", operation, failure: null };
}
