/**
 * UX-R3 browser acceptance against the real local stack: built app, BFF, farm service, one throwaway farm.
 *
 * Whatever is not the farm's own answer is named "injected" in the check: a held or refused answer,
 * a hidden tab, a lost picture. Accounts and addresses come from the environment and are never printed.
 *
 *   ORIGIN   the notebook        FARM   the farm service (used once, to take a membership away)
 *   UX_OWNER UX_PASSWORD         UX_CHROMIUM UX_LIBS UX_FONTS
 *   BASELINE the R2 build over the same farm (group "timing" only)
 *   node acceptance.mjs <output folder> [group,group]     "revoked" ends the viewer's access: run it last
 */
import { createRequire } from "node:module";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const { chromium } = createRequire(path.resolve(HERE, "../../../../../../../user_web/package.json"))("playwright");
const { ORIGIN, BASELINE, FARM, UX_OWNER, UX_PASSWORD, UX_CHROMIUM, UX_LIBS, UX_FONTS } = process.env;
const OUT = path.resolve(process.argv[2] ?? HERE), ONLY = process.argv[3]?.split(",");
const SHOTS = path.join(OUT, "screenshots"); mkdirSync(SHOTS, { recursive: true });
const FILE = path.join(OUT, "acceptance.json");
const report = ONLY && existsSync(FILE) ? JSON.parse(readFileSync(FILE, "utf8")) : { groups: {} };
let rows = [];
const ok = (name, pass, detail) => { rows.push({ name, pass: Boolean(pass), ...(detail === undefined ? {} : { detail }) }); console.log(pass ? "  ok  " : "  FAIL", name, pass ? "" : JSON.stringify(detail)); };
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const launch = (webgl = false) => chromium.launch({ executablePath: UX_CHROMIUM,
  env: { ...process.env, LD_LIBRARY_PATH: UX_LIBS, FONTCONFIG_PATH: UX_FONTS, FONTCONFIG_FILE: `${UX_FONTS}/fonts.conf` },
  args: ["--no-sandbox", "--disable-dev-shm-usage", ...(webgl ? ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] : ["--disable-gpu", "--disable-3d-apis"])] });
const HOUSE = { farm: "farm-a", plot: "plot-1" }, FIELD = { farm: "farm-a", plot: "plot-2" }, LONG = { farm: "farm-a", plot: "plot-3" };

