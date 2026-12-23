import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { SimulationPage } from "../pages/Simulation";
import { PRACTICES, practiceOf, practiceSoil, recordsOf } from "../state/practices";

/**
 * UX-R6: the guided practices. The fake farm holds one window state per window and one watering,
 * and answers with the real status words. A lost reply (recorded, answered 504) is injected.
 */
const SESSION = { actor: { id: "usr-1", role: "OWNER" }, scope: { farm: "farm-a", plot: "plot-1", global: false },
  memberships: [{ farm: "farm-a", plot: "plot-1" }, { farm: "synthetic-lab", plot: "bench-1" }], expiresAtUtc: new Date(Date.now() + 3.6e6).toISOString() };
const BENCH_FARM = { farm: "synthetic-lab", label: "Synthetic bench (not a real farm)", timezone: "UTC", described: true, revision: 1, role: "OWNER",
  characteristics: {}, plots: [{ plot: "bench-1", label: "Bench plot", environment: "greenhouse", revision: 1, characteristics: {} }] };
const OP = { operationId: "op-1", status: "simulated_running", requestedMl: 150, doseMl: 150, reservedMl: 150, reservationMl: 150, estimatedRunS: 85.7, authorizedRunS: 85.7, flowMlPerMin: 105,
  mine: true, deliveredMl: 0, uncertainMl: 0, running: true, startedAtUtc: "2026-12-23T10:00:00Z", updatedAtUtc: null };
const VENT_NEXT: Record<string, string> = { acknowledge: "acknowledged", movement_start: "moving", result_pending: "result_pending", confirm: "confirmed", cancel: "cancelled" };

let season: boolean; let op: Record<string, unknown> | null; let waterCode: number; let analysis: [unknown, number]; let journeyCode: number;
let windows: Record<string, { position: string; active: Record<string, unknown> | null }>; let lose: string[]; let desired: string | null;
let sent: { path: string; body: Record<string, unknown> }[];

beforeEach(() => {
  window.localStorage.clear(); window.sessionStorage.clear();
  season = true; op = null; waterCode = 200; analysis = [{ detail: "No module named 'torch'" }, 503]; journeyCode = 200; lose = []; desired = "open"; sent = [];
  windows = { a: { position: "closed", active: null }, b: { position: "closed", active: null } };
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://bff.invalid"), path = url.pathname.replace("/api/bff", "");
    const body = typeof init?.body === "string" ? JSON.parse(init.body) as Record<string, unknown> : {};
    const reply = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });
    if (init?.method && init.method !== "GET") sent.push({ path, body });
    if (path === "/irrigation/advice") return reply({ rule4: { decision: Number(body.tankLevelPct) <= 5 ? "blocked_tank" : "target_reached", reasons: ["Moisture is 42.0% VWC, at or above the target 40.0%; no irrigation is needed."], missing: [], skipped: [], recommendation: {}, approval: {}, profile: {}, policy: {}, projection: {} } });
    if (path === "/irrigation/status") return reply(waterCode === 200 ? { operationsRead: true, lastOperation: op, history: op ? [op] : [], accounting: null } : { detail: "x" }, waterCode);
    if (path === "/ventilation/status") { const own = windows[url.searchParams.get("window")!]!; return reply({ activeOperation: own.active, fault: null, state: { state: "initialized", reportedState: own.position, positionTrusted: own.active === null } }); }
    if (path === "/ventilation/evaluate") return reply({ decision: { status: "recommended", desiredState: desired, blocked: null, reasons: [], rule3: { status: "insufficient_data", reasons: [] }, advisory: null } });
    if (path === "/ventilation/simulation") { const own = windows[String(body.window)]!; own.active = { operationId: `v-${body.window}`, status: "awaiting_ack", desiredState: body.desiredState }; return lose.includes("open") ? reply({}, 504) : reply({ operation: own.active }); }
    if (path === "/ventilation/simulation/transition") {
      const own = windows[String(body.window)]!, event = String(body.eventType), now = { ...own.active, status: VENT_NEXT[event] };
      if (event === "confirm") own.position = String(body.reportedState);
      own.active = event === "confirm" || event === "cancel" ? null : now;
      return lose.includes(event) ? reply({}, 504) : reply({ operation: now });
    }
    if (path === "/journeys") return journeyCode !== 200 ? reply({ detail: "x" }, journeyCode) : reply({ recommendations: [], climate: { status: "awaiting_six_cadenced_readings", awaiting: true, receivedReadings: 0, requiredReadings: 6, reason: null }, ventilation: null,
      rules: [{ rule: "rule1_soil_analysis", status: "needs_adjustment", missing: ["ec"], reasons: [], reason: null, invalid: Date.now() - Date.parse((body.soil as { timestamp?: string } | undefined)?.timestamp ?? new Date().toISOString()) > 3.6e6 ? ["timestamp"] : [] }] });
    if (path === "/analysis/direct") return reply(...analysis);
    if (path === "/captures") return reply({ count: 0, captures: [] });
    if (path.startsWith("/alerts")) return reply({ alerts: [] });
    if (path === "/observations") return reply({ count: 0, state: "EMPTY", points: [] });
    if (path === "/crop-sessions") return reply({ cropSessions: season ? [{ farm: "synthetic-lab", plot: "bench-1", crop: "tomato", status: "ACTIVE" }] : [] });
    if (path === "/farms") return reply({ farms: [BENCH_FARM] });
    return reply(SESSION);
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const open = () => render(<PreferencesProvider><I18nProvider><SessionProvider><SimulationPage /></SessionProvider></I18nProvider></PreferencesProvider>);
const action = (name: string) => document.querySelector(`[data-action="${name}"]`) as HTMLButtonElement;
const step = (id: string) => document.querySelector(`[data-step="${id}"]`) as HTMLElement | null;
const pick = (id: string) => fireEvent.click(document.querySelector(`[data-practice="${id}"]`)!);
const ready = () => waitFor(() => expect(screen.getByText("Practice plot is ready")).toBeTruthy());
const start = async (id: string) => { pick(id); if (action("practice-agree")) fireEvent.click(action("practice-agree")); fireEvent.click(action("practice-run")); await waitFor(() => expect(action("practice-reset")).not.toBeNull()); };
const vents = (event: string) => sent.filter((row) => row.path === "/ventilation/simulation/transition" && row.body.eventType === event).length;

