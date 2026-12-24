import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider, useSession } from "../state/Session";
import { AlertsPage } from "../pages/Alerts";

/**
 * UX-CP04-C, UX-R5 — alerts against a stubbed BFF that answers with the farm's own shapes.
 *
 * The controls are about what the page is allowed to claim: a sweep happens for one named
 * scope, having seen an alert is not having solved it, a message is never reported as delivered,
 * and an incomplete check is never reported as a clean one.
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

const FARMS = { count: 1, farms: [{ farm: "farm-a", label: "Nile farm", described: true, plots: [
  { plot: "plot-1", label: "East house", environment: "greenhouse" }, { plot: "plot-2", label: "West house", environment: "greenhouse" }] }] };
const ACCOUNT = (permissions: string[]) => ({ userId: "usr-1", roles: ["OPERATOR"], scopes: [{ farm: "farm-a", plot: null, role: "OPERATOR", permissions }] });

function stubBff({ alerts = [ALERT], delivery = "disabled", sync = {}, act, permissions = ["alerts:read", "alerts:act"], list, session = SESSION }: {
  alerts?: unknown[]; delivery?: string | null; sync?: object; act?: [unknown, number]; permissions?: string[];
  list?: (url: string) => [unknown, number] | Promise<[unknown, number]>; session?: unknown;
} = {}) {
  const calls: { url: string; init?: RequestInit }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push({ url, init });
    const reply = (body: unknown, status = 200) =>
      new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
    if (url.includes("/api/bff/session")) return reply(session);
    if (url.includes("/api/bff/farms")) return reply(FARMS);
    if (url.includes("/api/bff/account")) return reply(ACCOUNT(permissions));
    if (url.includes("/api/bff/alerts/sync")) {
      return reply({ contract: "g0-alert-http/1", scope: SCOPE, capturesConsidered: 4, admittedCount: 1, knownCount: 0,
                     skippedCount: 0, unreadCount: 0, delivery: "disabled", admitted: [ALERT], ...sync });
    }
    if (url.endsWith("/acknowledge") || url.endsWith("/resolve")) {
      return reply(...(act ?? [{ ...ALERT, state: "ACKNOWLEDGED", version: 4, ackedUtc: "2026-12-17T10:00:00Z" }, 200] as [unknown, number]));
    }
    if (url.includes("/api/bff/alerts/summary")) return reply({ contract: "g0-alert-http/1", counts: {}, scopeFilter: SCOPE, delivery });
    if (url.includes("/api/bff/alerts")) return reply(...(list ? await list(url) : [{ alerts, delivery }, 200] as [unknown, number]));
    return reply({});
  }));
  return calls;
}

function Move() {
  const { selectScope } = useSession();
  return <button type="button" onClick={() => selectScope({ farm: "farm-a", plot: "plot-2" })}>move</button>;
}

function renderAlerts(scope: { farm: string; plot: string | null } = SCOPE) {
  window.localStorage.setItem("agrisense.notebook.scope", JSON.stringify(scope));
  return render(
    <PreferencesProvider>
      <I18nProvider>
        <SessionProvider>
          <AlertsPage /><Move />
        </SessionProvider>
      </I18nProvider>
    </PreferencesProvider>
  );
}

const TITLE = "A saved photo could not be checked";

beforeEach(() => {
  window.localStorage.clear();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("alerts", () => {
  it("shows how serious an alert is and names the place, never a service or a code", async () => {
    stubBff();
    renderAlerts();
    expect(await screen.findByRole("heading", { name: TITLE })).toBeTruthy();
    expect(screen.getByText("Urgent")).toBeTruthy();
    expect(await screen.findByText("East house · Nile farm")).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/g03|G04|capture:|inference_degraded|farm-a|\bhost\b/);
  });

  it("says that nobody is told about an alert, and claims nothing when the farm does not say", async () => {
    stubBff();
    renderAlerts();
    expect(await screen.findByText(/no messages are sent/i)).toBeTruthy();
    expect(screen.getByText(/calls, texts or emails nobody/i)).toBeTruthy();
    cleanup();
    stubBff({ delivery: null });
    renderAlerts();
    expect(await screen.findByText(/not known whether messages are sent/i)).toBeTruthy();
  });

  it("checks one named place and tells new alerts from records the farm could not use", async () => {
    const calls = stubBff();
    renderAlerts();
    fireEvent.click(await screen.findByRole("button", { name: /look for new problems/i }));
    expect(await screen.findByText("New alerts: 1.")).toBeTruthy();
    const posted = calls.find((call) => call.url.includes("/api/bff/alerts/sync"));
    expect(JSON.parse(String(posted?.init?.body))).toEqual({ farm: "farm-a", plot: "plot-1" });
    cleanup();
    // a check in which nothing could be read is not a check that found nothing
    stubBff({ alerts: [], sync: { admittedCount: 0, skippedCount: 3, unreadCount: 2, oldCount: 1, admitted: [] } });
    renderAlerts();
    fireEvent.click(await screen.findByRole("button", { name: /look for new problems/i }));
    expect(await screen.findByText(/no longer count as current: 1/i)).toBeTruthy();
    expect(await screen.findByText(/could not use: 2\. there may be problems this page does not show/i)).toBeTruthy();
  });

  it("does not check anything by itself when the page opens", async () => {
    const calls = stubBff();
    renderAlerts();
    await screen.findByRole("heading", { name: TITLE });
    expect(calls.some((call) => call.init?.method === "POST")).toBe(false);
  });

  it("acknowledges with the version it saw, and says that this solves nothing", async () => {
    const calls = stubBff();
    renderAlerts();
    await screen.findByRole("heading", { name: TITLE });
    expect(screen.queryByRole("button", { name: /ask the farm to close it/i })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "I have seen it" }));
    expect(await screen.findByText(/marked as seen\. the problem itself is not solved/i)).toBeTruthy();
    const posted = calls.find((call) => call.url.includes("/acknowledge"));
    expect(JSON.parse(String(posted?.init?.body))).toEqual({ version: 3 });
    // the answer to the act is shown although the list was read before it
    expect(screen.getByRole("button", { name: /ask the farm to close it/i })).toBeTruthy();
    expect(screen.queryByText(/its records show that the problem ended/i)).toBeNull();
  });

  it("keeps an alert open when the farm has no record that the problem ended", async () => {
    const seen = { ...ALERT, state: "ACKNOWLEDGED", ackedUtc: "2026-12-17T10:00:00Z" };
    stubBff({ alerts: [seen], act: [{ detail: { code: "NO_RECOVERY_EVENT", detail: "NO_RECOVERY_EVENT: raw" } }, 409] });
    renderAlerts();
    fireEvent.click(await screen.findByRole("button", { name: /ask the farm to close it/i }));
    expect(await screen.findByText(/did not close it\. its records do not show yet/i)).toBeTruthy();
    expect(screen.queryByText(/someone else changed/i)).toBeNull();
    expect(document.body.textContent).not.toContain("NO_RECOVERY");
  });

  it("says when somebody else was first", async () => {
    stubBff({ act: [{ detail: { code: "STATE_CONFLICT", detail: "raw" } }, 409] });
    renderAlerts();
    fireEvent.click(await screen.findByRole("button", { name: "I have seen it" }));
    expect(await screen.findByText(/someone else changed this alert first/i)).toBeTruthy();
  });

  it("offers no act to an account that may only read", async () => {
    stubBff({ permissions: ["alerts:read"] });
    renderAlerts();
    expect(await screen.findByText(/can read alerts here, but not act on them/i)).toBeTruthy();
    expect(await screen.findByRole("heading", { name: TITLE })).toBeTruthy();
    for (const name of [/i have seen it/i, /look for new problems/i]) expect(screen.queryByRole("button", { name })).toBeNull();
  });

  it("keeps nothing of one plot on another, not even an answer that comes late", async () => {
    let release: () => void = () => undefined;
    const gate = new Promise<void>((done) => { release = done; });
    stubBff({ list: async (url) => {
      if (url.includes("plot-2")) return [{ alerts: [] }, 200];
      await gate;
      return [{ alerts: [ALERT] }, 200];
    } });
    renderAlerts();
    fireEvent.click(await screen.findByText("move"));
    expect(await screen.findByText("No alert for this place")).toBeTruthy();
    release();
    await new Promise((done) => setTimeout(done, 30));
    expect(screen.queryByRole("heading", { name: TITLE })).toBeNull();
  });

  it("does not say that there is no alert when the list could not be read, and recovers", async () => {
    let down = true;
    stubBff({ list: () => (down ? [{ detail: "x" }, 503] : [{ alerts: [ALERT] }, 200]) });
    renderAlerts();
    const retry = await screen.findByRole("button", { name: /try again|retry/i });
    expect(screen.queryByText("No alert for this place")).toBeNull();
    down = false;
    fireEvent.click(retry);
    expect(await screen.findByRole("heading", { name: TITLE })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /try again|retry/i })).toBeNull();
  });

  it("skips no heading level when there is no alert or the list could not be read", async () => {
    for (const [list, says] of [[() => [{ alerts: [] }, 200], "No alert for this place"], [() => [{ detail: "x" }, 503], null]] as const) {
      stubBff({ list: list as () => [unknown, number] });
      renderAlerts();
      if (says) await screen.findByRole("heading", { name: says }); else await screen.findByRole("button", { name: /try again|retry/i });
      const levels = screen.getAllByRole("heading").map((heading) => Number(heading.tagName[1]));
      expect(levels.length).toBeGreaterThan(1);
      levels.forEach((level, index) => expect(level).toBeLessThanOrEqual((levels[index - 1] ?? 0) + 1));
      cleanup();
    }
  });

  it("asks for a place instead of checking a whole wildcard", async () => {
    const calls = stubBff({ session: { ...SESSION, scope: { farm: "*", plot: null, global: true }, memberships: [] } });
    renderAlerts({ farm: "*", plot: null });
    expect(await screen.findByRole("button", { name: /east house/i })).toBeTruthy();
    expect(calls.some((call) => call.url.includes("/api/bff/alerts"))).toBe(false);
  });
});
