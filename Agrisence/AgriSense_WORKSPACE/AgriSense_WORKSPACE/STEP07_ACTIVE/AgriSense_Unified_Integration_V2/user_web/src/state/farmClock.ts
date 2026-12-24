import type { PumpOperationView } from "../api/contract";
import { STOP_GRACE_MS } from "./plotFacts";

/**
 * What time it is at the farm (UX-R8). The device's own clock may be wrong by hours, so it is never
 * asked for the time of day. The notebook's service writes the time into every answer about a
 * watering, and it runs on the farm's machine, whose clock also stamps the start. The device only
 * measures how long ago that answer came.
 *
 * The answer was written somewhere between the question and its arrival, so the farm's time is known
 * between two bounds, as far apart as that trip took.
 */
type Heard = { farm: number; trip: number; steady: number; wall: number };
let heard: Heard | null = null;

/** As after a load of the page. */
export const resetFarmClock = (): void => { heard = null; };
export const asking = (): number => performance.now();
export function hearFarm(readAtUtc: string | null | undefined, asked: number): void {
  const farm = Date.parse(readAtUtc ?? "");
  // An answer without a time says nothing new. The last one still stands: it only grows older.
  if (Number.isFinite(farm)) heard = { farm, trip: Math.max(0, performance.now() - asked), steady: performance.now(), wall: Date.now() };
}

/** The earliest and the latest that it can be at the farm now, or null while the farm gave no time. */
export function farmTime(): { from: number; to: number } | null {
  if (!heard) return null;
  // The steady clock can stand still while a device sleeps, and the wall clock can be set anew. The two
  // only have to agree; where they do not, the farm's time is that much less certain.
  const ages = [performance.now() - heard.steady, Date.now() - heard.wall].map((age) => Math.max(0, age));
  return { from: heard.farm + Math.min(...ages), to: heard.farm + Math.max(...ages) + heard.trip };
}

/**
 * Whether the time the farm allowed a running watering is over. After that an old "running" proves
 * nothing. "maybe" is said whenever the bounds do not decide it, also when there is no farm time.
 */
export function timeIsUp(operation: PumpOperationView | null): "no" | "maybe" | "yes" {
  const started = Date.parse(operation?.startedAtUtc ?? "");
  if (operation?.status !== "simulated_running" || !operation.authorizedRunS || !started) return "no";
  const due = started + operation.authorizedRunS * 1000 + STOP_GRACE_MS, now = farmTime();
  if (!now) return "maybe";
  return now.from >= due ? "yes" : now.to >= due ? "maybe" : "no";
}
