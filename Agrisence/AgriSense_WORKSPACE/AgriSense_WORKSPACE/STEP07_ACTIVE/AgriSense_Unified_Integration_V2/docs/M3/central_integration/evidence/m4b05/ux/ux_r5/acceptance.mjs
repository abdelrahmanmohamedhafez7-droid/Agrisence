/**
 * UX-R5: one short browser pass over plant health, alerts, irrigation and ventilation, on the built
 * app, the bridge and the real farm service with a throwaway farm. No recording, no screenshots.
 *
 *   real      the farm service's own answer
 *   failure   a request made to fail on purpose
 *
 *   ORIGIN UX_OWNER UX_PASSWORD UX_CHROMIUM UX_LIBS UX_FONTS LEAF   (never printed; LEAF is a synthetic JPEG)
 *   node acceptance.mjs <result folder> [group,group]
 */
import { createRequire } from "node:module";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
const HERE = path.dirname(fileURLToPath(import.meta.url));
const { chromium } = createRequire(path.resolve(HERE, "../../../../../../../user_web/package.json"))("playwright");
const { ORIGIN = "http://127.0.0.1:8098", UX_OWNER, UX_PASSWORD, UX_CHROMIUM, UX_LIBS, UX_FONTS, LEAF } = process.env;
const OUT = path.resolve(process.argv[2] ?? path.join(HERE, "results")), ONLY = process.argv[3]?.split(",");
mkdirSync(OUT, { recursive: true });
const FILE = path.join(OUT, "browser.json");
const report = ONLY && existsSync(FILE) ? JSON.parse(readFileSync(FILE, "utf8")) : { groups: {} };
let rows = [];
const ok = (from, name, pass, detail) => { rows.push({ from, name, pass: Boolean(pass), ...(pass || detail === undefined ? {} : { detail }) }); console.log(pass ? "  ok  " : "  FAIL", `[${from}]`, name, pass ? "" : JSON.stringify(detail)?.slice(0, 900)); };
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const launch = (webgl = false) => chromium.launch({ executablePath: UX_CHROMIUM,
  env: { ...process.env, LD_LIBRARY_PATH: UX_LIBS, FONTCONFIG_PATH: UX_FONTS, FONTCONFIG_FILE: `${UX_FONTS}/fonts.conf` },
  args: ["--no-sandbox", "--disable-dev-shm-usage", ...(webgl ? ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] : ["--disable-gpu", "--disable-3d-apis"])] });