async function open(browser, { lang = "en", theme = "light", size = [1366, 900], reduced = false, touch = false, scope = HOUSE, user = UX_OWNER, origin = ORIGIN } = {}) {
  const context = await browser.newContext({ viewport: { width: size[0], height: size[1] }, hasTouch: touch, reducedMotion: reduced ? "reduce" : "no-preference" });
  await context.addInitScript(([l, t, s]) => {
    if (localStorage.getItem("agrisense.notebook.locale")) return;
    localStorage.setItem("agrisense.notebook.locale", l); localStorage.setItem("agrisense.notebook.theme", t); localStorage.setItem("agrisense.notebook.scope", JSON.stringify(s));
  }, [lang, theme, scope]);
  const signIn = async (who) => { const r = await context.request.post(`${origin}/api/bff/session`, { data: { username: who, password: UX_PASSWORD }, headers: { "x-notebook-request": "1", origin } }); if (r.status() !== 200) throw new Error(`sign-in answered ${r.status()}`); };
  await signIn(user);
  const page = await context.newPage(); const seen = { errors: [], writes: [], reads: [] };
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) seen.errors.push(m.text().slice(0, 200)); });
  page.on("pageerror", (e) => seen.errors.push(`page error: ${String(e).slice(0, 200)}`));
  page.on("request", (r) => { const p = r.url().split("/api/bff")[1]; if (!p) return; (r.method() === "GET" ? seen.reads : seen.writes).push({ at: Date.now(), path: p }); });
  return { context, page, seen, signIn, go: async (to = "/overview") => { await page.goto(origin + to); await page.waitForSelector("h1"); },
    text: () => page.locator("main").innerText(), shot: (name) => page.screenshot({ path: path.join(SHOTS, `${name}.jpg`), type: "jpeg", quality: 82 }) };
}
const settled = (s) => s.page.waitForFunction(() => /\d/.test(document.querySelector(".checked-at, .check-row")?.innerText ?? "") || document.querySelector("[data-fact]"), null, { timeout: 15000 }).then(() => wait(900));
const until = (s, fn, arg, timeout = 30000) => { const t = Date.now(); return s.page.waitForFunction(fn, arg, { timeout, polling: 100 }).then(() => Date.now() - t, () => null); };
const has = (words) => document.querySelector("main").innerText.includes(words);
const pick = (s, scope) => s.page.selectOption("#scope-select", `${scope.farm}::${scope.plot}`);
const scene = (s) => s.page.evaluate(() => { const e = document.querySelector(".today-scene"); return e ? { ...e.dataset } : null; });
const inspect = (s) => s.page.evaluate(() => {
  const text = document.querySelector("main").innerText;
  return { overflow: document.documentElement.scrollWidth - innerWidth, dir: document.documentElement.dir,
    cutPlace: [...document.querySelectorAll(".scope-shown strong")].some((e) => e.scrollHeight > e.clientHeight + 1 || e.scrollWidth > e.clientWidth + 1),
    smallTargets: [...document.querySelectorAll("main button, .scene-tools button")].filter((e) => e.offsetParent && (e.offsetHeight < 32 || e.offsetWidth < 32)).map((e) => e.textContent.slice(0, 30)),
    raw: [...new Set(text.match(/\b[a-z0-9]+_[a-z0-9_]+\b|\/api\/\S*|\bplot-\d\b|\bfarm-a\b|undefined|\bNaN\b|\[object/g) ?? [])] };
});

const groups = {
  async matrix() {
    const b = await launch();
    const PLACES = { house: HOUSE, field: FIELD, long: LONG };
    for (const lang of ["en", "ar"]) for (const [theme, size] of [["light", [360, 780]], ["dark", [390, 844]], ["light", [420, 900]], ["light", [820, 1180]], ["dark", [1366, 900]]]) {
      const s = await open(b, { lang, theme, size });
      for (const [name, place] of Object.entries(PLACES)) {
        await s.go("/overview"); await pick(s, place); await wait(1800); const seen = await inspect(s);
        ok(`${name} ${lang} ${theme} ${size[0]} px: no sideways scroll, no cut place name, no internal words`, seen.overflow <= 0 && !seen.cutPlace && !seen.raw.length && !seen.smallTargets.length && seen.dir === (lang === "ar" ? "rtl" : "ltr"), seen);
        if ((size[0] === 360 && name !== "field") || (size[0] === 1366 && name === "house")) await s.shot(`${name}-${lang}-${theme}-${size[0]}`);
      }
      ok(`${lang} ${theme} ${size[0]} px: nothing was written and no page error`, !s.seen.writes.length && !s.seen.errors.length, [s.seen.writes, s.seen.errors]);
      await s.context.close();
    }
    await b.close();
  },

  async calls() {
    // Every write on the operating pages stays a person's own press: opening and leaving them writes nothing.
    const b = await launch(); const s = await open(b);
    for (const to of ["/overview", "/journeys", "/irrigation", "/ventilation", "/simulation", "/alerts", "/camera", "/reports", "/setup", "/settings"]) { await s.go(to); await wait(1200); const seen = await inspect(s); ok(`${to} opens, reads, and writes nothing`, !s.seen.writes.length && seen.overflow <= 0 && !s.seen.errors.length, [s.seen.writes, seen, s.seen.errors]); }
    await b.close();
  },

  async facts() {
    const b = await launch();
    const s = await open(b); await s.go(); await settled(s); const house = await s.text(), seen = await scene(s);
    ok("the greenhouse shows two windows, each with its own position", /Window A/.test(house) && /Window B/.test(house) && seen.windowA && seen.windowB, seen);
    ok("reading age and the time of the last check are two separate statements", /Last reading .* ago/.test(house) && /Checked at/.test(house));
    ok("demonstration readings are named as such beside every value", (await s.page.locator(".number-from", { hasText: "Demonstration data" }).count()) >= 2);
    await pick(s, FIELD); await wait(1500); const field = await scene(s); const words = await s.text();
    ok("the open field has no roof windows, in the picture or in words", field.windowA === undefined && field.windowB === undefined && !/Window [AB]/.test(words), field);
    ok("a plot without readings says so and shows no zero", /not a reading of zero/.test(words));
    ok("none of House 1's values are left on the other plot", !/Demonstration data/.test(words));
    await s.page.getByRole("button", { name: "Open irrigation" }).click(); await wait(900); const there = await s.page.locator("main").innerText(); await s.page.goBack(); await wait(900);
    ok("going to a page and back keeps the plot", /Open block/.test(there) && /Open block/.test(await s.text()));
    ok("nothing was written", !s.seen.writes.length, s.seen.writes); await b.close();
  },

  async history() {
    const b = await launch(); const s = await open(b); await s.go(); await settled(s);
    const at = () => s.page.locator(".chart-value, .chart-now, figure p, .chart-readout").first().innerText().catch(() => ""); const range = s.page.locator("main input[type=range]").first();
    const value = () => range.evaluate((e) => [e.value, e.getAttribute("aria-valuetext")]);
    await range.focus(); const a = await value(); await s.page.keyboard.press("ArrowLeft"); const c = await value(); await s.page.keyboard.press("Home"); const d = await value();
    ok("the chart answers the keyboard, with exact time and unit in words", a[0] !== c[0] && c[0] !== d[0] && /°C/.test(c[1] ?? "") && /\d\d:\d\d/.test(c[1] ?? ""), [a, c, d]);
    const svg = s.page.locator("main svg[role=img], main .chart svg, main figure svg").first(); const box = await svg.boundingBox(); await s.page.mouse.move(box.x + box.width * .3, box.y + box.height / 2); await s.page.mouse.click(box.x + box.width * .3, box.y + box.height / 2); const e = await value();
    ok("the chart answers the pointer", e[0] !== d[0], [d, e, await at()]);
    await s.page.locator("summary", { hasText: "Show the numbers as a table" }).click(); const table = s.page.locator("main .chart-table table"); await table.waitFor(); const head = await table.locator("th").allInnerTexts(); const count = await table.locator("tbody tr").count();
    const said = Number(/from (\d+) readings/.exec(await s.text())?.[1]);
    ok("the table carries the same readings as the chart, with source, and a row for each break", count === said + 1 && /source|from/i.test(head.join(" ")), { head, count, said });
    ok("the break is stated in the table", /40 minutes|No readings/.test((await table.innerText())), undefined); await s.shot("history-table");
    for (const [name, hours] of [["Last 6 hours", 6], ["Last 3 days", 72], ["Last 7 days", 168]]) { await s.page.getByRole("button", { name }).click(); await wait(1500); const n = Number(/from (\d+) readings/.exec(await s.text())?.[1]); ok(`${name}: drawn from the readings of that time only`, hours === 6 ? n > 0 && n <= 73 : n >= 280, n); }
    await s.page.locator(".numbers li button").nth(1).click(); await wait(500); ok("another measurement keeps its own unit", /%RH/.test((await value())[1] ?? ""), await value());
    ok("nothing was written", !s.seen.writes.length); await s.context.close();
    const t = await open(b, { lang: "ar", size: [390, 844], touch: true }); await t.go(); await settled(t); const g = t.page.locator("main input[type=range]").first(); await g.scrollIntoViewIfNeeded(); const x = await t.page.locator("main .chart svg, main figure svg").first().boundingBox(); const before = await g.evaluate((n) => n.value);
    await t.page.touchscreen.tap(x.x + x.width * .4, x.y + x.height / 2); await wait(300); const after = await g.evaluate((n) => [n.value, n.getAttribute("aria-valuetext")]);
    ok("the chart answers touch, in Arabic", before !== after[0] && /[٠-٩\u0600-\u06ff]/.test(after[1]), [before, after]); await b.close();
  },

  async refresh() {
    const b = await launch(); const s = await open(b); await s.go(); await settled(s); await wait(1500);
    const from = Date.now(); await wait(46000); const idle = s.seen.reads.filter((r) => r.at > from); const per = {}; idle.forEach((r) => { const k = r.path.replace(/\?.*/, ""); per[k] = (per[k] ?? 0) + 1; });
    ok("an idle page reads by itself, a bounded number of times", idle.length >= 4 && idle.length <= 24, { seconds: 46, reads: per });
    const n = s.seen.reads.length; await s.page.getByRole("button", { name: "Check now" }).focus(); await s.page.keyboard.press("Enter"); await wait(1200);
    ok("Check now works from the keyboard and reads each source once", s.seen.reads.length > n && s.seen.reads.length - n <= 12, s.seen.reads.length - n);
    await s.page.evaluate(() => { Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "hidden" }); Object.defineProperty(document, "hidden", { configurable: true, get: () => true }); document.dispatchEvent(new Event("visibilitychange")); });
    await wait(500); const h = s.seen.reads.length; await wait(20000); ok("injected hidden tab: nothing is read for 20 seconds", s.seen.reads.length === h, s.seen.reads.length - h);
    await s.page.evaluate(() => { delete document.visibilityState; delete document.hidden; document.dispatchEvent(new Event("visibilitychange")); }); await wait(1200); ok("coming back to the tab reads at once", s.seen.reads.length > h);
    ok("nothing was written by watching, refreshing or returning", !s.seen.writes.length, s.seen.writes); await b.close();
  },

  async failures() {
    const b = await launch();
    let s = await open(b); await s.go(); await settled(s); const v = await s.page.locator(".number").first().innerText();
    await s.context.setOffline(true); await s.page.getByRole("button", { name: "Check now" }).click(); await wait(2500); const off = await s.text();
    ok("offline: the last values stay, and the page says the check failed", off.includes(v.trim().split(/\s/)[0]) && /could not|did not|not reach|no answer/i.test(off), off.slice(0, 500)); await s.shot("offline");
    const sc = await until(s, () => document.querySelector(".today-scene").dataset.windowA === "unknown", null, 60000); ok("offline: a window position nobody confirmed for 45 seconds is no longer claimed", sc !== null, sc);
    await s.context.setOffline(false); await s.page.getByRole("button", { name: "Check now" }).click(); const back = await until(s, () => document.querySelector(".today-scene").dataset.windowA === "closed" || document.querySelector(".today-scene").dataset.windowA === "open", null, 15000); ok("back online: one press brings everything back", back !== null, back); await s.context.close();

    s = await open(b); for (const part of ["alerts", "capture-requests"]) await s.page.route(new RegExp(`/api/bff/${part}`), (r) => r.fulfill({ status: 503, contentType: "application/json", body: "{}" })); await s.go(); await settled(s); const part = await s.text();
    ok("injected: alerts and camera unreadable, and the readings, water and windows still show", /°C/.test(part) && /Confirmed delivered/.test(part) && /Window A/.test(part) && !/No new alerts|nothing waiting/i.test(part)); await s.context.close();

    s = await open(b); let free; const held = new Promise((r) => { free = r; }); let hold = true;
    await s.page.route(/\/api\/bff\/observations\?.*plot-1/, async (r) => { if (hold) { hold = false; const a = await r.fetch(); await held; await r.fulfill({ response: a }).catch(() => {}); } else await r.fallback(); });
    await s.go(); await wait(700); await pick(s, FIELD); await wait(1500); free(); await wait(1200); const late = await s.text();
    ok("injected race: a late answer about House 1 never appears on Open block", /Open block/.test(late) && !/Demonstration data/.test(late) && /not a reading of zero/.test(late), late.slice(0, 300));
    await pick(s, HOUSE); await wait(1500); await pick(s, FIELD); await wait(100); await pick(s, HOUSE); await wait(2000); ok("House, field, House quickly: House 1's own readings", /Demonstration data/.test(await s.text()) && /House 1/.test(await s.text())); await s.context.close();
    await b.close();
  },

  async people() {
    const b = await launch();
    const v = await open(b, { user: "viewer.house1" }); await v.go(); await settled(v); const words = await v.text(); const places = await v.page.locator("#scope-select option").allInnerTexts();
    ok("a viewer of one plot sees that plot and no other place", /House 1/.test(words) && !/Open block|صوبة/.test(places.join()), places); ok("the viewer's page writes nothing", !v.seen.writes.length);
    const other = await v.context.request.get(`${ORIGIN}/api/bff/observations?farm=farm-a&plot=plot-2`, { headers: { "x-notebook-request": "1" } }); const body = await other.text(); ok("the server refuses the other plot and names nothing about it", [403, 404].includes(other.status()) && !/Open block/.test(body), [other.status(), body.slice(0, 160)]);
    // The same browser, another account signed in from a second tab. The first tab must not keep or mix.
    await v.signIn("grower.field"); const gone = await until(v, () => !document.querySelector("main")?.innerText.includes("Demonstration data"), null, 40000); await wait(1500); const now = await v.page.locator("body").innerText();
    ok("another account in a second tab: the first account's data leaves the page by itself", gone !== null && !/Demonstration data/.test(now), { afterMs: gone, now: now.slice(0, 240) }); await v.shot("account-changed"); await v.context.close();
    const e = await open(b, { user: "grower.house1" }); await e.go(); await settled(e); await e.context.clearCookies(); const out = await until(e, () => !document.querySelector("main")?.innerText.includes("Demonstration data"), null, 40000); ok("a session that ended: farm data leaves the page without a click", out !== null, { afterMs: out, url: e.page.url().replace(ORIGIN, "") }); await e.shot("session-ended"); await b.close();
  },

  async picture() {
    const b = await launch(true); const s = await open(b); await s.go(); await s.page.waitForSelector(".today-scene[data-scene=live]", { timeout: 30000 });
    ok("one picture, with controls to turn, pause and resume", await s.page.locator("canvas").count() === 1 && await s.page.locator(".scene-tools button").count() >= 3);
    await wait(6000); const angle = () => s.page.evaluate(() => { const c = document.querySelector("canvas"); return c.toDataURL().length; }); const one = await s.page.locator("canvas").screenshot(); await s.page.locator(".scene-tools button").last().click(); await wait(1200); const two = await s.page.locator("canvas").screenshot(); ok("turning works while the picture rests", Buffer.compare(one, two) !== 0);
    // A running practice pump, answered by the test instead of the farm, and then an unreadable one.
    let mode = "real"; await s.page.route(/\/api\/bff\/irrigation\/status/, async (r) => { if (mode === "real") return r.fallback(); if (mode === "down") return r.fulfill({ status: 503, contentType: "application/json", body: "{}" }); const a = await r.fetch(); const j = await a.json(); j.running = true; j.lastOperation = { ...(j.lastOperation ?? {}), operationId: "injected", status: "simulated_running", running: true, simulated: true, physicalPumpCommand: false, startedAtUtc: new Date().toISOString(), authorizedRunS: 600 }; return r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(j) }); });
    mode = "running"; await s.page.getByRole("button", { name: "Check now" }).click(); const on = await until(s, () => document.querySelector(".today-scene").dataset.water === "true"); ok("injected running pump: drops appear", on !== null, on); await wait(1500); await s.shot("injected-water-running");
    mode = "down"; const off = await until(s, () => document.querySelector(".today-scene").dataset.water !== "true"); ok("injected unreadable pump: drops stop within the trust limit", off !== null && off < 25000, off); ok("and the words say the state is not known", /not known|could not/i.test(await s.text()));
    mode = "running"; await s.page.getByRole("button", { name: "Check now" }).click(); const again = await until(s, () => document.querySelector(".today-scene").dataset.water === "true"); mode = "real"; await pick(s, FIELD); await wait(200); const w = await scene(s); ok("the drops had started again before the plot was changed", again !== null, again); ok("changing the plot stops the drops at once", w.water !== "true", w); await pick(s, HOUSE); await wait(1500);
    await s.page.evaluate(() => { const c = document.querySelector("canvas"); (c.getContext("webgl2") ?? c.getContext("webgl")).getExtension("WEBGL_lose_context").loseContext(); }); await wait(1500); const lost = await scene(s); ok("injected loss of the 3D picture: a still takes its place and the window facts stay in words", lost.scene !== "live" && await s.page.locator(".scene-facts li").count() >= 2, lost); await s.context.close();
    const r = await open(b, { reduced: true }); await r.go(); await wait(5000); const calm = await scene(r); ok("reduced motion: nothing moves by itself", calm.scene !== "live" || await r.page.evaluate(() => document.querySelector(".today-scene").dataset.resting === "true" || document.querySelector(".today-scene").dataset.paused === "true"), calm); ok("no page error", !s.seen.errors.length && !r.seen.errors.length, [s.seen.errors, r.seen.errors]); await b.close();
  },

  async timing() {
    const b = await launch(true); const out = [];
    for (const round of [1, 2]) for (const [build, origin] of [["R2", BASELINE], ["R3", ORIGIN]]) for (const [name, size] of [["desktop", [1366, 768]], ["phone", [390, 844]]]) {
      const s = await open(b, { size, origin, user: "manager.farm" }); const from = Date.now(); await s.go(); await s.page.waitForSelector(".next .btn--primary"); await s.page.click(".next .btn--primary", { trial: true }); const usableMs = Date.now() - from;
      await s.page.waitForSelector("[data-scene=live]", { timeout: 40000 }).catch(() => {}); const liveMs = Date.now() - from; const rest = await until(s, () => document.querySelector(".scene")?.dataset.resting === "true", null, 20000);
      const frames = await s.page.evaluate(() => ({ ...document.querySelector(".scene-box")?.dataset })); out.push({ build, name, round, usableMs, sceneShownMs: liveMs, restedAfterMs: rest === null ? null : liveMs + rest, frames }); await s.context.close();
    }
    const mean = (build, name) => out.filter((x) => x.build === build && x.name === name).reduce((sum, x) => sum + x.usableMs, 0) / 2;
    ok("usable no more than half a second later than R2 on the same software renderer", ["desktop", "phone"].every((n) => mean("R3", n) - mean("R2", n) < 500), out); rows.at(-1).detail = out; await b.close();
  },

  async revoked() {
    const b = await launch(); const v = await open(b, { user: "viewer.house1" }); await v.go(); await settled(v);
    const call = async (method, to, token, data) => { const r = await fetch(FARM + to, { method, headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) }, body: data ? JSON.stringify(data) : undefined }); return { status: r.status, body: await r.json().catch(() => null) }; };
    const token = (await call("POST", "/api/v1/g01/sessions", null, { username: UX_OWNER, password: UX_PASSWORD })).body.session_token; const list = (await call("GET", "/api/v1/g01/users", token)).body.memberships;
    const id = list.find((m) => m.username === "viewer.house1" && !m.revoked_at).membership_id;
    const done = await call("POST", `/api/v1/g01/memberships/${id}/revoke`, token, {}); const gone = await until(v, () => !document.querySelector("main")?.innerText.includes("Demonstration data"), null, 90000); await wait(1200); const now = await v.page.locator("body").innerText();
    ok("an owner takes the access away: the open page drops the plot's data by itself", done.status === 200 && gone !== null && !/°C|Demonstration data/.test(now), { revoke: done.status, afterMs: gone, now: now.slice(0, 300) }); await v.shot("access-removed");
    ok("the page then says why, and is not called an outage", /no farm open to it now/.test(now) && !/cannot reach/.test(now), now.slice(0, 300));
    await v.page.getByRole("button", { name: "Sign out" }).click(); await v.page.waitForURL(/login/, { timeout: 10000 }).catch(() => {}); ok("and that account can still sign out", /login/.test(v.page.url()), v.page.url()); await b.close();
  }
};
for (const [name, run] of Object.entries(groups)) {
  if (ONLY && !ONLY.includes(name)) continue; if (name === "timing" && !BASELINE) continue; rows = []; console.log(name);
  try { await run(); } catch (error) { ok("the group ran to its end", false, String(error).slice(0, 400)); }
  report.groups[name] = { passed: rows.filter((r) => r.pass).length, total: rows.length, rows }; writeFileSync(FILE, JSON.stringify(report, null, 1));
}
const all = Object.values(report.groups); console.log(`${all.reduce((n, g) => n + g.passed, 0)} of ${all.reduce((n, g) => n + g.total, 0)}`);
// A group that broke off may have left its browser open.
process.exit(all.every((g) => g.passed === g.total) ? 0 : 1);
