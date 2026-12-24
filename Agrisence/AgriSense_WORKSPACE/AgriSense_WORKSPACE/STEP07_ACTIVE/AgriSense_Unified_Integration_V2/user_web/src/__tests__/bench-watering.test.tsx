import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { SimulationPage } from "../pages/Simulation";
import { farmSays } from "../i18n/farmWords";
import { translate } from "../i18n/catalogue";

/**
 * UX-R1.1-B: a practice watering is what the farm recorded, nothing else. The fake farm below
 * keeps one operation, uses the real status words, and can refuse a step (nothing recorded) or
 * lose a reply (recorded, but the page is told 504). Both are injected faults.
 */
const SESSION = { actor: { id: "usr-1", role: "OWNER" }, scope: { farm: "farm-a", plot: "plot-1", global: false },
  memberships: [{ farm: "synthetic-lab", plot: "bench-1" }], expiresAtUtc: new Date(Date.now() + 3.6e6).toISOString() };
const BENCH_FARM = { farm: "synthetic-lab", label: "Synthetic bench (not a real farm)", timezone: "UTC", described: true, revision: 1, role: "OWNER",
  characteristics: {}, plots: [{ plot: "bench-1", label: "Bench plot", environment: "greenhouse", revision: 1, characteristics: {} }] };
const NEXT: Record<string, string> = { acknowledge: "command_acknowledged", start: "simulated_running",
  stop: "awaiting_confirmation", confirm: "confirmed", cancel: "cancelled" };
type Op = Record<string, unknown> & { status: string };
let op: Op | null; let grant: Op; let sent: { at: number; eventType: string; deliveredMl?: number }[]; let opened: number;
let refuse: string[]; let lose: string[]; let gate: Promise<void> | null; let statusCode: number;

beforeEach(() => {
  window.localStorage.clear(); window.sessionStorage.clear();
  op = null; sent = []; opened = 0; refuse = []; lose = []; gate = null; statusCode = 200;
  grant = { operationId: "op-1", status: "command_created", requestedMl: 150, doseMl: 150, reservedMl: 150, reservationMl: 150, estimatedRunS: 85.7, authorizedRunS: 85.7,
    flowMlPerMin: 105, mine: true, deliveredMl: 0, uncertainMl: 0, running: false, startedAtUtc: null, updatedAtUtc: null };
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const body = init?.body ? JSON.parse(String(init.body)) as Record<string, unknown> : {};
    const reply = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });
    if (url.includes("/irrigation/advice")) return reply({ rule4: { decision: "irrigate_recommended", estimatedRunS: 85.7, waitRemainingS: null, missing: [], skipped: [],
      reasons: ["Moisture 22.0% VWC is below start threshold 30.0%. Recommended dose is 150.0 ml (estimated 85.7 s), subject to independent controller safety checks."],
      recommendation: { doseMl: 150 }, approval: {}, profile: {}, policy: {}, projection: {} } });
    if (url.includes("/simulation/transition")) {
      const eventType = String(body.eventType);
      sent.push({ at: Date.now(), eventType, deliveredMl: body.deliveredMl as number | undefined });
      if (refuse.includes(eventType)) return reply({ detail: "x" }, 503);
      const now = new Date().toISOString();
      op = { ...op!, status: NEXT[eventType]!, updatedAtUtc: now, ...(eventType === "start" ? { startedAtUtc: now } : {}), ...(eventType === "stop" ? { stoppedAtUtc: now } : {}),
        ...(eventType === "confirm" ? { deliveredMl: body.deliveredMl } : {}), ...(eventType === "cancel" ? { uncertainMl: op!.reservedMl } : {}) };
      return lose.includes(eventType) ? reply({ detail: "x" }, 504) : reply({ operation: op, readAtUtc: new Date().toISOString() });
    }
    if (url.includes("/irrigation/simulation")) {
      opened += 1;
      if (refuse.includes("open")) return reply({ detail: "x" }, 422);
      op = { ...grant };
      return lose.includes("open") ? reply({ detail: "x" }, 504) : reply({ operation: op, readAtUtc: new Date().toISOString() });
    }
    if (url.includes("/irrigation/status") && gate) await gate;
    if (url.includes("/irrigation/status")) return reply(statusCode === 200 ? { operationsRead: true, readAtUtc: new Date().toISOString(), lastOperation: op, history: op ? [op] : [],
      accounting: { deliveredTodayMl: op?.status === "confirmed" ? op.deliveredMl : 0, uncertainTodayMl: op?.uncertainMl ?? 0 } } : { detail: "x" }, statusCode);
    if (url.includes("/ventilation/status")) return reply({ state: null, fault: null });
    if (url.includes("/crop-sessions")) return reply({ cropSessions: [{ farm: "synthetic-lab", plot: "bench-1", crop: "tomato", status: "ACTIVE" }] });
    if (url.includes("/farms")) return reply({ farms: [BENCH_FARM] });
    return reply(SESSION);
  }));
});
afterEach(() => { vi.useRealTimers(); cleanup(); vi.unstubAllGlobals(); });