async function open(browser, { lang = "en", theme = "light", size = [1366, 900], plot = "plot-1", user = UX_OWNER, reduced = false } = {}) {
  const context = await browser.newContext({ viewport: { width: size[0], height: size[1] }, reducedMotion: reduced ? "reduce" : "no-preference" });
  await context.addInitScript(([l, t, s]) => { if (localStorage.getItem("agrisense.notebook.locale")) return;
    localStorage.setItem("agrisense.notebook.locale", l); localStorage.setItem("agrisense.notebook.theme", t); localStorage.setItem("agrisense.notebook.scope", JSON.stringify(s)); },
  [lang, theme, { farm: "farm-a", plot }]);
  const head = { "x-notebook-request": "1", origin: ORIGIN };
  const r = await context.request.post(`${ORIGIN}/api/bff/session`, { data: { username: user, password: UX_PASSWORD }, headers: head });
  if (r.status() !== 200) throw new Error(`sign-in answered ${r.status()}`);
  const page = await context.newPage(), seen = { errors: [], writes: [] };
  page.on("pageerror", (e) => seen.errors.push(String(e).slice(0, 200)));
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) seen.errors.push(m.text().slice(0, 200)); });
  page.on("request", (q) => { const p = q.url().split("/api/bff")[1]; if (p && q.method() !== "GET") seen.writes.push(p); });
  const s = { context, page, seen,
    go: async (to) => { await page.goto(ORIGIN + to); await page.waitForSelector("main h1"); await wait(900); },
    text: () => page.locator("main").innerText(),
    press: async (action) => { await page.locator(`[data-action="${action}"]`).click(); await wait(500); },
    has: (action) => page.locator(`[data-action="${action}"]`).count().then((n) => n > 0),
    scene: (name) => page.locator(".scene").first().getAttribute(`data-${name}`),
    get: (p) => context.request.get(`${ORIGIN}/api/bff${p}`, { headers: head }).then((a) => a.json()),
    until: async (test, ms = 15000) => { const end = Date.now() + ms; while (Date.now() < end) { if (await test()) return true; await wait(200); } return false; } };
  return s;
}
const inspect = (s) => s.page.evaluate(() => {
  const main = document.querySelector("main"), text = main.innerText;
  return { over: document.documentElement.scrollWidth - innerWidth, dir: document.documentElement.dir, canvases: document.querySelectorAll("canvas").length,
    small: [...main.querySelectorAll("button, select, input:not([type=file]):not([type=checkbox])")].filter((e) => e.offsetParent && e.offsetHeight < 32).map((e) => (e.textContent || e.id).slice(0, 30)),
    unnamed: [...main.querySelectorAll("button, select, input:not([type=file])")].filter((e) => e.offsetParent && !(e.textContent.trim() || e.getAttribute("aria-label") || e.labels?.length)).length,
    raw: [...new Set(text.match(/\b[a-z0-9]+_[a-z0-9_]+\b|\b[A-Z]{2,}_[A-Z_]+\b|\/api\/\S*|\bplot-\d\b|\bfarm-a\b|\bG0[1-4]\b|undefined|\bNaN\b|\[object/g) ?? [])] };
});
/** Text that is cut off, runs out of its box, or lies on other text. A picture is not needed to see that. */
const layout = (s) => s.page.evaluate(() => {
  const main = document.querySelector("main"), out = [];
  const shown = (e) => e.offsetParent && !e.closest(".sr-only") && getComputedStyle(e).visibility !== "hidden";
  for (const e of main.querySelectorAll("h1,h2,h3,p,dt,dd,button,label,.track li,.pill,.scene-facts li,summary")) {
    if (!shown(e)) continue;
    if (e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).display !== "inline") out.push(["wide", e.textContent.trim().slice(0, 40), e.scrollWidth - e.clientWidth]);
    const box = e.getBoundingClientRect(); if (box.width && (box.left < -1 || box.right > innerWidth + 1)) out.push(["off screen", e.textContent.trim().slice(0, 40)]);
  }
  const blocks = [...main.querySelectorAll(".scene, .card, .verdict, .alert, .alert-counts, .notice, .place-facts, .seg, .leaf-stage, .leaf-side")].filter(shown);
  for (const [i, x] of blocks.entries()) for (const y of blocks.slice(i + 1)) {
    if (x.contains(y) || y.contains(x)) continue;
    const p = x.getBoundingClientRect(), q = y.getBoundingClientRect();
    if (Math.min(p.right, q.right) - Math.max(p.left, q.left) > 2 && Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top) > 2) out.push(["overlap", x.className, y.className]);
  }
  return out;
});
const fine = (seen, dir = "ltr") => seen.over <= 0 && !seen.raw.length && !seen.small.length && !seen.unnamed && seen.dir === dir && seen.canvases <= 1;
const PAGES = ["/camera", "/alerts", "/irrigation", "/ventilation"];

