import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider, useSession } from "../state/Session";
import { App } from "../App";
import { OverviewPage } from "../pages/Overview";

/**
 * UX-R3 A and C: a page left open keeps itself current, by reading only; what it shows belongs to
 * one account, one plot, one range and one moment; and the picture says no more than the farm did.
 * The fake farm answers with the real shapes. Slow, lost and refused answers are injected here.
 */
type Reply = { status?: number; body: unknown; actor?: string };
type Call = { path: string; plot: string | null; hours: string | null; window: string | null; method: string; at: number };
let calls: Call[]; let actor: string; let member: { farm: string; plot: string }[]; let temps: Record<string, number>;
let special: ((call: Call) => Promise<Reply> | Reply | null) | null; let pump: Record<string, unknown> | null;
let vents: Record<string, Record<string, unknown> | null>; let hidden: boolean;

const iso = (at: number) => new Date(at).toISOString();
const history = (plot: string, hours: number) => ({
  contract: "g0-observation-http/1", scope: { farm: "farm-a", plot }, state: "RECORDED", count: 2,
  window: { startUtc: iso(Date.now() - hours * 3.6e6), endUtc: iso(Date.now()), limit: 2000 },
  cadence: { requiredReadings: 6, intervalMinutes: 5, toleranceSeconds: 6 }, irregular: false, largestGapSeconds: 300, ledger: null,
  freshness: { state: "FRESH", ageSeconds: 60, expectedIntervalSeconds: 300, ageReadings: 0.2 },
  points: [360, 60].map((ago, index) => ({ observationId: `o-${index}`, observedAtUtc: iso(Date.now() - ago * 1000), receivedAtUtc: null, sequence: index,
    origin: "field_sensor", values: { Tair: temps[plot]! + (hours === 72 ? 40 : 0) }, units: { Tair: "°C" }, provenance: { Tair: "field_sensor" } })) });
const windowState = (state: string, trusted: boolean) => ({ state: "initialized", reportedState: state, reportedQuality: "ok", positionTrusted: trusted,
  initializationConfirmed: true, initializationTimestamp: iso(Date.now() - 3.6e6), lastConfirmedAtUtc: null, desiredState: null, stateVersion: 1,
  awaitingReconciliation: false, manualOverride: null, activeVentilationReasons: [] });

function answer(call: Call): unknown {
  if (call.path === "/session") return { actor: { id: actor, role: "OWNER" }, scope: { farm: "farm-a", plot: "plot-1", global: false }, memberships: member, expiresAtUtc: iso(Date.now() + 3.6e6) };
  if (call.path === "/observations") return history(call.plot!, Number(call.hours));
  if (call.path === "/irrigation/status") return { operationsRead: true, simulated: true, physicalPumpCommand: false, readAtUtc: iso(Date.now()), lastOperation: pump, history: [],
    accounting: { today: "2026-12-23", deliveredTodayMl: 0, reservedTodayMl: 0, uncertainTodayMl: 0 } };
  if (call.path === "/ventilation/status") return { assessedAtUtc: iso(Date.now()), window: call.window, fault: { feedbackStatus: "no_current_feedback_contract" },
    activeOperation: (vents[call.window!] as { op?: unknown } | null)?.op ?? null, state: vents[call.window!] };
  if (call.path === "/farms") return { count: 1, farms: [{ farm: "farm-a", label: "North field", timezone: "Africa/Cairo", described: true, revision: 1, role: "OWNER", characteristics: {}, plots: [
    { plot: "plot-1", label: "House 1", environment: "greenhouse", revision: 1, characteristics: {} }, { plot: "plot-2", label: "Open block", environment: "open_field", revision: 1, characteristics: {} }] }] };
  if (call.path === "/crop-sessions") return { count: 0, cropSessions: [] };
  if (call.path === "/alerts/summary") return { counts: { ACTIVE: 0, ACKNOWLEDGED: 0 }, total: 0 };
  if (call.path === "/capture-requests") return { requests: [] };
  return {};
}

