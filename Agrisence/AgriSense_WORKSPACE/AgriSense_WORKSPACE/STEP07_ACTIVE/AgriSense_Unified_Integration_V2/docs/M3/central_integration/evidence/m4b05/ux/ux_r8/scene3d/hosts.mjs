/** Every place in the notebook that draws the 3D farm, and how to get there. Shared by the scripts of this folder. */
import { HEAD, ORIGIN, UX_OWNER, UX_PASSWORD, launch, sign, until, wait } from "../lib.mjs";
export { ORIGIN, UX_OWNER, launch, until, wait };
/** `farm`: a farm with plots. `empty`: an account without any farm. */
export const HOSTS = [
  { id: "sign-in", at: "/login", farm: "farm", signed: false, view: "hero" },
  { id: "sign-in-form", at: "/login", farm: "farm", signed: false, view: "hero", step: '[data-intent="return"]' },
  { id: "today-greenhouse", at: "/overview", farm: "farm", plot: "plot-1", view: "house" },
  { id: "today-field", at: "/overview", farm: "farm", plot: "plot-2", view: "field" },
  { id: "today-choose", at: "/overview", farm: "farm", view: "field" },
  { id: "guide-greenhouse", at: "/journeys", farm: "farm", plot: "plot-1", view: "house" },
  { id: "guide-field", at: "/journeys", farm: "farm", plot: "plot-2", view: "field" },
  { id: "guide-choose", at: "/journeys", farm: "farm", view: "field" },
  { id: "plant-health-choose", at: "/camera", farm: "farm", view: "field" },
  { id: "alerts-choose", at: "/alerts", farm: "farm", view: "field" },
  { id: "history-choose", at: "/history", farm: "farm", view: "field" },
  { id: "reports-choose", at: "/reports", farm: "farm", view: "field" },
  { id: "irrigation-greenhouse", at: "/irrigation", farm: "farm", plot: "plot-1", view: "house" },
  { id: "irrigation-field", at: "/irrigation", farm: "farm", plot: "plot-2", view: "field" },
  { id: "irrigation-choose", at: "/irrigation", farm: "farm", view: "field" },
  { id: "ventilation-greenhouse", at: "/ventilation", farm: "farm", plot: "plot-1", view: "house" },
  { id: "ventilation-choose", at: "/ventilation", farm: "farm", view: "field" },
  { id: "simulation", at: "/simulation", farm: "farm", plot: "plot-1", view: "bench" },
  { id: "no-farm", at: "/overview", farm: "empty", view: "hero" },
  { id: "setup-start", at: "/setup", farm: "empty", view: "hero", step: "main .btn--lg:not(.btn--primary)" }
];
export const VIEWS = [["en", 1366, "light"], ["ar", 1366, "dark"], ["en", 390, "dark"], ["ar", 390, "light"]];
export async function open(browser, host, [lang, width, theme], { reduced = false, touch = width < 700, origin = ORIGIN } = {}) {
  const context = await browser.newContext({ viewport: { width, height: width < 700 ? 844 : 900 }, reducedMotion: reduced ? "reduce" : "no-preference", hasTouch: touch });
  await context.addInitScript(([l, t, p]) => { if (localStorage.getItem("agrisense.notebook.locale")) return; localStorage.setItem("agrisense.notebook.locale", l); localStorage.setItem("agrisense.notebook.theme", t); if (p) localStorage.setItem("agrisense.notebook.scope", JSON.stringify({ farm: "farm-a", plot: p })); }, [lang, theme, host.plot ?? null]);
  if (host.signed !== false) { const r = origin === ORIGIN ? await sign(context, UX_OWNER) : await context.request.post(`${origin}/api/bff/session`, { data: { username: UX_OWNER, password: process.env.EMPTY_PASSWORD }, headers: { ...HEAD, origin } }); if (r.status() !== 200) throw new Error(`sign-in ${r.status()}`); }
  const page = await context.newPage(), errors = [], writes = [];
  page.on("pageerror", (e) => errors.push(String(e).slice(0, 200))); page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errors.push(m.text().slice(0, 200)); });
  page.on("request", (q) => { if (q.url().includes("/api/bff") && q.method() !== "GET") writes.push(`${q.method()} ${q.url().split("/api/bff")[1]}`); });
  await page.goto(origin + host.at); await page.waitForSelector("main h1, .welcome h1");
  if (host.step) { await page.locator(host.step).click(); await wait(300); }
  await page.waitForSelector(".scene");
  const live = await page.waitForSelector(".scene[data-scene=live]", { timeout: 40000 }).then(() => true, () => false);
  return { context, page, errors, writes, live };
}
export const originOf = (host) => (host.farm === "empty" ? process.env.EMPTY_ORIGIN : ORIGIN);
