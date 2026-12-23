/**
 * The journey request builder.
 *
 * This is a *contract mirror*, not a copy of any rule: it assembles the declaration the
 * workflow service accepts (`WorkflowRequest`, `extra="forbid"`), so the notebook cannot
 * send a field the service would 422 on and cannot silently decide a journey's outcome.
 *
 * Two rules are load-bearing and come from the contract itself:
 *   - a recommendation journey must not carry a crop (the service refuses that pair);
 *   - a blank number is omitted, never sent as zero.
 */
import { JOURNEY_PRESETS } from "./contract";
import type { JourneyDeclaration, JourneyId } from "./contract";

export type BuiltJourney = Record<string, unknown>;

export function presetFor(id: JourneyId) {
  const preset = JOURNEY_PRESETS.find((entry) => entry.id === id);
  if (!preset) throw new Error(`unknown journey: ${String(id)}`);
  return preset;
}

/**
 * What the farm accepts for a number about the greenhouse: above zero, except how much of the
 * roof is covered, which can be nothing at all. Sending any other makes it refuse the question.
 */
export function usableHouseNumber(key: string, value: number): boolean {
  return key === "roof_coverage_percent" ? value >= 0 && value <= 100 : value > 0;
}

/** The declared capability, in its declared types, with blanks and unusable numbers dropped. */
export function declaredCapability(declared: Record<string, unknown> | null | undefined):
  Record<string, string | number | boolean> {
  const capability: Record<string, string | number | boolean> = {};
  for (const [key, raw] of Object.entries(declared ?? {})) {
    if (raw === null || raw === undefined || raw === "") continue;
    if (typeof raw === "boolean") { capability[key] = raw; continue; }
    if (typeof raw === "string") { capability[key] = raw; continue; }
    const parsed = numberOrNull(raw);
    if (parsed !== null && usableHouseNumber(key, parsed)) capability[key] = parsed;
  }
  return capability;
}

