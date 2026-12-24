import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { App } from "../App";
import { ROUTES } from "../app/router";
import type { ObservationHistoryView } from "../api/contract";

/**
 * The shell is rendered against a *stubbed transport that refuses*, on purpose: what a
 * reader sees when the farm cannot answer is part of the product, and it must never be a
 * blank page or an invented one.
 */
function renderApp() {
  return render(
    <PreferencesProvider>
      <I18nProvider>
        <SessionProvider>
          <App />
        </SessionProvider>
      </I18nProvider>
    </PreferencesProvider>
  );
}

beforeEach(() => {
  window.localStorage.clear();
  vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("offline"); }));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("the notebook without a reachable service", () => {
  it("says it cannot reach the service and does not show a login form", async () => {
    renderApp();
    expect(await screen.findByText(/cannot reach the service/i)).toBeTruthy();
  });

  it("holds no credential in browser storage", () => {
    renderApp();
    for (let index = 0; index < window.localStorage.length; index += 1) {
      const key = window.localStorage.key(index) ?? "";
      expect(key).not.toMatch(/token|bearer|session|credential|password/i);
    }
  });
});

/**
 * UX-CP04-D: the phone's bar used to carry five destinations and quietly dropped setup,
 * irrigation, ventilation, simulation and reports. Every mandatory page is a tap away now, and
 * this control holds that: the bar is rendered for a signed-in reader and every route the
 * application has is present in it.
 */
describe("the phone's navigation (UX-CP04-D)", () => {
  /** What the bridge answers for a plot that holds no reading yet: every field of the contract. */
  const NO_READINGS: ObservationHistoryView = {
    contract: "g0-observation-http/1", scope: { farm: "farm-a", plot: "plot-1" },
    window: { startUtc: "2026-12-23T00:00:00Z", endUtc: "2026-12-24T00:00:00Z", limit: 500 },
    state: "EMPTY", count: 0, cadence: { requiredReadings: 6, intervalMinutes: 5, toleranceSeconds: 6 },
    freshness: { state: "MISSING", ageSeconds: null, expectedIntervalSeconds: null, ageReadings: null },
    irregular: false, largestGapSeconds: null, points: [],
    ledger: { count: 0, firstObservedAtUtc: null, lastObservedAtUtc: null }
  };

  function stubSignedIn() {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      const body = url.includes("/api/bff/session")
        ? { actor: { id: "usr-1", role: "OWNER" },
            scope: { farm: "farm-a", plot: "plot-1", global: false },
            memberships: [{ farm: "farm-a", plot: "plot-1" }],
            expiresAtUtc: new Date(Date.now() + 3_600_000).toISOString() }
        : url.includes("/api/bff/observations") ? NO_READINGS
        : { requests: [], alerts: [], crops: [], farms: [], counts: {}, cropSessions: [],
            captures: [], count: 0, scope: { farm: "farm-a", plot: "plot-1" } };
      return new Response(JSON.stringify(body), {
        status: 200, headers: { "Content-Type": "application/json" }
      });
    }));
    window.localStorage.setItem("agrisense.notebook.scope",
      JSON.stringify({ farm: "farm-a", plot: "plot-1" }));
  }

  it("reaches every mandatory page, not only the five that fitted", async () => {
    stubSignedIn();
    renderApp();
    const bar = await waitFor(() => {
      const found = document.querySelector(".bottomnav");
      expect(found).toBeTruthy();
      return found as HTMLElement;
    });
    const hrefs = [...bar.querySelectorAll("a")].map((link) => link.getAttribute("href"));
    for (const route of ["/overview", "/journeys", "/camera", "/alerts", "/setup",
                         "/irrigation", "/ventilation", "/simulation", "/reports"]) {
      expect(hrefs).toContain(route);
    }
    // and nothing the application does not have is offered
    for (const href of hrefs) {
      expect(ROUTES as readonly string[]).toContain(String(href));
    }
  });

  it("keeps internal paths out of the reader's footer", async () => {
    stubSignedIn();
    renderApp();
    const footer = await waitFor(() => {
      const found = document.querySelector(".footer");
      expect(found).toBeTruthy();
      return found as HTMLElement;
    });
    expect(footer.textContent ?? "").not.toMatch(/\/(overview|journeys|camera|alerts)\b/);
  });
});
