import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactElement } from "react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { resetFarmClock } from "../state/farmClock";
import { AlertsPage } from "../pages/Alerts";
import { CameraPage } from "../pages/Camera";
import { JourneysPage } from "../pages/Journeys";
import { OverviewPage } from "../pages/Overview";
import { IrrigationPage, VentilationPage } from "../pages/Controls";
import { HistoryPage } from "../pages/History";
import { SetupPage } from "../pages/Setup";
import { SettingsPage } from "../pages/Static";
import { SimulationPage } from "../pages/Simulation";

/**
 * A farm's times are in the farm's own zone and name it, on every page. One moment is used, late
 * enough that the hour and the day tell the zones apart: 22:30:15 on 22 December in UTC is 01:30:15
 * on the 23rd in Riyadh (the farm here), 07:30:15 on the 23rd in Tokyo and 17:30:15 on the 22nd in
 * New York. The farm in these tests is a stub and no real farm.
 */
const MOMENT = "2026-12-22T22:30:15.000Z", ENDS = "2026-12-23T03:15:00Z", PLACE = { farm: "farm-a", plot: "plot-1" };
const HOME = process.env.TZ, BENCH_LABEL = "Synthetic bench (not a real farm)";
type Row = Record<string, unknown>;
let zone: unknown, bench: Row | null, sent: { path: string; body: Row }[], asked: string[], farmsWork: boolean;