function numberOrNull(value: unknown): number | null {
  if (value === null || value === undefined || value === "") return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

/** The page's inputs: the greenhouse and the readings are whatever was declared, blanks included. */
export type JourneyInputs = Omit<JourneyDeclaration, "greenhouse" | "observations" | "stage"> & {
  /** Absent when the question does not involve a growth stage; never defaulted here. */
  stage?: string | null;
  /** Which part of the day the indoor readings describe. */
  period?: string | null;
  /**
   * How each soil reading was measured, as the grower declared it. The farm compares a reading
   * with a crop's range only when it knows the method, so an unknown method is left out and the
   * farm's own partial answer follows.
   */
  measurementMethods?: Record<string, string | null | undefined> | null;
  /** The month the grower means to plant in, 1 to 12. */
  month?: number | null;
  greenhouse?: Record<string, unknown> | null;
  observations?: Record<string, unknown> | null;
  /**
   * UX-CP03-C: ask the farm's own climate branch to run. The service accepts this only for a
   * greenhouse monitoring journey, and it still decides everything else itself: the buffer's
   * readiness, the six-reading cadence, the model's limits and Rule 3's outcome.
   */
  runClimateCycle?: boolean;
  /** An outdoor air temperature the grower declares, in °C. Absent, never defaulted. */
  airTemperatureC?: string | number | null;
  /** The soil or weather numbers are the guide's own example, not the grower's. */
  example?: boolean;
  /** What the soil feels like or a lab called it: one of the twelve texture classes. */
  soilType?: string | null;
  /** The instant of each inside reading that came from the farm's own sensor record. */
  observedAt?: Record<string, string> | null;
  /** An optional watering question, asked with a check of a growing crop. The bridge builds the rest. */
  watering?: WateringQuestion | null;
};

export type WateringQuestion = {
  medium: string; moistureMethod: string; moisturePct: number; tankLevelPct: number; doseMl: number;
  maxDailyMl: number; maxCycleMl: number; maxRunS: number; flowMlPerMin: number;
};

const OBSERVED_UNIT: Record<string, string> = { air_temperature: "°C", air_humidity: "%RH", co2_ppm: "ppm", dli_mol: "mol/m²/day" };

export function buildJourneyRequest(declaration: JourneyInputs,
                                    scope: { farm: string; plot?: string | null }): BuiltJourney {
  const preset = presetFor(declaration.journey);
  const crop = declaration.crop?.trim() ? declaration.crop.trim() : null;
  if (preset.requiresCrop && !crop) throw new Error("CROP_REQUIRED");
  if (!scope.farm) throw new Error("SCOPE_REQUIRED");

  const body: BuiltJourney = { environment: preset.environment, scenario: preset.scenario };
  if (preset.requiresCrop) body.crop = crop;
  body.farm = scope.farm;
  if (scope.plot) body.plot = scope.plot;
  if (declaration.stage) body.stage = declaration.stage;

  if (preset.requiresSoil) {
    // UX-CP05-E (Central finding): the workflow's soil object is
    // `{ timestamp, measurements: { ph, ec, soil_moisture, soil_temperature, ... } }`.
    // This builder used to send a flat `{ ph, nitrogen, ... }`, which Rule 1 does not read —
    // the farm answered `insufficient_data` with empty readings while the page showed the
    // grower's numbers as if they had been used. The nested shape is the contract; a reading
    // with no time is not a reading, so the block carries the moment it was entered.
    const measurements: Record<string, number> = {};
    for (const [key, value] of Object.entries(declaration.soil ?? {})) {
      const parsed = numberOrNull(value);
      if (parsed !== null) measurements[key] = parsed;
    }
    if (Object.keys(measurements).length === 0) throw new Error("SOIL_REQUIRED");
    // Without a source the farm records each value as read by its ZTS-3002 probe. These were typed in.
    // (Its separate `metadata.sensor_model` keeps that default name; the bridge does not project it.)
    body.soil = { timestamp: new Date().toISOString(), measurements,
                  source: declaration.example ? "example_not_measured" : "grower_entry" };
    if (declaration.soilType) body.soil_type = declaration.soilType;

    const methods: Record<string, string> = {};
    for (const [key, method] of Object.entries(declaration.measurementMethods ?? {})) {
      // A method describes a reading; without the reading there is nothing to describe.
      if (method && key in measurements) methods[key] = method;
    }
    if (Object.keys(methods).length) body.measurement_methods = methods;
    if (declaration.month) body.month = declaration.month;
  }

  // One optional outdoor reading, declared by the grower, with the same timestamp rule. It is
  // the only way a journey here can be weather-scored; without it the farm reports that no
  // weather was supplied rather than reaching for a provider of its own.
  const airTemperature = numberOrNull(declaration.airTemperatureC);
  if (airTemperature !== null) {
    body.weather = { air_temperature_c: airTemperature, timestamp: new Date().toISOString() };
  }

  if (preset.environment === "greenhouse") {
    // Only what the grower declared. This used to fall back to a hard-coded 12 000 m³/h,
    // 40 m², 90 % roof and 18 kW block — numbers nobody measured, sent as assumptions the
    // farm would treat as the grower's own. An undeclared greenhouse is simply not described:
    // the farm answers without it and lists it as extra advice it did not have.
    const capability = declaredCapability(declaration.greenhouse);
    if (Object.keys(capability).length) body.greenhouse_capability = capability;
  }

  // A climate cycle is a monitoring act on a greenhouse: the contract refuses it anywhere
  // else, so the builder refuses it before the farm has to.
  if (declaration.runClimateCycle) {
    if (preset.environment !== "greenhouse" || preset.scenario !== "monitor_existing_crop") {
      throw new Error("CLIMATE_CYCLE_NOT_APPLICABLE");
    }
    if (!scope.plot) throw new Error("PLOT_REQUIRED_FOR_CLIMATE");
    body.run_climate_cycle = true;
  }

  if (preset.environment === "greenhouse") {
    // Readings from inside are optional: the farm says which checks it could not make without
    // them. One taken from the sensor record keeps its own time.
    const observations: Record<string, unknown> = {};
    for (const [key, value] of Object.entries(declaration.observations ?? {})) {
      const parsed = numberOrNull(value);
      const at = declaration.observedAt?.[key];
      if (parsed !== null) {
        observations[key] = at ? { value: parsed, unit: OBSERVED_UNIT[key], timestamp: at, source: "sensor_record" } : parsed;
      }
    }
    if (Object.keys(observations).length) {
      body.greenhouse_observations = {
        ...observations,
        ...(declaration.stage ? { stage: declaration.stage } : {}),
        ...(declaration.period ? { period: declaration.period } : {})
      };
    }
  }

  if (declaration.watering) {
    if (preset.scenario !== "monitor_existing_crop") throw new Error("WATERING_NOT_APPLICABLE");
    body.watering = { ...declaration.watering };
  }

  return body;
}