describe("a guided practice", () => {
  it("says what it will do and sends nothing until a person agrees and starts it", async () => {
    open(); await ready();
    for (const { id, steps } of PRACTICES) { pick(id); expect(document.querySelectorAll(".practice-steps li")).toHaveLength(steps.length); }
    pick("heat");
    expect(action("practice-run").disabled).toBe(true);
    fireEvent.click(action("practice-agree"));
    expect(action("practice-run").disabled).toBe(false);
    // Another practice is another question, so the agreement does not carry over.
    pick("dry");
    expect(action("practice-run").disabled).toBe(true);
    expect(sent).toEqual([]);
  });

  it("asks for no agreement when nothing can be recorded, and sends only made-up numbers for the practice plot", async () => {
    open(); await ready();
    await start("stale");
    expect(step("soil")!.textContent).toMatch(/too old to rely on/);
    expect(step("climate")!.textContent).toMatch(/needs 6 readings, and 0 are recorded/);
    expect(sent.map((row) => row.path)).toEqual(["/journeys", "/journeys"]);
    expect(sent.every((row) => row.body.farm === "synthetic-lab" && row.body.plot === "bench-1")).toBe(true);
  });

  it("goes on after a check that is not running, and claims nothing about the leaf", async () => {
    open(); await ready();
    pick("leaf");
    expect(action("practice-run").disabled).toBe(true);
    fireEvent.change(document.getElementById("lab-frame")!, { target: { files: [new File(["x"], "leaf.jpg", { type: "image/jpeg" })] } });
    await start("leaf");
    expect(step("camera")!.dataset.state).toBe("unavailable");
    expect(step("camera")!.textContent).toMatch(/nothing is known about this leaf/);
    expect(step("alerts")!.dataset.state).toBe("ok");
    expect(screen.getByText(/some checks have no full answer/)).toBeTruthy();
  });

  it("goes on after a question the farm did not answer, and calls it not known", async () => {
    journeyCode = 504;
    open(); await ready();
    await start("normal");
    expect(step("soil")!.dataset.state).toBe("unknown");
    expect(step("water")!.dataset.state).toBe("ok");
    expect(step("window-a")!.dataset.state).toBe("ok");
    expect(sent.filter((row) => row.path === "/journeys")).toHaveLength(1);
  });

  it("moves both windows once each and shows the positions the farm recorded", async () => {
    open(); await ready();
    await start("heat");
    expect(vents("confirm")).toBe(2);
    expect(step("window-a")!.textContent).toMatch(/Window is now open/i);
    expect(document.querySelector(".practice-held")!.textContent).toMatch(/Window A\s*open.*Window B\s*open/i);
  });

  it("reads the record after a lost reply and never opens a second movement", async () => {
    lose = ["confirm"];
    open(); await ready();
    await start("heat");
    expect(vents("confirm")).toBe(2);
    expect(step("window-a")!.dataset.state).toBe("ok");
    cleanup(); sent = []; lose = ["open"]; windows = { a: { position: "closed", active: null }, b: { position: "closed", active: null } };
    open(); await ready();
    await start("heat");
    expect(sent.filter((row) => row.path === "/ventilation/simulation")).toHaveLength(2);
    expect(step("window-a")!.dataset.state).toBe("unknown");
    expect(step("window-a")!.textContent).toMatch(/still open on the farm/);
  });

  it("asks for no second movement while one is open", async () => {
    windows.a!.active = { operationId: "v-old", status: "moving", desiredState: "open" };
    open(); await ready();
    await start("heat");
    expect(sent.filter((row) => row.path === "/ventilation/simulation").map((row) => row.body.window)).toEqual(["b"]);
    expect(step("window-a")!.textContent).toMatch(/already open, so no second one/);
  });

  it("starts over by clearing the page only", async () => {
    open(); await ready();
    await start("heat");
    const before = sent.length;
    fireEvent.click(action("practice-reset"));
    expect(document.querySelector(".practice-answers")).toBeNull();
    expect(document.querySelector(".practice-held")).not.toBeNull();
    expect(sent).toHaveLength(before);
  });

  it("sends nothing more once the page is left", async () => {
    let go = (_: unknown) => {};
    const real = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => (String(input).includes("/journeys") ? (sent.push({ path: "/journeys", body: {} }), new Promise<Response>((done) => { go = done as never; })) : real(input, init))));
    const page = open(); await ready();
    pick("normal"); fireEvent.click(action("practice-agree")); fireEvent.click(action("practice-run"));
    await waitFor(() => expect(sent).toHaveLength(1));
    page.unmount();
    await act(async () => { go(new Response("{}", { status: 504 })); await new Promise((done) => { setTimeout(done, 40); }); });
    expect(sent).toHaveLength(1);
  });

  it("does not take a number it cannot send", async () => {
    open(); await ready();
    pick("custom"); fireEvent.click(action("practice-agree"));
    fireEvent.change(document.getElementById("try-tank")!, { target: { value: "140" } });
    fireEvent.click(action("practice-agree"));
    expect(action("practice-run").disabled).toBe(true);
    expect(screen.getByText(/Enter a valid number in every box first/)).toBeTruthy();
  });
});

