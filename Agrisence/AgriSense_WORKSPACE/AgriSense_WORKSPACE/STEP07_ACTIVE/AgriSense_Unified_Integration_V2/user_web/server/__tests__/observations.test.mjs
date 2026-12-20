/**
 * UX-CP03-A — the accepted-history read surface, as tested behaviour.
 *
 * A real HTTP upstream stands in for the farm and answers with rows the ingestion path
 * would have stored. Every control below is about honesty rather than plumbing: a gap is
 * reported as a gap, an empty window says EMPTY, and freshness is computed once, here, so
 * no screen can invent its own.
 */
import { after, before, beforeEach, describe, it } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { mkdtempSync, writeFileSync, mkdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createBff } from "../bff.mjs";

const PASSWORD = "pw-history-2026";
const TOKEN = "upstream-token-hhhhhhhhhhhhhhhhhhhh";
const CADENCE = { requiredReadings: 6, intervalMinutes: 5, toleranceSeconds: 6 };

let upstreamServer;
let upstreamOrigin;
let calls = [];
let nextAnswer = null;
let appServer;
let appOrigin;
let dist;

async function listen(server) {
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  return `http://127.0.0.1:${server.address().port}`;
}

function json(res, status, body) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify(body));
}

function rowAt(minutesAgo, { farm = "farm-a", plot = "plot-1", origin = "field_sensor" } = {}) {
  const observed = new Date(Date.now() - minutesAgo * 60_000);
  observed.setMilliseconds(0);
  return {
    observationId: `obs-${minutesAgo}`,
    farm,
    plot,
    observedAtUtc: observed.toISOString().replace(/\.\d+Z$/, "Z"),
    receivedAtUtc: observed.toISOString().replace(/\.\d+Z$/, "Z"),
    sequence: 1,
    origin,
    values: { Tair: 24.5, Rhair: 61 },
    units: { Tair: "°C", Rhair: "%RH" },
    provenance: { Tair: "field_sensor", Rhair: "field_sensor" }
  };
}

function answer(rows, { state = null } = {}) {
  return {
    contract: "g0-observation-http/1",
    scope: { farm: "farm-a", plot: "plot-1" },
    window: { startUtc: "2026-12-19T00:00:00Z", endUtc: "2026-12-20T00:00:00Z", limit: 500 },
    state: state ?? (rows.length ? "RECORDED" : "EMPTY"),
    count: rows.length,
    observations: rows,
    latest: rows.length ? rows[rows.length - 1] : null,
    ledger: { count: rows.length, firstObservedAtUtc: null, lastObservedAtUtc: null },
    cadence: CADENCE
  };
}

before(async () => {
  dist = mkdtempSync(join(tmpdir(), "notebook-history-"));
  writeFileSync(join(dist, "index.html"), "<!doctype html><title>notebook</title>");
  mkdirSync(join(dist, "assets"));
  writeFileSync(join(dist, "assets", "app.js"), "console.log(1)");

  upstreamServer = createServer(async (req, res) => {
    const chunks = [];
    for await (const chunk of req) chunks.push(chunk);
    calls.push({ method: req.method, url: req.url, auth: req.headers.authorization ?? null });

    if (req.method === "POST" && req.url === "/api/v1/g01/sessions") {
      const parsed = JSON.parse(Buffer.concat(chunks).toString("utf8") || "{}");
      if (parsed.username === "operator-b" && parsed.password === PASSWORD) {
        return json(res, 200, { session_token: TOKEN, token_type: "bearer" });
      }
      return json(res, 401, { detail: "credentials do not verify" });
    }
    const bearer = (req.headers.authorization ?? "").replace(/^Bearer /, "");
    if (bearer !== TOKEN) return json(res, 401, { detail: "session was revoked" });
    if (req.method === "GET" && req.url === "/api/v1/g01/me") {
      return json(res, 200, {
        user_id: "usr-operator-b", session_id: "s-1", roles: ["OPERATOR"],
        memberships: [{ farm: "farm-a", plot: "plot-1", role: "OPERATOR" }]
      });
    }
    if (req.method === "GET" && req.url.startsWith("/api/v1/pump-simulation/accounting?")) {
      return json(res, 200, { accounting: {
        today: "2026-12-20", delivered_today_ml: 1200, reserved_today_ml: 300,
        uncertain_today_ml: 0, delivered_lifetime_ml: 5400, current_cycle_status: "OPEN",
        current_cycle_budget_ml: 9000, current_cycle_usage_ml: 1500,
        cycle_note: "per-cycle quantities are not lifetime quantities"
      } });
    }
    if (req.method === "GET" && req.url.startsWith("/api/v1/pump-simulation/operations?")) {
      return json(res, 200, { operations: [{ operation_id: "op-1", state: "COMPLETED",
        started_at: "2026-12-20T05:00:00Z", ended_at: "2026-12-20T05:04:00Z" }],
        count: 1, simulated: true, physical_pump_command: false, actuation_enabled: false });
    }
    if (req.method === "GET" && req.url.startsWith("/api/v1/vent-simulation/state?")) {
      return json(res, 200, {
        status: "read", scope: { farm: "farm-a", plot: "plot-1" },
        assessed_at: "2026-12-20T06:00:00Z",
        state: { state: "uninitialized", reported_state: "unknown", reported_quality: "unknown",
                 position_trusted: false, initialization_confirmed: false,
                 initialization_timestamp: null, desired_state: null, state_version: 0,
                 awaiting_reconciliation: false, manual_override: null,
                 active_ventilation_reasons: null },
        fault_assessment: { feedback_status: "unavailable",
                            feedback_freshness: "not_established",
                            communication_status: "unavailable",
                            suspected_actuator_jam: "unknown", issues: [] }
      });
    }
    if (req.method === "GET" && req.url.startsWith("/api/v1/observations?")) {
      if (typeof nextAnswer === "function") return nextAnswer(req, res);
      return json(res, 200, answer([]));
    }
    return json(res, 404, { detail: "no such route" });
  });
  upstreamOrigin = await listen(upstreamServer);

  appServer = createServer((req, res) => bffHandler(req, res));
  appOrigin = await listen(appServer);
  const port = Number(new URL(appOrigin).port);
  const bff = createBff({ upstreamOrigin, distDir: dist, port, sessionTtlSeconds: 3600 });
  bffHandler = (req, res) => { void bff.handle(req, res); };
});

