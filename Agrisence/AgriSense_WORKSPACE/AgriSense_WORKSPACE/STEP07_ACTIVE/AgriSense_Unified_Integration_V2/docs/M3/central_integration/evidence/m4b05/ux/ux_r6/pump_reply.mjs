/**
 * UX-R6.1: the practice pump in the guided Simulation Lab after a lost reply, on the built app, the
 * bridge and the real farm service with a throwaway farm. No recording, no screenshots.
 *
 * The page's request does reach the farm; only its reply is thrown away in the browser. What the
 * farm holds is read apart from the page and compared with it. Every change of the page after the
 * loss is written down, so a wrong state that lasts one frame is seen too.
 *
 *   ORIGIN UX_OWNER UX_PASSWORD UX_CHROMIUM UX_LIBS UX_FONTS   (never printed)
 *   node pump_reply.mjs <result file> <stop-unread|stop-read|confirm-read|start-read>
 * One case per fresh farm: the farm makes a plot wait between two waterings.
 */
import { createRequire } from "node:module";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
const HERE = path.dirname(fileURLToPath(import.meta.url));
const { chromium } = createRequire(path.resolve(HERE, "../../../../../../../user_web/package.json"))("playwright");
const { ORIGIN, UX_OWNER, UX_PASSWORD, UX_CHROMIUM, UX_LIBS, UX_FONTS } = process.env;
const [, , FILE, CASE] = process.argv, EVENT = CASE.split("-")[0], UNREAD = CASE === "stop-unread";
const rows = [], ok = (name, pass, detail) => { rows.push({ name, pass: Boolean(pass), ...(pass ? {} : { detail }) }); console.log(pass ? "  ok  " : "  FAIL", name, pass ? "" : JSON.stringify(detail)?.slice(0, 1500)); };
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const until = async (test, ms = 15000) => { const end = Date.now() + ms; while (Date.now() < end) { if (await test()) return true; await wait(150); } return false; };
const ON = "Practice pump is running.", OFF = "Practice pump is off.", UNKNOWN = "Practice pump: not known right now.";

