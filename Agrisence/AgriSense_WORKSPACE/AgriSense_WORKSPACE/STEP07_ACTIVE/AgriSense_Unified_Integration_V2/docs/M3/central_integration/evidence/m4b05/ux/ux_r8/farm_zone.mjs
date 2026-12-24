/**
 * UX-R8 GUI closure 1: the times on /simulation are in the practice farm's zone and name it. The built
 * app, the bridge and the real farm service on a throwaway farm. Text and DOM only. Not an acceptance.
 *
 *   node farm_zone.mjs <result file>      needs a fresh farm
 *
 * The zone Africa/Cairo is written to the practice farm of the throwaway farm by this script, and so is
 * one that does not exist. The missing zone is made on purpose: the farm gives every farm it describes a
 * zone, so the answer to the page is changed on its way.
 */
import { HEAD, ORIGIN, UX_OWNER, fine, inspect, launch, layout, report, sign, until, wait } from "./lib.mjs";
const [, , FILE] = process.argv, { ok, notes, save } = report(FILE, "farm-zone");
const BENCH = { farm: "synthetic-lab", plot: "bench-1" }, LABEL = "Synthetic bench (not a real farm)";
const plain = (text) => text.replace(/[\u200e\u200f\u061c\u2066-\u2069]/g, "").replace(/\u202f/g, " ").replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x660));
/** The clock a zone shows for a moment, by plain arithmetic: none of the page's own means is used. */
const clock = (at, hours, ar) => { const d = new Date(at + hours * 3600e3), h = d.getUTCHours(), two = (n) => String(n).padStart(2, "0"), rest = `${two(d.getUTCMinutes())}:${two(d.getUTCSeconds())}`;
  return ar ? `${h % 12 || 12}:${rest} ${h < 12 ? "ص" : "م"}` : `${two(h)}:${rest}`; };
