/**
 * UX-R4: what the crop guide needs from the farm's answer, projected and typed.
 *
 * The bodies are shortened copies of real answers of `POST /api/v1/workflow/evaluate` and
 * `GET /api/v1/profiles/crops`. Nothing here is computed by the bridge: a value the farm did not
 * give stays null, and a crop the bridge could not read is "unknown", never "unsupported".
 */
import { after, before, describe, it } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { mkdtempSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { createBff } from "../bff.mjs";

const criterion = (over = {}) => ({ status: "suitable_per_available", unit: "pH", value: 6.3, target: [5.5, 6.5],
  method: "soil_water_1:2", critical: false, ...over });
const REASONS = ["ph outside target: above (8.6 pH, target [5.5, 6.5])", "ec outside target: above (9.0 mS/cm, target 2.5)",
  "soil_moisture outside target: below (10.0 %VWC, target [30, 45])", "soil_temperature outside target: above (45.0 °C, target [18, 26])",
  "Critical stress constraint violated: ph, ec, soil_moisture, soil_temperature; final index capped at 50"];
const PLANT = {
  workflow_version: "unified_v1", status: "partial_assessment", environment: "greenhouse", scenario: "plant_selected_crop",
  pre_planting: { api_version: "1.0", context: {}, results: { rule1: { rule: "rule1_soil_analysis", status: "partial_assessment", missing: [] },
    rule2: { rule: "rule2_crop_suitability", status: "partial_assessment", limitations: [],
      ranked_crops: [{ crop_id: "tomato", profile_data_status: "research_supported_unverified", status: "critical_stress_advisory",
        coverage: { applicable: 8, evaluated: 5, missing: ["air_humidity"], excluded: [] },
        criteria: { ph: criterion({ status: "needs_adjustment", value: 8.6, direction: "above", critical: true }),
          ec: criterion({ unit: "mS/cm", value: 0, target: 2.5 }),
          air_humidity: { status: "insufficient_data", reason: "stage_period_requirement_missing", criterion_score: null } } }],
      excluded: [{ crop_id: "garlic", display_name: "Garlic", status: "unsupported_environment", excluded_reason: "unsupported_environment" },
        { crop_id: "pepper", display_name: "Pepper", status: "unsupported_growing_medium", excluded_reason: "growing_medium_not_applicable" }] } } },
  actual_crop_recommendations: [{ crop_id: "tomato", display_name: "Tomato", rank: 1, final_index: 0, status: "critical_stress_advisory", key_reasons: REASONS }],
  nutrition_assessment: { status: "assessment_unavailable_ineligible", supplied: ["nitrogen"], eligible: [], missing: ["phosphorus", "potassium"],
    ineligible: [{ nutrient: "nitrogen", eligibility: "device_reported_unverified", errors: ["bare reading"] }],
    research_gap: { research_gap: true, reason: "No nutrient reading passes the documented eligibility gate." },
    limitations: ["This nutrition assessment is NOT a fertilizer recommendation."] },
  soil_texture: { status: "recognized", recognized_class: "clay_loam", declared_label: { original: "clay loam", normalized: "clay_loam", recognized: true },
    classification: null, advisory: { water_retention: "high", drainage: "slow" }, separation: "applicable", notes: ["a note"] }
};
const MONITOR = {
  workflow_version: "unified_v1", status: "monitoring_partial_without_image", environment: "open_field", scenario: "monitor_existing_crop",
  executed_components: ["rule1_team_soil_analysis"], skipped_components: ["disease_model_no_image"],
  soil_monitoring: { rule: "rule1_soil_analysis", status: "partial_assessment", missing: ["potassium"], invalid: { ph: "outside supported sensor range 3.0..9.0" } },
  weather_advisory: { status: "fresh", read: 24.5, unit: "°C", source: "request_payload" },
  environment_monitoring: { status: "weather_context_only_not_scored" }
};
const PROFILES = {
  tomato: { supported_environments: ["open_field", "greenhouse"], environments: { open_field: {}, greenhouse: { environmental_requirements: { air: { vegetative: {}, fruiting: {} } } } } },
  pepper: { supported_environments: ["open_field", "greenhouse"], environments: { open_field: {}, greenhouse: { environmental_requirements: { air: { vegetative: {} } } } } },
  guava: { supported_environments: ["open_field"], environments: { open_field: {} } }
};

let upstreamServer, appServer, origin, cookie, answer = PLANT, calls = [], sent = null;
const listen = async (server) => { await new Promise((done) => server.listen(0, "127.0.0.1", done)); return `http://127.0.0.1:${server.address().port}`; };

before(async () => {
  const dist = mkdtempSync(join(tmpdir(), "notebook-guide-dist-"));
  writeFileSync(join(dist, "index.html"), "<!doctype html><title>notebook</title>"); mkdirSync(join(dist, "assets"));
  upstreamServer = createServer(async (req, res) => {
    let body = ""; for await (const chunk of req) body += chunk;
    const json = (status, body) => { res.writeHead(status, { "Content-Type": "application/json" }); res.end(JSON.stringify(body)); };
    calls.push(`${req.method} ${req.url}`);
    if (req.url === "/api/v1/g01/sessions") return json(200, { session_token: "tok-guide", token_type: "bearer" });
    if (req.url === "/api/v1/g01/me") return json(200, { user_id: "usr-1", session_id: "s", roles: ["OWNER"], memberships: [{ farm: "farm-a", plot: null, role: "OWNER" }] });
    if (req.url === "/api/v1/g01/me/capabilities") return json(200, { user_id: "usr-1", roles: ["OWNER"], scopes: [] });
    if (req.url === "/api/v1/workflow/evaluate") { sent = JSON.parse(body); return json(200, answer); }
    if (req.url === "/api/v1/profiles/crops") return json(200, { crops: [...Object.keys(PROFILES), "onion", "wheat"].map((id) => ({ id, display_name: id, enabled: id !== "wheat" })) });
    if (req.url === "/api/v1/models") return json(200, { active: { cucumber: "v1", tomato: "v1" }, models: { tomato: { v1: { path: "/secret" } }, cucumber: {} } });
    const crop = /^\/api\/v1\/profiles\/crops\/(\w+)$/.exec(req.url)?.[1];
    if (crop && PROFILES[crop]) return json(200, PROFILES[crop]);
    return json(crop ? 500 : 404, { detail: "no" });
  });
  const upstreamOrigin = await listen(upstreamServer);
  const bff = createBff({ upstreamOrigin, distDir: dist, sessionSecret: "x".repeat(48), logger: () => {} });
  appServer = createServer((req, res) => { void bff.handle(req, res); });
  origin = await listen(appServer);
  const login = await fetch(`${origin}/api/bff/session`, { method: "POST", body: JSON.stringify({ username: "o", password: "p-guide-2026" }),
    headers: { "Content-Type": "application/json", "x-notebook-request": "1", Origin: origin } });
  cookie = (login.headers.get("set-cookie") ?? "").split(";")[0];
});
after(async () => { await new Promise((done) => appServer.close(done)); await new Promise((done) => upstreamServer.close(done)); });

const headers = () => ({ cookie, "x-notebook-request": "1", Origin: origin, "Content-Type": "application/json" });
const ask = async (body) => { answer = body; const response = await fetch(`${origin}/api/bff/journeys`, { method: "POST", headers: headers(), body: JSON.stringify({ environment: body.environment, scenario: body.scenario }) }); return response.json(); };
const read = async (path) => { const response = await fetch(`${origin}/api/bff${path}`, { headers: headers() }); return { status: response.status, body: await response.json() }; };

describe("a planting answer in full (UX-R4)", () => {
  it("keeps every limiting factor, and the sentence that caps the score", async () => {
    const got = await ask(PLANT);
    assert.deepEqual(got.recommendations[0].reasons, REASONS);
  });
  it("does not turn the farm's empty score into nought out of 100, and keeps a real nought", async () => {
    const none = await ask({ ...PLANT, actual_crop_recommendations: [{ crop_id: "tomato", display_name: "Tomato", rank: 1, final_index: 0,
      status: "insufficient_data", key_reasons: [] }] });
    assert.equal(none.recommendations[0].score, null);
    assert.equal((await ask(PLANT)).recommendations[0].score, 0);
  });
  it("carries each check with its value, range and the reason it could not be made", async () => {
    const [first] = (await ask(PLANT)).recommendations;
    assert.deepEqual(first.coverage, { evaluated: 5, applicable: 8 });
    assert.equal(first.profileStatus, "research_supported_unverified");
    assert.deepEqual(first.checks, [
      { field: "ph", status: "needs_adjustment", value: 8.6, unit: "pH", low: 5.5, high: 6.5, direction: "above", critical: true, reason: null },
      // A real zero is a value, and a single limit has no lower end.
      { field: "ec", status: "suitable_per_available", value: 0, unit: "mS/cm", low: null, high: 2.5, direction: null, critical: false, reason: null },
      { field: "air_humidity", status: "insufficient_data", value: null, unit: null, low: null, high: null, direction: null, critical: false, reason: "stage_period_requirement_missing" }
    ]);
  });
  it("names the crops the farm left out and its own reason for each", async () => {
    const got = await ask(PLANT);
    assert.deepEqual(got.excluded, [{ crop: "garlic", name: "Garlic", reason: "unsupported_environment" }, { crop: "pepper", name: "Pepper", reason: "growing_medium_not_applicable" }]);
    assert.equal(got.ranked, 1);
  });
  it("carries the other crops the farm compared, so one name is not taken for the only match", async () => {
    // With a partial check the farm names one crop only, and puts equal crops in name order.
    const row = (crop_id, final_index, status = "partial_assessment") => ({ crop_id, display_name: crop_id, final_index, status });
    const body = structuredClone(PLANT);
    body.pre_planting.results.rule2.ranked_crops = [row("cucumber", 85.3), row("eggplant", 85.3), row("lettuce", 0, "insufficient_data")];
    body.actual_crop_recommendations = [{ ...row("cucumber", 85.3), rank: 1, key_reasons: [] }];
    const got = await ask(body);
    assert.equal(got.ranked, 3);
    assert.deepEqual(got.others, [{ crop: "eggplant", name: "eggplant", score: 85.3, status: "partial_assessment" },
      { crop: "lettuce", name: "lettuce", score: null, status: "insufficient_data" }]);
  });
  it("does not say an open field was asked for a climate prediction", async () => {
    const got = await ask(MONITOR);
    assert.equal(got.climate.requested, false); assert.equal(got.climate.status, "weather_context_only_not_scored");
  });
  it("keeps a class worked out from sand, silt and clay apart from the grower's own word", async () => {
    const got = await ask({ ...PLANT, soil_texture: { ...PLANT.soil_texture, classification: { value: "clay", basis: "particle_size" } } });
    assert.equal(got.texture.label, "clay_loam"); assert.equal(got.texture.measured, "clay");
  });
  it("carries the nutrient and texture results as results, without inventing an interpretation", async () => {
    const got = await ask(PLANT);
    assert.deepEqual(got.nutrition, { status: "assessment_unavailable_ineligible", supplied: ["nitrogen"], eligible: [], missing: ["phosphorus", "potassium"],
      ineligible: [{ nutrient: "nitrogen", reason: "device_reported_unverified" }], note: "No nutrient reading passes the documented eligibility gate." });
    assert.deepEqual(got.texture, { status: "recognized", label: "clay_loam", measured: null, applies: "applicable", drainage: "slow", waterRetention: "high" });
    assert.deepEqual(got.versions, { workflow: "unified_v1", planting: "1.0" });
  });
});

describe("a monitoring answer in full (UX-R4)", () => {
  it("reports the soil rule that ran, with what it rejected", async () => {
    const got = await ask(MONITOR);
    const rule = got.rules.find((entry) => entry.rule === "rule1_soil_analysis");
    assert.equal(rule.status, "partial_assessment");
    assert.deepEqual(rule.missing, ["potassium"]);
    assert.deepEqual(rule.invalid, ["ph"]);
    assert.equal(got.nutrition, null); assert.equal(got.texture, null); assert.deepEqual(got.excluded, []);
  });
  it("says where each window is only when the farm trusts the report", async () => {
    const got = await ask({ ...MONITOR, ventilation: { status: "blocked", windows: {
      a: { state: { state: "initialized", reported_state: "closed", reported_quality: "ok" } },
      b: { state: { state: "initialized", reported_state: "open", reported_quality: "stale" } } } } });
    assert.deepEqual(got.ventilation.positions, { a: "closed", b: null });
  });
  it("builds the watering question with the irrigation page's own code, and asks nothing else", async () => {
    const watering = { medium: "mineral_soil", moistureMethod: "capacitive_calibrated", moisturePct: 29.96, tankLevelPct: 0, doseMl: 150,
      maxDailyMl: 400, maxCycleMl: 300, maxRunS: 300, flowMlPerMin: 105 };
    const post = (body) => fetch(`${origin}/api/bff/journeys`, { method: "POST", headers: headers(), body: JSON.stringify({
      environment: "open_field", scenario: "monitor_existing_crop", crop: "tomato", stage: "vegetative", farm: "farm-a", plot: "plot-2", ...body }) });
    answer = MONITOR; calls = [];
    assert.equal((await post({ watering })).status, 200);
    assert.equal(sent.watering, undefined);
    assert.equal(sent.irrigation.moisture.value, 29.96);
    // An empty tank is a reading of zero, not a missing one.
    assert.equal(sent.irrigation.water_source.tank.level_pct.value, 0);
    assert.equal(sent.irrigation.simulation, true);
    assert.deepEqual(calls.filter((entry) => entry.startsWith("POST")), ["POST /api/v1/workflow/evaluate"]);
    calls = [];
    assert.equal((await post({ watering: { ...watering, moisturePct: 140 } })).status, 422);
    assert.equal((await post({ watering, irrigation: {} })).status, 422);
    assert.deepEqual(calls, []);
  });
  it("names the readings the climate model was not trained on, which the farm sends by name", async () => {
    const run = (range) => ask({ ...MONITOR, environment_monitoring: { status: "completed", prediction: { Predicted_Tair: 26, Predicted_Tair_CatBoost: 26.109,
      temperature_forecast_method: "persistence_fallback", input_diagnostics: { has_distribution_shift_warning: false, out_of_training_range: range } } } });
    assert.deepEqual((await run({ Rhair: { value: 5 } })).climate.prediction.outOfTrainingRange, ["Rhair"]);
    assert.deepEqual((await run({})).climate.prediction.outOfTrainingRange, []);
    assert.equal((await run(undefined)).climate.prediction.outOfTrainingRange, null);
    assert.equal((await run({})).climate.prediction.catboostTairC, 26.109);
  });
  it("passes the outside temperature the farm read", async () => {
    assert.equal((await ask(MONITOR)).climate.outdoor.temperatureC, 24.5);
  });
});

describe("which crops a kind of place supports (UX-R4)", () => {
  it("answers from the farm's profiles, and says unknown where one could not be read", async () => {
    const { status, body } = await read("/crops?environment=greenhouse");
    assert.equal(status, 200);
    const row = (id) => body.crops.find((entry) => entry.id === id);
    assert.deepEqual(row("tomato"), { id: "tomato", label: "tomato", enabled: true, supported: true, stages: ["vegetative", "fruiting"], leafCheck: true });
    assert.deepEqual(row("pepper"), { id: "pepper", label: "pepper", enabled: true, supported: true, stages: ["vegetative"], leafCheck: false });
    assert.equal(row("guava").supported, false);
    assert.equal(row("onion").supported, null);
    assert.equal(row("wheat").enabled, false);
    assert.doesNotMatch(JSON.stringify(body), /secret/);
  });
  it("leaves the plain list as it was, with one farm read", async () => {
    calls = [];
    const { body } = await read("/crops");
    assert.deepEqual(body.crops[0], { id: "tomato", label: "tomato", enabled: true });
    assert.equal(calls.filter((entry) => /profiles/.test(entry)).length, 1);
  });
  it("refuses a kind of place the farm does not have", async () => {
    assert.equal((await read("/crops?environment=roof")).status, 400);
  });
});
