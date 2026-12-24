import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { App } from "../App";
import { StatePanel } from "../components/ui";
import { ROUTES, navigate } from "../app/router";
import { translate } from "../i18n/catalogue";

/**
 * A screen that is the whole page has one main heading, and it is the screen's own title. A panel
 * under a page's title stays one level below it. The farm here is a stub.
 */
const PLACE = { farm: "farm-a", plot: "plot-1" };
const session = (memberships: unknown[], global = false) => ({ actor: { id: "usr-1", role: "OWNER" }, scope: { ...PLACE, global }, memberships, expiresAtUtc: "2027-12-24T00:00:00Z" });
const FARM = { farm: "farm-a", label: "North field", timezone: "Africa/Cairo", described: true, revision: 1, role: "OWNER", characteristics: {}, plots: [{ plot: "plot-1", label: "House 1", environment: "greenhouse", revision: 1, characteristics: {} }] };
type Answer = { status?: number; body: unknown } | "never" | "offline";
let answer: (path: string) => Answer;

beforeEach(() => {
  window.localStorage.clear(); window.sessionStorage.clear();
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const said = answer(new URL(String(input), "http://bff.invalid").pathname.replace("/api/bff", ""));
    if (said === "never") return new Promise<Response>(() => undefined);
    if (said === "offline") throw new TypeError("offline");
    return new Response(JSON.stringify(said.body), { status: said.status ?? 200, headers: { "Content-Type": "application/json" } });
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); window.history.replaceState({}, "", "/"); });

const show = (locale: "en" | "ar", at = "/overview") => {
  window.localStorage.setItem("agrisense.notebook.locale", locale);
  window.history.replaceState({}, "", at);
  render(<PreferencesProvider><I18nProvider><SessionProvider><App /></SessionProvider></I18nProvider></PreferencesProvider>);
};
const headings = (root: ParentNode = document.querySelector("main")!) => [...root.querySelectorAll("h1,h2,h3,h4")].map((e) => [Number(e.tagName[1]), e.textContent]);
/** One main heading, first, and no level left out on the way down. The printable report is a document of its own, with its own title. */
const inOrder = () => { const levels = headings().map(([level]) => level as number); const report = document.querySelector("article.report");
  if (report) { expect(headings(report)[0]![0]).toBe(1); levels.splice(levels.indexOf(1, 1), 1); }
  expect(levels.filter((level) => level === 1)).toHaveLength(1); expect(levels[0]).toBe(1); levels.forEach((level, i) => { if (i) expect(level).toBeLessThanOrEqual(levels[i - 1]! + 1); }); };

describe.each(["en", "ar"] as const)("the screens that are the whole page, in %s", (locale) => {
  const words = (key: Parameters<typeof translate>[1]) => translate(locale, key);

  it("first loading: the title is the main heading, and is still announced", () => {
    answer = () => "never"; show(locale);
    expect(headings()).toEqual([[1, words("state.loading.title")]]);
    expect(document.documentElement.dir).toBe(locale === "ar" ? "rtl" : "ltr");
    expect(screen.getByRole("status").textContent).toContain(words("state.loading.body"));
  });

  it("no farm open to this account: the title is the main heading, and both ways out stay", async () => {
    let asked = 0;
    answer = (path) => { if (path === "/session") asked += 1; return { status: 403, body: { detail: "the caller holds no place" } }; }; show(locale);
    await waitFor(() => expect(headings()).toEqual([[1, words("state.noPlace.title")]]));
    expect(screen.getAllByRole("button").map((button) => button.textContent)).toEqual([words("state.noPlace.again"), words("common.signOut")]);
    fireEvent.click(screen.getByRole("button", { name: words("state.noPlace.again") }));
    await waitFor(() => expect(asked).toBe(2));
    expect(headings()).toEqual([[1, words("state.noPlace.title")]]);
  });

  it.each([["the request did not arrive", "offline" as Answer, "state.disconnected.body"], ["the farm answers that it cannot", { status: 503, body: { detail: "x" } } as Answer, "state.unavailable.body"]] as const)(
    "farm cannot be reached (%s): the title is the main heading", async (_why, said, body) => {
      answer = () => said; show(locale);
      await waitFor(() => expect(headings()).toEqual([[1, words("state.disconnected.title")]]));
      expect(document.querySelector("main")!.textContent).toContain(words(body));
    });

  it.each(ROUTES)("%s has one main heading while its reads are still under way, with a plot and without one", async (route) => {
    for (const place of [true, false]) {
      cleanup(); window.localStorage.clear();
      answer = (path) => (path === "/session" ? { body: session(place ? [PLACE] : [{ farm: "*", plot: null }], !place) } : "never");
      show(locale, route);
      await waitFor(() => expect(document.querySelector(".shell, .bottomnav")).toBeTruthy());
      inOrder();
    }
  });
});

describe("where a page has its own main heading", () => {
  it("a panel stays one level below it, and only a panel that is the page is the main heading", () => {
    const at = (page: boolean) => { cleanup(); render(<I18nProvider><StatePanel kind="empty" page={page} /></I18nProvider>); return headings(document.body)[0]![0]; };
    expect(at(false)).toBe(2); expect(at(true)).toBe(1);
  });

  it.each(ROUTES)("%s has one main heading when every read after sign-in fails", async (route) => {
    answer = (path) => (path === "/session" ? { body: session([PLACE]) } : { status: 503, body: { detail: "x" } });
    show("en", route);
    await waitFor(() => expect(document.querySelector("main h1")).toBeTruthy());
    await new Promise((done) => setTimeout(done, 40));
    inOrder();
  });

  it("choosing a plot follows the loading screen with one main heading", async () => {
    let open: (() => void) | null = null; const wait = new Promise<void>((done) => { open = done; });
    answer = (path) => (path === "/session" ? { body: session([{ farm: "*", plot: null }], true) } : path === "/farms" ? { body: { count: 1, farms: [FARM] } } : { status: 503, body: {} });
    const plain = globalThis.fetch; vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => { if (String(input).includes("/farms")) await wait; return plain(input, init); }));
    show("en"); await waitFor(() => expect(headings()).toEqual([[1, "Reading the farm record"]]));
    open!(); await waitFor(() => expect(headings()).toEqual([[1, translate("en", "today.choose.title")]]));
    navigate("/overview");
  });
});
