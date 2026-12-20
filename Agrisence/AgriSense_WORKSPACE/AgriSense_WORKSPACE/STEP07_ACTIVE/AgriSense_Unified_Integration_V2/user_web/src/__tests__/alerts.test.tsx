import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { AlertsPage } from "../pages/Alerts";

/**
 * UX-CP04-C — alerts against a stubbed BFF that answers with the farm's own shapes.
 *
 * The controls are about what the page is allowed to claim: a sweep happens for one named
 * scope, severity and the producing service are shown, a notification is never reported as
 * delivered, and the durable record is the farm's audit chain rather than this page's log.
 */

const SCOPE = { farm: "farm-a", plot: "plot-1" };

const SESSION = {
  actor: { id: "usr-1", role: "OWNER" },
  scope: { farm: "farm-a", plot: "plot-1", global: false },
  memberships: [{ farm: "farm-a", plot: "plot-1" }],
  expiresAtUtc: new Date(Date.now() + 3600_000).toISOString()
};

const ALERT = {
  alertId: "alr-1", incidentId: "inc-1", state: "ACTIVE", severity: "S1",
  factKind: "inference_degraded", sourceFamily: "g03.capture", sourceRecordId: "capture:job-1",
  sourceState: "UNAVAILABLE_OR_DEGRADED", scope: SCOPE, occurrences: 2, version: 3,
  firstSeenUtc: "2026-12-17T08:00:00Z", lastSeenUtc: "2026-12-17T09:00:00Z",
  ackedUtc: null, ackedBy: null, resolvedUtc: null, resolvedBy: null,
  resolutionEvidenceId: null
};

function stubBff({ alerts = [ALERT], delivery = "disabled" } = {}) {
  const calls: { url: string; init?: RequestInit }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push({ url, init });
    const reply = (body: unknown, status = 200) =>
      new Response(JSON.stringify(body), {
        status, headers: { "Content-Type": "application/json" }
      });
    if (url.includes("/api/bff/session")) return reply(SESSION);
    if (url.includes("/api/bff/alerts/sync")) {
      return reply({ contract: "g0-alert-http/1", scope: SCOPE, capturesConsidered: 4,
                     admittedCount: 1, skippedCount: 3, delivery: "disabled",
                     admitted: [ALERT] });
    }
    if (url.includes("/api/bff/alerts/summary")) {
      return reply({ contract: "g0-alert-http/1",
                     counts: { ACTIVE: alerts.length, ACKNOWLEDGED: 0, RESOLVED: 0, MUTED: 0 },
                     scopeFilter: SCOPE, delivery });
    }
    if (url.includes("/api/bff/alerts")) {
      return reply({ contract: "g0-alert-http/1", scopeFilter: SCOPE, delivery, alerts });
    }
    return reply({});
  }));
  return calls;
}

function renderAlerts(scope: { farm: string; plot: string | null } = SCOPE) {
  window.localStorage.setItem("agrisense.notebook.scope", JSON.stringify(scope));
  return render(
    <PreferencesProvider>
      <I18nProvider>
        <SessionProvider>
          <AlertsPage />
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

describe("alerts", () => {
  it("shows severity and the producing service, never the raw source code", async () => {
    stubBff();
    renderAlerts();
    expect(await screen.findByText(/image analysis could not run/i)).toBeTruthy();
    expect(screen.getByText(/Severity S1/)).toBeTruthy();
    expect(screen.getByText(/From a camera capture/)).toBeTruthy();
    expect(screen.queryByText(/g03\.capture/)).toBeNull();
  });

  it("states that notifications are not delivered from this host", async () => {
    stubBff();
    renderAlerts();
    expect(await screen.findByText(/not delivered from this host/i)).toBeTruthy();
    expect(screen.queryByText(/delivered successfully|notification sent/i)).toBeNull();
  });

  it("sweeps the named scope and reports what it admitted", async () => {
    const calls = stubBff();
    renderAlerts();
    await screen.findByText(/image analysis could not run/i);
    fireEvent.click(screen.getByRole("button", { name: /check the farm's records/i }));
    expect(await screen.findByText(/1 admitted from 4 captures considered/i)).toBeTruthy();
    const posted = calls.find((call) => call.url.includes("/api/bff/alerts/sync"));
    expect(JSON.parse(String(posted?.init?.body))).toEqual({ farm: "farm-a", plot: "plot-1" });
  });

  it("acknowledges with the version it actually saw and records the act", async () => {
    const calls = stubBff();
    renderAlerts();
    await screen.findByText(/image analysis could not run/i);
    fireEvent.click(screen.getByRole("button", { name: /acknowledge/i }));
    expect(await screen.findByText(/Acknowledged:/)).toBeTruthy();
    const posted = calls.find((call) => call.url.includes("/acknowledge"));
    expect(JSON.parse(String(posted?.init?.body))).toEqual({ version: 3 });
  });

  it("refuses to sweep without a concrete farm", async () => {
    const calls = stubBff();
    renderAlerts({ farm: "*", plot: null });
    expect(await screen.findByText(/choose a farm and plot/i)).toBeTruthy();
    expect(calls.some((call) => call.url.includes("/api/bff/alerts/sync"))).toBe(false);
  });
});
