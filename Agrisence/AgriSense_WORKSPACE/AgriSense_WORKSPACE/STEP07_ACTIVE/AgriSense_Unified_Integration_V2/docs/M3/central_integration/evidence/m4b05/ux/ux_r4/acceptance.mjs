/**
 * UX-R4: one browser pass over the six journeys on the real local stack (built app, BFF, farm
 * service, a throwaway farm). No recording and no screenshots.
 *
 * Every row says where its evidence came from:
 *   real      the farm service's own answer to this request
 *   doubled   the browser was given a prepared answer in place of the farm's (named in the row)
 *   failure   a held or failed request made on purpose
 *
 *   ORIGIN  UX_OWNER UX_PASSWORD UX_CHROMIUM UX_LIBS UX_FONTS   (never printed)
 *   PY V2 FARM AGRISENCE_TRUSTED_ADAPTER_TOKEN                  (group "climate": synthetic readings)
 *   node acceptance.mjs <result folder> [group,group]
 */
import { createRequire } from "node:module";
import { execFileSync } from "node:child_process";
import { crc32, deflateSync } from "node:zlib";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
const HERE = path.dirname(fileURLToPath(import.meta.url));
const { chromium } = createRequire(path.resolve(HERE, "../../../../../../../user_web/package.json"))("playwright");
const { ORIGIN = "http://127.0.0.1:8098", UX_OWNER, UX_PASSWORD, UX_CHROMIUM, UX_LIBS, UX_FONTS } = process.env;
const OUT = path.resolve(process.argv[2] ?? path.join(HERE, "results")), ONLY = process.argv[3]?.split(",");
mkdirSync(OUT, { recursive: true });
const FILE = path.join(OUT, "browser.json");
const report = ONLY && existsSync(FILE) ? JSON.parse(readFileSync(FILE, "utf8")) : { groups: {}, journeys: {} };
let rows = [];
const ok = (from, name, pass, detail) => { rows.push({ from, name, pass: Boolean(pass), ...(pass || detail === undefined ? {} : { detail }) }); console.log(pass ? "  ok  " : "  FAIL", `[${from}]`, name, pass ? "" : JSON.stringify(detail)?.slice(0, 900)); };
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const launch = (webgl = false) => chromium.launch({ executablePath: UX_CHROMIUM,
  env: { ...process.env, LD_LIBRARY_PATH: UX_LIBS, FONTCONFIG_PATH: UX_FONTS, FONTCONFIG_FILE: `${UX_FONTS}/fonts.conf` },
  args: ["--no-sandbox", "--disable-dev-shm-usage", ...(webgl ? ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] : ["--disable-gpu", "--disable-3d-apis"])] });
const PLOT = { house: "plot-1", field: "plot-2", long: "plot-3", strip: "plot-5" };
const NAME = { house: "House 1", field: "Open block", strip: "South strip" };

