/**
 * J1–J6 journey presets.
 *
 * These are the *original* canonical journeys (identical ids to
 * `CANONICAL_JOURNEY_CONTRACT.json` and to the workflow graph), expressed as real
 * request bodies for `POST /api/v1/workflow/evaluate`. Nothing here re-implements a
 * rule, a threshold or a recommendation: the preset only carries the operator's
 * declared inputs, and every decision comes back from the service.
 *
 * The greenhouse presets use the capability fields the structural-context validator
 * actually accepts (`CAPABILITY_FIELDS` in services/greenhouse_structural_context.py).
 * An unknown field is a 422 there, so inventing one here would be a lie the backend
 * would catch — the presets are validated against that list.
 */

/** Allowed greenhouse_capability keys, mirrored from the backend validator. */
export const GREENHOUSE_CAPABILITY_FIELDS = Object.freeze([
  "ventilation_type",
  "ventilation_capacity_m3_h",
  "window_area_sqm",
  "heat_load_kw",
  "wind_shield_installed",
  "roof_coverage_percent",
  "roof_insulation_installed",
  "ventilation_controls_present"
]);

export const DEFAULT_SOIL = Object.freeze({
  ph: 6.5,
  nitrogen: 40,
  phosphorus: 25,
  potassium: 180,
  organic_matter: 3.0
});

export const DEFAULT_GREENHOUSE = Object.freeze({
  ventilation_type: "roof",
  ventilation_capacity_m3_h: 12000,
  window_area_sqm: 40,
  roof_insulation_installed: true,
  ventilation_controls_present: true
});

/**
 * A monitor journey's indoor observation block. These are *declared* values entered
 * by the operator, labelled synthetic; the service decides what they are worth.
 */
export const DEFAULT_OBSERVATIONS = Object.freeze({
  air_temperature_c: 26.4,
  relative_humidity_pct: 68,
  co2_ppm: null,
  light_ppfd: null
});

export const JOURNEY_PRESETS = Object.freeze([
  Object.freeze({
    id: "open_field:plant_selected_crop",
    label: "J1 · Open field · plant a selected crop",
    environment: "open_field",
    scenario: "plant_selected_crop",
    requiresCrop: true,
    note: "Soil analysis and suitability for a chosen crop; irrigation, disease and ventilation are not applicable."
  }),
  Object.freeze({
    id: "open_field:recommend_crop",
    label: "J2 · Open field · recommend a crop",
    environment: "open_field",
    scenario: "recommend_crop",
    requiresCrop: false,
    note: "Advisory ranking only. The response never carries a final crop decision."
  }),
  Object.freeze({
    id: "open_field:monitor_existing_crop",
    label: "J3 · Open field · monitor an existing crop",
    environment: "open_field",
    scenario: "monitor_existing_crop",
    requiresCrop: true,
    note: "Environment monitoring and independent Rule 4 accounting; greenhouse ecology is unavailable outdoors."
  }),
  Object.freeze({
    id: "greenhouse:plant_selected_crop",
    label: "J4 · Greenhouse · plant a selected crop",
    environment: "greenhouse",
    scenario: "plant_selected_crop",
    requiresCrop: true,
    requiresGreenhouse: true,
    note: "Soil plus declared greenhouse capability; structural context is advisory, never a performance claim."
  }),
  Object.freeze({
    id: "greenhouse:recommend_crop",
    label: "J5 · Greenhouse · recommend a crop",
    environment: "greenhouse",
    scenario: "recommend_crop",
    requiresCrop: false,
    requiresGreenhouse: true,
    note: "Ranked advisory recommendation for a greenhouse; no final decision is claimed."
  }),
  Object.freeze({
    id: "greenhouse:monitor_existing_crop",
    label: "J6 · Greenhouse · monitor an existing crop",
    environment: "greenhouse",
    scenario: "monitor_existing_crop",
    requiresCrop: true,
    requiresGreenhouse: true,
    requiresObservations: true,
    note: "Monitoring with declared indoor observations; the climate cycle runs only when the operator asks for it."
  })
]);

export function presetFor(journeyId) {
  return JOURNEY_PRESETS.find((preset) => preset.id === journeyId) ?? null;
}

