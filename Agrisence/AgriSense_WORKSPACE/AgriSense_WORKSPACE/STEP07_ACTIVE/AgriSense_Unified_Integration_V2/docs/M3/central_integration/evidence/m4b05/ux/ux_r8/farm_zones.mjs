/**
 * UX-R8 GUI closure 2: every grower page gives a farm's times in the farm's own zone and names it; the
 * session's end is in the device's; the practice farm gets Egypt time from the page's own setup. The built
 * app, the bridge and the real farm service on a throwaway farm. Text and DOM only. Not an acceptance.
 *
 *   python farm_zones_seed.py ; node farm_zones.mjs <result file>      needs a fresh throwaway farm
 *
 * The zones Asia/Riyadh and Mars/Olympus are written to the throwaway farm. The farm service gives every
 * farm it describes a zone, so the missing and the empty one are made by changing its answer on the way.
 */
import { HEAD, ORIGIN, UX_OWNER, fine, inspect, launch, layout, report, sign, until, wait } from "./lib.mjs";
const [, , FILE] = process.argv, { ok, notes, save } = report(FILE, "farm-zones");
const FARM = "farm-a", PLACE = { farm: FARM, plot: "plot-1" }, AT = `farm=${FARM}&plot=plot-1`, BENCH = "synthetic-lab", LABEL = "Synthetic bench (not a real farm)";
const plain = (text) => text.replace(/[\u200e\u200f\u061c\u2066-\u2069]/g, "").replace(/[\u202f\u00a0]/g, " ").replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x660));
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sept", "Oct", "Nov", "Dec"], two = (n) => String(n).padStart(2, "0");
/** A moment as a clock so many hours from UTC shows it, by plain arithmetic: none of the page's own means is used. */
const shown = (at, hours, ar) => { const d = new Date(Date.parse(at) + hours * 3600e3), h = d.getUTCHours(), m = two(d.getUTCMinutes());
  return ar ? `${d.getUTCDate()}/${d.getUTCMonth() + 1}/${d.getUTCFullYear()}، ${h % 12 || 12}:${m} ${h < 12 ? "ص" : "م"}` : `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}, ${two(h)}:${m}`; };
const DATED = { en: /\d{1,2} [A-Z][a-z]{2,3} \d{4}, \d{2}:\d{2}/g, ar: /\d{1,2}\/\d{1,2}\/\d{4}، \d{1,2}:\d{2} [صم]/g };
const NAME = { en: { riyadh: ", Saudi Arabia time", cairo: ", Egypt time", none: " UTC (the farm's time zone is not known)" }, ar: { riyadh: " بتوقيت المملكة العربية السعودية", cairo: " بتوقيت مصر", none: " بتوقيت UTC (المنطقة الزمنية للمزرعة غير معروفة)" } };
const browser = await launch();
async function open(lang, device, size, change) {
  const context = await browser.newContext({ viewport: { width: size[0], height: size[1] }, timezoneId: device, reducedMotion: "reduce" });
  await context.addInitScript(([value, place]) => { localStorage.setItem("agrisense.notebook.locale", value); localStorage.setItem("agrisense.notebook.scope", place); }, [lang, JSON.stringify(PLACE)]);
  if ((await sign(context, UX_OWNER)).status() !== 200) throw new Error("sign-in failed");
  const page = await context.newPage(), errors = [], writes = [], reads = new Set(); page.on("pageerror", (e) => errors.push(String(e).slice(0, 200)));
  page.on("request", (q) => { const path = q.url().split("/api/bff")[1]; if (!path) return; if (q.method() === "GET") reads.add(path); else writes.push(`${q.method()} ${path}`); });
  if (change !== undefined) await page.route("**/api/bff/farms", async (route) => { const answer = await route.fetch(), body = await answer.json(); for (const farm of body.farms) if (farm.farm === FARM) farm.timezone = change; await route.fulfill({ response: answer, json: body }); });
  return { context, page, errors, writes, reads, text: async () => plain(await page.locator("main").innerText()) };
}
const send = (context, method, path, data) => context.request.fetch(`${ORIGIN}/api/bff${path}`, { method, headers: HEAD, data }), read = async (context, path) => (await send(context, "GET", path)).json();
const record = async (context, id) => (await read(context, "/farms")).farms.find((farm) => farm.farm === id);
const setZone = async (context, id, zone) => { const now = await record(context, id), put = await send(context, "PUT", `/farms/${id}`, { label: now.label, timezoneName: zone, expectedRevision: now.revision }); return put.status() === 200 && (await record(context, id)).timezone === zone; };
/** What the farm holds, without the zone that this script sets and without what a clock changes. */
const stored = async (context) => { const { timezone: _z, revision: _r, ...farm } = await record(context, FARM), water = await read(context, `/irrigation/status?${AT}`);
  return JSON.stringify({ farm, water: [water.accounting, water.history], seasons: await read(context, "/crop-sessions"), alerts: (await read(context, `/alerts?${AT}`)).alerts, photos: (await read(context, `/captures?${AT}&limit=20`)).captures, requests: (await read(context, `/capture-requests?${AT}`)).requests }); };
