/**
 * UX-R8 P0-1: the reply to "open a practice watering" is lost. The built app, the bridge and the real
 * farm service run; the farm is a throwaway one and the watering is simulated. The loss is made on
 * purpose by this script. Not an acceptance.
 *
 *   late      the page's request is held up: the page gets no reply, the farm is read empty, and the
 *             same request reaches the farm only later
 *   accepted  the farm accepts at once and only the reply is thrown away
 *   never     the request never leaves; nothing proves that, so the page may not claim it
 *   down      the farm's port refuses the connection, which proves that nothing was opened
 *   invalid   the request is refused as invalid
 *
 *   node pump_late_open.mjs <result file> <case> <en|ar>      one case per fresh farm
 *   `down` needs UX_FARM_STOP and UX_FARM_START: commands that stop and start that farm service.
 */
import { execSync } from "node:child_process";
import { HEAD, ORIGIN, UX_OWNER, launch, locale, report, sign, until, wait } from "./lib.mjs";
const [, , FILE, CASE, LANG = "en"] = process.argv, AR = LANG === "ar", { ok, notes, save } = report(FILE, `${CASE}-${LANG}`);
const W = AR ? { on: "المضخة التجريبية تعمل.", off: "المضخة التجريبية متوقفة.", unknown: "المضخة التجريبية: حالتها غير معروفة الآن.", check: "افحص مرة أخرى", cancel: "ألغِ هذا الري", none: "لم يبدأ أي ري تجريبي", open: "ما زال هناك ري تجريبي مفتوح", may: "ربما يصل الطلب إلى المزرعة لاحقًا" }
  : { on: "Practice pump is running.", off: "Practice pump is off.", unknown: "Practice pump: not known right now.", check: "Check again", cancel: "Cancel this watering", none: "No practice watering was opened", open: "A practice watering is still open", may: "It may still reach the farm" };
