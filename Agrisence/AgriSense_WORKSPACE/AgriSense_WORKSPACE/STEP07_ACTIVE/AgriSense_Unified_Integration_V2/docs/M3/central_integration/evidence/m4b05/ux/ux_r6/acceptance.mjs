/**
 * UX-R6: one browser pass over reports, history, live state and the simulation lab, on the built
 * app, the bridge and the real farm service with a throwaway farm. No recording, no screenshots.
 *
 *   real      the farm service's own answer
 *   failure   a request made to fail, or held back, on purpose
 *
 *   ORIGIN UX_OWNER UX_PASSWORD UX_CHROMIUM UX_LIBS UX_FONTS   (never printed)
 *   PDFS      a scratch folder for the printed reports, which inspect_pdf.py reads and nobody commits
 *   node acceptance.mjs <result folder> [group,group]
 */
import { createRequire } from "node:module";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
const HERE = path.dirname(fileURLToPath(import.meta.url));
const { chromium } = createRequire(path.resolve(HERE, "../../../../../../../user_web/package.json"))("playwright");
const { ORIGIN = "http://127.0.0.1:8098", UX_OWNER, UX_PASSWORD, UX_CHROMIUM, UX_LIBS, UX_FONTS, LEAF, PDFS } = process.env;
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
const PAGES = ["/reports", "/history", "/irrigation", "/ventilation", "/simulation"];
const HOME = "farm=farm-a&plot=plot-1";
const head = { "x-notebook-request": "1", origin: ORIGIN };
const post = (s, p, data) => s.context.request.post(`${ORIGIN}/api/bff${p}`, { data, headers: head }).then(async (a) => ({ status: a.status(), body: await a.json().catch(() => null) }));
const settled = (s) => s.until(async () => await s.page.locator("article.report, .history-item, .panel--empty").count() > 0, 25000);