let bffHandler = null;

after(async () => {
  await new Promise((resolve) => appServer.close(resolve));
  await new Promise((resolve) => upstreamServer.close(resolve));
});

beforeEach(() => {
  calls = [];
  nextAnswer = null;
});

const HEADERS = { "content-type": "application/json", "x-notebook-request": "1" };

async function session() {
  const response = await fetch(`${appOrigin}/api/bff/session`, {
    method: "POST", headers: HEADERS,
    body: JSON.stringify({ username: "operator-b", password: PASSWORD })
  });
  return (response.headers.get("set-cookie") ?? "").split(";")[0];
}

async function history(cookie, query = "farm=farm-a&plot=plot-1&hours=6") {
  const response = await fetch(`${appOrigin}/api/bff/observations?${query}`, {
    headers: { cookie }
  });
  return { status: response.status, body: await response.json() };
}

describe("the history read", () => {
  it("needs a session and asks the farm nothing without one", async () => {
    const answer = await history("nb_session=never-issued");
    assert.equal(answer.status, 401);
    assert.equal(calls.filter((call) => call.url?.startsWith("/api/v1/observations")).length, 0);
  });

  it("names one farm and one plot, and refuses a read without them", async () => {
    const cookie = await session();
    for (const query of ["", "farm=farm-a", "plot=plot-1", "farm=farm-a&plot="]) {
      const refused = await history(cookie, query);
      assert.equal(refused.status, 400, query);
    }
    assert.equal(calls.filter((call) => call.url?.startsWith("/api/v1/observations")).length, 0);
  });

  it("never sends a wildcard as a scope", async () => {
    const cookie = await session();
    for (const query of ["farm=*&plot=plot-1", "farm=farm-a&plot=*", "farm=*&plot=*"]) {
      const refused = await history(cookie, query);
      assert.equal(refused.status, 400, query);
    }
    assert.equal(calls.filter((call) => call.url?.startsWith("/api/v1/observations")).length, 0);
  });

  it("forwards a bounded window and the farm's own bearer token", async () => {
    const cookie = await session();
    await history(cookie, "farm=farm-a&plot=plot-1&hours=2");
    const forwarded = calls.find((call) => call.url?.startsWith("/api/v1/observations"));
    assert.equal(forwarded.auth, `Bearer ${TOKEN}`);
    const params = new URLSearchParams(forwarded.url.split("?")[1]);
    const span = (Date.parse(params.get("end")) - Date.parse(params.get("start"))) / 3600_000;
    assert.ok(Math.abs(span - 2) < 0.01, `window was ${span}h`);
  });

  it("refuses a window longer than the farm will answer", async () => {
    const cookie = await session();
    const refused = await history(cookie, "farm=farm-a&plot=plot-1&hours=1000");
    assert.equal(refused.status, 400);
  });

  it("says EMPTY, with no points and no latest, when nothing was recorded", async () => {
    const cookie = await session();
    const answer = await history(cookie);
    assert.equal(answer.status, 200);
    assert.equal(answer.body.state, "EMPTY");
    assert.deepEqual(answer.body.points, []);
    assert.equal(answer.body.freshness.state, "MISSING");
    assert.equal(answer.body.freshness.ageSeconds, null);
  });

  it("carries the rows through unchanged, with units, provenance and origin", async () => {
    const rows = [rowAt(20), rowAt(15, { origin: "synthetic_demo" }), rowAt(10)];
    nextAnswer = (req, res) => json(res, 200, answer(rows));
    const cookie = await session();
    const read = await history(cookie);
    assert.equal(read.body.count, 3);
    assert.equal(read.body.points[1].origin, "synthetic_demo");
    assert.equal(read.body.points[0].units.Tair, "°C");
    assert.equal(read.body.points[0].provenance.Tair, "field_sensor");
    assert.deepEqual(read.body.points[0].values, { Tair: 24.5, Rhair: 61 });
  });

  it("calls a reading fresh while it is inside one cadence", async () => {
    nextAnswer = (req, res) => json(res, 200, answer([rowAt(1)]));
    const cookie = await session();
    const read = await history(cookie);
    assert.equal(read.body.freshness.state, "FRESH");
    assert.equal(read.body.freshness.expectedIntervalSeconds, 300);
    assert.equal(read.body.irregular, false);
  });

  it("calls a reading late, then stale, as the clock moves past the cadence", async () => {
    nextAnswer = (req, res) => json(res, 200, answer([rowAt(8)]));
    const cookie = await session();
    let read = await history(cookie);
    assert.equal(read.body.freshness.state, "LATE");

    nextAnswer = (req, res) => json(res, 200, answer([rowAt(47)]));
    read = await history(cookie);
    assert.equal(read.body.freshness.state, "STALE");
    assert.ok(read.body.freshness.ageReadings > 2);
  });

  it("reports a cadence break inside the window instead of smoothing it", async () => {
    nextAnswer = (req, res) => json(res, 200, answer([rowAt(60), rowAt(55), rowAt(20), rowAt(15)]));
    const cookie = await session();
    const read = await history(cookie);
    assert.equal(read.body.count, 4);
    assert.equal(read.body.irregular, true);
    assert.ok(read.body.largestGapSeconds >= 35 * 60);
  });

  it("passes the farm's refusal through as a refusal", async () => {
    nextAnswer = (req, res) => json(res, 403, { detail: "not in scope" });
    const cookie = await session();
    const read = await history(cookie, "farm=farm-b&plot=plot-9");
    assert.equal(read.status, 403);
    assert.equal(read.body.detail, "this farm and plot are not in your scope");
  });

  it("treats the farm's 401 as a revocation, the same way everywhere", async () => {
    nextAnswer = (req, res) => json(res, 401, { detail: "session was revoked" });
    const cookie = await session();
    const read = await history(cookie);
    assert.equal(read.status, 401);
  });

  it("exposes no ingestion route to the browser", async () => {
    const cookie = await session();
    const refused = await fetch(`${appOrigin}/api/bff/readings`, {
      method: "POST", headers: { ...HEADERS, cookie },
      body: JSON.stringify({ Tair: 1 })
    });
    assert.equal(refused.status, 404);
    assert.equal(calls.filter((call) => call.url === "/api/v1/readings").length, 0);
  });
});