const browser = await launch();
try {
  const context = await browser.newContext({ viewport: AR ? { width: 390, height: 844 } : { width: 1366, height: 900 } }); await locale(context, LANG);
  if ((await sign(context, UX_OWNER)).status() !== 200) throw new Error("sign-in failed");
  const farm = async () => (await (await context.request.get(`${ORIGIN}/api/bff/irrigation/status?farm=synthetic-lab&plot=bench-1`, { headers: HEAD })).json());
  const page = await context.newPage(), errors = []; let asked = 0, opened = 0, steps = 0, held = null, armed = false;
  page.on("pageerror", (error) => errors.push(String(error).slice(0, 200)));
  page.on("request", (q) => { const p = q.url(); if (q.method() === "GET" && p.includes("/irrigation/status")) asked += 1; if (q.method() === "POST" && p.endsWith("/irrigation/simulation")) opened += 1; if (q.method() === "POST" && p.endsWith("/transition")) steps += 1; });
  await page.route("**/api/bff/irrigation/simulation", async (route) => {
    if (!armed) return route.continue(); armed = false; const q = route.request();
    held = { data: q.postDataJSON(), headers: { ...HEAD, "content-type": "application/json", ...(q.headers()["x-notebook-expected-actor"] ? { "x-notebook-expected-actor": q.headers()["x-notebook-expected-actor"] } : {}) } };
    if (CASE === "accepted") { notes.farm_said = (await route.fetch()).status(); return route.abort(); }
    if (CASE === "invalid") return route.continue({ postData: JSON.stringify({ ...held.data, doseMl: -1 }) });
    if (CASE === "down") { execSync(process.env.UX_FARM_STOP); await wait(1500); return route.continue(); }
    return route.abort();
  });
  const look = () => page.evaluate(() => ({ pump: document.querySelector(".sample-scene figcaption span")?.textContent ?? "", water: document.querySelector(".sample-stage .scene")?.getAttribute("data-water") ?? null,
    spoken: document.querySelector(".sample-stage .scene-box")?.getAttribute("aria-label") ?? "", card: document.querySelector(".verdict h2")?.textContent ?? "", said: document.querySelector(".verdict")?.textContent ?? "",
    line: document.querySelector('[data-step="water"]')?.dataset.state ?? null, done: Boolean(document.querySelector('[data-action="practice-reset"]')) }));
  const check = async () => { const before = asked; await page.getByRole("button", { name: W.check, exact: true }).click(); await wait(900); return asked - before; };
  const practise = async () => { if (await page.locator('[data-action="practice-reset"]').count()) await page.locator('[data-action="practice-reset"]').click();
    await page.locator('[data-practice="custom"]').click(); await page.locator('[data-action="practice-agree"]').check(); await page.locator('[data-action="practice-run"]').click(); };
  const unknown = (n) => n.pump === W.unknown && n.water === null && n.spoken.includes(W.unknown) && !n.said.includes(W.none) && n.said.includes(W.may);
  await page.goto(`${ORIGIN}/simulation`); await page.waitForSelector("main h1"); await page.locator(".setup .btn--primary").click();
  if (!await until(async () => await page.locator(".setup").count() === 0 && await page.locator('[data-action="practice-agree"]').isEnabled(), 30000)) throw new Error("practice plot was not set up");
  await page.evaluate(() => { window.__cards = []; new MutationObserver(() => { const now = document.querySelector(".verdict h2")?.textContent ?? ""; if (window.__cards.at(-1) !== now) window.__cards.push(now); }).observe(document.body, { subtree: true, childList: true, characterData: true }); });
  armed = true; await practise();

  if (CASE === "down" || CASE === "invalid") {
    ok(`the farm certainly opened nothing (${CASE}), and the page says so`, await until(async () => (await look()).card === W.none, 60000), await look());
    if (CASE === "down") { execSync(process.env.UX_FARM_START, { stdio: "ignore" }); await wait(500); }
    ok("the farm's own record holds no watering", (await farm()).operationCount === 0);
    ok("one request was made and none was repeated", opened === 1 && steps === 0, { opened, steps });
    ok("nothing is kept as waiting", await page.evaluate(() => sessionStorage.getItem("agrisense.notebook.opening")) === null);
  } else if (CASE === "accepted") {
    ok("the page shows the farm's own watering, not a refusal", await until(async () => (await look()).card === W.open, 20000), await look());
    ok("the farm holds exactly one, and one request was made", (await farm()).operationCount === 1 && opened === 1, { opened });
    ok("the page never said that nothing was opened", !(await page.evaluate(() => window.__cards)).includes(W.none));
  } else {
    ok("after the lost reply and an empty reading the page says unknown, and not that nothing was opened", await until(async () => { const n = await look(); return n.done && unknown(n) && n.line === "unknown"; }, 60000), await look());
    ok("the farm's record is really empty at this moment", (await farm()).operationCount === 0);
    ok("one press is one reading, and an empty one changes nothing", await check() === 1 && unknown(await look()), await look());
    ok("the same after a second press", await check() === 1 && unknown(await look()), await look());
    const quiet = asked; await wait(8000); ok("the page reads nothing by itself", asked === quiet, { asked, quiet });
    await practise(); ok("a new practice opens no second watering beside it", await until(async () => (await look()).done, 60000) && opened === 1 && unknown(await look()) && (await look()).line === "unknown", { opened, now: await look() });
    await page.reload(); await page.waitForSelector("main h1");
    ok("a reload does not turn it into \"off\" or \"nothing opened\"", await until(async () => unknown(await look()), 15000) && opened === 1, await look());
    await wait(1500);
    if (CASE === "late") {
      const late = await context.request.post(`${ORIGIN}/api/bff/irrigation/simulation`, held); notes.late_request_status = late.status();
      ok("the held-up request now reaches the farm, which opens the watering", late.status() === 200 && (await farm()).operationCount === 1, late.status());
      ok("the page does not notice by itself", unknown(await look()));
      ok("the next check is one reading, and it finds that very watering", await check() === 1 && (await look()).card === W.open && (await look()).pump === W.off, await look());
      const record = (await farm()).lastOperation;
      ok("it carries the id of the page's own request", record.attempt === held.data.attempt && /^[0-9a-f]{32}$/.test(record.attempt), record.attempt === held.data.attempt);
      ok("no step was sent and nothing was opened twice", steps === 0 && opened === 1 && (await farm()).operationCount === 1, { steps, opened });
      await page.getByRole("button", { name: W.cancel, exact: true }).click();
      ok("the person can end it, once", await until(async () => (await farm()).lastOperation.status === "cancelled", 10000) && steps === 1, { steps });
      ok("nothing is waited for any more", await page.evaluate(() => sessionStorage.getItem("agrisense.notebook.opening")) === null);
    } else ok("without proof it stays unknown", await check() === 1 && unknown(await look()), await look());
  }
  ok("no page error", errors.length === 0, errors);
} catch (error) { ok("the case ran to its end", false, String(error).slice(0, 500)); } finally { await browser.close(); save(); }
