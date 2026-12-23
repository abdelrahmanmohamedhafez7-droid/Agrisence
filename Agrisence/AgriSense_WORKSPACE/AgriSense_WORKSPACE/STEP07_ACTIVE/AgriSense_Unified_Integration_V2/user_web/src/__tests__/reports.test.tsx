import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { ReportsPage } from "../pages/Reports";
import { rememberJourney } from "../state/lastJourney";
import type { JourneyAnswer } from "../api/contract";

/**
 * UX-CP05-E — the report is a document.
 *
 * It prints what the farm recorded, draws its one chart as SVG (so it survives printing), and
 * where a section has nothing it says so instead of estimating.
 */
const SESSION = {
  actor: { id: "usr-1", role: "OWNER" },
  scope: { farm: "farm-a", plot: "plot-1", global: false },
  memberships: [{ farm: "farm-a", plot: "plot-1" }],
  expiresAtUtc: new Date(Date.now() + 3600_000).toISOString()
};
const FARMS = { count: 1, farms: [{ farm: "farm-a", label: "North", described: true, revision: 1,
  role: "OWNER", plots: [{ plot: "plot-1", label: "House 1", environment: "greenhouse",
                            revision: 1, characteristics: {} }] }] };
const SEASONS = { count: 1, cropSessions: [{ cropSessionId: "cs-1", farm: "farm-a",
  plot: "plot-1", crop: "tomato", status: "ACTIVE", startedAt: 1766000000000,
  endedAt: null, revision: 1 }] };
const STATUS = { scope: { farm: "farm-a", plot: "plot-1" }, recorded: true, simulated: true,
  physicalPumpCommand: false, actuationEnabled: false,
  accounting: { today: "2026-12-20", deliveredTodayMl: 0, reservedTodayMl: 0,
    uncertainTodayMl: 150, deliveredLifetimeMl: 148, currentCycleStatus: null,
    currentCycleBudgetMl: null, currentCycleUsageMl: null, note: "zero is a real zero" },
  operationCount: 2,
  lastOperation: null,
  history: [{ operationId: "sim-1", status: "awaiting_confirmation", version: 4,
    cycleNumber: 1, doseMl: 150, reservedMl: 0, reservationMl: 0, estimatedRunS: 85.7,
    authorizedRunS: 85.7, deliveredMl: 0, uncertainMl: 150, running: false,
    createdAtUtc: "2026-12-20T09:00:00Z", updatedAtUtc: "2026-12-20T09:10:00Z",
    simulated: true, physicalPumpCommand: false }] };
const WINDOW_A = { scope: { farm: "farm-a", plot: "plot-1" }, window: "a",
  assessedAtUtc: "2026-12-20T09:00:00Z",
  state: { state: "closed", reportedState: "closed", reportedQuality: "ok",
    positionTrusted: true, initializationConfirmed: true, initializationTimestamp: null,
    desiredState: null, stateVersion: 2, awaitingReconciliation: false, manualOverride: null,
    activeVentilationReasons: null },
  fault: { feedbackStatus: "ok", feedbackFreshness: "fresh", communicationStatus: "ok",
           suspectedActuatorJam: false, issues: [] } };
const WINDOW_B = { ...WINDOW_A, window: "b", state: { ...WINDOW_A.state,
  state: "uninitialized", reportedState: "unknown", positionTrusted: false } };
const CAPTURES = { scope: { farm: "farm-a", plot: "plot-1" }, count: 1, physicalCaptureClaimed: false,
  captures: [{ captureId: "cap-bb9ee6f4b7fd3d1c", requestId: "cam-1", receiptId: "rcpt-1",
    admittedAtUtc: "2026-12-20T08:00:00Z", bytesSha256: "cd7d", byteLength: 54465,
    jobId: "job-1", jobState: "PENDING", reason: null, crop: "tomato",
    cropBindingState: "bound", modelVersion: "m1", label: "Tomato___Septoria_leaf_spot",
    confidence: 0.5702, confidenceUnit: "probability" }] };

const ANSWER = {
  decision: "insufficient_data", scenario: "plant_selected_crop", environment: "open_field",
  provenance: null, recommendations: [], skipped: [], refusals: [], climate: null,
  scope: { farm: "farm-a", plot: "plot-1" }, rulePlan: ["rule1"],
  rules: [{ rule: "rule1_soil_analysis", status: "partial_assessment",
            missing: ["salinity", "tds"], reasons: [], reason: null, evaluated: true }],
  models: [], missing: { groups: [], blocked: [] }, limits: [], irrigation: null,
  ventilation: null, safety: null
} as unknown as JourneyAnswer;

/** The binding the report demands: this user, this plot, this question, now. */
const BINDING = { actorId: "usr-1", farm: "farm-a", plot: "plot-1",
  scenario: "plant_selected_crop", savedAt: "2026-12-20T09:30:00Z" };

function stub(failCaptures = false, observations: unknown = { state: "EMPTY", count: 0, points: [] }) {
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body),
      { status, headers: { "Content-Type": "application/json" } });
    if (url.includes("/api/bff/session")) return reply(SESSION);
    if (url.includes("/api/bff/farms")) return reply(FARMS);
    if (url.includes("/api/bff/crop-sessions")) return reply(SEASONS);
    if (url.includes("/api/bff/irrigation/status")) return reply(STATUS);
    if (url.includes("window=b")) return reply(WINDOW_B);
    if (url.includes("/api/bff/ventilation/status")) return reply(WINDOW_A);
    if (url.includes("/api/bff/captures")) {
      return failCaptures ? reply({ detail: "the farm could not be reached" }, 502) : reply(CAPTURES);
    }
    if (url.includes("/api/bff/observations")) return reply(observations);
    return reply({});
  }));
}

