import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider, useSession } from "../state/Session";
import { HistoryPage } from "../pages/History";
import { pathOf, seriesOf } from "../components/Series";
import { dayStart, periodIn, spanOf, wrongDates } from "../state/period";
import { rememberJourney } from "../state/lastJourney";
import { photoStage, stageOf } from "../state/timeline";
import type { CaptureHistoryRow, FarmScope, ObservationPoint, JourneyAnswer, PumpOperationView } from "../api/contract";

const NOW = Date.parse("2026-12-20T12:00:00Z");
const row = (over: Partial<PumpOperationView>) => ({ operationId: "op-1", status: "confirmed", requestedMl: 150, doseMl: 35, reservedMl: 35, deliveredMl: 31,
  uncertainMl: 0, authorizedRunS: 20, startedAtUtc: null, createdAtUtc: "2026-12-20T09:00:00Z", simulated: true, physicalPumpCommand: false, ...over }) as PumpOperationView;

describe("the days a document covers", () => {
  it("counts days where the farm is, and through a clock change", () => {
    expect(new Date(dayStart("2026-12-18", "Africa/Cairo")).toISOString()).toBe("2026-12-17T22:00:00.000Z");
    // Cairo skips the midnight of 24 April 2026: the day begins at 01:00 local, 22:00 UTC.
    expect(new Date(dayStart("2026-04-24", "Africa/Cairo")).toISOString()).toBe("2026-04-23T22:00:00.000Z");
    expect(spanOf({ kind: "dates", from: "2026-12-20", to: "2026-12-20" }, NOW, "Africa/Cairo")).toEqual({ from: "2026-12-19T22:00:00Z", to: "2026-12-20T12:00:00Z" });
  });
  it("refuses dates that are missing, reversed, still to come or too many", () => {
    expect(wrongDates("", "2026-12-20", "2026-12-20")).toBe("missing");
    expect(wrongDates("2026-02-30", "2026-12-20", "2026-12-20")).toBe("missing");
    expect(wrongDates("2026-12-20", "2026-12-19", "2026-12-20")).toBe("order");
    expect(wrongDates("2026-12-20", "2026-12-21", "2026-12-20")).toBe("future");
    expect(wrongDates("2026-11-19", "2026-12-20", "2026-12-20")).toBe("long");
    expect(wrongDates("2026-11-20", "2026-12-20", "2026-12-20")).toBeNull();
  });
  it("reads the choice back from the address and ignores a wrong one", () => {
    expect(periodIn("?period=24h")).toEqual({ kind: "24h" });
    expect(periodIn("?from=2026-12-01&to=2026-12-05")).toEqual({ kind: "dates", from: "2026-12-01", to: "2026-12-05" });
    expect(periodIn("?from=2026-01-01&to=2026-12-05")).toEqual({ kind: "7d" });
    expect(periodIn("?period=forever")).toEqual({ kind: "7d" });
  });
});

describe("how far something got", () => {
  it("keeps request, acceptance, run, result, doubt and failure apart", () => {
    const at = (status: string, over = {}) => stageOf(row({ status, ...over }), "2026-12-20T09:00:30Z");
    expect(at("command_created")).toBe("requested");
    expect(at("command_acknowledged")).toBe("accepted");
    expect(at("simulated_running", { startedAtUtc: "2026-12-20T09:00:20Z" })).toBe("running");
    expect(at("simulated_running", { startedAtUtc: "2026-12-20T09:00:00Z" })).toBe("unknown"); // past its time: not running, and not off
    expect(at("awaiting_confirmation")).toBe("waiting");
    expect(at("confirmed")).toBe("confirmed");
    expect(at("cancelled", { uncertainMl: 35 })).toBe("uncertain");
    expect(at("failed")).toBe("failed");
    expect(at("a_new_word")).toBe("unknown");
  });
  it("does not call a stored photo a result", () => {
    const photo = (jobState: string | null) => photoStage({ jobState } as CaptureHistoryRow);
    expect(photo(null)).toBe("noted");
    expect(photo("PENDING")).toBe("waiting");
    expect(photo("UNAVAILABLE_OR_DEGRADED")).toBe("failed");
    expect(photo("INCONCLUSIVE")).toBe("uncertain");
  });
});

