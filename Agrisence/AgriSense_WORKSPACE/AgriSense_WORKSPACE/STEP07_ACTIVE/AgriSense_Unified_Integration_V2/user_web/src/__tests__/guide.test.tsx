import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider, useSession } from "../state/Session";
import { JourneysPage } from "../pages/Journeys";
import { farmSays } from "../i18n/farmWords";
import { readNumber } from "../i18n/number";
import { translate } from "../i18n/catalogue";
import type { MessageKey } from "../i18n/catalogue";
import { readLastJourney } from "../state/lastJourney";

/**
 * UX-R1 — the crop guide asks two plain questions, and they must still name the farm's six
 * canonical journeys exactly. An answer belongs to one account, plot and set of inputs.
 */
const SESSION = {
  actor: { id: "usr-1", role: "OWNER" }, scope: { farm: "farm-a", plot: "plot-1", global: false },
  memberships: [{ farm: "farm-a", plot: "plot-1" }, { farm: "farm-a", plot: "plot-2" }],
  expiresAtUtc: new Date(Date.now() + 3600_000).toISOString()
};
const FARMS = { count: 1, farms: [{ farm: "farm-a", label: "North field", timezone: "Africa/Cairo", described: true,
  revision: 1, role: "OWNER", characteristics: {}, plots: [
    { plot: "plot-1", label: "House 1", environment: "greenhouse", revision: 1, characteristics: { ventilation_type: "ridge" } },
    { plot: "plot-2", label: "Open block", environment: "open_field", revision: 1, characteristics: {} }] }] };
const CROPS = { count: 2, crops: [{ id: "tomato", label: "Tomato", enabled: true }, { id: "wheat", label: "Wheat", enabled: false }] };
const RECOMMENDED = {
  environment: "open_field", scenario: "recommend_crop", decision: "evaluated", provenance: "", skipped: ["rule4_irrigation"],
  recommendations: [{ crop: "cucumber", name: "Cucumber", rank: 1, score: 100, status: "suitable_per_available",
    reasons: ["All applicable criteria are within target ranges (advisory, not a planting permit)."] }],
  refusals: [], climate: null, scope: null, rulePlan: [], rules: [], models: [], missing: { groups: [], blocked: [] },
  limits: [], irrigation: null, ventilation: null, safety: null
};

