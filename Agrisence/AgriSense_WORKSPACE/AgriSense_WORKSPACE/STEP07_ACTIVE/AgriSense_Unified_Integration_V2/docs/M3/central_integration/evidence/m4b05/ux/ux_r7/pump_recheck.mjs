/**
 * UX-R7 D: "Check again" while a guided practice goes on, on the built app, the bridge and the real
 * farm service with a throwaway farm. Text only: no recording, no screenshots. Not an acceptance.
 *
 * `lost` cases: the page's request reaches the farm and only its reply is thrown away in the browser.
 * `never` cases: the request is thrown away before it leaves. The plot cannot be read from that moment
 * until the script lets it. The alert check of the practice is held back, so that the practice still runs
 * while the button is pressed. What the farm holds is read apart from the page.
 *
 *   ORIGIN UX_OWNER UX_PASSWORD UX_CHROMIUM UX_LIBS UX_FONTS   (never printed)
 *   node pump_recheck.mjs <result file> <stop-lost|confirm-lost|start-lost|stop-never|open-never|session-over|account-changed>
 * One case per fresh farm: the farm makes a plot wait between two waterings.
 */
import { createRequire } from "node:module";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
const HERE = path.dirname(fileURLToPath(import.meta.url));
const { chromium } = createRequire(path.resolve(HERE, "../../../../../../../user_web/package.json"))("playwright");
const { ORIGIN, UX_OWNER, UX_PASSWORD, UX_CHROMIUM, UX_LIBS, UX_FONTS } = process.env;
const [, , FILE, CASE] = process.argv, AR = CASE === "confirm-lost"; // one case in Arabic on a phone
const EVENT = { "session-over": "stop", "account-changed": null }[CASE] === undefined ? CASE.split("-")[0] : { "session-over": "stop", "account-changed": null }[CASE];
const NEVER = CASE.endsWith("-never");
const rows = [], ok = (name, pass, detail) => { rows.push({ name, pass: Boolean(pass), ...(pass ? {} : { detail }) }); console.log(pass ? "  ok  " : "  FAIL", name, pass ? "" : JSON.stringify(detail)?.slice(0, 1500)); };
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const until = async (test, ms = 15000) => { const end = Date.now() + ms; while (Date.now() < end) { if (await test()) return true; await wait(100); } return false; };
const W = AR ? { on: "المضخة التجريبية تعمل.", off: "المضخة التجريبية متوقفة.", unknown: "المضخة التجريبية: حالتها غير معروفة الآن.", check: "افحص مرة أخرى", stop: "أوقف المضخة", confirm: "سجّل نتيجة التدريب", setup: null, only: /يقرأ سجل المزرعة فقط/, held: /بعد انتهاء التدريب/ }
  : { on: "Practice pump is running.", off: "Practice pump is off.", unknown: "Practice pump: not known right now.", check: "Check again", stop: "Stop the pump", confirm: "Record the practice result", only: /only reads the farm's record/, held: /when the practice is over/ };

const browser = await chromium.launch({ executablePath: UX_CHROMIUM, env: { ...process.env, LD_LIBRARY_PATH: UX_LIBS, FONTCONFIG_PATH: UX_FONTS, FONTCONFIG_FILE: `${UX_FONTS}/fonts.conf` },
  args: ["--no-sandbox", "--disable-dev-shm-usage", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
let frames = [], farmSaid = null;
try {
  const context = await browser.newContext({ viewport: AR ? { width: 390, height: 844 } : { width: 1366, height: 900 } }), head = { "x-notebook-request": "1", origin: ORIGIN };
  await context.addInitScript((lang) => { localStorage.setItem("agrisense.notebook.locale", lang); }, AR ? "ar" : "en");
  const sign = (username) => context.request.post(`${ORIGIN}/api/bff/session`, { data: { username, password: UX_PASSWORD }, headers: head });
  if ((await sign(UX_OWNER)).status() !== 200) throw new Error("sign-in failed");
  const farm = async () => (await (await context.request.get(`${ORIGIN}/api/bff/irrigation/status?farm=synthetic-lab&plot=bench-1`, { headers: head })).json());
  const page = await context.newPage(), errors = [], sent = [];
  let opened = 0, lose = null, cut = false, asked = 0, hold = null, slow = 0;
  page.on("pageerror", (error) => errors.push(String(error).slice(0, 200)));
  page.on("request", (q) => { if (q.method() === "GET" && q.url().includes("/irrigation/status")) asked += 1; if (q.method() !== "POST") return; if (q.url().endsWith("/irrigation/simulation")) opened += 1; if (q.url().endsWith("/simulation/transition") && q.url().includes("/irrigation/")) sent.push(q.postDataJSON().eventType); });
  const drop = async (route) => {
    lose = null; cut = true;
    if (NEVER) farmSaid = "never sent"; else farmSaid = (await route.fetch()).status();
    await page.evaluate(() => { window.__frames = []; });
    return route.abort();
  };
  await page.route("**/api/bff/irrigation/simulation", (route) => (lose === "open" ? drop(route) : route.continue()));
  await page.route("**/api/bff/irrigation/simulation/transition", (route) => (route.request().postDataJSON().eventType === lose ? drop(route) : route.continue()));
  await page.route("**/api/bff/irrigation/status*", async (route) => { if (cut) return route.abort(); if (slow) await wait(slow); return route.continue(); });
  await page.route("**/api/bff/alerts/sync*", async (route) => { if (hold) await hold; return route.continue(); });
  const look = () => page.evaluate(() => window.__look()), text = () => page.locator("main").innerText();
  await page.goto(`${ORIGIN}/simulation`); await page.waitForSelector("main h1");
  await page.locator(".setup .btn--primary").click();
  if (!await until(async () => await page.locator(".setup").count() === 0 && await page.locator('[data-action="practice-agree"]').isEnabled(), 30000)) throw new Error("practice plot was not set up");
  await page.evaluate((w) => {
    const has = (name) => [...document.querySelectorAll("button")].find((b) => b.textContent === name);
    window.__look = () => ({ pump: document.querySelector(".sample-scene figcaption span")?.textContent ?? "", water: document.querySelector(".sample-stage .scene")?.getAttribute("data-water") ?? null,
      spoken: document.querySelector(".sample-stage .scene-box")?.getAttribute("aria-label") ?? "", card: document.querySelector(".verdict h2")?.textContent ?? "", said: document.querySelector(".verdict")?.textContent ?? "",
      stop: Boolean(has(w.stop)), confirm: Boolean(has(w.confirm)), stopOn: has(w.stop)?.disabled === false, confirmOn: has(w.confirm)?.disabled === false, check: has(w.check)?.disabled === false,
      water_line: document.querySelector('[data-step="water"]')?.dataset.state ?? null, done: Boolean(document.querySelector('[data-action="practice-reset"]')) });
    window.__frames = [];
    new MutationObserver(() => { const now = window.__look(), last = window.__frames.at(-1); if (JSON.stringify(now) !== JSON.stringify(last)) window.__frames.push(now); }).observe(document.body, { subtree: true, childList: true, attributes: true, characterData: true });
  }, W);
  lose = EVENT; let release = () => {}; hold = new Promise((done) => { release = done; });
  await page.locator('[data-practice="custom"]').click(); await page.locator('[data-action="practice-agree"]').check(); await page.locator('[data-action="practice-run"]').click();

  if (CASE === "account-changed") {
    ok("the practice pump runs", await until(async () => (await look()).pump === W.on, 60000), await look());
    const before = [...sent];
    const other = await sign("manager.farm");
    ok("another account signed in, in another tab of the same browser", other.status() === 200);
    await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
    await wait(30000);
    ok("the page sent no step of the first account's watering any more", JSON.stringify(sent) === JSON.stringify(before), { before, sent });
    ok("nothing of the first account's practice is left on the page", await page.locator("[data-step]").count() === 0);
    const back = await sign(UX_OWNER); const held = (await farm()).lastOperation;
    ok("the farm still has it, unfinished, for the account that opened it", back.status() === 200 && ["simulated_running", "awaiting_confirmation", "failed"].includes(held.status) && held.status !== "confirmed", held.status);
  } else {
    ok(`the reply to ${EVENT} was thrown away (${NEVER ? "it never reached the farm" : "the farm accepted it"})`, await until(() => farmSaid !== null, 130000) && (NEVER || farmSaid === 200), { farmSaid, now: await look() });
    const at = Date.now();
    ok("the page says unknown, draws no water and offers no step, while the other checks go on", await until(async () => { const n = await look(); return n.pump === W.unknown && n.water === null && !n.stop && !n.confirm && n.water_line === "unknown" && !n.done; }), await look());
    ok("\"Check again\" can be pressed during the practice, and the page says that it only reads", (await look()).check && W.only.test((await look()).said), await look());
    const steps = sent.length, one = asked;
    if (CASE !== "start-lost" && CASE !== "stop-never") {
      await page.getByRole("button", { name: W.check, exact: true }).click(); await wait(700);
      const now = await look();
      ok("a press while the farm cannot be read changes nothing, and says when it was tried", now.pump === W.unknown && now.water === null && asked === one + 1 && /\d|[٠-٩]/.test(now.said.slice(-60)), { now, asked, one });
      await wait(6000);
      ok("the page does not read again by itself", asked === one + 1, { asked, one });
    }
    cut = false; const two = asked;
    if (CASE === "session-over") {
      await context.request.delete(`${ORIGIN}/api/bff/session`, { headers: head });
      await page.getByRole("button", { name: W.check, exact: true }).click();
      ok("a check after the session ended leads to sign-in and claims nothing", await until(() => page.url().endsWith("/login"), 10000), page.url());
      release(); await wait(3000);
      ok("no step was sent", sent.length === steps, sent);
      frames = [];
    } else {
      slow = 900; const check = page.getByRole("button", { name: W.check, exact: true });
      await check.focus(); await page.keyboard.press("Enter"); await page.keyboard.press("Enter"); await page.keyboard.press("Enter");
      ok("one press is one read, however often it is pressed", await until(async () => (await look()).pump !== W.unknown, 8000) && asked === two + 1, { asked, two, now: await look() });
      slow = 0;
      const now = await look(), held = (await farm()).lastOperation;
      ok("the practice still runs", !now.done);
      ok("the keyboard is on the answer, not lost", await page.evaluate(() => Boolean(document.activeElement?.closest(".verdict"))));
      if (EVENT === "confirm") ok("the farm's confirmed result is taken, in the card and in the practice's own line", held.status === "confirmed" && now.pump === W.off && !now.stop && !now.confirm && now.water_line === "ok", { held: held.status, now });
      if (CASE === "stop-lost") ok("the farm's stopped watering is taken: off, still open, and its step waits for the practice", held.status === "awaiting_confirmation" && now.pump === W.off && now.confirm && !now.confirmOn && !now.stop && W.held.test(now.said), { held: held.status, now });
      if (CASE === "start-lost" || CASE === "stop-never") ok("the farm says that it runs, inside its time: water is drawn and Stop is there", held.status === "simulated_running" && now.pump === W.on && now.water === "true" && now.stop && Date.now() - Date.parse(held.startedAtUtc) < held.authorizedRunS * 1000 + 2000, { held, now, after: Date.now() - at });
      if (EVENT === "open") ok("nothing new is in the farm's list: the page says that nothing was opened", held === null && now.pump === W.off && !now.stop && !now.confirm && now.card === "No practice watering was opened", { held, now });
      release();
      ok("the practice ran to its end", await until(async () => (await look()).done, 60000), await look());
      ok("no step was sent and no second watering was opened by any of this", sent.length === steps && opened === 1, { sent, opened });
      if (CASE === "stop-lost") {
        await page.getByRole("button", { name: W.confirm, exact: true }).click();
        ok("the person records the result, once, and the farm confirms it", await until(async () => (await farm()).lastOperation.status === "confirmed", 10000) && sent.filter((e) => e === "confirm").length === 1 && await until(async () => (await look()).water_line === "ok"), { sent, now: await look() });
      }
      if (CASE === "start-lost" || CASE === "stop-never") {
        const after = await look();
        if (after.stopOn) { await page.getByRole("button", { name: W.stop, exact: true }).click(); await wait(1500); }
        const end = await look(), record = (await farm()).lastOperation;
        ok("the person's one Stop is answered by the farm's record, and the page follows it", sent.length === steps + 1 && end.water === null && (record.status === "awaiting_confirmation" ? end.pump === W.off && end.confirm : end.pump !== W.on), { status: record.status, end, sent });
        console.log("  note  the farm's record after that Stop:", record.status);
      }
      frames = await page.evaluate(() => window.__frames);
      const wrong = frames.filter((f) => (f.water === "true") !== (f.pump === W.on) || !f.spoken.includes(f.pump));
      ok("picture, spoken label and words agree in every change of the page", frames.length > 3 && !wrong.length, wrong.slice(0, 3));
      const wide = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1);
      ok(`the page fits its width and reads ${AR ? "right to left" : "left to right"}`, !wide && await page.evaluate(() => document.documentElement.dir) === (AR ? "rtl" : "ltr"));
    }
  }
  ok("no page error", errors.length === 0, errors);
} catch (error) { ok("the case ran to its end", false, String(error).slice(0, 500)); } finally { await browser.close(); }
const all = existsSync(FILE) ? JSON.parse(readFileSync(FILE, "utf8")) : {};
all[CASE] = { passed: rows.filter((row) => row.pass).length, total: rows.length, checks: rows, pump_words_after_the_loss: frames.map((f) => f.pump).filter((word, i, list) => word !== list[i - 1]) };
writeFileSync(FILE, `${JSON.stringify(all, null, 1)}\n`);
