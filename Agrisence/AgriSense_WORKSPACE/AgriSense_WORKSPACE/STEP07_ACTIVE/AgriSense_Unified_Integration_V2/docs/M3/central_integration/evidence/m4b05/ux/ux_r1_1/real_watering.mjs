/**
 * One practice watering through the running notebook service and a throwaway farm.
 *   UX_ORIGIN=http://127.0.0.1:8098 UX_OWNER=… UX_PASSWORD=… node real_watering.mjs <out.json>
 * The first watering sets the plot's limits; `maxRunS: 20` makes the farm allow less than was asked.
 * A: the amount asked for is reported as delivered (what the page did before UX-R1.1).
 * B: the recorded pump time times the authorised flow is reported (what it does now).
 * Real farm answers, synthetic plot, no fault injected. Nothing here has a pump.
 */
import { writeFileSync } from "node:fs";
const base = process.env.UX_ORIGIN, scope = { farm: "synthetic-lab", plot: "bench-1" };
const login = await fetch(`${base}/api/bff/session`, { method: "POST", headers: { "Content-Type": "application/json", "x-notebook-request": "1", Origin: base },
  body: JSON.stringify({ username: process.env.UX_OWNER, password: process.env.UX_PASSWORD }) });
const cookie = login.headers.get("set-cookie").split(";")[0];
const call = async (path, body) => { const r = await fetch(`${base}/api/bff${path}`, { method: body ? "POST" : "GET",
  headers: { cookie, "Content-Type": "application/json", "x-notebook-request": "1", Origin: base }, body: body ? JSON.stringify(body) : undefined });
  return { status: r.status, body: await r.json() }; };
const ask = (moisturePct) => ({ ...scope, stage: "vegetative", medium: "mineral_soil", moistureMethod: "capacitive_calibrated", moisturePct,
  doseMl: 150, tankLevelPct: 80, maxDailyMl: 5000, maxCycleMl: 1000, maxRunS: 20, flowMlPerMin: 105 });
const step = (operationId, eventType, extra = {}) => call("/irrigation/simulation/transition", { ...scope, operationId, eventType, tankLevelPct: 80, ...extra });
const pick = ({ operationId, status, doseMl, reservedMl, authorizedRunS, deliveredMl, uncertainMl, mine }) =>
  ({ operationId, status, doseMl, reservedMl, authorizedRunS, deliveredMl, uncertainMl, mine });
const out = { real: true, injected: false, runs: [] };
for (const kind of process.argv.includes("--after-only") ? ["after"] : ["before", "after"]) {
  const moisture = Number(process.env.UX_SOIL ?? 22) + (kind === "after" ? 1 : 0);
  const advice = (await call("/irrigation/advice", ask(moisture))).body.rule4;
  const opened = await call("/irrigation/simulation", ask(moisture));
  if (opened.status !== 200) { out.runs.push({ kind, moisture, decision: advice?.decision, reasons: advice?.reasons, waitRemainingS: advice?.waitRemainingS, refused: opened.body.detail }); break; }
  let op = opened.body.operation;
  await step(op.operationId, "acknowledge"); await step(op.operationId, "start");
  const allowed = op.authorizedRunS; await new Promise((r) => setTimeout(r, (allowed - Math.min(allowed * 0.12, 1.5)) * 1000));
  op = (await step(op.operationId, "stop")).body.operation;
  const minutes = (Date.parse(op.updatedAtUtc) - Date.parse(op.startedAtUtc)) / 60000;
  const amount = kind === "before" ? 150 : Math.floor(Math.min(op.reservedMl, minutes * op.flowMlPerMin) * 10) / 10;
  const end = await step(op.operationId, "confirm", { deliveredMl: amount });
  const status = (await call(`/irrigation/status?farm=${scope.farm}&plot=${scope.plot}`)).body;
  out.runs.push({ kind, moisture, decision: advice.decision, reported: amount, http: end.status, operation: pick(end.body.operation),
    sameInHistory: JSON.stringify(pick(status.history[0])) === JSON.stringify(pick(end.body.operation)),
    totals: { delivered: status.accounting.deliveredTodayMl, reserved: status.accounting.reservedTodayMl, uncertain: status.accounting.uncertainTodayMl } });
}
writeFileSync(process.argv[2], JSON.stringify(out, null, 1) + "\n"); console.log(JSON.stringify(out, null, 1));
