import { launch, open, wait } from "./lib.mjs"; import { execFileSync } from "node:child_process"; import { writeFileSync } from "node:fs";
const b = await launch(false), out = { runs: [] };
const s = await open(b, { user: "grower.house1", scope: { farm: "farm-a", plot: "plot-1" }, size: [1100, 1500] });
const anchor = new Date(Math.floor(Date.now() / 1000) * 1000 - 25.5 * 60000).toISOString().replace("Z", "+00:00");
const feed = (a, z) => execFileSync(process.env.PY, ["six.py", process.env.V2, "http://127.0.0.1:8127", a, z, anchor]).toString().trim().split("\n");
const ask = async (name) => {
  await s.go("/journeys"); await s.p.waitForSelector(".guide-first .places button"); await wait(900);
  await s.p.locator(".guide-first .places li button").nth(2).click();
  await wait(500);
  if (await s.p.locator("select#g-crop").count()) await s.p.selectOption("#g-crop", "tomato"); if (await s.p.locator("#g-stage").count()) await s.p.selectOption("#g-stage", "vegetative");
  await s.p.fill("#g-air_temperature", "26"); await s.p.fill("#g-air_humidity", "66.5"); await s.p.locator("label", { hasText: "Also predict the greenhouse air" }).locator("input").check();
  const n = s.log.writes.length, t = Date.now(); await s.p.locator(".guide-ask .btn--primary").click(); await s.p.waitForSelector(".verdict", { timeout: 120000 }); await wait(1200);
  for (const d of await s.p.locator("main details:not([open]) > summary").all()) await d.click().catch(() => {});
  const text = await s.p.locator("main").innerText(); const w = s.log.writes.slice(n);
  const r = { name, ms: Date.now() - t, requests: w.map((x) => x.path), body: w[0]?.body, text }; out.runs.push(r); await s.p.screenshot({ path: `shots/clim-${name}.png`, fullPage: true });
  console.log("=====", name, r.ms, JSON.stringify(r.requests), "\n", r.body, "\n", text.slice(0, name==="six"?6000:1500)); };
s.p.on("response", async (r) => { if (r.request().method() === "POST" && /journey/.test(r.url())) { const j = await r.json().catch(() => null); out.runs.length; (out.answers ??= []).push(j?.climate ?? j?.data?.climate ?? j); } });
await ask("none"); out.feed3 = feed(0, 3); await ask("three"); out.feed6 = feed(3, 6); console.log(out.feed3, out.feed6); await ask("six");
console.log(JSON.stringify(out.answers)); out.errors = s.log.err; writeFileSync("climate.json", JSON.stringify(out, null, 1)); await b.close();
