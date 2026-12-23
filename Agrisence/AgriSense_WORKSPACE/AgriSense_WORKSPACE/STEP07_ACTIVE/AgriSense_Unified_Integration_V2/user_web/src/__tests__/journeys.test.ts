import { describe, expect, it } from "vitest";
import { JOURNEY_PRESETS } from "../api/contract";
import { buildJourneyRequest } from "../api/journeys";
import type { JourneyId } from "../api/contract";

const scope = { farm: "farm-a", plot: "plot-1" };

/** What a plot's record actually declares. Not a default: a value nobody declared is absent. */
const DECLARED_GREENHOUSE = {
  ventilation_type: "ridge", ventilation_capacity_m3_h: 18000, window_area_sqm: 42.5,
  heat_load_kw: 0, roof_coverage_percent: 90, wind_shield_installed: true,
  roof_insulation_installed: false
};

function declaration(journey: JourneyId, overrides: Partial<Parameters<typeof buildJourneyRequest>[0]> = {}) {
  return buildJourneyRequest({
    journey, crop: "tomato", stage: "vegetative",
    soil: { ph: 6.5, nitrogen: 40, phosphorus: null, potassium: 180, organic_matter: null },
    greenhouse: { ...DECLARED_GREENHOUSE },
    observations: { air_temperature: 26.4, air_humidity: 68 },
    ...overrides
  }, scope);
}

describe("the journey request builder", () => {
  it("covers all six canonical journeys", () => {
    expect(JOURNEY_PRESETS).toHaveLength(6);
    expect(new Set(JOURNEY_PRESETS.map((entry) => entry.id)).size).toBe(6);
  });

  it("sends the plot's declared greenhouse capability, in its declared types", () => {
    const body = declaration("greenhouse:plant_selected_crop");
    expect(body.greenhouse_capability).toEqual((({ heat_load_kw: _none, ...usable }) => usable)(DECLARED_GREENHOUSE));
    // UX-R4: the farm's contract takes a heat load above zero only, and refuses the whole question
    // for a nought (422, seen on the real service). The page names it as left out.
    expect(body.greenhouse_capability).not.toHaveProperty("heat_load_kw");
    // Nought is a real roof coverage in that same contract, so that one travels.
    expect(declaration("greenhouse:plant_selected_crop", { greenhouse: { roof_coverage_percent: 0 } }).greenhouse_capability)
      .toEqual({ roof_coverage_percent: 0 });
    expect(body.greenhouse_capability).not.toHaveProperty("ventilation_controls_present");
  });

  it("omits a blank greenhouse field rather than inventing one", () => {
    const body = declaration("greenhouse:plant_selected_crop", {
      greenhouse: { ventilation_type: "ridge", ventilation_capacity_m3_h: "",
                    window_area_sqm: null, wind_shield_installed: false }
    });
    expect(body.greenhouse_capability).toEqual({
      ventilation_type: "ridge", wind_shield_installed: false
    });
  });

  // UX-R4: these two were refusals of this page's own. The farm answers both questions (200, seen
  // on the real service) and lists what it lacked, so nothing is invented and nothing is blocked.
  it("describes no greenhouse when nothing about the structure is declared", () => {
    for (const greenhouse of [{}, null]) {
      expect(declaration("greenhouse:plant_selected_crop", { greenhouse })).not.toHaveProperty("greenhouse_capability");
    }
  });

  it("sends no indoor reading when none was given", () => {
    expect(declaration("greenhouse:monitor_existing_crop",
      { observations: { air_temperature: null, air_humidity: null } })).not.toHaveProperty("greenhouse_observations");
  });

  it("never sends a crop with a recommendation journey", () => {
    for (const preset of JOURNEY_PRESETS.filter((entry) => !entry.requiresCrop)) {
      const body = declaration(preset.id);
      expect(body.crop, `${preset.id} must not carry a crop`).toBeUndefined();
      expect(body.scenario).toBe("recommend_crop");
    }
  });

  it("refuses to build a planting journey without a crop", () => {
    expect(() => declaration("open_field:plant_selected_crop", { crop: "  " }))
      .toThrowError("CROP_REQUIRED");
  });

  it("sends soil in the shape the farm reads, with the moment it was entered", () => {
    // UX-CP05-E (Central finding): a flat `{ph, nitrogen, …}` was silently ignored by Rule 1,
    // which answers `insufficient_data` with empty readings while the page shows the numbers.
    const body = declaration("open_field:plant_selected_crop");
    const soil = body.soil as { timestamp: string; measurements: Record<string, number> };
    expect(Object.keys(soil).sort()).toEqual(["measurements", "source", "timestamp"]);
    expect(body.soil).toMatchObject({ source: "grower_entry" });
    expect(Number.isNaN(Date.parse(soil.timestamp))).toBe(false);
    expect(soil.measurements.ph).toBe(6.5);
    expect(soil.measurements.nitrogen).toBe(40);
    // Blanks are omitted, not sent as zero.
    expect("phosphorus" in soil.measurements).toBe(false);
    expect("organic_matter" in soil.measurements).toBe(false);
  });

  it("refuses a soil-based journey with no reading at all", () => {
    expect(() => declaration("open_field:plant_selected_crop", { soil: {} }))
      .toThrowError("SOIL_REQUIRED");
  });

  it("carries an outdoor reading only when the grower typed one", () => {
    const silence = declaration("open_field:recommend_crop");
    expect(silence.weather).toBeUndefined();
    const declared = declaration("open_field:recommend_crop", { airTemperatureC: 24.5 });
    const weather = declared.weather as { air_temperature_c: number; timestamp: string };
    expect(weather.air_temperature_c).toBe(24.5);
    expect(Number.isNaN(Date.parse(weather.timestamp))).toBe(false);
  });

  it("sends the declared scope on every journey", () => {
    for (const preset of JOURNEY_PRESETS) {
      const body = declaration(preset.id);
      expect(body.farm).toBe("farm-a");
      expect(body.plot).toBe("plot-1");
    }
  });

  it("sends structural assumptions only where the journey reads them", () => {
    const openField = declaration("open_field:plant_selected_crop");
    expect(openField.greenhouse_capability).toBeUndefined();
    expect(openField.greenhouse_observations).toBeUndefined();

    const greenhouse = declaration("greenhouse:monitor_existing_crop");
    expect(greenhouse.greenhouse_capability).toBeTruthy();
    expect(greenhouse.greenhouse_observations).toMatchObject({
      // The farm's own names: any other one is refused with a 422 before planting.
      air_temperature: 26.4, air_humidity: 68, stage: "vegetative"
    });
    // CO2 and light are absent because this deployment has no such sensor.
    expect(greenhouse.greenhouse_observations).not.toHaveProperty("co2_ppm");
    expect(greenhouse.greenhouse_observations).not.toHaveProperty("light_ppfd");
  });

  it("carries the measurement methods, the month and the period only when they were declared", () => {
    const silent = declaration("greenhouse:recommend_crop");
    expect(silent.measurement_methods).toBeUndefined();
    expect(silent.month).toBeUndefined();
    expect(silent.greenhouse_observations).not.toHaveProperty("period");

    const said = declaration("greenhouse:recommend_crop", {
      measurementMethods: { ph: "soil_water_1:2", ec: "saturated_paste", nitrogen: "" }, month: 4, period: "day"
    });
    // EC was never measured here, so its method describes nothing and does not travel.
    expect(said.measurement_methods).toEqual({ ph: "soil_water_1:2" });
    expect(said.month).toBe(4);
    expect(said.greenhouse_observations).toMatchObject({ period: "day" });
    expect(said.crop).toBeUndefined();
  });

  it("does not default a growth stage nobody chose", () => {
    expect(declaration("open_field:recommend_crop", { stage: null })).not.toHaveProperty("stage");
  });

  it("refuses to build without a farm", () => {
    expect(() => buildJourneyRequest({
      journey: "open_field:plant_selected_crop", crop: "tomato", stage: "vegetative",
      soil: null, greenhouse: null, observations: null
    }, { farm: "" })).toThrowError("SCOPE_REQUIRED");
  });

  it("never sends a field the contract forbids", () => {
    const allowed = new Set([
      "environment", "scenario", "crop", "stage", "soil", "farm", "plot",
      "greenhouse_capability", "greenhouse_observations"
    ]);
    for (const preset of JOURNEY_PRESETS) {
      for (const key of Object.keys(declaration(preset.id))) {
        expect(allowed.has(key), `${preset.id} sent ${key}`).toBe(true);
      }
    }
  });
});