const view = (row: Row) => ({ described: true, revision: 1, role: "OWNER", characteristics: {}, plots: [], ...row });
beforeEach(() => {
  process.env.TZ = "Asia/Tokyo";
  window.localStorage.clear(); window.sessionStorage.clear(); resetFarmClock();
  zone = "Asia/Riyadh"; bench = null; sent = []; asked = []; farmsWork = true;
  // Only the date is held still. Timers and requests go on as usual.
  vi.useFakeTimers({ toFake: ["Date"], now: new Date(MOMENT) });
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://bff.invalid"), path = url.pathname.replace("/api/bff", "");
    const reply = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });
    if (init?.method && init.method !== "GET") sent.push({ path, body: JSON.parse(String(init.body ?? "{}")) as Row }); else asked.push(path + url.search);
    const op = { operationId: "op-1", status: "confirmed", requestedMl: 150, doseMl: 35, reservedMl: 35, reservationMl: 35, estimatedRunS: 20, authorizedRunS: 20, deliveredMl: 35, uncertainMl: 0,
      running: false, mine: true, simulated: true, createdAtUtc: MOMENT, startedAtUtc: MOMENT, stoppedAtUtc: MOMENT, updatedAtUtc: MOMENT };
    if (path === "/farms") return farmsWork ? reply({ count: 1, farms: [...(bench ? [bench] : []), view({ farm: "farm-a", label: "North field", timezone: zone,
      plots: [{ plot: "plot-1", label: "House 1", environment: "greenhouse", revision: 1, characteristics: {} }] })] }) : reply({ detail: "x" }, 503);
    if (path.startsWith("/farms/")) { // the setup of the practice farm, and what the farm then has on record
      const body = JSON.parse(String(init!.body)) as Row;
      if (path.includes("/plots/")) { bench!.plots = [{ plot: "bench-1", label: body.label, environment: body.environment, revision: 1, characteristics: {} }]; return reply({}); }
      bench = view({ farm: "synthetic-lab", plots: bench?.plots ?? [], label: body.label, timezone: body.timezoneName, revision: Number(bench?.revision ?? 0) + 1 });
      return reply(bench);
    }
    if (path === "/crop-sessions") return reply({ count: 1, cropSessions: [{ cropSessionId: "cs", ...PLACE, crop: "tomato", status: "ACTIVE", startedAt: Date.parse(MOMENT) / 1000, revision: 1 },
      ...(bench ? [{ cropSessionId: "cb", farm: "synthetic-lab", plot: "bench-1", crop: "tomato", status: "ACTIVE" }] : [])] });
    if (path === "/alerts/summary") return reply({ counts: {}, total: 0, delivery: "disabled" });
    if (path === "/alerts") return reply({ delivery: "disabled", alerts: [{ alertId: "alert_1", alertKey: "k", factKind: "inference_degraded", severity: "critical", state: "ACTIVE", scope: PLACE, occurrences: 2, version: 1,
      firstSeenUtc: MOMENT, lastSeenUtc: MOMENT, ackedUtc: null, resolvedUtc: null }] });
    const request = { requestId: "cam-1", jobId: "j", state: "pending_consumer", consumerState: "UNAVAILABLE", requestedAtUtc: MOMENT, scope: PLACE };
    if (path === "/capture-requests") return reply({ requests: [request, { ...request, requestId: "cam-2" }] });
    if (path === "/captures/schedules") return reply({ scope: PLACE, requests: [], workers: [{ state: "running", lastHeartbeatUtc: MOMENT, cycles: 1, jobsCompleted: 0, jobsFailed: 0 }],
      schedules: [{ scheduleId: "s", ...PLACE, intervalSeconds: 1800, nextDueUtc: MOMENT, enabled: true, mode: "automate", revision: 1 }] });
    if (path === "/captures") return reply({ captures: [{ captureId: "c-1", requestId: "x", admittedAtUtc: MOMENT, jobState: "SUCCEEDED", label: "healthy", confidence: 0.9, crop: "tomato" }] });
    if (path === "/crops") return reply({ crops: [{ id: "tomato", label: "Tomato", enabled: true, leafCheck: true, environments: ["greenhouse"] }] });
    if (path === "/account") return reply({ actor: { id: "usr-1", roles: ["OWNER"] }, userId: "usr-1", global: true, memberships: [{ ...PLACE, role: "OWNER" }, { farm: "synthetic-lab", plot: "bench-1", role: "OPERATOR" }],
      scopes: [{ farm: "*", plot: null, role: "OWNER", permissions: ["alerts:read", "alerts:act", "assets:read", "assets:write", "farms:read", "crops:write", "membership:manage", "irrigation:write", "identity:read"] }] });
    if (path === "/observations") return reply({ contract: "g0-observation-http/1", scope: PLACE, state: "RECORDED", count: 2, irregular: false, largestGapSeconds: 300, ledger: null,
      window: { startUtc: "2026-12-21T22:30:15Z", endUtc: MOMENT, limit: 2000 }, cadence: { requiredReadings: 6, intervalMinutes: 5, toleranceSeconds: 6 },
      freshness: { state: "FRESH", ageSeconds: 60, expectedIntervalSeconds: 300, ageReadings: 0.2 },
      points: ["2026-12-22T22:25:15.000Z", MOMENT].map((at, index) => ({ observationId: `o-${index}`, observedAtUtc: at, receivedAtUtc: null, sequence: index, origin: "field_sensor", values: { Tair: 21, Rhair: 60 }, units: { Tair: "°C" }, provenance: { Tair: "field_sensor" } })) });
    if (path === "/irrigation/status") return reply({ operationsRead: true, recorded: true, simulated: true, physicalPumpCommand: false, readAtUtc: MOMENT, lastOperation: op, history: [op], operationCount: 1,
      accounting: { today: "2026-12-22", deliveredTodayMl: 35, reservedTodayMl: 0, uncertainTodayMl: 0, deliveredLifetimeMl: 35 } });
    if (path === "/irrigation/profiles") return reply({ profiles: [] });
    if (path === "/crop-profile") return reply({ crop: "tomato", environment: "greenhouse", media: ["mineral_soil"], stages: ["vegetative"], moisture: null });
    if (path === "/ventilation/status") return reply({ scope: PLACE, window: url.searchParams.get("window"), assessedAtUtc: MOMENT, activeOperation: null, fault: null, state: { state: "initialized", reportedState: "closed", reportedQuality: "ok",
      positionTrusted: true, initializationConfirmed: true, initializationTimestamp: MOMENT, lastConfirmedAtUtc: MOMENT, stateVersion: 1, awaitingReconciliation: false, manualOverride: null, activeVentilationReasons: [] } });
    if (path === "/journeys") return reply({ environment: "greenhouse", scenario: "recommend_crop", decision: "", provenance: "", skipped: [], recommendations: [], refusals: [], climate: null, ventilation: null, rules: [] });
    if (path === "/session") return reply({ actor: { id: "usr-1", role: "OWNER" }, scope: { ...PLACE, global: false }, memberships: [PLACE, { farm: "synthetic-lab", plot: "bench-1" }], expiresAtUtc: ENDS });
    return reply({});
  }));
});
afterEach(() => { vi.useRealTimers(); cleanup(); vi.unstubAllGlobals(); if (HOME === undefined) delete process.env.TZ; else process.env.TZ = HOME; });

