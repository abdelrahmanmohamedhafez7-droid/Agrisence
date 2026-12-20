/**
 * UX-CP05-D — what a journey's answer carries to the screen.
 *
 * The upstream below answers as `POST /api/v1/workflow/evaluate` does, with the blocks a real
 * run produces. Each control asserts one thing: that the bridge copies the farm's own words and
 * numbers into the answer, and that where the farm said nothing, the answer says nothing too.
 */
import { after, before, describe, it } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { mkdtempSync, writeFileSync, mkdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createBff } from "../bff.mjs";

const PASSWORD = "pw-journey-owner-2026";
const TOKEN = "upstream-token-journey-bbbbbbbbbb";

let upstreamServer;
let upstreamOrigin;
let appServer;
let appOrigin;
let dist;
let calls = [];
let answerBody = {};

async function listen(server) {
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  return `http://127.0.0.1:${server.address().port}`;
}

function json(res, status, body) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify(body));
}

const FARMS = { count: 1, farms: [{ farm: "farm-a", described: true, plots: [
  { plot: "plot-1", environment: "greenhouse", characteristics: {} }] }] };

const MONITORING = {
  workflow_version: "unified_v1",
  status: "monitoring_partial_without_image",
  environment: "greenhouse",
  scenario: "monitor_existing_crop",
  crop: "tomato",
  scope: { farm: "farm-a", plot: "plot-1" },
  declared_execution_plan: ["rule3", "rule4"],
  executed_components: ["rule4_irrigation"],
  skipped_components: ["disease_model", "rule5_disease"],
  safety: { actuator_execution_performed: false, pump_command_sent: false,
            automatic_treatment: false, hardware_connected: false },
  disease_monitoring: { status: "awaiting_leaf_image" },
  soil_monitoring: { status: "awaiting_7in1_soil_sensor_data" },
  environment_monitoring: { status: "climate_cycle_not_requested",
    instructions: "Submit 6 valid five-minute readings using the readings route." },
  supplementary_observations: { status: "received_not_used_for_monitoring_decisions",
    reason: "Submit six 5-minute readings for the greenhouse climate model.",
    structural_context: "Outdoor weather and greenhouse-capability context are advisory only." },
  weather_advisory: { status: "missing", reason: "no weather supplied" },
  rule4_independent: {
    evaluated: true,
    status: "needs_adjustment",
    reasons: ["Moisture 25.0% VWC is below start threshold 30.0%."],
    missing: [],
    independent_of_climate_model: true,
    pump_command_sent: false,
    details: {
      decision: "irrigate_recommended",
      status: "needs_adjustment",
      missing: [],
      reasons: ["Moisture 25.0% VWC is below start threshold 30.0%."],
      simulated: true,
      dose_ml: 150, estimated_run_s: 85.7, wait_s: 300, moisture_vwc_pct: 25,
      thresholds_pct_vwc: { start: 30, target: 40, stop: 50 },
      threshold_status: "provisional_simulation",
      simulation_threshold_profile_id: "mineral_soil_capacitive_calibrated",
      simulation: "software_only_simulation",
      simulation_note: "Software-only simulation mode; decisions are advisory and simulated.",
      simulation_source: "Research placeholder; NOT agronomist-verified.",
      approval_status: "provisional_unverified_not_for_production",
      approval_note: "Provisional simulation thresholds are research placeholders.",
      pump_on: false, automatic_actuation: false,
      requires_external_safety_interlocks: true,
      stage_validation: "profile_validated", water_source_status: "available"
    }
  },
  ventilation: {
    device: "ventilation", mode: "recommendation_only", status: "evaluated",
    decision: { status: "advisory", rule3_status: "insufficient_data",
      missing: ["light", "co2"], reasons: ["Light and CO2 are absent."],
      advisory_recommendation: { state: "hold", reasons: ["Insufficient evidence."] } },
    windows: { a: { state: "closed" }, b: { state: "open" } },
    executed: false, simulation_only: true, physical_vent_command: false,
    actuation_enabled: false
  }
};

