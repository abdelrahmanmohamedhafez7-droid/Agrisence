import { launch, open, wait } from "./lib.mjs"; import { writeFileSync } from "node:fs";
const S = { farm: "farm-a", plot: "plot-1" }, q = "?farm=farm-a&plot=plot-1";
const b = await launch(true);
const ONLY = process.argv[2];
const D = await open(b, { user: "viewer.house1", scope: S, size: [860, 900], opts: { recordVideo: { dir: "rec/demoD", size: { width: 860, height: 900 } } } });
const t0D = Date.now();
const C = await open(b, { user: "manager.farm", scope: S, size: [640, 900], opts: { recordVideo: { dir: "rec/demoC", size: { width: 640, height: 900 } } } });
const t0C = Date.now();
const out = { dashboardAccount: "viewer (may only read)", controlAccount: "operator", plot: S, steps: [], offsets: { d: t0D, c: t0C } };
const scene = () => D.p.evaluate(() => { const s = document.querySelector(".today-scene"); return { water: s.dataset.water === "true", a: s.dataset.windowA, b: s.dataset.windowB, scene: s.dataset.scene, facts: [...s.querySelectorAll(".scene-facts li")].map((x) => x.textContent), pump: document.querySelector("[data-fact]")?.textContent, windows: [...document.querySelectorAll("[data-window]")].map((x) => x.innerText.replace(/\n+/g, " | ")) }; });
const mark = async (name, did, until) => {
  const at = Date.now(); if (did) await did(); const sent = Date.now(); let ms = null;
  if (until) { try { await D.p.waitForFunction(({k,v,w,not}) => { const e=document.querySelector(".today-scene"); const got = k==="fact" ? document.querySelector("[data-fact]")?.dataset.fact : k==="asked" ? String(document.querySelector(`[data-window=${w}]`)?.innerText.includes("Asked to")) : e.dataset[k]; return not ? got!==v : got===v; }, until, { timeout: 25000, polling: 100 }); ms = Date.now() - sent; } catch { ms = "not seen in 25 s"; } }
  const x = { step: name, at: new Date(at).toISOString(), clip: (at - t0D) / 1000, dashboardFollowedAfterMs: ms, dashboard: await scene() }; out.steps.push(x); console.log(JSON.stringify(x)); return x;
};
const press = async (a) => { const l = C.p.locator(`[data-action=${a}]`); await l.waitFor({ timeout: 15000 }); await l.scrollIntoViewIfNeeded(); await wait(500); await l.click(); };
const wtr = (v) => ({ k: "water", v: "true", not: !v });
const fact = (f) => ({ k: "fact", v: f });
await D.go("/overview"); await D.p.waitForSelector(".today-scene[data-scene=live]", { timeout: 20000 }); await wait(4000);
const play = D.p.getByRole("button", { name: "Play the motion" }); if (await play.count()) await play.click();
await mark("before");
if (ONLY !== "windows") {
await C.go("/irrigation"); await C.p.waitForSelector("#irr-stage option:nth-child(2)", { state: "attached" });

await C.p.selectOption("#irr-stage", "vegetative"); await C.p.selectOption("#irr-medium", "mineral_soil"); await C.p.fill("#irr-moisture", "22"); await C.p.fill("#irr-tank", "80");
await C.p.locator("summary", { hasText: /limit/i }).first().click(); await C.p.fill("#irr-max-run", "20"); await press("irrigation-advice");
await mark("operator opens a watering", () => press("irrigation-run"), fact("asked"));
await press("pump-acknowledge"); await wait(500);
await mark("pump starts", () => press("pump-start"), wtr(true));
await mark("still running"); { const r=(await C.api("/irrigation/status"+q)).body.lastOperation; await wait(Math.max(0, Date.parse(r.startedAtUtc)+17000-Date.now())); }
await mark("pump stops", () => press("pump-stop"), wtr(false));
const op = (await C.api("/irrigation/status" + q)).body.lastOperation;
const ml = Math.floor(Math.min(op.reservedMl, (Date.parse(op.stoppedAtUtc) - Date.parse(op.startedAtUtc)) / 60000 * op.flowMlPerMin) * 10) / 10;
await wait(2500); await C.p.fill("#pump-delivered", String(ml));
await mark(`operator records ${ml} ml`, () => press("pump-confirm"), fact("idle"));
const end = (await C.api("/irrigation/status" + q)).body; out.watering = { operationId: end.lastOperation.operationId, status: end.lastOperation.status, startedAtUtc: end.lastOperation.startedAtUtc, stoppedAtUtc: end.lastOperation.stoppedAtUtc, authorizedRunS: end.lastOperation.authorizedRunS, deliveredMl: end.lastOperation.deliveredMl, accounting: end.accounting, physicalPumpCommand: end.lastOperation.physicalPumpCommand };
await wait(2500);
}