function renderReport() {
  window.localStorage.removeItem("agrisense.notebook.scope");
  return render(
    <PreferencesProvider>
      <I18nProvider>
        <SessionProvider><ReportsPage /></SessionProvider>
      </I18nProvider>
    </PreferencesProvider>
  );
}

// The records below carry fixed dates, and a report covers a period: the clock stands still beside them.
beforeEach(() => { vi.useFakeTimers({ toFake: ["Date"], now: Date.parse("2026-12-20T12:00:00Z") }); window.localStorage.clear(); window.sessionStorage.clear(); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe("the plot report (UX-CP05-E)", () => {
  it("carries the plot, the season and the water figures the farm recorded", async () => {
    stub();
    rememberJourney(ANSWER, BINDING);
    renderReport();
    await screen.findByText(/Plot report/);
    expect(screen.getAllByText(/House 1 · North/).length).toBeGreaterThan(0);
    await waitFor(() => expect(document.body.textContent ?? "").toMatch(/148 ml/));
    const text = document.body.textContent ?? "";
    expect(text).toMatch(/Tomato/);
    expect(text).toMatch(/150 ml/);
    // The farm's own English note is not printed raw; the document explains the amounts itself.
    expect(text).not.toMatch(/zero is a real zero/);
    expect(text).toMatch(/practice pump/);
  });

  it("draws the water chart as SVG so it survives printing", async () => {
    stub();
    renderReport();
    const chart = await waitFor(() => {
      const found = document.querySelector(".report-bars");
      expect(found?.querySelector("svg rect")).toBeTruthy();
      return found as HTMLElement;
    });
    expect(chart.getAttribute("aria-label")).toBeTruthy();
    // Only the uncertain amount is above zero: a zero has a number and no bar.
    expect(chart.querySelectorAll("svg rect")).toHaveLength(1);
    expect(chart.textContent ?? "").toMatch(/Recorded/);
    expect(chart.textContent ?? "").toMatch(/Uncertain/);
  });

  it("keeps the two windows apart and reports an unestablished position as untrusted", async () => {
    stub();
    renderReport();
    await screen.findByText(/Window A/);
    const text = document.body.textContent ?? "";
    expect(text).toMatch(/Window A/);
    expect(text).toMatch(/Window B/);
    expect(text).toMatch(/No/);
  });

  it("renders the last journey answer this device ran, with its rules", async () => {
    stub();
    rememberJourney(ANSWER, BINDING);
    renderReport();
    await screen.findByText(/Checks the farm ran/);
    expect(document.body.textContent ?? "").toMatch(/Soil check/);
  });

  it("prints the answer itself, not only the checks behind it", async () => {
    stub();
    rememberJourney({ ...ANSWER, decision: "evaluated", recommendations: [
      { crop: "cucumber", name: "Cucumber", status: "suitable_per_available", score: 100, reasons: [] }
    ] } as unknown as JourneyAnswer, BINDING);
    renderReport();
    const row = (await screen.findByText("Cucumber")).closest("tr");
    expect(row?.textContent).toMatch(/In range/);
    expect(row?.textContent).toMatch(/100 out of 100/);
  });

  it("draws the readings the farm sent, and breaks the line where it sent none", async () => {
    const at = (minutes: number) => new Date(Date.parse("2026-12-20T00:00:00Z") + minutes * 60_000).toISOString();
    stub(false, { state: "RECORDED", count: 4, window: { startUtc: at(0), endUtc: at(1440), limit: 2000 },
      cadence: { requiredReadings: 6, intervalMinutes: 5, toleranceSeconds: 60 },
      points: [0, 5, 600, 605].map((minutes) => ({ observationId: `o${minutes}`, observedAtUtc: at(minutes), origin: "field_sensor",
        values: { Tair: 20 + minutes / 100, Rhair: 60 }, units: {}, provenance: {} })) });
    renderReport();
    const line = await waitFor(() => {
      const found = document.querySelector('svg.report-chart path[data-line="air"]');
      expect(found).toBeTruthy();
      return found!.getAttribute("d")!;
    });
    expect(line.match(/M/g)).toHaveLength(2);
    expect(line.match(/L/g)).toHaveLength(2);
  });

  it("names its own limits on the page, not in a tooltip", async () => {
    stub();
    renderReport();
    await screen.findByText(/What this report does not claim/);
    const text = document.body.textContent ?? "";
    expect(text).toMatch(/No real pump, valve or window was moved/);
    expect(text).toMatch(/not a planting permit/);
    expect(text).toMatch(/Uncertain water may or may not have left/);
  });

  it("leaks no endpoint or raw identifier into the document body", async () => {
    stub();
    renderReport();
    await screen.findByText(/Plot report/);
    const text = document.body.textContent ?? "";
    expect(text).not.toMatch(/\/api\/v1\//);
    expect(text).not.toMatch(/\/api\/bff\//);
  });
});
