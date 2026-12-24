/**
 * UX-R8 closure pass in the browser: the built app, the bridge and the real farm service, with a
 * throwaway farm and made-up inputs. Text and DOM only. Not an acceptance.
 *
 *   titles    the tab's title in both languages, after a switch, a reload and a printed report
 *   journeys  the six questions, in both languages, at two widths and in both themes
 *   pages     the six pages that were only smoked before: words, layout, names, focus, no write on a visit
 *   five      the five pages of UX-R7, with the same questions
 *   paper     whole, partial and long reports on paper in both languages (needs PDFS and a farm with one watering)
 *   signout   an account whose only place was taken away signs out (needs FARM_LOG)
 *   clock     three devices, one of them three hours fast and one three hours slow, watch the same run
 *
 *   node closure.mjs <result file> <group> [name of the run]      `clock` needs a fresh farm, `signout` goes last
 */
import { readFileSync } from "node:fs";
import { crc32, deflateSync } from "node:zlib";
import { HEAD, ORIGIN, UX_OWNER, UX_PASSWORD, contrast, fine, inspect, launch, layout, report, sign, until, wait } from "./lib.mjs";
const [, , FILE, GROUP, NAME = GROUP] = process.argv, { ok, notes, save } = report(FILE, NAME);
const VIEWS = [["en", [1366, 900], "light"], ["ar", [390, 844], "dark"], ["en", [390, 844], "dark"], ["ar", [1366, 900], "light"]];
const TITLE = { en: "AgriSense Field Notebook", ar: "دفتر الحقل من أجري\u200cسنس" }, ARABIC = /[\u0600-\u06ff]/;
const PLACES = { "plot-1": "House 1", "plot-2": "Open block" };

async function open(browser, { lang = "en", size = [1366, 900], theme = "light", plot = "plot-1", user = UX_OWNER, ahead = 0, farm = "farm-a", signed = true } = {}) {
  const context = await browser.newContext({ viewport: { width: size[0], height: size[1] }, reducedMotion: "reduce" });
  await context.addInitScript(([l, t, s]) => { if (localStorage.getItem("agrisense.notebook.locale")) return;
    localStorage.setItem("agrisense.notebook.locale", l); localStorage.setItem("agrisense.notebook.theme", t); localStorage.setItem("agrisense.notebook.scope", JSON.stringify(s)); }, [lang, theme, { farm, plot }]);
  if (ahead) await context.addInitScript((by) => { const Real = Date; window.Date = class extends Real { constructor(...a) { if (a.length) super(...a); else super(Real.now() + by); } static now() { return Real.now() + by; } }; }, ahead);
  if (signed && (await sign(context, user)).status() !== 200) throw new Error("sign-in failed");
  const page = await context.newPage(), errors = [], writes = [], answers = [];
  page.on("pageerror", (e) => errors.push(String(e).slice(0, 200))); page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errors.push(m.text().slice(0, 200)); });
  page.on("request", (q) => { const p = q.url().split("/api/bff")[1]; if (p && q.method() !== "GET") writes.push({ path: p, body: q.postData()?.startsWith("{") ? q.postDataJSON() : null }); });
  page.on("response", async (r) => { if (r.request().method() === "POST" && r.url().endsWith("/journeys")) answers.push({ status: r.status(), body: await r.json().catch(() => null) }); });
  return { context, page, errors, writes, answers, lang,
    go: async (to) => { await page.goto(ORIGIN + to); await page.waitForSelector("main h1"); await wait(900); }, text: () => page.locator("main").innerText(),
    get: async (p) => (await context.request.get(`${ORIGIN}/api/bff${p}`, { headers: HEAD })).json(),
    post: async (p, data) => { const r = await context.request.post(`${ORIGIN}/api/bff${p}`, { headers: HEAD, data }); return { status: r.status(), body: await r.json().catch(() => null) }; } };
}
/** Headings in order, one main heading, no id twice, a named language and nothing moving when less motion is asked for. */
const order = (page) => page.evaluate(() => { const ids = [...document.querySelectorAll("[id]")].map((e) => e.id), main = document.querySelector("main"), all = [...main.querySelectorAll("h1,h2,h3,h4")].filter((e) => e.offsetParent);
  return { h1: all.filter((e) => e.tagName === "H1").length, twice: ids.filter((id, i) => ids.indexOf(id) !== i), jump: all.map((e) => Number(e.tagName[1])).filter((n, i, list) => i && n > list[i - 1] + 1).length, lang: document.documentElement.lang, title: document.title,
    moving: document.getAnimations().filter((a) => a.playState === "running" && a.effect.getComputedTiming().duration > 50).length }; });
