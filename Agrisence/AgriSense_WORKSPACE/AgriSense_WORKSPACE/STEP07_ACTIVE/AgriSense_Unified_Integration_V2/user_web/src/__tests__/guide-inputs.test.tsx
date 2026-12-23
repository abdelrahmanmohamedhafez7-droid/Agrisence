import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { JourneysPage } from "../pages/Journeys";
import { buildJourneyRequest } from "../api/journeys";
import { farmSays } from "../i18n/farmWords";
import { readNumber } from "../i18n/number";
import { translate } from "../i18n/catalogue";
import type { MessageKey } from "../i18n/catalogue";
import { readJourneysFor } from "../state/lastJourney";

/**
 * UX-R4: a grower gives only what the question reads, checks it, and gets an answer about exactly
 * that. The farm in here is a double; its bodies are shortened copies of real ones.
 */
const say = (locale: "en" | "ar") => (key: MessageKey, vars?: Record<string, string | number>) => translate(locale, key, vars);

describe("numbers as growers type them (UX-R4)", () => {
  it("asks about a comma that could mean two numbers, and never picks one", () => {
    expect(readNumber("1,500")).toBeNaN();
    expect(readNumber("١،٥٠٠")).toBeNaN();
    // These have only one meaning.
    expect(readNumber("1,500.5")).toBe(1500.5);
    expect(readNumber("12,345,678")).toBe(12345678);
    expect(readNumber("0,125")).toBe(0.125);
    expect(readNumber("6,25")).toBe(6.25);
    expect(readNumber("١٬٥٠٠")).toBe(1500);
    expect(readNumber("١٬٥٠٠٫٢٥")).toBe(1500.25);
    expect(readNumber("٠")).toBe(0);
    expect(readNumber("1.500")).toBe(1.5);
    expect(readNumber("1,50,0")).toBeNaN();
  });
  it("prints the farm's number as the farm gave it, so a limit is never crossed by rounding", () => {
    const line = "ph outside target: above (6.504 pH, target [5.5, 6.5])";
    expect(farmSays(say("en"), "en", line).text).toBe("Soil pH is too high: 6.504. The range is 5.5–6.5.");
    expect(farmSays(say("ar"), "ar", line).text).toContain("٦٫٥٠٤");
    expect(farmSays(say("en"), "en", "ec outside target: above (2.5004 mS/cm, target 2.5)").text).toContain("2,500.4 µS/cm");
    expect(farmSays(say("en"), "en", "Moisture 29.996% VWC is below start threshold 30.0%. Recommended dose is 150.0 ml").text).toContain("29.996%");
  });
});

describe("what travels to the farm (UX-R4)", () => {
  const scope = { farm: "farm-a", plot: "plot-1" };
  const base = { crop: "tomato", soil: { ph: 6.5 }, greenhouse: null, observations: null };
  it("needs no greenhouse description and no typed air: the farm answers without them", () => {
    expect(buildJourneyRequest({ ...base, journey: "greenhouse:recommend_crop" }, scope)).not.toHaveProperty("greenhouse_capability");
    const monitor = buildJourneyRequest({ ...base, soil: null, journey: "greenhouse:monitor_existing_crop", stage: "vegetative" }, scope);
    expect(monitor).not.toHaveProperty("greenhouse_observations");
  });
  it("says who the soil numbers came from, so the farm does not call them a sensor's", () => {
    expect((buildJourneyRequest({ ...base, journey: "open_field:recommend_crop" }, scope).soil as Record<string, unknown>).source).toBe("grower_entry");
    expect((buildJourneyRequest({ ...base, journey: "open_field:recommend_crop", example: true }, scope).soil as Record<string, unknown>).source).toBe("example_not_measured");
  });
  it("keeps the time and unit of an air value that came from the sensor", () => {
    const body = buildJourneyRequest({ ...base, journey: "greenhouse:recommend_crop", stage: "vegetative", period: "day",
      observations: { air_temperature: 24.123456, air_humidity: 0 }, observedAt: { air_temperature: "2026-12-23T10:00:00Z" } }, scope);
    expect(body.greenhouse_observations).toEqual({ stage: "vegetative", period: "day", air_humidity: 0,
      air_temperature: { value: 24.123456, unit: "°C", timestamp: "2026-12-23T10:00:00Z", source: "sensor_record" } });
  });
  it("asks about watering only while a crop is growing", () => {
    const watering = { medium: "mineral_soil", moistureMethod: "capacitive_calibrated", moisturePct: 0, tankLevelPct: 80, doseMl: 150,
      maxDailyMl: 400, maxCycleMl: 300, maxRunS: 300, flowMlPerMin: 105 };
    expect(buildJourneyRequest({ ...base, soil: null, journey: "open_field:monitor_existing_crop", stage: "vegetative", watering }, scope).watering).toEqual(watering);
    expect(() => buildJourneyRequest({ ...base, journey: "open_field:recommend_crop", watering }, scope)).toThrow(/WATERING_NOT_APPLICABLE/);
  });
});