beforeEach(() => {
  calls = []; actor = "usr-1"; temps = { "plot-1": 21, "plot-2": 31 }; special = null; pump = null; hidden = false;
  member = [{ farm: "farm-a", plot: "plot-1" }, { farm: "farm-a", plot: "plot-2" }];
  vents = { a: windowState("closed", true), b: windowState("open", true) };
  window.localStorage.clear(); window.sessionStorage.clear();
  Object.defineProperty(document, "hidden", { configurable: true, get: () => hidden });
  vi.useFakeTimers();
  // No hour, day or minute below may look like one of the readings.
  vi.setSystemTime(new Date("2026-12-14T08:00:00Z"));
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://x");
    const call: Call = { path: url.pathname.replace("/api/bff", ""), plot: url.searchParams.get("plot"), hours: url.searchParams.get("hours"),
      window: url.searchParams.get("window"), method: init?.method ?? "GET", at: Date.now() };
    calls.push(call);
    const asked = actor;
    const usual = answer(call);
    const reply = (await special?.(call)) ?? { body: usual };
    return new Response(JSON.stringify(reply.body), { status: reply.status ?? 200, headers: { "Content-Type": "application/json", "x-notebook-actor": reply.actor ?? asked } });
  }));
});
afterEach(() => { vi.useRealTimers(); cleanup(); vi.unstubAllGlobals(); Reflect.deleteProperty(document, "hidden"); });

function Mover() {
  const { selectScope, status } = useSession();
  return <>{["plot-1", "plot-2"].map((plot) => <button key={plot} onClick={() => selectScope({ farm: "farm-a", plot })}>{`go ${plot}`}</button>)}<output>{status}</output></>;
}
const pass = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
const open = async () => {
  render(<PreferencesProvider><I18nProvider><SessionProvider><Mover /><OverviewPage /></SessionProvider></I18nProvider></PreferencesProvider>);
  await pass(300);
};
const press = async (name: string | RegExp) => { fireEvent.click(screen.getByRole("button", { name })); await pass(50); };
const count = (path: string) => calls.filter((call) => call.path === path).length;
const body = () => document.body.textContent ?? "";
const scene = () => document.querySelector(".today-scene") as HTMLElement;

describe("a page left open", () => {
  it("reads again by itself, and only ever reads", async () => {
    await open();
    expect(body()).toContain("21");
    temps["plot-1"] = 23.5;
    await pass(65_000);
    expect(body()).toContain("23.5");
    expect(calls.every((call) => call.method === "GET")).toBe(true);
    expect(calls.some((call) => /sync|transition|simulation/.test(call.path))).toBe(false);
  });
  it("looks more often while a watering is open, and less often when nothing is", async () => {
    await open();
    let before = count("/irrigation/status");
    await pass(60_000);
    const idle = count("/irrigation/status") - before;
    pump = { operationId: "p", status: "command_acknowledged", running: false, simulated: true, physicalPumpCommand: false, mine: true };
    await pass(20_000);
    before = count("/irrigation/status");
    await pass(60_000);
    expect(idle).toBeGreaterThan(0);
    expect(idle).toBeLessThanOrEqual(6);
    expect(count("/irrigation/status") - before).toBeGreaterThan(idle * 1.8);
    expect(count("/irrigation/status") - before).toBeLessThanOrEqual(15);
  });
  it("reads nothing while the tab is hidden, and reads at once when it is looked at", async () => {
    await open();
    hidden = true; document.dispatchEvent(new Event("visibilitychange"));
    const before = calls.length;
    await pass(300_000);
    expect(calls.length).toBe(before);
    temps["plot-1"] = 26.4; hidden = false; document.dispatchEvent(new Event("visibilitychange"));
    await pass(300);
    expect(body()).toContain("26.4");
  });
  it("asks less and less often while the farm does not answer, then recovers on request", async () => {
    await open();
    special = () => ({ status: 503, body: { detail: "x" } });
    await pass(120_000);
    const before = count("/irrigation/status");
    await pass(240_000);
    expect(count("/irrigation/status") - before).toBeLessThanOrEqual(4);
    expect(count("/irrigation/status") - before).toBeGreaterThanOrEqual(1);
    special = null; temps["plot-1"] = 24.2;
    await press("Check now");
    expect(body()).toContain("24.2");
  });
  it("keeps the last reading, its own time and the time of the last check apart", async () => {
    await open();
    expect(body()).toMatch(/Last reading/);
    const first = screen.getByText(/^Checked at/).textContent;
    await pass(61_000);
    expect(screen.getByText(/^Checked at/).textContent).not.toBe(first);
    special = () => ({ status: 503, body: { detail: "x" } });
    await pass(61_000);
    // The numbers stay, marked with the time they were read; the failed try is said.
    expect(body()).toContain("21");
    expect(body()).toMatch(/could not be checked just now/i);
  });
});