const orderly = (o, lang, titles = 1) => o.h1 === titles && !o.twice.length && !o.jump && o.lang === lang && o.title === TITLE[lang] && !o.moving;
/** Every stop of the Tab key is in view, has a name and shows a focus mark. */
async function keyboard(page, stopsWanted = 30) {
  await page.evaluate(() => { document.activeElement?.blur(); scrollTo(0, 0); }); const stops = [];
  for (let i = 0; i < stopsWanted; i += 1) { await page.keyboard.press("Tab"); await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))); stops.push(await page.evaluate(() => { const e = document.activeElement; if (!e || e === document.body) return null; const c = getComputedStyle(e), b = e.getBoundingClientRect();
    return { name: (e.getAttribute("aria-label") || e.labels?.[0]?.textContent || e.textContent || e.title || "").trim().slice(0, 40), tag: e.tagName, mark: (c.outlineStyle !== "none" && parseFloat(c.outlineWidth) > 0) || c.boxShadow !== "none", seen: b.width > 0 && b.right > 0 && b.left < innerWidth }; })); }
  return { reached: stops.filter(Boolean).length, bad: stops.filter((stop) => stop && !(stop.name && stop.mark && stop.seen)).slice(0, 5) };
}
/** A page as a whole. `unified_v1` is the published name of a model and is shown as a name. */
async function whole(s, tag, withKeys = true) {
  const dir = s.lang === "ar" ? "rtl" : "ltr", seen = await inspect(s); seen.raw = seen.raw.filter((word) => word !== "unified_v1");
  const broken = await layout(s), ink = await contrast(s), o = await order(s.page);
  ok(`${tag}: width, direction, names, sizes, no raw label, nothing cut or overlapping`, fine(seen, dir) && !broken.length, { seen, broken });
  ok(`${tag}: text stands out from what is behind it`, ink.read > 5 && !ink.low.length, ink);
  ok(`${tag}: headings, ids, language, title and no motion`, orderly(o, s.lang, s.page.url().includes("/reports") ? 2 : 1), o); // a report is a document with a title of its own
  if (withKeys) { const k = await keyboard(s.page); ok(`${tag}: the keyboard reaches named, visible, marked stops`, k.reached > 5 && !k.bad.length, k); }
}
function pattern(n) { // a made-up picture, not a leaf
  const chunk = (type, data) => { const head = Buffer.alloc(4); head.writeUInt32BE(data.length); const body = Buffer.concat([Buffer.from(type), data]), crc = Buffer.alloc(4); crc.writeUInt32BE(crc32(body)); return Buffer.concat([head, body, crc]); };
  const size = Buffer.alloc(13); size.writeUInt32BE(n, 0); size.writeUInt32BE(n, 4); size[8] = 8; size[9] = 2; const rows = Buffer.alloc(n * (n * 3 + 1));
  for (let y = 0; y < n; y += 1) for (let x = 0; x < n; x += 1) { const at = y * (n * 3 + 1) + 1 + x * 3, grain = Math.imul(x * 374761393 + y * 668265263, 1274126177) >>> 24, on = Math.hypot(x - n / 2, y - n / 2) < n / 3; rows[at] = (on ? 40 : 150) + (grain >> 2); rows[at + 1] = (on ? 110 : 140) + (grain >> 1); rows[at + 2] = 40 + (grain >> 3); }
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk("IHDR", size), chunk("IDAT", deflateSync(rows)), chunk("IEND", Buffer.alloc(0))]);
}
const SOIL = { ph: "6.5", ec: "1500", soil_moisture: "30", soil_temperature: "22", "how-ph": "soil_water_1:2", "how-ec": "saturated_paste", "how-soil_moisture": "capacitance_calibrated", "how-soil_temperature": "thermistor" };
const AIR = { air_temperature: "24", air_humidity: "70", stage: "vegetative", period: "day" }, WATER = { water: true, medium: "mineral_soil", "w-tankLevelPct": "80", "w-doseMl": "150" };
const SIX = [["greenhouse", "recommend_crop", 0, SOIL, AIR], ["greenhouse", "plant_selected_crop", 1, { crop: "tomato", ...SOIL }, { month: "4", ...AIR }], ["greenhouse", "monitor_existing_crop", 2, { stage: "vegetative" }, { ...WATER, "w-moisturePct": "29.96" }],
  ["open_field", "recommend_crop", 0, SOIL, { outdoor: "24" }], ["open_field", "plant_selected_crop", 1, { crop: "tomato", ...SOIL }, { outdoor: "24", month: "4" }], ["open_field", "monitor_existing_crop", 2, { stage: "fruiting" }, { ...WATER, "w-moisturePct": "45" }]];
