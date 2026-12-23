import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { JourneysPage } from "../pages/Journeys";

/**
 * UX-CP03-C — the climate cycle, as the page shows it.
 *
 * The control under test is a limit rather than a feature: when the farm answers with no
 * prediction, the page must not show a number, and it must say what the farm said. A missing
 * value is a dash with the farm's own reason, never an invented temperature.
 */

const SESSION = {
  actor: { id: "usr-1", role: "OWNER" },
  scope: { farm: "farm-a", plot: "plot-1", global: false },
  memberships: [{ farm: "farm-a", plot: "plot-1" }],
  expiresAtUtc: new Date(Date.now() + 3600_000).toISOString()
};

const FARMS = {
  count: 1,
  farms: [{
    farm: "farm-a", label: "North field", timezone: "Africa/Cairo", described: true,
    revision: 1, role: "OWNER", characteristics: {},
    plots: [{
      plot: "plot-1", label: "House 1", environment: "greenhouse", revision: 1,
      characteristics: {
        ventilation_type: "ridge", ventilation_capacity_m3_h: 18000, window_area_sqm: 42.5,
        roof_coverage_percent: 90, wind_shield_installed: true,
        roof_insulation_installed: false
      }
    }]
  }]
};

const CROPS = {
  count: 1,
  crops: [{ id: "tomato", label: "Tomato", enabled: true, environments: ["greenhouse"] }]
};

/** The farm's answer when its buffer does not yet hold six cadenced readings. */
const AWAITING = {
  environment: "greenhouse", scenario: "monitor_existing_crop",
  decision: "monitoring_partial_without_image", provenance: "", skipped: ["climate_model_missing_history"],
  recommendations: [], refusals: [],
  climate: {
    requested: true, status: "awaiting_six_cadenced_readings",
    receivedReadings: 3, requiredReadings: 6, predictionPerformed: false,
    reason: "Three cadenced readings are buffered; the climate model needs six.",
    scope: { farm: "farm-a", plot: "plot-1" },
    prediction: null, inputCompatibility: null, rule3: null,
    ventilation: null, irrigationController: null,
    indoor: { airTairC: null, airRhairPct: null, source: "climate_buffer" },
    outdoor: { status: "missing", source: "missing", provider: "none", usableForScoring: false,
               role: "advisory_external_not_planting_clearance",
               reason: "no weather supplied", temperatureC: null },
    safety: { actuatorExecutionPerformed: false, pumpCommandSent: false },
    awaiting: true
  }
};

/** The farm's answer when the cycle ran: a prediction, a rule outcome, and no actuation. */
const ANSWERED = {
  ...AWAITING,
  decision: "monitoring_partial_without_image",
  climate: {
    requested: true, status: "completed",
    receivedReadings: 6, requiredReadings: 6, predictionPerformed: true,
    reason: null, scope: { farm: "farm-a", plot: "plot-1" },
    prediction: { currentTairC: 18.7, currentRhairPct: 78.84, predictedTairC: null,
                  predictedRhairPct: 79.29, catboostTairC: 18.52, horizonMinutes: 10, method: "persistence_fallback",
                  distributionShift: false, outOfTrainingRange: {} },
    inputCompatibility: { classification: "legacy_scalar_unverified",
                          scientificCompatibility: "not_established",
                          physicalModelEligible: false, actuatorAuthorized: false,
                          reason: "Scalar inputs may be regressions." },
    rule3: { status: "insufficient_data",
             reasons: ["PPFD time series is missing; Lux cannot substitute for PPFD."],
             missing: ["light"] },
    ventilation: { status: "insufficient_data", device: "ventilation",
                   mode: "recommendation_only", executed: false,
                   reason: "No movement authorized without a verified light series.",
                   decision: null, windowNames: [] },
    irrigationController: { mode: "recommendation_only", executed: false, reason: "No driver." },
    indoor: { airTairC: 18.7, airRhairPct: 78.84, source: "climate_buffer" },
    outdoor: { status: "missing", source: "missing", provider: "none", usableForScoring: false,
               role: "advisory_external_not_planting_clearance",
               reason: "no weather supplied", temperatureC: null },
    safety: { actuatorExecutionPerformed: false, pumpCommandSent: false },
    awaiting: false
  }
};