describe("the lines of a report", () => {
  const point = (minute: number, v: number, origin = "field_sensor") => ({ observationId: `${minute}${origin}`, observedAtUtc: new Date(NOW + minute * 60_000).toISOString(),
    receivedAtUtc: null, sequence: minute, origin, values: { Tair: v }, units: { Tair: "°C" }, provenance: { Tair: "field_sensor" } }) as unknown as ObservationPoint;
  it("never puts example data on a sensor's line", () => {
    const series = seriesOf([point(0, 20), point(5, 40, "synthetic_demo"), point(10, 21)]);
    expect(series.map((entry) => [entry.source, entry.readings.length])).toEqual([["field", 2], ["synthetic", 1]]);
  });
  it("keeps the highest and lowest of a month, and still breaks at a silence", () => {
    const readings = Array.from({ length: 8000 }, (_, index) => ({ t: index * 300_000 + (index > 4000 ? 86_400_000 : 0), v: index === 1234 ? 60 : index === 5000 ? -5 : 20, unit: "°C", source: "field" as const }));
    const path = pathOf(readings, 0, readings[7999]!.t, 540_000);
    expect(path.match(/M/g)).toHaveLength(2);
    expect(path).toMatch(/,6\.0 /);   // the peak
    expect(path).toMatch(/,90\.0 /);  // the trough
    expect(path.length).toBeLessThan(60_000);
  });
});

/* ------------------------------------------------------------------ the page */
let fail: Record<string, number> = {}; let hold: RegExp | null = null; let held: (() => void)[] = [];
const seconds = (iso: string) => Date.parse(iso) / 1000;
beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"], now: NOW });
  window.localStorage.clear(); window.sessionStorage.clear(); window.history.replaceState(null, "", "/history");
  fail = {}; hold = null; held = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
    const plot = url.includes("plot=plot-2") ? "plot-2" : "plot-1";
    if (hold?.test(url)) await new Promise<void>((go) => held.push(go));
    for (const [part, status] of Object.entries(fail)) if (url.includes(part)) return reply({ detail: "raw farm words" }, status);
    if (url.includes("/crop-sessions")) return reply({ cropSessions: [{ cropSessionId: "cs-1", farm: "farm-a", plot, crop: "tomato", status: "ACTIVE", startedAt: seconds("2026-12-19T00:00:00Z"), endedAt: null }] });
    if (url.includes("/session")) return reply({ actor: { id: "usr-1", role: "OPERATOR" }, scope: { farm: "farm-a", plot: "plot-1", global: false },
      memberships: [{ farm: "farm-a", plot: "plot-1" }, { farm: "farm-a", plot: "plot-2" }], expiresAtUtc: new Date(NOW + 3.6e6).toISOString() });
    if (url.includes("/farms")) return reply({ farms: [{ farm: "farm-a", label: "North", timezone: "Africa/Cairo", plots: [
      { plot: "plot-1", label: "House 1", environment: "greenhouse" }, { plot: "plot-2", label: "Open block", environment: "open_field" }] }] });
    if (url.includes("/irrigation/status")) return reply({ operationsRead: true, operationCount: 3, accounting: null, readAtUtc: "2026-12-20T12:00:00Z", history: plot === "plot-2" ? [] : [
      row({ operationId: "op-3", status: "cancelled", deliveredMl: 0, uncertainMl: 35, createdAtUtc: "2026-12-20T10:00:00Z" }), row({ operationId: "op-2" }),
      row({ operationId: "op-1", createdAtUtc: "2026-12-01T09:00:00Z" })] });
    if (url.includes("/ventilation/status")) return reply({ activeOperation: null, fault: null, state: { state: "closed", reportedState: "closed", positionTrusted: true,
      initializationTimestamp: "2026-12-18T08:00:00Z", lastConfirmedAtUtc: url.includes("window=a") ? "2026-12-20T08:00:00Z" : null } });
    if (url.includes("/captures")) return reply({ captures: [{ captureId: "cap-1", admittedAtUtc: "2026-12-20T07:00:00Z", jobState: "UNAVAILABLE_OR_DEGRADED", crop: "tomato", label: null, confidence: null, confidenceUnit: null }] });
    if (url.includes("/observations")) return reply({ count: 2, state: "RECORDED", points: [
      { observationId: "o1", observedAtUtc: "2026-12-20T06:00:00Z", origin: "synthetic_demo", values: { Tair: 20 }, units: { Tair: "°C" }, provenance: {} },
      { observationId: "o2", observedAtUtc: "2026-12-20T06:05:00Z", origin: "field_sensor", values: { Tair: 22 }, units: { Tair: "°C" }, provenance: { Tair: "field_sensor" } }] });
    if (url.includes("/alerts")) return reply({ alerts: [{ alertId: "al-1", state: "ACKNOWLEDGED", severity: "s2", factKind: "tank_low", firstSeenUtc: "2026-12-20T05:00:00Z", lastSeenUtc: "2026-12-20T05:00:00Z", ackedUtc: "2026-12-20T05:30:00Z", resolvedUtc: null }] });
    return reply({});
  }));
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });
let choose: (scope: FarmScope) => void;
function Hands() { const s = useSession(); choose = s.selectScope; return s.status === "signedIn" ? <HistoryPage /> : null; }
const open = () => render(<PreferencesProvider><I18nProvider><SessionProvider><Hands /></SessionProvider></I18nProvider></PreferencesProvider>);
const items = () => [...document.querySelectorAll<HTMLElement>(".history-item")];