const browser = await launch();
async function open(lang, device, size, blank = false) {
  const context = await browser.newContext({ viewport: { width: size[0], height: size[1] }, timezoneId: device, reducedMotion: "reduce" });
  await context.addInitScript((value) => localStorage.setItem("agrisense.notebook.locale", value), lang);
  if ((await sign(context, UX_OWNER)).status() !== 200) throw new Error("sign-in failed");
  const page = await context.newPage(), errors = [], writes = []; page.on("pageerror", (e) => errors.push(String(e).slice(0, 200)));
  page.on("request", (q) => { if (q.method() !== "GET" && q.url().includes("/api/")) writes.push(`${q.method()} ${new URL(q.url()).pathname}`); });
  if (blank) await page.route("**/api/bff/farms", async (route) => { const answer = await route.fetch(), body = await answer.json(); for (const farm of body.farms) if (farm.farm === BENCH.farm) farm.timezone = null; await route.fulfill({ response: answer, json: body }); });
  await page.goto(`${ORIGIN}/simulation`); await page.waitForSelector("main h1");
  return { context, page, errors, writes };
}
const send = (context, method, path, data) => context.request.fetch(`${ORIGIN}/api/bff${path}`, { method, headers: HEAD, data });
const record = async (context) => (await (await send(context, "GET", "/farms")).json()).farms.find((farm) => farm.farm === BENCH.farm);
/** One press of "Read again", and what the page then says. */
async function read(s) {
  const line = s.page.locator(".practice-held > .hint"), old = await line.textContent(), from = Date.now(); await wait(1100);
  const began = Date.now(); await s.page.locator('[data-action="practice-read"]').click(); await until(async () => (await line.textContent()) !== old, 8000);
  return { text: await line.textContent(), from: began, to: Date.now(), waited: began - from };
}
const says = (got, hours, ar, form) => { for (let at = got.from - 1000; at <= got.to + 1000; at += 1000) if (plain(got.text) === form(clock(at, hours, ar))) return true; return false; };
try {
  const first = await open("en", "Asia/Tokyo", [1366, 900]);
  await first.page.locator(".setup .btn--primary").click(); if (!await until(async () => await first.page.locator(".practice-held").count() === 1, 30000)) throw new Error("practice plot was not set up");
  notes.zone_after_setup = (await record(first.context)).timezone; ok("the farm's own record of the practice farm names a zone", notes.zone_after_setup === "UTC", notes.zone_after_setup);
  // A watering that stays open, so that the page also has a "Checked at".
  const made = await send(first.context, "POST", "/irrigation/simulation", { ...BENCH, stage: "vegetative", medium: "mineral_soil", moistureMethod: "capacitive_calibrated", moisturePct: 25, doseMl: 35, tankLevelPct: 80, maxDailyMl: 5000, maxCycleMl: 1000, maxRunS: 20, flowMlPerMin: 105 });
  ok("a practice watering is open for the check line", made.status() === 200, (await made.text()).slice(0, 300)); const kept = JSON.stringify((await (await send(first.context, "GET", `/irrigation/status?farm=${BENCH.farm}&plot=${BENCH.plot}`)).json()).lastOperation);
  const seen = notes.seen = [];
  const FORMS = { en: { utc: (c) => `Read at ${c}, UTC time.`, cairo: (c) => `Read at ${c}, Egypt time.`, none: (c) => `Read at ${c} UTC (the practice farm's time zone is not known).` },
    ar: { utc: (c) => `قُرئت الساعة ${c} بتوقيت UTC.`, cairo: (c) => `قُرئت الساعة ${c} بتوقيت مصر.`, none: (c) => `قُرئت الساعة ${c} بتوقيت UTC (المنطقة الزمنية للمزرعة التجريبية غير معروفة).` } };
  const TAIL = { en: { utc: ", UTC time.", cairo: ", Egypt time.", none: " UTC (the practice farm's time zone is not known)." }, ar: { utc: " بتوقيت UTC.", cairo: " بتوقيت مصر.", none: " بتوقيت UTC (المنطقة الزمنية للمزرعة التجريبية غير معروفة)." } };
  for (const [kind, stored] of [["utc", null], ["cairo", "Africa/Cairo"], ["none", null], ["none", "Mars/Olympus"]]) {
    if (stored) { const now = await record(first.context), put = await send(first.context, "PUT", `/farms/${BENCH.farm}`, { label: LABEL, timezoneName: stored, expectedRevision: now.revision }); ok(`the throwaway farm now holds ${stored}`, put.status() === 200 && (await record(first.context)).timezone === stored, put.status()); }
    for (const [lang, device, size] of [["en", "Asia/Tokyo", [1366, 900]], ["ar", "America/New_York", [390, 844]]]) {
      const s = await open(lang, device, size, kind === "none" && !stored), name = `${stored ?? (kind === "none" ? "no zone" : "UTC")}, ${lang}, device ${device}`;
      await until(async () => await s.page.locator(".practice-held").count() === 1); const got = await read(s), ar = lang === "ar"; seen.push({ name, read: got.text });
      ok(`${name}: the reading is given in the right zone and names it`, says(got, kind === "cairo" ? 2 : 0, ar, FORMS[lang][kind]), got);
      await s.page.getByRole("button", { name: ar ? "افحص مرة أخرى" : "Check again", exact: true }).click(); const mark = ar ? "فُحص في" : "Checked at";
      await until(async () => plain((await s.page.locator(".verdict").textContent())).includes(mark)); const line = (await s.page.locator(".verdict .small").allTextContents()).find((text) => text.includes(mark)) ?? ""; seen.at(-1).checked = line;
      ok(`${name}: "Checked at" uses the same zone`, plain(line).endsWith(TAIL[lang][kind]) && new RegExp(clock(Date.now(), kind === "cairo" ? 2 : 0, ar).split(":")[0] + ":").test(plain(line)), line);
      const page = await inspect(s); ok(`${name}: direction, words and widths are in order`, fine(page, ar ? "rtl" : "ltr") && (await layout(s)).length === 0, { page, layout: await layout(s) });
      // The full stop ends the sentence: furthest left on the last line in Arabic, furthest right in English.
      const end = await s.page.evaluate(() => { const node = document.querySelector(".practice-held > .hint").firstChild, box = (i) => { const r = document.createRange(); r.setStart(node, i); r.setEnd(node, i + 1); return r.getBoundingClientRect(); };
        const all = [...node.data].map((c, i) => [c, box(i)]).filter(([c, b]) => b.width > 0.5), last = all.at(-1); const same = all.filter(([, b]) => Math.abs(b.bottom - last[1].bottom) < 6); return { dot: last[0], left: same.every(([, b]) => b.left >= last[1].left - 0.5), right: same.every(([, b]) => b.right <= last[1].right + 0.5) }; });
      ok(`${name}: the sentence ends on the right side`, end.dot === "." && (ar ? end.left : end.right), end);
      ok(`${name}: opening, reading and checking wrote nothing, and no page error`, s.writes.length === 0 && s.errors.length === 0, { writes: s.writes, errors: s.errors });
      await s.context.close();
    }
  }
  const after = JSON.stringify((await (await send(first.context, "GET", `/irrigation/status?farm=${BENCH.farm}&plot=${BENCH.plot}`)).json()).lastOperation);
  ok("the farm's record of the watering is unchanged after all of this", after === kept, { kept, after });
  await first.context.close();
} catch (error) { ok("the run came to its end", false, String(error).slice(0, 500)); } finally { await browser.close(); save(); }
