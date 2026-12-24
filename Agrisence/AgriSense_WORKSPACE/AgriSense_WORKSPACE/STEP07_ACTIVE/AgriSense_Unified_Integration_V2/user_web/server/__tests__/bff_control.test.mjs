/**
 * UX-CP05-C — irrigation and ventilation across the notebook's boundary.
 *
 * The upstream below is a real HTTP server that records every request, so each control
 * observes what actually crossed: which scope was asked for, which inputs were forwarded,
 * whether the simulation double opt-in was set, and what the browser was handed back.
 */
import { after, before, beforeEach, describe, it } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { mkdtempSync, writeFileSync, mkdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createBff } from "../bff.mjs";

const PASSWORD = "pw-control-owner-2026";
const TOKEN = "upstream-token-control-aaaaaaaaaa";

let upstreamServer;
let upstreamOrigin;
let appServer;
let appOrigin;
let dist;
let calls = [];
let pumpStatus = 200;
let pumpSteps = [];
let listStatus = 200;
/** What the farm kept with the listed watering. */
let listed = null;
let listMany = 0;

async function listen(server) {
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  return `http://127.0.0.1:${server.address().port}`;
}

function json(res, status, body) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify(body));
}

const FARMS = { count: 1, farms: [{ farm: "farm-a", described: true, plots: [
  { plot: "plot-1", environment: "greenhouse", characteristics: {} },
  { plot: "plot-2", environment: "open_field", characteristics: {} }
] }] };
const SESSIONS = { count: 1, crop_sessions: [
  { crop_session_id: "cs-1", farm: "farm-a", plot: "plot-1", crop: "tomato", status: "ACTIVE" },
  { crop_session_id: "cs-2", farm: "farm-a", plot: "plot-2", crop: "tomato", status: "ACTIVE" }
] };