const PLOTS = [
  { plot: "plot-1", label: "House 1", environment: "greenhouse", revision: 1, characteristics: { ventilation_type: "ridge", heat_load_kw: 0 } },
  { plot: "plot-2", label: "Open block", environment: "open_field", revision: 1, characteristics: {} }];
const SESSION = { actor: { id: "usr-1", role: "OWNER" }, scope: { farm: "farm-a", plot: "plot-1", global: false },
  memberships: [{ farm: "farm-a", plot: "plot-1" }, { farm: "farm-a", plot: "plot-2" }, { farm: "farm-a", plot: "plot-9" }],
  expiresAtUtc: new Date(Date.now() + 3600_000).toISOString() };
const crop = (id: string, over = {}) => ({ id, label: id.charAt(0).toUpperCase() + id.slice(1), enabled: true, supported: true, stages: ["vegetative", "fruiting"], leafCheck: true, ...over });
const CROPS = [crop("tomato"), crop("pepper", { stages: ["vegetative"], leafCheck: false }), crop("garlic", { supported: false, stages: [], leafCheck: false })];
const season = (id: string, name = "tomato", plot = "plot-1") => ({ cropSessionId: id, farm: "farm-a", plot, crop: name, status: "ACTIVE", startedAt: 1 });
const CHECKS = [
  { field: "ph", status: "needs_adjustment", value: 6.504, unit: "pH", low: 5.5, high: 6.5, direction: "above", critical: false, reason: null },
  { field: "ec", status: "suitable_per_available", value: 0, unit: "mS/cm", low: null, high: 2.5, direction: null, critical: false, reason: null },
  { field: "air_humidity", status: "insufficient_data", value: null, unit: null, low: null, high: null, direction: null, critical: false, reason: "stage_period_requirement_missing" }];
const planted = (over = {}) => ({ environment: "greenhouse", scenario: "plant_selected_crop", decision: "partial_assessment", provenance: "", skipped: [],
  recommendations: [{ crop: "tomato", name: "Tomato", rank: 1, score: 61, status: "needs_adjustment", reasons: ["2/3 applicable criteria evaluated; 1 missing."],
    checks: CHECKS, coverage: { evaluated: 2, applicable: 3 }, profileStatus: "research_supported_unverified" }],
  ranked: 1, excluded: [{ crop: "garlic", name: "Garlic", reason: "unsupported_environment" }],
  nutrition: { status: "assessment_unavailable_ineligible", supplied: ["nitrogen"], eligible: [], missing: ["phosphorus", "potassium"],
    ineligible: [{ nutrient: "nitrogen", reason: "device_reported_unverified" }], note: null },
  texture: { status: "recognized", label: "clay", measured: null, applies: "applicable", drainage: "very_slow", waterRetention: "very_high" },
  versions: { workflow: "unified_v1", planting: "1.0" }, refusals: [], climate: null, scope: null, rulePlan: [], rules: [], models: [],
  missing: { groups: [], blocked: [] }, limits: [], irrigation: null, ventilation: null, safety: null, ...over });