describe("the climate cycle declaration (UX-CP03-C)", () => {
  it("asks for the farm's climate cycle only on a greenhouse monitoring journey", () => {
    const base = {
      journey: "greenhouse:monitor_existing_crop" as const, crop: "tomato", stage: "fruiting",
      greenhouse: DECLARED_GREENHOUSE, soil: null,
      observations: { air_temperature: 24.5, air_humidity: 61 }
    };
    const body = buildJourneyRequest(base, { farm: "farm-a", plot: "plot-1" });
    expect(body.run_climate_cycle).toBeUndefined();

    const asked = buildJourneyRequest({ ...base, runClimateCycle: true },
      { farm: "farm-a", plot: "plot-1" });
    expect(asked.run_climate_cycle).toBe(true);
    expect(asked.farm).toBe("farm-a");
    expect(asked.plot).toBe("plot-1");
  });

  it("refuses a climate cycle outside greenhouse monitoring, before the farm is asked", () => {
    for (const journey of ["open_field:monitor_existing_crop", "greenhouse:plant_selected_crop",
                           "greenhouse:recommend_crop"] as const) {
      expect(() => buildJourneyRequest({
        journey, crop: "tomato", runClimateCycle: true, stage: "vegetative",
        greenhouse: { ventilation_type: "ridge" },
        soil: { ph: 6.2 }, observations: { air_temperature: 24.5, air_humidity: 61 }
      }, { farm: "farm-a", plot: "plot-1" })).toThrow(/CLIMATE_CYCLE_NOT_APPLICABLE/);
    }
  });

  it("refuses a climate cycle with no plot, because a buffer belongs to a plot", () => {
    expect(() => buildJourneyRequest({
      journey: "greenhouse:monitor_existing_crop", crop: "tomato", runClimateCycle: true,
      stage: "fruiting", greenhouse: DECLARED_GREENHOUSE, soil: null,
      observations: { air_temperature: 24.5, air_humidity: 61 }
    }, { farm: "farm-a", plot: null })).toThrow(/PLOT_REQUIRED_FOR_CLIMATE/);
  });
});