function numberOrNull(value) {
  if (value === null || value === undefined || value === "") return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

/**
 * Builds the real evaluate request for a journey.
 *
 * @param {string} journeyId canonical journey id
 * @param {object} inputs    operator input: { crop, farm, plot, soil, greenhouse, observations,
 *                                            stage, runClimateCycle }
 * @throws {Error} when the journey is unknown or a required input is missing
 */
export function buildJourneyRequest(journeyId, inputs = {}) {
  const preset = presetFor(journeyId);
  if (!preset) throw new Error(`unknown journey: ${String(journeyId)}`);
  const crop = typeof inputs.crop === "string" && inputs.crop.trim() ? inputs.crop.trim() : null;
  if (preset.requiresCrop && !crop) throw new Error(`${preset.id} requires a crop`);

  const soilSource = inputs.soil && typeof inputs.soil === "object" ? inputs.soil : DEFAULT_SOIL;
  const soil = {};
  for (const [key, value] of Object.entries(soilSource)) {
    const parsed = numberOrNull(value);
    if (parsed !== null) soil[key] = parsed;
  }

  const body = { environment: preset.environment, scenario: preset.scenario };
  // A recommendation journey must NOT carry a selected crop: the service refuses the
  // pair with 422 `recommend_crop must not supply a selected crop`, because a chosen
  // crop would turn an advisory ranking into a foregone conclusion. The crop input is
  // still thread through for the four journeys that need it; `requiresCrop` is the
  // single source of that decision, so the builder cannot disagree with the contract.
  if (preset.requiresCrop) body.crop = crop;
  if (typeof inputs.farm === "string" && inputs.farm.trim()) body.farm = inputs.farm.trim();
  if (typeof inputs.plot === "string" && inputs.plot.trim()) body.plot = inputs.plot.trim();
  if (typeof inputs.stage === "string" && inputs.stage.trim()) body.stage = inputs.stage.trim();

  const plantingScenarios = preset.scenario === "recommend_crop" || preset.scenario === "plant_selected_crop";
  if (plantingScenarios) body.soil = soil;

  if (preset.requiresGreenhouse) {
    const declared = inputs.greenhouse && typeof inputs.greenhouse === "object" ? inputs.greenhouse : DEFAULT_GREENHOUSE;
    const capability = {};
    for (const [key, value] of Object.entries(declared)) {
      if (!GREENHOUSE_CAPABILITY_FIELDS.includes(key)) {
        throw new Error(`greenhouse capability field is not accepted by the backend: ${key}`);
      }
      if (value === null || value === undefined || value === "") continue;
      capability[key] = value;
    }
    body.greenhouse_capability = capability;
  }

  if (preset.requiresObservations) {
    const declared = inputs.observations && typeof inputs.observations === "object"
      ? inputs.observations : DEFAULT_OBSERVATIONS;
    const observations = {};
    // CO2 ppm and PPFD are deliberately absent unless the operator supplies a value the
    // deployment can actually justify: Hardware V3.1 has neither sensor.
    for (const [key, value] of Object.entries(declared)) {
      const parsed = numberOrNull(value);
      if (parsed !== null) observations[key] = parsed;
    }
    if (Object.keys(observations).length) body.greenhouse_observations = observations;
  }

  if (inputs.runClimateCycle === true) {
    body.run_climate_cycle = true;
    if (inputs.climateContext && typeof inputs.climateContext === "object") {
      body.climate_context = inputs.climateContext;
    }
  }
  return body;
}

/** Explains why an observation channel is not offered. */
export function observationSupport() {
  return Object.freeze([
    Object.freeze({ id: "air_temperature_c", label: "Indoor air temperature", unit: "°C", supported: true }),
    Object.freeze({ id: "relative_humidity_pct", label: "Indoor relative humidity", unit: "%", supported: true }),
    Object.freeze({
      id: "co2_ppm", label: "Indoor CO₂", unit: "ppm", supported: false,
      reason: "Hardware V3.1 carries an MQ-135 raw gas sensor only; a CO₂ ppm value would be an invented measurement."
    }),
    Object.freeze({
      id: "light_ppfd", label: "Indoor light", unit: "PPFD", supported: false,
      reason: "Hardware V3.1 has BH1750 lux only; lux is not converted into PPFD."
    })
  ]);
}
