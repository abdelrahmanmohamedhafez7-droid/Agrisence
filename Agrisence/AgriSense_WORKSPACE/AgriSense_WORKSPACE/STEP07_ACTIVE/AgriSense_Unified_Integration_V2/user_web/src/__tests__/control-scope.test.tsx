import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { ScopeSelector } from "../components/Shell";
import { IrrigationPage, VentilationPage } from "../pages/Controls";
import { translate } from "../i18n/catalogue";
import { farmSays } from "../i18n/farmWords";

/**
 * UX-R1.1 — the two control pages act on one named plot and on the farm's own record.
 *
 * All but the single-send readback case failed on the page as it stood before this change.
 */
const session = (scope: { farm: string; plot: string | null; global: boolean }) => ({
  actor: { id: "usr-1", role: "OWNER" }, scope,
  memberships: [{ farm: scope.global ? "*" : "farm-a", plot: scope.global ? null : "plot-1" }],
  expiresAtUtc: new Date(Date.now() + 3600_000).toISOString() });
const ONE = { farm: "farm-a", plot: "plot-1", global: false };
const plotRow = (plot: string, label: string, environment: string) => ({ plot, label, environment, revision: 1, characteristics: {} });
const FARMS = { count: 1, farms: [{ farm: "farm-a", label: "North", described: true, revision: 1, role: "OWNER",
  plots: [plotRow("plot-1", "House 1", "greenhouse"), plotRow("plot-2", "Open block", "open_field")] }] };
const season = (plot: string) => ({ cropSessionId: `cs-${plot}`, farm: "farm-a", plot, crop: "tomato", status: "ACTIVE", startedAt: 1, endedAt: null, revision: 1 });
const PROFILES = { mode: "software_only_simulation", approvalStatus: "provisional_unverified_not_for_production", verified: false,
  productionActuationEnabled: false, profiles: [{ profileId: "p", media: "mineral_soil", method: "capacitive_calibrated", unit: "%VWC",
    start: 30, target: 40, stop: 50, status: "provisional_unverified", verified: false, source: null }] };
const CROP = { crop: "tomato", environment: "greenhouse", media: ["mineral_soil"], stages: ["vegetative", "fruiting"],
  moisture: { unit: "%VWC", min: 30, max: 45, methods: ["capacitive_calibrated"], note: null } };
const op = (over: Record<string, unknown> = {}) => ({ operationId: "sim-1", status: "command_created", version: 1, cycleNumber: 1,
  requestedMl: 150, doseMl: 35, reservedMl: 35, reservationMl: 35, estimatedRunS: 20, authorizedRunS: 20, flowMlPerMin: 105,
  startedAtUtc: null, mine: true, deliveredMl: 0, uncertainMl: 0, running: false, createdAtUtc: "2026-12-17T09:00:00Z",
  updatedAtUtc: "2026-12-17T09:00:00Z", simulated: true, physicalPumpCommand: false, ...over });
const status = (last: unknown, plot = "plot-1") => ({ scope: { farm: "farm-a", plot }, recorded: true, operationsRead: true, simulated: true,
  physicalPumpCommand: false, actuationEnabled: false, accounting: { today: "2026-12-17", deliveredTodayMl: plot === "plot-1" ? 0 : 777,
    reservedTodayMl: 0, uncertainTodayMl: 0, deliveredLifetimeMl: 0, note: null }, operationCount: last ? 1 : 0, lastOperation: last, history: last ? [last] : [] });
const ADVICE = { scope: { farm: "farm-a", plot: "plot-1" }, crop: "tomato", environment: "greenhouse", cropSource: "plot_crop_session",
  environmentSource: "plot_record", rule4: { evaluated: true, status: "needs_adjustment", decision: "irrigate_recommended",
    reasons: ["Moisture 25.0% VWC is below start threshold 30.0%."], missing: [], pumpCommandSent: false, simulated: true, stateSource: null,
    approval: { status: null, note: null }, profile: { id: null, source: null }, policy: { max_daily_ml: 400, max_cycle_ml: 300, max_run_s: 300,
      nominal_flow_ml_per_min: 105 }, projection: {}, recommendation: { doseMl: 150, endpoint: null, note: null }, skipped: [] } };