let bodies: Record<string, unknown>[] = [];
let hold: (() => void)[] = [];
let holding = false;
let scoped = "plot-1";
let refusing: string | null = null;
function stub() {
  bodies = []; hold = []; holding = false; refusing = null;
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    let body: unknown = {};
    // UX-R4: a check of a growing crop asks about the crop the farm has in season.
    if (url.includes("/crop-sessions")) body = { cropSessions: [{ cropSessionId: "s1", farm: "farm-a", plot: scoped, crop: "tomato", status: "ACTIVE", startedAt: 1 }] };
    else if (url.includes("/session")) body = SESSION;
    else if (url.includes("/farms")) body = FARMS;
    else if (url.includes("/crops")) body = CROPS;
    else if (url.includes("/journeys")) {
      bodies.push(JSON.parse(String(init?.body)));
      if (holding) await new Promise<void>((resolve) => hold.push(resolve));
      if (refusing) return new Response(JSON.stringify({ detail: refusing }), { status: 422, headers: { "Content-Type": "application/json" } });
      body = RECOMMENDED;
    }
    return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
}
function Move() {
  const { selectScope } = useSession();
  return <button type="button" onClick={() => selectScope({ farm: "farm-a", plot: "plot-1" })}>move</button>;
}
function open(plot: string) {
  scoped = plot;
  window.localStorage.setItem("agrisense.notebook.scope", JSON.stringify({ farm: "farm-a", plot }));
  render(<PreferencesProvider><I18nProvider><SessionProvider><JourneysPage /><Move /></SessionProvider></I18nProvider></PreferencesProvider>);
}
beforeEach(() => { window.localStorage.clear(); window.sessionStorage.clear(); vi.spyOn(window, "scrollTo").mockImplementation(() => undefined); stub(); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const GOALS = { recommend_crop: /Find crops for my soil/, plant_selected_crop: /Check one crop before planting/,
                monitor_existing_crop: /Check a crop already growing/ } as const;
const ASK = { recommend_crop: /^Find crops$/, plant_selected_crop: /^Check this crop$/, monitor_existing_crop: /^Check my crop$/ } as const;

/** UX-R4: the readings, then the air and season, then a review. The last button is the only one that asks. */
const next = () => fireEvent.click(screen.getByRole("button", { name: /^Continue$/ }));
const askNow = (goal: keyof typeof ASK) => { next(); next(); fireEvent.click(screen.getByRole("button", { name: ASK[goal] })); };

describe("the crop guide (UX-R1)", () => {
  for (const [plot, environment] of [["plot-2", "open_field"], ["plot-1", "greenhouse"]] as const) {
    for (const goal of Object.keys(GOALS) as (keyof typeof GOALS)[]) {
      it(`asks ${environment}:${goal} and nothing else`, async () => {
        open(plot);
        fireEvent.click(await screen.findByRole("button", { name: GOALS[goal] }));
        if (goal === "monitor_existing_crop") expect(await screen.findByText(/Tomato is growing here/)).toBeTruthy();
        if (goal === "plant_selected_crop") {
          fireEvent.change(screen.getByLabelText("Choose a crop"), { target: { value: "tomato" } });
          // A crop the farm has archived is not offered as if it could be grown.
          expect(screen.queryByRole("option", { name: /Wheat/ })).toBeNull();
        }
        if (goal === "monitor_existing_crop") {
          fireEvent.change(screen.getByLabelText("Growth stage"), { target: { value: "fruiting" } });
          expect(screen.queryByLabelText("Soil pH")).toBeNull();
        } else {
          fireEvent.change(screen.getByLabelText("Soil pH"), { target: { value: "٦٫٥" } });
        }
        askNow(goal);
        await waitFor(() => expect(bodies).toHaveLength(1));
        const body = bodies[0]!;
        expect(body).toMatchObject({ environment, scenario: goal, farm: "farm-a", plot });
        if (goal === "recommend_crop") expect(body).not.toHaveProperty("crop");
        else expect(body.crop).toBe("tomato");
        if (goal !== "monitor_existing_crop") {
          expect((body.soil as { measurements: unknown }).measurements).toEqual({ ph: 6.5 });
        } else expect(body).not.toHaveProperty("soil");
        expect("greenhouse_capability" in body).toBe(environment === "greenhouse");
        expect(body).not.toHaveProperty("run_climate_cycle");
        expect(body).not.toHaveProperty("month");
      });
    }
  }

  it("explains a bad number beside the field and asks the farm nothing", async () => {
    open("plot-2");
    fireEvent.click(await screen.findByRole("button", { name: GOALS.recommend_crop }));
    next();
    expect(await screen.findByText("Enter at least one soil reading.")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Soil pH"), { target: { value: "14" } });
    next();
    expect(await screen.findByText("Enter a number from 3 to 9.")).toBeTruthy();
    // The typed value is left as typed: nothing is clamped behind the reader's back.
    expect((screen.getByLabelText("Soil pH") as HTMLInputElement).value).toBe("14");
    expect(bodies).toHaveLength(0);
  });

  it("says beside the crop that the farm cannot check it here, not in the service's words", async () => {
    refusing = "Crop 'tomato' is not enabled for greenhouse";
    open("plot-1");
    fireEvent.click(await screen.findByRole("button", { name: GOALS.plant_selected_crop }));
    fireEvent.change(screen.getByLabelText("Choose a crop"), { target: { value: "tomato" } });
    fireEvent.click(screen.getByRole("button", { name: /Fill in example readings/ }));
    askNow("plant_selected_crop");
    expect(await screen.findByText("The farm cannot check Tomato in a greenhouse yet. Choose another crop.")).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/not enabled|declaration|'tomato'/);
    fireEvent.change(screen.getByLabelText("Choose a crop"), { target: { value: "" } });
    expect(screen.queryByText(/cannot check Tomato/)).toBeNull();
  });

  it("removes the answer when an input changes, and keeps the other inputs", async () => {
    open("plot-2");
    fireEvent.click(await screen.findByRole("button", { name: GOALS.recommend_crop }));
    fireEvent.click(screen.getByRole("button", { name: "Fill in example readings" }));
    expect(bodies).toHaveLength(0);
    askNow("recommend_crop");
    expect(await screen.findByRole("heading", { name: "These crops suit the readings you gave" })).toBeTruthy();
    expect(screen.getByText(/started from example readings/)).toBeTruthy();
    expect(readLastJourney()?.binding).toMatchObject({ farm: "farm-a", plot: "plot-2", actorId: "usr-1", example: true });

    // One crop from the list becomes the next question, with the same soil and no old answer.
    fireEvent.click(screen.getAllByRole("button", { name: "Check Cucumber" })[0]!);
    expect(screen.queryByText("These crops suit the readings you gave")).toBeNull();
    expect((screen.getByLabelText("Soil pH") as HTMLInputElement).value).toBe("6.5");
    askNow("plant_selected_crop");
    await waitFor(() => expect(bodies).toHaveLength(2));
    expect(bodies[1]).toMatchObject({ scenario: "plant_selected_crop", crop: "cucumber",
      measurement_methods: { ph: "soil_water_1:2", ec: "saturated_paste", soil_moisture: "capacitance_calibrated", soil_temperature: "thermistor" } });
  });

  it("drops a reply that arrives after the reader moved to another plot", async () => {
    open("plot-2");
    fireEvent.click(await screen.findByRole("button", { name: GOALS.recommend_crop }));
    fireEvent.change(screen.getByLabelText("Soil pH"), { target: { value: "6.5" } });
    holding = true;
    askNow("recommend_crop");
    await waitFor(() => expect(hold).toHaveLength(1));
    fireEvent.click(screen.getByRole("button", { name: "move" }));
    await screen.findByText(/House 1 is recorded as: Greenhouse/);
    await act(async () => { hold[0]!(); await Promise.resolve(); });
    expect(screen.queryByText("These crops suit the readings you gave")).toBeNull();
    expect(readLastJourney()).toBeNull();
  });
});

describe("the farm's sentences in plain words", () => {
  const say = (locale: "en" | "ar") => (key: MessageKey, vars?: Record<string, string | number>) => translate(locale, key, vars);

  it("restates known sentences and quotes unknown ones", () => {
    expect(farmSays(say("en"), "en", "ph outside target: below (4.2 pH, target [6.0, 6.5])"))
      .toEqual({ text: "Soil pH is too low: 4.2. The range is 6–6.5.", own: false });
    // Typed in µS/cm, judged in mS/cm: one number and one unit on the screen.
    expect(farmSays(say("en"), "en", "ec outside target: above (9.0 mS/cm, target 2.5)").text)
      .toBe("Salt level (EC) is too high: 9,000 µS/cm. The limit is 2,500 µS/cm.");
    expect(farmSays(say("en"), "en", "Season is within the declared preferred months for this perennial crop ([3, 4, 10, 11, 12]).").text)
      .toBe("Your month is in its planting season (March–April, October–December).");
    expect(farmSays(say("ar"), "ar", "7/8 applicable criteria evaluated; 1 criterion/criteria missing.").text).toContain("٧");
    expect(farmSays(say("en"), "en", "A sentence nobody has seen.")).toEqual({ text: "A sentence nobody has seen.", own: true });
  });

  it("reads numbers as growers type them, and never turns a mistake into zero", () => {
    expect(readNumber("٦٫٥")).toBe(6.5);
    expect(readNumber(" 6,5 ")).toBe(6.5);
    expect(readNumber("")).toBeNull();
    expect(readNumber("abc")).toBeNaN();
    expect(readNumber("1.2.3")).toBeNaN();
  });
});
