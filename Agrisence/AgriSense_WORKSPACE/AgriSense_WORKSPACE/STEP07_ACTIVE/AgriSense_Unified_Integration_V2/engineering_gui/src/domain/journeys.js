/**
 * The six canonical journeys (J1–J6).
 *
 * Every journey is a *plan reference* plus an intent. None of them authorises
 * actuation: the fixture contract repeats "no actuation" for every journey so
 * that a scenario selection can never be mistaken for a command.
 */

export const JOURNEY_IDS = Object.freeze([
  "open_field:plant_selected_crop",
  "open_field:recommend_crop",
  "open_field:monitor_existing_crop",
  "greenhouse:plant_selected_crop",
  "greenhouse:recommend_crop",
  "greenhouse:monitor_existing_crop"
]);

const DEFINITIONS = Object.freeze({
  "open_field:plant_selected_crop": Object.freeze({
    id: "open_field:plant_selected_crop",
    environment: "open_field",
    intent: "plant_selected_crop",
    label: "Open field · plant a selected crop",
    shortLabel: "Open field — plant selected crop",
    actuation: "none",
    fixture: "j1-open-field-plant"
  }),
  "open_field:recommend_crop": Object.freeze({
    id: "open_field:recommend_crop",
    environment: "open_field",
    intent: "recommend_crop",
    label: "Open field · recommend a crop",
    shortLabel: "Open field — recommend crop",
    actuation: "none",
    fixture: "j2-open-field-recommend"
  }),
  "open_field:monitor_existing_crop": Object.freeze({
    id: "open_field:monitor_existing_crop",
    environment: "open_field",
    intent: "monitor_existing_crop",
    label: "Open field · monitor an existing crop",
    shortLabel: "Open field — monitor existing crop",
    actuation: "none",
    fixture: "j3-open-field-monitor"
  }),
  "greenhouse:plant_selected_crop": Object.freeze({
    id: "greenhouse:plant_selected_crop",
    environment: "greenhouse",
    intent: "plant_selected_crop",
    label: "Greenhouse · plant a selected crop",
    shortLabel: "Greenhouse — plant selected crop",
    actuation: "none",
    fixture: "j4-greenhouse-plant"
  }),
  "greenhouse:recommend_crop": Object.freeze({
    id: "greenhouse:recommend_crop",
    environment: "greenhouse",
    intent: "recommend_crop",
    label: "Greenhouse · recommend a crop",
    shortLabel: "Greenhouse — recommend crop",
    actuation: "none",
    fixture: "j5-greenhouse-recommend"
  }),
  "greenhouse:monitor_existing_crop": Object.freeze({
    id: "greenhouse:monitor_existing_crop",
    environment: "greenhouse",
    intent: "monitor_existing_crop",
    label: "Greenhouse · monitor an existing crop",
    shortLabel: "Greenhouse — monitor existing crop",
    actuation: "none",
    fixture: "j6-greenhouse-monitor"
  })
});

export function getJourney(id) {
  if (typeof id !== "string") return null;
  return Object.prototype.hasOwnProperty.call(DEFINITIONS, id) ? DEFINITIONS[id] : null;
}

export function parseJourneyId(id) {
  const journey = getJourney(id);
  if (!journey) return null;
  return { environment: journey.environment, intent: journey.intent };
}

export function journeyEnvironment(id) {
  return getJourney(id)?.environment ?? null;
}

/** Rejects anything that is not a canonical journey identifier. */
export function assertJourneyId(id) {
  const journey = getJourney(id);
  if (!journey) throw new Error(`not a canonical journey identifier: ${String(id)}`);
  return journey;
}

export function journeyList() {
  return JOURNEY_IDS.map((id) => DEFINITIONS[id]);
}
