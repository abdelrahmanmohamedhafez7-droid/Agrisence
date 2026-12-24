import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, render, waitFor } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { CATALOGUES } from "../i18n/catalogue";
import { SessionProvider, useSession } from "../state/Session";
import { SettingsPage } from "../pages/Static";
import { mayDo, roleAt } from "../state/places";
import type { AccountView } from "../api/contract";

/**
 * UX-R7: the role beside a place is the farm's own answer for that place. It is a label: every
 * permission below is asked of `mayDo`, which never reads it.
 */
type Row = AccountView["scopes"][number];
const MAY = { OWNER: ["membership:manage", "crops:write", "alerts:act"], OPERATOR: ["crops:write", "alerts:act"], VIEWER: ["alerts:read"] };
const row = (farm: string, plot: string | null, role: keyof typeof MAY): Row => ({ farm, plot, role, permissions: MAY[role] });
const accountOf = (...scopes: Row[]): AccountView => ({ actor: { id: "usr-1", roles: [] }, memberships: scopes.map(({ farm, plot }) => ({ farm: farm!, plot })), scopes, global: scopes.some((entry) => entry.farm === "*") });

/** The farm answers OWNER for the practice plot too: the wide membership covers it. */
const OWNER_AFTER_SETUP = accountOf(row("*", null, "OWNER"), row("synthetic-lab", "bench-1", "OWNER"));
const MIXED = accountOf(row("farm-a", null, "VIEWER"), row("farm-a", "plot-2", "OPERATOR"), row("farm-b", "plot-9", "OPERATOR"));

describe("the role in one place", () => {
  it.each([
    ["an owner of everything, on a plot", OWNER_AFTER_SETUP, "farm-a", "plot-1", "OWNER"],
    ["the same owner, on the practice plot", OWNER_AFTER_SETUP, "synthetic-lab", "bench-1", "OWNER"],
    ["the same owner, with no plot chosen", OWNER_AFTER_SETUP, "*", null, "OWNER"],
    ["a farm-wide viewer, on a plot of the farm", MIXED, "farm-a", "plot-1", "VIEWER"],
    ["the same account, on the plot it works on", MIXED, "farm-a", "plot-2", "OPERATOR"],
    ["the same account, on the whole farm", MIXED, "farm-a", null, "VIEWER"],
    ["the same account, on another farm's plot", MIXED, "farm-b", "plot-9", "OPERATOR"],
    ["a farm where only one plot is held", MIXED, "farm-b", null, null],
    ["a farm that is not held", MIXED, "farm-c", "plot-1", null],
    ["every farm, without holding every farm", MIXED, "*", null, null],
    ["two rows that disagree", accountOf(row("farm-a", "plot-1", "OWNER"), row("farm-a", "plot-1", "VIEWER")), "farm-a", "plot-1", null],
    ["no answer yet", null, "farm-a", "plot-1", null]
  ] as const)("%s", (_what, account, farm, plot, role) => { expect(roleAt(account, farm, plot)).toBe(role); });

  it("never decides an action", () => {
    const loud = accountOf({ farm: "farm-a", plot: null, role: "OWNER", permissions: ["alerts:read"] });
    expect(roleAt(loud, "farm-a", "plot-1")).toBe("OWNER");
    expect(mayDo(loud, "crops:write", "farm-a", "plot-1")).toBe(false);
    const quiet = accountOf({ farm: "farm-a", plot: null, role: "SOMETHING_NEW", permissions: ["crops:write"] });
    expect(mayDo(quiet, "crops:write", "farm-a", "plot-1")).toBe(true);
    // The unclear label of two places takes nothing away and gives nothing.
    expect(mayDo(MIXED, "crops:write", "farm-a", "plot-1")).toBe(false);
    expect(mayDo(MIXED, "crops:write", "farm-a", "plot-2")).toBe(true);
    expect(mayDo(OWNER_AFTER_SETUP, "membership:manage", "farm-a")).toBe(true);
  });
});