describe("the history of a plot", () => {
  it("puts everything in order, each with how far it got, its source and its season", async () => {
    open();
    await waitFor(() => expect(items().length).toBeGreaterThan(0));
    expect(items().map((item) => `${item.dataset.kind}:${item.dataset.stage}`)).toEqual([
      "water:uncertain", "water:confirmed", "windows:confirmed", "photos:failed", "readings:noted", "readings:noted", "alerts:seen", "alerts:active", "seasons:noted", "windows:noted"]);
    expect(items()[0]!.textContent).toMatch(/asked for 150 ml, allowed 35 ml, recorded 0 ml, uncertain 35 ml/);
    expect(items()[0]!.textContent).toMatch(/Practice, in software · Tomato season/i);
    // One day, two sources, two entries.
    expect(items()[4]!.textContent).toMatch(/Field sensor/);
    expect(items()[5]!.textContent).toMatch(/synthetic/);
    expect(items()[9]!.textContent).toMatch(/Outside any crop season/); // set the day before the season began
    expect(document.body.textContent).toContain("Times are in \u2068Egypt\u2069 time.");
    expect(document.body.textContent).toMatch(/no list of older movements/);
  });

  it("shows one kind when asked", async () => {
    open();
    await waitFor(() => expect(items().length).toBeGreaterThan(0));
    fireEvent.click(screen.getByRole("button", { name: "Alerts" }));
    expect(items().map((item) => item.dataset.kind)).toEqual(["alerts", "alerts"]);
  });

  it("names a part that could not be read and keeps the others", async () => {
    fail = { "/irrigation/status": 503, "/crop-sessions": 403 };
    open();
    await waitFor(() => expect(items().length).toBeGreaterThan(0));
    const gaps = document.querySelector(".history-gaps")!.textContent!;
    expect(gaps).toMatch(/Practice watering: could not be read/);
    expect(gaps).toMatch(/Crop seasons: your account may not read it/);
    expect(items().some((item) => item.dataset.kind === "alerts")).toBe(true);
    // A season that was not read is not "no season".
    expect(document.body.textContent).not.toMatch(/Outside any crop season/);
    expect(document.body.textContent).not.toMatch(/raw farm words/);
  });

  it("drops the late reply of the plot that was left, and lists no window on an open field", async () => {
    hold = /irrigation\/status.*plot=plot-1/;
    open();
    await waitFor(() => expect(held).toHaveLength(1));
    act(() => choose({ farm: "farm-a", plot: "plot-2" }));
    await waitFor(() => expect(document.body.textContent).toMatch(/Open block/));
    await waitFor(() => expect(items().length).toBeGreaterThan(0));
    await act(async () => { held[0]!(); await new Promise((done) => setTimeout(done, 20)); });
    expect(items().some((item) => item.dataset.kind === "water" || item.dataset.kind === "windows")).toBe(false);
    expect(document.body.textContent).toMatch(/Open block/);
  });

  it("reads again when its reader comes back to it after a while, and not at once", async () => {
    open();
    await waitFor(() => expect(items().length).toBeGreaterThan(0));
    const count = () => (fetch as unknown as { mock: { calls: [string][] } }).mock.calls.filter(([url]) => String(url).includes("/alerts")).length;
    const before = count();
    act(() => { document.dispatchEvent(new Event("visibilitychange")); });
    expect(count()).toBe(before);
    vi.setSystemTime(NOW + 120_000);
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")); });
    await waitFor(() => expect(count()).toBe(before + 1));
  });
});

