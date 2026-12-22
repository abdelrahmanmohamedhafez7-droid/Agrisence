import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { IrrigationPage, VentilationPage } from "../pages/Controls";

/**
 * UX-CP05-C — the two control pages.
 *
 * The stub answers as the BFF does. The controls are about what the page is allowed to
 * claim: the plot's crop and shelter are shown as read from records, the farm's refusal is
 * shown as the farm wrote it, and each window is asked about separately.
 */

const SCOPE = { farm: "farm-a", plot: "plot-1" };
const SESSION = {
  actor: { id: "usr-1", role: "OWNER" },
  scope: { farm: "farm-a", plot: "plot-1", global: false },
  memberships: [{ farm: "farm-a", plot: "plot-1" }],
  expiresAtUtc: new Date(Date.now() + 3600_000).toISOString()
};
const FARMS = { count: 1, farms: [{ farm: "farm-a", label: "North", described: true, revision: 1,
  role: "OWNER", plots: [{ plot: "plot-1", label: "House 1", environment: "greenhouse",
                            revision: 1, characteristics: {} }] }] };
const SESSIONS = { count: 1, cropSessions: [{ cropSessionId: "cs-1", farm: "farm-a",
  plot: "plot-1", crop: "tomato", status: "ACTIVE", startedAt: 1, endedAt: null, revision: 1 }] };
const PROFILES = { mode: "software_only_simulation",
  approvalStatus: "provisional_unverified_not_for_production", verified: false,
  productionActuationEnabled: false,
  profiles: [{ profileId: "mineral_soil_capacitive_calibrated", media: "mineral_soil",
    method: "capacitive_calibrated", unit: "%VWC", start: 30, target: 40, stop: 50,
    status: "provisional_unverified", verified: false, source: "research placeholder" }] };
const CROP_PROFILE = { crop: "tomato", environment: "greenhouse", media: ["mineral_soil"],
  stages: ["vegetative", "fruiting"],
  moisture: { unit: "%VWC", min: 30, max: 45, methods: ["capacitive_calibrated"], note: null } };
const STATUS = { scope: SCOPE, recorded: true, simulated: true, physicalPumpCommand: false,
  actuationEnabled: false,
  accounting: { today: "2026-12-17", deliveredTodayMl: 0, reservedTodayMl: 0,
    uncertainTodayMl: 0, deliveredLifetimeMl: 148, currentCycleStatus: null,
    currentCycleBudgetMl: null, currentCycleUsageMl: null, note: "zero is a real zero" },
  operationCount: 1,
  lastOperation: { operationId: "sim-1", status: "command_created", version: 1,
    cycleNumber: 1, doseMl: 150, reservedMl: 150, reservationMl: 150, estimatedRunS: 85.7,
    authorizedRunS: 85.7, deliveredMl: 0, uncertainMl: 0, running: false, mine: true,
    createdAtUtc: "2026-12-17T09:00:00Z", updatedAtUtc: "2026-12-17T09:00:00Z",
    simulated: true, physicalPumpCommand: false },
  history: [{ operationId: "sim-1", status: "command_created", version: 1, cycleNumber: 1,
    doseMl: 150, reservedMl: 150, reservationMl: 150, estimatedRunS: 85.7,
    authorizedRunS: 85.7, deliveredMl: 0, uncertainMl: 0, running: false, mine: true,
    createdAtUtc: "2026-12-17T09:00:00Z", updatedAtUtc: "2026-12-17T09:00:00Z",
    simulated: true, physicalPumpCommand: false }] };
const ADVICE = { scope: SCOPE, crop: "tomato", environment: "greenhouse",
  cropSource: "plot_crop_session", environmentSource: "plot_record",
  rule4: { evaluated: true, status: "needs_adjustment", decision: "irrigate_recommended",
    reasons: ["Moisture 25.0% VWC is below start threshold 30.0%."], missing: [],
    pumpCommandSent: false, simulated: true, stateSource: "simulation_ledger",
    approval: { status: "provisional_unverified_not_for_production",
                note: "provisional research placeholders" },
    profile: { id: "mineral_soil_capacitive_calibrated", source: "research placeholder" },
    policy: { max_daily_ml: 400, max_cycle_ml: 300, max_run_s: 300,
              nominal_flow_ml_per_min: 105, tolerance_pct: 15 },
    projection: { daily_used_ml: 0 }, recommendation: { doseMl: 150, endpoint: null, note: null },
    skipped: [] } };
