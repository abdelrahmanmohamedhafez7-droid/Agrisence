/**
 * UX-R3 — what a page that keeps itself current may rely on.
 *
 * 1. When the pump stopped is the farm's own `stop` event. The record's "updated" time moves on
 *    with every later step, so it is never handed out as the end of the watering.
 * 2. Every answer names the account it was given to, so an answer to another account that signed in
 *    from a second tab can be told apart from this page's own.
 */
import { after, before, beforeEach, describe, it } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createBff } from "../bff.mjs";

const T = { start: "2026-12-23T09:41:50.318954+00:00", stop: "2026-12-23T09:42:07.401008+00:00", confirm: "2026-12-23T09:42:17.962570+00:00" };
const EVENTS = [["create", "created"], ["acknowledge", "applied"], ["start", "applied"], ["stop", "applied"], ["confirm", "confirmed"]]
  .map(([event_type, outcome]) => ({ event_type, outcome, timestamp_utc: T[event_type] ?? "2026-12-23T09:41:49+00:00" }));
let upstreamServer; let appServer; let origin; let cookie; let calls = []; let op; let events; let detailStatus; let predicted; let barred = false; let configStatus;
const listen = async (server) => { await new Promise((done) => server.listen(0, "127.0.0.1", done)); return `http://127.0.0.1:${server.address().port}`; };

before(async () => {
  const dist = mkdtempSync(join(tmpdir(), "notebook-live-dist-"));
  writeFileSync(join(dist, "index.html"), "<!doctype html>");
  upstreamServer = createServer(async (req, res) => {
    let body = "";
    for await (const chunk of req) body += chunk;
    calls.push(`${req.method} ${req.url}`);
    const json = (status, value) => { res.writeHead(status, { "Content-Type": "application/json" }); res.end(JSON.stringify(value)); };
    const bearer = (req.headers.authorization ?? "").replace("Bearer ", "");
    if (req.url === "/api/v1/g01/sessions") return json(200, { session_token: `token-${JSON.parse(body).username}-aaaaaaaaaaaaaaaaaaaa`, token_type: "bearer" });
    const who = /^token-(\w+)-/.exec(bearer)?.[1];
    if (!who) return json(401, { detail: "no" });
    if (barred) return json(403, { detail: "no active membership for this session" });
    if (req.url === "/api/v1/g01/me") return json(200, { user_id: `usr-${who}`, session_id: "s", roles: ["OWNER"], memberships: [{ farm: "farm-a", plot: "plot-1", role: "OWNER" }] });
    if (req.url.startsWith("/api/v1/pump-simulation/accounting")) return json(200, { accounting: { today: "2026-12-23", delivered_today_ml: 29.8 } });
    if (req.url.startsWith("/api/v1/pump-simulation/operations?")) return json(200, { operations: [op], simulated: true });
    if (req.url.includes("/transitions")) return json(200, { status: "ok", operation: { ...op, status: JSON.parse(body).event_type === "stop" ? "awaiting_confirmation" : "confirmed", updated_at: T[JSON.parse(body).event_type] } });
    if (req.url.startsWith("/api/v1/pump-simulation/operations/")) return detailStatus === 200 ? json(200, { operation: { ...op, events } }) : json(detailStatus, { detail: "x" });
    if (req.url.startsWith("/api/v1/vent-simulation/state")) return json(200, { state: { state: "initialized", reported_state: "open", position_trusted: true, last_confirmed_transition_at: T.confirm, initialization_timestamp: T.start, active_operations: [] }, fault_assessment: null });
    if (req.url === "/api/v1/workflow/evaluate") return json(200, { decision: "x", environment_monitoring: predicted
      ? { status: "completed", prediction: { Current_Tair: 26, Predicted_Tair: 26, Predicted_Rhair: 66.9 } }
      : { status: "awaiting_six_cadenced_readings", received: 3, required: 6, prediction_performed: false } });
    if (req.url === "/api/v1/config") return configStatus === 200 ? json(200, { forecast_horizon_minutes: 10, sampling_interval_minutes: 5 }) : json(configStatus, {});
    return json(404, {});
  });
  const upstreamOrigin = await listen(upstreamServer);
  const bff = createBff({ upstreamOrigin, distDir: dist, sessionTtlSeconds: 3600 });
  appServer = createServer((req, res) => { void bff.handle(req, res); });
  origin = await listen(appServer);
});
after(async () => { await new Promise((done) => appServer.close(done)); await new Promise((done) => upstreamServer.close(done)); });

const signIn = async (username) => {
  const answer = await fetch(`${origin}/api/bff/session`, { method: "POST", headers: { "Content-Type": "application/json", "x-notebook-request": "1", Origin: origin },
    body: JSON.stringify({ username, password: "pw-live-reads-2026" }) });
  return (answer.headers.get("set-cookie") ?? "").split(";")[0];
};
const read = (path, jar = cookie) => fetch(`${origin}/api/bff${path}?farm=farm-a&plot=plot-1${path.startsWith("/vent") ? "&window=a" : ""}`, { headers: { cookie: jar, Origin: origin } });
const step = (eventType) => fetch(`${origin}/api/bff/irrigation/simulation/transition`, { method: "POST",
  headers: { cookie, "x-notebook-request": "1", Origin: origin, "Content-Type": "application/json" },
  body: JSON.stringify({ farm: "farm-a", plot: "plot-1", operationId: "sim-1", eventType, deliveredMl: 29.8, tankLevelPct: 80 }) });

