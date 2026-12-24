/**
 * UX-R8 GUI closure 3: the screens that are the whole page. The built app, the bridge and the real farm
 * service with a throwaway farm. Text, DOM and the accessibility tree only. Not an acceptance.
 *
 *   loading      the bridge's answer about the session is held back in the browser
 *   no place     an account whose only place the owner really took away: the farm answers 403
 *   unreachable  the farm service is really stopped; one more case lets the request itself fail in the browser
 *   choosing     no plot chosen yet: the farm list is held back, then let through
 *
 *   node full_page_headings.mjs <result file> <name>      needs a fresh farm and BOX; stops that farm's service
 */
import { readFileSync } from "node:fs";
import { HEAD, ORIGIN, UX_OWNER, UX_PASSWORD, contrast, fine, inspect, launch, layout, report, sign, until, wait } from "./lib.mjs";
const [, , FILE, NAME] = process.argv, { ok, notes, save } = report(FILE, NAME);
const VIEWS = [["en", [1366, 900], "light"], ["ar", [1366, 900], "light"], ["en", [390, 844], "dark"], ["ar", [390, 844], "dark"]];
const SAID = {
  loading: { en: "Reading the farm record", ar: "جارٍ قراءة سجل المزرعة" },
  "no place": { en: "This account has no farm open to it now", ar: "لا توجد مزرعة متاحة لهذا الحساب الآن" },
  unreachable: { en: "The notebook cannot reach the service", ar: "لا يستطيع الدفتر الوصول إلى الخدمة" } };
const farm = async (path, init = {}, token) => { const r = await fetch(process.env.FARM + path, { ...init, headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) } }); return { status: r.status, body: await r.json().catch(() => null) }; };

async function open(browser, [lang, size, theme], { user = UX_OWNER, plot = null, before } = {}) {
  const context = await browser.newContext({ viewport: { width: size[0], height: size[1] }, reducedMotion: "reduce" });
  await context.addInitScript(([l, t, p]) => { localStorage.setItem("agrisense.notebook.locale", l); localStorage.setItem("agrisense.notebook.theme", t); if (p) localStorage.setItem("agrisense.notebook.scope", JSON.stringify({ farm: "farm-a", plot: p })); }, [lang, theme, plot]);
  if ((await sign(context, user)).status() !== 200) throw new Error("sign-in failed");
  const page = await context.newPage(), errors = [], reads = [], writes = [];
  page.on("pageerror", (e) => errors.push(String(e).slice(0, 200)));
  page.on("request", (q) => { const p = q.url().split("/api/bff")[1]; if (p) (q.method() === "GET" ? reads : writes).push(p); });
  if (before) await before(page, context);
  return { context, page, errors, reads, writes, lang };
}
const headings = (page) => page.evaluate(() => [...document.querySelectorAll("h1,h2,h3,h4")].filter((e) => e.offsetParent).map((e) => [Number(e.tagName[1]), e.textContent]));
/** Where the title stands and how large it is: the same before and after the change. */
const look = (page) => page.evaluate(() => { const e = document.querySelector(".panel h1, .panel h2"), b = e.getBoundingClientRect(), c = getComputedStyle(e); return [c.fontSize, c.fontWeight, c.lineHeight, c.letterSpacing, c.marginBottom, c.color, ...[b.x, b.y, b.width, b.height].map((n) => Math.round(n * 10) / 10)].join(" "); });
async function keys(page) {
  await page.evaluate(() => { document.activeElement?.blur(); scrollTo(0, 0); }); const stops = [];
  for (let i = 0; i < 6; i += 1) { await page.keyboard.press("Tab"); await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))));
    stops.push(await page.evaluate(() => { const e = document.activeElement; if (!e || e === document.body) return null; const c = getComputedStyle(e), b = e.getBoundingClientRect(); return { name: e.textContent.trim(), mark: c.outlineStyle !== "none" && parseFloat(c.outlineWidth) >= 2, seen: b.width > 0 && b.left >= 0 && b.right <= innerWidth && b.bottom <= innerHeight }; })); }
  return stops.filter(Boolean);
}
async function whole(s, state, view, buttons) {
  const { page, lang } = s, tag = `${state}, ${lang} ${view[1][0]}`, title = SAID[state][lang];
  await until(async () => (await page.locator("main").innerText().catch(() => "")).includes(title)); await wait(400);
  const all = await headings(page); ok(`${tag}: the title is the one main heading and the first`, JSON.stringify(all) === JSON.stringify([[1, title]]), all);
  const named = await page.getByRole("heading", { level: 1 }).allTextContents(); ok(`${tag}: a screen reader's list of headings starts at level 1 with it`, named.join() === title, named);
  const seen = await inspect(s), broken = await layout(s), ink = await contrast(s), doc = await page.evaluate(() => [document.documentElement.lang, document.querySelectorAll("main").length]);
  ok(`${tag}: direction, language, width, names and sizes; nothing cut`, fine(seen, lang === "ar" ? "rtl" : "ltr") && !broken.length && doc.join() === `${lang},1`, { seen, broken, doc });
  ok(`${tag}: text stands out from what is behind it`, ink.read >= 2 && !ink.low.length, ink);
  const stops = await keys(page), names = [...new Set(stops.map((stop) => stop.name))]; ok(`${tag}: the keyboard reaches ${buttons} named, visible, marked stop(s)`, names.length === buttons && stops.every((stop) => stop.name && stop.mark && stop.seen), stops);
  if (state === "loading") ok(`${tag}: it is announced as a status`, (await page.getByRole("status").innerText()).includes(title));
  ok(`${tag}: nothing was sent and no page error`, !s.writes.length && !s.errors.length, [s.writes, s.errors]);
  (notes.look ??= {})[tag] = await look(page);
}

