/**
 * UX-R7: one browser pass over the role label, the print control, the history and the practice pump,
 * on the built app, the bridge and the real farm service with a throwaway farm. Not an acceptance.
 * No recording, no screenshots. The helpers are the ones of ux_r6/acceptance.mjs.
 *
 *   real      the farm service's own answer
 *   failure   a request made to fail, held back or thrown away on purpose
 *
 *   ORIGIN UX_OWNER UX_PASSWORD UX_CHROMIUM UX_LIBS UX_FONTS   (never printed)
 *   PDFS      a scratch folder for the printed reports, which ux_r6/inspect_pdf.py reads and nobody commits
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
/** Text whose colour is too close to the plain colour behind it (WCAG AA). Text on a gradient or a picture is left out and counted. */
const contrast = (s) => s.page.evaluate(() => {
  const parse = (c) => { const n = c.match(/[\d.]+/g)?.map(Number); return n && !/color\(|oklch|lab/.test(c) ? [n[0], n[1], n[2], n[3] ?? 1] : null; };
  const lum = ([r, g, b]) => [r, g, b].map((v) => v / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)).reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
  const over = (a, b) => [0, 1, 2].map((i) => a[i] * a[3] + b[i] * (1 - a[3])).concat(1), low = []; let read = 0, skipped = 0;
  for (const e of document.querySelector("main").querySelectorAll("*")) {
    if (![...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()) || !e.offsetParent || e.closest(".sr-only, [disabled], [aria-disabled=true]")) continue;
    const layers = []; let solid = false, odd = false;
    for (let at = e; at && !solid; at = at.parentElement) { const style = getComputedStyle(at); if (style.backgroundImage !== "none") { odd = true; break; } const c = parse(style.backgroundColor); if (!c) { odd = true; break; } if (c[3] > 0) layers.push(c); solid = c[3] === 1; }
    const style = getComputedStyle(e), ink = parse(style.color);
    if (odd || !solid || !ink) { skipped += 1; continue; }
    const back = layers.reverse().reduce((under, c) => over(c, under)), a = lum(over(ink, back)), b = lum(back), ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05), px = parseFloat(style.fontSize);
    read += 1; if (ratio < (px >= 24 || (px >= 18.66 && Number(style.fontWeight) >= 700) ? 3 : 4.5)) low.push([e.textContent.trim().slice(0, 40), Number(ratio.toFixed(2))]);
  }
  return { read, skipped, low };
});
const fine = (seen, dir = "ltr") => seen.over <= 0 && !seen.raw.length && !seen.small.length && !seen.unnamed && seen.dir === dir && seen.canvases <= 1;
const head = { "x-notebook-request": "1", origin: ORIGIN };
const settled = (s) => s.until(async () => await s.page.locator("article.report, .history-item, .panel--empty, .panel--unavailable, .panel--denied").count() > 0, 25000);

