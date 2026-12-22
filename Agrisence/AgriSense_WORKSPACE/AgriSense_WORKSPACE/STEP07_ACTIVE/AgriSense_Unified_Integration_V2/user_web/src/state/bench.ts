/**
 * The practice plot: what it is called, the limits it declares, and the two requests that carry
 * the soil moisture a reader typed.
 *
 * Both requests mean the same quantity: volumetric water content in %VWC, 0–100. Rule 1 reads it
 * as `soil_moisture`, Rule 4 as `moisturePct`. One typed value therefore goes to both.
 */
import { api } from "../api/client";
import type { Failure } from "../api/client";
import type { PumpOperationView } from "../api/contract";
import { readNumber } from "../i18n/number";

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
/** The dose this bench authorises, and the dose it then records as delivered. */
export const BENCH_DOSE_ML = 150;
/** The farm refuses moisture outside these bounds ("moisture is out of range"). */
export const MOISTURE = { min: 0, max: 100 };

/** The typed moisture as a number the farm accepts, or null. Nothing is clamped or guessed. */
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

export function irrigationBody(moisturePct: number): Record<string, unknown> {
  return {
    ...BENCH, stage: "vegetative", medium: "mineral_soil",
    moistureMethod: "capacitive_calibrated", moisturePct, doseMl: BENCH_DOSE_ML,
    tankLevelPct: 80, ...BENCH_LIMITS
  };
}

export type CycleEnd =
  | { ok: true; operation: PumpOperationView }
  | { ok: false; stage: string; failure: Failure | null };

/**
 * One simulated watering, from its opening to its recorded end.
 *
 * `onRunning` is called only after the farm accepted `start`, and `onStopped` only after it
 * accepted `stop`: a picture that shows water between the two is showing the farm's own record.
 */
export async function runCycle(moisturePct: number,
  on: { running?: (seconds: number) => void; stopped?: () => void } = {}): Promise<CycleEnd> {
  const created = await api.irrigationSimulate(irrigationBody(moisturePct));
  if (created.state !== "ok") return { ok: false, stage: "open", failure: created };
  if (!created.data.operation) return { ok: false, stage: "open", failure: null };
  let operation = created.data.operation;
  // A cycle's delivery is judged against the run it was authorised for: the farm computes
  // `authorizedRunS` from the dose and the flow, fails the operation the moment that runtime
  // is exceeded, and treats a run of no duration as a delivery it cannot vouch for. So the
  // simulated run lasts just short of the authorised runtime, and the dose is what is
  // recorded as delivered.
  const authorizedS = operation.authorizedRunS ?? operation.estimatedRunS
    ?? (BENCH_DOSE_ML / BENCH_LIMITS.flowMlPerMin) * 60;
  const runMs = Math.max(5_000, Math.round(authorizedS * 0.95 * 1000));
  const walk: { eventType: string; extra?: Record<string, unknown> }[] = [
    { eventType: "acknowledge" }, { eventType: "start" }, { eventType: "stop" },
    // The grower records the delivery; the bench records the dose it authorised, and the
    // farm decides whether that is a delivery or an uncertainty.
    { eventType: "confirm", extra: { deliveredMl: BENCH_DOSE_ML } }
  ];
  for (const next of walk) {
    if (next.eventType === "stop") await new Promise((resolve) => { setTimeout(resolve, runMs); });
    const moved = await api.irrigationStep({
      ...BENCH, operationId: operation.operationId, eventType: next.eventType, tankLevelPct: 80,
      ...(next.extra ?? {})
    });
    if (moved.state !== "ok") return { ok: false, stage: next.eventType, failure: moved };
    if (moved.data.operation) operation = moved.data.operation;
    if (next.eventType === "start") on.running?.(Math.round(runMs / 1000));
    if (next.eventType === "stop") on.stopped?.();
  }
  return { ok: true, operation };
}