function stubBff(answer: unknown) {
  const bodies: unknown[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    let body: unknown = {};
    if (url.includes("/crop-sessions")) body = { cropSessions: [{ cropSessionId: "s1", farm: "farm-a", plot: "plot-1", crop: "tomato", status: "ACTIVE", startedAt: 1 }] };
    else if (url.includes("/api/bff/session")) body = SESSION;
    else if (url.includes("/api/bff/farms")) body = FARMS;
    else if (url.includes("/api/bff/crops")) body = CROPS;
    else if (url.includes("/api/bff/journeys")) {
      bodies.push(JSON.parse(String(init?.body ?? "{}")));
      body = answer;
    }
    return new Response(JSON.stringify(body), {
      status: 200, headers: { "Content-Type": "application/json" }
    });
  }));
  return bodies;
}

function renderPage() {
  window.localStorage.setItem("agrisense.notebook.scope",
    JSON.stringify({ farm: "farm-a", plot: "plot-1" }));
  return render(
    <PreferencesProvider>
      <I18nProvider>
        <SessionProvider>
          <JourneysPage />
        </SessionProvider>
      </I18nProvider>
    </PreferencesProvider>
  );
}

/** Choose "check a crop already growing" in the plot's own greenhouse, and fill what it asks. */
async function declareJourney(tickClimate: boolean) {
  fireEvent.click(await screen.findByRole("button", { name: /Check a crop already growing/ }));
  // UX-R4: the crop is the one in season, and the farm predicts from its own stored readings, not typed ones.
  await screen.findByText(/Tomato is growing here/);
  fireEvent.change(screen.getByLabelText("Growth stage"), { target: { value: "vegetative" } });
  fireEvent.click(screen.getByRole("button", { name: /^Continue$/ }));
  if (tickClimate) fireEvent.click(screen.getByLabelText(/Also predict the greenhouse air/i));
  fireEvent.click(screen.getByRole("button", { name: /^Continue$/ }));
}

beforeEach(() => { window.localStorage.clear(); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("the climate cycle on the journeys page (UX-CP03-C)", () => {
  it("asks the farm for the cycle only when the grower ticked it", async () => {
    const bodies = stubBff(ANSWERED);
    renderPage();
    await declareJourney(false);
    fireEvent.click(screen.getByRole("button", { name: /^Check my crop/ }));
    await waitFor(() => expect(bodies.length).toBe(1));
    expect((bodies[0] as Record<string, unknown>).run_climate_cycle).toBeUndefined();
  });

  it("sends run_climate_cycle with a concrete farm and plot when ticked", async () => {
    const bodies = stubBff(ANSWERED);
    renderPage();
    await declareJourney(true);
    fireEvent.click(screen.getByRole("button", { name: /^Check my crop/ }));
    await waitFor(() => expect(bodies.length).toBe(1));
    const sent = bodies[0] as Record<string, unknown>;
    expect(sent.run_climate_cycle).toBe(true);
    expect(sent.farm).toBe("farm-a");
    expect(sent.plot).toBe("plot-1");
  });

  it("shows a missing prediction as a dash, never as a number", async () => {
    stubBff(ANSWERED);
    renderPage();
    await declareJourney(true);
    fireEvent.click(screen.getByRole("button", { name: /^Check my crop/ }));
    // The farm reported no predicted air temperature, so a dash stands in its place.
    const label = await screen.findByText("Predicted air temperature");
    expect(label.parentElement?.textContent).toContain("—");
    expect(screen.queryByText(/NaN/)).toBeNull();
    expect(screen.queryByText(/undefined/)).toBeNull();
    // The humidity it did predict is shown with its unit.
    expect(screen.getByText(/79\.3?\s*%RH/)).toBeTruthy();
  });

  it("repeats the farm's own reason when six readings are not yet buffered", async () => {
    stubBff(AWAITING);
    renderPage();
    await declareJourney(true);
    fireEvent.click(screen.getByRole("button", { name: /^Check my crop/ }));
    expect(await screen.findByText(/3 of 6/)).toBeTruthy();
    expect(screen.getByText(/No prediction and no assessment were performed/)).toBeTruthy();
    // Nothing was predicted, so nothing about a prediction is displayed at all.
    expect(screen.queryByText("Predicted air temperature")).toBeNull();
  });

  it("keeps provider weather labelled as outside context, and claims no actuation", async () => {
    stubBff(ANSWERED);
    renderPage();
    await declareJourney(true);
    fireEvent.click(screen.getByRole("button", { name: /^Check my crop/ }));
    expect(await screen.findByText(/Outside weather/)).toBeTruthy();
    expect(screen.getByText(/never used as an indoor measurement/)).toBeTruthy();
    expect(screen.getByText(/No pump or window command is sent from this notebook/)).toBeTruthy();
    expect(screen.getByText(/not executed/)).toBeTruthy();
  });
});