const GROUPS = {
  /** More waterings than a screen lists: opened and cancelled before the practice pump ran. */
  async seed(browser) {
    const s = await open(browser), before = (await s.get(`/irrigation/status?${HOME}&rows=200`)).operationCount;
    let made = 0, last = null;
    for (let i = 0; i < 12 && before + made < 9; i += 1) {
      const opened = last = await post(s, "/irrigation/simulation", { farm: "farm-a", plot: "plot-1", stage: "vegetative", medium: "mineral_soil", moistureMethod: "capacitive_calibrated",
        moisturePct: 25, doseMl: 150, tankLevelPct: 80, maxDailyMl: 400, maxCycleMl: 300, maxRunS: 20, flowMlPerMin: 105 });
      if (!opened.body?.operation) break;
      const ended = await post(s, "/irrigation/simulation/transition", { farm: "farm-a", plot: "plot-1", operationId: opened.body.operation.operationId, eventType: "cancel" });
      if (ended.status >= 300) { last = ended; break; }
      made += 1;
    }
    const all = await s.get(`/irrigation/status?${HOME}&rows=200`), few = await s.get(`/irrigation/status?${HOME}`);
    ok("real", "the farm holds more waterings than a screen lists", all.operationCount > 6, { before, made, last });
    ok("real", "a screen gets six, a report gets all of them, and both know how many there are", few.history.length === 6 && all.history.length === all.operationCount && few.operationCount === all.operationCount);
    for (const wrong of ["0", "201", "abc"]) ok("real", `rows=${wrong} is refused`, (await s.context.request.get(`${ORIGIN}/api/bff/irrigation/status?${HOME}&rows=${wrong}`, { headers: head })).status() === 400);
    await s.context.close();
  },
  async report(browser) {
    const s = await open(browser), { page } = s;
    await s.go("/reports"); await settled(s);
    const paper = () => page.locator("article.report").innerText(), all = await s.get(`/irrigation/status?${HOME}&rows=200`);
    ok("real", "the document says its plot, period, season and when it was read", /House 1/.test(await paper()) && /Period: /.test(await paper()) && /Crop season: /.test(await paper()) && /Read from the farm on/.test(await paper()), (await paper()).slice(0, 600));
    ok("real", "a complete reading is called complete, and nothing is listed as missing", /Every part of this report was read/.test(await paper()) && await page.locator(".report-gaps").count() === 0, (await paper()).slice(0, 900));
    const rows = await page.locator("article.report .report-table").evaluateAll((t) => t.map((x) => [x.querySelector("th").textContent, x.querySelectorAll("tbody tr").length]));
    ok("real", "every watering of the period is there, not only the newest six", rows.some(([, n]) => n === all.operationCount), { rows, count: all.operationCount });
    ok("real", "example readings are called example data", /example data, not measurements/.test(await paper()) && /Demonstration data \(synthetic\)/.test(await paper()));
    ok("real", "each measured value has its own chart, with a unit and a description", await page.locator("svg.report-chart[aria-label]").count() >= 4);
    ok("real", "asked, allowed, reserved, recorded and uncertain are separate columns", (await page.locator("article.report thead").allInnerTexts()).some((t) => ["Asked for", "Allowed by the farm", "Reserved", "Recorded", "Uncertain"].every((w) => t.includes(w))));
    await page.getByRole("button", { name: "Last 24 hours" }).click(); await settled(s);
    ok("real", "the address keeps the choice", /period=24h/.test(page.url()));
    await page.reload(); await settled(s);
    ok("real", "a reload asks for the same period", await page.getByRole("button", { name: "Last 24 hours" }).getAttribute("aria-pressed") === "true");
    await page.getByRole("button", { name: "Choose dates" }).click();
    await page.getByLabel("First day").fill("2020-01-01"); await page.getByRole("button", { name: "Show these days" }).click();
    ok("real", "a range that is too long is refused in words", /31 days or fewer/.test(await s.text()));
    const day = (back) => new Date(Date.now() - back * 864e5).toISOString().slice(0, 10);
    await page.getByLabel("First day").fill(day(5)); await page.getByLabel("Last day").fill(day(3)); await page.getByRole("button", { name: "Show these days" }).click();
    await s.until(async () => await page.locator("article.report").count() > 0 && !/This is where the windows stood/.test(await paper()), 20000);
    ok("real", "days that are over say nothing about how things stand now", !/Practice water on|This is where the windows stood/.test(await paper()) && /No watering was recorded/.test(await paper()), (await paper()).slice(0, 700));
    ok("real", "no write was made", s.seen.writes.length === 0, s.seen.writes);
    ok("real", "no page error", !s.seen.errors.length, s.seen.errors);
    // One part that fails, and one that is refused.
    await page.route("**/api/bff/captures**", (route) => route.fulfill({ status: 503, body: "{}" })); await page.route("**/api/bff/alerts?**", (route) => route.fulfill({ status: 403, body: "{}" }));
    await page.goto(`${ORIGIN}/reports?period=24h`); await settled(s);
    ok("failure", "the paper names what is missing and does not call itself complete", /Leaf photos: could not be read/.test(await paper()) && /Alerts: your account may not read it/.test(await paper()) && !/Every part of this report was read/.test(await paper()), (await paper()).slice(0, 900));
    ok("failure", "the other parts are still there", /Relative humidity/.test(await paper()) && /Window A/.test(await paper()));
    await page.unroute("**/api/bff/captures**"); await page.unroute("**/api/bff/alerts?**");
    // House 1, the open field, House 1 again: the first answer arrives last.
    let let1; const gate = new Promise((go) => { let1 = go; }); let held = 0;
    await page.route(/irrigation\/status.*plot=plot-1/, async (route) => { if (held++ === 0) await gate; await route.continue(); });
    await page.goto(`${ORIGIN}/reports?period=24h`); await page.waitForSelector("main h1"); await wait(600);
    const names = []; page.on("console", () => {});
    await page.evaluate(() => { window.__seen = []; new MutationObserver(() => { const p = document.querySelector(".report-place")?.textContent; if (p && window.__seen.at(-1) !== p) window.__seen.push(p); }).observe(document.querySelector("main"), { subtree: true, childList: true, characterData: true }); });
    const selects = page.locator(".scope-selector select, .topbar select"); const n = await selects.count();
    if (n) { const last = selects.nth(n - 1), values = await last.locator("option").evaluateAll((all) => all.map((e) => e.value)); await last.selectOption(values.find((v) => v.includes("plot-2"))); }
    await s.until(async () => await page.locator("article.report").count() > 0, 20000); let1(); await wait(1500);
    names.push(...await page.evaluate(() => window.__seen));
    ok("failure", "a late answer for the plot that was left changes nothing", n > 0 && names.length === 1 && !/House 1/.test(names[0]), { n, names, held });
    ok("failure", "an open field has no roof windows in its report", /open field plot, so it has no roof windows/.test(await paper()));
    await s.context.close();
    const viewer = await open(browser, { user: "viewer.house1" });
    await viewer.go("/reports"); await settled(viewer);
    ok("real", "a viewer reads the same report", /House 1/.test(await viewer.text()) && /Every part of this report was read/.test(await viewer.text()), (await viewer.text()).slice(0, 500));
    ok("real", "a viewer who asks for another plot by hand is refused by the farm", (await viewer.context.request.get(`${ORIGIN}/api/bff/irrigation/status?farm=farm-a&plot=plot-2&rows=200`, { headers: head })).status() === 403);
    await viewer.context.close();
  },
  async history(browser) {
    const s = await open(browser), { page } = s, items = page.locator(".history-item");
    await s.go("/history"); await settled(s);
    const kinds = async () => page.locator(".history-item").evaluateAll((all) => [...new Set(all.map((e) => e.dataset.kind))]);
    ok("real", "the timeline shows several kinds of record", (await kinds()).length >= 3, await kinds());
    const times = await page.locator(".history-item time").evaluateAll((all) => all.map((e) => Date.parse(e.dateTime)));
    ok("real", "newest first", times.every((t, i) => !i || times[i - 1] >= t));
    ok("real", "it names the time zone and when it was read", /Read from the farm on .*Times are in \S+ time/.test(await s.text()), (await s.text()).slice(0, 400));
    ok("real", "every entry says how far it got and where it came from", await items.evaluateAll((all) => all.every((e) => e.dataset.stage && e.querySelector(".pill").textContent.trim() && e.querySelector(".row-meta").textContent.split(" · ").length >= 2)));
    ok("real", "past window movements are said to be missing from the farm, not absent", /no list of older movements/.test(await s.text()));
    await page.getByRole("button", { name: "Watering", exact: true }).click(); await wait(300);
    ok("real", "one kind can be shown alone", JSON.stringify(await kinds()) === '["water"]', await kinds());
    const listed = (await s.get(`/irrigation/status?${HOME}&rows=200`)).history, stages = await items.evaluateAll((all) => all.map((e) => e.dataset.stage));
    ok("real", "a cancelled watering is not called confirmed, and its unproven water stays uncertain", listed.every((row, i) => row.status !== "cancelled" || stages[i] === (row.uncertainMl > 0 ? "uncertain" : "cancelled")), { stages, listed: listed.map((row) => [row.status, row.uncertainMl]) });
    await page.getByRole("button", { name: "Everything" }).click();
    await page.route("**/api/bff/irrigation/status**", (route) => route.abort());
    await page.goto(`${ORIGIN}/history?period=7d`); await settled(s);
    ok("failure", "one source that is lost is named, and the others stay", /Practice watering: could not be read/.test(await s.text()) && (await kinds()).length >= 2 && !(await kinds()).includes("water"), await kinds());
    ok("real", "no write was made and no page error", !s.seen.writes.length && !s.seen.errors.length, s.seen);
    await s.context.close();
  },
  /** The browser's own print output, read afterwards by inspect_pdf.py. */
  async paper(browser) {
    for (const lang of ["en", "ar"]) for (const period of ["7d", "24h"]) {
      const s = await open(browser, { lang, theme: "dark" });
      await s.page.goto(`${ORIGIN}/reports?period=${period}`); await settled(s);
      await s.page.evaluate(() => dispatchEvent(new Event("beforeprint")));
      const title = await s.page.title();
      await s.page.pdf({ path: path.join(PDFS, `${lang}-${period}.pdf`), preferCSSPageSize: true, printBackground: true, tagged: true });
      await s.page.evaluate(() => dispatchEvent(new Event("afterprint")));
      ok("real", `${lang} ${period}: the file is named after the plot and its days, and only while printing`, /House 1/.test(title) && title !== await s.page.title(), title);
      await s.context.close();
    }
    // Sixty made-up waterings, only to see a long table go over the page.
    const long = await open(browser);
    await long.page.route("**/api/bff/irrigation/status**", async (route) => { const real = await route.fetch(), body = await real.json(), row = body.history[0];
      await route.fulfill({ response: real, json: { ...body, operationCount: 60, history: Array.from({ length: 60 }, (_, i) => ({ ...row, operationId: `long-${String(i).padStart(4, "0")}` })) } }); });
    await long.page.goto(`${ORIGIN}/reports?period=24h`); await settled(long);
    await long.page.pdf({ path: path.join(PDFS, "long-table.pdf"), preferCSSPageSize: true, printBackground: true, tagged: true });
    ok("failure", "a report with sixty waterings was printed", await long.page.locator("article.report tbody tr").count() > 60);
    await long.context.close();
  },
  /**
   * The control pages against a record that changes without them: every change below is made outside
   * the page. It needs a farm where `seed` did not run: cancelled waterings stay counted for the day.
   */
  async live() {
    const browser = await launch(true);
    try {
      const s = await open(browser), { page } = s, at = { farm: "farm-a", plot: "plot-1" };
      const verdict = () => page.locator(".verdict").first().innerText().catch(() => ""), line = () => page.locator(".control-check").innerText();
      const read = (path) => s.get(`${path}?${HOME}`), roof = (w) => s.get(`/ventilation/status?${HOME}&window=${w}`);
      await s.go("/irrigation");
      ok("real", "the page says when it was read", await s.until(async () => /Checked at \d/.test(await line())), await line());
      ok("real", "with nothing open, no water is drawn and no watering is shown", await s.scene("water") === null && await verdict() === "", await verdict());
      const first = await page.locator("[data-read-at]").getAttribute("data-read-at"); await s.press("check-plot");
      ok("real", "Check now reads again", await s.until(async () => Number(await page.locator("[data-read-at]").getAttribute("data-read-at")) > Number(first)));
      let opened = null, step = null;
      const pump = (eventType, more = {}) => post(s, "/irrigation/simulation/transition", { ...at, operationId: opened.body.operation.operationId, eventType, ...more });
      for (const moisturePct of [25, 26, 27, 28, 29]) {
        opened = await post(s, "/irrigation/simulation", { ...at, stage: "vegetative", medium: "mineral_soil", moistureMethod: "capacitive_calibrated", moisturePct, doseMl: 150, tankLevelPct: 80, maxDailyMl: 400, maxCycleMl: 300, maxRunS: 20, flowMlPerMin: 105 });
        if (opened.body?.operation) break;
      }
      ok("real", "a practice watering was opened outside the page", Boolean(opened.body?.operation), opened);
      if (opened.body?.operation) {
        ok("real", "it appears on the page by itself, and no water is drawn for it", await s.until(async () => /open/i.test(await verdict()), 20000) && await s.scene("water") === null, await verdict());
        await pump("acknowledge"); step = await pump("start", { tankLevelPct: 80 }); const began = Date.now();
        ok("real", "water is drawn only when the farm reports the run", await s.until(async () => await s.scene("water") === "true", 9000), { step, verdict: await verdict() });
        const agree = await page.evaluate(() => [document.querySelector(".scene").getAttribute("data-water"), document.querySelector(".scene-facts")?.textContent, document.querySelector(".verdict")?.innerText]);
        ok("real", "the picture and the card say the same at the same moment", agree[0] === "true" && /running/i.test(agree[1]) && /running/i.test(agree[2]), agree);
        // Farm unreachable during the run.
        await page.route("**/api/bff/irrigation/status**", (route) => route.abort());
        ok("failure", "an unreachable farm: no water drawn, the watering is unknown, the page says from when it is", await s.until(async () => await s.scene("water") === null && /could not be checked just now/.test(await line()) && /not known|unknown|cannot tell/i.test(await verdict()), 9000), { line: await line(), verdict: await verdict() });
        await page.unroute("**/api/bff/irrigation/status**"); await s.press("check-plot");
        ok("real", "the next good answer puts it back", await s.until(async () => /Checked at/.test(await line()), 5000));
        await wait(Math.max(0, 17300 - (Date.now() - began)));
        const stop = await pump("stop", { tankLevelPct: 80 });
        ok("real", "after the recorded stop no water is drawn and no amount is claimed", await s.until(async () => await s.scene("water") === null && /stopped/i.test(await verdict()), 9000), { stop, verdict: await verdict() });
        const end = await pump("confirm", { deliveredMl: 31 }); await wait(6000);
        const last = (await read("/irrigation/status")).lastOperation;
        ok("real", "the farm confirms, and the page shows that end without a reload", last.status === "confirmed" && await s.until(async () => /31/.test(await verdict()), 12000), { end, last: last.status, verdict: await verdict() });
      }
      ok("real", "the page itself sent nothing", s.seen.writes.length === 0, s.seen.writes);
      ok("real", "no page error", !s.seen.errors.length, s.seen.errors);
      await s.context.close();
    } finally { await browser.close(); }
  },
  /** Window A, moved outside the page. The farm lets it move five minutes after its position was recorded. */
  async windows() {
    const browser = await launch(true);
    try {
      const s = await open(browser), { page } = s, at = { farm: "farm-a", plot: "plot-1" };
      const verdict = () => page.locator(".verdict").first().innerText().catch(() => ""), roof = (w) => s.get(`/ventilation/status?${HOME}&window=${w}`);
      const was = { a: (await roof("a")).state.reportedState, b: (await roof("b")).state.reportedState }, goal = was.a === "open" ? "closed" : "open";
      await s.go("/ventilation");
      ok("real", "both windows are drawn where the farm has them", await s.until(async () => await s.scene("window-a") === was.a && await s.scene("window-b") === was.b), was);
      const air = goal === "open" ? { airT: 33, airRh: 60, outsideT: 22, outsideRh: 45 } : { airT: 15, airRh: 70, outsideT: 10, outsideRh: 60 };
      const asked = await post(s, "/ventilation/simulation", { ...at, window: "a", stage: "vegetative", ...air, hazard: "clear", desiredState: goal });
      ok("real", "a window movement was opened outside the page", Boolean(asked.body?.operation), asked);
      if (asked.body?.operation) {
        const vent = (eventType, more = {}) => post(s, "/ventilation/simulation/transition", { ...at, window: "a", operationId: asked.body.operation.operationId, eventType, ...more });
        ok("real", "asked for is not moved, in the picture and on the card", await s.until(async () => /window a/i.test(await verdict()), 20000) && await s.scene("window-a") === was.a, await verdict());
        await vent("acknowledge"); const start = await vent("movement_start", { ...air, hazard: "clear" });
        ok("real", "while it moves its position is not known, and window B is untouched", await s.until(async () => await s.scene("window-a") === "unknown" && /not known now/.test(await s.text()), 9000) && await s.scene("window-b") === was.b, { start, text: (await s.text()).slice(0, 900) });
        await vent("result_pending"); const end = await vent("confirm", { reportedState: goal });
        ok("real", "the confirmed position is drawn when the farm holds it", await s.until(async () => await s.scene("window-a") === goal, 9000) && (await roof("a")).state.reportedState === goal, { end });
        await page.reload(); await page.waitForSelector("main h1");
        ok("real", "a reload shows the same", await s.until(async () => await s.scene("window-a") === goal && await s.scene("window-b") === was.b));
      }
      // One window only, unreadable.
      await page.route(/ventilation\/status.*window=b/, (route) => route.abort()); await s.press("check-plot");
      ok("failure", "one window that cannot be read is unknown alone", await s.until(async () => await s.scene("window-b") === "unknown", 9000) && ["open", "closed"].includes(await s.scene("window-a")));
      await page.unroute(/ventilation\/status.*window=b/);
      // Leaving the plot while its answer is on the way.
      let free; const gate = new Promise((go) => { free = go; }); let held = 0;
      await page.route(/ventilation\/status.*plot=plot-1/, async (route) => { held += 1; await gate; await route.continue().catch(() => {}); });
      await s.press("check-plot"); await s.until(async () => held > 0);
      await page.evaluate(() => { window.__roof = []; new MutationObserver(() => { const e = document.querySelector(".scene"); if (e) window.__roof.push(`${e.getAttribute("data-window-a")}`); }).observe(document.body, { subtree: true, childList: true, attributes: true }); });
      const last = page.locator(".scope-selector select, .topbar select").last(), values = await last.locator("option").evaluateAll((all) => all.map((e) => e.value));
      await last.selectOption(values.find((v) => v.includes("plot-2"))); await s.until(async () => /open field/i.test(await s.text())); await page.evaluate(() => { window.__roof = []; }); free(); await wait(1500);
      ok("failure", "a late answer about the house is not shown on the open field", !(await page.evaluate(() => window.__roof)).some((v) => v === "open" || v === "closed"), await page.evaluate(() => [...new Set(window.__roof)]));
      ok("real", "no page error", !s.seen.errors.length, s.seen.errors);
      await s.context.close();

      const still = await open(browser, { reduced: true }); await still.go("/ventilation"); await wait(1500);
      const [scene, why] = [await still.scene("scene"), await still.scene("still-reason")];
      ok("real", "with reduced motion the picture stands still and says the same", scene !== null && ["open", "closed"].includes(await still.scene("window-a")), { scene, why });
      await still.context.close();
    } finally { await browser.close(); }
    const flat = await launch();
    try {
      const s = await open(flat); await s.go("/irrigation"); await wait(1500);
      ok("real", "without WebGL the page still gives its record and time", await s.until(async () => /Checked at/.test(await s.text())) && await s.scene("still-reason") === "unsupported", (await s.text()).slice(0, 700));
      await s.context.close();
      if (process.env.UX_VIEWER) {
        const v = await open(flat, { user: process.env.UX_VIEWER }); await v.go("/irrigation"); await wait(1200);
        ok("real", "a viewer sees the same reading and no action on the plot", /Checked at/.test(await v.text()) && !(await v.has("irrigation-advice")) && await v.has("check-plot"));
        const no = await post(v, "/irrigation/simulation", { farm: "farm-a", plot: "plot-1", stage: "vegetative", medium: "mineral_soil", moistureMethod: "capacitive_calibrated", moisturePct: 25, doseMl: 150, tankLevelPct: 80, maxDailyMl: 400, maxCycleMl: 300, maxRunS: 20, flowMlPerMin: 105 });
        ok("real", "a request a viewer sends by hand is refused by the service", no.status === 403, no.status);
        await v.context.close();
      }
    } finally { await flat.close(); }
  },
  /** The practice plot from its first setup to a finished practice. It needs a farm where setup was not completed. */
  async practice(browser) {
    const s = await open(browser), { page } = s, B = "farm=synthetic-lab&plot=bench-1", bench = { farm: "synthetic-lab", plot: "bench-1" };
    const step = (id) => page.locator(`[data-step="${id}"]`), state = (id) => step(id).getAttribute("data-state"), said = (id) => step(id).innerText();
    const home = async () => JSON.stringify([(await s.get("/farms")).farms.filter((f) => f.farm !== "synthetic-lab").map((f) => [f.farm, f.revision, f.plots.map((p) => [p.plot, p.revision])]),
      (await s.get(`/irrigation/status?${HOME}&rows=200`)).operationCount, (await s.get(`/ventilation/status?${HOME}&window=a`)).state.reportedState, (await s.get("/crop-sessions?farm=farm-a")).count]);
    const before = await home(), checks = () => page.locator("[data-open-check]").getAttribute("data-open-check");
    const run = async (id, ms = 20000) => { await page.locator(`[data-practice="${id}"]`).click(); if (await s.has("practice-agree")) await page.locator('[data-action="practice-agree"]').check(); await page.locator('[data-action="practice-run"]').click(); return s.until(() => s.has("practice-reset"), ms); };
    await s.go("/simulation");
    ok("real", "before setup the page says whether a watering is open there, and writes nothing", await s.until(async () => await checks() === "none", 8000) && s.seen.writes.length === 0, { check: await checks().catch(() => null), writes: s.seen.writes });
    ok("real", "a practice cannot start before the setup", await page.locator('[data-action="practice-run"]').isDisabled() && /Set up the practice plot above first/.test(await s.text()));
    await page.getByRole("button", { name: "Set it up" }).click();
    ok("real", "setup is confirmed by reading the farm back", await s.until(async () => /Practice plot is ready/.test(await s.text()), 15000), (await s.text()).slice(0, 900)); const settled = Date.now();

    // A watering opened outside the page, then the crop season ends: setup is incomplete with a watering open.
    const opened = await post(s, "/irrigation/simulation", { ...bench, stage: "vegetative", medium: "mineral_soil", moistureMethod: "capacitive_calibrated", moisturePct: 22, doseMl: 150, tankLevelPct: 80, maxDailyMl: 5000, maxCycleMl: 1000, maxRunS: 300, flowMlPerMin: 105 });
    const live = (await s.get(`/crop-sessions?${B}`)).cropSessions.find((row) => row.status === "ACTIVE");
    const ended = await post(s, `/crop-sessions/${live.cropSessionId}/close`, { reason: "practice check" });
    await page.reload(); await page.waitForSelector("main h1");
    ok("real", "with the setup incomplete, a watering that is open there is named, and what is missing is listed", await s.until(async () => await checks() === "open", 9000) && /A practice watering is still open/.test(await s.text()) && /Still missing:[\s\S]*No crop season is active/.test(await s.text()), { opened: opened.status, ended: ended.status, text: (await s.text()).slice(0, 1200) });
    await page.getByRole("button", { name: "Cancel this watering" }).click();
    ok("real", "it can be ended there, and the farm holds that end", await s.until(async () => /This practice watering was cancelled/.test(await s.text()), 9000) && (await s.get(`/irrigation/status?${B}`)).lastOperation.status === "cancelled", (await s.text()).slice(0, 900));
    await page.getByRole("button", { name: "Set it up" }).click();
    ok("real", "setup adds what was missing", await s.until(async () => /Practice plot is ready/.test(await s.text()), 15000));

    let from = s.seen.writes.length; await run("stale");
    ok("real", "old readings are called too old by the farm", /too old to rely on/.test(await said("soil")), await said("soil"));
    ok("real", "a practice that only asks sent no command", s.seen.writes.slice(from).every((p) => p === "/journeys"), s.seen.writes.slice(from));
    await run("missing"); ok("real", "missing readings are named, and no forecast is made up", /Not given:/.test(await said("soil")) && /needs 6 readings/.test(await said("climate")), [await said("soil"), await said("climate")]);
    await run("tank"); ok("real", "an almost empty tank: the farm withholds the water", !/%VWC|undefined/.test(await said("water")) && (await s.get(`/irrigation/status?${B}`)).lastOperation.status === "cancelled", await said("water"));
    await run("camera"); ok("real", "no camera: said as that, and the other checks ran", /No photo is recorded/.test(await said("camera")) && await state("soil") === "ok" && await state("alerts") === "ok");
    if (LEAF) {
      await page.locator('[data-practice="leaf"]').click();
      ok("real", "the leaf practice waits for a photo", await page.locator('[data-action="practice-run"]').isDisabled());
      await page.locator("#lab-frame").setInputFiles(LEAF); await run("leaf", 30000);
      ok("real", "without the model runtime nothing is said about the leaf, and the next check still runs", await state("camera") === "unavailable" && /nothing is known about this leaf/.test(await said("camera")) && await state("alerts") === "ok", [await said("camera"), await state("alerts")]);
    }
    await page.route("**/api/bff/journeys", (route) => route.abort()); await run("normal");
    ok("failure", "an unanswered check is not known, and the checks after it still run", await state("soil") === "unknown" && await state("water") === "ok" && await step("window-b").count() === 1, [await said("soil"), await state("water")]);
    await page.unroute("**/api/bff/journeys");

    await page.locator('[data-practice="dry"]').click(); await page.locator('[data-action="practice-agree"]').check(); await page.locator('[data-action="practice-run"]').click();
    const wet = await s.until(async () => /Practice pump is running/.test(await s.text()), 20000);
    ok("real", "the pump on the page runs while the farm reports the run", wet && (await s.get(`/irrigation/status?${B}`)).lastOperation.status === "simulated_running", { wet, text: (await s.text()).slice(0, 600) });
    await s.until(() => s.has("practice-reset"), 110000);
    const last = (await s.get(`/irrigation/status?${B}`)).lastOperation;
    ok("real", "dry soil: one watering, confirmed by the farm, with asked, allowed, recorded and uncertain apart", last.status === "confirmed" && /Asked for 150 ml, allowed [\d.]+ ml, recorded [\d.]+ ml/.test(await page.locator(".practice-held").innerText()), { last: last.status, held: await page.locator(".practice-held").innerText() });
    ok("real", "after it the pump is off", /Practice pump is off/.test(await s.text()));
    await wait(Math.max(0, 302000 - (Date.now() - settled)));
    const heat = await run("heat", 30000), at = async (w) => (await s.get(`/ventilation/status?${B}&window=${w}`)).state.reportedState, both = [await at("a"), await at("b")];
    ok("real", "heat: the page shows both windows where the farm has them", heat && both.every((w) => w === "open") && /Window A: open\. Window B: open\./i.test(await s.text()), { both, a: await said("window-a"), b: await said("window-b") });
    from = s.seen.writes.length; await run("heat", 30000);
    ok("real", "again at once: the farm holds the windows, and the page gives that reason", /did not move|does not need to move/.test(await said("window-a")) && !s.seen.writes.slice(from).includes("/ventilation/simulation"), [await said("window-a"), s.seen.writes.slice(from)]);
    from = s.seen.writes.length; await s.press("practice-reset");
    ok("real", "starting over clears the page and sends nothing", await page.locator(".practice-answers").count() === 0 && s.seen.writes.length === from);
    await page.reload(); await page.waitForSelector("main h1");
    ok("real", "after a reload the same records are read from the farm, and nothing starts", await s.until(async () => /confirmed/i.test(await page.locator(".practice-held").innerText().catch(() => "")), 9000) && s.seen.writes.length === from, await page.locator(".practice-held").innerText().catch(() => null));
    ok("real", "the real farm, its plots, waterings, window and seasons are as they were", await home() === before, { before, now: await home() });
    const known = /^\/(farms\/synthetic-lab(\/plots\/bench-1)?|memberships|crop-sessions|journeys|irrigation\/(advice|simulation(\/transition)?)|ventilation\/(initialize|evaluate|simulation(\/transition)?)|analysis\/direct|alerts\/sync)$/;
    ok("real", "the page used no device or reading-ingestion path", s.seen.writes.every((p) => known.test(p)), s.seen.writes.filter((p) => !known.test(p)));
    ok("real", "no page error", !s.seen.errors.length, s.seen.errors);
    await s.context.close();
    if (process.env.UX_VIEWER) {
      const v = await open(browser, { user: process.env.UX_VIEWER }); await v.go("/simulation"); await wait(800);
      ok("real", "an account that may not practice is told so and gets no practice to start", /Practice is not open for your account/.test(await v.text()) && !(await v.has("practice-run")), (await v.text()).slice(0, 500));
      const no = await post(v, "/irrigation/simulation", { ...bench, stage: "vegetative", medium: "mineral_soil", moistureMethod: "capacitive_calibrated", moisturePct: 22, doseMl: 150, tankLevelPct: 80, maxDailyMl: 5000, maxCycleMl: 1000, maxRunS: 300, flowMlPerMin: 105 });
      ok("real", "a request sent by hand from it is refused by the service", [403, 404].includes(no.status), no.status);
      await v.context.close();
    }
  },
  /** An account that holds House 1 only, asking for the open block by address, by a stored choice and by hand. */
  async scope(browser) {
    if (!process.env.UX_VIEWER) return;
    const s = await open(browser, { user: process.env.UX_VIEWER, plot: "plot-2" }), other = "farm=farm-a&plot=plot-2";
    for (const p of [`/irrigation/status?${other}`, `/captures?${other}&limit=5`, `/alerts?${other}`, `/observations?${other}&hours=24`, `/crop-sessions?${other}`]) {
      const a = await s.context.request.get(`${ORIGIN}/api/bff${p}`, { headers: head }), body = await a.json().catch(() => null);
      ok("real", `${p.split("?")[0]} of a plot this account does not hold gives no record`, a.status() >= 400 || !(body?.count || body?.alerts?.length || body?.cropSessions?.length || body?.lastOperation), { status: a.status(), body: JSON.stringify(body).slice(0, 200) });
    }
    for (const to of ["/reports", "/history", "/irrigation"]) {
      await s.go(to); await wait(2500); const text = await s.text(), names = await s.page.evaluate(() => [...document.querySelectorAll(".report-place, .place-facts dd")].map((e) => e.textContent).join(" "));
      ok("real", `${to}: a stored choice of that plot does not open it`, !/Open block|plot-2/.test(names + text), { names, text: text.slice(0, 400) });
    }
    ok("real", "no write was made", s.seen.writes.length === 0, s.seen.writes);
    await s.context.close();
  },
  async look(browser) {
    const only = process.env.LOOK?.split(",") ?? PAGES;
    for (const [lang, theme, size, name] of [["en", "light", [1366, 900], "English, light, desktop"], ["ar", "dark", [1366, 900], "Arabic, dark, desktop"], ["ar", "light", [390, 844], "Arabic, light, phone"], ["en", "dark", [390, 844], "English, dark, phone"]]) {
      const s = await open(browser, { lang, theme, size });
      for (const to of only) {
        await s.go(to); if (/report|history/.test(to)) await settled(s);
        if (to === "/simulation") { // With answers on the page, not only the choice of a practice.
          await s.until(async () => await s.page.locator(".practice-held, .setup button").count() > 0, 9000);
          if (await s.page.locator(".setup button").count()) await s.page.locator(".setup button").first().click();
          await s.until(async () => await s.page.locator(".practice-held").count() > 0, 15000);
          await s.page.locator('[data-practice="missing"]').click(); await s.press("practice-run");
          ok("real", `${name} ${to}: a practice was answered`, await s.until(() => s.has("practice-reset"), 20000));
        }
        await s.page.evaluate(() => document.querySelectorAll("main details").forEach((d) => d.setAttribute("open", ""))); await wait(300);
        const seen = await inspect(s);
        ok("real", `${name} ${to}: fits, names every control, prints no code`, fine(seen, lang === "ar" ? "rtl" : "ltr"), seen);
        const cut = await layout(s); ok("real", `${name} ${to}: no text is cut off and no block lies on another`, cut.length === 0, cut);
        if (lang === "ar") { const latin = (await s.text()).split("\n").filter((line) => /[a-z]{4,}/i.test(line) && !/House 1|North field|JPEG|Africa\/Cairo|AgriSense|PDF|…[0-9a-f]{8}/i.test(line)); ok("real", `${name} ${to}: no English sentence`, latin.length === 0, latin); }
      }
      ok("real", `${name}: no page error`, !s.seen.errors.length, s.seen.errors);
      await s.context.close();
    }
    const s = await open(browser); await s.go("/history"); await settled(s);
    await s.page.locator("main h1").click(); let reached = false;
    for (let i = 0; i < 25 && !reached; i += 1) { await s.page.keyboard.press("Tab"); reached = await s.page.evaluate(() => { const e = document.activeElement; return Boolean(e?.closest("main .period, main .history-kinds")) && getComputedStyle(e).outlineStyle !== "none"; }); }
    ok("real", "the keyboard reaches the filters and the focus is visible", reached);
    await s.context.close();
  },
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