const pick = async (w) => { await C.p.getByRole("button", { name: new RegExp(`Window ${w}`) }).or(C.p.getByRole("tab", { name: new RegExp(`Window ${w}`) })).first().click(); await wait(800); };
const seen = (w, v) => ({ k: "window" + w, v });
const read = async (w) => (await C.api("/ventilation/status" + q + "&window=" + w)).body;
out.windows = [];
await C.go("/ventilation"); await C.p.waitForSelector("#vent-air-t"); await wait(1200);
async function move(w, air, target) {
  await pick(w); const st = await read(w.toLowerCase());
  await C.p.selectOption("#vent-stage", "vegetative").catch(() => {}); 
  for (const [id, v] of Object.entries(air)) await C.p.fill("#" + id, String(v));
  const weather = C.p.locator("#vent-hazard"); if (await weather.count()) await weather.selectOption("clear").catch(async () => weather.selectOption({ index: 1 }));
  await press("vent-evaluate"); await wait(2500);
  const said = await C.p.locator(".verdict").first().innerText().catch(() => "no answer");
  const can = await C.p.locator("[data-action=vent-open]").count();
  const row = { window: w, target, at: new Date().toISOString(), before: { reported: st.state?.reportedState, trusted: st.state?.positionTrusted }, answer: said, offered: can > 0 }; out.windows.push(row); console.log(JSON.stringify(row));
  if (!can) return false;
  await mark(`window ${w}: asked to ${target}`, () => press("vent-open"), { k: "asked", w: w.toLowerCase(), v: "true" });
  await press("vent-acknowledge");
  await mark(`window ${w}: movement starts`, () => press("vent-start"), seen(w, "unknown"));
  await wait(3500); await press("vent-pending"); await C.p.waitForSelector("#vent-reported"); await C.p.selectOption("#vent-reported", target === "open" ? "open" : "closed");
  await mark(`window ${w}: ${target} confirmed`, () => press("vent-confirm"), seen(w, target === "open" ? "open" : "closed"));
  const now = await read(w.toLowerCase()); row.after = { reported: now.state.reportedState, trusted: now.state.positionTrusted, confirmedAt: now.state.lastConfirmedAtUtc, activeOperation: now.activeOperation }; return true;
}
const HOT = { "vent-air-t": 33, "vent-air-rh": 88, "vent-out-t": 24, "vent-out-rh": 45 }, COOL = { "vent-air-t": 18, "vent-air-rh": 60, "vent-out-t": 15, "vent-out-rh": 60 };
try {
  if (await move("A", HOT, "open")) { await wait(3000); await mark("window A open, B untouched"); }
  if (await move("B", HOT, "open")) { await wait(3000); await mark("both open"); }
  if (process.env.CLOSE) { await C.go("/ventilation"); await C.p.waitForSelector("#vent-air-t"); await wait(1000);
    const till = Date.parse((await read("a")).state.lastConfirmedAtUtc) + Number(process.env.CLOSE) * 1000; while (Date.now() < till) await wait(1000);
    await move("A", COOL, "close"); await wait(3000); }
  await mark("end");
} catch (e) { out.error = String(e).slice(0, 600); console.log(out.error); await C.p.screenshot({ path: "shots/demo-err.png", fullPage: true }); }
out.dashboardWrites = D.log.writes.length; out.dashboardErrors = D.log.err; out.controlErrors = C.log.err;
await D.c.close(); await C.c.close(); await b.close(); writeFileSync(process.env.OUT ?? "demo.json", JSON.stringify(out, null, 1));
