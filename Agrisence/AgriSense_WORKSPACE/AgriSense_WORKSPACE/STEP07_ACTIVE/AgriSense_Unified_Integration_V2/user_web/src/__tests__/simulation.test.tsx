import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { SimulationPage } from "../pages/Simulation";
import { farmSays } from "../i18n/farmWords";
import { translate } from "../i18n/catalogue";
import { moistureOf, soilBlock } from "../state/bench";

/**
 * UX-R1: choosing or typing a soil value asks nothing and writes nothing. The value sent is the
 * value typed, an answer belongs to that value only, and a watering starts only when asked for.
 */
const SESSION = {
  actor: { id: "usr-1", role: "OWNER" }, scope: { farm: "farm-a", plot: "plot-1", global: false },
  memberships: [{ farm: "farm-a", plot: "plot-1" }, { farm: "synthetic-lab", plot: "bench-1" }],
  expiresAtUtc: new Date(Date.now() + 3600_000).toISOString()
};
const BENCH_FARM = { farm: "synthetic-lab", label: "Synthetic bench (not a real farm)", timezone: "UTC", described: true,
  revision: 1, role: "OWNER", characteristics: {}, plots: [{ plot: "bench-1", label: "Bench plot", environment: "greenhouse", revision: 1, characteristics: {} }] };
const REAL_FARM = { farm: "farm-a", label: "North field", timezone: "Africa/Cairo", described: true, revision: 3,
  role: "OWNER", characteristics: {}, plots: [] };
const OPERATION = { operationId: "op-1", status: "command_created", version: 1, cycleNumber: 1, doseMl: 150, reservedMl: 150,
  reservationMl: 150, estimatedRunS: 85.7, authorizedRunS: 85.7, flowMlPerMin: 105, mine: true, deliveredMl: null, uncertainMl: null, running: false,
  createdAtUtc: null, updatedAtUtc: null, simulated: true, physicalPumpCommand: false };

const advice = (moisture: number) => {
  const dry = moisture < 30;
  return { scope: { farm: "synthetic-lab", plot: "bench-1" }, crop: "tomato", environment: "greenhouse", cropSource: "", environmentSource: "",
    rule4: { evaluated: true, status: "", decision: dry ? "irrigate_recommended" : "target_reached",
      reasons: [dry ? `Moisture ${moisture.toFixed(1)}% VWC is below start threshold 30.0%. Recommended dose is 150.0 ml (estimated 85.7 s), subject to independent controller safety checks.`
        : "Moisture reached target 40.0% VWC; stop the irrigation cycle."],
      missing: [], pumpCommandSent: false, simulated: true, stateSource: "", approval: { status: null, note: null },
      profile: { id: null, source: null }, policy: {}, projection: {},
      recommendation: { doseMl: dry ? 150 : null, endpoint: null, note: null }, skipped: [] } };
};

let writes: { path: string; body: Record<string, unknown> }[] = [];
let prepared = true;
let hold: (() => void)[] = [];
let holding = false;
beforeEach(() => {
  window.localStorage.clear(); window.sessionStorage.clear();
  writes = []; prepared = true; hold = []; holding = false;
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const sent = init?.body ? JSON.parse(String(init.body)) as Record<string, unknown> : {};
    if (init?.method && init.method !== "GET") writes.push({ path: url.replace(/^.*\/api\/bff/, ""), body: sent });
    let body: unknown = {};
    if (url.includes("/irrigation/advice")) {
      if (holding) await new Promise<void>((resolve) => hold.push(resolve));
      body = advice(Number(sent.moisturePct));
    } else if (url.includes("/simulation/transition")) {
      const status = { acknowledge: "command_acknowledged", start: "simulated_running", stop: "awaiting_confirmation", confirm: "confirmed" }[String(sent.eventType)];
      body = { status: "ok", operation: { ...OPERATION, status, startedAtUtc: "2026-12-22T10:00:00Z", stoppedAtUtc: "2026-12-22T10:01:21Z", updatedAtUtc: "2026-12-22T10:01:21Z", deliveredMl: sent.eventType === "confirm" ? sent.deliveredMl : null }, simulated: true, physicalPumpCommand: false, actuationEnabled: false };
    } else if (url.includes("/irrigation/simulation")) body = { status: "ok", operation: OPERATION, simulated: true, physicalPumpCommand: false, actuationEnabled: false };
    else if (url.includes("/ventilation/status")) body = { scope: {}, assessedAtUtc: null, fault: null,
      state: { state: url.includes("window=a") ? "open" : "closed", positionTrusted: true } };
    else if (url.includes("/crop-sessions")) body = { count: 1, cropSessions: prepared ? [{ id: "s", farm: "synthetic-lab", plot: "bench-1", crop: "tomato", status: "ACTIVE" }] : [] };
    else if (url.includes("/farms")) body = { count: 2, farms: prepared ? [REAL_FARM, BENCH_FARM] : [REAL_FARM] };
    else if (url.includes("/account") || url.includes("/session")) body = SESSION;
    return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
});
afterEach(() => { vi.useRealTimers(); cleanup(); vi.unstubAllGlobals(); });

