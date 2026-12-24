/**
 * Openings of a practice watering whose answer never came.
 *
 * Each request to open one carries an id made here. The farm keeps it with the watering, so its
 * record can name the very request that made it. Until it does, the request is remembered for this
 * account in this browser tab: leaving the page or reloading it must not turn "not known" into
 * "nothing was opened", and no second watering is opened beside one that may still arrive.
 */
import { boundActor } from "../api/client";

export type Attempt = { id: null; attempt: string };
type Kept = { actor: string | null; farm: string; plot: string; attempt: string };
type Place = { farm: string; plot: string };

const KEY = "agrisense.notebook.opening";

function read(): Kept[] {
  try {
    const kept = JSON.parse(window.sessionStorage.getItem(KEY) ?? "[]") as Kept[];
    return Array.isArray(kept) ? kept.filter((row) => typeof row?.attempt === "string") : [];
  } catch {
    return [];
  }
}
function write(rows: Kept[]): void {
  try {
    if (rows.length) window.sessionStorage.setItem(KEY, JSON.stringify(rows)); else window.sessionStorage.removeItem(KEY);
  } catch { /* the page itself still knows, for as long as it is open */ }
}

/** `randomUUID` needs a secure origin, and the notebook may be opened over plain http on a farm network. */
export const newAttempt = (): string => [...window.crypto.getRandomValues(new Uint8Array(16))].map((byte) => byte.toString(16).padStart(2, "0")).join("");

export function openingAt({ farm, plot }: Place): Attempt | null {
  const actor = boundActor();
  const kept = read().find((row) => row.actor === actor && row.farm === farm && row.plot === plot);
  return kept ? { id: null, attempt: kept.attempt } : null;
}
export function keepOpening({ farm, plot }: Place, attempt: string): void {
  const actor = boundActor();
  write([...read().filter((row) => !(row.actor === actor && row.farm === farm && row.plot === plot)), { actor, farm, plot, attempt }]);
}
/** The farm's record shows it, or it is proven that it never arrived. */
export function dropOpening(attempt: string | null | undefined): void {
  if (attempt && read().some((row) => row.attempt === attempt)) write(read().filter((row) => row.attempt !== attempt));
}
export const clearOpenings = (): void => write([]);