/** Without the invisible marks that keep a direction. */
const plain = (text: string) => text.replace(/[\u200e\u200f\u061c\u2066-\u2069]/g, "").replace(/\u202f/g, " ");
const page = () => plain(document.body.textContent ?? "");
const show = (node: ReactElement, locale: "en" | "ar" = "en") => {
  cleanup();
  window.localStorage.setItem("agrisense.notebook.locale", locale);
  window.localStorage.setItem("agrisense.notebook.scope", JSON.stringify(PLACE));
  render(<PreferencesProvider><I18nProvider><SessionProvider>{node}</SessionProvider></I18nProvider></PreferencesProvider>);
};
const says = (text: string) => waitFor(() => expect(page()).toContain(text), { timeout: 4000 });
/** Everything the page shows once its reads are in. */
const settled = async (node: ReactElement, mark: string, locale: "en" | "ar" = "en") => { show(node, locale); await says(mark); return page(); };

const EN = "23 Dec 2026, 01:30, Saudi Arabia time", UTC = "22 Dec 2026, 22:30 UTC (the farm's time zone is not known)";
const AR = "٢٣/١٢/٢٠٢٦، ١:٣٠ ص بتوقيت المملكة العربية السعودية", AR_UTC = "٢٢/١٢/٢٠٢٦، ١٠:٣٠ م بتوقيت UTC (المنطقة الزمنية للمزرعة غير معروفة)";
/** What the device would have shown, in either language: Tokyo or New York. */
const DEVICE = /0?7:30|17:30|٧:٣٠|٥:٣٠/;

const PAGES: [name: string, node: () => ReactElement, sentences: string[], arabic: string[]][] = [
  ["Alerts", () => <AlertsPage />, ["Last recorded {}", "{}"], ["{}"]],
  ["Camera", () => <CameraPage />, ["{}"], ["{}"]],
  ["Irrigation", () => <IrrigationPage />, ["{}"], ["{}"]],
  ["Ventilation", () => <VentilationPage />, ["{}"], ["{}"]],
  ["Overview", () => <OverviewPage />, ["{}"], ["{}"]]
];
const BAD: [string, unknown][] = [["missing", null], ["empty", ""], ["blank", " "], ["one that does not exist", "Mars/Olympus"]];

describe.each(PAGES)("times on %s", (name, node) => {
  it("are in the farm's zone and name it, on a device in Tokyo and on one in New York", async () => {
    const tokyo = await settled(node(), EN);
    expect(new Date(MOMENT).getHours()).toBe(7);
    expect(tokyo).not.toMatch(DEVICE);
    process.env.TZ = "America/New_York";
    expect(new Date(MOMENT).getHours()).toBe(17);
    expect((await settled(node(), EN)).includes("Tokyo")).toBe(false);
    await waitFor(() => expect(page()).toBe(tokyo));
  });

  it("read the same in Arabic, right to left, with the zone set apart", async () => {
    const text = await settled(node(), AR, "ar");
    expect(document.documentElement.dir).toBe("rtl");
    expect(document.body.textContent).toContain("\u2068المملكة العربية السعودية\u2069");
    expect(text).not.toMatch(DEVICE);
  });

  it.each(BAD)("are in UTC and say why when the farm's zone is %s", async (_kind, value) => {
    zone = value;
    expect(await settled(node(), UTC)).not.toMatch(DEVICE);
    expect(await settled(node(), AR_UTC, "ar")).not.toMatch(DEVICE);
    expect(document.body.textContent).toContain("\u2068UTC\u2069");
  });

  if (name !== "Irrigation" && name !== "Ventilation") it("are in UTC, not the device's zone, when the farm's record could not be read", async () => {
    farmsWork = false;
    expect(await settled(node(), UTC)).not.toMatch(DEVICE);
  });
});