const vent = (window: string | null, active: unknown = null) => ({ scope: { farm: "farm-a", plot: "plot-1" }, window, assessedAtUtc: null,
  activeOperation: active, state: { state: "initialized", reportedState: "closed", reportedQuality: "ok", positionTrusted: true,
    initializationConfirmed: true, initializationTimestamp: null, desiredState: null, stateVersion: 1, awaitingReconciliation: false,
    manualOverride: null, activeVentilationReasons: null },
  fault: { feedbackStatus: "unavailable", feedbackFreshness: "not_established", communicationStatus: "unavailable", suspectedActuatorJam: "unknown", issues: [] } });

type Answer = unknown | Promise<unknown> | (() => unknown);
let answers: Record<string, Answer>;
let calls: { url: string; body: Record<string, unknown> | null }[];
const json = (body: unknown, code = 200) => new Response(JSON.stringify(body), { status: code, headers: { "Content-Type": "application/json" } });

beforeEach(() => {
  window.localStorage.clear();
  calls = [];
  answers = { "/session": session(ONE), "/farms": FARMS, "/crop-sessions": { count: 2, cropSessions: [season("plot-1"), season("plot-2")] },
    "/irrigation/profiles": PROFILES, "/crop-profile": CROP, "/irrigation/status": status(null), "/irrigation/advice": ADVICE,
    "/ventilation/status": vent("a") };
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push({ url, body: init?.body ? JSON.parse(String(init.body)) as Record<string, unknown> : null });
    const path = new URL(url, "http://bff.invalid").pathname.replace("/api/bff", "");
    const found = answers[path];
    const value = await (typeof found === "function" ? (found as (url: string) => unknown)(url) : found);
    return value instanceof Response ? value.clone() : json(value ?? { detail: "not here" }, value === undefined ? 404 : 200);
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const page = (node: React.ReactNode, locale = "en") => {
  window.localStorage.setItem("agrisense.notebook.locale", locale);
  return render(<PreferencesProvider><I18nProvider><SessionProvider>{node}</SessionProvider></I18nProvider></PreferencesProvider>);
};
const words = () => document.body.textContent ?? "";
const button = (action: string) => document.querySelector(`[data-action="${action}"]`) as HTMLButtonElement | null;
const sent = (path: string) => calls.filter((call) => call.url.includes(path));
const settled = () => act(async () => { await new Promise((resolve) => { setTimeout(resolve, 30); }); });

async function fill() {
  await waitFor(() => expect(document.querySelectorAll("#irr-medium option").length).toBe(2));
  fireEvent.change(document.getElementById("irr-stage")!, { target: { value: "vegetative" } });
  fireEvent.change(document.getElementById("irr-medium")!, { target: { value: "mineral_soil" } });
  fireEvent.change(document.getElementById("irr-moisture")!, { target: { value: "25" } });
  fireEvent.change(document.getElementById("irr-tank")!, { target: { value: "80" } });
}

describe("the control pages act on one named plot", () => {
  it("chooses no plot for an account whose place is every farm", async () => {
    answers["/session"] = session({ farm: "*", plot: null, global: true });
    page(<IrrigationPage />);
    await settled();
    expect(sent("/irrigation/status")).toHaveLength(0);
  });

  it("does not slide to another plot when the kept one is not listed", async () => {
    answers["/session"] = { ...session({ farm: "farm-a", plot: "plot-9", global: false }), memberships: [{ farm: "farm-a", plot: "plot-9" }] };
    page(<IrrigationPage />);
    await settled();
    expect(sent("/irrigation/status").some((call) => /plot-1|plot-2/.test(call.url))).toBe(false);
  });

  it("drops the late record of a plot that was left", async () => {
    let release: (value: unknown) => void = () => undefined;
    answers["/session"] = { ...session(ONE), memberships: [{ farm: "farm-a", plot: "plot-1" }, { farm: "farm-a", plot: "plot-2" }] };
    answers["/irrigation/status"] = (url: string) => (url.includes("plot-2")
      ? new Promise((resolve) => { release = resolve; }) : status(null));
    page(<><ScopeSelector /><IrrigationPage /></>);
    await waitFor(() => expect(document.querySelectorAll("#scope-select option").length).toBeGreaterThan(1));
    fireEvent.change(document.getElementById("scope-select")!, { target: { value: "farm-a::plot-2" } });
    await waitFor(() => expect(sent("/irrigation/status").some((call) => call.url.includes("plot-2"))).toBe(true));
    fireEvent.change(document.getElementById("scope-select")!, { target: { value: "farm-a::plot-1" } });
    await settled();
    await act(async () => { release(status(null, "plot-2")); });
    await settled();
    expect(words()).not.toContain("777");
  });
});

describe("the irrigation page moves only what the farm holds", () => {
  it("offers no steps on a watering another account opened", async () => {
    answers["/irrigation/status"] = status(op({ mine: false }));
    page(<IrrigationPage />);
    await waitFor(() => expect(words()).toMatch(/another account/i));
    for (const action of ["pump-acknowledge", "pump-start", "pump-stop", "pump-confirm", "pump-cancel"]) expect(button(action)).toBeNull();
  });

  it("offers only the step the record allows, and a way to cancel", async () => {
    answers["/irrigation/status"] = status(op({ status: "simulated_running", running: true }));
    page(<IrrigationPage />);
    await waitFor(() => expect(button("pump-stop")).not.toBeNull());
    expect(button("pump-start")).toBeNull();
    expect(button("pump-acknowledge")).toBeNull();
    expect(button("pump-confirm")).toBeNull();
    expect(button("pump-cancel")).not.toBeNull();
  });

  it("opens nothing before the farm advised it for these exact numbers", async () => {
    page(<IrrigationPage />);
    await fill();
    expect(button("irrigation-run")).toBeNull();
    fireEvent.click(button("irrigation-advice")!);
    await waitFor(() => expect(button("irrigation-run")).not.toBeNull());
    fireEvent.change(document.getElementById("irr-moisture")!, { target: { value: "48" } });
    await waitFor(() => expect(button("irrigation-run")).toBeNull());
    expect(sent("/irrigation/simulation")).toHaveLength(0);
  });

  it("keeps an open watering on screen while the question changes", async () => {
    answers["/irrigation/status"] = status(op());
    page(<IrrigationPage />);
    await waitFor(() => expect(button("pump-acknowledge")).not.toBeNull());
    await waitFor(() => expect(document.querySelectorAll("#irr-stage option").length).toBe(3));
    fireEvent.change(document.getElementById("irr-stage")!, { target: { value: "fruiting" } });
    await settled();
    expect(button("pump-acknowledge")).not.toBeNull();
  });

  it("reads the same watering back when a step gets no answer, and sends it once", async () => {
    answers["/irrigation/status"] = status(op({ status: "command_acknowledged" }));
    answers["/irrigation/simulation/transition"] = () => json({ detail: "gone" }, 503);
    page(<IrrigationPage />);
    await waitFor(() => expect(button("pump-start")).not.toBeNull());
    fireEvent.change(document.getElementById("irr-tank")!, { target: { value: "80" } });
    answers["/irrigation/status"] = status(op({ status: "simulated_running", running: true }));
    fireEvent.click(button("pump-start")!);
    await waitFor(() => expect(button("pump-stop")).not.toBeNull());
    expect(sent("/transition")).toHaveLength(1);
  });

  it("says a failed confirmation as failed, with the uncertain amount", async () => {
    // The farm's record is read again after every step, and it holds the step's result by then.
    const failed = op({ status: "failed", uncertainMl: 35 });
    answers["/irrigation/status"] = status(op({ status: "awaiting_confirmation" }));
    answers["/irrigation/simulation/transition"] = () => { answers["/irrigation/status"] = status(failed); return { status: "failed", operation: failed }; };
    page(<IrrigationPage />);
    await waitFor(() => expect(button("pump-confirm")).not.toBeNull());
    fireEvent.change(document.getElementById("pump-delivered")!, { target: { value: "35" } });
    fireEvent.click(button("pump-confirm")!);
    await waitFor(() => expect(words()).toMatch(/without a confirmed amount/i));
    expect(words()).toContain("35 ml as uncertain");
  });

  it.each(["en", "ar"])("prints no codes and no internal names (%s)", async (locale) => {
    answers["/irrigation/status"] = status(op({ status: "awaiting_confirmation" }));
    page(<IrrigationPage />, locale);
    await waitFor(() => expect(button("pump-confirm")).not.toBeNull());
    await fill();
    fireEvent.click(button("irrigation-advice")!);
    await waitFor(() => expect(document.querySelector(".verdict[data-tone]")).not.toBeNull());
    expect(words().match(/\b[a-z0-9]+_[a-z0-9_]+\b/g)).toBeNull();
    expect(words()).not.toMatch(/sim-1|Rule 4|farm-a|plot-1/);
  });
});

describe("the ventilation page", () => {
  it("asks nothing about roof windows on an open field", async () => {
    answers["/session"] = { ...session({ farm: "farm-a", plot: "plot-2", global: false }), memberships: [{ farm: "farm-a", plot: "plot-2" }] };
    page(<VentilationPage />);
    await waitFor(() => expect(words()).toMatch(/open field/i));
    await settled();
    expect(sent("/ventilation/status")).toHaveLength(0);
    expect(button("vent-evaluate")).toBeNull();
  });

  it("opens on the window that has a movement, unless the reader picked one", async () => {
    const moving = { operationId: "vent-1", status: "acknowledged", window: "b", action: "open", version: 2, createdAtUtc: null, updatedAtUtc: null, deadlineAtUtc: null };
    answers["/ventilation/status"] = (url: string) => (url.includes("window=b") ? vent("b", moving) : vent("a"));
    page(<VentilationPage />);
    await waitFor(() => expect(document.querySelector('[data-window="b"]')!.getAttribute("aria-pressed")).toBe("true"));
    fireEvent.click(document.querySelector('[data-window="a"]')!);
    await settled();
    expect(document.querySelector('[data-window="a"]')!.getAttribute("aria-pressed")).toBe("true");
  });

  it("finds an open practice movement after a reload, with its own next step", async () => {
    answers["/ventilation/status"] = vent("a", { operationId: "vs-1", status: "acknowledged", version: 2, window: "a", desiredState: "open",
      previousState: "closed", createdAtUtc: null, updatedAtUtc: null, events: [] });
    page(<VentilationPage />);
    await waitFor(() => expect(button("vent-start")).not.toBeNull());
    expect(button("vent-acknowledge")).toBeNull();
    expect(button("vent-confirm")).toBeNull();
    expect(button("vent-cancel")).not.toBeNull();
  });

  it.each(["en", "ar"])("says positions and trust in words (%s)", async (locale) => {
    page(<VentilationPage />, locale);
    await waitFor(() => expect(sent("/ventilation/status").length).toBeGreaterThan(0));
    await settled();
    expect(words()).not.toMatch(/\btrue\b|\bfalse\b|not_established|Rule 3/);
    expect(words().match(/\b[a-z0-9]+_[a-z0-9_]+\b/g)).toBeNull();
  });
});

/* UX-R5: what an account may do is said before it acts, and the picture follows the farm's record. */
const ROLE = (permissions: string[]) => ({ userId: "usr-1", roles: ["VIEWER"], scopes: [{ farm: "farm-a", plot: "plot-1", role: "VIEWER", permissions }] });
const scene = () => document.querySelector(".scene");

describe("an account that may only read", () => {
  it("sees the plot's water record and is offered nothing that would be refused", async () => {
    answers["/account"] = ROLE(["irrigation:read"]);
    answers["/irrigation/status"] = status(op());
    page(<IrrigationPage />);
    await waitFor(() => expect(words()).toMatch(/can read this plot's water record, but not/i));
    expect(words()).toContain("Recorded today");
    for (const action of ["irrigation-advice", "irrigation-run", "pump-acknowledge", "pump-cancel"]) expect(button(action)).toBeNull();
    expect(document.getElementById("irr-moisture")).toBeNull();
  });

  it("sees both windows and is offered no movement", async () => {
    answers["/account"] = ROLE(["irrigation:read"]);
    page(<VentilationPage />);
    await waitFor(() => expect(words()).toMatch(/can read where the windows are, but not/i));
    for (const action of ["vent-evaluate", "vent-open", "vent-init-open", "vent-init-closed"]) expect(button(action)).toBeNull();
  });

  it("keeps every control when the account's rights could not be read", async () => {
    page(<IrrigationPage />);
    await waitFor(() => expect(button("irrigation-advice")).not.toBeNull());
  });
});

describe("the picture on the control pages", () => {
  it("shows water only while the farm says the practice pump runs", async () => {
    const at = new Date().toISOString();
    answers["/irrigation/status"] = { ...status(op({ status: "simulated_running", running: true, startedAtUtc: at })), readAtUtc: at };
    page(<IrrigationPage />);
    await waitFor(() => expect(scene()?.getAttribute("data-water")).toBe("true"));
    cleanup();
    answers["/irrigation/status"] = status(op({ status: "command_acknowledged" }));
    page(<IrrigationPage />);
    await waitFor(() => expect(button("pump-start")).not.toBeNull());
    await settled();
    expect(scene()?.getAttribute("data-water")).toBeNull();
  });

  it("does not start the water because a button was pressed", async () => {
    answers["/irrigation/status"] = status(op({ status: "command_acknowledged" }));
    answers["/irrigation/simulation/transition"] = () => json({ detail: "gone" }, 503);
    page(<IrrigationPage />);
    await waitFor(() => expect(button("pump-start")).not.toBeNull());
    fireEvent.change(document.getElementById("irr-tank")!, { target: { value: "80" } });
    fireEvent.click(button("pump-start")!);
    await settled();
    expect(scene()?.getAttribute("data-water")).toBeNull();
  });

  it("shows each window where the farm last confirmed it, and a moving one nowhere", async () => {
    const moving = { operationId: "vent-1", status: "moving", window: "b", desiredState: "open", previousState: "closed", version: 3, createdAtUtc: null, updatedAtUtc: null, events: [] };
    answers["/ventilation/status"] = (url: string) => (url.includes("window=b") ? vent("b", moving) : vent("a"));
    page(<VentilationPage />);
    await waitFor(() => expect(scene()?.getAttribute("data-window-a")).toBe("closed"));
    await waitFor(() => expect(scene()?.getAttribute("data-window-b")).toBe("unknown"));
    // both windows are in words too, whichever one is being worked on
    expect(document.querySelector(".scene-facts")?.textContent).toMatch(/Window A: closed.*Window B: not known now/i);
  });
});

describe("the amounts of a watering", () => {
  it("puts the smaller amount the farm allows beside the one that was asked for", async () => {
    answers["/irrigation/advice"] = { ...ADVICE, rule4: { ...ADVICE.rule4, recommendation: { doseMl: 35, endpoint: null, note: null } } };
    page(<IrrigationPage />);
    await fill();
    fireEvent.click(button("irrigation-advice")!);
    await waitFor(() => expect(words()).toMatch(/you asked for 150 ml\. the farm allows 35 ml/i));
  });

  it("says that a recorded amount was typed in, and that no meter measured it", async () => {
    answers["/irrigation/status"] = status(op({ status: "awaiting_confirmation" }));
    answers["/irrigation/simulation/transition"] = { status: "confirmed", operation: op({ status: "confirmed", deliveredMl: 31, deliveryBasis: "typed" }) };
    page(<IrrigationPage />);
    await waitFor(() => expect(button("pump-confirm")).not.toBeNull());
    fireEvent.change(document.getElementById("pump-delivered")!, { target: { value: "31" } });
    fireEvent.click(button("pump-confirm")!);
    await waitFor(() => expect(words()).toMatch(/typed in by a person\. no flow meter measured it/i));
  });

  it("shows how far a watering has come", async () => {
    answers["/irrigation/status"] = status(op({ status: "awaiting_confirmation" }));
    page(<IrrigationPage />);
    await waitFor(() => expect(button("pump-confirm")).not.toBeNull());
    const steps = [...document.querySelectorAll(".track li")];
    expect(steps.map((step) => step.getAttribute("data-state"))).toEqual(["done", "done", "done", "done", "wait"]);
    expect(steps[3]!.getAttribute("aria-current")).toBe("step");
  });
});

describe("a crop the farm lists no growth stages for", () => {
  it("shows the water record and says why, instead of a form that can never be sent", async () => {
    answers["/crop-profile"] = { ...CROP, stages: [] };
    page(<IrrigationPage />);
    await waitFor(() => expect(words()).toMatch(/no advice for this crop here/i));
    expect(button("irrigation-advice")).toBeNull();
    expect(words()).toContain("Recorded today");
  });

  it("still lets a watering that is open be finished", async () => {
    answers["/crop-profile"] = { ...CROP, stages: [] };
    answers["/irrigation/status"] = status(op({ status: "command_acknowledged" }));
    page(<IrrigationPage />);
    await waitFor(() => expect(button("pump-start")).not.toBeNull());
    fireEvent.change(document.getElementById("irr-tank")!, { target: { value: "80" } });
    expect(button("pump-start")!.disabled).toBe(false);
  });

  it("reads \"not covered\" as an answer about the crop, on both pages", async () => {
    answers["/crop-profile"] = () => json({ detail: "the farm's profile does not cover this environment" }, 404);
    for (const node of [<IrrigationPage key="i" />, <VentilationPage key="v" />]) {
      page(node);
      await waitFor(() => expect(words()).toMatch(/no advice for this crop here/i));
      expect(button("irrigation-advice")).toBeNull();
      expect(button("vent-evaluate")).toBeNull();
      cleanup();
    }
  });
});

describe("the window's own card", () => {
  const moved = (active: unknown) => { const base = vent("a", active); return { ...base, state: { ...base.state, state: "open", reportedState: "open",
    initializationTimestamp: "2026-10-01T09:00:00Z", lastConfirmedAtUtc: "2026-12-17T09:00:00Z" } }; };

  it("dates the position it shows, not the first one ever recorded", async () => {
    answers["/ventilation/status"] = moved(null);
    page(<VentilationPage />);
    await waitFor(() => expect(words()).toMatch(/17 Dec 2026/));
    expect(words()).not.toMatch(/0?1 Oct 2026/);
  });

  it("does not call a position reliable while the window moves", async () => {
    answers["/ventilation/status"] = moved({ operationId: "vs-1", status: "moving", version: 3, window: "a", desiredState: "closed",
      previousState: "open", reportedState: null, simulated: true });
    page(<VentilationPage />);
    await waitFor(() => expect(button("vent-pending")).not.toBeNull());
    const card = [...document.querySelectorAll("dt")].find((node) => /relied on/i.test(node.textContent ?? ""));
    expect(card?.nextElementSibling?.textContent).toBe("No");
  });
});

describe("the farm's sentences about a window", () => {
  // Copied from services/vent_controller.py: what it can say when it holds, moves or refuses a window.
  const LINES = ["ventilation demand persists — hold current open position", "inside hysteresis band — hold current open position",
    "inside closed hysteresis band — hold closed", "inside humidity band — hold closed", "vent already closed — heat-loss protection satisfied",
    "do not ventilate for cooling: indoor 33.0°C at/above target but outside 33.0°C is not sufficiently cooler",
    "do not ventilate for cooling: outside temperature unavailable", "outside evidence is missing or invalid — ventilation cannot be authorized",
    "humidity demand present but physical opportunity not met — hold closed", "weather safety is not eligible: weather hazard state is 'adverse' — movement blocked",
    "weather safety is not eligible: weather hazard state is 'unknown' — movement blocked", "weather safety is not eligible: weather safety evidence is stale",
    "weather safety is not eligible: weather safety evidence was not provided", "current position is not trusted — not authorizing movement",
    "same-scope legacy reconciliation pending explicit resolution — not authorizing new movement", "active simulated operation in progress",
    "active simulated operation is past its deadline — awaiting reconciliation; not authorizing new ordinary movement",
    "missing or invalid indoor temperature/humidity evidence", "required climate evidence was rejected by the actual Rule 3 assessment",
    "minimum closed dwell not met (elapsed 12.0s < 300s); minimum transition interval not met (elapsed 12.0s < 300s)",
    "temperature/humidity demands cleared beyond release boundaries — permit close"];

  it("are said in plain words in both languages, and never as a quote", () => {
    for (const locale of ["en", "ar"] as const) for (const line of LINES) {
      const said = farmSays((key, vars) => translate(locale, key, vars), locale, line);
      expect(said, line).toMatchObject({ own: false });
      if (locale === "ar") expect(said.text).not.toMatch(/[a-z]{3,}/i);
    }
  });

  it("tell bad weather from weather nobody looked at", () => {
    const say = (line: string) => farmSays((key, vars) => translate("en", key, vars), "en", line).text;
    expect(say(LINES[9]!)).toMatch(/weather outside is bad/i);
    expect(say(LINES[10]!)).toMatch(/not known/i);
  });
});