before(async () => {
  dist = mkdtempSync(join(tmpdir(), "notebook-control-dist-"));
  writeFileSync(join(dist, "index.html"), "<!doctype html><title>notebook</title>");
  mkdirSync(join(dist, "assets"));
  writeFileSync(join(dist, "assets", "app.js"), "console.log(1)");

  upstreamServer = createServer(async (req, res) => {
    const chunks = [];
    for await (const chunk of req) chunks.push(chunk);
    const body = Buffer.concat(chunks).toString("utf8");
    calls.push({ method: req.method, url: req.url, body });

    if (req.method === "POST" && req.url === "/api/v1/g01/sessions") {
      const parsed = JSON.parse(body || "{}");
      if (parsed.username === "owner-control" && parsed.password === PASSWORD) {
        return json(res, 200, { session_token: TOKEN, token_type: "bearer" });
      }
      return json(res, 401, { detail: "credentials do not verify" });
    }
    const bearer = (req.headers.authorization ?? "").replace(/^Bearer /, "");
    if (bearer !== TOKEN) return json(res, 401, { detail: "session was revoked" });

    if (req.url === "/api/v1/g01/me") {
      return json(res, 200, { user_id: "usr-1", session_id: "s-1", roles: ["OWNER"],
        memberships: [{ farm: "farm-a", plot: "plot-1", role: "OWNER" }] });
    }
    if (req.url === "/api/v1/g01/me/capabilities") {
      return json(res, 200, { user_id: "usr-1", roles: ["OWNER"], scopes: [
        { farm: "farm-a", plot: "plot-1", role: "OWNER", permissions: ["pump:simulate"] }] });
    }
    if (req.url === "/api/v1/g01/farms") return json(res, 200, FARMS);
    if (req.url === "/api/v1/g01/crops/sessions") return json(res, 200, SESSIONS);

    if (req.url === "/api/v1/irrigation/simulation-profiles") {
      return json(res, 200, { mode: "software_only_simulation",
        approval_status: "provisional_unverified_not_for_production", verified: false,
        production_actuation_enabled: false,
        profiles: [{ profile_id: "mineral_soil_capacitive_calibrated", media: "mineral_soil",
          method: "capacitive_calibrated", unit: "%VWC", start: 30, target: 40, stop: 50,
          status: "provisional_unverified", verified: false, source: "research placeholder" }] });
    }
    if (req.url.startsWith("/api/v1/profiles/crops/tomato")) {
      return json(res, 200, { metadata: { id: "tomato" }, environments: {
        greenhouse: { allowed_media: ["mineral_soil"], measurements: { soil_moisture: {
          unit: "%VWC", min: 30, max: 45, methods: ["capacitive_calibrated"], note: "unit matters" } },
          environmental_requirements: { air: { vegetative: {}, fruiting: {} } } },
        open_field: { allowed_media: ["mineral_soil"], measurements: { soil_moisture: {
          unit: "%VWC", min: 30, max: 45, methods: ["capacitive_calibrated"], note: null } },
          environmental_requirements: { air: {} } }
      } });
    }
    if (req.url.startsWith("/api/v1/pump-simulation/accounting")) {
      return json(res, 200, { accounting: { today: "2026-12-17", delivered_today_ml: 0.0,
        reserved_today_ml: 0.0, uncertain_today_ml: 0.0, delivered_lifetime_ml: 148.0,
        current_cycle_status: null, cycle_note: "zero is a real zero" },
        simulated: true, physical_pump_command: false, actuation_enabled: false });
    }
    if (req.url.startsWith("/api/v1/pump-simulation/operations?") && req.method === "GET") {
      if (req.url.includes("/operations/")) {
        return json(res, 200, { operation: { operation_id: "sim-1", status: "command_created",
          version: 1, proposed_dose_ml: 150, delivered_ml: 0, simulated_pump_running: false },
          simulated: true, physical_pump_command: false });
      }
      if (listStatus !== 200) return json(res, listStatus, { detail: "not readable" });
      if (listMany) {
        return json(res, 200, { count: listMany, simulated: true, physical_pump_command: false,
          operations: Array.from({ length: listMany }, (_, index) => ({ operation_id: `sim-${index + 1}`,
            status: "confirmed", version: 1, created_at: "2026-12-17T09:00:00Z" })) });
      }
      return json(res, 200, { operations: [{ operation_id: "sim-1", status: "command_created",
        version: 1, proposed_dose_ml: 150, reserved_dose_ml: 150, delivered_ml: 0, ...(listed ? { payload: listed } : {}),
        created_at: "2026-12-17T09:00:00Z" }], count: 1,
        simulated: true, physical_pump_command: false });
    }
    if (req.url.startsWith("/api/v1/pump-simulation/operations/") && req.method === "GET") {
      return json(res, 200, { operation: { operation_id: "sim-1", status: "command_created",
        version: 1, proposed_dose_ml: 150, delivered_ml: 0, simulated_pump_running: false },
        simulated: true, physical_pump_command: false });
    }
    if (req.url === "/api/v1/pump-simulation/operations" && req.method === "POST") {
      if (pumpStatus !== 200) return json(res, pumpStatus, { detail: "the farm refused this cycle" });
      return json(res, 200, { status: "created", simulated: true, physical_pump_command: false,
        operation: { operation_id: "sim-1", status: "command_created", version: 1,
          proposed_dose_ml: 150, reserved_dose_ml: 150, estimated_run_s: 85.7,
          authorized_runtime_s: 85.7, nominal_flow_ml_per_min: 105,
          payload: { requested_by: "usr-1", requested_dose_ml: 150 }, delivered_ml: 0, simulated_pump_running: false } });
    }
    if (req.url.includes("/transitions") && req.method === "POST") {
      pumpSteps.push(JSON.parse(body || "{}"));
      const step = pumpSteps.at(-1);
      // As the farm does it: the answer to a step carries no list of events.
      if (step.event_type === "confirm" && req.url.includes("/pump-simulation/")) {
        return json(res, 200, { status: "confirmed", simulated: true, physical_pump_command: false,
          operation: { operation_id: "sim-1", status: "confirmed", version: 5, delivered_ml: step.evidence.delivered_ml } });
      }
      return json(res, 200, { status: "transition_recorded", simulated: true,
        physical_pump_command: false, operation: { operation_id: "sim-1",
          status: "acknowledged", version: 2, delivered_ml: 0 } });
    }
    if (req.url === "/api/v1/workflow/evaluate") {
      const sent = JSON.parse(body || "{}");
      if (sent.irrigation?.medium === "peat") {
        return json(res, 200, { status: "monitoring_partial_without_image",
          skipped_components: ["rule4_irrigation_insufficient_inputs"],
          rule4_independent: { evaluated: false, status: "insufficient_data",
            missing: ["medium"], reasons: ["Medium 'peat' is not declared for crop 'tomato'."],
            pump_command_sent: false, simulated: true } });
      }
      return json(res, 200, { status: "monitoring_partial_without_image", executed_components: [],
        skipped_components: [],
        rule4_independent: { evaluated: true, status: "needs_adjustment",
          reasons: ["Moisture 25.0% VWC is below start threshold 30.0%."],
          missing: [], pump_command_sent: false, simulated: true,
          state_source: "simulation_ledger",
          details: { decision: "irrigate_recommended",
            approval_status: "provisional_unverified_not_for_production",
            approval_note: "provisional research placeholders",
            simulation_threshold_profile_id: "mineral_soil_capacitive_calibrated" },
          effective_policy: { max_daily_ml: 400, max_cycle_ml: 300, max_run_s: 300,
            nominal_flow_ml_per_min: 105, tolerance_pct: 15 },
          simulation_projection: { daily_used_ml: 0, delivered_lifetime_ml: 148 },
          lifecycle_authorization: { endpoint: "/api/v1/pump-simulation/operations",
            recommended_dose_ml: 150, note: "not created by this response" } } });
    }
    if (req.url.startsWith("/api/v1/vent-simulation/state")) {
      return json(res, 200, { state: { state: "uninitialized", reported_state: "unknown",
        position_trusted: false, initialization_confirmed: false,
        active_ventilation_reasons: null, active_operations: req.url.includes("window=a")
          ? [{ operation_id: "vop-1", persisted_status: "acknowledged", status: "expired", version: 2,
               desired_state: "open", created_at: "2026-12-17T09:00:00Z", due_timeout: true }] : [] }, fault_assessment: { feedback_status: "unavailable",
        feedback_freshness: "not_established", communication_status: "unavailable", issues: [] },
        assessed_at: "2026-12-17T09:00:00Z", simulated: true, physical_vent_command: false });
    }
    if (req.url === "/api/v1/vent-simulation/evaluate") {
      const sent = JSON.parse(body || "{}");
      return json(res, 200, { status: "evaluated", scope: { farm: "farm-a", plot: "plot-1",
        window: sent.window }, assessed_at: "2026-12-17T09:00:00Z",
        decision: { status: "recommend_open", desired_state: "open", hold: false,
          rule3_status: "insufficient_data", rule3_missing: ["light", "co2"],
          rule3_reasons: ["temp is high (30.5; target 24-29 °C)"],
          rule3_factors: { temp: "high", rh: "ok" }, rule3_targets: { t: [24, 29], rh: [60, 80] },
          advisory_recommendation: { to: "open", reason: "climate demand exists", eligible: true },
          temperature_demand: true, humidity_demand: false, active_ventilation_reasons:
            ["temperature_cooling"], dwell_transition: { blocked_reason: null },
          control_enabled: false, measurement_safety: { indoor: { temp_ok: true }, outdoor: {} } },
        simulated: true, physical_vent_command: false, actuation_enabled: false });
    }
    if (req.url === "/api/v1/vent-simulation/initialize") {
      return json(res, 200, { status: "initialized", scope: { farm: "farm-a", plot: "plot-1",
        window: "a" }, state: { reported_state: "closed", state_version: 1,
        initialization_timestamp: "2026-12-17T09:01:00Z" } });
    }
    if (req.url === "/api/v1/vent-simulation/operations" && req.method === "POST") {
      return json(res, 200, { status: "created", operation: { operation_id: "vop-1",
        status: "awaiting_ack", version: 1, window: "a", desired_state: "open",
        previous_reported_state: "closed", events: [] } });
    }
    if (req.url.startsWith("/api/v1/vent-simulation/operations/vop-1?")
        || req.url === "/api/v1/vent-simulation/operations/vop-1") {
      return json(res, 200, { operation: { operation_id: "vop-1", status: "awaiting_ack",
        version: 1, window: "a", desired_state: "open", events: [] } });
    }
    if (req.url.includes("/api/v1/vent-simulation/operations/vop-1/transitions")) {
      pumpSteps.push(JSON.parse(body || "{}"));
      return json(res, 200, { status: "acknowledged", operation: { operation_id: "vop-1",
        status: "acknowledged", version: 2, window: "a", desired_state: "open",
        events: [{ event_type: "acknowledge", recorded_at: "2026-12-17T09:02:00Z" }] } });
    }
    return json(res, 404, { detail: `no such upstream route ${req.url}` });
  });
  upstreamOrigin = await listen(upstreamServer);
  const bff = createBff({ upstreamOrigin, distDir: dist, sessionTtlSeconds: 3600 });
  appServer = createServer((req, res) => { void bff.handle(req, res); });
  appOrigin = await listen(appServer);
});