/* ------------------------------------------------ UX-R7 C: whose record it is, and what "nothing" means */
const answer = (scenario = "plant_selected_crop") => ({ decision: "evaluated", scenario, environment: "greenhouse", recommendations: [], rules: [], models: [] }) as unknown as JourneyAnswer;
const bound = (over = {}) => ({ actorId: "usr-1", farm: "farm-a", plot: "plot-1", scenario: "plant_selected_crop", savedAt: "2026-12-20T11:00:00Z", ...over });
const show = async (kind: string) => {
  await waitFor(() => expect(items().length + document.querySelectorAll(".panel--empty, .panel--denied, .panel--unavailable").length).toBeGreaterThan(0));
  fireEvent.click(screen.getByRole("button", { name: kind }));
};
const panel = () => document.querySelector(".panel")!;

describe("whose record an entry is", () => {
  it("calls an answer of this tab an answer of this tab, and says it does not last", async () => {
    rememberJourney(answer(), bound());
    rememberJourney(answer("best_crop"), bound({ scenario: "best_crop", example: true, savedAt: "2026-12-20T11:30:00Z" }));
    open();
    await waitFor(() => expect(items().length).toBeGreaterThan(0));
    const answers = items().filter((item) => item.dataset.kind === "answers").map((item) => item.textContent!);
    expect(answers).toHaveLength(2);
    for (const text of answers) { expect(text).toMatch(/Only in this browser tab/); expect(text).not.toMatch(/Farm record|saved|complete/i); }
    expect(answers[0]).toMatch(/example numbers/);
    expect(items().filter((item) => item.dataset.kind !== "answers").some((item) => /browser tab/.test(item.textContent!))).toBe(false);
    const note = document.querySelector("[data-tab-answers]")!.textContent!;
    expect(note).toMatch(/not farm records/); expect(note).toMatch(/close the tab or sign out/); expect(note).toMatch(/newest answer to each question/);
    expect(document.querySelector(".page-head")!.textContent).not.toMatch(/What was recorded on this plot/);
  });

  it("shows only the answers of this account, this plot and this period", async () => {
    rememberJourney(answer("a"), bound({ scenario: "a", actorId: "usr-2" }));
    rememberJourney(answer("b"), bound({ scenario: "b", farm: "farm-b" }));
    rememberJourney(answer("c"), bound({ scenario: "c", plot: "plot-2" }));
    rememberJourney(answer("d"), bound({ scenario: "d", savedAt: "2026-12-01T11:00:00Z" }));
    rememberJourney(answer("e"), bound({ scenario: "e" }));
    open(); await show("Crop answers");
    expect(items()).toHaveLength(1);
  });

  it("keeps the newest answer to one question, and drops all of them with the session", async () => {
    rememberJourney(answer(), bound({ savedAt: "2026-12-20T10:00:00Z" })); rememberJourney(answer(), bound());
    open(); await show("Crop answers");
    expect(items().map((item) => item.querySelector("time")!.dateTime)).toEqual(["2026-12-20T11:00:00Z"]);
    fail = { "/bff/": 401 };
    fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
    await waitFor(() => expect(document.querySelector(".history-list")).toBeNull());
    expect(window.sessionStorage.length).toBe(0);
  });
});

