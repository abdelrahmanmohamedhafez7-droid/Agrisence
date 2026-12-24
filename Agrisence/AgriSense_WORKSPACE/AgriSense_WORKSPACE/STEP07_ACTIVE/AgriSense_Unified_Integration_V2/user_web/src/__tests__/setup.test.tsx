import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { App } from "../App";
import { bindActor } from "../api/client";
import { SessionProvider, useSession } from "../state/Session";
import { SetupPage } from "../pages/Setup";
import { SimulationPage } from "../pages/Simulation";
import { PracticeReturn, ScopeSelector } from "../components/Shell";
import { SETUP_KEY } from "../state/setupDraft";

/**
 * UX-R2-B — the guided first farm.
 *
 * The stub is a small farm record that keeps what is written, so each test follows the same
 * path as a grower: what was saved is read back, never remembered by the page.
 */
type Plot = { plot: string; label: string | null; environment: string; revision: number; characteristics: Record<string, unknown> };
type Farm = { farm: string; label: string | null; timezone: string | null; role: string | null; described: boolean; revision: number; plots: Plot[] };
type World = {
  farms: Farm[]; global: boolean; role: string; permissions: string[]; memberships: { farm: string; plot: string | null; role: string }[];
  team: { userId: string; farm: string; plot: string | null }[]; sessions: Record<string, unknown>[];
  /** The next write is kept by the farm, and its reply never arrives. */
  loseReply: boolean; conflict: boolean;
  writes: { method: string; path: string; body: Record<string, unknown> }[];
};
const ALL = ["membership:manage", "identity:enroll", "identity:read", "crops:write", "farms:read"];
let world: World;
/** Whose session the browser holds now; another tab can change it. */
let cookie = "usr-1";

const farm = (id: string, label: string, plots: Plot[] = []): Farm =>
  ({ farm: id, label, timezone: "Africa/Cairo", role: "OWNER", described: true, revision: 1, plots });
const plot = (id: string, label: string, environment = "open_field"): Plot =>
  ({ plot: id, label, environment, revision: 1, characteristics: {} });

function serve() {
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input);
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) as Record<string, unknown> : {};
    const reply = (value: unknown, status = 200) =>
      new Response(JSON.stringify(value), { status, headers: { "Content-Type": "application/json" } });
    if (path.endsWith("/api/bff/session")) {
      const named = (init?.headers as Record<string, string>)["x-notebook-expected-actor"];
      if (method === "DELETE") return named === cookie ? new Response(null, { status: 204 }) : reply({ code: "ACTOR_CHANGED" }, 409);
      return reply({ actor: { id: cookie, role: world.role }, scope: { farm: null, plot: null, global: world.global },
                     memberships: world.memberships, expiresAtUtc: new Date(Date.now() + 3600_000).toISOString() });
    }
    if (path.includes("/api/bff/account")) {
      return reply({ actor: { id: "usr-1", roles: [world.role] }, memberships: world.memberships, global: world.global,
                     scopes: (world.global ? [{ farm: "*", plot: null }] : world.memberships).map((entry) =>
                       ({ farm: entry.farm, plot: entry.plot, role: world.role, permissions: world.permissions })) });
    }
    if (method !== "GET") world.writes.push({ method, path, body });
    const one = /\/api\/bff\/farms\/([^/]+)(?:\/plots\/([^/]+))?$/.exec(path);
    if (one && method !== "GET") {
      if (world.conflict) return reply({ detail: "revision conflict" }, 409);
      let record = world.farms.find((entry) => entry.farm === one[1]);
      if (one[2]) {
        const before = record!.plots.find((entry) => entry.plot === one[2]);
        const next = { ...plot(one[2], String(body.label), String(body.environment)), revision: (before?.revision ?? 0) + 1,
                       characteristics: (body.characteristics ?? {}) as Record<string, unknown> };
        record!.plots = [...record!.plots.filter((entry) => entry.plot !== one[2]), next];
      } else {
        if (!record) { record = farm(one[1]!, ""); record.revision = 0; world.farms.push(record); }
        record.label = String(body.label); record.timezone = String(body.timezoneName ?? body.timezone); record.revision += 1;
      }
      if (world.loseReply) { world.loseReply = false; return reply({ detail: "gateway" }, 502); }
      return reply(record);
    }
    if (path.includes("/api/bff/farms")) return reply({ count: world.farms.length, farms: structuredClone(world.farms) });
    if (path.includes("/api/bff/crops")) return reply({ crops: [{ id: "tomato", label: "Tomato", enabled: true }, { id: "wheat", label: "Wheat", enabled: true }] });
    if (path.includes("/api/bff/team") && method === "GET") return reply({ count: world.team.length, memberships: world.team.map((row) => ({ ...row, membershipId: "m", username: "a", role: "OPERATOR", grantedAt: 1, revokedAt: null })) });
    if (path.includes("/api/bff/memberships")) { world.team.push({ userId: "usr-1", farm: String(body.farm), plot: String(body.plot) }); return reply({ membershipId: "m" }); }
    if (path.includes("/api/bff/crop-sessions")) {
      if (method === "GET") return reply({ count: world.sessions.length, cropSessions: world.sessions });
      const started = { cropSessionId: "s-1", farm: body.farm, plot: body.plot, crop: body.crop, status: "ACTIVE", startedAt: 1766440000 };
      world.sessions.push(started);
      return reply(started);
    }
    return reply({});
  }));
}

