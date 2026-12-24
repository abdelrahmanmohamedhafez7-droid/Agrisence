import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { SimulationPage } from "../pages/Simulation";
import { resetFarmClock } from "../state/farmClock";

/**
 * Times on /simulation are in the practice farm's own zone and name it. The device is in Tokyo, the
 * farm is not. One moment is used throughout, late enough that the three zones disagree about the
 * hour and the day: 22:30:15 on 22 December in UTC is 00:30:15 on the 23rd in Egypt and 07:30:15 in
 * Tokyo.
 */
const MOMENT = "2026-12-22T22:30:15.000Z";
const HOME = process.env.TZ;
const SESSION = { actor: { id: "usr-1", role: "OWNER" }, scope: { farm: "farm-a", plot: "plot-1", global: false },
  memberships: [{ farm: "farm-a", plot: "plot-1" }, { farm: "synthetic-lab", plot: "bench-1" }], expiresAtUtc: "2027-12-22T00:00:00Z" };
const PLOT = { plot: "bench-1", label: "Bench plot", environment: "greenhouse", revision: 1, characteristics: {} };
let zone: unknown, moment: string, readable: boolean, sent: string[];

beforeEach(() => {
  process.env.TZ = "Asia/Tokyo";
  window.localStorage.clear(); window.sessionStorage.clear(); resetFarmClock();
  zone = "Africa/Cairo"; moment = MOMENT; readable = true; sent = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://bff.invalid"), path = url.pathname.replace("/api/bff", "");
    const reply = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });
    if (init?.method && init.method !== "GET") sent.push(`${path} ${String(init.body)}`);
    // A watering that started at the moment. The farm gives no time of its own, so its end stays open.
    const op = { operationId: "op-1", status: path.endsWith("/transition") ? "awaiting_confirmation" : "simulated_running", requestedMl: 150, doseMl: 35, reservedMl: 35, reservationMl: 35, estimatedRunS: 20, authorizedRunS: 20,
      flowMlPerMin: 105, mine: true, simulated: true, deliveredMl: 0, uncertainMl: 0, running: true, startedAtUtc: moment, updatedAtUtc: moment };
    if (path.endsWith("/transition")) return reply({ operation: op });
    if (path === "/irrigation/status") return readable ? reply({ operationsRead: true, lastOperation: op, history: [op], accounting: null }) : reply({ detail: "x" }, 503);
    if (path === "/ventilation/status") return reply({ activeOperation: null, fault: null, state: { state: "initialized", reportedState: "closed", positionTrusted: true } });
    if (path === "/observations") return reply({ count: 1, state: "OK", points: [{ observedAtUtc: moment }] });
    if (path === "/journeys") return reply({ recommendations: [], climate: null, ventilation: null, rules: [{ rule: "rule1_soil_analysis", status: "ok", missing: [], reasons: [], reason: null, invalid: [] }] });
    if (path.startsWith("/alerts")) return reply({ alerts: [{ alertId: "a-1", factKind: "sensor_stale", severity: "warning", state: "ACTIVE", firstSeenUtc: moment }] });
    if (path === "/crop-sessions") return reply({ cropSessions: [{ farm: "synthetic-lab", plot: "bench-1", crop: "tomato", status: "ACTIVE" }] });
    // The grower's own farm comes first and has a zone of its own. The page is not about that farm.
    if (path === "/farms") return reply({ farms: [{ farm: "farm-a", label: "North field", timezone: "America/New_York", described: true, revision: 3, role: "OWNER", characteristics: {}, plots: [] },
      { farm: "synthetic-lab", label: "Synthetic bench (not a real farm)", timezone: zone, described: true, revision: 1, role: "OWNER", characteristics: {}, plots: [PLOT] }] });
    return reply(SESSION);
  }));
});
afterEach(() => { vi.useRealTimers(); cleanup(); vi.unstubAllGlobals(); if (HOME === undefined) delete process.env.TZ; else process.env.TZ = HOME; });

/** Without the invisible marks that keep a direction. `raw` keeps them. */
const plain = (text: string) => text.replace(/[\u200e\u200f\u061c\u2066-\u2069]/g, "").replace(/\u202f/g, " ");
const words = { en: { check: "Check again" }, ar: { check: "افحص مرة أخرى" } };
const open = async (locale: "en" | "ar" = "en") => {
  window.localStorage.setItem("agrisense.notebook.locale", locale);
  // Only the date is held still. Timers and requests go on as usual.
  vi.useFakeTimers({ toFake: ["Date"], now: new Date(moment) });
  render(<PreferencesProvider><I18nProvider><SessionProvider><SimulationPage /></SessionProvider></I18nProvider></PreferencesProvider>);
  await waitFor(() => expect(document.querySelector(".practice-held, .setup")).toBeTruthy());
};
const readAt = () => document.querySelector(".practice-held > .hint")!.textContent!;
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const card = () => document.querySelector(".verdict")!.textContent!;
/** The start of a watering and the newest reading; the time of the check is then on the card. */
const all = async (locale: "en" | "ar" = "en") => {
  await open(locale);
  await waitFor(() => screen.getByRole("button", { name: words[locale].check }));
  const start = card();
  press(words[locale].check);
  await waitFor(() => expect(card()).not.toBe(start));
  const details = [...document.querySelectorAll("details.explain")].at(-1)!;
  fireEvent.click(details.querySelector(".grid .card-head button")!);
  await waitFor(() => expect(details.querySelectorAll(".grid dl dd")).toHaveLength(3));
  return { start, newest: details.querySelectorAll(".grid dl dd")[2]!.textContent! };
};