const monitored = (over = {}) => planted({ scenario: "monitor_existing_crop", decision: "monitoring_partial_without_image", recommendations: [], excluded: [],
  ranked: null, nutrition: null, texture: null, missing: { groups: [], blocked: [{ source: "disease_model", status: "awaiting_leaf_image", note: null }] }, ...over });

let bodies: Record<string, unknown>[], seasons: unknown[], answer: unknown, points: unknown[], waiting: (() => void)[], hold: boolean, seasonStatus: number;
beforeEach(() => {
  window.localStorage.clear(); window.sessionStorage.clear();
  vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);
  bodies = []; seasons = [season("s1")]; answer = planted(); points = []; waiting = []; hold = false; seasonStatus = 200;
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
    if (url.includes("/crop-sessions")) return json({ cropSessions: seasons }, seasonStatus);
    if (url.includes("/session")) return json(SESSION);
    if (url.includes("/farms")) return json({ count: 1, farms: [{ farm: "farm-a", label: "North field", timezone: "Africa/Cairo", described: true, revision: 1, role: "OWNER", characteristics: {}, plots: PLOTS }] });
    if (url.includes("/crops")) return json({ crops: CROPS });
    if (url.includes("/crop-profile")) return json({ crop: "tomato", environment: "greenhouse", media: ["mineral_soil"], stages: ["vegetative"], moisture: {} });
    if (url.includes("/irrigation/simulation-profiles") || url.includes("/irrigation/profiles")) return json({ profiles: [{ media: "mineral_soil", method: "capacitive_calibrated", unit: "%VWC" }] });
    if (url.includes("/observations")) return json({ state: points.length ? "RECORDED" : "EMPTY", points, count: points.length, freshness: { state: "LATE", ageSeconds: 900 } });
    if (url.includes("/journeys")) {
      bodies.push(JSON.parse(String(init?.body)));
      const mine = answer;
      if (hold) await new Promise<void>((resolve) => waiting.push(resolve));
      return json(mine);
    }
    return json({});
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
function open(plot: string) {
  window.localStorage.setItem("agrisense.notebook.scope", JSON.stringify({ farm: "farm-a", plot }));
  render(<PreferencesProvider><I18nProvider><SessionProvider><JourneysPage /></SessionProvider></I18nProvider></PreferencesProvider>);
}
const button = (name: RegExp | string) => screen.getByRole("button", { name });
const type = (label: string | RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const go = () => fireEvent.click(button(/^Continue$/));
const start = async (name: RegExp) => { fireEvent.click(await screen.findByRole("button", { name })); };
const PLANT = /Check one crop before planting/, FIND = /Find crops for my soil/, MONITOR = /Check a crop already growing/;

describe("the steps of the crop guide (UX-R4)", () => {
  it("shows everything that will be sent before it is sent, and lets each part be changed", async () => {
    open("plot-1");
    await start(PLANT);
    type("Choose a crop", "tomato"); type("Soil pH", "6,504"); type(/How was it measured\? \(Soil pH\)/, "soil_water_1:2");
    go(); go();
    // 6,504 could be six and a half or six thousand: the reader is asked, not corrected.
    expect(await screen.findByText(/could mean two numbers/)).toBeTruthy();
    type("Soil pH", "6.504"); type("Salt level (EC)", "0");
    go(); go();
    const list = await screen.findByRole("region", { name: "Check what you entered" });
    expect(list.textContent).toMatch(/Tomato/); expect(list.textContent).toMatch(/6\.504/);
    expect(list.textContent).toMatch(/1 part soil, 2 parts water/);
    // Nought is an answer; what was left out is named as left out.
    expect(list.textContent).toMatch(/0 µS\/cm/);
    expect(list.textContent).toMatch(/Left out:.*soil temperature/i);
    expect(bodies).toHaveLength(0);
    fireEvent.click(within(list).getAllByRole("button", { name: /^Change/ })[0]!);
    expect((screen.getByLabelText("Soil pH") as HTMLInputElement).value).toBe("6.504");
    go(); go();
    fireEvent.click(button(/^Check this crop$/));
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]).toMatchObject({ crop: "tomato", soil: { measurements: { ph: 6.504, ec: 0 }, source: "grower_entry" } });
    // The plot's record holds a nought the farm's contract refuses; it is left out, not sent.
    expect(bodies[0]!.greenhouse_capability).toEqual({ ventilation_type: "ridge" });
  });

  it("offers only crops the farm can check here, and names the others", async () => {
    open("plot-1");
    await start(PLANT);
    const names = within(screen.getByLabelText("Choose a crop")).getAllByRole("option").map((entry) => entry.textContent);
    expect(names).toContain("Tomato"); expect(names).not.toContain("Garlic");
    expect(screen.getByText(/cannot check these in a greenhouse yet/).textContent).toMatch(/Garlic/);
  });

  it("drops a growth stage the chosen crop has no range for", async () => {
    open("plot-1");
    await start(PLANT);
    type("Choose a crop", "tomato"); type("Soil pH", "6"); go();
    type("Stage these air readings are for", "fruiting");
    fireEvent.click(button(/^Back/));
    type("Choose a crop", "pepper"); go();
    const stage = screen.getByLabelText("Stage these air readings are for") as HTMLSelectElement;
    expect(stage.value).toBe("");
    expect([...stage.options].map((entry) => entry.value)).toEqual(["", "vegetative"]);
  });

  it("does not carry a stage or a crop from one kind of question into another", async () => {
    open("plot-1");
    await start(PLANT);
    type("Choose a crop", "pepper"); type("Soil pH", "6"); go(); type("Stage these air readings are for", "vegetative");
    fireEvent.click(button(/^Back/)); fireEvent.click(button(/^Back/));
    await start(MONITOR);
    // The crop is the one the farm has in season, not the one looked at before.
    expect(screen.getByText(/Tomato is growing here/)).toBeTruthy();
    expect((screen.getByLabelText("Growth stage") as HTMLSelectElement).value).toBe("");
    type("Growth stage", "vegetative"); go(); go();
    fireEvent.click(button(/^Check my crop$/));
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]).toMatchObject({ crop: "tomato", scenario: "monitor_existing_crop" });
    for (const key of ["soil", "month", "weather", "greenhouse_observations", "irrigation", "watering", "run_climate_cycle"]) expect(bodies[0]).not.toHaveProperty(key);
  });

  it("does not ask what kind of place it is when the record says so, and changes place by name", async () => {
    open("plot-1");
    expect(await screen.findByText(/House 1 is recorded as: Greenhouse/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Open field", pressed: false })).toBeNull();
    fireEvent.click(button("Change place"));
    fireEvent.click(await screen.findByRole("button", { name: /Open block/ }));
    expect(await screen.findByText(/Open block is recorded as: Open field/)).toBeTruthy();
  });
});