const GROUPS = {
  async camera(browser) {
    const s = await open(browser), { page } = s;
    await s.go("/camera");
    ok("real", "opening the page sends nothing", s.seen.writes.length === 0, s.seen.writes);
    const ways = page.locator(".leaf-way button");
    ok("real", "the quick check and the photo request are two choices", await ways.count() === 2 && /not kept/i.test(await s.text()));
    await page.locator("#camera-file").setInputFiles(LEAF); await wait(500);
    ok("real", "an uploaded picture is not called a farm photo", /no farm camera took it/i.test(await s.text()));
    ok("real", "choosing a picture sends nothing", s.seen.writes.length === 0, s.seen.writes);
    const kept = (await s.get("/captures?farm=farm-a&plot=plot-1&limit=50")).captures.length;
    await s.press("send-leaf"); await page.waitForSelector(".leaf .verdict", { timeout: 60000 });
    const quick = await page.locator(".leaf .verdict").innerText();
    ok("real", "without a model runtime the quick check says so and shows no result", /model/i.test(quick) && !/closest match|healthy|%/i.test(quick) && !/torch|module/i.test(quick), quick);
    ok("real", "the quick check stored nothing", (await s.get("/captures?farm=farm-a&plot=plot-1&limit=50")).captures.length === kept);
    if (await ways.nth(1).isEnabled()) {
      await ways.nth(1).click(); await wait(300);
      await s.press("send-leaf"); await page.waitForSelector(".leaf .verdict", { timeout: 60000 }); await wait(500);
      const states = await page.locator(".leaf .track li").evaluateAll((list) => list.map((e) => e.dataset.state));
      const said = await page.locator(".leaf .verdict").innerText();
      ok("real", "the requested photo is saved, its check has no result, and the two are shown apart", states[0] === "done" && states[2] === "next" && !/closest match|%/i.test(said), { states, said });
      ok("real", "the farm holds the photo once", (await s.get("/captures?farm=farm-a&plot=plot-1&limit=50")).captures.length === kept + 1);
    } else ok("real", "a photo request was open for the run", false, "none open");
    await s.context.close();
    const none = await open(browser, { plot: "plot-3" });
    await none.go("/camera");
    ok("real", "a crop without a model is refused before a photo is chosen", /no photo check for garlic/i.test(await none.text()) && await none.page.locator("#camera-file").count() === 0, (await none.text()).slice(0, 300));
    ok("real", "no page error", !s.seen.errors.length && !none.seen.errors.length, [s.seen.errors, none.seen.errors]);
    await none.context.close();
  },
  async alerts(browser) {
    const s = await open(browser), { page } = s, rowsNow = async () => (await s.get("/alerts?farm=farm-a&plot=plot-1")).alerts;
    await s.go("/alerts");
    const before = await rowsNow();
    ok("real", "every alert of the plot is shown and none is added", await page.locator(".alert").count() === before.length && before.length > 0, before.length);
    ok("real", "it says that no message is sent", /no messages are sent/i.test(await s.text()));
    ok("real", "opening the page sends nothing", s.seen.writes.length === 0, s.seen.writes);
    await s.press("sync-alerts"); await s.until(async () => /nothing new|new alerts/i.test(await s.text()));
    const after = await rowsNow();
    ok("real", "a check answers in words, and new alerts are counted only when they exist", /New alerts: (\d+)/.test(await s.text()) ? Number((await s.text()).match(/New alerts: (\d+)/)[1]) === after.length - before.length : after.length === before.length, { before: before.length, after: after.length });
    const fresh = page.locator('.alert[data-state="ACTIVE"]').first();
    if (await fresh.count()) {
      await fresh.getByRole("button", { name: "I have seen it" }).click();
      ok("real", "acknowledging says that nothing is solved", await s.until(async () => /marked as seen\. the problem itself is not solved/i.test(await s.text())));
      ok("real", "the farm holds it as acknowledged, not resolved", (await rowsNow()).filter((row) => row.state === "ACKNOWLEDGED").length === after.filter((row) => row.state === "ACKNOWLEDGED").length + 1);
    }
    await page.getByRole("button", { name: "Ask the farm to close it" }).first().click();
    ok("real", "closing without a recorded end is refused in words, and it stays open", await s.until(async () => /its records do not show yet that the problem ended/i.test(await s.text())) && (await rowsNow()).every((row) => row.state !== "RESOLVED"));
    ok("real", "no page error", !s.seen.errors.length, s.seen.errors);
    await s.context.close();
    const empty = await open(browser, { plot: "plot-5" });
    await empty.go("/alerts");
    ok("real", "a plot without alerts says there is none", /no alert for this place/i.test(await empty.text()));
    await empty.context.close();
    const viewer = await open(browser, { user: "viewer.house1" });
    await viewer.go("/alerts");
    ok("real", "a viewer reads the alerts and is offered no act", /not act on them/i.test(await viewer.text()) && await viewer.page.locator(".alert").count() > 0 && await viewer.page.getByRole("button", { name: /i have seen it|look for new|close it/i }).count() === 0);
    await viewer.context.close();
  },
  async irrigation(browser) {
    const s = await open(browser), { page } = s;
    const fill = async (values) => { for (const [id, value] of Object.entries(values)) { const e = page.locator(`#${id}`); if (await e.evaluate((x) => x.tagName === "SELECT")) await e.selectOption(value); else await e.fill(value); } };
    await s.go("/irrigation");
    await page.evaluate(() => document.querySelectorAll("main details").forEach((d) => d.setAttribute("open", "")));
    await s.until(async () => await page.locator("#irr-medium option").count() > 1);
    await s.until(async () => await page.locator("#irr-stage option").count() > 1);
    await fill({ "irr-stage": "vegetative", "irr-medium": "mineral_soil", "irr-tank": "80", "irr-dose": "150", "irr-max-run": "20" });
    ok("real", "nothing is asked before the button", s.seen.writes.length === 0, s.seen.writes);
    // After a watering the farm wants to see the soil rise, so a wetter number may be needed on this farm.
    for (const moisture of [25, 26, 27, 28, 29]) {
      await fill({ "irr-moisture": String(moisture) }); await s.press("irrigation-advice");
      if (await s.until(() => s.has("irrigation-run"), 3000)) break;
    }
    ok("real", "the smaller amount is shown beside the one that was asked for", /you asked for 150 ml\. the farm allows 35 ml/i.test(await s.text()), (await s.text()).slice(0, 900));
    await s.press("irrigation-run"); await s.until(() => s.has("pump-acknowledge"));
    ok("real", "allowed is not running: no water in the picture", await s.scene("water") === null);
    await s.press("pump-acknowledge"); await s.until(() => s.has("pump-start"));
    ok("real", "ready is not running: no water in the picture", await s.scene("water") === null);
    await s.press("pump-start"); await s.until(() => s.has("pump-stop"));
    ok("real", "water shows once the farm says that the pump runs", await s.until(async () => await s.scene("water") === "true"));
    await wait(16800);
    await s.press("pump-stop"); await s.until(() => s.has("pump-confirm"));
    ok("real", "water stops when the farm records the stop", await s.until(async () => await s.scene("water") === null));
    ok("real", "a stop is not a delivery: the amount is still empty", await page.locator("#pump-delivered").inputValue() === "" && await page.locator('[data-action="pump-confirm"]').isDisabled());
    await fill({ "pump-delivered": "150" });
    ok("real", "more than the allowed amount cannot be recorded", await page.locator('[data-action="pump-confirm"]').isDisabled());
    await fill({ "pump-delivered": "31" }); await s.press("pump-confirm");
    ok("real", "the recorded amount says that it was typed", await s.until(async () => /typed in by a person\. no flow meter measured it/i.test(await s.text())));
    const held = await s.get("/irrigation/status?farm=farm-a&plot=plot-1");
    ok("real", "the farm holds 31 ml of the 35 ml it allowed, as a simulation", held.lastOperation.deliveredMl === 31 && held.lastOperation.reservedMl === 35 && held.lastOperation.simulated === true && held.physicalPumpCommand === false, held.lastOperation);
    ok("real", "no page error", !s.seen.errors.length, s.seen.errors);
    await s.context.close();
    for (const plot of ["plot-2", "plot-3"]) {
      const none = await open(browser, { plot }); await none.go("/irrigation");
      ok("real", `${plot}: a crop the farm gives no advice for gets that answer, not a form`, /no advice for this crop here/i.test(await none.text()) && !(await none.has("irrigation-advice")), (await none.text()).slice(0, 400));
      await none.context.close();
    }
    const viewer = await open(browser, { user: "viewer.house1" });
    await viewer.go("/irrigation");
    ok("real", "a viewer sees the record and no action", /but not ask for advice/i.test(await viewer.text()) && !(await viewer.has("irrigation-advice")) && /recorded today/i.test(await viewer.text()));
    await viewer.context.close();
  },
  async ventilation(browser) {
    const s = await open(browser), { page } = s, at = async (w) => (await s.get(`/ventilation/status?farm=farm-a&plot=plot-1&window=${w}`)).state.reportedState;
    const start = { a: await at("a"), b: await at("b") }, goal = start.b === "open" ? "closed" : "open";
    await s.go("/ventilation");
    ok("real", "the picture shows each window where the farm has it", await s.until(async () => await s.scene("window-a") === start.a && await s.scene("window-b") === start.b), start);
    await page.locator('[data-window="b"]').first().click(); await wait(600);
    await page.locator("#vent-stage").selectOption("vegetative"); await page.locator("#vent-hazard").selectOption("clear");
    const air = goal === "open" ? ["33", "60", "22", "45"] : ["15", "70", "10", "60"];
    for (const [index, id] of ["vent-air-t", "vent-air-rh", "vent-out-t", "vent-out-rh"].entries()) await page.locator(`#${id}`).fill(air[index]);
    await s.press("vent-evaluate"); const may = await s.until(() => s.has("vent-open"), 8000);
    ok("real", "advice alone moves nothing", await s.scene("window-b") === start.b);
    if (!may) { ok("real", "window B could be moved in this run", false, (await s.text()).slice(0, 700)); }
    else {
      await s.press("vent-open"); await s.until(() => s.has("vent-acknowledge"));
      ok("real", "asked for is not moved", await s.scene("window-b") === start.b);
      await s.press("vent-acknowledge"); await s.until(() => s.has("vent-start"));
      await s.press("vent-start"); await s.until(() => s.has("vent-pending"));
      ok("real", "a moving window stands nowhere in the picture, and the other one is untouched", await s.until(async () => await s.scene("window-b") === "unknown") && await s.scene("window-a") === start.a);
      await s.press("vent-pending"); await s.until(() => s.has("vent-confirm"));
      ok("real", "a stop without a report confirms nothing", await s.scene("window-b") === "unknown" && await page.locator('[data-action="vent-confirm"]').isDisabled());
      await page.locator("#vent-reported").selectOption(goal); await s.press("vent-confirm");
      ok("real", "the picture moves when the farm records the position", await s.until(async () => await s.scene("window-b") === goal));
      ok("real", "the farm holds window B there and window A where it was", await at("b") === goal && await at("a") === start.a);
      await page.locator("#vent-air-t").fill(goal === "open" ? "15" : "33"); await s.press("vent-evaluate");
      await s.until(async () => /must not move now/i.test(await s.text()), 8000);
      ok("real", "the farm holds the window for its rest time, and no movement is offered", !(await s.has("vent-open")) && /must not move now/i.test(await s.text()), (await s.text()).slice(0, 700));
    }
    ok("real", "no page error", !s.seen.errors.length, s.seen.errors);
    // An answer that is lost on the way back.
    await page.route("**/api/bff/ventilation/status**", (route) => route.abort());
    await s.go("/ventilation");
    ok("failure", "without an answer no window is drawn open or closed", await s.scene("window-a") === "unknown" && await s.scene("window-b") === "unknown");
    await s.context.close();
    const field = await open(browser, { plot: "plot-2" });
    await field.go("/ventilation");
    ok("real", "an open field has no roof windows and no picture of any", /open field/i.test(await field.text()) && await field.page.locator("[data-window-a]").count() === 0);
    await field.context.close();
  },
  async look(browser) {
    for (const [lang, theme, size, name] of [["en", "light", [1366, 900], "English, light, desktop"], ["ar", "dark", [1366, 900], "Arabic, dark, desktop"], ["ar", "light", [390, 844], "Arabic, light, phone"], ["en", "dark", [390, 844], "English, dark, phone"]]) {
      const s = await open(browser, { lang, theme, size });
      for (const to of PAGES) {
        await s.go(to);
        await s.page.evaluate(() => document.querySelectorAll("main details").forEach((d) => d.setAttribute("open", ""))); await wait(200);
        const seen = await inspect(s);
        ok("real", `${name} ${to}: fits, names every control, prints no code`, fine(seen, lang === "ar" ? "rtl" : "ltr"), seen);
        const cut = await layout(s); ok("real", `${name} ${to}: no text is cut off and no block lies on another`, cut.length === 0, cut);
        if (lang === "ar") { const latin = (await s.text()).split("\n").filter((line) => /[a-z]{4,}/i.test(line) && !/House 1|North field|JPEG/.test(line)); ok("real", `${name} ${to}: no English sentence`, latin.length === 0, latin); }
      }
      ok("real", `${name}: no page error`, !s.seen.errors.length, s.seen.errors);
      await s.context.close();
    }
    // The farm explains an answer in technical English. A farmer reads it in the page's own language.
    for (const lang of ["en", "ar"]) {
      const said = await open(browser, { lang, size: [390, 844] });
      await said.go("/ventilation"); await said.page.locator("#vent-stage").selectOption("vegetative"); await said.page.locator("#vent-hazard").selectOption("clear");
      for (const [id, value] of [["vent-air-t", "33"], ["vent-air-rh", "60"], ["vent-out-t", "22"], ["vent-out-rh", "45"]]) await said.page.locator(`#${id}`).fill(value);
      await said.press("vent-evaluate"); await said.page.waitForSelector(".verdict");
      const vent = await inspect(said), cutVent = await layout(said), ventWords = await said.page.locator(".verdict").last().innerText();
      ok("real", `${lang} phone, ventilation answer: plain words, says that it is partial, fits`, fine(vent, lang === "ar" ? "rtl" : "ltr") && !cutVent.length && !/PPFD|Reading object|frozen/.test(ventWords) && /CO₂|ثاني أكسيد/.test(ventWords) && (lang === "en" || !/[a-z]{4,}/i.test(ventWords)), { vent, cutVent, ventWords });
      // Window A is open. A cold house asks to close it, and bad weather forbids that.
      await said.page.locator("#vent-air-t").fill("15"); await said.page.locator("#vent-out-t").fill("10"); await said.page.locator("#vent-hazard").selectOption("adverse");
      await said.press("vent-evaluate"); await said.until(async () => /weather outside is bad|الطقس في الخارج سيئ/.test(await said.text()), 6000);
      ok("real", `${lang} phone, bad weather: the refusal is said in words and no movement is offered`, /weather outside is bad|الطقس في الخارج سيئ/.test(await said.text()) && !(await said.has("vent-open")), (await said.text()).slice(0, 600));
      await said.go("/irrigation"); await said.page.evaluate(() => document.querySelectorAll("main details").forEach((d) => d.setAttribute("open", "")));
      await said.until(async () => await said.page.locator("#irr-stage option").count() > 1 && await said.page.locator("#irr-medium option").count() > 1);
      await said.page.locator("#irr-stage").selectOption("vegetative"); await said.page.locator("#irr-medium").selectOption("mineral_soil");
      for (const [id, value] of [["irr-moisture", "25"], ["irr-tank", "80"], ["irr-dose", "150"], ["irr-max-run", "20"]]) await said.page.locator(`#${id}`).fill(value);
      await said.press("irrigation-advice"); await said.until(async () => await said.page.locator(".verdict h2:focus").count() > 0);
      const water = await inspect(said), cutWater = await layout(said), waterWords = await said.page.locator(".verdict").last().innerText();
      ok("real", `${lang} phone, irrigation answer: plain words, fits`, fine(water, lang === "ar" ? "rtl" : "ltr") && !cutWater.length && (lang === "en" || !/[a-z]{4,}/i.test(waterWords)), { water, cutWater, waterWords });
      await said.context.close();
    }
    const s = await open(browser); await s.go("/alerts");
    await s.page.locator("main h1").click(); let reached = false;
    for (let i = 0; i < 25 && !reached; i += 1) { await s.page.keyboard.press("Tab"); reached = await s.page.evaluate(() => { const e = document.activeElement; return Boolean(e?.closest("main")) && e.tagName === "BUTTON" && getComputedStyle(e).outlineStyle !== "none"; }); }
    ok("real", "the keyboard reaches an action and the focus is visible", reached);
    await s.context.close();
  },
  async picture(browser) {
    const reduced = await open(browser, { reduced: true }); await reduced.go("/ventilation");
    ok("real", "with reduced motion the picture is still, and the windows are in words", await reduced.scene("scene") === "still" && /Window A/.test(await reduced.page.locator(".scene-facts").innerText()));
    await reduced.context.close();
    const plain = await open(browser); await plain.go("/irrigation"); await wait(1500);
    ok("real", "without WebGL the still picture stays and says why", await plain.scene("scene") === "still" && await plain.scene("still-reason") === "unsupported");
    await plain.context.close();
    const gl = await launch(true);
    try {
      const s = await open(gl); await s.go("/ventilation");
      ok("real", "with WebGL (software rendering) the live model starts", await s.until(async () => await s.scene("scene") === "live", 40000), await s.scene("scene"));
      // This page may still count a frame that was already under way, so the count is read twice after the scroll.
      const frames = () => s.scene("nothing").then(() => s.page.locator(".scene-box").first().getAttribute("data-frames"));
      await s.page.evaluate(() => { const b = document.createElement("div"); b.style.height = "4000px"; document.querySelector("main").append(b); scrollTo(0, 4000); }); await wait(2500);
      const one = await frames(); await wait(2500); const two = await frames();
      ok("real", "it stops drawing when it is scrolled away", one !== null && one === two, { one, two });
      await s.page.evaluate(() => scrollTo(0, 0)); await wait(400);
      await s.page.evaluate(() => document.querySelector(".scene canvas").getContext("webgl2")?.getExtension("WEBGL_lose_context")?.loseContext());
      ok("failure", "a lost graphics context falls back to the still picture", await s.until(async () => await s.scene("still-reason") === "lost", 8000), await s.scene("scene"));
      ok("real", "no page error", !s.seen.errors.length, s.seen.errors);
      await s.context.close();
    } finally { await gl.close(); }
  }
};

const browser = await launch();
try {
  for (const [name, run] of Object.entries(GROUPS)) {
    if (ONLY && !ONLY.includes(name)) continue;
    rows = []; console.log(name);
    try { await run(browser); } catch (error) { ok("real", `${name} ran to its end`, false, String(error).slice(0, 500)); }
    report.groups[name] = rows;
  }
} finally { await browser.close(); }
const all = Object.values(report.groups).flat();
report.summary = { passed: all.filter((row) => row.pass).length, total: all.length, real: all.filter((row) => row.from === "real").length, failure: all.filter((row) => row.from === "failure").length };
writeFileSync(FILE, `${JSON.stringify(report, null, 1)}\n`);
console.log(JSON.stringify(report.summary));