const VENT_STATUS = { scope: SCOPE, window: "a", assessedAtUtc: "2026-12-17T09:00:00Z",
  state: { state: "uninitialized", reportedState: "unknown", reportedQuality: "unknown",
    positionTrusted: false, initializationConfirmed: false, initializationTimestamp: null,
    desiredState: null, stateVersion: 0, awaitingReconciliation: false, manualOverride: null,
    activeVentilationReasons: null },
  fault: { feedbackStatus: "unavailable", feedbackFreshness: "not_established",
           communicationStatus: "unavailable", suspectedActuatorJam: "unknown", issues: [] } };

function stub(overrides: { advice?: unknown; shelter?: string | null } = {}) {
  const calls: { url: string; init?: RequestInit }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push({ url, init });
    const reply = (body: unknown, status = 200) =>
      new Response(JSON.stringify(body), { status,
        headers: { "Content-Type": "application/json" } });
    if (url.includes("/api/bff/session")) return reply(SESSION);
    if (url.includes("/api/bff/farms")) {
      if (overrides.shelter === null) {
        return reply({ count: 1, farms: [{ farm: "farm-a", described: true, plots: [
          { plot: "plot-1", environment: null, characteristics: {} }] }] });
      }
      return reply(FARMS);
    }
    if (url.includes("/api/bff/crop-sessions")) return reply(SESSIONS);
    if (url.includes("/api/bff/irrigation/profiles")) return reply(PROFILES);
    if (url.includes("/api/bff/crop-profile")) return reply(CROP_PROFILE);
    if (url.includes("/api/bff/irrigation/status")) return reply(STATUS);
    if (url.includes("/api/bff/irrigation/advice")) return reply(overrides.advice ?? ADVICE);
    if (url.includes("/api/bff/ventilation/status")) {
      const window = new URL(url, "http://bff.invalid").searchParams.get("window");
      return reply({ ...VENT_STATUS, window });
    }
    return reply({});
  }));
  return calls;
}

function renderPage(page: "irrigation" | "ventilation") {
  window.localStorage.setItem("agrisense.notebook.scope", JSON.stringify(SCOPE));
  return render(
    <PreferencesProvider>
      <I18nProvider>
        <SessionProvider>
          {page === "irrigation" ? <IrrigationPage /> : <VentilationPage />}
        </SessionProvider>
      </I18nProvider>
    </PreferencesProvider>
  );
}