describe("the other places that show a farm's time", () => {
  it("Overview names the zone for its short times, its chart and the hour the water day began", async () => {
    await settled(<OverviewPage />, EN);
    expect(document.querySelector("#now-title + p")!.textContent).toBe("Times are in \u2068Saudi Arabia\u2069 time.");
    expect(page()).toContain("Times shown in Saudi Arabia."); expect(page()).toContain("That day began at 03:00, Saudi Arabia time.");
    expect(page()).toMatch(/Checked at 01:30, Saudi Arabia time/);
    zone = "nowhere"; await settled(<OverviewPage />, UTC);
    expect(plain(document.querySelector("#now-title + p")!.textContent!)).toBe("Times are in UTC (the farm's time zone is not known).");
    expect(page()).toContain("That day began at 00:00 UTC (the farm's time zone is not known).");
    expect(page()).not.toContain("Times shown in");
  });

  it("Alerts names the zone once beside the short list of steps", async () => {
    await settled(<AlertsPage />, EN);
    expect([...document.querySelectorAll("dl > div")].map((row) => plain(row.textContent!))).toContain("TimesSaudi Arabia time");
  });

  it("Journeys says when a sensor reading was taken, and sends the farm's own time for it", async () => {
    const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
    const type = (name: string, value: string) => fireEvent.change(screen.getByLabelText(name), { target: { value } });
    const ask = async (said: string) => {
      sent = []; show(<JourneysPage />);
      fireEvent.click(await screen.findByRole("button", { name: /Find crops for my soil/ }));
      type("Soil pH", "6"); press(/^Continue$/); press("Use the last sensor reading");
      await says(said); expect(page()).not.toMatch(DEVICE); // beside the number
      type("Stage these air readings are for", "vegetative"); type("Time of day", "day"); press(/^Continue$/);
      await says(said); expect(page()).not.toMatch(DEVICE); // and again in the review
      press(/^Find crops$/); await waitFor(() => expect(sent).toHaveLength(1));
      return sent[0]!;
    };
    const first = await ask(EN);
    expect(JSON.stringify(first.body)).toContain(MOMENT);
    zone = ""; expect(await ask(UTC)).toEqual(first);
  });

  it("Setup dates a crop by the farm's day and says so when it has no zone", async () => {
    await settled(<SetupPage />, "23 Dec 2026"); expect(page()).toContain("Saudi Arabia");
    zone = "Mars/Olympus"; await settled(<SetupPage />, "22 Dec 2026 UTC (the farm's time zone is not known)");
  });

  it("History says whose zone it uses when the farm has none", async () => {
    await settled(<HistoryPage />, "Times are in Saudi Arabia time.");
    zone = null; await settled(<HistoryPage />, "The farm's time zone is not known. Times are in this device's time zone, Asia/Tokyo.");
  });

  it("asks the farm the same whatever its zone is, and sends nothing", async () => {
    const seen: string[][] = [];
    for (const value of ["Asia/Riyadh", "Africa/Cairo", null, "Mars/Olympus"]) {
      zone = value; asked = [];
      for (const node of [<AlertsPage key="a" />, <CameraPage key="c" />, <IrrigationPage key="i" />, <VentilationPage key="v" />, <OverviewPage key="o" />]) { show(node); await says(value === null || value === "Mars/Olympus" ? "not known" : "time"); await new Promise((done) => setTimeout(done, 60)); }
      seen.push([...new Set(asked)].sort());
    }
    expect(seen[0]!.length).toBeGreaterThan(8);
    for (const other of seen.slice(1)) expect(other).toEqual(seen[0]);
    expect(sent).toEqual([]);
  });
});

