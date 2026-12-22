import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider, useSession } from "../state/Session";
import { ReportsPage } from "../pages/Reports";
import { readLastJourney, rememberJourney } from "../state/lastJourney";
import type { FarmScope, JourneyAnswer } from "../api/contract";

/**
 * UX-R1.1-C: a report is about one place, one account and one reading of the farm. Delayed
 * replies, refused sections and a second account are injected here.
 */
const farms = { count: 1, farms: [{ farm: "farm-a", label: "North", timezone: "Africa/Cairo", described: true, revision: 1, role: "OWNER", characteristics: {}, plots: [
  { plot: "plot-1", label: "House 1", environment: "greenhouse", revision: 1, characteristics: {} },
  { plot: "plot-2", label: "Open block", environment: "open_field", revision: 1, characteristics: {} }] }] };
let user = "usr-1"; let global = false; let signedIn = true;
let held: { url: string; go: () => void }[] = []; let hold: RegExp | null = null;
let fail: Record<string, number> = {}; let accounting: unknown; let seasons: unknown[];
const session = () => ({ actor: { id: user, role: "OPERATOR" },
  scope: global ? { farm: "*", plot: null, global: true } : { farm: "farm-a", plot: "plot-1", global: false },
  memberships: global ? [{ farm: "*", plot: null }] : [{ farm: "farm-a", plot: "plot-1" }, { farm: "farm-a", plot: "plot-2" }],
  expiresAtUtc: new Date(Date.now() + 3.6e6).toISOString() });
const water = (plot: string) => ({ operationsRead: true, operationCount: 9, lastOperation: null, accounting,
  history: Array.from({ length: 6 }, (_, index) => ({ operationId: `op-${plot}-${index}`, status: "confirmed", doseMl: 35, reservedMl: 35, requestedMl: 150,
    deliveredMl: plot === "plot-1" ? 111 : 222, uncertainMl: 0, createdAtUtc: "2026-12-20T09:00:00Z" })) });