async function open(browser, { lang = "en", theme = "light", size = [1366, 900], plot = "house", user = UX_OWNER, reduced = false } = {}) {
  const context = await browser.newContext({ viewport: { width: size[0], height: size[1] }, reducedMotion: reduced ? "reduce" : "no-preference" });
  await context.addInitScript(([l, t, s]) => { if (localStorage.getItem("agrisense.notebook.locale")) return;
    localStorage.setItem("agrisense.notebook.locale", l); localStorage.setItem("agrisense.notebook.theme", t); localStorage.setItem("agrisense.notebook.scope", JSON.stringify(s)); },
  [lang, theme, { farm: "farm-a", plot: PLOT[plot] }]);
  const signIn = async (who) => { const r = await context.request.post(`${ORIGIN}/api/bff/session`, { data: { username: who, password: UX_PASSWORD }, headers: { "x-notebook-request": "1", origin: ORIGIN } }); if (r.status() !== 200) throw new Error(`sign-in answered ${r.status()}`); };
  await signIn(user);
  const page = await context.newPage(); const seen = { errors: [], writes: [], answers: [] };
  page.on("pageerror", (e) => seen.errors.push(String(e).slice(0, 200)));
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) seen.errors.push(m.text().slice(0, 200)); });
  page.on("request", (r) => { const p = r.url().split("/api/bff")[1]; if (p && r.method() !== "GET") seen.writes.push({ method: r.method(), path: p, body: JSON.parse(r.postData() || "null") }); });
  page.on("response", async (r) => { if (r.request().method() === "POST" && r.url().endsWith("/journeys")) seen.answers.push({ status: r.status(), body: await r.json().catch(() => null) }); });
  const s = { context, page, seen, signIn, lang,
    go: async (to = "/journeys") => { await page.goto(ORIGIN + to); await page.waitForSelector("main h1"); await wait(700); },
    text: () => page.locator("main").innerText(),
    get: (p) => context.request.get(`${ORIGIN}/api/bff${p}`, { headers: { "x-notebook-request": "1" } }).then(async (r) => ({ status: r.status(), body: await r.json().catch(() => null) })),
    // The three questions are always in one order: find crops, check one crop, check a growing crop.
    start: async (goal) => { await page.waitForSelector("ul.places li"); await page.locator("ul.places li button").nth(goal).click(); await wait(400); },
    next: async () => { await page.locator(".guide-ask .btn--primary").click(); await wait(300); },
    fill: async (values) => { for (const [id, value] of Object.entries(values)) { const field = page.locator(`#g-${id}`); await field.evaluate((e) => e.closest("details")?.setAttribute("open", ""));
      if (await field.evaluate((e) => e.tagName === "SELECT")) await field.selectOption(value); else if (await field.evaluate((e) => e.type === "checkbox")) await field.setChecked(value); else await field.fill(value); } },
    ask: async () => { await page.locator(".guide-ask .btn--primary").click(); await page.waitForSelector(".verdict", { timeout: 120000 }); await wait(400); },
    openAll: async () => { await page.evaluate(() => document.querySelectorAll("main details").forEach((d) => d.setAttribute("open", ""))); },
    asks: () => seen.writes.filter((w) => w.path === "/journeys") };
  return s;
}
const inspect = (s) => s.page.evaluate(() => {
  const main = document.querySelector("main"), text = main.innerText;
  return { over: document.documentElement.scrollWidth - innerWidth, dir: document.documentElement.dir, canvases: document.querySelectorAll("canvas").length,
    small: [...main.querySelectorAll("button, select, input:not([type=checkbox])")].filter((e) => e.offsetParent && e.offsetHeight < 32).map((e) => (e.textContent || e.id).slice(0, 30)),
    raw: [...new Set(text.match(/\b(?!unified_v1\b)[a-z0-9]+_[a-z0-9_]+\b|\/api\/\S*|\bplot-\d\b|\bfarm-a\b|undefined|\bNaN\b|\[object|\bzts\b/gi) ?? [])] };
});
const fine = (seen, dir = "ltr") => seen.over <= 0 && !seen.raw.length && !seen.small.length && seen.dir === dir;

/** Everything on the farm that a question must not change. */
const farmState = async (s) => {
  const out = {};
  for (const plot of ["plot-1", "plot-2", "plot-3", "plot-5"]) for (const what of ["/irrigation/status", "/ventilation/status", "/crop-sessions", "/alerts"]) {
    const r = await s.get(`${what}?farm=farm-a&plot=${plot}`); out[`${what} ${plot}`] = `${r.status} ${JSON.stringify(r.body).replace(/"(?:assessed|age|now|checked|generated|server|read|as_of|at)\w*":\s*("[^"]*"|[\d.]+)/gi, "")}`;
  }
  return out;
};
const SOIL = { ph: "6.5", ec: "1500", soil_moisture: "30", soil_temperature: "22" };
const HOW = { "how-ph": "soil_water_1:2", "how-ec": "saturated_paste", "how-soil_moisture": "capacitance_calibrated", "how-soil_temperature": "thermistor" };

/** One journey from the picker to the report and back, on the real farm. */
async function journey(s, id, place, goal, fields) {
  const [environment, scenario] = id.split(":");
  await s.go("/journeys");
  await s.start(goal);
  await s.fill(fields.details ?? {}); await s.next();
  if (Object.keys(fields.more ?? {}).length) await s.fill(fields.more);
  await s.next();
  const review = await s.text(), before = s.asks().length;
  ok("real", `${id}: the review lists the question, and nothing was sent before it`, before === (s.sentBefore ?? 0) && /Nothing has been sent yet/.test(review), { before, review: review.slice(0, 200) });
  await s.ask(); await s.openAll();
  const sent = s.asks().at(-1).body, got = s.seen.answers.at(-1), answer = await s.text(); s.sentBefore = s.asks().length;
  ok("real", `${id}: the farm got this environment, question and place`, sent.environment === environment && sent.scenario === scenario && sent.farm === "farm-a" && sent.plot === PLOT[place], sent);
  ok("real", `${id}: crop ${scenario === "recommend_crop" ? "is not sent" : "is sent"}`, ("crop" in sent) === (scenario !== "recommend_crop"), sent);
  ok("real", `${id}: answered once, 200, for the question asked`, got.status === 200 && got.body.environment === environment && got.body.scenario === scenario && s.asks().length === before + 1, got.status);
  const flags = JSON.stringify(got.body.safety ?? {});
  ok("real", `${id}: every command flag is false`, !/true/.test(flags) && /pumpCommandSent/.test(flags), flags);
  const seen = await inspect(s);
  ok("real", `${id}: answer has no internal words, no sideways scroll, no more than one canvas`, fine(seen) && seen.canvases <= 1, seen);
  const verdict = (await s.page.locator(".verdict h1").innerText()).trim();
  await s.page.getByRole("button", { name: "Open the report" }).click(); await wait(1600); await s.openAll();
  const paper = await s.text();
  const place1 = NAME[place];
  ok("real", `${id}: the report names the place, keeps the question and says when it was asked`, paper.includes(place1) && /What was asked/i.test(paper) && /Asked/i.test(paper), paper.slice(0, 600));
  await s.page.goBack(); await wait(800);
  ok("real", `${id}: back from the report keeps the place`, (await s.text()).length > 0 && (await s.page.locator("header").first().innerText()).includes(place1));
  return { sent, got, answer, paper, verdict, review };
}
const summary = (id, r, extra = {}) => { const b = r.got.body; report.journeys[id] = {
  sent: { fields: Object.keys(r.sent), crop: r.sent.crop ?? null, stage: r.sent.stage ?? null, measurements: r.sent.soil?.measurements ?? null, methods: r.sent.measurement_methods ?? null,
          observations: r.sent.greenhouse_observations ?? null, weather: r.sent.weather?.air_temperature_c ?? null, month: r.sent.month ?? null },
  status: r.got.status, decision: b.decision, shown: r.verdict,
  crops: b.recommendations?.map((c) => [c.crop, c.score, c.status]), ranked: b.ranked, excluded: b.excluded?.length ?? 0,
  rules: b.rules?.map((x) => [x.rule, x.status]), skipped: b.skipped, blocked: b.missing?.blocked?.map((x) => [x.source, x.status]), ...extra }; };

const groups = {
  async journeys() {
    const b = await launch(); let s = await open(b); const before = await farmState(s);
    // House 1 has tomato in season: finding crops must not carry it along.
    let r = await journey(s, "greenhouse:plant_selected_crop", "house", 1, { details: { crop: "tomato", ...SOIL, ...HOW }, more: { month: "4", air_temperature: "24", air_humidity: "70", stage: "vegetative", period: "day" } });
    summary("J4", r);
    ok("real", "J4: every soil number is in the table with the farm's range, and in the report", /6\.5/.test(r.answer) && /1,500/.test(r.answer) && /Check by check: Tomato/.test(r.answer) && /Check by check: Tomato/.test(r.paper), r.answer.slice(0, 1500));
    ok("real", "J4: the score is said not to be a yield or a permission", /not a yield and not permission/.test(r.answer) && /not a yield and not permission/.test(r.paper));
    r = await journey(s, "greenhouse:recommend_crop", "house", 0, { details: { ...SOIL, ...HOW }, more: { air_temperature: "24", air_humidity: "70", stage: "vegetative", period: "day" } });
    summary("J5", r);
    ok("real", "J5: no crop goes with it although one is growing and one was just checked", !JSON.stringify(r.sent).includes("tomato"), r.sent);
    ok("real", "J5: crops left out are named with a reason", /Crops that were not compared/.test(r.answer) && /no check for this kind of place yet/.test(r.answer) && /Crops that were not compared/.test(r.paper));
    const best = r.got.body.recommendations[0], equal = [...r.got.body.recommendations.slice(1), ...r.got.body.others].filter((c) => c.score === best.score).map((c) => c.crop);
    ok("real", "J5: every other crop compared is listed, and equal scores are said to have no order", r.got.body.others.length === r.got.body.ranked - r.got.body.recommendations.length && /Other crops it compared/.test(r.answer) && /Other crops it compared/.test(r.paper) && Boolean(equal.length) === /Equal crops are listed by name/.test(r.answer), { best, equal, others: r.got.body.others });
    report.journeys.J5.others = r.got.body.others.map((c) => [c.crop, c.score]);
    r = await journey(s, "greenhouse:monitor_existing_crop", "house", 2, { details: { stage: "vegetative" }, more: { water: true, medium: "mineral_soil", "w-moisturePct": "29.96", "w-tankLevelPct": "80", "w-doseMl": "150" } });
    summary("J6", r, { irrigation: { decision: r.got.body.irrigation?.decision, reasons: r.got.body.irrigation?.reasons } });
    ok("real", "J6: watering is judged without the climate model or a photo", r.got.body.irrigation?.evaluated && r.got.body.irrigation.decision === "irrigate_recommended" && !r.sent.run_climate_cycle, r.got.body.irrigation);
    ok("real", "J6: 29.96% is shown as 29.96%, not as the 30% limit, in the answer and the report", /29\.96%/.test(r.answer) && /29\.96%/.test(r.paper) && !/30(\.0)?% (VWC )?is below/.test(r.answer + r.paper), r.answer);
    ok("real", "J6: the answer and the report both say nothing was watered", /Nothing was watered/.test(r.answer) && /Nothing was watered/.test(r.paper));
    ok("real", "J6: disease is left to the camera page, with no result claimed", /leaf photo/i.test(r.answer) && !/diseased|healthy/i.test(r.answer));

    await s.page.locator("#scope-select").selectOption({ label: await s.page.locator("#scope-select option", { hasText: "Open block" }).first().innerText() }); await wait(900);
    r = await journey(s, "open_field:plant_selected_crop", "field", 1, { details: { crop: "tomato", ...SOIL, ...HOW }, more: { outdoor: "24", month: "4" } });
    summary("J1", r);
    ok("real", "J1: the outside temperature is sent as outside weather, not as inside air", r.sent.weather?.air_temperature_c === 24 && !r.sent.greenhouse_observations && !r.sent.greenhouse_capability, r.sent);
    r = await journey(s, "open_field:recommend_crop", "field", 0, { details: { ...SOIL, ...HOW, nitrogen: "20", soilType: "clay" }, more: { outdoor: "24" } });
    summary("J2", r, { nutrition: r.got.body.nutrition, texture: r.got.body.texture });
    ok("real", "J2: no crop goes with it although one is growing and one was just checked", !JSON.stringify(r.sent).includes("tomato"), r.sent);
    ok("real", "J2: the nutrient number is noted but not scored, with no amount to add; soil type is shown", /Nitrogen/.test(r.answer) && /clay/i.test(r.answer) && !/kg\/(ha|feddan)|apply \d/i.test(r.answer), r.answer.slice(-2500));
    r = await journey(s, "open_field:monitor_existing_crop", "field", 2, { details: { stage: "fruiting" }, more: { water: true, medium: "mineral_soil", "w-moisturePct": "45", "w-tankLevelPct": "80", "w-doseMl": "150" } });
    summary("J3", r, { irrigation: { decision: r.got.body.irrigation?.decision, reasons: r.got.body.irrigation?.reasons } });
    ok("real", "J3: works in an open field with no greenhouse words", r.got.body.irrigation?.decision === "target_reached" && !/The air, now and next/.test(r.answer) && !/(Window [AB]|roof|Predicted)/.test(r.answer), r.answer);
    await s.page.goto(ORIGIN + "/reports"); await wait(1800); await s.openAll(); const all = await s.text();
    ok("real", "the report of the open field has its three questions and none of House 1's", (all.match(/What was asked/gi) ?? []).length === 3 && !/29\.96/.test(all), (all.match(/What was asked/gi) ?? []).length);
    const after = await farmState(s);
    ok("real", "after all six: watering, windows, seasons and alerts are exactly as before", JSON.stringify(before) === JSON.stringify(after), Object.keys(before).filter((k) => before[k] !== after[k]));
    ok("real", "after all six: the only requests that were not reads are the six questions", s.seen.writes.length === 6 && s.asks().length === 6, s.seen.writes.map((w) => w.path));
    ok("real", "no page error", !s.seen.errors.length, s.seen.errors);
    await b.close();
  },

  async climate() {
    const { PY, V2, FARM } = process.env, tool = path.resolve(HERE, "../ux_r3/tools/six.py");
    const b = await launch(); const s = await open(b); const run = async () => { await s.go(); await s.start(2); await s.fill({ stage: "vegetative" }); await s.next();
      ok("real", "climate is off until the reader ticks it", !(await s.page.locator("#g-climate").isChecked())); await s.fill({ climate: true }); await s.next(); await s.ask(); await s.openAll(); return { sent: s.asks().at(-1).body, got: s.seen.answers.at(-1), answer: await s.text() }; };
    const anchor = new Date(Math.floor(Date.now() / 1000) * 1000 - 25.5 * 60000).toISOString().replace("Z", "+00:00");
    const feed = (a, z) => execFileSync(PY, [tool, V2, FARM, a, z, anchor]).toString();
    feed(0, 3); let r = await run();
    ok("real", "J6 climate, three readings: says 3 of 6 and predicts nothing", r.got.body.climate.awaiting && /3 of 6/.test(r.answer) && !/Predicted air temperature/.test(r.answer), [r.got.body.climate, r.answer.slice(0, 900)]);
    feed(3, 6); r = await run(); const c = r.got.body.climate;
    summary("J6_climate", { ...r, verdict: "see climate" }, { climate: { status: c.status, prediction: c.prediction, rule3: c.rule3?.status, ventilation: r.got.body.ventilation, outdoor: c.outdoor?.status } });
    ok("real", "J6 climate, six readings: a real prediction for this plot", c.predictionPerformed && c.scope?.plot === "plot-1" && c.prediction?.horizonMinutes === 10, c);
    ok("real", "observation, forecast, raw model output and method are shown apart", /Predicted air temperature/.test(r.answer) && /(repeat|last reading)/i.test(r.answer) && /model/i.test(r.answer), r.answer);
    ok("real", "a missing window decision is said, both window positions are named, nothing is executed", /Window A/.test(r.answer) && /Window B/.test(r.answer) && /not executed/.test(r.answer), r.answer.slice(-3000));
    ok("real", "no internal words in the climate answer", !(await inspect(s)).raw.length, await inspect(s));
    await s.page.getByRole("button", { name: "Open the report" }).click(); await wait(1500); await s.openAll(); const paper = await s.text();
    ok("real", "the report shows the same forecast and method", /Predicted air temperature/.test(paper) && /(repeat|last reading)/i.test(paper), paper.slice(0, 3000));
    ok("real", "only the two questions were sent", s.seen.writes.length === 2, s.seen.writes.map((w) => w.path)); await b.close();
  },

  async edges() {
    const b = await launch(); let s = await open(b, { plot: "long" }); await s.go(); await s.start(2); await wait(400); let t = await s.text();
    ok("real", "garlic recorded in a greenhouse: says the farm cannot check it, offers setup, asks nothing", /cannot check Garlic in a greenhouse yet/.test(t) && !(await s.page.locator("#g-stage").count()) && !s.asks().length, t);
    ok("real", "a long Arabic place name fits", fine(await inspect(s)) , await inspect(s));
    await s.context.close(); s = await open(b, { plot: "strip" }); await s.go(); await s.start(2); await wait(400); t = await s.text();
    ok("real", "no season: says so and never starts one", /No crop is recorded as growing here/.test(t) && !s.seen.writes.length, t);
    // Missing is not zero.
    await s.go(); await s.start(0); await s.next(); ok("real", "no reading at all: explained at the field, nothing sent", /Enter at least one soil reading/.test(await s.text()) && !s.asks().length);
    await s.fill({ ph: "1,500" }); await s.next(); ok("real", "a number that could mean two things is asked about", /could mean two numbers/.test(await s.text()) && !s.asks().length);
    await s.fill({ ph: "٦٫٥", ec: "0" }); await s.next(); await s.next(); t = await s.text(); ok("real", "zero is kept and named; the rest is listed as left out", /0 µS\/cm/.test(t) && /Left out:.*soil moisture/i.test(t), t);
    await s.ask(); await s.openAll(); t = await s.text(); const sent = s.asks()[0].body, got = s.seen.answers[0];
    ok("real", "Arabic digits arrive as 6.5 and a missing number is absent, not zero", sent.soil.measurements.ph === 6.5 && sent.soil.measurements.ec === 0 && !("soil_moisture" in sent.soil.measurements), sent.soil);
    ok("real", "without methods the farm's partial answer is shown as partial, and says what to add", got.body.recommendations.every((c) => c.status !== "suitable_per_available") && /how each reading was measured/.test(t) && !/no score/.test(t), t.slice(0, 1800));
    report.partial = { decision: got.body.decision, first: got.body.recommendations[0], shown: await s.page.locator(".verdict h1").innerText() };
    // Example values stay named at the field, the review, the answer and the report.
    await s.go(); await s.start(1); await s.fill({ crop: "wheat" }).catch(() => ok("real", "a crop the farm cannot check is not in the list", true)); await s.fill({ crop: "tomato" });
    await s.page.getByRole("button", { name: "Fill in example readings" }).click(); await wait(200); const marks = await s.page.locator(".source-note").count(); await s.next(); await s.next(); const review = await s.text(); await s.ask(); const answer = await s.text();
    await s.page.getByRole("button", { name: "Open the report" }).click(); await wait(1500); const paper = await s.text();
    ok("real", "example values are named at the field, the review, the answer and the report", marks >= 4 && /example values/.test(review) && /example/.test(answer) && /example/i.test(paper) && s.asks().at(-1).body.soil.source === "example_not_measured", { marks, src: s.asks().at(-1).body.soil.source });
    // Sensor air keeps its age.
    await s.context.close(); s = await open(b); await s.go(); await s.start(1); await s.fill({ crop: "tomato", ph: "6.5" }); await s.next(); await s.page.getByRole("button", { name: /reading/i }).first().click(); await wait(1200); t = await s.text(); const value = await s.page.locator("#g-air_temperature").inputValue();
    ok("real", "air taken from the farm's record keeps its time and that it is demonstration data", value !== "" && (await s.page.locator(".source-note").count()) >= 2 && /\d\d:\d\d\. (Fresh|Late|Stale)\. .*example data, not a measurement/.test(await s.page.locator(".source-note").first().innerText()), [value, await s.page.locator(".source-note").allInnerTexts()]);
    // A serious value: the farm's own cap, shown whole.
    await s.go(); await s.start(1); await s.fill({ crop: "tomato", ...SOIL, ...HOW, ph: "8.6" }); await s.next(); await s.next(); await s.ask(); t = await s.text(); const stress = s.seen.answers.at(-1).body.recommendations[0];
    ok("real", "a serious pH says so, with the farm's own unrounded score", stress.status === "critical_stress_advisory" && /serious stress/.test(t) && t.includes(`${stress.score} out of 100`), [stress.score, t.slice(0, 500)]);
    ok("real", "no page error", !s.seen.errors.length, s.seen.errors); await b.close();
  },

  async timing() {
    const b = await launch(); let s = await open(b); let release = null, held = 0;
    const hold = async () => { await s.page.route("**/api/bff/journeys", async (route) => { held += 1; await new Promise((done) => { release = done; }); await route.continue().catch(() => {}); }); };
    const ready = async () => { await s.go(); await s.start(1); await s.fill({ crop: "tomato", ph: "6.5" }); await s.next(); await s.next(); };
    const pick = async (name) => { const o = s.page.locator("#scope-select option", { hasText: name }).first(); await s.page.locator("#scope-select").selectOption(await o.getAttribute("value")); await wait(900); };
    await hold(); await ready(); await s.page.locator(".guide-ask .btn--primary").dblclick(); await wait(500);
    ok("failure", "a double press sends one question", held === 1, held);
    await pick("Open block"); await pick("House 1"); release(); await wait(1500);
    ok("failure", "House 1, Open block, House 1: the late answer is not shown and not kept", !(await s.page.locator(".verdict").count()) && !(await s.page.evaluate(() => Object.values({ ...sessionStorage }).some((v) => /plant_selected_crop/.test(v)))), await s.page.evaluate(() => Object.keys(sessionStorage)));
    await ready(); await s.page.locator(".guide-ask .btn--primary").click(); await wait(400); await s.page.locator("header button", { hasText: "Sign out" }).click(); await wait(600); release(); await wait(1200);
    ok("failure", "signing out while the farm works: no answer appears or is kept", !(await s.page.locator(".verdict").count()) && !(await s.page.evaluate(() => Object.values({ ...sessionStorage }).some((v) => /plant_selected_crop/.test(v)))));
    await s.context.close(); s = await open(b); await s.page.route("**/api/bff/journeys", (route) => route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ detail: "FARM_UNREACHABLE" }) }));
    await ready(); await s.next(); await wait(500); let t = await s.text();
    ok("failure", "farm unreachable: said plainly, inputs stay, nothing invented", !(await s.page.locator(".verdict").count()) && !/FARM_UNREACHABLE/.test(t) && /6\.5/.test(t), t.slice(0, 900));
    // The season changes on another screen (this one read is doubled; the farm's season is untouched).
    await s.page.unroute("**/api/bff/journeys"); await s.go(); await s.start(2); await s.fill({ stage: "vegetative" }); await s.next(); await s.next();
    await s.page.route("**/api/bff/crop-sessions*", (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ count: 1, cropSessions: [{ cropSessionId: "cs_other", farm: "farm-a", plot: "plot-1", crop: "pepper", status: "ACTIVE", startedAt: 1798037999, endedAt: null, revision: 1 }] }) }));
    const n = s.asks().length; await s.next(); await wait(700); t = await s.text();
    ok("doubled", "a season changed meanwhile: nothing is asked and the new crop is named", s.asks().length === n && /has changed since you opened this page/.test(t) && /Pepper is growing here/.test(t), t.slice(0, 700)); await s.page.unroute("**/api/bff/crop-sessions*");
    // Another account in the same tab.
    await ready(); await s.ask(); await s.go("/reports"); await wait(900); const mine = /What was asked/i.test(await s.text()); await s.signIn("viewer.house1"); await s.go("/reports"); await wait(900); t = await s.text();
    ok("real", "another account in the same tab does not see the kept answer", mine && !/What was asked/i.test(t), mine);
    await b.close();
  },

  async screens() {
    // Arabic phone and English desktop, then each the other way round. Keyboard and reduced motion.
    const b = await launch();
    for (const [lang, theme, size, plot, reduced] of [["ar", "light", [360, 780], "house", true], ["en", "dark", [1366, 900], "field", false], ["ar", "dark", [1366, 900], "field", false], ["en", "light", [390, 844], "house", false]]) {
      const s = await open(b, { lang, theme, size, plot, reduced }), dir = lang === "ar" ? "rtl" : "ltr", bad = [];
      const look = async (step) => { const seen = await inspect(s); if (!fine(seen, dir)) bad.push([step, seen]); };
      const digits = lang === "ar" ? { ph: "٦٫٥", ec: "١٥٠٠", soil_moisture: "٣٠", soil_temperature: "٢٢" } : SOIL;
      for (const goal of [0, 1, 2]) {
        await s.go(); await look(`${goal} choose`); await s.start(goal); await s.fill(goal === 2 ? { stage: "vegetative" } : { ...(goal === 1 ? { crop: "tomato" } : {}), ...digits, ...HOW }); await look(`${goal} details`); await s.next();
        if (goal === 2) { await s.fill({ water: true, medium: "mineral_soil", "w-moisturePct": lang === "ar" ? "٢٩٫٩٦" : "29.96", "w-tankLevelPct": "80", "w-doseMl": "150" }); }
        await look(`${goal} more`); await s.next(); await look(`${goal} review`); await s.ask(); await s.openAll(); await look(`${goal} answer`);
        if (goal === 2) { const t = await s.text(); if (!(lang === "ar" ? /٢٩٫٩٦/ : /29\.96/).test(t)) bad.push(["moisture", t.slice(0, 900)]); }
        if (lang === "ar") { const q = await s.page.evaluate(() => [...document.querySelectorAll("main p, main li, main dd, main td, main th, main h1, main h2, main dt")].filter((e) => !e.closest("q") && !e.querySelector("p,li,dd,td,q") && /[A-Za-z]{4,}/.test(e.innerText.replace(/VWC|CatBoost|unified_v1|House 1|Open block/g, ""))).map((e) => e.innerText.slice(0, 80))); if (q.length) bad.push([`${goal} English left in Arabic`, q]); }
      }
      await s.go("/reports"); await wait(900); await s.openAll(); await look("report");
      ok("real", `${lang} ${theme} ${size[0]} px${reduced ? ", reduced motion" : ""}: three questions and the report, every step fits and reads in plain words`, !bad.length && !s.seen.errors.length && s.asks().length === 3, [bad, s.seen.errors]);
      if (reduced) ok("real", "reduced motion: nothing keeps moving", await s.page.evaluate(() => document.getAnimations().filter((a) => a.playState === "running" && (a.effect.getComputedTiming().iterations === Infinity)).length) === 0);
      await s.context.close();
    }
    const s = await open(b), press = async (key, n = 1) => { for (let i = 0; i < n; i += 1) await s.page.keyboard.press(key); };
    const to = async (test) => { for (let i = 0; i < 90; i += 1) { await press("Tab"); if (await s.page.evaluate(test)) return true; } return false; };
    await s.go(); const a = await to(() => document.activeElement.matches("ul.places li:nth-child(2) button")); await press("Enter"); await wait(400);
    const h = await s.page.evaluate(() => document.activeElement.tagName); const c = await to(() => document.activeElement.id === "g-crop"); await s.page.keyboard.type("Tom"); await to(() => document.activeElement.id === "g-ph"); await s.page.keyboard.type("6.5"); await press("Enter"); await wait(400); await to(() => document.activeElement.matches(".guide-ask .btn--primary")); await press("Enter"); await wait(400); await to(() => document.activeElement.matches(".guide-ask .btn--primary")); await press("Enter"); await s.page.waitForSelector(".verdict", { timeout: 60000 });
    ok("real", "keyboard only: from the picker to an answer, starting each step at its heading", a && c && h === "H1" && s.asks()[0].body.crop === "tomato", [a, c, h]);
    await b.close();
  },

  async handoffs() {
    const b = await launch(true); const s = await open(b, { plot: "field" }); const t0 = Date.now(); await s.page.goto(ORIGIN + "/journeys"); await s.page.locator("ul.places li button").nth(2).click(); const early = Date.now() - t0;
    ok("real", "a question can be opened before the 3D scene has finished", early < 8000, early);
    await s.go("/overview"); await wait(900); await s.page.locator("nav").getByText("Crop guide").first().click(); await wait(900);
    ok("real", "from the dashboard, the guide opens for the same place", /Open block is recorded as: Open field/.test(await s.text()), (await s.text()).slice(0, 300));
    await s.go(); await wait(3500); const first = await inspect(s); ok("real", "one 3D canvas on the first step, none on the others", first.canvases === 1, first.canvases);
    await s.start(2); ok("real", "no canvas while answering", (await inspect(s)).canvases === 0); await s.fill({ stage: "vegetative" }); await s.next(); await s.next(); await s.ask();
    await s.page.getByRole("button", { name: "Ask about watering" }).click(); await wait(1300); let t = await s.text(); ok("real", "the irrigation page opens for the same place and starts nothing", /irrigation/.test(s.page.url()) && (await s.page.locator("header").first().innerText()).includes("Open block") && s.seen.writes.length === 1, s.seen.writes.map((w) => w.path));
    await s.page.goBack(); await wait(700); await s.go("/journeys"); await s.start(2); await s.fill({ stage: "vegetative" }); await s.next(); await s.next(); await s.ask(); await s.page.getByRole("button", { name: "Take a leaf photo" }).click(); await wait(1500); t = await s.text();
    ok("real", "the camera page opens for the same place, and no old photo result is attached", /camera/.test(s.page.url()) && (await s.page.locator("header").first().innerText()).includes("Open block") && !/confidence/i.test(t), t.slice(0, 700));
    // A made pattern, not a leaf: it only shows what the page says when the farm cannot judge a photo.
    const picture = { name: "pattern.png", mimeType: "image/png", buffer: pattern(256) };
    const judge = async () => { await s.page.locator("input[type=file]").setInputFiles(picture); await wait(700); const n = s.seen.writes.length; await s.page.getByRole("button", { name: "Analyse now" }).click(); await wait(2500);
      const said = await s.text(); return { said, sent: s.seen.writes.slice(n).map((w) => w.path) }; };
    const HONEST = /(not available|unavailable|not loaded|not installed|cannot|could not|not registered|No disease model|refused)/i, CLAIM = /blight|mildew|mosaic|healthy|%\s*confiden/i, lines = (x) => x.split("\n").filter((l) => HONEST.test(l)).slice(0, 5);
    let photo = await judge(); report.disease = { tomato: { requests: photo.sent, said: lines(photo.said) } };
    ok("real", "tomato, with no disease model on this machine: the page says so and names no disease", photo.sent.length === 1 && HONEST.test(photo.said) && !CLAIM.test(photo.said), photo.said.slice(-1500));
    await s.page.locator("#scope-select").selectOption("farm-a::plot-3"); await wait(900); await s.go("/camera"); await wait(900); 
    photo = await judge(); report.disease.garlic = { requests: photo.sent, said: lines(photo.said) };
    ok("real", "garlic, a crop with no leaf model: no result and no other crop's model used", HONEST.test(photo.said) && !CLAIM.test(photo.said) && !photo.sent.some((p) => /tomato|cucumber/.test(p)), photo.said.slice(-1500));
    await b.close();
  }
};
function pattern(n) { // a small RGB picture as PNG
  const chunk = (type, data) => { const head = Buffer.alloc(4); head.writeUInt32BE(data.length); const body = Buffer.concat([Buffer.from(type), data]); const crc = Buffer.alloc(4); crc.writeUInt32BE(crc32(body)); return Buffer.concat([head, body, crc]); };
  const size = Buffer.alloc(13); size.writeUInt32BE(n, 0); size.writeUInt32BE(n, 4); size[8] = 8; size[9] = 2;
  const rows = Buffer.alloc(n * (n * 3 + 1)); for (let y = 0; y < n; y += 1) for (let x = 0; x < n; x += 1) { const at = y * (n * 3 + 1) + 1 + x * 3, grain = Math.imul(x * 374761393 + y * 668265263, 1274126177) >>> 24, on = Math.hypot(x - n / 2, y - n / 2) < n / 3; rows[at] = (on ? 40 : 150) + (grain >> 2); rows[at + 1] = (on ? 110 : 140) + (grain >> 1); rows[at + 2] = 40 + (grain >> 3); }
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk("IHDR", size), chunk("IDAT", deflateSync(rows)), chunk("IEND", Buffer.alloc(0))]);
}
const started = Date.now();
for (const [name, run] of Object.entries(groups)) { if (ONLY && !ONLY.includes(name)) continue; rows = []; console.log(name); try { await run(); } catch (error) { ok("real", `${name} ran to its end`, false, String(error).slice(0, 900)); } report.groups[name] = rows; }
const all = Object.values(report.groups).flat(); report.total = all.length; report.passed = all.filter((r) => r.pass).length; report.by = Object.fromEntries(["real", "doubled", "failure"].map((k) => [k, all.filter((r) => r.from === k).length]));
writeFileSync(FILE, JSON.stringify(report, null, 1) + "\n"); console.log(`${report.passed}/${report.total} in ${Math.round((Date.now() - started) / 1000)} s`); process.exit(report.passed === report.total ? 0 : 1);
