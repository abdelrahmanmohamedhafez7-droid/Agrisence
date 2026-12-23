import type { ObservationPoint } from "../api/contract";

/** One recorded value with everything needed to compare it honestly with another one. */
export type Reading = { t: number; v: number; unit: string; source: Source };
export type Source = "synthetic" | "field" | "external" | "unspecified";

/**
 * Oldest first, one row for one instant. The farm already answers this way; a joined or repeated
 * answer must not be able to draw a line backwards or count a reading twice. For one instant the
 * row recorded last is kept.
 */
export function orderReadings(points: readonly ObservationPoint[]): ObservationPoint[] {
  const at = new Map<number, ObservationPoint>();
  for (const point of points) {
    const time = Date.parse(point.observedAtUtc);
    if (!Number.isFinite(time)) continue;
    const held = at.get(time);
    if (!held || (point.sequence ?? 0) >= (held.sequence ?? 0)) at.set(time, point);
  }
  return [...at.entries()].sort((left, right) => left[0] - right[0]).map(([, point]) => point);
}

/** A sample declared synthetic stays synthetic however it reached the payload. */
export function sourceOf(point: ObservationPoint, feature: string): Source {
  if (point.origin === "synthetic_demo") return "synthetic";
  const from = point.provenance[feature];
  return from === "field_sensor" ? "field" : from === "external_provider" ? "external" : "unspecified";
}

/** Every recorded value of one feature. A row without it is a row without it, never a zero. */
export function readingsOf(points: readonly ObservationPoint[], feature: string, unit: string): Reading[] {
  return points.flatMap((point) => {
    const v = point.values[feature];
    return typeof v === "number" && Number.isFinite(v)
      ? [{ t: Date.parse(point.observedAtUtc), v, unit: point.units[feature] ?? unit, source: sourceOf(point, feature) }] : [];
  });
}

const HOUR = 3_600_000;
const NEAR = 10 * 60_000;

/**
 * The newest value beside the one from about an hour before it. Two recorded values are compared
 * only when they carry the same unit and come from the same kind of source; otherwise, or when
 * nothing was recorded about an hour before, there is no comparison and nothing is said.
 */
export function changeOf(readings: readonly Reading[]): { by: number; since: number } | null {
  const newest = readings[readings.length - 1];
  if (!newest) return null;
  let best: Reading | null = null;
  for (const reading of readings) {
    const off = Math.abs(newest.t - HOUR - reading.t);
    if (off <= NEAR && (!best || off < Math.abs(newest.t - HOUR - best.t))) best = reading;
  }
  return best && best.unit === newest.unit && best.source === newest.source ? { by: newest.v - best.v, since: best.t } : null;
}