describe("whose numbers these are", () => {
  const late = (match: (call: Call) => boolean, ms: number, change?: (reply: Reply) => void) => {
    let used = false;
    special = (call) => {
      if (used || !match(call)) return null;
      used = true;
      const reply: Reply = { body: answer(call) };
      change?.(reply);
      return new Promise((done) => { setTimeout(() => done(reply), ms); });
    };
  };
  it("drops the first answer for a plot when the reader left it and came back", async () => {
    late((call) => call.path === "/observations" && call.plot === "plot-1", 4000);
    await open();
    await press("go plot-2");
    expect(body()).toContain("31");
    temps["plot-1"] = 28.6;
    await press("go plot-1");
    await pass(100);
    expect(body()).toContain("28.6");
    await pass(6000);
    expect(body()).toContain("28.6");
    expect(body()).not.toContain("21 °C");
  });
  it("drops an answer for a range that was left and chosen again", async () => {
    await open();
    late((call) => call.path === "/observations" && call.hours === "72", 4000);
    await press("Last 3 days");
    await press("Last 24 hours");
    await pass(6000);
    expect(body()).not.toContain("61");
    expect(screen.getByRole("button", { name: "Last 24 hours" }).getAttribute("aria-pressed")).toBe("true");
  });
  it("never shows one plot's numbers while another plot is loading or refused", async () => {
    await open();
    special = (call) => (call.plot === "plot-2" ? { status: 403, body: { detail: "farm-a/plot-2 belongs to usr-9" } } : null);
    await press("go plot-2");
    expect(body()).not.toContain("21");
    expect(body()).not.toContain("usr-9");
  });
  it("clears the page at once when this account may no longer see the plot", async () => {
    await open();
    special = (call) => (call.path !== "/session" && call.plot === "plot-1" ? { status: 403, body: { detail: "x" } } : null);
    const before = count("/session");
    await pass(61_000);
    expect(body()).not.toContain("21");
    expect(count("/session")).toBeGreaterThan(before);
  });
  it.each(["/irrigation/status", "/alerts/summary", "/farms"])("ends the page when any read finds the session gone (%s)", async (path) => {
    await open();
    special = (call) => (call.path === path || call.path === "/session" ? { status: 401, body: {} } : null);
    await pass(61_000);
    expect(document.querySelector("output")!.textContent).toBe("anonymous");
    expect(body()).not.toContain("21");
  });
  it("does not show an answer that was given to another account in the same browser", async () => {
    await open();
    actor = "usr-2"; temps["plot-1"] = 39.9; member = [{ farm: "farm-a", plot: "plot-2" }];
    special = (call) => (call.path === "/session" ? { status: 503, body: {} } : null);
    await pass(61_000);
    expect(body()).not.toContain("39.9");
    expect(body()).not.toContain("21");
  });
});

describe("one part that cannot be read", () => {
  it("leaves the readings on the page while photo requests hang", async () => {
    special = (call) => (call.path === "/capture-requests" ? new Promise(() => undefined) : null);
    await open();
    expect(body()).toContain("21");
    expect(screen.getByRole("heading", { name: "Roof windows" })).toBeTruthy();
  });
  it("leaves the readings on the page when photo requests are refused", async () => {
    special = (call) => (call.path === "/capture-requests" ? { status: 503, body: { detail: "G02_SCHEMA_NOT_INSTALLED" } } : null);
    await open();
    expect(body()).toContain("21");
    expect(body()).toMatch(/cannot tell whether one is waiting/);
    expect(body()).not.toContain("G02_SCHEMA");
  });
});