const PREPLANTING = {
  workflow_version: "unified_v1",
  status: "insufficient_data",
  environment: "open_field",
  scenario: "plant_selected_crop",
  crop: "tomato",
  scope: { farm: "farm-a", plot: "plot-1" },
  declared_execution_plan: ["rule1"],
  executed_components: ["rule1_team_soil_analysis", "rule2_team_crop_suitability"],
  skipped_components: ["rule3_control", "rule4_irrigation"],
  safety: { actuator_execution_performed: false, pump_command_sent: false,
            automatic_treatment: false, hardware_connected: false },
  pre_planting: {
    results: {
      rule1: { rule: "rule1_soil_analysis", status: "insufficient_data", completeness: "partial",
               missing: ["soil_moisture", "ec", "ph"] },
      rule2: { rule: "rule2_crop_suitability", status: "insufficient_data",
               limitations: ["Ranking is advisory; it is never a planting permit."] }
    },
    context: {
      completeness: { required_missing: ["ph", "ec"], optional_missing: ["nitrogen"],
                      completeness: "partial" },
      observation_policy: "Only observations with explicit crop profile requirements are scored."
    }
  },
  recommendation_limit: "Weather screening is qualitative and not a certified suitability score.",
  recommendation_contract: { note: "Full multi-day weather suitability is NOT evaluated.",
                             recommendation_basis: "Rule 2 advisory ranking." },
  ventilation: { device: "ventilation", status: "not_requested",
                 reason: "Ventilation is not evaluated during pre-planting.",
                 executed: false, simulation_only: true, physical_vent_command: false },
  actual_crop_recommendations: [
    { crop_id: "tomato", display_name: "Tomato", rank: 1, final_index: 20.0,
      status: "partial_assessment",
      key_reasons: ["1/5 applicable criteria evaluated; 4 criterion/criteria missing."] },
    { crop_id: "cucumber", display_name: "Cucumber", rank: 2, final_index: 18.5,
      status: "partial_assessment", key_reasons: [] }
  ]
};

async function call(path, body) {
  const response = await fetch(`${appOrigin}${path}`, {
    method: "POST",
    headers: { cookie, "x-notebook-request": "1", Origin: appOrigin,
               "Content-Type": "application/json" },
    body: JSON.stringify(body ?? {})
  });
  const text = await response.text();
  return { status: response.status, body: text ? JSON.parse(text) : null, text };
}

let cookie = "";

before(async () => {
  dist = mkdtempSync(join(tmpdir(), "notebook-journey-dist-"));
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
      if (parsed.username === "owner-journey" && parsed.password === PASSWORD) {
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
        { farm: "farm-a", plot: "plot-1", role: "OWNER", permissions: ["workflow:evaluate"] }] });
    }
    if (req.url === "/api/v1/g01/farms") return json(res, 200, FARMS);
    if (req.url === "/api/v1/captures" && req.method === "POST") {
      return json(res, 200, { capture_id: "cap-1", receipt_id: "rcpt-1",
        capture_identity: "sha256:abc", job_id: "job-1", request_id: "cam-1",
        inference_state: "PENDING", idempotent: true,
        image: { bytes_sha256: "abc", byte_length: 4, width: 1, height: 1 } });
    }
    if (req.url === "/api/v1/workflow/evaluate") return json(res, 200, answerBody);
    return json(res, 404, { detail: "not found" });
  });
  upstreamOrigin = await listen(upstreamServer);

  const bff = createBff({ upstreamOrigin, distDir: dist, sessionSecret: "x".repeat(48),
                          logger: () => {} });
  appServer = createServer((req, res) => { void bff.handle(req, res); });
  appOrigin = await listen(appServer);

  const login = await fetch(`${appOrigin}/api/bff/session`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "x-notebook-request": "1", Origin: appOrigin },
    body: JSON.stringify({ username: "owner-journey", password: PASSWORD })
  });
  assert.equal(login.status, 200, await login.clone().text());
  cookie = (login.headers.get("set-cookie") ?? "").split(";")[0];
  assert.ok(cookie.includes("="));
});

after(async () => {
  await new Promise((resolve) => appServer.close(resolve));
  await new Promise((resolve) => upstreamServer.close(resolve));
});