describe("one name is not the only match (UX-R4)", () => {
  it("lists the other crops compared and says that equal scores have no order", async () => {
    answer = planted({ scenario: "recommend_crop", ranked: 3, recommendations: [{ crop: "cucumber", name: "Cucumber", rank: 1, score: 85.3, status: "partial_assessment", reasons: [] }],
      others: [{ crop: "eggplant", name: "Eggplant", score: 85.3, status: "partial_assessment" }, { crop: "lettuce", name: "Lettuce", score: 70, status: "partial_assessment" }] });
    open("plot-1");
    await start(FIND); type("Soil pH", "6.5"); go(); go(); fireEvent.click(button(/^Find crops$/));
    expect(await screen.findByText(/lists 1 of the 3 crops it compared/)).toBeTruthy();
    const others = screen.getByText("Other crops it compared").closest("details")!;
    expect(others.textContent).toMatch(/Eggplant.*85\.3 out of 100/); expect(others.textContent).toMatch(/Lettuce.*70 out of 100/);
    expect(screen.getByText(/scored the same/)).toBeTruthy();
  });
});

describe("example and sensor values (UX-R4)", () => {
  it("fills only what is empty, and stops calling a value an example once it is replaced", async () => {
    open("plot-2");
    await start(FIND);
    type("Soil pH", "5.9");
    fireEvent.click(button(/Fill in example readings/));
    expect((screen.getByLabelText("Soil pH") as HTMLInputElement).value).toBe("5.9");
    // How the reader's own pH was measured is not known, and an example does not answer it.
    expect((screen.getByLabelText(/How was it measured\? \(Soil pH\)/) as HTMLSelectElement).value).toBe("");
    expect(screen.getAllByText("Example, not from your soil").length).toBeGreaterThan(2);
    type("Salt level (EC)", "900");
    expect((screen.getByLabelText(/How was it measured\? \(Salt level/) as HTMLSelectElement).value).toBe("");
    go(); go();
    const list = await screen.findByRole("region", { name: "Check what you entered" });
    const row = (name: string) => within(list).getByText(name).closest("div")!.textContent;
    expect(row("Salt level (EC)")).not.toMatch(/Example/);
    expect(row("Soil moisture")).toMatch(/Example/);
    fireEvent.click(button(/^Find crops$/));
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]!.soil).toMatchObject({ source: "example_not_measured" });
    expect(await screen.findByText(/started from example readings/)).toBeTruthy();
    const kept = readJourneysFor({ actorId: "usr-1", farm: "farm-a", plot: "plot-2" })[0]!;
    expect(kept.binding.example).toBe(true);
    expect(kept.binding.asked?.sources?.ph).toBeUndefined();
    expect(kept.binding.asked?.sources?.soil_moisture).toEqual({ kind: "example" });
  });

  it("uses the last sensor reading exactly, with its time, age and origin", async () => {
    points = [{ observationId: "o1", observedAtUtc: "2026-12-23T10:00:00Z", receivedAtUtc: null, sequence: 1, origin: "synthetic_demo", values: { Tair: 24.0449, Rhair: 65 }, units: {}, provenance: {} }];
    open("plot-1");
    await start(FIND);
    type("Soil pH", "6"); go();
    fireEvent.click(button("Use the last sensor reading"));
    await waitFor(() => expect((screen.getByLabelText("Air temperature inside") as HTMLInputElement).value).toBe("24.0449"));
    expect(screen.getAllByText(/example data/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Late/).length).toBeGreaterThan(0);
    type("Stage these air readings are for", "vegetative"); type("Time of day", "day"); type("Air humidity inside", "70");
    go(); fireEvent.click(button(/^Find crops$/));
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]!.greenhouse_observations).toMatchObject({ air_temperature: { value: 24.0449, timestamp: "2026-12-23T10:00:00Z" }, air_humidity: 70 });
    expect(bodies[0]).not.toHaveProperty("crop");
  });
});