describe("the end of the session", () => {
  it("is in the viewer's own zone and names it, whatever the farm's zone is", async () => {
    const tokyo = await settled(<SettingsPage />, "23 Dec 2026, 12:15 (time zone of this device: Asia/Tokyo)");
    zone = null; expect(await settled(<SettingsPage />, "23 Dec 2026, 12:15 (time zone of this device: Asia/Tokyo)")).toBe(tokyo);
    process.env.TZ = "America/New_York"; await settled(<SettingsPage />, "22 Dec 2026, 22:15 (time zone of this device: America/New York)");
    process.env.TZ = "Africa/Cairo"; await settled(<SettingsPage />, "٢٣/١٢/٢٠٢٦، ٥:١٥ ص (المنطقة الزمنية لهذا الجهاز: مصر)", "ar");
    expect(document.body.textContent).toContain("\u2068مصر\u2069");
  });

  it.each([["none", undefined], ["Etc/Unknown", "Etc/Unknown"], ["one that does not exist", "Mars/Olympus"]])("is in UTC and says so when the device gives %s", async (_kind, value) => {
    const real = Intl.DateTimeFormat.prototype.resolvedOptions;
    const spy = vi.spyOn(Intl.DateTimeFormat.prototype, "resolvedOptions").mockImplementation(function (this: Intl.DateTimeFormat) { return { ...real.call(this), timeZone: value as string }; });
    await settled(<SettingsPage />, "23 Dec 2026, 03:15 UTC (this device's time zone is not known)");
    await settled(<SettingsPage />, "٢٣/١٢/٢٠٢٦، ٣:١٥ ص بتوقيت UTC (المنطقة الزمنية لهذا الجهاز غير معروفة)", "ar");
    spy.mockRestore();
  });
});

describe("the practice farm's zone", () => {
  const practice = (row: Row): Row => view({ farm: "synthetic-lab", label: BENCH_LABEL, timezone: "UTC", revision: 4, ...row });
  /** Runs the page's own setup and gives what it wrote on farm records. */
  const setUp = async () => {
    show(<SimulationPage />);
    const button = await waitFor(() => { const found = document.querySelector<HTMLButtonElement>('[data-action="lab-prepare"], [data-action="bench-prepare"], .setup button'); expect(found).toBeTruthy(); return found!; });
    expect(sent).toEqual([]); // opening the page writes nothing
    fireEvent.click(button);
    await waitFor(() => expect(sent.some((row) => row.path.includes("/plots/"))).toBe(true));
    return sent.filter((row) => /^\/farms\/[^/]+$/.test(row.path));
  };

  it("is Egypt for a new one", async () => {
    expect(await setUp()).toEqual([{ path: "/farms/synthetic-lab", body: { label: BENCH_LABEL, timezoneName: "Africa/Cairo", expectedRevision: 0 } }]);
  });

  it.each([["UTC", "UTC"], ["no zone", null], ["an unusable zone", "Mars/Olympus"]])("becomes Egypt on the existing record that has %s", async (_kind, value) => {
    bench = practice({ timezone: value });
    expect(await setUp()).toEqual([{ path: "/farms/synthetic-lab", body: { label: BENCH_LABEL, timezoneName: "Africa/Cairo", expectedRevision: 4 } }]);
  });

  it("stays as it is when somebody chose another, or when the record has another name", async () => {
    bench = practice({ timezone: "Asia/Riyadh" }); expect((await setUp())[0]!.body.timezoneName).toBe("Asia/Riyadh");
    sent = []; bench = practice({ label: "Somebody's farm" }); expect((await setUp())[0]!.body.timezoneName).toBe("UTC");
  });

  it("is never written to a grower's farm, not even to one without a zone", async () => {
    zone = null; await setUp();
    expect(sent.filter((row) => row.path.startsWith("/farms/")).every((row) => row.path.startsWith("/farms/synthetic-lab"))).toBe(true);
  });
});