describe("a monitoring journey's answer (UX-CP05-D)", () => {
  it("carries every rule the farm ran, with its own status and reasons", async () => {
    answerBody = MONITORING;
    const result = await call("/api/bff/journeys", {
      environment: "greenhouse", scenario: "monitor_existing_crop", crop: "tomato",
      stage: "vegetative", farm: "farm-a", plot: "plot-1"
    });
    assert.equal(result.status, 200, result.text);
    const rules = result.body.rules;
    const rule4 = rules.find((rule) => rule.rule === "rule4_irrigation");
    assert.equal(rule4.status, "irrigate_recommended");
    assert.deepEqual(rule4.reasons, ["Moisture 25.0% VWC is below start threshold 30.0%."]);
    assert.equal(rule4.evaluated, true);
    const rule3 = rules.find((rule) => rule.rule === "rule3_ventilation");
    assert.equal(rule3.status, "insufficient_data");
    assert.deepEqual(rule3.missing, ["light", "co2"]);
    assert.deepEqual(result.body.rulePlan, ["rule3", "rule4"]);
  });

  it("reports the irrigation lane as an evaluation that commanded nothing", async () => {
    answerBody = MONITORING;
    const result = await call("/api/bff/journeys", {
      environment: "greenhouse", scenario: "monitor_existing_crop", crop: "tomato",
      farm: "farm-a", plot: "plot-1"
    });
    const irrigation = result.body.irrigation;
    assert.equal(irrigation.decision, "irrigate_recommended");
    assert.equal(irrigation.doseMl, 150);
    assert.equal(irrigation.runS, 85.7);
    assert.deepEqual(irrigation.thresholds, { start: 30, target: 40, stop: 50 });
    assert.equal(irrigation.moisturePct, 25);
    assert.equal(irrigation.profile.id, "mineral_soil_capacitive_calibrated");
    assert.equal(irrigation.pumpCommandSent, false);
    // What the simulation would do and what it was actually allowed to do stay separate.
    assert.equal(irrigation.pumpOn, false);
    assert.equal(irrigation.automaticActuation, false);
    assert.equal(irrigation.requiresInterlocks, true);
    assert.equal(irrigation.independentOfClimateModel, true);
    assert.equal(irrigation.thresholdStatus, "provisional_simulation");
    assert.equal(irrigation.stageValidation, "profile_validated");
    assert.equal(irrigation.approval.status, "provisional_unverified_not_for_production");
  });

  it("keeps the two windows apart and never claims a physical command", async () => {
    answerBody = MONITORING;
    const result = await call("/api/bff/journeys", {
      environment: "greenhouse", scenario: "monitor_existing_crop", crop: "tomato",
      farm: "farm-a", plot: "plot-1"
    });
    const ventilation = result.body.ventilation;
    assert.equal(ventilation.rule3Status, "insufficient_data");
    assert.deepEqual(ventilation.windows, ["a", "b"]);
    assert.equal(ventilation.physicalVentCommand, false);
    assert.equal(ventilation.actuationEnabled, false);
    assert.equal(ventilation.executed, false);
    assert.equal(ventilation.advisory.state, "hold");
  });

  it("names the model lanes and what stopped each of them", async () => {
    answerBody = MONITORING;
    const result = await call("/api/bff/journeys", {
      environment: "greenhouse", scenario: "monitor_existing_crop", crop: "tomato",
      farm: "farm-a", plot: "plot-1"
    });
    const sources = result.body.models.map((model) => model.source);
    assert.deepEqual(sources, ["disease_model", "soil_sensor", "climate_model",
                               "supplementary_observations"]);
    const climate = result.body.models.find((model) => model.source === "climate_model");
    assert.equal(climate.status, "climate_cycle_not_requested");
    assert.match(climate.note, /six-minute|five-minute/i);
    const blocked = result.body.missing.blocked.map((entry) => entry.source);
    assert.deepEqual(blocked, ["disease_model", "soil_sensor", "climate_model"]);
  });

  it("quotes the farm's own limits about its science", async () => {
    answerBody = MONITORING;
    const result = await call("/api/bff/journeys", {
      environment: "greenhouse", scenario: "monitor_existing_crop", crop: "tomato",
      farm: "farm-a", plot: "plot-1"
    });
    const texts = result.body.limits.map((limit) => limit.text);
    assert.ok(texts.includes("no weather supplied"));
    assert.ok(texts.includes("Submit six 5-minute readings for the greenhouse climate model."));
    const safety = result.body.safety;
    assert.equal(safety.actuatorExecutionPerformed, false);
    assert.equal(safety.pumpCommandSent, false);
  });
});