const GROUPS = {
  /** An owner before and after joining the practice plot, and accounts with less. */
  async role(browser) {
    const s = await open(browser), line = async (of) => { await of.go("/settings"); await of.until(async () => await of.page.locator("[data-role-here]").count() > 0); return of.page.locator("[data-role-here]").innerText(); };
    const may = async (of) => (await of.get("/account")).scopes.filter((row) => row.farm === "*").map((row) => row.permissions.join());
    // A farm where practice is already set up has no "before".
    const fresh = (await s.get("/session")).memberships.length === 1;
    ok("real", "an owner reads Owner for the chosen plot", /^Your role on House 1 · North field: Owner$/.test(await line(s)), await line(s));
    const before = await may(s), first = (await s.get("/session")).actor.role;
    ok("real", "with one role everywhere the bridge names it", first === (fresh ? "OWNER" : null), first);
    await s.go("/simulation");
    const setUp = s.page.getByRole("button", { name: "Set it up", exact: true });
    if (await setUp.count()) await setUp.click();
    ok("real", "practice setup was done from the page", await s.until(async () => /Practice plot is ready/.test(await s.text()), 30000), (await s.text()).slice(0, 300));
    await s.page.getByRole("button", { name: "Sign out" }).first().click(); await s.page.waitForURL("**/login");
    if (await s.page.locator('[data-intent="return"]').count()) await s.page.locator('[data-intent="return"]').click();
    await s.page.locator("#login-username").fill(UX_OWNER); await s.page.locator("#login-password").fill(UX_PASSWORD); await s.page.keyboard.press("Enter");
    await s.until(async () => !s.page.url().endsWith("/login"));
    const session = await s.get("/session");
    ok("real", "after setup and a new sign-in the account holds two places, and the bridge does not guess one role", session.memberships.length === 2 && session.actor.role === null, session);
    ok("real", "the page still says Owner for the chosen plot", /: Owner$/.test(await line(s)), await line(s));
    await s.page.evaluate(() => { const kept = JSON.parse(localStorage.getItem("agrisense.notebook.scope")); localStorage.setItem("agrisense.notebook.scope", JSON.stringify({ ...kept, farm: "synthetic-lab", plot: "bench-1" })); });
    ok("real", "and Owner on the practice plot", /^Your role on Practice plot: Owner$/.test(await line(s)), await line(s));
    ok("real", "what the owner may do is the same list as before", JSON.stringify(await may(s)) === JSON.stringify(before) && before.length === 1, await may(s));
    ok("real", "no page error", !s.seen.errors.length, s.seen.errors); await s.context.close();
    for (const [user, plot, word] of [["viewer.house1", "plot-1", "Viewer"], ["manager.farm", "plot-2", "Operator"], ["grower.house1", "plot-1", "Operator"]]) {
      const other = await open(browser, { user, plot });
      ok("real", `${user} reads ${word}`, new RegExp(`: ${word}$`).test(await line(other)), await line(other));
      if (user === "viewer.house1") {
        await other.go("/irrigation"); await wait(1500);
        const answer = await other.context.request.post(`${ORIGIN}/api/bff/irrigation/simulation`, { headers: head, data: { farm: "farm-a", plot: "plot-1", stage: "vegetative", medium: "mineral_soil", moistureMethod: "capacitive_calibrated", moisturePct: 25, doseMl: 150, tankLevelPct: 80, maxDailyMl: 400, maxCycleMl: 300, maxRunS: 20, flowMlPerMin: 105 } });
        ok("real", "a viewer is offered no watering, and the farm refuses one sent by hand", /can read this plot's water record, but not ask for advice/.test(await other.text()) && answer.status() === 403, answer.status());
      }
      await other.context.close();
    }
    const arabic = await open(browser, { lang: "ar", size: [390, 844] });
    ok("real", "the same line in Arabic on a phone", /دورك في .*House 1.*: مالك$/.test(await line(arabic)) && fine(await inspect(arabic), "rtl"), { line: await line(arabic), seen: await inspect(arabic) });
    await arabic.context.close();
  },
  /** The print control, the words on the paper and the browser's own PDF. A practice answer is asked first, so that there is one. */
  async report(browser) {
    for (const [lang, name, size] of [["en", "Save as PDF or print", [1280, 900]], ["ar", "احفظ PDF أو اطبع", [390, 844]]]) {
      const s = await open(browser, { lang, size, theme: "dark" }), { page } = s, paper = () => page.locator("article.report").innerText();
      await page.addInitScript(() => { window.printed = 0; window.print = () => { window.printed += 1; }; });
      await s.go("/reports"); await settled(s);
      const names = await page.getByRole("button").allInnerTexts();
      ok("real", `${lang}: one control opens the print window, and none claims a download`, names.filter((n) => /pdf/i.test(n)).length === 1 && !names.some((n) => /download|نزّل|تنزيل/i.test(n)), names);
      const button = page.getByRole("button", { name, exact: true });
      await button.focus(); await page.keyboard.press("Enter");
      ok("real", `${lang}: it works from the keyboard and asks the browser once`, await page.evaluate(() => window.printed) === 1);
      ok("real", `${lang}: a report with all its farm records says so, and only about farm records`, /farm records this report asked for were read|كل سجلات المزرعة التي طلبها/.test(await paper()) && await page.locator(".report-gaps").count() === 0, (await paper()).slice(0, 700));
      ok("real", `${lang}: the page keeps its layout`, fine(await inspect(s), lang === "ar" ? "rtl" : "ltr"), await inspect(s));
      // One answer of this tab, written the way the crop guide writes it, for this account and plot.
      const actor = (await s.get("/session")).actor.id;
      await page.evaluate((actor) => sessionStorage.setItem("agrisense.lastJourney.v3", JSON.stringify([{ answer: { decision: "evaluated", scenario: "plant_selected_crop", environment: "greenhouse", provenance: null, recommendations: [], skipped: [], refusals: [], climate: null, scope: { farm: "farm-a", plot: "plot-1" }, rulePlan: [], rules: [], models: [], missing: { groups: [], blocked: [] }, limits: [], irrigation: null, ventilation: null, safety: null },
        binding: { actorId: actor, farm: "farm-a", plot: "plot-1", scenario: "plant_selected_crop", savedAt: new Date().toISOString() } }])), actor);
      await page.goto(`${ORIGIN}/reports?period=7d`); await settled(s);
      ok("failure", `${lang}: an answer of this tab is not called a farm record on the paper (made-up answer)`, /These answers are not farm records|هذه الإجابات ليست من سجلات المزرعة/.test(await paper()));
      await page.evaluate(() => dispatchEvent(new Event("beforeprint"))); const title = await page.title();
      await page.pdf({ path: path.join(PDFS, `${lang}-7d.pdf`), preferCSSPageSize: true, printBackground: true, tagged: true });
      await page.evaluate(() => dispatchEvent(new Event("afterprint")));
      ok("real", `${lang}: the file takes its name from the plot and its days`, /House 1.*\d{4}-\d{2}-\d{2}/.test(title) && title !== await page.title(), title);
      await page.route("**/api/bff/captures**", (route) => route.fulfill({ status: 503, body: "{}" })); await page.route("**/api/bff/alerts?**", (route) => route.fulfill({ status: 403, body: "{}" }));
      await page.goto(`${ORIGIN}/reports?period=24h`); await settled(s);
      ok("failure", `${lang}: a report with parts missing names them and is not called whole`, await page.locator(".report-gaps li").count() === 2 && await page.locator(".report-whole").count() === 0, await paper().then((t) => t.slice(0, 700)));
      await page.pdf({ path: path.join(PDFS, `${lang}-partial.pdf`), preferCSSPageSize: true, printBackground: true, tagged: true });
      ok("real", `${lang}: no write and no page error`, !s.seen.writes.length && !s.seen.errors.length, s.seen); await s.context.close();
    }
  },
  /** Whose record an entry is, and what an empty list means. The answer is asked through the crop guide of the page. */
  async history(browser) {
    for (const [lang, size, theme] of [["en", [1280, 900], "light"], ["ar", [390, 844], "dark"]]) {
      const ar = lang === "ar", s = await open(browser, { lang, size, theme }), { page } = s;
      const kind = async (index) => { await page.locator(".history-kinds button").nth(index).click(); await wait(200); };
      await s.go("/overview"); const actor = (await s.get("/session")).actor.id;
      await page.evaluate((actor) => sessionStorage.setItem("agrisense.lastJourney.v3", JSON.stringify([["plant_selected_crop", "plot-1"], ["other", "plot-2"]].map(([scenario, plot]) => ({ answer: { decision: "evaluated", scenario, environment: "greenhouse", recommendations: [], rules: [], models: [] },
        binding: { actorId: actor, farm: "farm-a", plot, scenario, savedAt: new Date().toISOString() } })))), actor);
      await s.go("/history"); await settled(s);
      const answers = page.locator('.history-item[data-kind="answers"]');
      ok("failure", `${lang}: one answer, of this plot, and it is said to be only in this tab (made-up answer)`, await answers.count() === 1 && (ar ? /في تبويب المتصفح هذا فقط/ : /Only in this browser tab/).test(await answers.innerText()), await answers.allInnerTexts());
      ok("real", `${lang}: no farm record is said to be in this tab`, await page.locator('.history-item:not([data-kind="answers"])').evaluateAll((all) => all.length > 0 && !all.some((e) => /browser tab|تبويب/.test(e.textContent))));
      ok("real", `${lang}: the note says tab answers are not farm records and do not last`, (ar ? /ليست من سجلات المزرعة.*حتى تغلق التبويب/ : /not farm records.*until you close the tab/).test(await page.locator("[data-tab-answers]").innerText()));
      ok("real", `${lang}: the photo limit is named`, /100|١٠٠/.test(await page.locator(".history-absent").innerText()), await page.locator(".history-absent").innerText());
      ok("real", `${lang}: the page keeps its layout`, fine(await inspect(s), ar ? "rtl" : "ltr"), await inspect(s));
      await page.reload(); await settled(s);
      ok("real", `${lang}: a refresh of the tab keeps the answer`, await answers.count() === 1);
      const other = await s.context.newPage(); await other.goto(`${ORIGIN}/history`);
      await s.until(async () => await other.locator(".history-item, .panel").count() > 0 && await other.locator(".history-kinds").count() > 0); await wait(1500);
      ok("real", `${lang}: another tab of the same account does not have it`, await other.locator('.history-item[data-kind="answers"]').count() === 0 && await other.locator(".history-item").count() > 0);
      await other.close();
      await page.route("**/api/bff/alerts?**", (route) => route.fulfill({ status: 403, body: "{}" })); await page.route("**/api/bff/captures**", (route) => route.abort());
      await page.goto(`${ORIGIN}/history?from=2026-11-02&to=2026-11-03`); await settled(s);
      ok("failure", `${lang}: nothing found with parts missing is not called empty`, await page.locator(".panel--unavailable").count() === 1 && await page.locator(".panel--empty").count() === 0);
      await kind(7); ok("failure", `${lang}: alerts that may not be read say so`, await page.locator(".panel--denied").count() === 1);
      await kind(6); ok("failure", `${lang}: photos that could not be read say so`, await page.locator(".panel--unavailable").count() === 1);
      await kind(4); ok("real", `${lang}: waterings that were read and are none say no records`, await page.locator(".panel--empty").count() === 1);
      await kind(2); ok("real", `${lang}: no answer says the farm keeps no list of them`, (ar ? /لا تقدّم المزرعة قائمة/ : /farm gives no list of past answers/).test(await page.locator(".panel--empty").innerText()));
      ok("real", `${lang}: no write and no page error`, !s.seen.writes.length && !s.seen.errors.length, s.seen);
      await s.go("/overview"); await page.evaluate(() => fetch("/api/bff/session", { method: "DELETE", headers: { "x-notebook-request": "1" } }));
      await page.goto(`${ORIGIN}/history`); await s.until(async () => await page.locator(".history-kinds").count() === 0); await wait(800);
      ok("real", `${lang}: when the session is over the tab holds no answer`, await page.evaluate(() => sessionStorage.getItem("agrisense.lastJourney.v3")) === null);
      await s.context.close();
    }
  },
  /** The five pages R7 touched, in both languages, both themes and two widths. This browser has no WebGL, so the fallback is what is read. */
  async pages(browser) {
    const PATHS = ["/settings", "/reports", "/history", "/simulation", "/irrigation"];
    for (const [lang, size, theme] of [["en", [1366, 900], "dark"], ["en", [390, 844], "light"], ["ar", [1366, 900], "light"], ["ar", [390, 844], "dark"]]) {
      const dir = lang === "ar" ? "rtl" : "ltr", tag = `${lang} ${theme} ${size[0]}`, s = await open(browser, { lang, size, theme, reduced: true }), { page } = s;
      for (const to of PATHS) {
        await s.go(to); if (/reports|history/.test(to)) await settled(s); else await wait(1800);
        const seen = await inspect(s), broken = await layout(s), ink = await contrast(s);
        ok("real", `${tag} ${to}: width, direction, names, sizes and words`, fine(seen, dir) && !broken.length, { seen, broken });
        ok("real", `${tag} ${to}: text stands out from what is behind it`, ink.read > 5 && !ink.low.length, ink);
        // The report is a document of its own inside the page: on paper its heading is the only one.
        const page1 = await page.evaluate(() => { const ids = [...document.querySelectorAll("[id]")].map((e) => e.id), main = document.querySelector("main");
          return { h1: main.querySelectorAll("h1").length, twice: ids.filter((id, i) => ids.indexOf(id) !== i), jump: [...main.querySelectorAll("h1,h2,h3,h4")].filter((e) => e.offsetParent).map((e) => Number(e.tagName[1])).filter((n, i, all) => i && n > all[i - 1] + 1).length, lang: document.documentElement.lang, title: document.title,
            moving: document.getAnimations().filter((a) => a.playState === "running" && a.effect.getComputedTiming().duration > 50).length }; });
        ok("real", `${tag} ${to}: one main heading (and the report's own), no jump in headings, no id twice, the page names its language, and nothing moves when less motion is asked for`, page1.h1 === (to === "/reports" ? 2 : 1) && !page1.twice.length && !page1.jump && page1.lang.startsWith(lang) && page1.title && !page1.moving, page1);
        // By keyboard: every stop is in view, has a name and shows a focus mark.
        await page.evaluate(() => { document.activeElement?.blur(); scrollTo(0, 0); }); const stops = [];
        for (let i = 0; i < 45; i += 1) { await page.keyboard.press("Tab"); stops.push(await page.evaluate(() => { const e = document.activeElement; if (!e || e === document.body) return null; const c = getComputedStyle(e), b = e.getBoundingClientRect();
          return { name: (e.getAttribute("aria-label") || e.labels?.[0]?.textContent || e.textContent || e.title || "").trim().slice(0, 40), tag: e.tagName, mark: (c.outlineStyle !== "none" && parseFloat(c.outlineWidth) > 0) || c.boxShadow !== "none", seen: b.width > 0 && b.right > 0 && b.left < innerWidth }; })); }
        const bad = stops.filter((stop) => stop && !(stop.name && stop.mark && stop.seen));
        ok("real", `${tag} ${to}: the keyboard reaches named, visible, marked stops`, stops.filter(Boolean).length > 5 && !bad.length, bad.slice(0, 5));
        if (process.env.WORDS) writeFileSync(path.join(process.env.WORDS, `${lang}-${size[0]}${to.replace("/", "-")}.txt`), await s.text());
      }
      ok("real", `${tag}: opening these pages wrote nothing and raised no error`, !s.seen.writes.length && !s.seen.errors.length, s.seen);
      await s.context.close();
    }
    // The language chosen on one page is the language of the next, and of the page after a reload.
    const s = await open(browser), { page } = s; await s.go("/reports"); await settled(s);
    await page.getByRole("button", { name: "ع", exact: true }).first().click(); await wait(500);
    const dirs = [await page.evaluate(() => document.documentElement.dir)];
    for (const to of ["/history", "/settings"]) { await s.go(to); dirs.push(await page.evaluate(() => document.documentElement.dir)); }
    await page.reload(); await page.waitForSelector("main h1"); dirs.push(await page.evaluate(() => document.documentElement.dir));
    ok("real", "a chosen language stays on the next pages and after a reload", dirs.every((d) => d === "rtl"), dirs); await s.context.close();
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