beforeEach(() => { window.localStorage.clear(); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

/** Waits for the plot's own record, then fills in one complete question. */
async function fill() {
  await waitFor(() => expect(document.querySelectorAll("#irr-medium option").length).toBe(2));
  for (const [id, value] of [["irr-stage", "vegetative"], ["irr-medium", "mineral_soil"], ["irr-moisture", "25"], ["irr-tank", "80"]]) {
    fireEvent.change(document.getElementById(id!)!, { target: { value } });
  }
}

describe("the irrigation page (UX-CP05-C)", () => {
  it("shows the farm's accounting and cycle history, with no physical claim", async () => {
    stub();
    renderPage("irrigation");
    // The lifetime total is the farm's 148 ml, shown as the record has it.
    await waitFor(() => expect(document.body.textContent ?? "").toContain("148 ml"));
    expect(document.body.textContent ?? "").toContain("150 ml allowed");
    expect(document.body.textContent ?? "").toMatch(/Practice only\. No pump, valve or window is moved/);
  });

  it("offers only the medium and the stages the crop documents, and chooses neither", async () => {
    stub();
    renderPage("irrigation");
    await waitFor(() => expect(document.querySelectorAll("#irr-medium option").length).toBe(2));
    const select = document.getElementById("irr-medium") as HTMLSelectElement;
    // A placeholder, then the one documented pair. Nothing is pre-selected for the grower.
    expect(Array.from(select.options).map((option) => option.value)).toEqual(["", "mineral_soil"]);
    expect(select.value).toBe("");
    const stage = document.getElementById("irr-stage") as HTMLSelectElement;
    expect(Array.from(stage.options).map((option) => option.value))
      .toEqual(["", "vegetative", "fruiting"]);
    expect(stage.value).toBe("");
  });

  it("does not fill in a moisture or a tank reading of its own", async () => {
    const calls = stub();
    renderPage("irrigation");
    await waitFor(() => expect(document.getElementById("irr-moisture")).not.toBeNull());
    expect((document.getElementById("irr-moisture") as HTMLInputElement).value).toBe("");
    expect((document.getElementById("irr-tank") as HTMLInputElement).value).toBe("");
    fireEvent.click(screen.getByRole("button", { name: /get watering advice/i }));
    expect(calls.some((call) => call.url.includes("/api/bff/irrigation/advice"))).toBe(false);
  });

  it("forgets an answer when the question changes", async () => {
    stub();
    renderPage("irrigation");
    await fill();
    fireEvent.click(screen.getByRole("button", { name: /get watering advice/i }));
    await waitFor(() => expect(screen.getByText(/Yes, water it/)).toBeTruthy());
    fireEvent.change(document.getElementById("irr-stage") as HTMLSelectElement,
                    { target: { value: "fruiting" } });
    await waitFor(() => expect(screen.queryByText(/Yes, water it/)).toBeNull());
  });

  it("asks nothing about a plot whose shelter its record never declared", async () => {
    const calls = stub({ shelter: null });
    renderPage("irrigation");
    await waitFor(() => expect(screen.getByText(/does not say if this plot is an open field or a greenhouse/i))
      .toBeTruthy());
    expect(calls.some((call) => call.url.includes("/api/bff/crop-profile"))).toBe(false);
    expect(document.getElementById("irr-stage")).toBeNull();
  });

  it("asks for advice and prints the decision, its reason and the plot's own crop", async () => {
    const calls = stub();
    renderPage("irrigation");
    await fill();
    fireEvent.click(screen.getByRole("button", { name: /get watering advice/i }));
    await waitFor(() => expect(screen.getByText(/Yes, water it/)).toBeTruthy());
    expect(document.body.textContent ?? "").toMatch(/25% VWC|25%/);
    expect(document.body.textContent ?? "").toMatch(/Greenhouse/);
    expect(document.body.textContent ?? "").toMatch(/Tomato/);
    const sent = calls.find((call) => call.url.includes("/api/bff/irrigation/advice"));
    const payload = JSON.parse(String(sent?.init?.body));
    expect(payload.farm).toBe("farm-a");
    expect(payload.plot).toBe("plot-1");
    expect(payload).not.toHaveProperty("crop");
    expect(payload).not.toHaveProperty("environment");
  });

  it("gives the grower control of a cycle that was opened before the page was reloaded", async () => {
    stub();
    renderPage("irrigation");
    // The record's own last operation is open (command_created): the lifecycle controls must
    // belong to it, otherwise the grower can see an open cycle but can neither finish nor
    // replace it, and opening another is refused as incompatible.
    await waitFor(() => expect(screen.queryByRole("button", { name: /Prepare the pump/ })).toBeTruthy());
  });
});

describe("the ventilation page (UX-CP05-C)", () => {
  it("asks about one window at a time and keeps the two apart", async () => {
    const calls = stub();
    renderPage("ventilation");
    await waitFor(() => expect(calls.some((call) => call.url.includes("window=a"))).toBe(true));
    fireEvent.click(document.querySelector('[data-window="b"]') as HTMLElement);
    await waitFor(() => expect(calls.some((call) => call.url.includes("window=b"))).toBe(true));
    expect(document.body.textContent ?? "").toMatch(/window b/i);
    expect(document.body.textContent ?? "").toMatch(/no reporting path/i);
  });
});
