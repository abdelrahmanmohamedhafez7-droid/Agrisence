import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { SimulationPage } from "../pages/Simulation";

/**
 * UX-R6.1: the practice pump during a guided practice, when the farm's reply to a step is lost.
 *
 * The fake farm keeps one watering with the real status words. `lose` records the step and answers
 * 504, `drop` answers 504 without recording it. `reads` holds or fails the read-back, and `later`
 * holds the check that follows the watering, so the page is looked at while the practice goes on.
 * Every change of the page is written down: a wrong state for one frame is a wrong state.
 */
const SESSION = { actor: { id: "usr-1", role: "OWNER" }, scope: { farm: "farm-a", plot: "plot-1", global: false },
  memberships: [{ farm: "synthetic-lab", plot: "bench-1" }], expiresAtUtc: new Date(Date.now() + 3.6e6).toISOString() };
const FARM = { farm: "synthetic-lab", label: "Synthetic bench (not a real farm)", timezone: "UTC", described: true, revision: 1, role: "OWNER",
  characteristics: {}, plots: [{ plot: "bench-1", label: "Bench plot", environment: "greenhouse", revision: 1, characteristics: {} }] };
const NEXT: Record<string, string> = { acknowledge: "command_acknowledged", start: "simulated_running", stop: "awaiting_confirmation", confirm: "confirmed", cancel: "cancelled" };
type Op = Record<string, unknown> & { status: string };
type Gate = { wait: Promise<void>; open: () => void };
const gate = (): Gate => { let open = () => {}; const wait = new Promise<void>((done) => { open = done; }); return { wait, open }; };

let op: Op | null; let sent: string[]; let opened: number; let lose: string[]; let drop: string[];
let reads: { code: number; gate: Gate | null }; let later: Gate | null; let onLost: () => void;
type Frame = { water: string | null; pump: string; label: string; step: string | null; stop: boolean; confirm: boolean; card: string };
let frames: Frame[]; let watch: MutationObserver | null;

beforeEach(() => {
  window.localStorage.clear(); window.sessionStorage.clear();
  op = null; sent = []; opened = 0; lose = []; drop = []; reads = { code: 200, gate: null }; later = null; onLost = () => {}; frames = []; watch = null;
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://bff.invalid"), path = url.pathname.replace("/api/bff", "");
    const body = typeof init?.body === "string" ? JSON.parse(init.body) as Record<string, unknown> : {};
    const reply = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });
    const now = new Date().toISOString();
    if (path === "/irrigation/advice") return reply({ rule4: { decision: "irrigate_recommended", estimatedRunS: 20, reasons: [], missing: [], skipped: [], recommendation: { doseMl: 35 }, approval: {}, profile: {}, policy: {}, projection: {} } });
    if (path === "/irrigation/simulation") {
      opened += 1;
      op = { operationId: "op-1", status: "command_created", requestedMl: 150, doseMl: 35, reservedMl: 35, reservationMl: 35, estimatedRunS: 20, authorizedRunS: 20, flowMlPerMin: 105,
        mine: true, simulated: true, physicalPumpCommand: false, deliveredMl: 0, uncertainMl: 0, running: false, startedAtUtc: null, updatedAtUtc: now };
      return reply({ operation: op, readAtUtc: new Date().toISOString() });
    }
    if (path === "/irrigation/simulation/transition") {
      const event = String(body.eventType); sent.push(event);
      if (drop.includes(event)) { onLost(); return reply({ detail: "x" }, 504); }
      op = { ...op!, status: NEXT[event]!, running: event === "start", updatedAtUtc: now, ...(event === "start" ? { startedAtUtc: now } : {}), ...(event === "stop" ? { stoppedAtUtc: now } : {}), ...(event === "confirm" ? { deliveredMl: body.deliveredMl } : {}) };
      if (lose.includes(event)) { onLost(); return reply({ detail: "x" }, 504); }
      return reply({ operation: op, readAtUtc: new Date().toISOString() });
    }
    if (path === "/irrigation/status") {
      if (reads.gate) await reads.gate.wait;
      return reply(reads.code === 200 ? { operationsRead: true, readAtUtc: new Date().toISOString(), lastOperation: op, history: op ? [op] : [], accounting: null } : { detail: "x" }, reads.code);
    }
    if (path === "/alerts/sync" && later) await later.wait;
    if (path.startsWith("/alerts")) return reply({ alerts: [] });
    if (path === "/ventilation/status") return reply({ activeOperation: null, fault: null, state: { state: "initialized", reportedState: "closed", positionTrusted: true } });
    if (path === "/ventilation/evaluate") return reply({ decision: { status: "hold", desiredState: null, blocked: null, reasons: [], rule3: { status: "insufficient_data", reasons: [] }, advisory: null } });
    if (path === "/journeys") return reply({ recommendations: [], climate: null, ventilation: null, rules: [] });
    if (path === "/captures") return reply({ count: 0, captures: [] });
    if (path === "/observations") return reply({ count: 0, state: "EMPTY", points: [] });
    if (path === "/crop-sessions") return reply({ cropSessions: [{ farm: "synthetic-lab", plot: "bench-1", crop: "tomato", status: "ACTIVE" }] });
    if (path === "/farms") return reply({ farms: [FARM] });
    return reply(SESSION);
  }));
});
afterEach(() => { watch?.disconnect(); vi.useRealTimers(); cleanup(); vi.unstubAllGlobals(); });