try {
  const first = await open("en", "Asia/Tokyo", [1366, 900]), c = first.context;
  const made = await send(c, "POST", "/irrigation/simulation", { ...PLACE, stage: "vegetative", medium: "mineral_soil", moistureMethod: "capacitive_calibrated", moisturePct: 25, doseMl: 35, tankLevelPct: 80, maxDailyMl: 5000, maxCycleMl: 1000, maxRunS: 20, flowMlPerMin: 105 });
  ok("a simulated watering is on record on the throwaway farm", made.status() === 200, (await made.text()).slice(0, 300));
  const water = (await read(c, `/irrigation/status?${AT}`)).lastOperation, alert = (await read(c, `/alerts?${AT}`)).alerts[0], photo = (await read(c, `/captures?${AT}&limit=20`)).captures[0], points = (await read(c, `/observations?${AT}&hours=24`)).points;
  const plan = await read(c, `/captures/schedules?${AT}`), vent = await read(c, `/ventilation/status?${AT}&window=a`), asked = (await read(c, `/capture-requests?${AT}`)).requests.filter((row) => row.requestId !== photo.requestId).map((row) => row.requestedAtUtc).sort().at(-1), season = (await read(c, "/crop-sessions")).cropSessions.find((row) => row.farm === FARM && row.plot === "plot-1");
  const held = await stored(c), moments = { alert: alert.lastSeenUtc, photo: photo.admittedAtUtc, asked, due: plan.schedules[0].nextDueUtc, water: water.createdAtUtc, vent: vent.state.initializationTimestamp, reading: points.at(-1).observedAtUtc, season: new Date(season.startedAt * 1000).toISOString() }; notes.moments_utc = moments;
  const seen = notes.seen = [], asks = {}, ends = {};
  const PAGES = [["alerts", ["alert"]], ["camera", ["photo", "asked", "due"]], ["irrigation", ["water"]], ["ventilation", ["vent"]], ["overview", ["asked"]]];
  for (const [kind, zone, how] of [["cairo", "Africa/Cairo", "as provisioned"], ["riyadh", "Asia/Riyadh", "stored"], ["none", "Mars/Olympus", "stored"], ["none", null, "missing"], ["none", "", "empty"]]) {
    if (how === "stored") ok(`the throwaway farm now holds ${zone}`, await setZone(c, FARM, zone));
    for (const [lang, device, size] of [["en", "Asia/Tokyo", [1366, 900]], ["ar", "America/New_York", [390, 844]]]) {
      const s = await open(lang, device, size, how === "missing" || how === "empty" ? zone : undefined), ar = lang === "ar", hours = { cairo: 2, riyadh: 3, none: 0 }[kind], off = device === "Asia/Tokyo" ? 9 : -5, tag = `${how === "stored" ? zone : how === "missing" ? "no zone" : how === "empty" ? "an empty zone" : "Africa/Cairo"}, ${lang}, device ${device}`;
      const name = NAME[lang][kind];
      for (const [path, marks] of PAGES) {
        await s.page.goto(`${ORIGIN}/${path}`); if (path === "camera") await s.page.locator(".leaf-way .types button:not([disabled])").nth(1).click(); const want = marks.map((mark) => shown(moments[mark], hours, ar) + name);
        await until(async () => { const text = await s.text(); return want.every((entry) => text.includes(entry)); }, 12000); if (path === "overview") await until(async () => await s.page.locator("#now-title").count() === 1);
        const text = await s.text(), device_ = marks.map((mark) => shown(moments[mark], off, ar)), missing = want.filter((entry) => !text.includes(entry)); seen.push({ page: path, tag, shows: want });
        ok(`${path}, ${tag}: ${marks.join(", ")} in the farm's time, with its name`, !missing.length && !device_.some((entry) => text.includes(entry)), { missing, text: text.slice(0, 1800) });
        // Every date with an hour says whose it is. The short list of steps of an alert is headed by its zone instead.
        const steps = path === "alerts" ? await s.page.locator("main small").allInnerTexts() : [], bare = [...text.matchAll(DATED[lang])].filter((m) => !text.slice(m.index + m[0].length).startsWith(name) && !steps.some((step) => plain(step).trim() === m[0]));
        ok(`${path}, ${tag}: no other time without its zone`, !bare.length && (path !== "alerts" || text.includes((ar ? "الأوقات" : "Times") + "\n" + name.replace(/^,? ?ب?/, ""))), bare.map((m) => text.slice(Math.max(0, m.index - 60), m.index + 90)));
        if (path === "overview") ok(`${path}, ${tag}: the readings, the chart and the check name it too`, text.includes(ar ? `الأوقات ب${name.replace(/^ ب/, "")}.` : `Times are in ${name.replace(/^,? /, "")}.`) && (kind === "none" ? !/Times shown in|الأوقات بتوقيت \S+\/|Tokyo|New York/.test(text) : true) && new RegExp(`(Checked at|فُحص في|آخر فحص|فُحصت)[^\n]*${name.slice(0, 5)}`).test(text), text.slice(0, 2500));
        const page = await inspect(s), out = await layout(s); ok(`${path}, ${tag}: direction, words and widths are in order`, fine(page, ar ? "rtl" : "ltr") && !out.length, { page, out });
      }
      // The guide says when the last sensor reading was taken.
      await s.page.goto(`${ORIGIN}/journeys`); await s.page.getByRole("button", { name: ar ? /ابحث عن محاصيل تناسب تربتي/ : /Find crops for my soil/ }).first().click(); await s.page.locator("#g-ph").fill("6"); await s.page.getByRole("button", { name: ar ? "متابعة" : "Continue", exact: true }).click();
      await s.page.getByRole("button", { name: ar ? "استخدم آخر قراءة من الحسّاس" : "Use the last sensor reading" }).click(); const want = shown(moments.reading, hours, ar) + name; await until(async () => (await s.text()).includes(want)); const guide = await s.text();
      ok(`journeys, ${tag}: the reading is dated in the farm's time, with its name`, guide.includes(want) && !guide.includes(shown(moments.reading, off, ar)), guide.slice(0, 1500)); ok(`journeys, ${tag}: direction, words and widths are in order`, fine(await inspect(s), ar ? "rtl" : "ltr") && !(await layout(s)).length, { page: await inspect(s), out: await layout(s) });
      await s.page.goto(`${ORIGIN}/setup`); await s.page.waitForLoadState("networkidle"); const day = shown(moments.season, hours, ar).split(ar ? "،" : ",")[0] + (kind === "none" ? name : ""); await until(async () => (await s.text()).includes(day)); ok(`setup, ${tag}: the crop's first day is the farm's day${kind === "none" ? ", marked UTC" : ""}`, (await s.text()).includes(day), (await s.text()).slice(0, 1200));
      await s.page.goto(`${ORIGIN}/history`); const line = kind === "none" ? (ar ? /المنطقة الزمنية للمزرعة غير معروفة\. الأوقات بتوقيت هذا الجهاز، America\/New York\./ : /The farm's time zone is not known\. Times are in this device's time zone, Asia\/Tokyo\./) : new RegExp(ar ? `الأوقات${name}\\.` : `Times are in${name.slice(1)}\\.`); await until(async () => line.test(await s.text())); ok(`history, ${tag}: the page says whose zone it uses`, line.test(await s.text()), (await s.text()).slice(0, 900));
      // The end of the session belongs to the account.
      await s.page.goto(`${ORIGIN}/settings`); await s.page.waitForLoadState("networkidle"); const until_ = (await read(s.context, "/session")).expiresAtUtc, end = shown(until_, off, ar) + (ar ? " (المنطقة الزمنية لهذا الجهاز: America/New York)" : " (time zone of this device: Asia/Tokyo)"); await until(async () => (await s.text()).includes(end)); ends[tag] = end;
      ok(`settings, ${tag}: the session ends in the device's time, and says so`, (await s.text()).includes(end), { end, text: (await s.text()).slice(0, 1500) });
      ok(`${tag}: looking wrote nothing, and no page error`, !s.writes.length && !s.errors.length, { writes: s.writes, errors: s.errors });
      // History asks from the start of a day, so its reads are left out where the farm has no zone. The rest is the same for every zone.
      asks[tag] = [...s.reads].filter((path) => !/start=|from=/.test(path)).sort().join("\n"); await s.context.close();
    }
  }
  ok("the pages asked the farm the same whatever its zone was", new Set(Object.values(asks)).size === 1, asks); notes.reads = Object.values(asks)[0].split("\n");
  ok("nothing the farm holds has changed, apart from the zone this script set", held === await stored(c), { held, now: await stored(c) });

  // The practice farm, with the UTC that the setup used to write.
  const run = async (s) => { await s.page.goto(`${ORIGIN}/simulation`); const go = s.page.getByRole("button", { name: "Set it up", exact: true }); await until(async () => await go.count() === 1 || /Read at/.test(await s.text())); const said = await s.text(), before = s.writes.length;
    if (await go.count() === 0) { await s.page.locator("details.explain summary").last().click(); await s.page.getByRole("button", { name: "Check the practice plot setup", exact: true }).click(); } await go.waitFor(); const offer = await s.text(); await go.click(); await until(async () => await go.count() === 0, 30000); await until(async () => /Read at/.test(await s.text())); await wait(500); return { said, before, offer, after: await s.text() }; };
  await setZone(c, FARM, "Asia/Riyadh"); ok("the practice farm holds UTC, as the old setup left it", await setZone(c, BENCH, "UTC")); const real = JSON.stringify(await record(c, FARM)), old = await record(c, BENCH), bench = `farm=${BENCH}&plot=bench-1`, pump = JSON.stringify((await read(c, `/irrigation/status?${bench}`)).accounting);
  const s = await open("en", "Asia/Tokyo", [1366, 900]), one = await run(s), now = await record(c, BENCH);
  ok("opening the page wrote nothing", one.before === 0, s.writes); ok("the page says before the press that UTC becomes Egypt time", /If the practice farm is still on UTC, it changes to Egypt time\. Your own farms do not change\./.test(one.offer), one.offer.slice(0, 1500));
  ok("the page's own setup gave the existing practice farm Africa/Cairo", now.timezone === "Africa/Cairo" && now.label === LABEL && now.revision === old.revision + 1, now); ok("its times are then Egypt's, and named", /Read at \d\d:\d\d:\d\d, Egypt time\./.test(one.after), one.after.slice(0, 900));
  ok("no grower farm was written to", s.writes.filter((w) => w.startsWith("PUT")).every((w) => w.includes(`/farms/${BENCH}`)) && JSON.stringify(await record(c, FARM)) === real, s.writes); ok("the practice water of the day is counted as before", JSON.stringify((await read(c, `/irrigation/status?${bench}`)).accounting) === pump); notes.setup_writes = s.writes;
  await setZone(c, BENCH, "UTC"); const writes = s.writes.length, two_ = await run(s); ok("a practice place in use shows UTC until its owner runs the setup again, and a visit writes nothing", two_.before === writes && /Read at \d\d:\d\d:\d\d, UTC time\./.test(two_.said), two_.said.slice(0, 900));
  ok("running it again then gives Egypt time", (await record(c, BENCH)).timezone === "Africa/Cairo" && /Read at \d\d:\d\d:\d\d, Egypt time\./.test(two_.after), two_.after.slice(0, 900));
  await setZone(c, BENCH, "Asia/Riyadh"); await run(s); ok("a zone somebody chose for the practice farm stays", (await record(c, BENCH)).timezone === "Asia/Riyadh"); await setZone(c, BENCH, "Africa/Cairo");
  ok("the setup gave no page error", !s.errors.length, s.errors); await s.context.close(); await c.close();
} catch (error) { ok("the run came to its end", false, String(error.stack ?? error).slice(0, 900)); } finally { await browser.close(); save(); }
