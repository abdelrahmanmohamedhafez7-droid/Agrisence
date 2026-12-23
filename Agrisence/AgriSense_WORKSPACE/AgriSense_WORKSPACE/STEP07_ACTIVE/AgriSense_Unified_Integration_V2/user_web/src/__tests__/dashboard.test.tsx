import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { OverviewPage } from "../pages/Overview";

/**
 * UX-CP03-B — the dashboard, against a stubbed BFF that answers with exactly the shapes the
 * farm serves. The controls here are about truthfulness rather than layout: an empty history
 * is not a zero, a stale record says so, a synthetic record is labelled, a gap is not joined,
 * and a metric the farm did not report is a dash with a reason.
 */

type Row = { farm: string; plot: string };

const SCOPE: Row = { farm: "farm-a", plot: "plot-1" };

function point(minutesAgo: number, values: Record<string, number>,
               origin = "field_sensor") {
  const observed = new Date(Date.now() - minutesAgo * 60_000).toISOString().replace(/\.\d+Z$/, "Z");
  return {
    observationId: `obs-${minutesAgo}`, observedAtUtc: observed, receivedAtUtc: observed,
    sequence: 1, origin, values,
    units: { Tair: "°C", Rhair: "%RH", CO2air: "ppm", Iglob: "W/m²" },
    provenance: { Tair: "field_sensor", Rhair: "field_sensor", CO2air: "field_sensor",
                  Iglob: "external_provider" }
  };
}

function historyAnswer(overrides: Record<string, unknown> = {}) {
  const now = Date.now();
  const points = [
    point(20, { Tair: 24.1, Rhair: 62, CO2air: 520, Iglob: 310 }),
    point(15, { Tair: 24.6, Rhair: 61, CO2air: 525, Iglob: 340 }),
    point(1, { Tair: 25.2, Rhair: 60, CO2air: 530, Iglob: 260 })
  ];
  return {
    contract: "g0-observation-http/1",
    scope: SCOPE,
    window: {
      startUtc: new Date(now - 6 * 3600 * 1000).toISOString().replace(/\.\d+Z$/, "Z"),
      endUtc: new Date(now).toISOString().replace(/\.\d+Z$/, "Z"),
      limit: 500
    },
    state: "RECORDED",
    count: points.length,
    cadence: { requiredReadings: 6, intervalMinutes: 5, toleranceSeconds: 6 },
    freshness: { state: "FRESH", ageSeconds: 60, expectedIntervalSeconds: 300, ageReadings: 0.2 },
    irregular: false,
    largestGapSeconds: 300,
    points,
    ledger: { count: points.length, firstObservedAtUtc: points[0]?.observedAtUtc ?? null,
              lastObservedAtUtc: points[2]?.observedAtUtc ?? null },
    ...overrides
  };
}

const SESSION = {
  actor: { id: "usr-1", role: "OWNER" },
  scope: { farm: "farm-a", plot: "plot-1", global: false },
  memberships: [{ farm: "farm-a", plot: "plot-1" }],
  expiresAtUtc: new Date(Date.now() + 3600_000).toISOString()
};

const IRRIGATION = {
  scope: SCOPE, recorded: true, simulated: true, physicalPumpCommand: false,
  actuationEnabled: false,
  accounting: { today: "2026-12-20", deliveredTodayMl: 0, reservedTodayMl: 0,
                uncertainTodayMl: 0, deliveredLifetimeMl: 0, currentCycleStatus: null,
                currentCycleBudgetMl: null, currentCycleUsageMl: 0, note: null },
  operationCount: 0, lastOperation: null
};

const VENTILATION = {
  scope: SCOPE, assessedAtUtc: new Date().toISOString(),
  state: { state: "uninitialized", reportedState: "unknown", reportedQuality: "unknown",
           positionTrusted: false, initializationConfirmed: false, initializationTimestamp: null,
           desiredState: null, stateVersion: 0, awaitingReconciliation: false,
           manualOverride: null, activeVentilationReasons: null },
  fault: { feedbackStatus: "unavailable", feedbackFreshness: "not_established",
           communicationStatus: "unavailable", suspectedActuatorJam: "unknown", issues: [] }
};

function stubBff(answers: {
  history?: unknown; irrigation?: unknown; ventilation?: unknown;
} = {}) {
  const calls: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    calls.push(url);
    const body = (() => {
      if (url.includes("/api/bff/session")) return SESSION;
      if (url.includes("/api/bff/observations")) return answers.history ?? historyAnswer();
      if (url.includes("/api/bff/irrigation/status")) return answers.irrigation ?? IRRIGATION;
      if (url.includes("/api/bff/ventilation/status")) return answers.ventilation ?? VENTILATION;
      if (url.includes("/api/bff/context")) return { farms: [], crops: [], degraded: null };
      if (url.includes("/api/bff/farms")) {
        return { count: 1, farms: [{
          farm: "farm-a", label: "North field", timezone: "Africa/Cairo", described: true,
          revision: 1, role: "OWNER", characteristics: {},
          plots: [{ plot: "plot-1", label: "House 1", environment: "greenhouse", revision: 1,
                    characteristics: {} }]
        }] };
      }
      if (url.includes("/api/bff/crop-sessions")) {
        return { count: 1, cropSessions: [{ cropSessionId: "cs-1", farm: "farm-a", plot: "plot-1",
          crop: "tomato", status: "ACTIVE", startedAt: 1, endedAt: null, revision: 1 }] };
      }
      if (url.includes("/api/bff/alerts/summary")) {
        return { counts: { ACTIVE: 0, ACKNOWLEDGED: 0, RESOLVED: 2, MUTED: 0 }, total: 2 };
      }
      if (url.includes("/api/bff/capture-requests")) return { requests: [] };
      if (url.includes("/api/bff/alerts")) return { alerts: [] };
      return {};
    })();
    return new Response(JSON.stringify(body), {
      status: 200, headers: { "Content-Type": "application/json" }
    });
  }));
  return calls;
}

