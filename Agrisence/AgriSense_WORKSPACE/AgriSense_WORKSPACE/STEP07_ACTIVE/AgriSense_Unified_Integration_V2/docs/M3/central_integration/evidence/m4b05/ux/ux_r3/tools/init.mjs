import { launch, open, wait } from "./lib.mjs"; const b = await launch(false);
const s = await open(b, { user: "manager.farm", scope: { farm: "farm-a", plot: "plot-1" }, size: [1100, 1700] });
await s.go("/ventilation"); await wait(2500);
for (const w of ["A", "B"]) { await s.p.getByRole("button", { name: new RegExp(`Window ${w}`) }).or(s.p.getByRole("tab", { name: new RegExp(`Window ${w}`) })).first().click(); await wait(800); await s.p.click("[data-action=vent-init-closed]"); await wait(1500); }
console.log(new Date().toISOString(), s.log.writes.length, s.log.err); await b.close();