beforeEach(() => {
  window.localStorage.clear(); window.sessionStorage.clear();
  user = "usr-1"; global = false; signedIn = true; held = []; hold = null; fail = {};
  accounting = { today: "2026-12-20", deliveredTodayMl: 5, reservedTodayMl: 0, uncertainTodayMl: 0, deliveredLifetimeMl: 5, note: "farm note in English" };
  seasons = [{ cropSessionId: "cs-1", farm: "farm-a", plot: "plot-1", crop: "tomato", status: "ACTIVE", startedAt: 1766000000, endedAt: null }];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const reply = (body: unknown, status = 200) => new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
    if (url.includes("/api/bff/session")) {
      if (init?.method === "DELETE") { signedIn = false; return reply(null, 204); }
      if (init?.method === "POST") signedIn = true;
      return signedIn ? reply(session()) : reply({}, 401);
    }
    const plot = url.includes("plot=plot-2") ? "plot-2" : "plot-1";
    if (hold?.test(url)) await new Promise<void>((go) => held.push({ url, go }));
    for (const [part, status] of Object.entries(fail)) if (url.includes(part)) return reply({ detail: "raw farm words" }, status);
    if (url.includes("/farms")) return reply(farms);
    if (url.includes("/crop-sessions")) return reply({ cropSessions: seasons });
    if (url.includes("/irrigation/status")) return reply(water(plot));
    if (url.includes("/ventilation/status")) return reply({ state: null, fault: null });
    if (url.includes("/captures")) return reply({ captures: [] });
    if (url.includes("/observations")) return reply({ count: 0, state: "EMPTY", points: [] });
    if (url.includes("/alerts")) return reply({ alerts: [] });
    return reply({});
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

let choose: (scope: FarmScope) => void; let leave: () => Promise<void>; let enter: () => Promise<unknown>; let scopeNow: FarmScope | null;
function Hands() { const s = useSession(); choose = s.selectScope; leave = s.signOut; enter = () => s.signIn("u", "p"); scopeNow = s.scope; return s.status === "signedIn" ? <ReportsPage /> : <p>signed out</p>; }
const open = () => render(<PreferencesProvider><I18nProvider><SessionProvider><Hands /></SessionProvider></I18nProvider></PreferencesProvider>);
const text = () => document.querySelector("article.report")?.textContent ?? "";
const answer = { decision: "evaluated", scenario: "plant_selected_crop", environment: "greenhouse", provenance: null, recommendations: [], skipped: [], refusals: [], climate: null,
  scope: { farm: "farm-a", plot: "plot-1" }, rulePlan: [], rules: [], models: [], missing: { groups: [], blocked: [] }, limits: [], irrigation: null, ventilation: null, safety: null } as unknown as JourneyAnswer;
const bound = (over = {}) => ({ actorId: "usr-1", farm: "farm-a", plot: "plot-1", scenario: "plant_selected_crop", savedAt: "2026-12-20T09:30:00Z", ...over });

describe("a report belongs to one place, one account and one reading", () => {
  it("drops the late reply of the plot that was left", async () => {
    hold = /irrigation\/status.*plot=plot-1/;
    open();
    await waitFor(() => expect(held).toHaveLength(1));
    act(() => choose({ farm: "farm-a", plot: "plot-2" }));
    await waitFor(() => expect(text()).toMatch(/Open block/));
    await waitFor(() => expect(text()).toMatch(/222 ml/));
    await act(async () => { held[0]!.go(); await new Promise((done) => setTimeout(done, 20)); });
    expect(text()).toMatch(/Open block/);
    expect(text()).not.toMatch(/111 ml/);
  });

  it("shows nothing of the old plot while the new one is being read, and cannot print then", async () => {
    open();
    await waitFor(() => expect(text()).toMatch(/111 ml/));
    hold = /irrigation\/status.*plot=plot-2/;
    act(() => choose({ farm: "farm-a", plot: "plot-2" }));
    await waitFor(() => expect(held).toHaveLength(1));
    expect(document.body.textContent).not.toMatch(/111 ml/);
    expect((screen.getByRole("button", { name: /Print/ }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("asks for a plot when none is chosen, and reads none", async () => {
    global = true;
    open();
    expect(await screen.findByRole("button", { name: /House 1/ })).toBeTruthy();
    expect(document.querySelector("article.report")).toBeNull();
    const asked = (fetch as unknown as { mock: { calls: [string][] } }).mock.calls.map(([url]) => String(url));
    expect(asked.some((url) => url.includes("/irrigation/status"))).toBe(false);
  });

  it("says a part could not be read, or may not be read, instead of calling it empty", async () => {
    fail = { "/captures": 503, "/alerts": 403, "/observations": 502, "/crop-sessions": 503 };
    open();
    await waitFor(() => expect(text()).toMatch(/111 ml/));
    expect(text()).not.toMatch(/No photograph has been recorded/);
    expect(text()).not.toMatch(/No alert stands/);
    expect(text()).not.toMatch(/accepted no reading/);
    expect(text()).not.toMatch(/No crop session is open/);
    expect(text().match(/could not be read/g)!.length).toBeGreaterThanOrEqual(3);
    expect(text()).toMatch(/may not read this part/);
    expect(text()).not.toMatch(/raw farm words/);
  });

  it("does not print an absent total as zero, nor a capped list as a total", async () => {
    accounting = null;
    open();
    await waitFor(() => expect(text()).toMatch(/111 ml/));
    expect(text()).not.toMatch(/\b0 ml/);
    expect(text()).not.toMatch(/666 ml/);
    expect(text()).toMatch(/6 newest of 9/);
    expect(text()).toMatch(/keeps no practice water totals/);
  });

  it("clears the page, the stored answer and the place when the reader signs out", async () => {
    rememberJourney(answer, bound());
    open();
    await waitFor(() => expect(text()).toMatch(/111 ml/));
    act(() => choose({ farm: "farm-a", plot: "plot-2" }));
    await act(async () => { await leave(); });
    expect(document.querySelector("article.report")).toBeNull();
    expect(readLastJourney()).toBeNull();
    // Another account on the same browser starts at its own place, not at the last reader's.
    user = "usr-2";
    await act(async () => { await enter(); });
    expect(scopeNow).toMatchObject({ farm: "farm-a", plot: "plot-1" });
  });

  it("clears the page when the farm revokes the session", async () => {
    open();
    await waitFor(() => expect(text()).toMatch(/111 ml/));
    fail = { "/irrigation/status": 401 }; signedIn = false;
    fireEvent.click(screen.getByRole("button", { name: /Refresh/ }));
    await waitFor(() => expect(document.querySelector("article.report")).toBeNull());
    expect(document.body.textContent).not.toMatch(/111 ml/);
  });

  it("keeps the asked crop apart from the season's crop, and an old answer apart from today's reading", async () => {
    rememberJourney(answer, bound({ savedAt: "2025-11-01T09:30:00Z", example: true,
      asked: { crop: "cucumber", stage: "vegetative", period: null, month: 4, numbers: { ph: 6.5, soil_moisture: 35 }, how: { ph: "soil_water_1:2" }, house: {} } } as never));
    open();
    await waitFor(() => expect(text()).toMatch(/Cucumber|cucumber/));
    expect(text()).toMatch(/not the crop now in season/);
    expect(text()).toMatch(/before the season now open/);
    expect(text()).toMatch(/example/i);
    expect(text()).toMatch(/6\.5/);
    expect(text()).toMatch(/Asked on/); // its own date, apart from the reading's
    expect(text()).toMatch(/Read from the farm on/);
  });

  it("does not present an ended season as the current one", async () => {
    seasons = [{ cropSessionId: "cs-0", farm: "farm-a", plot: "plot-1", crop: "tomato", status: "ENDED", startedAt: 1750000000, endedAt: 1760000000 }];
    open();
    await waitFor(() => expect(text()).toMatch(/111 ml/));
    expect(text()).toMatch(/No crop is in season/);
    expect(text()).toMatch(/Last season/);
  });
});
