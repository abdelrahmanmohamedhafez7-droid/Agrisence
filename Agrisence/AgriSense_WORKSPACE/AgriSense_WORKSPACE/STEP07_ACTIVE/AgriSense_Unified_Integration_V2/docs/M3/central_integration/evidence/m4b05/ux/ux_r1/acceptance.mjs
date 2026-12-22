/**
 * UX-R1 browser acceptance against the real local stack (built app, BFF, farm service).
 *
 * Nothing is mocked except the two failures named as such (a farm that stops answering and a
 * session that ends). Accounts and addresses come from the environment and are never printed.
 *
 *   ORIGIN, ORIGIN_EMPTY   the notebook over a prepared farm, and over a farm service with no farms
 *   UX_OWNER, UX_PASSWORD, UX_GROWER   an owner and a one-plot grower of the prepared farm
 *   UX_CHROMIUM, UX_LIBS, UX_FONTS     the browser
 *   node acceptance.mjs <output folder> [group,group]
 */
import { createRequire } from "node:module";
import { mkdirSync, readFileSync, writeFileSync, existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const APP = path.resolve(HERE, "../../../../../../../user_web/package.json");
const { chromium } = createRequire(APP)("playwright");
const { ORIGIN, ORIGIN_EMPTY, UX_OWNER, UX_PASSWORD, UX_GROWER, UX_CHROMIUM, UX_LIBS, UX_FONTS } = process.env;
const OUT = path.resolve(process.argv[2] ?? HERE);
const ONLY = process.argv[3]?.split(",");
const SHOTS = path.join(OUT, "screenshots");
mkdirSync(SHOTS, { recursive: true });
const FILE = path.join(OUT, "acceptance.json");
const report = ONLY && existsSync(FILE) ? JSON.parse(readFileSync(FILE, "utf8")) : { groups: {} };
let rows = [];
const ok = (name, pass, detail) => { rows.push({ name, pass: Boolean(pass), ...(detail === undefined ? {} : { detail }) }); console.log(pass ? "  ok  " : "  FAIL", name, pass ? "" : JSON.stringify(detail)); };

const launch = (webgl = true) => chromium.launch({ executablePath: UX_CHROMIUM,
  env: { ...process.env, LD_LIBRARY_PATH: UX_LIBS, FONTCONFIG_PATH: UX_FONTS, FONTCONFIG_FILE: `${UX_FONTS}/fonts.conf` },
  args: ["--no-sandbox", "--disable-dev-shm-usage", ...(webgl ? ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] : ["--disable-gpu", "--disable-3d-apis"])] });
const SIZE = { desktop: [1366, 768], tablet: [820, 1180], phone: [390, 844] };
const HOUSE = { farm: "farm-a", plot: "plot-1" }, FIELD = { farm: "farm-a", plot: "plot-2" };