after(async () => {
  await new Promise((resolve) => appServer.close(resolve));
  await new Promise((resolve) => upstreamServer.close(resolve));
});

let cookie;
beforeEach(async () => {
  pumpStatus = 200;
  pumpSteps.length = 0;
  calls.length = 0;
  const response = await fetch(`${appOrigin}/api/bff/session`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "x-notebook-request": "1", Origin: appOrigin },
    body: JSON.stringify({ username: "owner-control", password: PASSWORD })
  });
  cookie = (response.headers.get("set-cookie") ?? "").split(";")[0];
});

const post = (path, body) => fetch(`${appOrigin}${path}`, {
  method: "POST",
  headers: { cookie, "x-notebook-request": "1", Origin: appOrigin,
             "Content-Type": "application/json" },
  body: JSON.stringify(body)
});

const irrigationBody = (overrides = {}) => ({
  farm: "farm-a", plot: "plot-1", stage: "vegetative", medium: "mineral_soil",
  moistureMethod: "capacitive_calibrated", moisturePct: 25, doseMl: 150, tankLevelPct: 80,
  maxDailyMl: 400, maxCycleMl: 300, maxRunS: 300, flowMlPerMin: 105, ...overrides
});

describe("the irrigation record and Rule 4 (UX-CP05-C)", () => {
  it("shows the plot's own accounting and cycle history", async () => {
    const response = await fetch(
      `${appOrigin}/api/bff/irrigation/status?farm=farm-a&plot=plot-1`,
      { headers: { cookie, Origin: appOrigin } });
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.accounting.deliveredTodayMl, 0);
    assert.equal(body.accounting.deliveredLifetimeMl, 148);
    assert.equal(body.history[0].operationId, "sim-1");
    assert.equal(body.physicalPumpCommand, false);
    const listCall = calls.find((call) => call.url.includes("/pump-simulation/operations?"));
    assert.match(listCall.url, /farm=farm-a/);
    assert.match(listCall.url, /plot=plot-1/);
  });

  it("refuses a request that tries to name the crop or the shelter itself", async () => {
    for (const extra of [{ crop: "cucumber" }, { environment: "open_field" }]) {
      const response = await post("/api/bff/irrigation/advice",
        { ...irrigationBody(), ...extra });
      assert.equal(response.status, 400);
    }
    assert.equal(calls.some((call) => call.url === "/api/v1/workflow/evaluate"), false);
  });

  it("reads the crop and the shelter from the plot, never from the request", async () => {
    const response = await post("/api/bff/irrigation/advice", irrigationBody());
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.crop, "tomato");
    assert.equal(body.environment, "greenhouse");
    assert.equal(body.cropSource, "plot_crop_session");
    assert.equal(body.environmentSource, "plot_record");
    assert.equal(body.rule4.decision, "irrigate_recommended");
    assert.equal(body.rule4.recommendation.doseMl, 150);
    assert.equal(body.rule4.pumpCommandSent, false);
    const sent = calls.find((call) => call.url === "/api/v1/workflow/evaluate");
    const payload = JSON.parse(sent.body);
    assert.equal(payload.crop, "tomato");
    assert.equal(payload.environment, "greenhouse");
    assert.equal(payload.scenario, "monitor_existing_crop");
    assert.equal(payload.irrigation.simulation, true);
    assert.equal(payload.irrigation.simulation_confirmed, true);
    assert.equal(payload.irrigation.moisture.value, 25);
    assert.equal(payload.irrigation.moisture.unit, "%VWC");
  });

  it("carries the farm's refusal of an input it does not accept", async () => {
    const response = await post("/api/bff/irrigation/advice",
      irrigationBody({ medium: "peat" }));
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.rule4.evaluated, false);
    assert.deepEqual(body.rule4.missing, ["medium"]);
    assert.match(body.rule4.reasons.join(" "), /not declared for crop/);
  });

  it("refuses a request that names no concrete plot, before any upstream call", async () => {
    for (const payload of [
      irrigationBody({ plot: "" }),
      irrigationBody({ farm: "*", plot: "*" }),
      irrigationBody({ moisturePct: "25" }),
      irrigationBody({ doseMl: null })
    ]) {
      const response = await post("/api/bff/irrigation/advice", payload);
      assert.ok(response.status === 422, `expected 422 for ${JSON.stringify(payload)}`);
    }
    assert.equal(calls.some((call) => call.url === "/api/v1/workflow/evaluate"), false);
  });

  it("opens a simulated cycle with the double opt-in and records its steps", async () => {
    const created = await post("/api/bff/irrigation/simulation", irrigationBody());
    assert.equal(created.status, 200);
    const opened = await created.json();
    assert.equal(opened.operation.operationId, "sim-1");
    assert.equal(opened.physicalPumpCommand, false);
    const payload = JSON.parse(calls.find(
      (call) => call.method === "POST" && call.url === "/api/v1/pump-simulation/operations").body);
    assert.equal(payload.simulation, true);
    assert.equal(payload.simulation_confirmed, true);
    assert.match(payload.event_id, /^notebook-sim-/);
    assert.equal(payload.crop, "tomato");
    assert.equal(payload.environment, "greenhouse");

    const stepped = await post("/api/bff/irrigation/simulation/transition", {
      farm: "farm-a", plot: "plot-1", operationId: "sim-1", eventType: "acknowledge"
    });
    assert.equal(stepped.status, 200);
    assert.equal(pumpSteps.at(-1).event_type, "acknowledge");
    // The fence is the farm's current version, read at the moment of the step.
    assert.equal(pumpSteps.at(-1).expected_version, 1);
    assert.equal(pumpSteps.at(-1).simulation, true);
  });

  it("reads the farm's own run limit and says whose operation it is (UX-R1.1)", async () => {
    const opened = await (await post("/api/bff/irrigation/simulation", irrigationBody())).json();
    assert.equal(opened.operation.authorizedRunS, 85.7);
    assert.equal(opened.operation.flowMlPerMin, 105);
    assert.equal(opened.operation.mine, true);
    const sent = JSON.parse(calls.find((call) => call.method === "POST"
      && call.url === "/api/v1/pump-simulation/operations").body);
    assert.equal(sent.payload.requested_by, "usr-1");
    assert.equal(sent.payload.requested_dose_ml, 150);
    assert.equal(opened.operation.requestedMl, 150);
    assert.equal(JSON.stringify(opened).includes("usr-1"), false);
  });

  it("hands the page's own request id to the farm and back, and refuses any other text there (UX-R8)", async () => {
    const attempt = "0123456789abcdef0123456789abcdef";
    assert.equal((await post("/api/bff/irrigation/simulation", irrigationBody({ attempt }))).status, 200);
    const sent = JSON.parse(calls.find((call) => call.method === "POST" && call.url === "/api/v1/pump-simulation/operations").body);
    assert.equal(sent.payload.attempt, attempt);
    assert.equal(sent.event_id.includes(attempt), false); // it names the request, it does not make it repeatable
    listed = { requested_by: "usr-1", attempt };
    try {
      const { lastOperation, history } = await (await fetch(`${appOrigin}/api/bff/irrigation/status?farm=farm-a&plot=plot-1`, { headers: { cookie } })).json();
      assert.equal(lastOperation.attempt, attempt); assert.equal(history[0].attempt, attempt);
    } finally { listed = null; }
    calls.length = 0;
    for (const wrong of ["x", 7, "../me", attempt.toUpperCase(), `${attempt}0`]) assert.equal((await post("/api/bff/irrigation/simulation", irrigationBody({ attempt: wrong }))).status, 422);
    assert.equal(calls.length, 0);
  });

  it("tells a farm that refused the connection from one whose answer was lost (UX-R8)", async () => {
    const cut = createServer((req, res) => {
      if (req.url === "/api/v1/g01/sessions") return json(res, 200, { session_token: TOKEN });
      if (req.url === "/api/v1/g01/me") return json(res, 200, { user_id: "usr-1", memberships: [{ farm: "farm-a", plot: "plot-1", role: "OWNER" }] });
      return req.socket.destroy(); // the request arrived, and no answer comes
    });
    const alive = await listen(cut);
    const bff = createBff({ upstreamOrigin: alive, distDir: dist, sessionTtlSeconds: 3600 });
    const web = createServer((req, res) => { void bff.handle(req, res); }), at = await listen(web);
    try {
      const head = { "Content-Type": "application/json", "x-notebook-request": "1", Origin: at };
      const jar = ((await fetch(`${at}/api/bff/session`, { method: "POST", headers: head, body: JSON.stringify({ username: "a", password: "b" }) })).headers.get("set-cookie") ?? "").split(";")[0];
      const ask = async () => { const r = await fetch(`${at}/api/bff/irrigation/simulation`, { method: "POST", headers: { ...head, cookie: jar }, body: JSON.stringify(irrigationBody()) }); return { status: r.status, body: await r.json() }; };
      const lost = await ask(); assert.equal(lost.status, 502); assert.equal(lost.body.code, undefined);
      cut.closeAllConnections(); await new Promise((done) => cut.close(done));
      const refused = await ask(); assert.equal(refused.status, 502); assert.equal(refused.body.code, "FARM_REFUSED_CONNECTION");
    } finally { await new Promise((done) => web.close(done)); }
  });

  it("does not turn an unreadable list into an empty one (UX-R1.1)", async () => {
    listStatus = 503;
    try {
      const body = await (await fetch(`${appOrigin}/api/bff/irrigation/status?farm=farm-a&plot=plot-1`, { headers: { cookie } })).json();
      assert.equal(body.operationsRead, false);
      assert.equal(body.operationCount, null);
      assert.equal(body.accounting.deliveredLifetimeMl, 148);
    } finally { listStatus = 200; }
  });

  it("passes on six waterings, or as many as a report asks for, and always says how many there are (UX-R6)", async () => {
    listMany = 9;
    const read = (extra) => fetch(`${appOrigin}/api/bff/irrigation/status?farm=farm-a&plot=plot-1${extra}`, { headers: { cookie } });
    try {
      const usual = await (await read("")).json();
      assert.deepEqual(usual.history.map((row) => row.operationId), ["sim-9", "sim-8", "sim-7", "sim-6", "sim-5", "sim-4"]);
      const more = await (await read("&rows=200")).json();
      assert.equal(more.history.length, 9);
      assert.equal(more.operationCount, 9);
      for (const wrong of ["0", "201", "1.5", "all", ""]) assert.equal((await read(`&rows=${wrong}`)).status, 400);
    } finally { listMany = 0; }
  });

  it("labels an amount a person typed as unverified, and only the practice bench as a fixture (UX-R1.1)", async () => {
    const confirm = (farm, plot) => post("/api/bff/irrigation/simulation/transition",
      { farm, plot, operationId: "sim-1", eventType: "confirm", deliveredMl: 140 });
    const basis = async (farm, plot) => (await (await confirm(farm, plot)).json()).operation.deliveryBasis;
    assert.equal(await basis("synthetic-lab", "bench-1"), "practice_estimate");
    assert.equal(await basis("farm-a", "plot-1"), "typed");
    assert.equal(pumpSteps.at(-1).evidence.calibration_provenance, "unverified");
    assert.equal("synthetic" in pumpSteps.at(-1).evidence, false);
    await confirm("synthetic-lab", "bench-1");
    assert.equal(pumpSteps.at(-1).evidence.calibration_provenance, "synthetic_fixture");
    assert.equal(pumpSteps.at(-1).evidence.synthetic, true);
    await post("/api/bff/irrigation/simulation/transition",
      { farm: "farm-a", plot: "plot-1", operationId: "sim-1", eventType: "cancel" });
    assert.match(pumpSteps.at(-1).evidence.reason, /cancelled/);
  });

  it("refuses a step the screen does not offer, and a delivery with no amount", async () => {
    const bad = await post("/api/bff/irrigation/simulation/transition", {
      farm: "farm-a", plot: "plot-1", operationId: "sim-1", eventType: "actuate_pump"
    });
    assert.equal(bad.status, 422);
    const missing = await post("/api/bff/irrigation/simulation/transition", {
      farm: "farm-a", plot: "plot-1", operationId: "sim-1", eventType: "confirm"
    });
    assert.equal(missing.status, 422);
    assert.equal(pumpSteps.length, 0);
  });

  it("passes the farm's refusal of a cycle through unchanged", async () => {
    pumpStatus = 409;
    const response = await post("/api/bff/irrigation/simulation", irrigationBody());
    assert.equal(response.status, 409);
    assert.match((await response.json()).detail, /refused this cycle/);
  });
});

