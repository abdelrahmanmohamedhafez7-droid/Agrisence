import { describe, expect, it } from "vitest";
import { JOURNEY_PRESETS, DEFAULT_GREENHOUSE } from "../api/contract";
import { buildJourneyRequest } from "../api/journeys";
import type { JourneyId } from "../api/contract";

const scope = { farm: "farm-a", plot: "plot-1" };

function declaration(journey: JourneyId, overrides: Partial<Parameters<typeof buildJourneyRequest>[0]> = {}) {
  return buildJourneyRequest({
    journey, crop: "tomato", stage: "vegetative",
    soil: { ph: 6.5, nitrogen: 40, phosphorus: null, potassium: 180, organic_matter: null },
    greenhouse: { ...DEFAULT_GREENHOUSE },
    observations: { air_temperature_c: 26.4, relative_humidity_pct: 68 },
    ...overrides
  }, scope);
}

describe("the journey request builder", () => {
  it("covers all six canonical journeys", () => {
    expect(JOURNEY_PRESETS).toHaveLength(6);
    expect(new Set(JOURNEY_PRESETS.map((entry) => entry.id)).size).toBe(6);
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

  it("omits a blank soil value instead of sending zero", () => {
    const body = declaration("open_field:plant_selected_crop");
    const soil = body.soil as Record<string, number>;
    expect(soil.ph).toBe(6.5);
    expect("phosphorus" in soil).toBe(false);
    expect("organic_matter" in soil).toBe(false);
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
      air_temperature_c: 26.4, stage: "vegetative"
    });
    // CO2 and light are absent because this deployment has no such sensor.
    expect(greenhouse.greenhouse_observations).not.toHaveProperty("co2_ppm");
    expect(greenhouse.greenhouse_observations).not.toHaveProperty("light_ppfd");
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