describe("a crop already growing (UX-R4)", () => {
  it("says in plain words that no crop is recorded, and starts nothing", async () => {
    seasons = []; open("plot-1");
    await start(MONITOR);
    expect(screen.getByText(/No crop is recorded as growing here/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^Continue$/ })).toBeNull();
    expect(button(/Open Farm setup/)).toBeTruthy();
    expect(vi.mocked(fetch).mock.calls.filter(([, init]) => init?.method && init.method !== "GET")).toHaveLength(0);
  });
  it("does not call an unread season an empty one", async () => {
    seasonStatus = 503; open("plot-1");
    await start(MONITOR);
    expect(screen.queryByText(/No crop is recorded/)).toBeNull();
    expect(screen.getByText(/could not be read/)).toBeTruthy();
    seasonStatus = 200;
    fireEvent.click(button(/Try again/i));
    expect(await screen.findByText(/Tomato is growing here/)).toBeTruthy();
  });
  it("lets the reader name the crop when several are in season, and picks none itself", async () => {
    seasons = [season("s1"), season("s2", "pepper")]; open("plot-1");
    await start(MONITOR);
    const select = screen.getByLabelText("Choose a crop") as HTMLSelectElement;
    expect(select.value).toBe("");
    expect([...select.options].map((entry) => entry.value)).toEqual(["", "pepper", "tomato"]);
  });
  it("explains an unsupported crop instead of asking about another", async () => {
    seasons = [season("s1", "garlic")]; open("plot-1");
    await start(MONITOR);
    expect(screen.getByText(/cannot check Garlic in a greenhouse yet/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^Continue$/ })).toBeNull();
  });
  it("asks nothing when the recorded crop changed after the page was opened", async () => {
    open("plot-1");
    await start(MONITOR);
    type("Growth stage", "vegetative"); go(); go();
    seasons = [season("s9", "pepper")];
    fireEvent.click(button(/^Check my crop$/));
    expect(await screen.findByText(/recorded crop here has changed/)).toBeTruthy();
    expect(screen.getByText(/Pepper is growing here/)).toBeTruthy();
    expect(bodies).toHaveLength(0);
  });
  it("sends an optional watering question, shows the answer, and starts nothing", async () => {
    answer = monitored({ irrigation: { evaluated: true, independentOfClimateModel: true, status: "irrigate_recommended", decision: "irrigate_recommended",
      reasons: ["Moisture 29.96% VWC is below start threshold 30.0%. Recommended dose is 150.0 ml (estimated 85.7 s), subject to independent controller safety checks."],
      missing: [], reason: null, pumpCommandSent: false, pumpOn: false, automaticActuation: false, requiresInterlocks: true, simulated: true, mode: null,
      simulationNote: null, simulationSource: null, doseMl: 150, runS: 85.7, waitS: 300, moisturePct: 30, thresholdStatus: "provisional_simulation",
      thresholds: { start: 30, target: 40, stop: 50 }, profile: null, approval: null, stageValidation: null, waterSourceStatus: "available" } });
    open("plot-1");
    await start(MONITOR);
    type("Growth stage", "vegetative"); go();
    fireEvent.click(screen.getByLabelText(/Also ask about watering/));
    go();
    expect(screen.getAllByText("Enter a number.").length + screen.getAllByText(/Choose/).length).toBeGreaterThan(1);
    await waitFor(() => expect(within(screen.getByLabelText("What the roots grow in")).getAllByRole("option")).toHaveLength(2));
    type("What the roots grow in", "mineral_soil"); type(/Soil moisture now/, "٢٩٫٩٦"); type(/Water left in the tank/, "80"); type(/Water you want to give/, "150");
    go(); fireEvent.click(button(/^Check my crop$/));
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]!.watering).toMatchObject({ moisturePct: 29.96, moistureMethod: "capacitive_calibrated", tankLevelPct: 80, doseMl: 150 });
    const watering = (await screen.findByRole("heading", { name: "Watering" })).closest("section")!;
    expect(watering.textContent).toMatch(/29\.96%/); expect(watering.textContent).toMatch(/30%/);
    expect(watering.textContent).toMatch(/Nothing was watered/);
    // The farm's rounded copy of the same reading must not stand beside its limit as if equal.
    expect(document.body.textContent).not.toMatch(/30 %VWC/);
    expect(vi.mocked(fetch).mock.calls.filter(([url, init]) => init?.method === "POST" && !/journeys/.test(String(url)))).toHaveLength(0);
  });
  it("does not send a grower to a leaf check the farm does not have", async () => {
    seasons = [season("s1", "pepper")]; answer = monitored(); open("plot-1");
    await start(MONITOR);
    type("Growth stage", "vegetative"); go(); go();
    fireEvent.click(button(/^Check my crop$/));
    expect(await screen.findByText(/no leaf photo check for Pepper/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Take a leaf photo/ })).toBeNull();
  });
});