describe("an open watering before the setup is complete", () => {
  it("is named and can be finished, and what is missing is listed", async () => {
    season = false; op = { ...OP };
    open();
    await waitFor(() => expect(document.querySelector('[data-open-check="open"]')).not.toBeNull());
    expect(screen.getByRole("heading", { name: "A practice watering is still open" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Stop the pump" })).toBeTruthy();
    expect(document.querySelector(".setup")!.textContent).toMatch(/Still missing:.*No crop season is active/);
    expect(document.querySelector(".practice-held")).toBeNull();
    expect(sent).toEqual([]);
  });

  it("says so when the farm does not show the record, and does not call the pump off", async () => {
    season = false; waterCode = 403;
    open();
    await waitFor(() => expect(document.querySelector('[data-open-check="unread"]')).not.toBeNull());
    expect(screen.queryByText("Practice pump is off.")).toBeNull();
    expect(screen.queryByRole("heading", { name: /state is not known/ })).toBeNull();
  });
});

describe("the prepared practices", () => {
  it("leave numbers out or make them old, and never invent one", () => {
    expect(Object.keys(practiceSoil(practiceOf("missing")).measurements as object)).toEqual(["ph", "soil_temperature"]);
    expect(Date.now() - Date.parse(practiceSoil(practiceOf("stale")).timestamp as string)).toBeGreaterThan(2.9 * 864e5);
    expect(recordsOf(practiceOf("missing"))).toEqual([]);
    expect(recordsOf(practiceOf("custom"))).toEqual(["water", "windows", "alerts"]);
  });
});