describe("the two windows (UX-CP05-C)", () => {
  it("reads one window at a time and reports the domain's words", async () => {
    const response = await fetch(
      `${appOrigin}/api/bff/ventilation/status?farm=farm-a&plot=plot-1&window=b`,
      { headers: { cookie, Origin: appOrigin } });
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.window, "b");
    assert.equal(body.state.state, "uninitialized");
    assert.equal(body.fault.feedbackStatus, "unavailable");
    assert.match(calls.at(-1).url, /window=b/);
    assert.equal(body.activeOperation, null);
  });

  it("hands back the movement a window still holds open, in the state the farm reads now", async () => {
    const read = (query) => fetch(`${appOrigin}/api/bff/ventilation/status?farm=farm-a&plot=plot-1${query}`,
      { headers: { cookie, Origin: appOrigin } }).then((response) => response.json());
    const { activeOperation } = await read("&window=a");
    assert.equal(activeOperation.operationId, "vop-1");
    assert.equal(activeOperation.window, "a");
    assert.equal(activeOperation.status, "expired");
    // A read of the whole plot never says which window a movement belongs to, so it offers none.
    assert.equal((await read("")).activeOperation, null);
  });

  it("refuses a window that is neither a nor b", async () => {
    for (const path of ["/api/bff/ventilation/status?farm=farm-a&plot=plot-1&window=c",
                        "/api/bff/ventilation/status?farm=farm-a&plot=plot-1&window=*"]) {
      const response = await fetch(`${appOrigin}${path}`, { headers: { cookie, Origin: appOrigin } });
      assert.equal(response.status, 400);
    }
  });

  it("evaluates Rule 3 with synthetic evidence it stamped itself", async () => {
    const response = await post("/api/bff/ventilation/evaluate", {
      farm: "farm-a", plot: "plot-1", window: "a", airT: 30.5, airRh: 70,
      outsideT: 25, outsideRh: 55, hazard: "clear"
    });
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.window, "a");
    assert.equal(body.decision.rule3.status, "insufficient_data");
    assert.deepEqual(body.decision.rule3.missing, ["light", "co2"]);
    assert.equal(body.decision.advisory.to, "open");
    assert.equal(body.physicalVentCommand, false);
    const sent = JSON.parse(calls.find((call) => call.url === "/api/v1/vent-simulation/evaluate").body);
    assert.equal(sent.window, "a");
    // CP05 closeout: the ventilation controller accepts exactly four provenance labels
    // (`services/vent_controller.py`), and `notebook_simulation` is not one of them — every
    // decision came back "blocked" while the page read like calm weather. The notebook's typed
    // numbers are a declared simulation fixture, and say so.
    assert.equal(sent.air_t.source, "synthetic_fixture");
    assert.equal(sent.air_t.unit, "°C");
    assert.equal(sent.weather_safety.provenance, "synthetic_fixture");
    assert.deepEqual(sent.weather_safety.scope, { farm: "farm-a", plot: "plot-1" });
  });

  it("refuses ventilation on a plot whose record says open field", async () => {
    const response = await post("/api/bff/ventilation/evaluate", {
      farm: "farm-a", plot: "plot-2", window: "a", airT: 30, airRh: 60,
      outsideT: 28, outsideRh: 50, hazard: "clear"
    });
    assert.equal(response.status, 422);
    assert.match((await response.json()).detail, /open field/);
  });

  it("establishes a simulated position and refuses a meaningless one", async () => {
    const ok = await post("/api/bff/ventilation/initialize", {
      farm: "farm-a", plot: "plot-1", window: "a", state: "closed" });
    assert.equal(ok.status, 200);
    assert.equal((await ok.json()).reportedState, "closed");
    const bad = await post("/api/bff/ventilation/initialize", {
      farm: "farm-a", plot: "plot-1", window: "a", state: "ajar" });
    assert.equal(bad.status, 422);
  });

  it("opens a movement for one window and confirms only a position the operator declares", async () => {
    const opened = await post("/api/bff/ventilation/simulation", {
      farm: "farm-a", plot: "plot-1", window: "a", airT: 30.5, airRh: 70,
      outsideT: 25, outsideRh: 55, hazard: "clear"
    });
    assert.equal(opened.status, 200, await opened.clone().text());
    const body = await opened.json();
    assert.equal(body.operation.desiredState, "open");
    const payload = JSON.parse(calls.find(
      (call) => call.method === "POST" && call.url === "/api/v1/vent-simulation/operations").body);
    assert.equal(payload.window, "a");
    assert.equal(payload.simulation, true);
    assert.equal(payload.simulation_confirmed, true);

    const ack = await post("/api/bff/ventilation/simulation/transition", {
      farm: "farm-a", plot: "plot-1", window: "a", operationId: "vop-1",
      eventType: "acknowledge"
    });
    assert.equal(ack.status, 200);
    assert.equal(pumpSteps.at(-1).expected_version, 1);

    const noPosition = await post("/api/bff/ventilation/simulation/transition", {
      farm: "farm-a", plot: "plot-1", window: "a", operationId: "vop-1", eventType: "confirm"
    });
    assert.equal(noPosition.status, 422);

    const confirmed = await post("/api/bff/ventilation/simulation/transition", {
      farm: "farm-a", plot: "plot-1", window: "a", operationId: "vop-1",
      eventType: "confirm", reportedState: "open"
    });
    assert.equal(confirmed.status, 200);
    assert.equal(pumpSteps.at(-1).reported_state, "open");
    assert.equal(pumpSteps.at(-1).provenance, "synthetic_fixture");
  });
});