describe("what nothing means", () => {
  it.each([["Alerts", "/alerts"], ["Photos", "/captures"], ["Watering", "/irrigation/status"], ["Sensor readings", "/observations"], ["Crop seasons", "/crop-sessions"], ["Roof windows", "/ventilation/status"]])(
    "%s: refused and unread are not the same as nothing", async (kind, route) => {
      fail = { [route]: 403 }; open(); await show(kind);
      expect(panel().className).toMatch(/panel--denied/); expect(panel().textContent).toMatch(/may not read/); expect(panel().textContent).not.toMatch(/Nothing/);
      cleanup(); fail = { [route]: 503 }; open(); await show(kind);
      expect(panel().className).toMatch(/panel--unavailable/); expect(panel().textContent).toMatch(/could not be read/); expect(panel().textContent).not.toMatch(/Nothing/);
    });

  it("one window unread and the other with nothing is not nothing", async () => {
    fail = { "window=b": 503 }; window.history.replaceState(null, "", "/history?from=2026-12-01&to=2026-12-02");
    open(); await show("Roof windows");
    expect(panel().className).toMatch(/panel--unavailable/);
  });

  it("no answers says the farm keeps none, not that nothing was ever asked", async () => {
    open(); await show("Crop answers");
    expect(panel().textContent).toMatch(/No answers in this tab/); expect(panel().textContent).toMatch(/farm gives no list of past/);
  });

  it("a part that was read and is empty is empty", async () => {
    window.history.replaceState(null, "", "/history?from=2026-12-01&to=2026-12-02");
    open(); await show("Alerts");
    expect(panel().className).toMatch(/panel--empty/); expect(panel().textContent).toMatch(/No records/);
  });

  it("a list that was cut before it reached the period is not nothing", async () => {
    const real = fetch;
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => (String(input).includes("/captures")
      ? new Response(JSON.stringify({ captures: Array.from({ length: 100 }, (_, index) => ({ captureId: `cap-${index}`, admittedAtUtc: "2026-12-19T09:00:00Z", jobState: null, crop: null, label: null })) }), { status: 200, headers: { "Content-Type": "application/json" } })
      : real(input, init))));
    window.history.replaceState(null, "", "/history?from=2026-12-01&to=2026-12-02");
    open(); await show("Photos");
    expect(panel().className).toMatch(/panel--unavailable/); expect(panel().textContent).toMatch(/does not reach back/);
  });

  it("everything empty with a part missing is not called nothing", async () => {
    fail = { "/alerts": 503 }; window.history.replaceState(null, "", "/history?from=2026-12-02&to=2026-12-03");
    open(); await waitFor(() => expect(document.querySelector(".panel")).not.toBeNull());
    expect(panel().className).toMatch(/panel--unavailable/);
  });

  it("names the photo limit before anyone reaches it, and only where photos are listed", async () => {
    open(); await show("Photos");
    expect(document.body.textContent).toMatch(/newest 100 photos/); expect(document.body.textContent).toMatch(/they cannot be looked up by date/);
    fireEvent.click(screen.getByRole("button", { name: "Alerts" }));
    expect(document.body.textContent).not.toMatch(/newest 100 photos/);
  });
});

