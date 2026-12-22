import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { JourneyReading } from "../pages/Journeys";
import type { JourneyAnswer } from "../api/contract";

/**
 * UX-CP05-D — the whole answer, on the screen.
 *
 * The reading is fed a body shaped exactly as the bridge returns it. These controls hold three
 * things: that the farm's own sentences are shown, that its statuses are shown in the grower's
 * language rather than as internal codes, and that the screen never claims an action.
 */
const ANSWER: JourneyAnswer = {
  decision: "monitoring_partial_without_image",
  scenario: "monitor_existing_crop",
  environment: "greenhouse",
  provenance: "rule4_irrigation",
  recommendations: [],
  skipped: ["disease_model"],
  refusals: [],
  climate: null,
  scope: { farm: "farm-a", plot: "plot-1" },
  rulePlan: ["rule3", "rule4"],
  rules: [
    { rule: "rule4_irrigation", status: "irrigate_recommended",
      missing: [], reasons: ["Moisture 25.0% VWC is below start threshold 30.0%."],
      reason: null, evaluated: true },
    { rule: "rule3_ventilation", status: "insufficient_data", missing: ["light", "co2"],
      reasons: [], reason: "Light and CO2 are absent.", evaluated: false }
  ],
  models: [
    { source: "disease_model", status: "awaiting_leaf_image", note: null, missing: [] },
    { source: "climate_model", status: "climate_cycle_not_requested",
      note: "Submit 6 valid five-minute readings.", missing: [] }
  ],
  missing: {
    groups: [{ source: "soil_reading", required: ["ph", "ec"], optional: ["nitrogen"] }],
    blocked: [{ source: "disease_model", status: "awaiting_leaf_image", note: null }]
  },
  limits: [
    { source: "recommendation", text: "Weather screening is qualitative." },
    { source: "ventilation", text: "Light and CO2 are absent." }
  ],
  irrigation: {
    evaluated: true, independentOfClimateModel: true, status: "irrigate_recommended",
    decision: "irrigate_recommended",
    reasons: ["Moisture 25.0% VWC is below start threshold 30.0%."], missing: [],
    reason: null, pumpCommandSent: false, pumpOn: false, automaticActuation: false,
    requiresInterlocks: true, simulated: true, mode: "software_only_simulation",
    simulationNote: "Software-only simulation mode; decisions are advisory and simulated.",
    simulationSource: "Research placeholder for software simulation; NOT agronomist-verified.",
    doseMl: 150, runS: 85.7, waitS: 300, moisturePct: 25,
    thresholdStatus: "provisional_simulation",
    thresholds: { start: 30, target: 40, stop: 50 },
    profile: { id: "mineral_soil_capacitive_calibrated", source: "research placeholder" },
    approval: { status: "provisional_unverified_not_for_production", note: null },
    stageValidation: "profile_validated", waterSourceStatus: "available"
  },
  ventilation: {
    status: "evaluated", rule3Status: "insufficient_data",
    reason: "Light and CO2 are absent.", mode: "recommendation_only", executed: false,
    simulated: true, physicalVentCommand: false, actuationEnabled: false,
    advisory: { state: "hold", reasons: ["Insufficient evidence."] }, windows: ["a", "b"]
  },
  safety: { actuatorExecutionPerformed: false, pumpCommandSent: false,
            automaticTreatment: false, hardwareConnected: false }
};

function renderReading() {
  return render(
    <PreferencesProvider>
      <I18nProvider>
        <JourneyReading answer={ANSWER} />
      </I18nProvider>
    </PreferencesProvider>
  );
}

afterEach(() => { cleanup(); window.localStorage.clear(); });

describe("the journey reading (UX-CP05-D)", () => {
  it("names the rules and shows each one's status in plain words", () => {
    renderReading();
    expect(screen.getByText("Irrigation", { selector: ".row-title" })).toBeTruthy();
    expect(screen.getByText("Ventilation", { selector: ".row-title" })).toBeTruthy();
    expect(screen.getAllByText(/Irrigation recommended/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Not enough data to decide/).length).toBeGreaterThan(0);
    expect(document.body.textContent ?? "").toMatch(/Light and CO2 are absent/);
  });

  it("shows the dose, the run it implies and the thresholds it was judged against", () => {
    renderReading();
    const text = document.body.textContent ?? "";
    expect(text).toMatch(/150 ml/);
    expect(text).toMatch(/85\.7/);
    expect(text).toMatch(/30 \/ 40 \/ 50/);
    // The profile is named for a grower; its identifier stays off the page.
    expect(text).toMatch(/Mineral soil, calibrated soil-moisture sensor/);
    expect(text).not.toMatch(/mineral_soil_capacitive_calibrated/);
    expect(text).toMatch(/Provisional, not for production/);
    expect(text).toMatch(/25 %VWC/);
  });

  it("keeps the farm's simulation note and the interlock warning beside the number", () => {
    renderReading();
    const text = document.body.textContent ?? "";
    expect(text).toMatch(/decisions are advisory and simulated/);
    expect(text).toMatch(/external safety interlocks/);
  });

  it("lists the model lanes, what is missing, and the farm's own limits", () => {
    renderReading();
    const text = document.body.textContent ?? "";
    expect(text).toMatch(/Disease model/);
    expect(text).toMatch(/Waiting for a leaf photograph/);
    expect(text).toMatch(/Required: soil pH · salt level \(EC\)/);
    expect(text).toMatch(/Optional: nitrogen/);
    expect(text).toMatch(/Weather screening is qualitative/);
  });

  it("says plainly that nothing was commanded", () => {
    renderReading();
    const text = document.body.textContent ?? "";
    expect(text).toMatch(/No pump command was sent/);
    expect(text).toMatch(/No window was moved/);
    expect(text).toMatch(/Nothing was executed, no command was sent/);
  });

  it("shows the two windows as the farm reported them", () => {
    renderReading();
    expect(screen.getByText("a · b")).toBeTruthy();
    expect(document.body.textContent ?? "").toMatch(/Profile approval/);
  });
});