const open = () => render(<PreferencesProvider><I18nProvider><SessionProvider><SimulationPage /></SessionProvider></I18nProvider></PreferencesProvider>);
const field = () => screen.getByLabelText("Water in the soil") as HTMLInputElement;
const askButton = () => screen.findByRole("button", { name: "Get watering advice" });
const change = (text: string) => fireEvent.change(field(), { target: { value: text } });

describe("the watering example (UX-R1)", () => {
  it("reads the farm on opening and writes nothing; examples and the slider only fill the field", async () => {
    open();
    await askButton();
    expect(field().value).toBe("22");
    fireEvent.click(screen.getByRole("button", { name: /Moist soil/ }));
    expect(field().value).toBe("42");
    fireEvent.change(screen.getByLabelText("Water in the soil, slider"), { target: { value: "37" } });
    expect(field().value).toBe("37");
    expect(screen.getByText(/You changed this example\. It started at 42%/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Reset this example" }));
    expect(field().value).toBe("42");
    expect(writes).toEqual([]);
  });

  it("sends exactly the value typed, and shows each example's own answer", async () => {
    open();
    fireEvent.click(await askButton());
    expect(await screen.findByRole("heading", { name: "Yes, water it" })).toBeTruthy();
    expect(screen.getByText("The soil is at 22%. Watering starts below 30%.")).toBeTruthy();
    expect(screen.getByText(/No water has been given/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Try moist soil" }));
    change("٤٢٫٥");
    fireEvent.click(await askButton());
    expect(await screen.findByRole("heading", { name: "No, it has enough water" })).toBeTruthy();
    // The dry answer is still beside it, and advice alone opened no watering.
    expect(screen.getByText("Yes, water it")).toBeTruthy();
    expect(writes.map((row) => [row.path, row.body.moisturePct])).toEqual([["/irrigation/advice", 22], ["/irrigation/advice", 42.5]]);
    expect(writes[0]!.body).toMatchObject({ farm: "synthetic-lab", plot: "bench-1", doseMl: 150 });
  });

  it("removes advice when the value changes, and drops a reply to the old value", async () => {
    open();
    fireEvent.click(await askButton());
    await screen.findByRole("heading", { name: "Yes, water it" });
    change("23");
    expect(screen.queryByText("Yes, water it")).toBeNull();
    holding = true;
    fireEvent.click(await askButton());
    await waitFor(() => expect(hold).toHaveLength(1));
    change("41");
    await act(async () => { hold[0]!(); await Promise.resolve(); });
    expect(screen.queryByText("Yes, water it")).toBeNull();
    expect(field().value).toBe("41");
  });

  it("refuses a value outside the farm's bounds as typed, without sending or clamping it", async () => {
    open();
    const button = await askButton();
    for (const text of ["", "101", "-1", "wet"]) {
      change(text);
      fireEvent.click(button);
      expect(screen.getByText(/Enter a number from 0 to 100/)).toBeTruthy();
      expect(field().value).toBe(text);
      expect(moistureOf(text)).toBeNull();
    }
    expect(writes).toEqual([]);
  });

  it("asks before it sets the practice plot up, and does not offer advice until it exists", async () => {
    prepared = false;
    open();
    expect(await screen.findByText(/This adds three things to your account/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Get watering advice" })).toBeNull();
    expect((screen.getByRole("button", { name: "Start this practice" }) as HTMLButtonElement).disabled).toBe(true);
    expect(writes).toEqual([]);
    fireEvent.click(screen.getByRole("button", { name: "Set it up" }));
    await waitFor(() => expect(writes.length).toBeGreaterThan(0));
    expect(writes.every((row) => JSON.stringify(row).includes("synthetic-lab"))).toBe(true);
  });

  it("stops setting the practice plot up when another account is found half way (UX-R8)", async () => {
    prepared = false;
    open();
    const button = await screen.findByRole("button", { name: "Set it up" });
    const answer = vi.mocked(fetch).getMockImplementation()!; let other = false;
    vi.mocked(fetch).mockImplementation(async (input, init) => {
      if (String(input).endsWith("/session") && other) return new Response(JSON.stringify({ ...SESSION, actor: { ...SESSION.actor, id: "usr-2" } }), { status: 200, headers: { "Content-Type": "application/json" } });
      const got = await answer(input, init); if (String(input).includes("/memberships")) other = true; return got;
    });
    fireEvent.click(button);
    await waitFor(() => expect(writes.some((row) => row.path === "/memberships")).toBe(true));
    await new Promise((done) => setTimeout(done, 80));
    expect(writes.map((row) => row.path)).toEqual(["/farms/synthetic-lab", "/farms/synthetic-lab/plots/bench-1", "/memberships"]);
  });

  it("starts the watering only when asked, and shows the pump running only between start and stop", async () => {
    open();
    fireEvent.click(await askButton());
    const run = await screen.findByRole("button", { name: "Run a practice watering" });
    expect(screen.getByText("Practice pump is off.")).toBeTruthy();
    vi.useFakeTimers();
    fireEvent.click(run);
    await act(async () => { await vi.advanceTimersByTimeAsync(10); });
    expect(screen.getAllByText("Practice pump is running.").length).toBeGreaterThan(0);
    expect(field().disabled).toBe(true);
    await act(async () => { await vi.advanceTimersByTimeAsync(82_000); });
    expect(screen.queryByText("Practice pump is running.")).toBeNull();
    // 81 recorded seconds at 105 ml a minute. The page never records the amount it asked for.
    expect(screen.getByText(/The farm recorded 141\.7 ml for the practice plot/)).toBeTruthy();
    const steps = writes.filter((row) => row.path.includes("transition")).map((row) => row.body.eventType);
    expect(steps).toEqual(["acknowledge", "start", "stop", "confirm"]);
    expect(writes.find((row) => row.path === "/irrigation/simulation")!.body.moisturePct).toBe(22);
  });

  it("shows each window's own recorded position", async () => {
    open();
    await askButton();
    expect(await screen.findByText(/Window A: open\. Window B: closed\./i)).toBeTruthy();
  });

  it("puts the same %VWC in the soil block, and says the farm's water sentences in Arabic", () => {
    expect(soilBlock(22)).toMatchObject({ measurements: { soil_moisture: 22 } });
    const t = (key: Parameters<typeof translate>[1], vars?: Record<string, string | number>) => translate("ar", key, vars);
    const said = farmSays(t, "ar", advice(22).rule4.reasons[0]!);
    expect(said.own).toBe(false);
    expect(said.text).toContain("٢٢");
    expect(said.text).toContain("٣٠");
    // An older record that contradicts itself: only its two numbers are said, and no earlier watering is guessed.
    const old = farmSays(t, "ar", "Moisture 36.0% VWC is below start threshold 30.0%. Estimated dose 150 ml.");
    expect(old.text).not.toContain("مفتوح");
    expect(old.text).toContain("٣٦");
    const going = farmSays(t, "ar", "Moisture 36.0% VWC is below the target 40.0%, and an irrigation cycle is already open, so it may continue. Recommended dose is 150.0 ml (estimated 85.7 s), subject to independent controller safety checks.");
    expect(going.text).toContain("يوجد ري مفتوح بالفعل");
    expect(going.text).toContain("٤٠");
    expect(farmSays(t, "ar", "Moisture did not increase plausibly after the last dose; inspect flow, leaks and sensor.").own).toBe(false);
    const both = "minimum closed dwell not met (elapsed 96.0s < 300s); minimum transition interval not met (elapsed 96.0s < 120s)";
    const en = (key: Parameters<typeof translate>[1], vars?: Record<string, string | number>) => translate("en", key, vars);
    expect(farmSays(en, "en", both)).toMatchObject({ own: false, text: expect.stringMatching(/300 seconds.*96/) });
    // A sentence with anything else in it stays the farm's own.
    expect(farmSays(en, "en", both + "; interlock open").own).toBe(true);
  });
});