describe("the dashboard's two control loops", () => {
  it("reads irrigation accounting and its last operation", async () => {
    const cookie = await session();
    const response = await fetch(`${appOrigin}/api/bff/irrigation/status?farm=farm-a&plot=plot-1`,
      { headers: { cookie } });
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.accounting.deliveredTodayMl, 1200);
    assert.equal(body.accounting.currentCycleStatus, "OPEN");
    assert.equal(body.lastOperation.operationId, "op-1");
    assert.equal(body.simulated, true);
    assert.equal(body.physicalPumpCommand, false);
    assert.equal(body.actuationEnabled, false);
  });

  it("refuses an irrigation read that names no place, without asking the farm", async () => {
    const cookie = await session();
    const before = calls.filter((call) => call.url?.includes("pump-simulation")).length;
    const response = await fetch(`${appOrigin}/api/bff/irrigation/status?farm=farm-a`,
      { headers: { cookie } });
    assert.equal(response.status, 400);
    assert.equal(calls.filter((call) => call.url?.includes("pump-simulation")).length, before);
  });

  it("passes the ventilation state words through unchanged", async () => {
    const cookie = await session();
    const response = await fetch(`${appOrigin}/api/bff/ventilation/status?farm=farm-a&plot=plot-1`,
      { headers: { cookie } });
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.state.state, "uninitialized");
    assert.equal(body.state.reportedState, "unknown");
    assert.equal(body.state.positionTrusted, false);
    assert.equal(body.fault.feedbackStatus, "unavailable");
    // Nothing is promoted: an uninitialised window does not become "closed" or "ok".
    assert.equal(body.state.state.includes("closed"), false);
  });

  it("refuses a wildcard status read before the farm is asked", async () => {
    const cookie = await session();
    const response = await fetch(`${appOrigin}/api/bff/ventilation/status?farm=*&plot=*`,
      { headers: { cookie } });
    assert.equal(response.status, 400);
  });
});