beforeEach(async () => {
  barred = false; detailStatus = 200; predicted = true; configStatus = 200; events = EVENTS;
  op = { operation_id: "sim-1", status: "confirmed", version: 5, nominal_flow_ml_per_min: 105, reserved_dose_ml: 35, simulated_started_at: T.start, updated_at: T.confirm, delivered_ml: 29.8 };
  cookie = await signIn("first");
  calls = [];
});

describe("when the practice pump stopped", () => {
  it("keeps the stop time apart from the time the result was recorded", async () => {
    const { lastOperation, history } = await (await read("/irrigation/status")).json();
    assert.equal(lastOperation.updatedAtUtc, T.confirm);
    assert.equal(lastOperation.stoppedAtUtc, T.stop);
    assert.equal(history[0].stoppedAtUtc, T.stop);
  });
  it("needs no second read while the record itself still stands at the stop", async () => {
    Object.assign(op, { status: "awaiting_confirmation", updated_at: T.stop });
    assert.equal((await (await read("/irrigation/status")).json()).lastOperation.stoppedAtUtc, T.stop);
    assert.equal(calls.filter((call) => call.includes("/operations/")).length, 0);
  });
  it("says nothing was recorded when a watering failed without a stop", async () => {
    Object.assign(op, { status: "failed" }); events = EVENTS.slice(0, 3);
    assert.equal((await (await read("/irrigation/status")).json()).lastOperation.stoppedAtUtc, null);
  });
  it("still answers when that one read fails, and names no time", async () => {
    detailStatus = 503;
    const answer = await read("/irrigation/status");
    assert.equal(answer.status, 200);
    assert.equal((await answer.json()).lastOperation.stoppedAtUtc, null);
  });
  it("carries the same stop time through stopping and recording", async () => {
    Object.assign(op, { status: "simulated_running", updated_at: T.start });
    assert.equal((await (await step("stop")).json()).operation.stoppedAtUtc, T.stop);
    assert.equal((await (await step("confirm")).json()).operation.stoppedAtUtc, T.stop);
  });
});

describe("whose answer this is", () => {
  it("names the account each answer was given to", async () => {
    const other = await signIn("second");
    assert.equal((await read("/irrigation/status")).headers.get("x-notebook-actor"), "usr-first");
    assert.equal((await read("/irrigation/status", other)).headers.get("x-notebook-actor"), "usr-second");
    assert.equal((await read("/irrigation/status", "none=1")).headers.get("x-notebook-actor"), null);
  });
  it("says since when a window has stood where it was last confirmed", async () => {
    assert.equal((await (await read("/ventilation/status")).json()).state.lastConfirmedAtUtc, T.confirm);
  });
});

describe("how far ahead a climate prediction looks", () => {
  const ask = async () => (await (await fetch(`${origin}/api/bff/journeys`, { method: "POST", headers: { cookie, "x-notebook-request": "1", Origin: origin, "Content-Type": "application/json" },
    body: JSON.stringify({ environment: "greenhouse", scenario: "monitor_existing_crop", crop: "tomato", farm: "farm-a", plot: "plot-1", run_climate_cycle: true }) })).json()).climate;
  it("is the farm's own setting, read only when something was predicted", async () => {
    assert.equal((await ask()).prediction.horizonMinutes, 10);
    predicted = false; calls = [];
    assert.equal((await ask()).prediction, null);
    assert.ok(!calls.some((call) => call.includes("/config")));
  });
  it("is left open when the farm does not say it, and the prediction is kept", async () => {
    configStatus = 503;
    const { prediction } = await ask();
    assert.equal(prediction.horizonMinutes, null);
    assert.equal(prediction.predictedTairC, 26);
  });
});

describe("an account with no place left", () => {
  const session = (method = "GET") => fetch(`${origin}/api/bff/session`, { method, headers: { cookie, "x-notebook-request": "1", Origin: origin } });
  it("is told so, instead of being told that the farm cannot be reached", async () => {
    barred = true;
    assert.equal((await session()).status, 403);
    assert.equal((await fetch(`${origin}/api/bff/session`, { method: "POST", headers: { "Content-Type": "application/json", "x-notebook-request": "1", Origin: origin }, body: JSON.stringify({ username: "first", password: "pw-live-reads-2026" }) })).status, 403);
  });
  it("can sign out: the notebook gives up the only copy of its key", async () => {
    barred = true;
    assert.equal((await session("DELETE")).status, 204);
    barred = false;
    assert.equal((await session()).status, 401);
  });
});
