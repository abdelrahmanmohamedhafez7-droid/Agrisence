/**
 * UX-R8 GUI closure 3: the notebook that LOCAL_RUN.md starts, used as its reader would: the address, the
 * sign-in page, every page, and the practice setup. Run by local_run.py. Text and DOM only. The account and
 * its password come from the environment and are never printed.
 *
 *   node local_run_check.mjs <result file> <name> preview|empty|own|again
 */
import { ORIGIN, UX_OWNER, UX_PASSWORD, launch, report, until, wait } from "./lib.mjs";
const [, , FILE, NAME, KIND] = process.argv, { ok, notes, save } = report(FILE, NAME); notes.address = ORIGIN;
const ROUTES = ["/overview", "/journeys", "/camera", "/irrigation", "/ventilation", "/simulation", "/alerts", "/history", "/reports", "/settings", "/setup"];
const browser = await launch();
async function enter(user, password = UX_PASSWORD) {
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 }, reducedMotion: "reduce" }), page = await context.newPage(), errors = [], writes = [], outside = [];
  page.on("pageerror", (e) => errors.push(String(e).slice(0, 200)));
  page.on("request", (q) => { if (!q.url().startsWith(ORIGIN) && !/^(data|blob):/.test(q.url())) outside.push(q.url()); if (q.method() !== "GET" && !q.url().endsWith("/session")) writes.push(`${q.method()} ${q.url().split("/api/bff")[1]}`); });
  await page.goto(ORIGIN); await page.getByRole("button", { name: "Sign in", exact: true }).first().click(); await page.locator("#login-username").fill(user); await page.locator("#login-password").fill(password); await page.keyboard.press("Enter");
  return { context, page, errors, writes, outside, get: (p) => context.request.get(`${ORIGIN}/api/bff${p}`, { headers: { "x-notebook-request": "1" } }).then(async (r) => { if (!r.ok()) throw new Error(`${p} answered ${r.status()}: ${(await r.text()).slice(0, 300)}`); return r.json(); }) };
}
const inside = (s) => until(async () => !/\/login/.test(s.page.url()) && await s.page.locator(".shell, .bottomnav, nav").count() > 0 && await s.page.locator("main h1").count() > 0, 15000);
const bench = async (s) => (await s.get("/farms")).farms.find((entry) => entry.farm === "synthetic-lab") ?? null;
/** The press the owner will make one day: open the setup, read what it says, press once. */
async function setUp(s) {
  await s.page.goto(`${ORIGIN}/simulation`); await s.page.waitForSelector("main h1"); await wait(2500); const go = s.page.getByRole("button", { name: "Set it up", exact: true }), before = s.writes.length;
  if (await go.count() === 0) { await s.page.locator("details.explain summary").last().click(); await s.page.getByRole("button", { name: "Check the practice plot setup", exact: true }).click(); await go.waitFor(); }
  const offered = s.writes.length === before; await go.click(); await until(async () => await go.count() === 0, 40000); await wait(1500); return offered;
}
try {
  const wrong = await enter(UX_OWNER, "not-the-password"); ok("a wrong password is refused and the page stays", await until(async () => await wrong.page.locator("#login-error").count() === 1, 8000) && /login/.test(wrong.page.url()), wrong.page.url()); await wrong.context.close();
  const s = await enter(UX_OWNER); ok("the address opens, and the account in the guide signs in through the page", await inside(s), s.page.url());
  for (const to of ROUTES) { await s.page.goto(ORIGIN + to); const there = await until(async () => await s.page.locator("main h1").count() > 0, 10000); await wait(700); ok(`${to} opens`, there && !s.errors.length && new URL(s.page.url()).pathname === to, [s.page.url(), s.errors]); }
  ok("looking around sent nothing, and nothing was asked from another address", !s.writes.length && !s.outside.length, [s.writes, s.outside]);
  if (KIND === "preview") {
    for (const user of ["viewer.house1", "manager.farm"]) { const other = await enter(user); ok(`${user} signs in with the same password`, await inside(other), other.page.url()); await other.context.close(); }
    const had = await bench(s); ok("the practice farm of the preview is on Egypt time already", had?.timezone === "Africa/Cairo", had);
  }
  if (KIND === "own" || KIND === "empty") {
    ok("there is no farm yet", (await s.get("/farms")).farms.length === 0); const offered = await setUp(s), made = await bench(s);
    ok("/simulation: opening the setup sends nothing; one press makes a new practice farm on Egypt time", offered && made?.timezone === "Africa/Cairo", { offered, made, writes: s.writes }); ok("only the practice farm was made", (await s.get("/farms")).farms.map((entry) => entry.farm).join() === "synthetic-lab");
  }
  if (KIND === "own") { // the older record: the same name and UTC, as the setup used to write it
    const old = await bench(s), put = (body) => s.context.request.put(`${ORIGIN}/api/bff/farms/synthetic-lab`, { headers: { "x-notebook-request": "1", origin: ORIGIN }, data: body }); await put({ label: old.label, timezoneName: "UTC", expectedRevision: old.revision });
    const was = await bench(s); await s.page.goto(`${ORIGIN}/simulation`); await wait(2500); ok("an older practice farm on UTC stays on UTC when the page is only opened", was.timezone === "UTC" && (await bench(s)).revision === was.revision, was);
    const offered = await setUp(s), now = await bench(s); ok("section 6 of the guide: the check sends nothing, one press gives it Egypt time", offered && now.timezone === "Africa/Cairo" && now.revision === was.revision + 1, { offered, now }); notes.practice_farm = { revision: now.revision, timezone: now.timezone };
  }
  if (KIND === "again") { const kept = await bench(s); ok("after a stop and a new start the farm is as it was", kept?.timezone === "Africa/Cairo" && kept.revision === Number(process.env.REVISION), kept); }
  ok("no page error", !s.errors.length, s.errors); await s.context.close();
} catch (error) { ok("the script came to its end", false, String(error).slice(0, 600)); } finally { await browser.close(); save(); }