let account: AccountView; let actor: string; let role: string | null;
const FARMS = { count: 2, farms: [
  { farm: "farm-a", label: "North field", role: null, plots: [{ plot: "plot-1", label: "House 1" }, { plot: "plot-2", label: "House 2" }] },
  { farm: "synthetic-lab", label: "Synthetic bench", role: null, plots: [{ plot: "bench-1", label: "Bench plot" }] }] };
let choose: (farm: string, plot: string | null) => void; let look: () => Promise<void>;
function Hands() { const { selectScope, refresh } = useSession(); choose = (farm, plot) => selectScope({ farm, plot }); look = refresh; return null; }
const line = () => document.querySelector<HTMLElement>("[data-role-here]")?.textContent ?? null;
const open = () => render(<PreferencesProvider><I18nProvider><SessionProvider><Hands /><SettingsPage /></SessionProvider></I18nProvider></PreferencesProvider>);

beforeEach(() => {
  window.localStorage.clear(); actor = "usr-1"; role = null; account = OWNER_AFTER_SETUP;
  window.localStorage.setItem("agrisense.notebook.scope", JSON.stringify({ farm: "farm-a", plot: "plot-1" }));
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const path = String(input).replace("/api/bff", "").split("?")[0]!;
    const reply = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
    if (path === "/session") return reply({ actor: { id: actor, role }, scope: { farm: "farm-a", plot: null, global: account.global },
      memberships: account.memberships, expiresAtUtc: new Date(Date.now() + 3.6e6).toISOString() });
    if (path === "/account") return reply(account);
    if (path === "/farms") return reply(FARMS);
    if (path === "/team") return reply({ scope: {}, count: 0, memberships: [] });
    return reply({});
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("the role on the settings page", () => {
  it("keeps an owner an owner after practice setup and a new sign-in", async () => {
    open();
    await waitFor(() => expect(line()).toBe("Your role on House 1 · North field: Owner"));
    act(() => choose("synthetic-lab", "bench-1"));
    expect(line()).toBe("Your role on Practice plot: Owner");
    expect(document.body.textContent).not.toMatch(/Operator:?$|: Operator/);
  });

  it("follows the chosen place, and says member where the farm names no single role", async () => {
    account = MIXED;
    open();
    await waitFor(() => expect(line()).toBe("Your role on House 1 · North field: Viewer"));
    act(() => choose("farm-a", "plot-2"));
    expect(line()).toBe("Your role on House 2 · North field: Operator");
    act(() => choose("farm-b", null));
    expect(line()).toBe("Your role on farm-b: Member");
  });

  it("names a wide role for all farms, and an unknown word is a member", async () => {
    window.localStorage.setItem("agrisense.notebook.scope", JSON.stringify({ farm: "*", plot: null }));
    open();
    await waitFor(() => expect(line()).toBe("Your role on all farms: Owner"));
    cleanup();
    account = accountOf({ farm: "*", plot: null, role: "SOMETHING_NEW", permissions: [] });
    open();
    await waitFor(() => expect(line()).toBe("Your role on all farms: Member"));
  });

  it("does not leave one account's role on the page of the next", async () => {
    open();
    await waitFor(() => expect(line()).toMatch(/Owner$/));
    actor = "usr-2"; account = accountOf(row("farm-a", null, "VIEWER"));
    await act(async () => { await look(); });
    await waitFor(() => expect(line()).toBe("Your role on House 1 · North field: Viewer"));
  });

  it("names the practice plot as the practice page does, and counts in the digits of the language", async () => {
    window.localStorage.setItem("agrisense.notebook.locale", "ar");
    open();
    await waitFor(() => expect(line()).toMatch(/مالك$/));
    act(() => choose("synthetic-lab", "bench-1"));
    expect(line()).toContain(CATALOGUES.ar["practice.name"]);
    expect(CATALOGUES.ar["sim.ready"]).toContain(CATALOGUES.ar["practice.name"]);
    expect(document.body.textContent).toMatch(/٣ إجراء/);
    expect(document.body.textContent).not.toMatch(/\d إجراء/);
    window.localStorage.removeItem("agrisense.notebook.locale");
  });
});