function renderDashboard() {
  window.localStorage.setItem("agrisense.notebook.scope", JSON.stringify(SCOPE));
  return render(
    <PreferencesProvider>
      <I18nProvider>
        <SessionProvider>
          <OverviewPage />
        </SessionProvider>
      </I18nProvider>
    </PreferencesProvider>
  );
}

beforeEach(() => {
  window.localStorage.clear();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("the dashboard reads accepted history and nothing else", () => {
  it("shows the readings the farm recorded, with their unit", async () => {
    stubBff();
    renderDashboard();
    expect((await screen.findAllByText("Air temperature")).length).toBeGreaterThan(0);
    await waitFor(() => expect(screen.getAllByText(/25\.2/).length).toBeGreaterThan(0));
  });

  it("asks for one farm and one plot, never a wildcard", async () => {
    const calls = stubBff();
    renderDashboard();
    await screen.findAllByText("Air temperature");
    const historyCall = calls.find((url) => url.includes("/api/bff/observations"));
    expect(historyCall).toBeTruthy();
    expect(historyCall).toContain("farm=farm-a");
    expect(historyCall).toContain("plot=plot-1");
    expect(historyCall).not.toContain("%2A");
  });

  it("calls an empty window empty, not zero", async () => {
    stubBff({ history: historyAnswer({
      // The ledger's newest time is the whole farm service's, not this plot's.
      state: "EMPTY", count: 0, points: [], ledger: { count: 9, firstObservedAtUtc: null, lastObservedAtUtc: "2026-12-22T20:33:25Z" },
      freshness: { state: "MISSING", ageSeconds: null, expectedIntervalSeconds: 300,
                   ageReadings: null }
    }) });
    renderDashboard();
    expect(await screen.findByText(/No readings in this time/)).toBeTruthy();
    expect(screen.getByText(/not a reading of zero/)).toBeTruthy();
    expect(await screen.findByText(/Check this plot without a sensor/)).toBeTruthy();
    expect(screen.queryByText(/newest reading is from/)).toBeNull();
  });

  it("says a stale record is stale", async () => {
    stubBff({ history: historyAnswer({
      freshness: { state: "STALE", ageSeconds: 5400, expectedIntervalSeconds: 300,
                   ageReadings: 18 }
    }) });
    renderDashboard();
    expect(await screen.findByText("Stale")).toBeTruthy();
  });

  it("labels a synthetic record as demonstration data", async () => {
    stubBff({ history: historyAnswer({
      points: [point(20, { Tair: 24.1 }, "synthetic_demo"), point(15, { Tair: 24.6 }, "synthetic_demo")]
    }) });
    renderDashboard();
    expect((await screen.findAllByText(/Demonstration data \(synthetic\)/)).length)
      .toBeGreaterThan(0);
    expect(screen.getByText(/they are not measurements of this farm/)).toBeTruthy();
  });

  it("reports a cadence break instead of joining across it", async () => {
    const now = Date.now();
    stubBff({ history: historyAnswer({
      points: [
        point(120, { Tair: 24.0 }), point(115, { Tair: 24.2 }), point(20, { Tair: 27.4 })
      ],
      irregular: true, largestGapSeconds: 5700, window: {
        startUtc: new Date(now - 6 * 3600 * 1000).toISOString().replace(/\.\d+Z$/, "Z"),
        endUtc: new Date(now).toISOString().replace(/\.\d+Z$/, "Z"), limit: 500
      }
    }) });
    renderDashboard();
    expect(await screen.findByText("A break in the readings")).toBeTruthy();
    expect(screen.getByText(/breaks there instead of joining/)).toBeTruthy();
  });

  it("says soil is not instrumented rather than drawing an empty gauge", async () => {
    stubBff();
    renderDashboard();
    expect((await screen.findAllByText("Soil moisture and chemistry")).length).toBeGreaterThan(0);
    expect(screen.getByText(/reports no soil probe/)).toBeTruthy();
  });

  it("says the ventilation state the domain reported, in words, for each window", async () => {
    stubBff();
    renderDashboard();
    // The token `uninitialized` is the farm's; the reader gets its meaning, and the page never
    // turns an unestablished position into "closed".
    await waitFor(() => expect(screen.getAllByText("not known now").length).toBeGreaterThan(0));
    expect(screen.getAllByText("No position has been recorded yet.").length).toBe(2);
    expect(screen.queryByText("uninitialized")).toBeNull();
    expect(screen.queryByText("closed")).toBeNull();
  });
});