const pass = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
const press = (name: string) => [...document.querySelectorAll("button")].find((button) => button.textContent === name) as HTMLButtonElement | undefined;
const look = (): Frame => ({
  water: document.querySelector(".sample-stage .scene")?.getAttribute("data-water") ?? null,
  pump: document.querySelector(".sample-scene figcaption span")?.textContent ?? "",
  label: document.querySelector(".sample-stage .scene-box")?.getAttribute("aria-label") ?? "",
  step: document.querySelector<HTMLElement>('[data-step="water"]')?.dataset.state ?? null,
  stop: Boolean(press("Stop the pump")), confirm: Boolean(press("Record the practice result")),
  card: document.querySelector(".verdict h2")?.textContent ?? ""
});
const ON = "Practice pump is running.", OFF = "Practice pump is off.", UNKNOWN = "Practice pump: not known right now.";
/** What is on the page once a practice watering is walked and one reply is lost; frames count from then. */
async function walk(ms = 25_000) {
  vi.useFakeTimers();
  later = gate();
  onLost = () => { frames = []; };
  render(<PreferencesProvider><I18nProvider><SessionProvider><SimulationPage /></SessionProvider></I18nProvider></PreferencesProvider>);
  await pass(500);
  expect(look().pump).toBe(OFF);
  watch = new MutationObserver(() => { frames.push(look()); });
  watch.observe(document.body, { subtree: true, childList: true, attributes: true, characterData: true });
  fireEvent.click(document.querySelector('[data-practice="custom"]')!);
  fireEvent.click(document.querySelector('[data-action="practice-agree"]')!);
  fireEvent.click(document.querySelector('[data-action="practice-run"]')!);
  await pass(ms);
}
const finish = async () => { later!.open(); later = null; await pass(500); };
const pumps = () => [...new Set(frames.map((frame) => frame.pump))];
/** The picture, its spoken label and the words beside it say one thing, in every frame. */
const agree = () => { for (const frame of [...frames, look()]) { expect(frame.water).toBe(frame.pump === ON ? "true" : null); expect(frame.label).toContain(frame.pump); if (frame.pump === UNKNOWN) expect([frame.stop, frame.confirm]).toEqual([false, false]); } };