/** The app shows a page only to a signed-in reader, and takes it away at sign-out. */
function Page() { return useSession().session ? <SetupPage /> : null; }
function Out() { const { signOut } = useSession(); return <button type="button" onClick={() => void signOut()}>out</button>; }
const open = () => render(
  <PreferencesProvider><I18nProvider><SessionProvider><ScopeSelector /><Page /><PracticeReturn /><Out /></SessionProvider></I18nProvider></PreferencesProvider>);
const field = (id: string) => document.querySelector<HTMLInputElement>(`#setup-${id}`)!;
const type = (id: string, value: string) => fireEvent.change(field(id), { target: { value } });
const send = () => fireEvent.submit(document.querySelector("form.guide")!);
const errors = () => [...document.querySelectorAll(".field-error, .field [role=alert]")].map((entry) => entry.textContent);
const kept = () => JSON.parse(window.localStorage.getItem("agrisense.notebook.scope") ?? "null") as { farm: string; plot: string | null } | null;

async function toPlot(name = "Palm Farm") {
  await waitFor(() => expect(field("label")).toBeTruthy());
  type("label", name); type("zone", "Africa/Cairo"); send();
  await screen.findByRole("button", { name: "Greenhouse" });
}

describe("setting up the first farm", () => {
  beforeEach(() => {
    cookie = "usr-1"; bindActor(null); window.history.replaceState(null, "", "/setup");
    window.localStorage.clear(); window.sessionStorage.clear();
    world = { farms: [], global: true, role: "OWNER", permissions: ALL, memberships: [{ farm: "*", plot: null, role: "OWNER" }],
              team: [], sessions: [], loseReply: false, conflict: false, writes: [] };
    serve();
  });
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

  it("goes from no farm to one named, selected plot without asking for a crop or a code", async () => {
    open();
    await toPlot();
    type("label", "North field"); fireEvent.click(screen.getByRole("button", { name: "Open field" })); send();
    fireEvent.click(await screen.findByRole("button", { name: /Continue without a crop/ }));
    expect(await screen.findByRole("heading", { name: /North field is ready/ })).toBeTruthy();
    expect(world.farms).toHaveLength(1);
    expect(world.farms[0]).toMatchObject({ farm: "palm-farm", label: "Palm Farm", timezone: "Africa/Cairo" });
    expect(world.farms[0]!.plots).toMatchObject([{ plot: "north-field", label: "North field", environment: "open_field" }]);
    expect(world.sessions).toEqual([]);
    expect(kept()).toMatchObject({ farm: "palm-farm", plot: "north-field" });
    // The header names the new plot at once, never by its code.
    await waitFor(() => expect(document.querySelector<HTMLSelectElement>("#scope-select")!.selectedOptions[0]!.textContent).toBe("North field · Palm Farm"));
  });

  it("asks the farm to create a new record only, never to overwrite one", async () => {
    open(); await toPlot();
    expect(world.writes[0]!.body.expectedRevision).toBe(0);
  });

  it("reads the farm back after a lost reply and does not create a second one", async () => {
    world.loseReply = true;
    open(); await toPlot();
    expect(world.writes).toHaveLength(1);
    expect(world.farms).toHaveLength(1);
  });

  it("continues after a reload with what was saved and what was typed", async () => {
    const first = open(); await toPlot(); type("label", "House"); first.unmount();
    open();
    await waitFor(() => expect(field("label")?.value).toBe("House"));
    expect(world.farms).toHaveLength(1);
    expect(world.writes).toHaveLength(1);
  });

  it("goes back to the farm, edits the same record, and keeps the unsaved plot", async () => {
    open(); await toPlot(); type("label", "House");
    fireEvent.click(screen.getByRole("button", { name: "Back" }));
    await waitFor(() => expect(field("label").value).toBe("Palm Farm"));
    type("label", "Palm Valley"); send();
    await waitFor(() => expect(field("label").value).toBe("House"));
    expect(world.farms).toHaveLength(1);
    expect(world.farms[0]).toMatchObject({ farm: "palm-farm", label: "Palm Valley" });
    expect(world.writes.at(-1)!.body.expectedRevision).toBe(1);
  });

  it("names every missing answer beside its field and sends nothing", async () => {
    open(); await waitFor(() => expect(field("label")).toBeTruthy());
    type("zone", ""); send();
    expect(errors()).toEqual(["Write a name.", "Choose where the farm is."]);
    expect(world.writes).toEqual([]);
  });

  it("refuses a second farm with the same name", async () => {
    world.farms = [farm("palm-farm", "Palm Farm", [plot("p1", "One")])];
    open(); fireEvent.click(await screen.findByRole("button", { name: "Add a farm" }));
    await waitFor(() => expect(field("label")).toBeTruthy());
    type("label", "  palm   FARM "); type("zone", "Africa/Cairo"); send();
    expect(errors()).toHaveLength(1);
    expect(world.writes).toEqual([]);
  });

  it("does not send a number it cannot read or that cannot be true", async () => {
    open(); await toPlot(); type("label", "House"); fireEvent.click(screen.getByRole("button", { name: "Greenhouse" }));
    type("window_area_sqm", "ten"); type("roof_coverage_percent", "140"); type("heat_load_kw", "-3"); send();
    expect(errors()).toHaveLength(3);
    expect(world.writes).toHaveLength(1);
    type("window_area_sqm", "١٢٫٥"); type("roof_coverage_percent", ""); type("heat_load_kw", ""); send();
    await waitFor(() => expect(world.writes).toHaveLength(2));
    expect(world.writes[1]!.body.characteristics).toEqual({ window_area_sqm: 12.5 });
  });

  it("keeps the text and says so when somebody else changed the farm", async () => {
    world.farms = [farm("palm-farm", "Palm Farm", [plot("p1", "One")])];
    open(); fireEvent.click((await screen.findAllByRole("button", { name: "Edit" }))[0]!);
    await waitFor(() => expect(field("label").value).toBe("Palm Farm"));
    world.conflict = true; type("label", "Mine"); send();
    expect((await screen.findByRole("alert")).textContent).toMatch(/changed/i);
    expect(field("label").value).toBe("Mine");
  });

  it("says that a crop also makes the main owner a member, then records both", async () => {
    open(); await toPlot(); type("label", "House"); fireEvent.click(screen.getByRole("button", { name: "Greenhouse" })); send();
    await waitFor(() => expect(field("crop")).toBeTruthy());
    type("crop", "tomato");
    await screen.findByText(/also adds your account/);
    send();
    await screen.findByRole("heading", { name: /House is ready/ });
    expect(world.team).toEqual([{ userId: "usr-1", farm: "palm-farm", plot: "house" }]);
    expect(world.sessions).toMatchObject([{ farm: "palm-farm", plot: "house", crop: "tomato" }]);
  });

  it("shows the next account nothing that the last one had typed (UX-R8)", async () => {
    render(<PreferencesProvider><I18nProvider><SessionProvider><App /></SessionProvider></I18nProvider></PreferencesProvider>);
    await waitFor(() => expect(field("label")).toBeTruthy());
    type("label", "Amal's own words");
    cookie = "usr-2"; document.dispatchEvent(new Event("visibilitychange"));
    await waitFor(() => expect(field("label")?.value).toBe(""));
    expect(window.sessionStorage.getItem(SETUP_KEY) ?? "").not.toMatch(/Amal/);
    expect(world.writes).toEqual([]);
  });

  it("leads a refused sign-out to the account that is signed in, not to an address that asks to sign in (UX-R8)", async () => {
    render(<PreferencesProvider><I18nProvider><SessionProvider><App /></SessionProvider></I18nProvider></PreferencesProvider>);
    await waitFor(() => expect(field("label")).toBeTruthy());
    cookie = "usr-2";
    fireEvent.click(screen.getAllByRole("button", { name: "Sign out" })[0]!);
    await waitFor(() => expect(window.location.pathname).toBe("/overview"));
    expect(document.querySelector("#login-username, [data-intent]")).toBeNull();
    expect(screen.getAllByRole("button", { name: "Sign out" }).length).toBeGreaterThan(0);
  });

  it("does not record the crop in the name of an account found between the two steps (UX-R8)", async () => {
    open(); await toPlot(); type("label", "House"); fireEvent.click(screen.getByRole("button", { name: "Greenhouse" })); send();
    await waitFor(() => expect(field("crop")).toBeTruthy());
    type("crop", "tomato");
    await screen.findByText(/also adds your account/);
    const answer = vi.mocked(fetch).getMockImplementation()!;
    // The other tab signs in just after the first step was carried out.
    vi.mocked(fetch).mockImplementation(async (input, init) => { const got = await answer(input, init); if (String(input).includes("/memberships")) cookie = "usr-2"; return got; });
    const before = world.writes.length;
    send();
    await waitFor(() => expect(vi.mocked(fetch).mock.calls.filter(([input]) => String(input).endsWith("/api/bff/session")).length).toBeGreaterThan(1));
    await new Promise((done) => setTimeout(done, 60));
    expect(world.writes.slice(before).map((write) => write.path.replace(/.*bff/, ""))).toEqual(["/memberships"]);
    expect(world.sessions).toEqual([]);
  });

  it("offers a viewer nothing that the farm would refuse", async () => {
    Object.assign(world, { global: false, role: "VIEWER", permissions: ["farms:read"], memberships: [{ farm: "palm-farm", plot: null, role: "VIEWER" }],
                           farms: [{ ...farm("palm-farm", "Palm Farm", [plot("p1", "One")]), role: "VIEWER" }] });
    open(); await screen.findByRole("heading", { name: "One" });
    for (const name of [/Add a farm/, /Add a plot/, /^Edit/, /End season/, /Add the crop/]) expect(screen.queryByRole("button", { name })).toBeNull();
  });

  it("tells an account with no farm to ask, and offers no form", async () => {
    Object.assign(world, { global: false, role: "VIEWER", permissions: [], memberships: [] });
    open(); await screen.findByRole("heading", { level: 1 });
    await waitFor(() => expect(document.querySelector(".first")).toBeTruthy());
    expect(within(document.querySelector<HTMLElement>(".first")!).queryByRole("button", { name: /Set up|Add/ })).toBeNull();
    expect(document.querySelector("form")).toBeNull();
  });

  it("offers the main owner each of those same buttons", async () => {
    world.farms = [farm("palm-farm", "Palm Farm", [plot("p1", "One")])];
    open(); await screen.findByRole("heading", { name: "One" });
    for (const name of [/Add a farm/, /Add a plot/, /^Edit/, /Add the crop/]) expect(screen.queryAllByRole("button", { name }).length, String(name)).toBeGreaterThan(0);
  });

  it("lets an operator record a crop without asking for the team, which the farm would refuse", async () => {
    Object.assign(world, { global: false, role: "OPERATOR", permissions: ["crops:write"], memberships: [{ farm: "palm-farm", plot: null, role: "OPERATOR" }],
                           farms: [farm("palm-farm", "Palm Farm", [plot("p1", "One")])] });
    open(); fireEvent.click(await screen.findByRole("button", { name: "Add the crop" }));
    await waitFor(() => expect(field("crop")).toBeTruthy());
    type("crop", "tomato"); send();
    await waitFor(() => expect(world.sessions).toHaveLength(1));
    expect(world.team).toEqual([]);
    expect(vi.mocked(fetch).mock.calls.some(([input]) => String(input).includes("/api/bff/team"))).toBe(false);
  });

  it("shows no codes in the header while the names are on their way", async () => {
    world.farms = [farm("palm-farm", "Palm Farm", [plot("p1", "One")])];
    window.localStorage.setItem("agrisense.notebook.scope", JSON.stringify({ farm: "palm-farm", plot: "p1" }));
    const real = globalThis.fetch; let release = () => {}; const held = new Promise<void>((resolve) => { release = resolve; });
    vi.stubGlobal("fetch", async (...args: Parameters<typeof fetch>) => { if (String(args[0]).endsWith("/api/bff/farms")) await held; return real(...args); });
    open();
    await waitFor(() => expect(document.querySelector("#scope-select")).toBeTruthy());
    const words = () => [...document.querySelectorAll("#scope-select option")].map((entry) => entry.textContent).join(" | ");
    expect(words()).toContain("Loading"); expect(words()).not.toMatch(/palm-farm|p1/);
    release(); await waitFor(() => expect(words()).toContain("One · Palm Farm"));
  });

  it("returns from practice to the plot the reader came from, not to another one", async () => {
    world.farms = [farm("palm-farm", "Palm Farm", [plot("p1", "One"), plot("p2", "Two")]), farm("synthetic-lab", "Bench", [plot("bench-1", "Bench")])];
    open(); await screen.findByRole("heading", { name: "Two" });
    const select = document.querySelector<HTMLSelectElement>("#scope-select")!;
    await waitFor(() => expect([...select.options].map((entry) => entry.value)).toContain("palm-farm::p2"));
    fireEvent.change(select, { target: { value: "palm-farm::p2" } });
    fireEvent.change(select, { target: { value: "synthetic-lab::bench-1" } });
    fireEvent.click(await screen.findByRole("button", { name: "Back to Two · Palm Farm" }));
    expect(kept()).toMatchObject({ farm: "palm-farm", plot: "p2" });
  });

  it("forgets an unfinished setup when the reader signs out", async () => {
    open(); await toPlot(); type("label", "House");
    expect(window.sessionStorage.getItem(SETUP_KEY)).toContain("House");
    fireEvent.click(screen.getByRole("button", { name: "out" }));
    await waitFor(() => expect(window.sessionStorage.getItem(SETUP_KEY)).toBeNull());
  });
});

describe("practice for an account that may not set it up", () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
  it.each([[true, 0], [false, 1]])("global owner %s: the refusal is said before any click", async (owner, barred) => {
    window.localStorage.clear();
    world = { farms: [farm("palm-farm", "Palm Farm", [plot("p1", "One")])], global: owner, role: owner ? "OWNER" : "VIEWER", permissions: owner ? ALL : ["farms:read"],
              memberships: [{ farm: owner ? "*" : "palm-farm", plot: null, role: owner ? "OWNER" : "VIEWER" }], team: [], sessions: [], loseReply: false, conflict: false, writes: [] };
    serve();
    render(<PreferencesProvider><I18nProvider><SessionProvider><SimulationPage /></SessionProvider></I18nProvider></PreferencesProvider>);
    await waitFor(() => expect(document.querySelectorAll(".setup")).toHaveLength(1));
    await waitFor(() => expect(document.querySelectorAll(".setup[data-barred]")).toHaveLength(barred));
    expect(document.querySelectorAll(".setup button")).toHaveLength(barred ? 0 : 1);
    expect(world.writes).toEqual([]);
  });
});
