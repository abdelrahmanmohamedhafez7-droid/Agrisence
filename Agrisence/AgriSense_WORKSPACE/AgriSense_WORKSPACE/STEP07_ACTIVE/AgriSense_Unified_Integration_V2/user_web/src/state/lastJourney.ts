/**
 * The journey answers this tab received — each bound to the place it was about.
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

const KEY = "agrisense.lastJourney.v3";
const OLDER = ["agrisense.lastJourney.v1", "agrisense.lastJourney.v2"];
/** Enough for every question on a few places. The oldest answer goes first. */
const MOST = 18;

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

/** Where a value came from when the grower did not type it. */
export type AskedSource = { kind: "example" }
  | { kind: "sensor"; at: string; origin: string; freshness: string | null };

export type AskedJourney = {
  crop: string | null; stage: string | null; period: string | null; month: number | null;
  numbers: Record<string, number>; how: Record<string, string>;
  house: Record<string, string | number | boolean>;
  soilType?: string | null;
  /** By field. A field that is not here was typed by the grower. */
  sources?: Record<string, AskedSource>;
  watering?: { medium: string; numbers: Record<string, number> } | null;
  climate?: boolean;
};

export type KeptJourney = { answer: JourneyAnswer; binding: JourneyBinding };

function readAll(): KeptJourney[] {
  try {
    const parsed = JSON.parse(window.sessionStorage.getItem(KEY) ?? "[]") as unknown;
    return Array.isArray(parsed) ? parsed.filter((entry): entry is KeptJourney => Boolean(entry?.answer && entry?.binding)) : [];
  } catch {
    return [];
  }
}

/** Keeps the newest answer to each question about each place, newest first. */
export function rememberJourney(answer: JourneyAnswer, binding: JourneyBinding): void {
  const same = ({ answer: old, binding: was }: KeptJourney) => was.actorId === binding.actorId && was.farm === binding.farm
    && was.plot === binding.plot && was.scenario === binding.scenario && old.environment === answer.environment;
  const rest = readAll().filter((entry) => !same(entry));
  try {
    window.sessionStorage.setItem(KEY, JSON.stringify([{ answer, binding }, ...rest].slice(0, MOST)));
  } catch {
    // A browser that refuses storage still gets a working page; the report will say it has
    // nothing to show rather than pretending it does.
  }
}

/** The newest entry, whoever it belongs to. The session uses it to clear another account's. */
export function readLastJourney(): KeptJourney | null {
  return readAll()[0] ?? null;
}

type Asked = { actorId: string | null; farm: string; plot: string; scenario?: string | null };

/** Every answer for exactly this user, farm and plot, newest first. */
export function readJourneysFor(scope: Asked): KeptJourney[] {
  return readAll().filter(({ binding }) => binding.farm === scope.farm && binding.plot === scope.plot
    && (binding.actorId ?? null) === (scope.actorId ?? null) && (!scope.scenario || binding.scenario === scope.scenario));
}

/**
 * The newest answer for exactly this user, farm and plot — or null.
 *
 * `scenario` is the question the document is claiming to reproduce (`null` accepts any): a
 * report about a plot does not silently adopt a plan that was made for a different question.
 */
export function readJourneyFor(scope: Asked): KeptJourney | null {
  return readJourneysFor(scope)[0] ?? null;
}

export function clearLastJourney(): void {
  try {
    window.sessionStorage.removeItem(KEY);
    for (const key of OLDER) window.sessionStorage.removeItem(key);
  } catch {
    /* nothing to clear */
  }
}