describe("a pre-planting journey's answer (UX-CP05-D)", () => {
  it("reports Rule 1 and Rule 2 separately, with what each is missing", async () => {
    answerBody = PREPLANTING;
    const result = await call("/api/bff/journeys", {
      environment: "open_field", scenario: "plant_selected_crop", crop: "tomato",
      stage: "vegetative", farm: "farm-a", plot: "plot-1", soil: { ph: 6.5 }
    });
    assert.equal(result.status, 200, result.text);
    const rules = result.body.rules;
    assert.deepEqual(rules.map((rule) => rule.rule).slice(0, 2),
                     ["rule1_soil_analysis", "rule2_crop_suitability"]);
    assert.equal(rules[0].status, "insufficient_data");
    assert.deepEqual(rules[0].missing, ["soil_moisture", "ec", "ph"]);
    assert.deepEqual(rules[1].reasons, ["Ranking is advisory; it is never a planting permit."]);
    assert.deepEqual(result.body.missing.groups, [
      { source: "soil_reading", required: ["ph", "ec"], optional: ["nitrogen"] }
    ]);
  });

  it("carries the recommendation the farm made, and the caveat it attaches to it", async () => {
    answerBody = PREPLANTING;
    const result = await call("/api/bff/journeys", {
      environment: "open_field", scenario: "plant_selected_crop", crop: "tomato",
      farm: "farm-a", plot: "plot-1"
    });
    assert.deepEqual(result.body.recommendations.map((entry) => entry.crop),
                     ["tomato", "cucumber"]);
    const first = result.body.recommendations[0];
    assert.equal(first.name, "Tomato");
    assert.equal(first.rank, 1);
    // The farm reports an advisory index, not a probability: the number travels as `score`
    // only because it is the number, and the screen calls it an index.
    assert.equal(first.score, 20);
    assert.equal(first.status, "partial_assessment");
    assert.equal(first.reasons.length, 1);
    const texts = result.body.limits.map((limit) => limit.text);
    assert.ok(texts.some((text) => /not a certified suitability score/.test(text)));
    assert.ok(texts.some((text) => /NOT evaluated/.test(text)));
    assert.ok(texts.some((text) => /explicit crop profile requirements/.test(text)));
  });

  it("says nothing where the farm said nothing", async () => {
    answerBody = { status: "insufficient_data", environment: "open_field",
                   scenario: "recommend_crop", skipped_components: ["rule3_control"] };
    const result = await call("/api/bff/journeys", {
      environment: "open_field", scenario: "recommend_crop", farm: "farm-a", plot: "plot-1"
    });
    assert.equal(result.status, 200, result.text);
    assert.deepEqual(result.body.rules, []);
    assert.deepEqual(result.body.models, []);
    assert.deepEqual(result.body.limits, []);
    assert.deepEqual(result.body.missing.groups, []);
    assert.deepEqual(result.body.missing.blocked, []);
    assert.equal(result.body.irrigation, null);
    assert.equal(result.body.ventilation, null);
    assert.equal(result.body.safety, null);
  });

  it("forwards an upload unchanged, and reports the farm's own replay flag", async () => {
    answerBody = {};
    const form = new FormData();
    form.append("request_id", "cam-1");
    form.append("media_type", "image/jpeg");
    form.append("file", new Blob([new Uint8Array([1, 2, 3, 4])], { type: "image/jpeg" }),
                "leaf.jpg");
    const response = await fetch(`${appOrigin}/api/bff/captures`, {
      method: "POST",
      headers: { cookie, "x-notebook-request": "1", Origin: appOrigin },
      body: form
    });
    assert.equal(response.status, 200, await response.clone().text());
    const body = await response.json();
    // The bridge adds no request id of its own: the receipt is the farm's.
    assert.equal(body.captureId, "cap-1");
    assert.equal(body.receiptId, "rcpt-1");
    assert.equal(body.idempotent, true);
    const forwarded = calls.filter((call) => call.url === "/api/v1/captures").at(-1);
    assert.ok(forwarded, "the upload must cross the boundary");
    assert.equal(forwarded.method, "POST");
    assert.match(forwarded.body, /cam-1/);
    assert.match(forwarded.body, /leaf\.jpg/);
  });

  it("does not hand the browser the upstream body, or the endpoints inside it", async () => {
    answerBody = MONITORING;
    const result = await call("/api/bff/journeys", {
      environment: "greenhouse", scenario: "monitor_existing_crop", crop: "tomato",
      farm: "farm-a", plot: "plot-1"
    });
    for (const key of ["pre_planting", "environment_monitoring", "rule4_independent",
                       "declared_execution_plan", "workflow_version"]) {
      assert.equal(key in result.body, false, `${key} must not reach the browser`);
    }
    assert.equal(/\/api\/v1\//.test(result.text), false);
  });
});