const browser = await launch();
try {
  for (const view of VIEWS) {
    let go; const held = new Promise((done) => { go = done; });
    const s = await open(browser, view, { plot: "plot-1", before: (page) => page.route("**/api/bff/session", async (route) => { await held; await route.continue(); }) });
    await s.page.goto(`${ORIGIN}/overview`); await whole(s, "loading", view, 0);
    go(); await s.page.waitForSelector("#today-title"); const then = await headings(s.page); ok(`loading, ${view[0]} ${view[1][0]}: the page that follows has its own one main heading`, then.filter(([n]) => n === 1).length === 1 && then[0][0] === 1, then); await s.context.close();
  }
  for (const view of VIEWS.slice(0, 2)) for (const to of ["/overview", "/journeys", "/camera", "/irrigation", "/ventilation", "/alerts", "/history", "/reports"]) {
    let go; const held = new Promise((done) => { go = done; });
    const s = await open(browser, view, { before: (page) => page.route("**/api/bff/farms", async (route) => { await held; await route.continue(); }) });
    await s.page.goto(ORIGIN + to); await until(async () => (await s.page.locator(".shell main, main").first().innerText().catch(() => "")).includes(SAID.loading[view[0]])); await wait(300);
    const first = await headings(s.page), main = first.filter(([n]) => n === 1); go(); await until(async () => await s.page.locator("main .places, main .first").count() > 0); const then = (await headings(s.page)).filter(([n]) => n === 1);
    ok(`choosing, ${view[0]} ${to}: one main heading while the farms are read, and one after`, main.length === 1 && then.length === 1, { first, then }); await s.context.close();
  }

  const owner = (await farm("/api/v1/g01/sessions", { method: "POST", body: JSON.stringify({ username: UX_OWNER, password: UX_PASSWORD }) })).body.session_token, contexts = [];
  for (const view of VIEWS) contexts.push([view, await open(browser, view, { user: "grower.field", plot: "plot-2" })]);
  const id = (await (await contexts[0][1].context.request.get(`${ORIGIN}/api/bff/session`, { headers: HEAD })).json()).actor.id;
  const row = (await farm("/api/v1/g01/users?farm=farm-a&plot=plot-2", {}, owner)).body.memberships.find((entry) => entry.user_id === id);
  ok("no place: the owner takes the account's only place away", (await farm(`/api/v1/g01/memberships/${row.membership_id}/revoke`, { method: "POST" }, owner)).status === 200);
  for (const [view, s] of contexts) {
    await s.page.goto(`${ORIGIN}/overview`); await whole(s, "no place", view, 2);
    const before = s.reads.filter((p) => p === "/session").length; await s.page.getByRole("button").first().focus(); await s.page.keyboard.press("Enter"); await wait(900);
    ok(`no place, ${view[0]} ${view[1][0]}: Enter on the first button asks once more and the page stays`, s.reads.filter((p) => p === "/session").length === before + 1 && (await headings(s.page))[0]?.[1] === SAID["no place"][view[0]], s.reads);
    await s.page.getByRole("button").nth(1).focus(); await s.page.keyboard.press("Enter"); ok(`no place, ${view[0]} ${view[1][0]}: Enter on the second signs out`, await until(async () => s.page.url().endsWith("/login"), 8000), s.page.url()); await s.context.close();
  }

  const one = await open(browser, VIEWS[0], { plot: "plot-1", before: (page) => page.route("**/api/bff/session", (route) => route.abort()) });
  await one.page.goto(`${ORIGIN}/overview`); await whole(one, "unreachable", ["en", ["1366, the request fails in the browser"]], 0); await one.context.close();
  const late = []; for (const view of VIEWS) late.push([view, await open(browser, view, { plot: "plot-1" })]);
  process.kill(Number(readFileSync(`${process.env.BOX}/farm.pid`, "utf8"))); await wait(2500);
  ok("unreachable: the farm service is stopped", await fetch(process.env.FARM).then(() => false, () => true));
  for (const [view, s] of late) {
    await s.page.goto(`${ORIGIN}/overview`); await whole(s, "unreachable", view, 0);
    const before = s.reads.filter((p) => p === "/session").length; await wait(1500); const quiet = s.reads.filter((p) => p === "/session").length; await s.page.reload(); await until(async () => (await headings(s.page))[0]?.[1] === SAID.unreachable[view[0]], 8000);
    ok(`unreachable, ${view[0]} ${view[1][0]}: the screen has no button and does not ask by itself; a reload asks once more`, quiet === before && s.reads.filter((p) => p === "/session").length === before + 1, s.reads); await s.context.close();
  }
} catch (error) { ok("the script came to its end", false, String(error).slice(0, 600)); } finally { await browser.close(); save(); }