describe("the picture says no more than the farm did", () => {
  it("opens each window from its own confirmed position", async () => {
    await open();
    expect(scene().dataset.windowA).toBe("closed");
    expect(scene().dataset.windowB).toBe("open");
  });
  it.each([
    ["an unconfirmed position", () => { vents.a = windowState("closed", false); }],
    ["a window that was never set", () => { vents.a = null; }],
    ["a read that failed", () => { special = (call) => (call.window === "a" ? { status: 503, body: {} } : null); }],
    ["a movement under way", () => { vents.a = { ...windowState("closed", false), op: { operationId: "v", status: "moving", desiredState: "open", window: "a" } }; }]
  ])("draws %s as not known, never as closed", async (_, change) => {
    change();
    await open();
    expect(scene().dataset.windowA).toBe("unknown");
    expect(scene().dataset.windowB).toBe("open");
  });
  it("tells a movement that was asked for from the position now", async () => {
    vents.a = { ...windowState("closed", true), op: { operationId: "v", status: "awaiting_ack", desiredState: "open", window: "a" } };
    await open();
    expect(scene().dataset.windowA).toBe("closed");
    expect(body()).toMatch(/Asked to open/);
  });
  it("stops calling a window closed once it can no longer be checked", async () => {
    await open();
    special = (call) => (call.window ? { status: 503, body: {} } : null);
    await pass(20_000);
    expect(scene().dataset.windowA).toBe("unknown");
    expect(body()).toMatch(/Last known: closed/);
  });
  it("draws no roof window on an open field, and does not keep asking about one", async () => {
    await open();
    await press("go plot-2");
    await pass(1000);
    expect(scene().dataset.windowA).toBeUndefined();
    expect(screen.queryByRole("heading", { name: "Roof windows" })).toBeNull();
    const before = count("/ventilation/status");
    await pass(61_000);
    expect(count("/ventilation/status")).toBe(before);
  });
  const running = () => ({ operationId: "p", status: "simulated_running", running: true, simulated: true, physicalPumpCommand: false, mine: true, authorizedRunS: 60,
    startedAtUtc: iso(Date.now()), stoppedAtUtc: undefined, flowMlPerMin: 105, reservedMl: 35 });
  it.each([["command_created", /pump has not started/], ["command_acknowledged", /pump has not started/], ["awaiting_confirmation", /result is not recorded yet/],
    ["failed", /did not finish/], ["confirmed", /No watering cycle is running/]])("draws no water for a watering that is %s, and says what it is", async (status, words) => {
    pump = { ...running(), status, running: false };
    await open();
    expect(scene().dataset.water).toBeUndefined();
    expect(body()).toMatch(words);
  });
  it("says that the fixed picture never shows where a window is", async () => {
    await open();
    expect(scene().dataset.scene).toBe("still");
    expect(body()).toMatch(/read the windows here, not in it/);
  });
  it("runs water only while the farm's own record says it is running", async () => {
    pump = running();
    await open();
    expect(scene().dataset.water).toBe("true");
    pump = { ...pump, status: "awaiting_confirmation", running: false };
    await pass(6000);
    expect(scene().dataset.water).toBeUndefined();
  });
  it.each([
    ["the farm stops answering", () => { special = (call) => (call.path === "/irrigation/status" ? { status: 503, body: {} } : null); }],
    ["the answer never comes", () => { special = (call) => (call.path === "/irrigation/status" ? new Promise(() => undefined) : null); }],
    ["the time it was allowed has passed", () => { pump = { ...pump, startedAtUtc: iso(Date.now() - 90_000) }; }]
  ])("stops the water promptly when %s", async (_, change) => {
    pump = running();
    await open();
    expect(scene().dataset.water).toBe("true");
    change();
    await pass(17_000);
    expect(scene().dataset.water).toBeUndefined();
  });
  it("carries no water over to another plot", async () => {
    pump = running();
    await open();
    special = (call) => (call.path === "/irrigation/status" && call.plot === "plot-2" ? new Promise(() => undefined) : null);
    await press("go plot-2");
    expect(scene().dataset.water).toBeUndefined();
  });
  it("uses no wiring words for how a position is known", async () => {
    await open();
    expect(body()).not.toMatch(/contract|feedback/i);
  });
});

describe("an account whose last place was taken away", () => {
  it("drops the farm data, says why, and leaves a way out", async () => {
    render(<PreferencesProvider><I18nProvider><SessionProvider><App /></SessionProvider></I18nProvider></PreferencesProvider>);
    await pass(600);
    expect(body()).toContain("House 1");
    special = () => ({ status: 403, body: { detail: "no active membership for this session" } });
    await pass(70_000);
    expect(body()).not.toMatch(/House 1|cannot reach/);
    expect(body()).toMatch(/no farm open to it/);
    expect(screen.getByRole("button", { name: "Sign out" })).toBeTruthy();
    special = null;
    await press("Check again");
    await pass(600);
    expect(body()).toContain("House 1");
  });
});
