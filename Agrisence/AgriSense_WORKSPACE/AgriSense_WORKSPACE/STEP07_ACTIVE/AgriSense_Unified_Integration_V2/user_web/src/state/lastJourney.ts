/**
 * The last journey answer this device ran.
 *
 * A report is a document about something that happened; it is not the place to start a new
 * evaluation. The journeys page therefore leaves its answer here (session storage: it dies
 * with the tab) and the report renders it, or says plainly that nothing has been answered yet.
 */
import type { JourneyAnswer } from "../api/contract";

const KEY = "agrisense.lastJourney.v1";

export function rememberJourney(answer: JourneyAnswer): void {
  try {
    window.sessionStorage.setItem(KEY, JSON.stringify({ answer, at: new Date().toISOString() }));
  } catch {
    // A browser that refuses storage still gets a working page; the report will say it has
    // nothing to show rather than pretending it does.
  }
}

export function readLastJourney(): JourneyAnswer | null {
  try {
    const raw = window.sessionStorage.getItem(KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as { answer?: JourneyAnswer };
    return parsed.answer ?? null;
  } catch {
    return null;
  }
}

export function clearLastJourney(): void {
  try {
    window.sessionStorage.removeItem(KEY);
  } catch {
    /* nothing to clear */
  }
}
