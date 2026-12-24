/**
 * UX-R8 P0-2: tab A shows one account, tab B of the same browser signs in as another, and tab A acts
 * before it has looked again. The built app, the bridge and the real farm service run; the farm and
 * its accounts are throwaway and every movement is simulated. Not an acceptance.
 *
 * What reached the farm is counted in the farm service's own access log (FARM_LOG).
 *
 *   node cross_tab_actor.mjs <result file> <name of this run>      on a fresh farm, more than 30 s old
 */
import { readFileSync } from "node:fs";
import { HEAD, ORIGIN, UX_OWNER, UX_PASSWORD, launch, locale, report, sign, until, wait } from "./lib.mjs";
const [, , FILE, NAME] = process.argv, { ok, notes, save } = report(FILE, NAME), GROWER = "grower.house1", MANAGER = "manager.farm";
/** Every request that can change something, except signing in and out. */
const writes = () => readFileSync(process.env.FARM_LOG, "utf8").split("\n").filter((line) => /"(POST|PUT|PATCH|DELETE) /.test(line) && !/g01\/sessions/.test(line)).map((line) => /"(\w+ [^ ]+) .*" (\d+)/.exec(line).slice(1).join(" "));
const outs = () => readFileSync(process.env.FARM_LOG, "utf8").split("\n").filter((line) => /"DELETE .*g01\/sessions\/current/.test(line)).length;
const browser = await launch();
async function tab(user, lang, path, plot = "plot-1") {
  const context = await browser.newContext({ viewport: lang === "ar" ? { width: 390, height: 844 } : { width: 1366, height: 900 } }); await locale(context, lang);
  await context.addInitScript((value) => { if (!localStorage.getItem("agrisense.notebook.scope")) localStorage.setItem("agrisense.notebook.scope", value); }, JSON.stringify({ farm: "farm-a", plot }));
  const answer = await sign(context, user); if (answer.status() !== 200) throw new Error(`sign-in ${answer.status()}`);
  const page = await context.newPage(), errors = []; page.on("pageerror", (error) => errors.push(String(error).slice(0, 200)));
  const answers = []; page.on("response", (r) => { if (r.request().method() !== "GET") answers.push(`${r.request().method()} ${r.url().split("/api/bff")[1]} ${r.status()}`); });
  await page.goto(ORIGIN + path); await page.waitForSelector("main h1");
  const who = async () => (await (await context.request.get(`${ORIGIN}/api/bff/session`, { headers: HEAD })).json()).actor?.id ?? null;
  const post = async (to, data) => { const r = await context.request.post(`${ORIGIN}/api/bff${to}`, { headers: HEAD, data }); return { status: r.status(), body: await r.json().catch(() => null) }; };
  /** The other tab: its own page, signed in through its own form's request. This one is not looked at again. */
  const other = async (next) => { const r = await sign(context, next); if (r.status() !== 200) throw new Error("second sign-in"); return who(); };
  return { context, page, errors, answers, who, post, other };
}
const name = (page) => page.locator("main").innerText();
const water = { farm: "farm-a", plot: "plot-1", stage: "vegetative", medium: "mineral_soil", moistureMethod: "capacitive_calibrated", doseMl: 150, tankLevelPct: 80, maxDailyMl: 400, maxCycleMl: 300, maxRunS: 20, flowMlPerMin: 105 };
try {
  { // The pump. Both accounts may move this plot's pump, so only the mix-up itself is in the way.
    const s = await tab(GROWER, "en", "/irrigation"), first = await s.who(); let made = null;
    for (const moisturePct of [25, 26, 27, 28, 29]) { made = await s.post("/irrigation/simulation", { ...water, moisturePct }); if (made.body?.operation) break; }
    const id = made.body.operation.operationId, step = (eventType, more = {}) => s.post("/irrigation/simulation/transition", { farm: "farm-a", plot: "plot-1", operationId: id, eventType, ...more });
    await step("acknowledge"); await step("start", { tankLevelPct: 80 });
    await s.page.locator('[data-action="check-plot"]').click();
    if (!await until(async () => await s.page.locator('[data-action="pump-stop"]').count() > 0, 12000)) throw new Error(`the running watering did not appear: ${JSON.stringify(made).slice(0, 300)} ${(await name(s.page)).slice(0, 700)}`);
    await s.page.locator("#irr-tank").fill("80"); const button = s.page.locator('[data-action="pump-stop"]');
    const before = writes().length, second = await s.other(MANAGER); await button.click();
    ok("pump: tab A shows the first account's running watering, and the browser now holds another account", second && second !== first);
    await until(async () => s.answers.length > 0, 5000); const sent = writes().slice(before); notes.pump_answer = s.answers; notes.pump_reached_farm = sent;
    ok("pump: the stop is refused by the bridge itself", s.answers.join() === "POST /irrigation/simulation/transition 409", s.answers);
    ok("pump: nothing reached the farm", sent.length === 0, sent);
    const record = (await (await s.context.request.get(`${ORIGIN}/api/bff/irrigation/status?farm=farm-a&plot=plot-1`, { headers: HEAD })).json()).lastOperation;
    ok("pump: the watering still stands where the first account left it", record.status === "simulated_running" && record.operationId === id, record.status);
    ok("pump: tab A belongs to the second account now, with no typed value of the first", await until(async () => await s.page.locator("#irr-tank").count() === 0 || await s.page.locator("#irr-tank").inputValue() === "", 6000), await name(s.page));
    ok("pump: the refused step is not sent again", await wait(7000).then(() => s.answers.length === 1 && writes().length === before), s.answers);
    ok("pump: no page error", s.errors.length === 0, s.errors); await s.context.close();
  }
  { const s = await tab(UX_OWNER, "en", "/overview"); const season = await s.post("/crop-sessions", { farm: "farm-a", plot: "plot-3", crop: "tomato" }); if (season.status !== 200) throw new Error(`crop ${season.status}`); await s.context.close(); }
  for (const lang of ["en", "ar"]) { // The window. House 3 has no recorded window position yet; the owner records one.
    const s = await tab(UX_OWNER, lang, "/ventilation", "plot-3"), act = s.page.locator(`[data-action="vent-init-closed"]`);
    if (!await until(async () => await act.count() > 0, 12000)) { ok(`window ${lang}: the page offers the act`, false, (await name(s.page)).slice(0, 900)); await s.context.close(); continue; }
    const before = writes().length; await s.other(MANAGER); await act.click(); await until(async () => s.answers.length > 0, 5000);
    const sent = writes().slice(before); notes[`window_${lang}_answer`] = s.answers; notes[`window_${lang}_reached_farm`] = sent;
    ok(`window ${lang}: refused by the bridge, and nothing reached the farm`, s.answers.length === 1 && / 409$/.test(s.answers[0]) && sent.length === 0, { answers: s.answers, sent });
    await wait(1500); ok(`window ${lang}: no page error and nothing repeated`, s.errors.length === 0 && s.answers.length === 1, { errors: s.errors, answers: s.answers }); await s.context.close();
  }
  { // Words typed by one account.
    const s = await tab(UX_OWNER, "en", "/setup"), add = s.page.getByRole("button", { name: /Add (another|a) farm/i }).first();
    await until(async () => await add.count() > 0); await add.click(); await s.page.locator("#setup-label").fill("Words of the first account");
    await s.other(MANAGER); await s.page.evaluate(() => document.dispatchEvent(new Event("visibilitychange"))); await wait(2500);
    ok("setup: what the first account typed is gone, from the page and from the tab's memory", !(await s.page.evaluate(() => [...document.querySelectorAll("input")].map((e) => e.value).join() + JSON.stringify(sessionStorage))).includes("Words of the first"), await name(s.page));
    await s.context.close();
  }
  { // Signing out from the stale tab.
    const s = await tab(GROWER, "en", "/overview"); await wait(1500); const second = await s.other(MANAGER), before = outs();
    await s.page.getByRole("button", { name: "Sign out" }).first().click(); await wait(2500);
    ok("sign-out: the second account's session is not ended by the first account's page", await s.who() === second && outs() === before, { now: await s.who() !== null, outs: outs() - before });
    ok("sign-out: the page does not say it is signed out while somebody is signed in", !s.page.url().endsWith("/login") && await s.page.locator("#login-username, [data-intent]").count() === 0, s.page.url());
    await s.page.getByRole("button", { name: "Sign out" }).first().click(); await until(async () => await s.who() === null, 5000);
    ok("sign-out: the same button then signs the second account out", await s.who() === null && outs() === before + 1, outs() - before);
    await s.context.close();
  }
  { // The farm still decides. A viewer's own page and name change nothing about what a viewer may do.
    const s = await tab("viewer.house1", "en", "/overview"), id = await s.who();
    const r = await s.context.request.post(`${ORIGIN}/api/bff/irrigation/simulation`, { headers: { ...HEAD, "x-notebook-expected-actor": id }, data: { ...water, moisturePct: 25 } });
    ok("permission: a viewer who names himself correctly is still refused by the farm", r.status() === 403, r.status()); await s.context.close();
  }
} catch (error) { ok("the run came to its end", false, String(error).slice(0, 600)); } finally { await browser.close(); save(); }