const latin = (text) => text.split("\n").filter((line) => /[A-Za-z]{4,}/.test(line) && !ARABIC.test(line)).map((line) => line.trim().slice(0, 80));

const GROUPS = {
  async titles(browser) {
    for (const lang of ["en", "ar"]) {
      const out = await open(browser, { lang, signed: false }); await out.page.goto(`${ORIGIN}/login`); await out.page.waitForSelector("h1"); await wait(500);
      ok(`${lang}: the sign-in page`, await out.page.title() === TITLE[lang], await out.page.title()); await out.context.close();
      const s = await open(browser, { lang }), got = {};
      for (const to of ["/overview", "/journeys", "/camera", "/irrigation", "/ventilation", "/simulation", "/alerts", "/history", "/reports", "/settings", "/setup"]) { await s.go(to); got[to] = await s.page.title(); }
      ok(`${lang}: all eleven pages`, Object.values(got).every((title) => title === TITLE[lang]), got);
      const other = lang === "en" ? "ar" : "en", choose = (to) => s.page.getByRole("button", { name: to === "ar" ? "ع" : "EN", exact: true }).first().click();
      await choose(other); await wait(300); ok(`${lang} to ${other}: the title follows at once, with language and direction`, await s.page.title() === TITLE[other] && await s.page.evaluate(() => `${document.documentElement.lang} ${document.documentElement.dir}`) === (other === "ar" ? "ar rtl" : "en ltr"), await s.page.title());
      await s.page.reload(); await s.page.waitForSelector("main h1"); await wait(300); ok(`${other}: the same after a reload`, await s.page.title() === TITLE[other], await s.page.title());
      await s.go("/reports"); await until(async () => await s.page.locator("article.report").count() > 0); await s.page.evaluate(() => dispatchEvent(new Event("beforeprint"))); const paper = await s.page.title(); await s.page.evaluate(() => dispatchEvent(new Event("afterprint")));
      ok(`${other}: while a report is printed the file has the plot's name, and then the title is back`, /House 1/.test(paper) && await s.page.title() === TITLE[other], { paper, then: await s.page.title() });
      ok(`${lang}: no write and no page error`, !s.writes.length && !s.errors.length, { writes: s.writes, errors: s.errors }); await s.context.close();
    }
    ok("the two titles are in their own languages, with one brand", ARABIC.test(TITLE.ar) && !/[A-Za-z]/.test(TITLE.ar) && !ARABIC.test(TITLE.en)); notes.titles = TITLE;
  },
  async journeys(browser) {
    notes.inputs = "typed, made up"; notes.journeys = {};
    for (const [lang, size, theme] of VIEWS) {
      const tag = `${lang} ${theme} ${size[0]}`, s = await open(browser, { lang, size, theme }), { page } = s, state = async () => JSON.stringify([await s.get("/crop-sessions?farm=farm-a&plot=plot-1"), await s.get("/crop-sessions?farm=farm-a&plot=plot-2"), (await s.get("/irrigation/status?farm=farm-a&plot=plot-1")).operationCount, (await s.get("/irrigation/status?farm=farm-a&plot=plot-2")).operationCount]), before = await state();
      const fill = async (values) => { for (const [id, value] of Object.entries(values)) { const field = page.locator(`#g-${id.replace(/[:]/g, "\\:")}`); await field.evaluate((e) => e.closest("details")?.setAttribute("open", "")); const kind = await field.evaluate((e) => `${e.tagName} ${e.type}`);
        if (kind.startsWith("SELECT")) { await until(async () => await field.locator(`option[value="${value}"]`).count() > 0, 8000); await field.selectOption(value); } else if (kind.endsWith("checkbox")) await field.setChecked(value); else await field.fill(value); } };
      const next = async () => { await page.locator(".guide-ask .btn--primary").click(); await wait(400); };
      for (const [environment, scenario, goal, details, more] of SIX) {
        const id = `${tag} ${environment}:${scenario}`, plot = environment === "greenhouse" ? "plot-1" : "plot-2"; await page.evaluate((scope) => localStorage.setItem("agrisense.notebook.scope", scope), JSON.stringify({ farm: "farm-a", plot })).catch(() => {});
        if (page.url() === "about:blank") { await s.go("/overview"); await page.evaluate((scope) => localStorage.setItem("agrisense.notebook.scope", scope), JSON.stringify({ farm: "farm-a", plot })); }
        await s.go("/journeys"); await page.waitForSelector("ul.places li"); await page.locator("ul.places li button").nth(goal).click(); await wait(400);
        await fill(details); const asked = s.writes.length; await whole(s, `${id}, the questions`, false); await next(); await fill(more); await next(); const sentEarly = s.writes.length - asked;
        await page.locator(".guide-ask .btn--primary").click(); await page.waitForSelector(".verdict", { timeout: 60000 }); await wait(500); await until(async () => s.answers.length > 0 && s.answers.at(-1).body, 5000);
        const sent = s.writes.at(-1).body, got = s.answers.at(-1), body = got.body; await page.evaluate(() => document.querySelectorAll("main details").forEach((d) => d.setAttribute("open", ""))); const text = await s.text(), verdict = (await page.locator(".verdict h1").innerText()).trim();
        ok(`${id}: asked once, only at the end, and answered for this place and question`, sentEarly === 0 && s.writes.length === asked + 1 && got.status === 200 && sent.farm === "farm-a" && sent.plot === plot && sent.environment === environment && sent.scenario === scenario && body.environment === environment && body.scenario === scenario, { sentEarly, status: got.status, sent });
        ok(`${id}: ${scenario === "recommend_crop" ? "no crop is sent, though one is growing" : "the crop is sent"}`, scenario === "recommend_crop" ? !("crop" in sent) && !JSON.stringify(sent).includes("tomato") : sent.crop === "tomato", sent);
        ok(`${id}: no command flag is true, and no disease is named`, !/true/.test(JSON.stringify(body.safety ?? {})) && !/blight|mildew|mosaic|diseased|لفحة|بياض/i.test(text), body.safety);
        if (lang === "ar") { const left = latin(text); ok(`${id}: the answer is Arabic`, ARABIC.test(verdict) && !left.length, { verdict, left }); }
        await whole(s, `${id}, the answer`, scenario === "monitor_existing_crop");
        const line = { status: got.status, decision: body.decision, shown: verdict, crop_sent: sent.crop ?? null, crops: body.recommendations?.length ?? 0, rules: body.rules?.map((r) => `${r.rule} ${r.status}`), irrigation: body.irrigation?.decision ?? null, models: body.models?.map((m) => `${m.source} ${m.status}`), blocked: body.missing?.blocked?.map((b) => `${b.source} ${b.status}`) };
        if (lang === "en" && size[0] === 1366) notes.journeys[`${environment}:${scenario}`] = line; else ok(`${id}: the farm answers the same in this view`, body.decision === notes.journeys[`${environment}:${scenario}`].decision, line);
        await page.getByRole("button", { name: lang === "ar" ? "افتح التقرير" : "Open the report", exact: true }).click(); await until(async () => await page.locator("article.report").count() > 0); await wait(900);
        ok(`${id}: the report is about this plot and carries this answer`, (await page.locator("article.report").innerText()).includes(PLACES[plot]) && await page.title() === TITLE[lang]);
      }
      ok(`${tag}: after the six, seasons and waterings are as before`, before === await state()); ok(`${tag}: six questions were the only requests that were not reads, and no page error`, s.writes.length === 6 && s.writes.every((w) => w.path === "/journeys") && !s.errors.length, { writes: s.writes.map((w) => w.path), errors: s.errors });
      // The leaf model is not installed on this machine. The page has to say that, and nothing about a disease.
      await page.evaluate((scope) => localStorage.setItem("agrisense.notebook.scope", scope), JSON.stringify({ farm: "farm-a", plot: "plot-1" })); await s.go("/camera"); await page.locator("#camera-file").setInputFiles({ name: "pattern.png", mimeType: "image/png", buffer: pattern(256) }); await wait(600);
      let status = null; page.on("response", (r) => { if (r.request().method() === "POST") status = r.status(); }); await page.locator('[data-action="send-leaf"]').click(); await until(async () => status !== null, 20000); await wait(800); const said = await s.text();
      ok(`${tag}: a leaf photo without a model on this machine gets "not available", and no disease (made-up picture)`, status === 503 && (lang === "ar" ? /النموذج/ : /model/i).test(said) && !/blight|mildew|mosaic|healthy|لفحة|بياض|سليم/i.test(said) && !/\d+(\.\d+)?\s?[%٪]/.test(said), { status, said: said.slice(0, 1200) }); notes.leaf_model = `answered ${status}: not installed on this machine`;
      await s.context.close();
    }
  },
  async pages(browser) {
    for (const [lang, size, theme] of VIEWS) {
      const tag = `${lang} ${theme} ${size[0]}`, s = await open(browser, { lang, size, theme });
      for (const to of ["/overview", "/journeys", "/camera", "/alerts", "/setup", "/ventilation"]) {
        await s.go(to); await wait(2200); await whole(s, `${tag} ${to}`); const place = await s.page.evaluate(() => document.body.innerText);
        ok(`${tag} ${to}: the chosen plot is named`, /House 1/.test(place)); if (lang === "ar") { const left = latin(await s.text()).filter((line) => !/^(House|Open block|North field|farm|Bench|Synthetic)/i.test(line)); ok(`${tag} ${to}: Arabic throughout`, !left.length, left); }
      }
      // From page to page by the notebook's own links, with the plot kept, and back again.
      await s.go("/overview"); const links = s.page.locator('nav a[href="/alerts"], a[href="/alerts"]').filter({ visible: true }); if (await links.count()) { await links.first().click(); await wait(900); const at = new URL(s.page.url()).pathname; await s.page.goBack(); await wait(900); ok(`${tag}: a link and Back work, and the plot stays`, at === "/alerts" && new URL(s.page.url()).pathname === "/overview" && /House 1/.test(await s.page.evaluate(() => document.body.innerText)), at); }
      const select = s.page.locator("#scope-select"); if (await select.count() && await select.isVisible()) { await select.selectOption("farm-a::plot-2"); await wait(1500); await s.go("/ventilation"); ok(`${tag}: another plot is followed on the next page, and an open field has no roof window`, /Open block/.test(await s.text()) && await s.page.locator('[data-action^="vent-"]').count() === 0, (await s.text()).slice(0, 400)); }
      ok(`${tag}: visiting wrote nothing and raised no error`, !s.writes.length && !s.errors.length, { writes: s.writes, errors: s.errors }); await s.context.close();
    }
  },
  /** The five pages of R7. Its own script reads the focus mark one frame before the browser draws it. */
  async five(browser) {
    for (const [lang, size, theme] of VIEWS) {
      const tag = `${lang} ${theme} ${size[0]}`, s = await open(browser, { lang, size, theme });
      for (const to of ["/settings", "/reports", "/history", "/simulation", "/irrigation"]) { await s.go(to); await wait(2500); await whole(s, `${tag} ${to}`); }
      ok(`${tag}: visiting wrote nothing and raised no error`, !s.writes.length && !s.errors.length, { writes: s.writes, errors: s.errors }); await s.context.close();
    }
  },
  /** Every report is printed while the blocks of the page are held at the first moment of their fade: that used to give empty pages. */
  async paper(browser) {
    notes.data = "long: the farm's one watering repeated ninety times, made up on purpose. partial: photos and alerts made to fail on purpose. 7d: as the farm answers.";
    for (const lang of ["en", "ar"]) for (const kind of ["7d", "partial", "long"]) {
      const s = await open(browser, { lang, theme: "dark" }), { page } = s;
      if (kind === "long") await page.route("**/api/bff/irrigation/status**", async (route) => { const real = await route.fetch(), body = await real.json(), row = body.history[0];
        await route.fulfill({ response: real, json: { ...body, operationCount: 90, history: Array.from({ length: 90 }, (_, i) => ({ ...row, operationId: `long-${String(i).padStart(4, "0")}` })) } }); });
      if (kind === "partial") { await page.route("**/api/bff/captures**", (route) => route.fulfill({ status: 503, body: "{}" })); await page.route("**/api/bff/alerts?**", (route) => route.fulfill({ status: 403, body: "{}" })); }
      await page.goto(`${ORIGIN}/reports?period=${kind === "7d" ? "7d" : "24h"}`); await until(async () => await page.locator("article.report").count() > 0 && (kind !== "long" || await page.locator("article.report tbody tr").count() > 90), 20000); await wait(800);
      const held = await page.evaluate(() => { for (const e of document.querySelectorAll(".main-inner > *")) { e.style.animation = "none"; void e.offsetTop; e.style.animation = ""; } const all = document.getAnimations(); for (const one of all) { one.pause(); one.currentTime = 0; } return { blocks: all.length, opacity: getComputedStyle(document.querySelector("article.report")).opacity }; });
      const missing = await page.locator(".report-gaps li").count(); await page.evaluate(() => dispatchEvent(new Event("beforeprint")));
      const size = (await page.pdf({ path: `${process.env.PDFS}/${lang}-${kind}.pdf`, preferCSSPageSize: true, printBackground: true, tagged: true })).length; await page.evaluate(() => dispatchEvent(new Event("afterprint")));
      ok(`${lang} ${kind}: printed while the page was still invisible, and the paper is not empty`, held.opacity === "0" && size > 40000, { held, size }); ok(`${lang} ${kind}: missing parts are named exactly when there are some`, missing === (kind === "partial" ? 2 : 0), missing);
      if (kind === "long") { const rows = await page.locator("article.report tbody tr").count(); ok(`${lang} long: ninety waterings are in the table`, rows > 90, rows); }
      ok(`${lang} ${kind}: no write and no page error`, !s.writes.length && !s.errors.length, { writes: s.writes, errors: s.errors }); await s.context.close();
    }
  },
  async signout(browser) {
    const farm = async (path, init = {}, token) => { const r = await fetch(process.env.FARM + path, { ...init, headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) } }); return { status: r.status, body: await r.json().catch(() => null) }; };
    const ends = () => readFileSync(process.env.FARM_LOG, "utf8").split("\n").filter((line) => /"DELETE .*g01\/sessions\/current/.test(line)).map((line) => /" (\d+)/.exec(line)[1]);
    const s = await open(browser, { user: "grower.field", plot: "plot-2" }), who = await s.get("/session"); await s.go("/overview"); const kept = await s.context.cookies();
    const owner = (await farm("/api/v1/g01/sessions", { method: "POST", body: JSON.stringify({ username: UX_OWNER, password: UX_PASSWORD }) })).body.session_token;
    const row = (await farm("/api/v1/g01/users?farm=farm-a&plot=plot-2", {}, owner)).body.memberships.find((entry) => entry.user_id === who.actor.id);
    ok("the owner takes the account's only place away", (await farm(`/api/v1/g01/memberships/${row.membership_id}/revoke`, { method: "POST" }, owner)).status === 200);
    await s.page.reload(); await until(async () => await s.page.getByRole("button", { name: "Sign out" }).count() > 0); const before = ends().length; await s.page.getByRole("button", { name: "Sign out" }).first().click(); await until(async () => s.page.url().endsWith("/login"), 8000); await wait(500);
    const farmSaid = ends().slice(before); notes.farm_answer_to_sign_out = farmSaid;
    ok("the farm refuses to end the key (403), as G01 does for an account with no place", farmSaid.join() === "403", farmSaid);
    ok("the page is at the sign-in page and the cookie is gone", s.page.url().endsWith("/login") && (await s.context.cookies()).length === 0, s.page.url());
    await s.context.addCookies(kept); const again = {}; for (const path of ["/session", "/context", "/farms"]) again[path] = (await s.context.request.get(`${ORIGIN}/api/bff${path}`, { headers: HEAD })).status();
    ok("the old cookie, put back, opens nothing", Object.values(again).every((status) => status === 401), again);
    await s.context.clearCookies(); ok("another account can sign in in the same browser", (await sign(s.context, "manager.farm")).status() === 200);
    notes.meaning = "This closes the notebook's own session only. The farm's record of the key is not ended by it: that needs G01 to accept the sign-out of an account without a place."; await s.context.close();
  },
  async clock(browser) {
    const bench = { farm: "synthetic-lab", plot: "bench-1" }, seen = {}, W = { on: "Practice pump is running.", unknown: "Practice pump: not known right now." }, look = (s) => s.page.evaluate(() => ({ pump: document.querySelector(".sample-scene figcaption span")?.textContent ?? "", water: document.querySelector(".sample-stage .scene")?.getAttribute("data-water") ?? null, said: document.querySelector(".verdict")?.innerText ?? "" }));
    const s = await open(browser); await s.go("/simulation"); await s.page.locator(".setup .btn--primary").click(); await until(async () => await s.page.locator(".setup").count() === 0, 30000); await s.context.close();
    const devices = { "right": 0, "three hours fast": 3 * 3.6e6, "three hours slow": -3 * 3.6e6 }, all = []; for (const [name, ahead] of Object.entries(devices)) all.push([name, await open(browser, { ahead })]);
    const first = all[0][1], made = await first.post("/irrigation/simulation", { ...bench, stage: "vegetative", medium: "mineral_soil", moistureMethod: "capacitive_calibrated", moisturePct: 25, doseMl: 150, tankLevelPct: 80, maxDailyMl: 5000, maxCycleMl: 1000, maxRunS: 20, flowMlPerMin: 105 }), id = made.body?.operation?.operationId;
    const step = (eventType, more = {}) => first.post("/irrigation/simulation/transition", { ...bench, operationId: id, eventType, ...more }); await step("acknowledge"); const began = Date.now(), start = await step("start", { tankLevelPct: 80 }); notes.allowed_seconds = start.body?.operation?.authorizedRunS;
    await Promise.all(all.map(([, d]) => d.page.goto(`${ORIGIN}/simulation`))); await Promise.all(all.map(([, d]) => until(async () => (await look(d)).said !== "", 9000)));
    for (const [name, d] of all) { seen[name] = [await look(d)]; ok(`device ${name}: inside the allowed time the pump runs on the page (${Math.round((Date.now() - began) / 1000)} s after the start)`, seen[name][0].pump === W.on && seen[name][0].water === "true", seen[name][0]); }
    await wait(Math.max(0, began + (notes.allowed_seconds + 4) * 1000 - Date.now()));
    for (const [name, d] of all) { const now = await look(d); seen[name].push(now); ok(`device ${name}: after the allowed time the page does not know, and still offers Stop`, now.pump === W.unknown && now.water === null && await d.page.getByRole("button", { name: "Stop the pump", exact: true }).count() === 1, now); }
    ok("no page sent anything by itself, and no page error", all.every(([, d]) => !d.writes.length && !d.errors.length), all.map(([, d]) => d.errors)); notes.shown = Object.fromEntries(Object.entries(seen).map(([name, list]) => [name, list.map((entry) => entry.pump)])); for (const [, d] of all) await d.context.close();
  }
};
const browser = await launch();
try { await GROUPS[GROUP](browser); } catch (error) { ok(`${GROUP} came to its end`, false, String(error).slice(0, 600)); } finally { await browser.close(); save(); }
