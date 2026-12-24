import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { SimulationPage } from "../pages/Simulation";
import { reconcile, unread } from "../state/bench";
import type { About } from "../state/bench";
import { resetFarmClock } from "../state/farmClock";
import type { PumpOperationView } from "../api/contract";

/**
 * UX-R7 D: reading the farm's record again after a lost reply. One press is one read, never a step.
 *
 * The fake farm is the one of practice-pump.test.tsx. New here: `past` is a watering that was over
 * before the practice, `drop: ["open"]` loses the request to open one before the farm sees it,
 * `cut` makes the plot unreadable from the moment a reply is lost,
 * `asked` counts the reads of the plot, and `user` is who the farm says is signed in.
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
/** Lets the farm record the request that was dropped, as if it had been held up on the way. */
let arrive: () => void; let asks: string[]; let refuse: number;
/** Requests refused because the page belongs to another account than the cookie. */
let stale: number;
/** How far this device's clock is ahead of the farm's, and whether the farm keeps its time to itself. */
let ahead: number; let timeless: boolean;
const farmNow = () => new Date(Date.now() - ahead).toISOString();
let past: Op | null; let asked: number; let user: string; let cut: boolean;
let frames: Frame[]; let watch: MutationObserver | null;

beforeEach(() => {
  window.localStorage.clear(); window.sessionStorage.clear();
  arrive = () => {}; stale = 0; ahead = 0; timeless = false; asks = []; refuse = 0; past = null; asked = 0; user = "usr-1"; cut = false; op = null; sent = []; opened = 0; lose = []; drop = []; reads = { code: 200, gate: null }; later = null; onLost = () => {}; frames = []; watch = null;
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://bff.invalid"), path = url.pathname.replace("/api/bff", "");
    const body = typeof init?.body === "string" ? JSON.parse(init.body) as Record<string, unknown> : {};
    const reply = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });
    const now = farmNow();
    const named = (init?.headers as Record<string, string>)["x-notebook-expected-actor"];
    if (init?.method && named !== user) { stale += 1; return new Response("{}", { status: 409, headers: { "Content-Type": "application/json", "x-notebook-actor": user } }); }
    if (path === "/irrigation/advice") return reply({ rule4: { decision: "irrigate_recommended", estimatedRunS: 20, reasons: [], missing: [], skipped: [], recommendation: { doseMl: 35 }, approval: {}, profile: {}, policy: {}, projection: {} } });
    if (path === "/irrigation/simulation") {
      opened += 1; asks.push(String(body.attempt));
      if (refuse) return reply({ detail: "x", ...(refuse === 502 ? { code: "FARM_REFUSED_CONNECTION" } : {}) }, refuse);
      const made = { operationId: `op-${opened}`, attempt: body.attempt, status: "command_created", requestedMl: 150, doseMl: 35, reservedMl: 35, reservationMl: 35, estimatedRunS: 20, authorizedRunS: 20, flowMlPerMin: 105,
        mine: true, simulated: true, physicalPumpCommand: false, deliveredMl: 0, uncertainMl: 0, running: false, startedAtUtc: null, updatedAtUtc: now };
      arrive = () => { op = made; };
      if (drop.includes("open")) { if (cut) reads.code = 503; onLost(); return reply({ detail: "x" }, 504); }
      arrive();
      if (lose.includes("open")) { if (cut) reads.code = 503; onLost(); return reply({ detail: "x" }, 504); }
      return reply({ operation: op, readAtUtc: farmNow() });
    }
    if (path === "/irrigation/simulation/transition") {
      const event = String(body.eventType); sent.push(event);
      if (drop.includes(event)) { if (cut) reads.code = 503; onLost(); return reply({ detail: "x" }, 504); }
      op = { ...op!, status: NEXT[event]!, running: event === "start", updatedAtUtc: now, ...(event === "start" ? { startedAtUtc: now } : {}), ...(event === "stop" ? { stoppedAtUtc: now } : {}), ...(event === "confirm" ? { deliveredMl: body.deliveredMl } : {}) };
      if (lose.includes(event)) { if (cut) reads.code = 503; onLost(); return reply({ detail: "x" }, 504); }
      return reply({ operation: op, readAtUtc: farmNow() });
    }
    if (path === "/irrigation/status") {
      asked += 1;
      const code = reads.code, held = op, list = [held, past].filter(Boolean); // as the farm stood when it was asked
      if (reads.gate) await reads.gate.wait;
      if (init?.signal?.aborted) throw new DOMException("gone", "AbortError");
      return reply(code === 200 ? { operationsRead: true, ...(timeless ? {} : { readAtUtc: farmNow() }), lastOperation: list[0] ?? null, history: list, accounting: null } : { detail: "x" }, code);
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
    return reply({ ...SESSION, actor: { ...SESSION.actor, id: user } });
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

const CHECK = "Check again", card = () => document.querySelector(".verdict")?.textContent ?? "";
const check = async (ms = 200) => { fireEvent.click(press(CHECK)!); await pass(ms); };
/** The reply to `event` is lost and so is the read after it; from then on the farm can be read again. */
const lostThenBack = async (event: string, ms = 25_000) => {
  lose = [event]; cut = true; await walk(ms);
  expect(look()).toMatchObject({ water: null, pump: UNKNOWN, step: "unknown", stop: false, confirm: false });
  cut = false; reads.code = 200;
};

describe("reading the farm again while the practice goes on", () => {
  it("settles a lost stop during the other checks, with one read and no step", async () => {
    await lostThenBack("stop");
    expect(look()).toMatchObject({ pump: UNKNOWN, step: "unknown" });
    expect(press("Practice is running…") ?? document.querySelector<HTMLButtonElement>('[data-action="practice-run"]')).toHaveProperty("disabled", true);
    expect(press(CHECK)!.disabled).toBe(false);
    expect(card()).toMatch(/only reads the farm's record/);
    const before = asked;
    await check();
    expect(asked).toBe(before + 1);
    expect(look()).toMatchObject({ water: null, pump: OFF, confirm: true, stop: false, step: "refused", card: "A practice watering is still open" });
    // The steps wait for the practice, and the page says so.
    expect(press("Record the practice result")!.disabled).toBe(true);
    expect(card()).toMatch(/when the practice is over/);
    await finish();
    expect(press("Record the practice result")!.disabled).toBe(false);
    expect(card()).not.toMatch(/when the practice is over/);
    agree(); expect(pumps()).not.toContain(ON);
    expect(sent).toEqual(["acknowledge", "start", "stop"]); expect(opened).toBe(1);
  });

  it("settles a lost confirm as finished, in the card and in the practice's own line", async () => {
    await lostThenBack("confirm");
    expect(look()).toMatchObject({ pump: UNKNOWN, step: "unknown" });
    await check();
    expect(look()).toMatchObject({ pump: OFF, step: "ok", card: "Practice watering finished", stop: false, confirm: false });
    await finish();
    expect(look()).toMatchObject({ pump: OFF, step: "ok" });
    expect(sent).toEqual(["acknowledge", "start", "stop", "confirm"]);
  });

  it("settles a lost start as running only inside the time the farm allowed", async () => {
    await lostThenBack("start", 2_000);
    await check();
    expect(look()).toMatchObject({ water: "true", pump: ON, stop: true });
    await pass(25_000); // Its time is over, and nothing was read since.
    expect(look()).toMatchObject({ water: null, pump: UNKNOWN });
    await check(); // The farm still says running: an old "running" is not one.
    expect(look()).toMatchObject({ water: null, pump: UNKNOWN });
    // The record says it runs, so stopping it stays possible. Saying that it runs does not.
    expect(look().stop).toBe(true);
    for (const frame of [...frames, look()]) { expect(frame.water).toBe(frame.pump === ON ? "true" : null); expect(frame.label).toContain(frame.pump); }
    expect(sent).toEqual(["acknowledge", "start"]);
  });

  it("keeps saying unknown when the farm still does not answer, says when it was tried, and works later", async () => {
    await lostThenBack("stop");
    reads.code = 503;
    await check(); await check();
    expect(look()).toMatchObject({ pump: UNKNOWN, step: "unknown" });
    expect(card()).toMatch(/Checked at .*did not answer/);
    reads.code = 200; await check();
    expect(look()).toMatchObject({ pump: OFF, confirm: true });
    expect(pumps()).not.toContain(ON);
    expect(sent).toHaveLength(3);
  });

  it("never reads twice at once, never reads by itself, and says that it is reading", async () => {
    await lostThenBack("stop");
    const before = asked;
    await pass(60_000);
    expect(asked).toBe(before);
    reads.gate = gate();
    const button = press(CHECK)!; button.focus();
    await check();
    expect(button.textContent).toBe("Reading the farm's records…");
    expect(document.activeElement).toBe(button);
    fireEvent.click(button); fireEvent.click(button); await pass(200);
    expect(asked).toBe(before + 1);
    expect(look().pump).toBe(UNKNOWN);
    reads.gate.open(); reads.gate = null; await pass(200);
    expect(look().pump).toBe(OFF);
    // The answer took the button away; whoever pressed it is on the answer now.
    expect(document.querySelector(".verdict")!.contains(document.activeElement)).toBe(true);
  });

  it("gives up on a read that never comes back, and lets a person try again", async () => {
    await lostThenBack("stop");
    reads.gate = gate();
    vi.stubGlobal("fetch", ((real) => (input: RequestInfo | URL, init?: RequestInit) => String(input).includes("/irrigation/status")
      ? new Promise((_, no) => { init?.signal?.addEventListener("abort", () => no(new DOMException("gone", "AbortError"))); }) : real(input, init))(fetch));
    await check(30_000);
    expect(look().pump).toBe(UNKNOWN);
    expect(press(CHECK)).toBeTruthy(); expect(card()).toMatch(/did not answer/);
  });
});

describe("whose record it is", () => {
  const OLD = { operationId: "op-0", status: "confirmed", requestedMl: 150, reservedMl: 35, deliveredMl: 31, uncertainMl: 0, authorizedRunS: 20, mine: true, simulated: true, physicalPumpCommand: false,
    startedAtUtc: "2026-12-20T09:00:00Z", stoppedAtUtc: "2026-12-20T09:00:18Z", updatedAtUtc: "2026-12-20T09:01:00Z" } as Op;

  it.each(["during the practice", "after it"])("does not show an earlier watering as this one when the request never reached the farm, %s", async (when) => {
    past = OLD; drop = ["open"]; cut = true;
    await walk(2_000);
    expect(look()).toMatchObject({ pump: UNKNOWN, step: "unknown" });
    reads.code = 200; if (when === "after it") await finish(); else await check();
    // UX-R8: an empty list proves nothing about a request that may still be on its way.
    expect(card()).not.toMatch(/31/); expect(look().card).toMatch(/state is not known/); expect(card()).toMatch(/may still reach the farm/);
    expect(look()).toMatchObject({ water: null, pump: UNKNOWN, step: "unknown", stop: false, confirm: false });
    expect(opened).toBe(1); expect(sent).toEqual([]);
  });

  it("finds the watering of a request that did arrive, although its reply and the read were lost", async () => {
    past = OLD; lose = ["open"]; cut = true;
    await walk(2_000);
    expect(look()).toMatchObject({ pump: UNKNOWN, step: "unknown" });
    reads.code = 200; await check();
    expect(look()).toMatchObject({ pump: OFF, card: "A practice watering is still open" });
    expect(card()).not.toMatch(/31 ml/);
  });

  it("does not let a newer watering stand for the lost one", async () => {
    await lostThenBack("confirm");
    past = op; op = { ...OLD, operationId: "op-9", deliveredMl: 7 };
    await check();
    expect(look().card).toBe("Practice watering finished");
    expect(card()).not.toMatch(/recorded 7 ml|\b7 ml/);
  });
});

describe("a device whose clock is wrong (UX-R8)", () => {
  /** A watering that the page did not start itself, met by a page that has only just been opened. */
  const meet = async () => {
    vi.useFakeTimers();
    op = { operationId: "op-9", status: "simulated_running", requestedMl: 150, doseMl: 35, reservedMl: 35, reservationMl: 35, estimatedRunS: 20, authorizedRunS: 20, flowMlPerMin: 105, mine: true, simulated: true,
      physicalPumpCommand: false, deliveredMl: 0, uncertainMl: 0, running: true, startedAtUtc: farmNow(), updatedAtUtc: farmNow() };
    render(<PreferencesProvider><I18nProvider><SessionProvider><SimulationPage /></SessionProvider></I18nProvider></PreferencesProvider>);
    await pass(500);
  };
  for (const [name, by] of [["three hours fast", 3 * 3.6e6], ["three hours slow", -3 * 3.6e6], ["right", 0]] as const) {
    it(`${name}: running for as long as the farm allowed, and not known after that`, async () => {
      ahead = by; await meet();
      expect(look()).toMatchObject({ water: "true", pump: ON, stop: true });
      await pass(20_500); expect(look()).toMatchObject({ pump: ON });     // 21 s of 20 s and the 2 s in which a stop is recorded
      await pass(1_500); expect(look()).toMatchObject({ water: null, pump: UNKNOWN, stop: true });
      expect(card()).toMatch(/should have stopped by now/); expect(sent).toEqual([]);
    });
  }
  it("set right while the pump runs: a jump makes the page unsure at most, never sure of a run that is over", async () => {
    await meet(); vi.setSystemTime(Date.now() + 3.6e6); ahead = 3.6e6; await pass(400);
    expect(look()).toMatchObject({ pump: UNKNOWN }); expect(card()).toMatch(/cannot tell whether it still is/);
    await check(); expect(look()).toMatchObject({ pump: ON }); // the farm's time was heard again
    vi.setSystemTime(Date.now() - 3.6e6); ahead = 0; await pass(25_000);
    expect(look()).toMatchObject({ water: null, pump: UNKNOWN }); expect(asked).toBeLessThan(5);
  });
  it("says that it does not know when the farm gives no time at all", async () => {
    timeless = true; resetFarmClock(); await meet();
    expect(look()).toMatchObject({ water: null, pump: UNKNOWN, stop: true });
  });
  it("counts a slow answer as that much older", async () => {
    const slow = gate(); reads.gate = slow; await meet();
    await pass(18_000); reads.gate = null; slow.open(); await pass(300); // the farm answered at the start or at the end of the 18 s: nobody can say
    expect(look()).toMatchObject({ pump: UNKNOWN }); expect(card()).toMatch(/cannot tell whether it still is/);
    await check(); expect(look()).toMatchObject({ pump: ON });
  });
});

describe("the moment the page learns of another account (UX-R8)", () => {
  it("sends no step that was waiting, neither in the old name nor in the new one", async () => {
    await walk(5_000); expect(look().pump).toBe(ON);
    user = "usr-2";
    // The answer about the new account and the time to stop the pump fall into one stretch of work.
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")); await vi.advanceTimersByTimeAsync(40_000); });
    expect(sent).toEqual(["acknowledge", "start"]); expect(stale).toBe(0);
    expect(document.querySelector('[data-step="water"]')).toBeNull();
  });
  it("is refused as a stale page when it has not learned of it yet", async () => {
    await walk(5_000); user = "usr-2"; await pass(40_000);
    expect(sent).toEqual(["acknowledge", "start"]); expect(stale).toBe(1);
    expect(document.querySelector('[data-step="water"]')).toBeNull();
  });
});

describe("an opening whose reply was lost (UX-R8)", () => {
  const again = async () => { cleanup(); render(<PreferencesProvider><I18nProvider><SessionProvider><SimulationPage /></SessionProvider></I18nProvider></PreferencesProvider>); await pass(500); };
  const practise = async (ms = 2_000) => { fireEvent.click(document.querySelector('[data-action="practice-reset"]') ?? document.body); await pass(50);
    fireEvent.click(document.querySelector('[data-practice="custom"]')!); fireEvent.click(document.querySelector('[data-action="practice-agree"]')!); fireEvent.click(document.querySelector('[data-action="practice-run"]')!); await pass(ms); };

  it("stays unknown through empty readings and takes the same watering when the farm shows it", async () => {
    drop = ["open"];
    await walk(2_000); // the reply is lost and the first reading is empty
    for (let round = 0; round < 3; round += 1) {
      expect(look()).toMatchObject({ water: null, pump: UNKNOWN, step: "unknown", stop: false, confirm: false });
      expect(card()).toMatch(/may still reach the farm/); expect(card()).not.toMatch(/No practice watering was opened|Nothing was given/);
      const before = asked; await check(); expect(asked).toBe(before + 1);
    }
    const quiet = asked; await pass(120_000); expect(asked).toBe(quiet); // nothing is read by itself
    arrive(); await check();
    expect(look()).toMatchObject({ pump: OFF, card: "A practice watering is still open" });
    expect(opened).toBe(1); expect(sent).toEqual([]); expect(op!.attempt).toBe(asks[0]);
    expect(frames.map((frame) => frame.card)).not.toContain("No practice watering was opened"); agree();
    await finish(); fireEvent.click(press("Cancel this watering")!); await pass(200);
    expect(sent).toEqual(["cancel"]);
  });

  it("does not take another watering for it", async () => {
    drop = ["open"]; await walk(2_000);
    past = { ...op!, operationId: "op-8", attempt: null, status: "confirmed", deliveredMl: 7, mine: true };
    await check();
    expect(look()).toMatchObject({ pump: UNKNOWN }); expect(card()).not.toMatch(/7 ml/);
  });

  it("opens no second watering beside it, in a new practice or after the page was opened again", async () => {
    drop = ["open"]; await walk(2_000); await finish(); drop = [];
    const one = asked; await check(); expect(asked).toBe(one + 1); // also when no practice runs
    await practise();
    expect(opened).toBe(1); expect(look()).toMatchObject({ pump: UNKNOWN, step: "unknown" });
    await finish().catch(() => undefined);
    await again();
    expect(look()).toMatchObject({ pump: UNKNOWN }); expect(card()).toMatch(/may still reach the farm/);
    await practise(); expect(opened).toBe(1);
    arrive(); await check(500);
    expect(look()).toMatchObject({ pump: OFF, card: "A practice watering is still open" });
    fireEvent.click(press("Cancel this watering")!); await pass(200);
    await again(); // the farm's record named it, so nothing is waited for any more
    expect(look()).toMatchObject({ pump: OFF, card: "" }); expect(opened).toBe(1);
  });

  it.each([422, 403, 409, 502])("calls it refused at once when it is certain that the farm opened nothing (%i)", async (status) => {
    refuse = status; await walk(2_000);
    expect(look()).toMatchObject({ pump: OFF, step: "refused", card: "No practice watering was opened" });
    expect(window.sessionStorage.getItem("agrisense.notebook.opening")).toBeNull();
  });

  it("is kept for the account that asked, and never shown to another one", async () => {
    drop = ["open"]; await walk(2_000); await finish();
    user = "usr-2"; await again();
    expect(look()).toMatchObject({ pump: OFF, card: "" });
    user = "usr-1"; await again();
    expect(look()).toMatchObject({ pump: UNKNOWN });
  });
});

describe("the rule itself", () => {
  const row = (operationId: string, status: string, mine = true) => ({ operationId, status, mine }) as unknown as PumpOperationView;
  const lost = (about: About) => ({ kind: "unknown", failure: null, about }) as const;
  const [a, b, c] = [row("a", "confirmed"), row("b", "cancelled"), row("c", "confirmed")];
  it("shows what the farm holds open, whatever was asked for", () => {
    expect(reconcile(null, { last: row("x", "simulated_running") })).toMatchObject({ kind: "open" });
    expect(reconcile(lost({ id: "a" }), { last: row("x", "command_created", false), recent: [] })).toMatchObject({ kind: "open", operation: { operationId: "x" } });
  });
  it("lets only the same watering answer for itself", () => {
    expect(reconcile(lost({ id: "a" }), { last: b, recent: [b, a] })).toMatchObject({ kind: "ended", operation: a });
    expect(reconcile(lost({ id: "a" }), { last: b, recent: [b] })).toMatchObject({ kind: "unknown", about: { id: "a" } });
    expect(reconcile({ kind: "open", operation: row("a", "simulated_running"), failure: null }, { last: b, recent: [b, a] })).toMatchObject({ operation: a });
    expect(reconcile({ kind: "ended", operation: a, failure: null }, { last: b, recent: [b] })).toMatchObject({ operation: a });
  });
  it("finds a lost request only by the id it carried, and never says that nothing was opened", () => {
    const about = { id: null, attempt: "1f" } as const, made = { ...b, attempt: "1f" };
    expect(reconcile(lost(about), { last: null, recent: [] })).toEqual({ kind: "unknown", failure: null, about });
    for (const recent of [[a], [b, a], [c, b, a], [row("b", "confirmed", false)], [{ ...b, attempt: "2e" }], [{ ...b, attempt: null }]]) expect(reconcile(lost(about), { last: recent[0]!, recent })).toMatchObject({ kind: "unknown", about });
    expect(reconcile(lost(about), { last: c, recent: [c, made, a] })).toMatchObject({ kind: "ended", operation: { operationId: "b" } });
  });
  it("claims nothing for a watering nobody asked about, and keeps an end when a read fails", () => {
    expect(reconcile(null, { last: a, recent: [a] })).toBeNull();
    expect(reconcile({ kind: "unknown", failure: null }, { last: a, recent: [a] })).toBeNull();
    expect(unread({ kind: "ended", operation: a, failure: null }, null)).toMatchObject({ kind: "ended" });
    expect(unread({ kind: "open", operation: row("a", "simulated_running"), failure: null }, null)).toEqual({ kind: "unknown", failure: null, about: { id: "a" } });
  });
});

describe("a late answer", () => {
  it("is dropped when the practice was over and the plot was read again since", async () => {
    await lostThenBack("stop");
    const slow = gate(); reads.gate = slow; reads.code = 503; await check(); // held, and will fail
    reads.gate = null; reads.code = 200;
    await finish(); // the practice reads the plot itself
    expect(look()).toMatchObject({ pump: OFF, confirm: true });
    slow.open(); await pass(200);
    expect(look()).toMatchObject({ pump: OFF, confirm: true });
  });

  it("changes nothing after the page was left, and nothing is read or sent", async () => {
    await lostThenBack("stop");
    const slow = gate(); reads.gate = slow; await check();
    cleanup(); const before = asked;
    slow.open(); later!.open(); await pass(60_000);
    expect(asked).toBe(before); expect(sent).toEqual(["acknowledge", "start", "stop"]);
  });

  it("does not outlive the account: another one starts with an empty page and moves nothing", async () => {
    await walk(5_000); // the pump runs, and the walk would stop and confirm it
    expect(look().pump).toBe(ON);
    user = "usr-2";
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")); await vi.advanceTimersByTimeAsync(500); });
    await pass(30_000);
    expect(sent).toEqual(["acknowledge", "start"]);
    expect(document.querySelector('[data-step="water"]')).toBeNull();
  });
});
