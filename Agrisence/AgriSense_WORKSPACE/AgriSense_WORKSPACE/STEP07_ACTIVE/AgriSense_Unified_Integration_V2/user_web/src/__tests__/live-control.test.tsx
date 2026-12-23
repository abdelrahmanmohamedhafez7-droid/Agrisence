// @vitest-environment jsdom
/**
 * The picture, the cards and the buttons of a control page are one reading (UX-R6).
 *
 * Time is driven by hand. The farm's record changes behind the page's back, or stops answering, and
 * each test asks the picture and the words at the same moment.
 */
import { act, cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../i18n/I18nProvider";
import { PreferencesProvider } from "../state/Preferences";
import { IrrigationPage, VentilationPage } from "../pages/Controls";
import { SessionProvider } from "../state/Session";

const START = Date.parse("2026-12-23T09:00:00Z");
const iso = (at = Date.now()) => new Date(at).toISOString();
const SESSION = { actor: { id: "usr-1", role: "OWNER" }, scope: { farm: "farm-a", plot: "plot-1", global: false },
  memberships: [{ farm: "farm-a", plot: "plot-1" }], expiresAtUtc: iso(START + 3600_000) };
const row = (plot: string, label: string) => ({ plot, label, environment: "greenhouse", revision: 1, characteristics: {} });
const FARMS = { count: 1, farms: [{ farm: "farm-a", label: "North", described: true, revision: 1, role: "OWNER", plots: [row("plot-1", "House 1"), row("plot-2", "House 2")] }] };
const season = (plot: string) => ({ cropSessionId: `cs-${plot}`, farm: "farm-a", plot, crop: "tomato", status: "ACTIVE", startedAt: 1, endedAt: null, revision: 1 });
const op = (status: string, over: Record<string, unknown> = {}) => ({ operationId: "sim-1", status, version: 1, cycleNumber: 1, requestedMl: 150, doseMl: 35,
  reservedMl: 35, reservationMl: 35, estimatedRunS: 20, authorizedRunS: 20, flowMlPerMin: 105, startedAtUtc: status === "simulated_running" ? iso(START) : null, mine: true,
  deliveredMl: 0, uncertainMl: 0, running: status === "simulated_running", createdAtUtc: iso(START), updatedAtUtc: iso(), simulated: true, physicalPumpCommand: false, ...over });
const water = (last: unknown) => () => ({ scope: { farm: "farm-a", plot: "plot-1" }, recorded: true, operationsRead: true, simulated: true, physicalPumpCommand: false,
  actuationEnabled: false, readAtUtc: iso(), accounting: { today: "2026-12-23", deliveredTodayMl: 0, reservedTodayMl: 0, uncertainTodayMl: 0, deliveredLifetimeMl: 0, note: null },
  operationCount: last ? 1 : 0, lastOperation: last, history: last ? [last] : [] });
const roof = (reported: string, active: unknown = null, trusted = true) => ({ scope: { farm: "farm-a", plot: "plot-1" }, window: "a", assessedAtUtc: null, activeOperation: active,
  state: { state: "initialized", reportedState: reported, reportedQuality: "ok", positionTrusted: trusted, initializationConfirmed: true, initializationTimestamp: iso(START - 6e5),
    desiredState: null, stateVersion: 1, awaitingReconciliation: false, manualOverride: null, activeVentilationReasons: null },
  fault: { feedbackStatus: "unavailable", feedbackFreshness: "not_established", communicationStatus: "unavailable", suspectedActuatorJam: "unknown", issues: [] } });
const move = (status: string, window = "a") => ({ operationId: "vs-1", status, version: 2, window, desiredState: "open", previousState: "closed", simulated: true });

let answers: Record<string, unknown>;
let calls: string[];
const down = () => new Response("{}", { status: 503, headers: { "Content-Type": "application/json" } });
beforeEach(() => {
  vi.useFakeTimers(); vi.setSystemTime(START);
  window.localStorage.clear(); window.localStorage.setItem("agrisense.notebook.locale", "en");
  calls = [];
  answers = { "/session": SESSION, "/farms": FARMS, "/crop-sessions": { count: 2, cropSessions: [season("plot-1"), season("plot-2")] }, "/irrigation/status": water(null),
    "/irrigation/profiles": { mode: "software_only_simulation", approvalStatus: "x", verified: false, productionActuationEnabled: false, profiles: [] },
    "/crop-profile": { crop: "tomato", environment: "greenhouse", media: ["mineral_soil"], stages: ["vegetative"], moisture: null }, "/ventilation/status": roof("closed") };
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = new URL(String(input), "http://bff.invalid"), path = url.pathname.replace("/api/bff", "");
    calls.push(path + url.search);
    const found = answers[path];
    const value = await (typeof found === "function" ? (found as (url: URL) => unknown)(url) : found);
    return value instanceof Response ? value.clone() : new Response(JSON.stringify(value ?? {}), { status: value === undefined ? 404 : 200, headers: { "Content-Type": "application/json" } });
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers(); hide(false); });

const pass = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
const hide = (on: boolean) => { Object.defineProperty(document, "hidden", { configurable: true, get: () => on }); document.dispatchEvent(new Event("visibilitychange")); };
const show = async (node: React.ReactNode) => { render(<PreferencesProvider><I18nProvider><SessionProvider>{node}</SessionProvider></I18nProvider></PreferencesProvider>); await pass(300); };
const words = () => document.querySelector(".control-body")?.textContent ?? "";
const scene = (name: string) => document.querySelector(".scene")?.getAttribute(`data-${name}`) ?? null;
const reads = (path: string) => calls.filter((call) => call.startsWith(path)).length;

describe("the irrigation page and its picture", () => {
  it("shows a watering that somebody else opened, without a press or a reload", async () => {
    await show(<IrrigationPage />);
    expect(words()).not.toMatch(/The practice pump is running/);
    answers["/irrigation/status"] = water(op("simulated_running", { mine: false }));
    await pass(15_500);
    expect(scene("water")).toBe("true");
    expect(words()).toMatch(/Water is running|running/i);
    expect(document.querySelector(".verdict")).not.toBeNull();
    answers["/irrigation/status"] = water(op("confirmed", { deliveredMl: 31 }));
    await pass(5_500);
    expect(scene("water")).toBeNull();
    expect(document.querySelector('.verdict[data-tone="good"]')).not.toBeNull();
  });

  it("asks once for the picture and the cards together", async () => {
    await show(<IrrigationPage />);
    expect(reads("/irrigation/status")).toBe(1);
    expect(reads("/ventilation/status")).toBe(2);
  });

  it("stops the water and calls the watering unknown when the farm stops answering", async () => {
    answers["/irrigation/status"] = water(op("simulated_running"));
    await show(<IrrigationPage />);
    expect(scene("water")).toBe("true");
    answers["/irrigation/status"] = down;
    await pass(5_500);
    expect(scene("water")).toBeNull();
    expect(words()).toMatch(/could not be checked just now. What you see was read at/i);
    expect(document.querySelector('.verdict[data-tone="stop"]')).not.toBeNull();
    expect(document.querySelector('[data-action="pump-stop"]')).toBeNull();
  });

  it("does not say that it is running past the time the farm allowed", async () => {
    answers["/irrigation/status"] = water(op("simulated_running"));
    await show(<IrrigationPage />);
    await pass(24_000);
    expect(scene("water")).toBeNull();
    expect(words()).toMatch(/should have stopped by now, but no stop is recorded/);
    expect(words()).not.toMatch(/nothing is open|has stopped\./i);
  });

  it("keeps the last known day's water on screen, with the time it was read", async () => {
    await show(<IrrigationPage />);
    const time = document.querySelector("[data-read-at]")!.getAttribute("data-read-at");
    answers["/irrigation/status"] = down;
    await act(async () => { fireEvent.click(document.querySelector('[data-action="check-plot"]')!); }); await pass(300);
    expect(document.querySelector("[data-read-at]")!.getAttribute("data-read-at")).toBe(time);
    expect(document.querySelector('.control-check [role="status"]')!.textContent).toMatch(/could not be checked/);
  });

  it("asks nothing behind a hidden tab, and asks at once when it is looked at again", async () => {
    answers["/irrigation/status"] = water(op("simulated_running"));
    await show(<IrrigationPage />);
    act(() => hide(true));
    const before = reads("/irrigation/status");
    await pass(60_000);
    expect(reads("/irrigation/status")).toBe(before);
    let go = (_: unknown) => {};
    answers["/irrigation/status"] = () => new Promise((done) => { go = done; });
    act(() => hide(false));
    // The answer from a minute ago is not drawn as now while the new one is on its way.
    expect(scene("water")).toBeNull();
    expect(reads("/irrigation/status")).toBe(before + 1);
    go(water(null)()); await pass(200);
    expect(document.querySelector('.verdict[data-tone="act"]')).toBeNull();
  });
});

describe("the ventilation page and its picture", () => {
  it("puts the farm's answer to a step in both at once, and does not guess the position after it", async () => {
    answers["/ventilation/status"] = (url: URL) => (url.search.includes("window=b") ? { ...roof("open"), window: "b" } : roof("closed", move("acknowledged")));
    await show(<VentilationPage />);
    expect(scene("window-a")).toBe("closed");
    expect(scene("window-b")).toBe("open");
    let go = (_: unknown) => {};
    answers["/ventilation/status"] = (url: URL) => (url.search.includes("window=b") ? { ...roof("open"), window: "b" } : roof("closed", move("moving")));
    await pass(5_500);
    expect(scene("window-a")).toBe("unknown");
    expect(scene("window-b")).toBe("open");
    expect(words()).toMatch(/not known now/);
    expect(words()).toMatch(/Last known: Closed/i);
    answers["/ventilation/status"] = (url: URL) => (url.search.includes("window=b") ? { ...roof("open"), window: "b" } : new Promise((done) => { go = done; }));
    await pass(5_500);
    expect(scene("window-a")).toBe("unknown");
    go(roof("open")); await pass(200);
    expect(scene("window-a")).toBe("open");
    expect(words()).not.toMatch(/not known now/);
  });

  it("says the last known position and not a present one when a window cannot be read", async () => {
    await show(<VentilationPage />);
    expect(scene("window-a")).toBe("closed");
    answers["/ventilation/status"] = (url: URL) => (url.search.includes("window=b") ? { ...roof("open"), window: "b" } : down());
    await pass(15_500);
    expect(scene("window-a")).toBe("unknown");
    expect(scene("window-b")).toBe("open");
    expect(words()).toMatch(/Last known: Closed/i);
    expect(words()).toMatch(/could not be checked just now/);
  });

  it("never draws a position whose record the farm does not trust", async () => {
    answers["/ventilation/status"] = roof("open", null, false);
    await show(<VentilationPage />);
    expect(scene("window-a")).toBe("unknown");
    expect(words()).toMatch(/not known now/);
  });
});