const browser = await chromium.launch({ executablePath: UX_CHROMIUM, env: { ...process.env, LD_LIBRARY_PATH: UX_LIBS, FONTCONFIG_PATH: UX_FONTS, FONTCONFIG_FILE: `${UX_FONTS}/fonts.conf` },
  args: ["--no-sandbox", "--disable-dev-shm-usage", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
let farmSaid = null, frames = [];
try {
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 } }), head = { "x-notebook-request": "1", origin: ORIGIN };
  await context.addInitScript(() => { localStorage.setItem("agrisense.notebook.locale", "en"); });
  const signed = await context.request.post(`${ORIGIN}/api/bff/session`, { data: { username: UX_OWNER, password: UX_PASSWORD }, headers: head });
  if (signed.status() !== 200) throw new Error(`sign-in answered ${signed.status()}`);
  const farm = async () => (await (await context.request.get(`${ORIGIN}/api/bff/irrigation/status?farm=synthetic-lab&plot=bench-1`, { headers: head })).json());
  const page = await context.newPage(), errors = [], sent = [];
  let opened = 0, lose = null, cut = false;
  page.on("pageerror", (error) => errors.push(String(error).slice(0, 200)));
  page.on("request", (q) => { if (q.method() !== "POST") return; if (q.url().endsWith("/irrigation/simulation")) opened += 1; if (q.url().endsWith("/simulation/transition") && q.url().includes("/irrigation/")) sent.push(q.postDataJSON().eventType); });
  await page.route("**/api/bff/irrigation/simulation/transition", async (route) => {
    if (route.request().postDataJSON().eventType !== lose) return route.continue();
    lose = null; const answer = await route.fetch(); farmSaid = answer.status(); cut = UNREAD;
    await page.evaluate(() => { window.__frames = []; });
    return route.abort();
  });
  await page.route("**/api/bff/irrigation/status*", async (route) => { if (!cut) return route.continue(); await wait(3000); return route.abort(); });
  const look = () => page.evaluate(() => window.__look());
  await page.goto(`${ORIGIN}/simulation`); await page.waitForSelector("main h1");
  const button = (name) => page.getByRole("button", { name, exact: true });
  await button("Set it up").click();
  if (!await until(async () => /Practice plot is ready/.test(await page.locator("main").innerText()))) throw new Error("practice plot was not set up");
  await page.evaluate(() => {
    const has = (name) => [...document.querySelectorAll("button")].some((b) => b.textContent === name);
    window.__look = () => ({ pump: document.querySelector(".sample-scene figcaption span")?.textContent ?? "", water: document.querySelector(".sample-stage .scene")?.getAttribute("data-water") ?? null,
      spoken: document.querySelector(".sample-stage .scene-box")?.getAttribute("aria-label") ?? "", card: document.querySelector(".verdict h2")?.textContent ?? "",
      stop: has("Stop the pump"), confirm: has("Record the practice result"), steps: Object.fromEntries([...document.querySelectorAll("[data-step]")].map((e) => [e.dataset.step, e.dataset.state])), done: Boolean(document.querySelector('[data-action="practice-reset"]')) });
    window.__frames = [];
    new MutationObserver(() => { const now = window.__look(), last = window.__frames.at(-1); if (JSON.stringify(now) !== JSON.stringify(last)) window.__frames.push(now); }).observe(document.body, { subtree: true, childList: true, attributes: true, characterData: true });
  });
  lose = EVENT;
  await page.locator('[data-practice="custom"]').click(); await page.locator('[data-action="practice-agree"]').check(); await page.locator('[data-action="practice-run"]').click();
  ok(`the farm accepted the ${EVENT}, and the browser threw its reply away`, await until(() => farmSaid !== null, 130000) && farmSaid === 200, { farmSaid, now: await look() });
  const at = Date.now();
  if (UNREAD) { await wait(1200); const now = await look(); ok("while the read-back is on its way the pump is unknown, no water is drawn, and no step is offered", now.pump === UNKNOWN && now.water === null && !now.stop && !now.confirm, now); }
  ok("the other checks of the practice still ran to the end", await until(async () => (await look()).done, 60000), await look());
  await wait(UNREAD ? 4000 : 800);
  const end = await look(), held = (await farm()).lastOperation; frames = await page.evaluate(() => window.__frames);
  const pumps = [...new Set(frames.map((frame) => frame.pump))];
  ok("the checks after the watering have their own answers", ["window-a", "window-b", "camera", "alerts"].every((id) => end.steps[id]), end.steps);
  ok("picture, spoken label and words agree in every change of the page", frames.length > 3 && frames.every((f) => (f.water === "true") === (f.pump === ON) && f.spoken.includes(f.pump)), frames.filter((f) => (f.water === "true") !== (f.pump === ON)));
  ok(`the ${EVENT} was sent once, and one watering was opened`, sent.filter((event) => event === EVENT).length === 1 && opened === 1, { sent, opened });
  const walked = [...sent];
  if (UNREAD) {
    ok("the farm holds a stopped watering that waits for its result, and the page was not able to know", held.status === "awaiting_confirmation", held.status);
    ok("the page says unknown from the loss to the end, and never on or off", JSON.stringify(pumps) === JSON.stringify([UNKNOWN]) && end.steps.water === "unknown" && /state is not known/.test(end.card), { pumps, end });
    cut = false; await button("Check again").click();
    ok("when the farm can be read again its record is taken, with the step it allows", await until(async () => { const now = await look(); return now.pump === OFF && now.confirm && !now.stop; }) && sent.length === walked.length, { now: await look(), sent });
  }
  if (CASE === "stop-read") ok("the farm's record is taken at once: stopped, still open, with the step to record the result", held.status === "awaiting_confirmation" && !pumps.includes(ON) && end.pump === OFF && end.confirm && !end.stop && /still open/.test(end.card)
    && frames.filter((f) => f.pump === OFF).every((f) => f.confirm), { held: held.status, pumps, end });
  if (CASE === "confirm-read") ok("the farm's confirmed result is taken: off, finished, and no step is left", held.status === "confirmed" && !pumps.includes(ON) && end.pump === OFF && !end.confirm && !end.stop && end.steps.water === "ok" && /finished/.test(end.card), { held: held.status, pumps, end });
  if (CASE === "start-read") {
    const allowed = held.authorizedRunS * 1000;
    ok("the farm's running watering is shown as running, with Stop, and never as off", held.status === "simulated_running" && Date.now() - at < allowed && !pumps.includes(OFF) && end.pump === ON && end.water === "true" && end.stop, { held: held.status, allowed, pumps, end });
    ok("past the farm's allowed time the page stops saying that it runs", await until(async () => (await look()).pump === UNKNOWN, allowed + 6000) && (await look()).water === null && /should have stopped by now/.test(await page.locator("main").innerText()), await look());
    ok("nothing was sent by waiting", sent.length === walked.length, sent);
    await button("Check again").click(); await wait(1500);
    const now = await look(), record = (await farm()).lastOperation;
    ok("after a new reading the page follows the farm's record and still does not say on without grounds", now.water === null && (record.status === "simulated_running" ? now.pump === UNKNOWN : now.pump === OFF), { now, record: record.status });
    console.log("  note  the farm's record after the allowed time:", record.status);
  }
  ok("no page error", errors.length === 0, errors);
} catch (error) { ok("the case ran to its end", false, String(error).slice(0, 500)); } finally { await browser.close(); }
const all = existsSync(FILE) ? JSON.parse(readFileSync(FILE, "utf8")) : {};
all[CASE] = { passed: rows.filter((row) => row.pass).length, total: rows.length, checks: rows, pump_words_after_the_loss: frames.map((f) => f.pump).filter((word, i, list) => word !== list[i - 1]) };
writeFileSync(FILE, `${JSON.stringify(all, null, 1)}\n`);