const open = () => render(<PreferencesProvider><I18nProvider><SessionProvider><SimulationPage /></SessionProvider></I18nProvider></PreferencesProvider>);
const run = async (ms: number) => {
  const page = open();
  fireEvent.click(await screen.findByRole("button", { name: "Get watering advice" }));
  const button = await screen.findByRole("button", { name: "Run a practice watering" });
  vi.useFakeTimers();
  fireEvent.click(button);
  await act(async () => { await vi.advanceTimersByTimeAsync(ms); });
  return page;
};
const steps = () => sent.map((row) => row.eventType);
const press = async (name: string) => act(async () => { fireEvent.click(screen.getByRole("button", { name })); await vi.advanceTimersByTimeAsync(20); });

describe("one practice watering (UX-R1.1-B)", () => {
  it("records pump time times flow, inside what a reduced allowance permits", async () => {
    Object.assign(grant, { doseMl: 35, reservedMl: 35, reservationMl: 35, authorizedRunS: 20, estimatedRunS: 20 });
    await run(25_000);
    const confirm = sent.find((row) => row.eventType === "confirm")!;
    expect(confirm.deliveredMl).toBeLessThanOrEqual(35);
    expect(confirm.deliveredMl).toBeGreaterThan(35 * 0.85);
    // Asked, allowed and recorded are three numbers.
    expect(screen.getByText("Asked for").nextSibling!.textContent).toBe("150 ml");
    expect(screen.getByText("Allowed by the farm").nextSibling!.textContent).toBe("35 ml");
    expect(screen.getByText("Practice result recorded").nextSibling!.textContent).toBe(`${confirm.deliveredMl} ml`);
  });

  it("never runs longer than a short allowance", async () => {
    Object.assign(grant, { reservedMl: 7, authorizedRunS: 4, estimatedRunS: 4 });
    await run(6000);
    const at = (name: string) => sent.find((row) => row.eventType === name)!.at;
    expect(at("stop") - at("start")).toBeLessThan(4000);
  });

  it("does not say the pump is off when stopping failed, repeats nothing, and lets a person stop it", async () => {
    refuse = ["stop"];
    await run(90_000);
    expect(steps()).toEqual(["acknowledge", "start", "stop"]);
    expect(screen.queryByText("Practice pump is off.")).toBeNull();
    expect(screen.getByRole("heading", { name: "A practice watering is still open" })).toBeTruthy();
    refuse = [];
    await press("Stop the pump");
    expect(screen.getByText("Practice pump is off.")).toBeTruthy();
    // The result is recorded only when a person asks for it.
    expect(steps()).toEqual(["acknowledge", "start", "stop", "stop"]);
    await press("Record the practice result");
    expect(screen.getByRole("heading", { name: "Practice watering finished" })).toBeTruthy();
  });

  it("does not show the pump running while a stop without an answer is read back", async () => {
    refuse = ["stop"];
    const { container } = await run(30_000);
    expect(container.textContent).toMatch(/Practice pump is running/);
    let release = () => {}; gate = new Promise((resolve) => { release = resolve; });
    // Past the stop at 81 seconds, and still inside the 85.7 the farm allowed.
    await act(async () => { await vi.advanceTimersByTimeAsync(55_000); });
    expect(steps()).toEqual(["acknowledge", "start", "stop"]);
    expect(container.textContent).not.toMatch(/Practice pump is (running|off)/);
    expect(container.textContent).not.toMatch(/Recording the result/);
    gate = null; release(); await act(async () => { await vi.advanceTimersByTimeAsync(50); });
    expect(container.textContent).toMatch(/Practice pump is running/);
  });

  it.each(["open", "acknowledge", "start", "stop"])("reads the record back after a lost reply to %s, without sending it again", async (step) => {
    lose = [step];
    await run(90_000);
    expect(opened).toBe(1);
    expect(steps().filter((name) => name === step).length).toBeLessThanOrEqual(1);
    expect(screen.getByRole("heading", { name: "A practice watering is still open" })).toBeTruthy();
    expect(screen.queryByText("Practice pump is off.") === null).toBe(step === "start");
  });

  it("accepts a result the farm recorded although its reply was lost", async () => {
    lose = ["confirm"];
    await run(90_000);
    expect(steps().filter((name) => name === "confirm")).toHaveLength(1);
    expect(screen.getByRole("heading", { name: "Practice watering finished" })).toBeTruthy();
  });

  it("says that nothing was opened when the farm refused, and offers no second try by itself", async () => {
    refuse = ["open"];
    await run(1000);
    expect(opened).toBe(1);
    expect(screen.getByRole("heading", { name: "No practice watering was opened" })).toBeTruthy();
  });

  it("claims nothing when the record cannot be read back", async () => {
    open();
    fireEvent.click(await screen.findByRole("button", { name: "Get watering advice" }));
    const button = await screen.findByRole("button", { name: "Run a practice watering" });
    statusCode = 503;
    fireEvent.click(button);
    expect(await screen.findByRole("heading", { name: /state is not known/ })).toBeTruthy();
    expect(screen.getByText("Practice pump: not known right now.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Run a practice watering" })).toBeNull();
    expect(sent).toEqual([]);
  });

  it("finds a watering left open by a reload, and moves it only when asked", async () => {
    op = { ...grant, status: "awaiting_confirmation", startedAtUtc: "2026-12-22T10:00:00Z", updatedAtUtc: "2026-12-22T10:01:21Z" };
    open();
    expect(await screen.findByRole("heading", { name: "A practice watering is still open" })).toBeTruthy();
    expect(sent).toEqual([]);
    fireEvent.click(screen.getByRole("button", { name: "Cancel this watering" }));
    expect(await screen.findByRole("heading", { name: "This practice watering was cancelled" })).toBeTruthy();
    expect(screen.getByText(/It keeps 150 ml as uncertain/)).toBeTruthy();
    expect(steps()).toEqual(["cancel"]);
  });

  it("shows another account's open watering without any step on it", async () => {
    op = { ...grant, status: "simulated_running", mine: false };
    open();
    expect(await screen.findByText(/Another account opened it/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Stop the pump" })).toBeNull();
    expect(screen.getByRole("button", { name: "Check again" })).toBeTruthy();
  });

  it("sends nothing more once the page is left", async () => {
    const page = await run(2000);
    page.unmount();
    await act(async () => { await vi.advanceTimersByTimeAsync(120_000); });
    expect(steps()).toEqual(["acknowledge", "start"]);
  });
});

describe("the farm's water sentences (UX-R1.1-A)", () => {
  const say = (locale: "en" | "ar", text: string) => farmSays((key, vars) => translate(locale, key, vars), locale, text);
  it.each([
    ["Moisture is 30.0% VWC, at or above the start threshold 30.0%; no irrigation is started.", /at 30%\. Watering starts only below 30%/],
    ["Moisture is 45.0% VWC, at or above the target 40.0%; no irrigation is needed.", /at or above the target of 40%/],
    ["Moisture reached target 40.0% VWC; stop the irrigation cycle.", /reached the target of 40%, so watering stops/],
    ["Moisture 36.0% VWC is below the target 40.0%, and an irrigation cycle is already open, so it may continue. Recommended dose is 150.0 ml (estimated 85.7 s), subject to independent controller safety checks.", /below the target of 40%\. A watering is already open/],
    ["Moisture 24.0% VWC is below start threshold 30.0%. Recommended dose is 150.0 ml (estimated 85.7 s), subject to independent controller safety checks.", /at 24%\. Watering starts below 30%/],
    ["Moisture 36.0% VWC is below start threshold 30.0%. Recommended dose is 150.0 ml", /^The soil is at 36%\. Watering starts below 30%\.$/]
  ])("%s", (sentence, english) => {
    expect(say("en", sentence)).toMatchObject({ own: false, text: expect.stringMatching(english) });
    expect(say("ar", sentence).own).toBe(false);
  });
});
