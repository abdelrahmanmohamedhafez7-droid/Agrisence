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
import { ScopeSelector } from "../components/Shell";
import { bindActor } from "../api/client";
import { SessionProvider, useSession } from "../state/Session";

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
/** Whose cookie the browser holds, and what the bridge refused because the page was drawn for somebody else. */
let cookie: string; let refused: string[];
const down = () => new Response("{}", { status: 503, headers: { "Content-Type": "application/json" } });
beforeEach(() => {
  vi.useFakeTimers(); vi.setSystemTime(START);
  window.localStorage.clear(); window.sessionStorage.clear(); window.localStorage.setItem("agrisense.notebook.locale", "en");
  bindActor(null); // a page starts without an account, as after a load
  calls = []; cookie = "usr-1"; refused = [];
  answers = { "/session": SESSION, "/farms": FARMS, "/crop-sessions": { count: 2, cropSessions: [season("plot-1"), season("plot-2")] }, "/irrigation/status": water(null),
    "/irrigation/profiles": { mode: "software_only_simulation", approvalStatus: "x", verified: false, productionActuationEnabled: false, profiles: [] },
    "/crop-profile": { crop: "tomato", environment: "greenhouse", media: ["mineral_soil"], stages: ["vegetative"], moisture: null }, "/ventilation/status": roof("closed") };
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://bff.invalid"), path = url.pathname.replace("/api/bff", "");
    const whose = { "Content-Type": "application/json", "x-notebook-actor": cookie }, named = (init?.headers as Record<string, string> | undefined)?.["x-notebook-expected-actor"];
    if (init?.method && init.method !== "GET") {
      if (named !== cookie) { refused.push(`${path} ${named}`); return new Response(JSON.stringify({ code: "ACTOR_CHANGED" }), { status: 409, headers: whose }); }
      if (path === "/session") return new Response(null, { status: 204 });
    } else if (named) throw new Error("a read names nobody");
    calls.push(path + url.search);
    const found = answers[path];
    const value = await (typeof found === "function" ? (found as (url: URL) => unknown)(url) : found);
    return value instanceof Response ? value.clone() : new Response(JSON.stringify(value ?? {}), { status: value === undefined ? 404 : 200, headers: whose });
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
  it("keeps a lost opening unknown through empty readings, offers no second one, and then follows that very watering (UX-R8)", async () => {
    window.sessionStorage.setItem("agrisense.notebook.opening", JSON.stringify([{ actor: "usr-1", farm: "farm-a", plot: "plot-1", attempt: "1f" }]));
    await show(<IrrigationPage />);
    await pass(31_000);
    expect(words()).toMatch(/may still reach the farm/); expect(words()).not.toMatch(/No practice watering was opened/);
    expect(document.querySelector('[data-action="irrigation-run"]')).toBeNull();
    answers["/irrigation/status"] = water(op("confirmed", { operationId: "sim-7", attempt: "2e", deliveredMl: 7 })); await pass(15_500);
    expect(words()).toMatch(/may still reach the farm/);
    answers["/irrigation/status"] = water(op("command_acknowledged", { attempt: "1f" })); await pass(15_500);
    expect(words()).not.toMatch(/may still reach the farm/);
    expect(document.querySelector('[data-action="pump-start"]')).not.toBeNull();
    expect(window.sessionStorage.getItem("agrisense.notebook.opening")).toBeNull();
  });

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

describe("an act the farm did not answer", () => {
  it("leaves the watering unknown until the plot is read again, and is not sent twice", async () => {
    answers["/irrigation/status"] = water(op("simulated_running"));
    await show(<IrrigationPage />); await pass(1_000);
    expect(scene("water")).toBe("true");
    let release: (value: unknown) => void = () => undefined;
    answers["/irrigation/simulation/transition"] = down;
    answers["/irrigation/status"] = () => new Promise((resolve) => { release = resolve; });
    fireEvent.change(document.getElementById("irr-tank")!, { target: { value: "80" } });
    fireEvent.click(document.querySelector('[data-action="pump-stop"]')!); await pass(200);
    expect(reads("/irrigation/simulation/transition")).toBe(1);
    expect(scene("water")).toBeNull();
    expect(words()).toMatch(/not known/i);
    expect(words()).not.toMatch(/pump is running|pump is off/i);
    answers["/irrigation/status"] = water(op("awaiting_confirmation"));
    await act(async () => { release(water(op("awaiting_confirmation"))()); }); await pass(200);
    expect(document.querySelector('[data-action="pump-confirm"]')).not.toBeNull();
    expect(reads("/irrigation/simulation/transition")).toBe(1);
  });
});

describe("a watering that was not known for a while", () => {
  it("is answered by its own record, not by a later watering", async () => {
    answers["/irrigation/status"] = water(op("simulated_running"));
    await show(<IrrigationPage />);
    answers["/irrigation/status"] = down;
    await pass(5_500);
    expect(words()).toMatch(/state is not known/i);
    const own = op("confirmed", { deliveredMl: 31 }), later = op("confirmed", { operationId: "sim-2", deliveredMl: 7 });
    answers["/irrigation/status"] = () => ({ ...water(later)(), operationCount: 2, history: [later, own] });
    await pass(30_500);
    expect(document.querySelector(".verdict")!.textContent).toMatch(/31 ml/);
    expect(document.querySelector(".verdict")!.textContent).not.toMatch(/\b7 ml/);
    expect(reads("/irrigation/simulation")).toBe(0);
  });
});

describe("going from one plot to another and back", () => {
  it("never paints one plot's water on the other, not even for one frame", async () => {
    answers["/session"] = { ...SESSION, memberships: [{ farm: "farm-a", plot: "plot-1" }, { farm: "farm-a", plot: "plot-2" }] };
    const late: ((value: unknown) => void)[] = [], first = water(op("simulated_running")), other = water(null);
    let hold = false;
    answers["/irrigation/status"] = (url: URL) => {
      const answer = url.searchParams.get("plot") === "plot-1" ? first() : other();
      return hold ? new Promise((resolve) => { late.push(() => resolve(answer)); }) : answer;
    };
    await show(<><ScopeSelector /><IrrigationPage /></>); await pass(1_000);
    expect(scene("water")).toBe("true");
    const frames: string[] = [], pick = () => (document.getElementById("scope-select") as HTMLSelectElement | null);
    const watch = new MutationObserver(() => { if (pick()) frames.push(`${pick()!.value} ${scene("water")}`); });
    watch.observe(document.body, { subtree: true, childList: true, attributes: true, characterData: true });
    hold = true; await pass(5_100); // A reading of the first plot is on its way when it is left.
    fireEvent.change(pick()!, { target: { value: "farm-a::plot-2" } }); await pass(100);
    const left = late.splice(0); expect(left.length).toBeGreaterThan(0);
    await act(async () => { left.forEach((answer) => answer(null)); }); await pass(100);
    expect(scene("water")).toBeNull();
    hold = false; await pass(1_000);
    expect(scene("water")).toBeNull();
    fireEvent.change(pick()!, { target: { value: "farm-a::plot-1" } }); await pass(300);
    watch.disconnect();
    // The watch saw both plots, and it does see water when it is drawn.
    expect(frames).toContain("farm-a::plot-2 null");
    expect(frames).toContain("farm-a::plot-1 true");
    expect(frames.filter((frame) => frame === "farm-a::plot-2 true")).toEqual([]);
  });
});

describe("a page whose account was replaced from another tab (UX-R8)", () => {
  const OTHER = { ...SESSION, actor: { id: "usr-2", role: "OWNER" }, scope: { farm: "farm-a", plot: "plot-2", global: false }, memberships: [{ farm: "farm-a", plot: "plot-2" }] };
  /** The other tab signed in. This one was not looked at again and has read nothing since. */
  const replace = () => { cookie = "usr-2"; answers["/session"] = OTHER; answers["/irrigation/status"] = water(null); };
  const kept = () => calls.filter((call) => /simulation|session.*DELETE/.test(call));

  it("moves no pump: the request is refused, nothing is recorded, and the first account's page is gone", async () => {
    answers["/irrigation/status"] = water(op("simulated_running", { reservedMl: 33 }));
    await show(<IrrigationPage />); await pass(1_000);
    fireEvent.change(document.getElementById("irr-tank")!, { target: { value: "80" } });
    replace();
    fireEvent.click(document.querySelector('[data-action="pump-stop"]')!); await pass(400);
    expect(refused).toEqual(["/irrigation/simulation/transition usr-1"]); expect(kept()).toEqual([]);
    expect(document.querySelector('[data-action="pump-stop"]')).toBeNull(); expect(scene("water")).toBeNull();
    expect(words()).not.toMatch(/33 ml/);
    await pass(30_000); expect(refused).toHaveLength(1);
  });

  it("moves no window either", async () => {
    answers["/ventilation/status"] = roof("closed", move("moving"));
    await show(<VentilationPage />); await pass(1_000);
    replace(); answers["/ventilation/status"] = roof("closed");
    fireEvent.click(document.querySelector('[data-action="vent-pending"]')!); await pass(400);
    expect(refused).toEqual(["/ventilation/simulation/transition usr-1"]); expect(kept()).toEqual([]);
    expect(document.querySelector('[data-action="vent-pending"]')).toBeNull();
  });

  it("does not end the other account's session by signing out, and shows who is signed in", async () => {
    let leave = async () => {}; let who: string | undefined;
    function Hands() { const { signOut, session } = useSession(); leave = signOut; who = session?.actor.id; return null; }
    window.sessionStorage.setItem("agrisense.notebook.opening", JSON.stringify([{ actor: "usr-1", farm: "farm-a", plot: "plot-1", attempt: "1f" }]));
    await show(<Hands />); expect(who).toBe("usr-1");
    replace();
    await act(async () => { await leave(); }); await pass(100);
    expect(refused).toEqual(["/session usr-1"]); expect(who).toBe("usr-2");
    expect(window.sessionStorage.getItem("agrisense.notebook.opening")).toBeNull();
    answers["/session"] = () => new Response("{}", { status: 401 });
    await act(async () => { await leave(); }); expect(refused).toHaveLength(1); expect(who).toBeUndefined();
  });
});