describe("the practice pump in a guided practice, after a lost reply", () => {
  it("1. is unknown while the read-back of a lost stop is on its way", async () => {
    lose = ["stop"]; onLost = () => {};
    await walk(5_000);
    expect(look()).toMatchObject({ water: "true", pump: ON });
    reads.gate = gate();
    await pass(20_000);
    expect(sent).toEqual(["acknowledge", "start", "stop"]);
    expect(look()).toMatchObject({ water: null, pump: UNKNOWN, stop: false, confirm: false });
    await pass(30_000); // Nothing changes by waiting, and nothing is sent again.
    expect(look()).toMatchObject({ water: null, pump: UNKNOWN });
    expect(pumps()).toEqual([UNKNOWN]);
    agree();
    expect(sent.filter((event) => event === "stop")).toHaveLength(1);
  });

  it("2. stays unknown when the read-back fails, through the checks after it and at the end", async () => {
    lose = ["stop"];
    await walk(5_000);
    reads.code = 503;
    await pass(20_000);
    expect(look()).toMatchObject({ water: null, pump: UNKNOWN, step: "unknown", stop: false, confirm: false });
    await finish();
    expect(document.querySelector('[data-action="practice-reset"]')).not.toBeNull();
    expect(look()).toMatchObject({ water: null, pump: UNKNOWN, step: "unknown", card: "The farm did not answer, so this watering's state is not known" });
    expect(pumps()).toEqual([UNKNOWN]);
    agree();
    expect(sent).toEqual(["acknowledge", "start", "stop"]);
    // A reading that works later settles it, and still nothing is sent.
    reads.code = 200;
    fireEvent.click(press("Check again")!); await pass(200);
    expect(look()).toMatchObject({ water: null, pump: OFF, confirm: true });
    expect(sent).toHaveLength(3);
  });

  it("3. takes the farm's record when it still awaits the result, and offers that step", async () => {
    lose = ["stop"];
    await walk();
    expect(look()).toMatchObject({ water: null, pump: OFF });
    // The words "off" come from the record that was read back, together with the watering it is about.
    expect(look()).toMatchObject({ card: "A practice watering is still open", stop: false, confirm: true });
    await finish();
    expect(look()).toMatchObject({ water: null, pump: OFF, card: "A practice watering is still open", stop: false, confirm: true });
    expect(pumps()).not.toContain(ON);
    agree();
    expect(sent).toEqual(["acknowledge", "start", "stop"]);
    expect(opened).toBe(1);
  });

  it("4. takes a confirmed result from the farm's record", async () => {
    lose = ["confirm"];
    await walk();
    expect(op!.status).toBe("confirmed");
    expect(look()).toMatchObject({ water: null, pump: OFF, step: "ok", stop: false, confirm: false });
    await finish();
    expect(look()).toMatchObject({ water: null, pump: OFF, step: "ok" });
    expect(pumps()).not.toContain(ON);
    agree();
    expect(sent).toEqual(["acknowledge", "start", "stop", "confirm"]);
    expect(opened).toBe(1);
  });

  it("5. shows the pump running when the farm confirms a start whose reply was lost", async () => {
    lose = ["start"];
    await walk(2_000);
    expect(op!.status).toBe("simulated_running");
    expect(look()).toMatchObject({ water: "true", pump: ON, card: "A practice watering is still open", stop: true });
    await finish();
    expect(look()).toMatchObject({ water: "true", pump: ON, stop: true });
    expect(pumps()).not.toContain(OFF);
    agree();
    // The walk ends there. Only a person stops it, once.
    expect(sent).toEqual(["acknowledge", "start"]);
    fireEvent.click(press("Stop the pump")!); await pass(200);
    expect(look()).toMatchObject({ water: null, pump: OFF, confirm: true });
    expect(sent).toEqual(["acknowledge", "start", "stop"]);
  });

  it("keeps the pump running on the page when a stop never reached the farm", async () => {
    drop = ["stop"];
    await walk(19_500); // Asked to stop, and still inside the 20 seconds the farm allowed.
    expect(sent).toEqual(["acknowledge", "start", "stop"]);
    expect(op!.status).toBe("simulated_running");
    expect(look()).toMatchObject({ water: "true", pump: ON, stop: true });
    await finish();
    expect(pumps()).not.toContain(OFF);
    agree();
    expect(sent).toEqual(["acknowledge", "start", "stop"]);
  });

  it("does not call it running past the time the farm allowed, when nothing was read since", async () => {
    lose = ["start"];
    await walk(2_000); await finish();
    expect(look()).toMatchObject({ water: "true", pump: ON });
    await pass(30_000); // The farm allowed 20 seconds.
    expect(look()).toMatchObject({ water: null, pump: UNKNOWN });
    expect(document.body.textContent).toMatch(/should have stopped by now, but no stop is recorded/);
    expect(document.body.textContent).not.toMatch(/The practice pump is running/);
    expect(sent).toEqual(["acknowledge", "start"]);
  });
});