async function open(browser, { lang = "en", theme = "light", size = "desktop", reduced = false, scope = null, user = UX_OWNER, origin = ORIGIN, signedIn = true } = {}) {
  const [width, height] = SIZE[size];
  const context = await browser.newContext({ viewport: { width, height }, reducedMotion: reduced ? "reduce" : "no-preference" });
  await context.addInitScript(([l, t, s]) => {
    if (localStorage.getItem("agrisense.notebook.locale")) return;
    localStorage.setItem("agrisense.notebook.locale", l); localStorage.setItem("agrisense.notebook.theme", t);
    if (s) localStorage.setItem("agrisense.notebook.scope", JSON.stringify(s));
  }, [lang, theme, scope]);
  if (signedIn) {
    const reply = await context.request.post(`${origin}/api/bff/session`, { data: { username: user, password: UX_PASSWORD }, headers: { "x-notebook-request": "1", origin } });
    if (reply.status() !== 200) throw new Error(`sign-in answered ${reply.status()}`);
  }
  const page = await context.newPage();
  const seen = { console: [], writes: [], http: [], advice: [] };
  page.on("console", (m) => { if (m.type() === "error" || (m.type() === "warning" && !/GPU stall|swiftshader|software WebGL/i.test(m.text()))) seen.console.push(m.text().slice(0, 200)); });
  page.on("pageerror", (e) => seen.console.push(`page error: ${String(e).slice(0, 200)}`));
  page.on("request", (r) => { if (r.method() !== "GET" && !/\/session$/.test(r.url())) { let body = {}; try { body = JSON.parse(r.postData() ?? "{}"); } catch { /* a photo */ } seen.writes.push({ path: r.url().replace(/^.*\/api\/bff/, ""), body }); } });
  page.on("response", (r) => { if (r.status() >= 400) seen.http.push(`${r.status()} ${r.url().replace(/^.*\/api\/bff/, "").replace(/\?.*/, "")}`); });
  return { context, page, seen, go: (to) => page.goto(origin + to), shot: (name) => page.screenshot({ path: path.join(SHOTS, `${name}.jpg`), type: "jpeg", quality: 82 }) };
}
/** What must never reach a reader, and whether the page is wider than its window. */
const inspect = (page) => page.evaluate(() => {
  const text = document.querySelector("main")?.innerText ?? "";
  return { overflow: document.documentElement.scrollWidth - innerWidth, dir: document.documentElement.dir, lang: document.documentElement.lang,
    raw: [...new Set(text.match(/\b[a-z0-9]+_[a-z0-9_]+\b|\/api\/\S*|synthetic-lab|bench-1|\bplot-\d\b|\bfarm-a\b|undefined|\bNaN\b|\[object/g) ?? [])] };
});
const settle = async (page) => { await page.waitForSelector("h1"); await page.waitForTimeout(900); };
const inView = (page, selector) => page.evaluate((s) => { const e = document.querySelector(s); if (!e) return false; const r = e.getBoundingClientRect(); const nav = document.querySelector(".bottomnav-row")?.getBoundingClientRect(); const floor = nav && nav.height ? nav.top : innerHeight; return r.width > 0 && r.top >= 0 && r.bottom <= floor + 1; }, selector);
const expected = (list) => list.filter((entry) => !/401|503|Failed to load resource/.test(entry));

const REWRITTEN = ["/overview", "/journeys", "/simulation", "/reports"];

const GROUPS = {
  async welcome() {
    const b = await launch();
    for (const [lang, theme, size] of [["en", "light", "desktop"], ["ar", "light", "phone"], ["ar", "dark", "desktop"], ["en", "dark", "phone"]]) {
      const s = await open(b, { lang, theme, size, signedIn: false });
      await s.go("/"); await settle(s.page); await s.page.waitForSelector("[data-scene=live]", { timeout: 40000 }).catch(() => {}); await s.page.waitForTimeout(1500);
      const look = await inspect(s.page);
      ok(`welcome ${lang} ${theme} ${size}: main action in view, no overflow, no writes`, await inView(s.page, ".welcome-actions .btn--primary") && look.overflow <= 0 && !s.seen.writes.length && look.dir === (lang === "ar" ? "rtl" : "ltr"), look);
      await s.shot(`a-welcome-${lang}-${theme}-${size}`);
      await s.context.close();
    }
    const s = await open(b, { signedIn: false });
    await s.go("/reports"); await settle(s.page);
    await s.page.click(".welcome-actions .btn:not(.btn--primary)");
    const enter = async (password) => { await s.page.fill("#login-username", UX_OWNER); await s.page.fill("#login-password", password); await s.page.click("form .btn--primary"); };
    await enter("not-the-password"); await s.page.waitForSelector("#login-error");
    const said = await s.page.textContent("#login-error");
    ok("a wrong password is explained in plain words", !/\d{3}|http|error:|api/i.test(said), said);
    await enter(UX_PASSWORD); await s.page.waitForURL("**/reports"); await settle(s.page);
    ok("a bookmark opened before sign-in is returned to", true);
    await s.page.reload(); await settle(s.page);
    ok("refresh keeps the session and the page", new URL(s.page.url()).pathname === "/reports");
    await s.page.getByRole("button", { name: "Sign out" }).first().click(); await s.page.waitForURL("**/login");
    const after = await s.context.request.get(`${ORIGIN}/api/bff/farms`);
    ok("sign-out ends the session at the server", after.status() === 401, after.status());
    await s.page.goBack().catch(() => {}); await s.page.waitForTimeout(800);
    ok("browser back after sign-out shows no farm data", await s.page.locator("#login-username, .welcome-actions").count() > 0);
    await s.go("/login"); await settle(s.page);
    ok("a returning reader meets the sign-in form directly", await s.page.locator("#login-username").count() === 1);
    await s.page.click(".link-button"); await s.page.locator(".welcome-copy .link-button").click(); await enter(UX_PASSWORD); await s.page.waitForURL("**/simulation"); await settle(s.page);
    ok("the simulation entry goes through sign-in, then to the simulation", true);
    ok("no console problem", expected(s.seen.console).length === 0, expected(s.seen.console));
    await s.context.close(); await b.close();
  },

  async today() {
    const b = await launch();
    for (const [lang, theme, size, scope, tag] of [["en", "light", "desktop", HOUSE, "readings"], ["ar", "light", "phone", HOUSE, "readings"], ["ar", "dark", "desktop", HOUSE, "readings"], ["en", "light", "desktop", FIELD, "none"], ["en", "dark", "tablet", HOUSE, "readings"]]) {
      const s = await open(b, { lang, theme, size, scope }); await s.go("/overview"); await settle(s.page); await s.page.waitForTimeout(2500);
      const look = await inspect(s.page);
      ok(`today ${tag} ${lang} ${theme} ${size}: next action in view, no overflow, no raw words, no writes`, await inView(s.page, ".next .btn") && look.overflow <= 0 && !look.raw.length && !s.seen.writes.length, look);
      await s.shot(`b-today-${tag}-${lang}-${theme}-${size}`); await s.context.close();
    }
    const s = await open(b, { scope: HOUSE }); await s.go("/overview"); await settle(s.page); await s.page.waitForTimeout(1500);
    for (const hours of [6, 24, 72, 168]) {
      const wait = s.page.waitForResponse((r) => /observations/.test(r.url()) && r.url().includes(`hours=${hours}`), { timeout: 8000 }).catch(() => null);
      await s.page.locator(".chart-head .seg button").nth([6, 24, 72, 168].indexOf(hours)).click();
      const reply = await wait; await s.page.waitForTimeout(500);
      const farm = reply ? await reply.json() : await s.page.evaluate(async (h) => (await fetch(`/api/bff/observations?farm=farm-a&plot=plot-1&hours=${h}`)).json(), hours);
      await s.page.locator(".chart-table").evaluate((node) => { node.open = true; });
      const shown = await s.page.locator(".chart-table tbody tr").count();
      ok(`chart ${hours} h: the table under it has rows when the farm has readings`, shown > 0 === (farm.points?.length > 0), { farm: farm.points?.length, table: shown });
      const drawn = await s.page.evaluate(() => { const svg = document.querySelector(".chart-svg"); const r = svg?.getBoundingClientRect(); return r ? { unit: svg.viewBox.baseVal.width, width: Math.round(r.width), height: Math.round(r.height) } : null; });
      ok(`chart ${hours} h: drawn at its own size, not stretched`, !drawn || (Math.abs(drawn.unit - drawn.width) <= 1 && drawn.height < 320), drawn);
      if (hours === 168) await s.page.screenshot({ path: path.join(SHOTS, "b-chart-168h.jpg"), type: "jpeg", quality: 82, fullPage: true });
    }
    const label = (id) => s.page.locator("#scope-select option").evaluateAll((all, value) => all.find((o) => o.value === value)?.textContent, id);
    let release; const held = new Promise((resolve) => { release = resolve; });
    await s.page.route("**/observations?*plot=plot-1*", async (route) => { await held; await route.continue().catch(() => {}); });
    await s.page.reload(); await s.page.waitForSelector("#scope-select"); await s.page.waitForTimeout(700);
    await s.page.selectOption("#scope-select", "farm-a::plot-2"); await s.page.waitForTimeout(1500); release(); await s.page.waitForTimeout(1500);
    const main = await s.page.locator("main").innerText();
    ok("changing the place changes every card, and a late reply for the old place is dropped", main.includes("Open block") && !main.includes("House 1") && await s.page.locator(".chart-table tbody tr").count() === 0, await label("farm-a::plot-2"));
    ok("no console problem", expected(s.seen.console).length === 0, expected(s.seen.console));
    ok("an empty plot is not given another plot's reading time", !/newest reading is from/i.test(main) && /No readings for this place/.test(main));
    await s.context.close();
    const g = await open(b, { user: UX_GROWER, scope: HOUSE }); await g.go("/overview"); await settle(g.page); await g.page.waitForTimeout(1500);
    const text = await g.page.locator("body").innerText();
    ok("a grower of one plot meets that plot and no other", text.includes("Open block") && !text.includes("House 1"), { http: g.seen.http });
    await g.shot("b-today-grower-other-plot-refused"); await g.context.close(); await b.close();
  },

  async guide() {
    const b = await launch();
    const goals = ["recommend_crop", "plant_selected_crop", "monitor_existing_crop"];
    for (const [i, [environment, scope]] of [["open_field", FIELD], ["greenhouse", HOUSE]].entries()) for (const [j, goal] of goals.entries()) {
      const lang = (i + j) % 2 ? "ar" : "en", size = ["desktop", "phone", "tablet"][j], theme = i ? "dark" : "light";
      const s = await open(b, { lang, size, theme, scope }); await s.go("/journeys"); await s.page.waitForSelector(".guide-first .places button"); await s.page.waitForTimeout(900);
      if (i === 0 && j === 0) { ok("both choices are in view", await inView(s.page, ".guide-first .places li:nth-child(1) button")); await s.shot("c-guide-question"); }
      await s.page.locator(".guide-first .places li button").nth(j).click();
      if (j < 2) await s.page.locator(".guide .btn", { hasText: lang === "en" ? "Fill in example readings" : "املأ بقراءات للتجربة" }).click();
      if (j > 0) await s.page.selectOption("#g-crop", j === 1 ? "cucumber" : "tomato");
      if (j === 2) { await s.page.selectOption("#g-stage", "vegetative"); if (i) await s.page.fill("#g-air_temperature", "24"); }
      if (i === 0 && j === 0) await s.shot("c-guide-details");
      await s.page.locator(".guide-ask .btn--primary").click(); await s.page.waitForSelector(".verdict", { timeout: 90000 }); await s.page.waitForTimeout(700);
      const look = await inspect(s.page); const sent = s.seen.writes.at(-1).body;
      ok(`${environment} / ${goal}: the farm answered this question, in words`, sent.environment === environment && sent.scenario === goal && ("crop" in sent) === (goal !== "recommend_crop") && look.overflow <= 0 && !look.raw.length && s.seen.writes.length === 1,
        { heading: await s.page.textContent("h1"), lang, size, look, http: s.seen.http, console: s.seen.console });
      await s.shot(`c-answer-${environment}-${goal}-${lang}-${size}`);
      if (i === 0 && j === 0) {
        await s.page.locator(".crops .btn").first().click();
        ok("changing the question removes the old answer and keeps the soil", await s.page.locator(".verdict").count() === 0 && await s.page.inputValue("#g-ph") === "6.5");
        await s.page.fill("#g-ph", "14"); await s.page.locator(".guide-ask .btn--primary").click();
        ok("a value out of range is explained beside its field and not sent", await s.page.getByText("Enter a number from 3 to 9.").count() === 1 && await s.page.inputValue("#g-ph") === "14" && s.seen.writes.length === 1);
        await s.go("/reports"); await settle(s.page); await s.page.waitForTimeout(1500);
        const doc = await inspect(s.page); const printed = await s.page.locator("main").innerText();
        ok("the report of that plot carries the answer", /Cucumber/i.test(printed) && printed.includes("Open block") && !doc.raw.length, doc);
        await s.page.screenshot({ path: path.join(SHOTS, "c-report-after-answer.jpg"), type: "jpeg", quality: 75, fullPage: true });
      }
      await s.context.close();
    }
    await b.close();
  },

  async simulation() {
    const b = await launch();
    // A farm service with no farm at all: the setup is asked for, then the whole lane is walked.
    const e = await open(b, { origin: ORIGIN_EMPTY }); await e.go("/overview"); await settle(e.page); await e.page.waitForTimeout(1200);
    ok("an account with no farm is led to farm setup", await e.page.locator('main a[href="/setup"], main .btn').count() > 0 && !(await inspect(e.page)).raw.length, await e.page.locator("main").innerText());
    await e.shot("a-no-farm-yet");
    await e.go("/simulation"); await e.page.waitForSelector(".setup"); await e.page.waitForTimeout(2500);
    ok("nothing is written before the setup is agreed to", e.seen.writes.length === 0 && await e.page.locator(".sample-form > .btn--primary").count() === 0); await e.shot("d-setup-question");
    await e.page.locator(".setup .btn--primary").click(); await e.page.waitForSelector(".sample-form > .btn--primary", { timeout: 30000 });
    ok("setup writes only to the practice farm", e.seen.writes.every((w) => w.path.startsWith("/farms/synthetic-lab") || w.body.farm === "synthetic-lab"), e.seen.writes.map((w) => w.path));
    const ask = () => e.page.locator(".sample-form > .btn--primary").click();
    const before = e.seen.writes.length;
    await e.page.locator(".sample .types button").nth(1).click(); await e.page.locator(".sample .types button").nth(0).click(); await e.page.locator(".dial .range").focus(); await e.page.keyboard.press("ArrowRight"); await e.page.keyboard.press("ArrowLeft");
    ok("examples and the keyboard-driven slider send nothing", e.seen.writes.length === before && await e.page.inputValue("#sim-moisture") === "22");
    await ask(); await e.page.waitForSelector(".verdict"); await e.page.waitForTimeout(700);
    const dry = await e.page.textContent(".verdict h2"); await e.shot("d-dry-advice");
    await e.page.locator(".verdict .next-actions .btn").last().click(); await ask(); await e.page.waitForSelector(".verdict"); await e.page.waitForTimeout(700);
    const wet = await e.page.textContent(".verdict h2");
    const asked = e.seen.writes.filter((w) => w.path === "/irrigation/advice").map((w) => w.body.moisturePct);
    ok("dry and moist soil each get the farm's own answer to the value on screen", dry === "Yes, water it" && wet === "No, it has enough water" && asked.join() === "22,42", { dry, wet, asked });
    ok("advice alone starts no watering", !e.seen.writes.some((w) => w.path.startsWith("/irrigation/simulation")));
    await e.page.locator(".compare").scrollIntoViewIfNeeded(); await e.page.waitForTimeout(300); await e.shot("d-compare");
    await e.page.fill("#sim-moisture", "41"); ok("a new value clears the old advice", await e.page.locator(".verdict").count() === 0);
    await e.page.fill("#sim-moisture", "101"); await ask(); ok("a value out of bounds stays as typed and is not sent", await e.page.locator(".sample .field-error").count() === 1 && e.seen.writes.filter((w) => w.path === "/irrigation/advice").length === 2);
    await e.page.locator(".sample .types button").nth(0).click();
    await e.page.locator("details.explain summary").last().click(); await e.page.locator("details.explain .btn--primary").click();
    await e.page.waitForFunction(() => /running/.test(document.querySelector(".explain[open] .list")?.innerText ?? "") , null, { timeout: 60000 });
    await e.page.waitForFunction(() => [...document.querySelectorAll("details.explain .btn--primary")].some((x) => !x.disabled), null, { timeout: 240000 }); await e.page.waitForTimeout(700);
    const soil = e.seen.writes.find((w) => w.body.soil), water = e.seen.writes.findLast((w) => w.path === "/irrigation/advice");
    ok("the full run sends one soil value to both the soil check and the water check", soil.body.soil.measurements.soil_moisture === 22 && water.body.moisturePct === 22);
    const log = await e.page.locator("details.explain[open] .list").last().innerText();
    ok("the full run reports each step in words", !(await inspect(e.page)).raw.length, { raw: (await inspect(e.page)).raw, log });
    await e.page.screenshot({ path: path.join(SHOTS, "d-full-run.jpg"), type: "jpeg", quality: 75, fullPage: true });
    { const caption = await e.page.locator("figcaption").innerText(); ok("the windows in the picture stay closed while the farm records them closed", /Window A: closed\. Window B: closed\./.test(caption), caption); }
    ok("no console problem", expected(e.seen.console).length === 0, { console: expected(e.seen.console), http: e.seen.http });
    await e.context.close();
    for (const [lang, theme, size] of [["ar", "light", "phone"], ["ar", "dark", "desktop"], ["en", "dark", "tablet"]]) {
      const s = await open(b, { lang, theme, size, scope: HOUSE }); await s.go("/simulation"); await s.page.waitForSelector(".sample-form > .btn--primary, .setup"); await s.page.waitForTimeout(2500);
      const look = await inspect(s.page);
      ok(`simulation ${lang} ${theme} ${size}: main action in view, no overflow, no writes`, await inView(s.page, ".sample-form > .btn--primary, .setup .btn--primary") && look.overflow <= 0 && !look.raw.length && !s.seen.writes.length, look);
      await s.shot(`d-simulation-${lang}-${theme}-${size}`); await s.context.close();
    }
    const g = await open(b, { user: UX_GROWER, scope: FIELD }); await g.go("/simulation"); await g.page.waitForSelector(".setup"); await g.page.locator(".setup .btn--primary").click(); await g.page.waitForTimeout(2500);
    ok("an account that may not set up the practice plot is told so, in words", await g.page.locator(".sample-form > .btn--primary").count() === 0 && !(await inspect(g.page)).raw.length, { text: await g.page.locator("main").innerText(), http: g.seen.http });
    await g.shot("d-setup-refused"); await g.context.close(); await b.close();
  },

  async fallback() {
    const plain = await launch(false);
    for (const [to, name] of [["/login", "a-welcome-no-webgl"], ["/simulation", "d-simulation-no-webgl"]]) {
      const s = await open(plain, { signedIn: to !== "/login", scope: HOUSE }); await s.go(to); await settle(s.page); await s.page.waitForTimeout(1500);
      const state = await s.page.evaluate(() => ({ ...document.querySelector(".scene").dataset, image: document.querySelector(".scene-still").naturalWidth, note: document.querySelector(".scene-note")?.textContent }));
      ok(`${to} without WebGL: the still picture stands in and the page works`, state.scene === "still" && state.image > 0 && state.stillReason === "unsupported", state);
      ok(`${to} without WebGL: the 3D code is not downloaded`, !(await s.page.evaluate(() => performance.getEntriesByType("resource").some((r) => /FarmScene/.test(r.name)))));
      await s.shot(name); await s.context.close();
    }
    await plain.close();
    const b = await launch();
    const r = await open(b, { reduced: true, scope: HOUSE }); await r.go("/simulation"); await settle(r.page); await r.page.waitForTimeout(1500);
    ok("reduced motion keeps the still picture", await r.page.getAttribute(".scene", "data-scene") === "still"); await r.context.close();
    const l = await open(b, { scope: HOUSE }); await l.go("/simulation"); await l.page.waitForSelector("[data-scene=live]", { timeout: 40000 }); await l.page.waitForTimeout(1200);
    await l.page.evaluate(() => document.querySelector(".scene-canvas").getContext("webgl2").getExtension("WEBGL_lose_context").loseContext()); await l.page.waitForTimeout(800);
    ok("a lost graphics context falls back to the still picture", await l.page.getAttribute(".scene", "data-scene") === "still" && await l.page.isEnabled("#sim-moisture"), await l.page.getAttribute(".scene", "data-still-reason")); await l.context.close();
    // Two simulated failures: the farm stops answering, and the session ends.
    const f = await open(b, { scope: HOUSE }); await f.page.route("**/api/bff/{observations,irrigation,ventilation}*/**", (route) => route.fulfill({ status: 503, body: "{}" })); await f.page.route("**/api/bff/observations*", (route) => route.fulfill({ status: 503, body: "{}" }));
    await f.go("/overview"); await settle(f.page); await f.page.waitForTimeout(1500); const failed = await f.page.locator("main").innerText();
    ok("when the farm does not answer, the page says so and claims nothing is fine", !/all clear|no alerts, all good/i.test(failed) && !(await inspect(f.page)).raw.length, failed.slice(0, 700)); await f.shot("b-today-farm-not-answering"); await f.context.close();
    // The session ends twice over: while the page is still reading, and on a page that is ready.
    for (const ready of [false, true]) {
      const x = await open(b, { scope: HOUSE }); await x.go("/simulation"); await x.page.waitForSelector(ready ? ".sample-form > .btn--primary" : "#sim-moisture"); await x.context.clearCookies(); await x.page.waitForTimeout(500);
      if (await x.page.locator(".sample-form > .btn--primary").count()) await x.page.locator(".sample-form > .btn--primary").click(); await x.page.waitForTimeout(1500);
      const text = await x.page.locator("main").innerText();
      ok(`a session that ends on a ${ready ? "ready" : "loading"} page is said plainly, gives no advice and offers sign-in`, await x.page.locator(".verdict, .setup .btn--primary").count() === 0 && /sign in/i.test(text), { text }); await x.context.close();
    }
    await b.close();
  },

  async keyboard() {
    const b = await launch(); const s = await open(b, { signedIn: false }); await s.go("/login"); await settle(s.page);
    const focus = () => s.page.evaluate(() => { const e = document.activeElement; const c = getComputedStyle(e); return { text: (e.getAttribute("aria-label") ?? e.innerText ?? e.id ?? "").trim().slice(0, 40), id: e.id, ring: c.outlineStyle !== "none" || c.boxShadow !== "none" }; });
    const order = []; for (let i = 0; i < 12; i += 1) { await s.page.keyboard.press("Tab"); order.push(await focus()); if (/get started/i.test(order.at(-1).text)) break; }
    ok("the main action is reachable by keyboard and each stop shows focus", /get started/i.test(order.at(-1).text) && order.every((o) => o.ring), order);
    await s.page.keyboard.press("Enter"); await s.page.waitForSelector("#login-username"); await s.page.waitForTimeout(100);
    ok("focus moves to the first field", (await focus()).id === "login-username");
    await s.page.keyboard.type(UX_OWNER); await s.page.keyboard.press("Tab"); await s.page.keyboard.type(UX_PASSWORD); await s.page.keyboard.press("Enter"); await s.page.waitForURL("**/overview"); await settle(s.page);
    ok("sign-in works from the keyboard alone", true); await s.context.close();
    const p = await open(b, { size: "phone", scope: HOUSE }); await p.go("/overview"); await settle(p.page);
    const more = p.page.locator(".bottomnav-row button"); await more.focus(); await p.page.keyboard.press("Enter"); await p.page.waitForTimeout(400);
    const links = await p.page.locator(".sheet a").count(); await p.shot("b-phone-more-sheet"); await p.page.keyboard.press("Escape"); await p.page.waitForTimeout(300);
    ok("the More sheet opens and closes by keyboard and holds the other pages", links >= 5 && !(await p.page.locator(".sheet").isVisible()), links);
    await p.go("/simulation"); await p.page.waitForSelector(".sample-bed"); await p.page.focus(".sample-bed"); await p.page.keyboard.press("Enter");
    ok("the soil-bed control moves focus to the soil number", await p.page.evaluate(() => document.activeElement.id === "sim-moisture"));
    const small = await p.page.evaluate(() => [...document.querySelectorAll("main button, main input:not([type=file]), main summary, .bottomnav a, .bottomnav button")].filter((e) => { const r = e.getBoundingClientRect(); return r.width && r.height && r.height < 40; }).map((e) => `${e.className} ${Math.round(e.getBoundingClientRect().height)}`));
    ok("touch targets on the phone are at least 40 px high", small.length === 0, small); await p.context.close(); await b.close();
  },

  async matrix() {
    const b = await launch();
    const routes = ["/overview", "/journeys", "/camera", "/irrigation", "/ventilation", "/simulation", "/alerts", "/reports", "/settings", "/setup"];
    for (const lang of ["en", "ar"]) for (const theme of ["light", "dark"]) for (const size of ["desktop", "tablet", "phone"]) {
      const s = await open(b, { lang, theme, size, scope: HOUSE, reduced: true }); const bad = [], later = [];
      for (const to of routes) {
        s.seen.console.length = 0; await s.go(to); await settle(s.page); const look = await inspect(s.page);
        if (look.overflow > 0 || expected(s.seen.console).length || look.dir !== (lang === "ar" ? "rtl" : "ltr")) bad.push({ to, ...look, console: expected(s.seen.console) });
        // UX-R1 rewrote four pages and the report heading. The words on the others wait for their own stage.
        else if (look.raw.length) (REWRITTEN.includes(to) ? bad : later).push({ to, raw: look.raw });
      }
      ok(`${lang} ${theme} ${size}: ten pages, no overflow, no console problem, no writes; no raw words on the rewritten ones`, !bad.length && !s.seen.writes.length, { bad, openForLaterStages: later, writes: s.seen.writes.map((w) => w.path) });
      await s.context.close();
    }
    await b.close();
  },

  async rendering() {
    const b = await launch(); const s = await open(b, { signedIn: true, scope: HOUSE });
    await s.go("/simulation"); await s.page.waitForSelector("[data-scene=live]", { timeout: 40000 }); await s.page.waitForTimeout(4000);
    const frame = await s.page.evaluate(() => { const gl = document.createElement("canvas").getContext("webgl2"); const d = gl.getExtension("WEBGL_debug_renderer_info"); return { renderer: gl.getParameter(d?.UNMASKED_RENDERER_WEBGL ?? gl.RENDERER), ...document.querySelector(".scene-box").dataset }; });
    const sizes = await s.page.evaluate(() => performance.getEntriesByType("resource").filter((r) => /assets\//.test(r.name)).map((r) => ({ file: r.name.replace(/.*assets\//, ""), transferred: r.transferSize, atMs: Math.round(r.startTime) })));
    ok("the 3D code arrives after the page is usable", sizes.find((r) => /FarmScene.*js/.test(r.file))?.atMs > sizes.find((r) => /index.*js/.test(r.file))?.atMs, sizes);
    ok("frame timing recorded (software rendering, not a claim about a real GPU)", true, frame);
    const cdp = await s.context.newCDPSession(s.page); const heap = async () => { await cdp.send("HeapProfiler.collectGarbage"); return Math.round((await s.page.evaluate(() => performance.memory.usedJSHeapSize)) / 1e5) / 10; };
    const nav = async (to) => { await s.page.locator(`.nav a[href="${to}"]`).click(); await s.page.waitForTimeout(1800); };
    for (let i = 0; i < 2; i += 1) { await nav("/overview"); await nav("/simulation"); } const first = await heap();
    for (let i = 0; i < 8; i += 1) { await nav("/overview"); await nav("/simulation"); } const last = await heap();
    ok("moving between the two scenes eight times does not pile up memory or canvases", last - first < 12 && await s.page.locator("canvas").count() === 1, { firstMb: first, lastMb: last });
    const y = await s.page.evaluate(() => { scrollTo(0, 0); return scrollY; }); const box = await s.page.locator(".scene-canvas").boundingBox();
    await s.page.mouse.move(box.x + box.width / 2, box.y + box.height / 2); await s.page.mouse.wheel(0, 300); await s.page.waitForTimeout(400);
    ok("scrolling over the picture scrolls the page", await s.page.evaluate(() => scrollY) > y && await s.page.evaluate(() => getComputedStyle(document.querySelector(".scene-canvas")).touchAction) === "pan-y");
    ok("no graphics warning", expected(s.seen.console).length === 0, expected(s.seen.console)); await b.close();
  }
};

for (const [name, run] of Object.entries(GROUPS)) {
  if (ONLY && !ONLY.includes(name)) continue;
  console.log(name); rows = [];
  try { await run(); } catch (error) { ok("the group ran to its end", false, String(error).split("\n").slice(0, 4).join(" | ")); }
  report.groups[name] = { at: new Date().toISOString(), passed: rows.filter((r) => r.pass).length, total: rows.length, rows };
  report.browser = "Chromium 158.0.8127.0, headless, SwiftShader software WebGL"; report.viewports = SIZE;
  writeFileSync(FILE, `${JSON.stringify(report, null, 1)}\n`);
}
console.log(Object.entries(report.groups).map(([n, g]) => `${n} ${g.passed}/${g.total}`).join("  "));
process.exit(Object.values(report.groups).every((g) => g.passed === g.total) ? 0 : 1);