describe("an answer that can be followed (UX-R4)", () => {
  const ask = async () => {
    open("plot-1");
    await start(PLANT);
    type("Choose a crop", "tomato"); type("Soil pH", "6.504"); type("Salt level (EC)", "0"); go(); go();
    fireEvent.click(button(/^Check this crop$/));
  };
  it("shows each check with the reader's number, its range and why one was not made", async () => {
    await ask();
    const table = await screen.findByRole("table", { name: /Check by check/ });
    const rows = within(table).getAllByRole("row").map((entry) => entry.textContent);
    expect(rows.some((entry) => /soil pH.*6\.504.*5\.5–6\.5.*too high/i.test(entry ?? ""))).toBe(true);
    expect(rows.some((entry) => /EC.*0 µS\/cm.*2,500 µS\/cm.*In range/.test(entry ?? ""))).toBe(true);
    expect(rows.some((entry) => /air humidity.*—.*stage and the time of day/i.test(entry ?? ""))).toBe(true);
    expect(screen.getByText(/Nitrogen.*noted but not judged/i)).toBeTruthy();
    expect(screen.getByText(/drains very slowly/)).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/probability|fertili[sz]er dose/i);
  });
  it("sends one question however often the button is pressed, and drops an answer to an older one", async () => {
    open("plot-1");
    await start(PLANT);
    type("Choose a crop", "tomato"); type("Soil pH", "6"); go(); go();
    hold = true;
    const send = button(/^Check this crop$/);
    act(() => { send.click(); send.click(); send.click(); });
    await waitFor(() => expect(waiting).toHaveLength(1));
    fireEvent.click(button(/^Back/));
    fireEvent.click(button(/^Back/));
    type("Soil pH", "5.8");
    await act(async () => { waiting[0]!(); await Promise.resolve(); });
    expect(screen.queryByRole("table", { name: /Check by check/ })).toBeNull();
    expect(bodies).toHaveLength(1);
    expect(readJourneysFor({ actorId: "usr-1", farm: "farm-a", plot: "plot-1" })).toEqual([]);
  });
});

describe("answers kept for the report (UX-R4)", () => {
  it("keeps each place's own answers, newest first, with the question, source and time", async () => {
    open("plot-1");
    await start(PLANT);
    type("Choose a crop", "tomato"); type("Soil pH", "6"); go(); go();
    fireEvent.click(button(/^Check this crop$/));
    await screen.findByRole("table", { name: /Check by check/ });
    fireEvent.click(button("Ask something else"));
    answer = monitored();
    await start(MONITOR);
    type("Growth stage", "vegetative"); go(); go();
    fireEvent.click(button(/^Check my crop$/));
    await screen.findByRole("heading", { name: /leaf photo/ });
    const kept = readJourneysFor({ actorId: "usr-1", farm: "farm-a", plot: "plot-1" });
    expect(kept.map((entry) => entry.binding.scenario)).toEqual(["monitor_existing_crop", "plant_selected_crop"]);
    expect(kept[1]!.binding.asked).toMatchObject({ crop: "tomato", numbers: { ph: 6 } });
    expect(readJourneysFor({ actorId: "usr-2", farm: "farm-a", plot: "plot-1" })).toEqual([]);
    expect(readJourneysFor({ actorId: "usr-1", farm: "farm-a", plot: "plot-2" })).toEqual([]);
  });
});
