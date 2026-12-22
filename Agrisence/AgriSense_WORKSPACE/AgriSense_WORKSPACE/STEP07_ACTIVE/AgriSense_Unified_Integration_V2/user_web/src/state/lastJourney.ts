/**
 * The last journey answer this device ran — bound to the place it was about.
 *
 * A report is a document about something that happened; it is not the place to start a new
 * evaluation. The journeys page therefore leaves its answer here (session storage: it dies
 * with the tab) and the report renders it.
 *
 * What it must never do is print one plot's answer as another plot's. An answer belongs to a
 * user, a farm, a plot, a scenario and a moment; anything else is a different question, and a
 * document that showed it would be attributing a result to land it was never about. So the
 * entry carries that binding, and `readJourneyFor` hands an answer back only when every part
 * of it matches the report's own scope. A mismatch is not an error to explain — it is simply
 * nothing to show.
 */
import type { JourneyAnswer } from "../api/contract";

const KEY = "agrisense.lastJourney.v2";

export type JourneyBinding = {
  actorId: string | null;
  farm: string;
  plot: string;
  scenario: string | null;
  savedAt: string;
  /** The question was filled in from example readings, so the document has to say so. */
  example?: boolean;
  /** What was asked, so the document can print the question beside its answer. */
  asked?: AskedJourney;
};

export type AskedJourney = {
  crop: string | null; stage: string | null; period: string | null; month: number | null;
  numbers: Record<string, number>; how: Record<string, string>;
  house: Record<string, string | number | boolean>;
};

type Entry = { answer: JourneyAnswer; binding: JourneyBinding };

export function rememberJourney(answer: JourneyAnswer, binding: JourneyBinding): void {
  try {
    window.sessionStorage.setItem(KEY, JSON.stringify({ answer, binding }));
  } catch {
    // A browser that refuses storage still gets a working page; the report will say it has
    // nothing to show rather than pretending it does.
  }
}

/** The raw entry, for a caller that wants to explain what is there (it should not). */
export function readLastJourney(): Entry | null {
  try {
    const raw = window.sessionStorage.getItem(KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<Entry>;
    if (!parsed.answer || !parsed.binding) return null;
    return { answer: parsed.answer, binding: parsed.binding };
  } catch {
    return null;
  }
}

/**
 * The answer for exactly this user, farm and plot — or null.
 *
 * `voice` is the scenario the document is claiming to reproduce (`null` accepts any): a
 * report about a plot does not silently adopt a plan that was made for a different question.
 */
export function readJourneyFor(scope: {
  actorId: string | null; farm: string; plot: string; scenario?: string | null;
}): { answer: JourneyAnswer; binding: JourneyBinding } | null {
  const entry = readLastJourney();
  if (!entry) return null;
  const { binding } = entry;
  if (binding.farm !== scope.farm || binding.plot !== scope.plot) return null;
  if ((binding.actorId ?? null) !== (scope.actorId ?? null)) return null;
  if (scope.scenario && binding.scenario !== scope.scenario) return null;
  return entry;
}

export function clearLastJourney(): void {
  try {
    window.sessionStorage.removeItem(KEY);
    window.sessionStorage.removeItem("agrisense.lastJourney.v1");
  } catch {
    /* nothing to clear */
  }
}