describe("the times on /simulation", () => {
  it("really runs on a device whose zone is not the farm's", () => {
    expect(Intl.DateTimeFormat().resolvedOptions().timeZone).toBe("Asia/Tokyo");
    expect(new Date(MOMENT).getHours()).toBe(7);
  });

  it("gives the time of the reading in the farm's zone and names it, in English", async () => {
    await open();
    expect(plain(readAt())).toBe("Read at 00:30:15, Egypt time.");
  });

  it("gives the same moment in Arabic, right to left, with the zone in Arabic", async () => {
    await open("ar");
    expect(document.documentElement.dir).toBe("rtl");
    expect(plain(readAt())).toBe("قُرئت الساعة ١٢:٣٠:١٥ ص بتوقيت مصر.");
  });

  it("does not depend on the device: another device zone changes nothing", async () => {
    await open(); const tokyo = readAt(); cleanup(); vi.useRealTimers();
    process.env.TZ = "America/Los_Angeles";
    expect(new Date(MOMENT).getHours()).toBe(14);
    await open(); expect(readAt()).toBe(tokyo);
  });

  it("follows the farm's summer time", async () => {
    moment = "2026-07-01T22:30:15.000Z";
    await open(); expect(plain(readAt())).toBe("Read at 01:30:15, Egypt time.");
  });

  it("names UTC when the farm's record says UTC, also inside an Arabic sentence", async () => {
    zone = "UTC";
    await open(); expect(plain(readAt())).toBe("Read at 22:30:15, UTC time."); cleanup(); vi.useRealTimers();
    await open("ar"); expect(plain(readAt())).toBe("قُرئت الساعة ١٠:٣٠:١٥ م بتوقيت UTC.");
    // The Latin name is set apart, so the full stop stays at the end of the Arabic line.
    expect(readAt()).toContain("\u2068UTC\u2069");
  });

  it.each([["missing", null], ["empty", " "], ["one that does not exist", "Mars/Olympus"]])("does not use the device's zone when the farm's is %s, and says so", async (_name, value) => {
    zone = value;
    await open(); expect(plain(readAt())).toBe("Read at 22:30:15 UTC (the practice farm's time zone is not known)."); cleanup(); vi.useRealTimers();
    await open("ar"); expect(plain(readAt())).toBe("قُرئت الساعة ١٠:٣٠:١٥ م بتوقيت UTC (المنطقة الزمنية للمزرعة التجريبية غير معروفة).");
  });

  it("uses the same zone for every other time on the page", async () => {
    const seen = await all();
    expect(plain(seen.start)).toContain("A simulated watering was running at 23 Dec 2026, 00:30, Egypt time. This page cannot tell");
    expect(plain(card())).toContain("Checked at 23 Dec 2026, 00:30, Egypt time.");
    expect(plain(seen.newest)).toBe("23 Dec 2026, 00:30, Egypt time");
  });

  it("says it in Arabic for every other time too", async () => {
    const seen = await all("ar");
    for (const text of [seen.start, card(), seen.newest]) { expect(plain(text)).toContain("٢٣/١٢/٢٠٢٦"); expect(text).toContain("بتوقيت \u2068مصر\u2069"); }
  });

  it("keeps UTC and the reason for every other time when the farm has no zone", async () => {
    zone = null; const seen = await all();
    for (const text of [seen.start, card(), seen.newest]) expect(plain(text)).toContain("22 Dec 2026, 22:30 UTC (the practice farm's time zone is not known)");
    expect(document.body.textContent).not.toMatch(/07:30/);
  });

  it("gives the time of an alert in the same zone", async () => {
    await open();
    fireEvent.click(document.querySelector('[data-practice="camera"]')!);
    fireEvent.click(document.querySelector('[data-action="practice-agree"]')!);
    fireEvent.click(document.querySelector('[data-action="practice-run"]')!);
    await waitFor(() => expect(plain(document.querySelector(".report-table tbody td:last-child")?.textContent ?? "")).toBe("23 Dec 2026, 00:30, Egypt time"));
  });

  it("marks the time of an unanswered check as well", async () => {
    await open(); await waitFor(() => screen.getByRole("button", { name: "Check again" }));
    readable = false; press("Check again");
    await waitFor(() => expect(plain(card())).toContain("Checked at 23 Dec 2026, 00:30, Egypt time. The farm did not answer."));
  });

  it("changes what is shown and nothing that is sent", async () => {
    const run = async (value: unknown) => {
      zone = value; sent = []; await open();
      fireEvent.click(document.querySelector('[data-practice="stale"]')!);
      fireEvent.click(document.querySelector('[data-action="practice-run"]')!);
      await waitFor(() => expect(document.querySelector('[data-action="practice-reset"]')).toBeTruthy());
      press("Stop the pump"); await waitFor(() => expect(sent.some((row) => row.includes('"stop"'))).toBe(true));
      cleanup(); vi.useRealTimers(); return sent;
    };
    const cairo = await run("Africa/Cairo");
    expect(cairo.join()).toContain(MOMENT.slice(0, 10)); // the bodies do carry times, and those stay UTC
    expect(await run(null)).toEqual(cairo);
    expect(await run("UTC")).toEqual(cairo);
  });
});
