/**
 * G01 session and proxy controls for the Field Notebook BFF.
 *
 * A real HTTP upstream stands in for the farm: it verifies the bearer token it is given,
 * records what it was asked, and can revoke a session the way G01 does. Nothing here
 * asserts on a mock of the BFF's own logic.
 */
import { after, before, beforeEach, describe, it } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { mkdtempSync, writeFileSync, mkdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createBff } from "../bff.mjs";

const PASSWORD = "pw-operator-b-2026";
const TOKEN = "upstream-token-aaaaaaaaaaaaaaaaaaaaaaaa";

let upstreamServer;
let upstreamOrigin;
let calls = [];
let revoked = new Set();
/** Another set of places for the same account, or null for the usual ones. */
let places = null;
let bff;
let appServer;
let appOrigin;
let dist;

async function listen(server) {
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  return `http://127.0.0.1:${address.port}`;
}

function json(res, status, body) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify(body));
}

before(async () => {
  dist = mkdtempSync(join(tmpdir(), "notebook-dist-"));
  writeFileSync(join(dist, "index.html"), "<!doctype html><title>notebook</title>");
  mkdirSync(join(dist, "assets"));
  writeFileSync(join(dist, "assets", "app.js"), "console.log(1)");

  upstreamServer = createServer(async (req, res) => {
    const chunks = [];
    for await (const chunk of req) chunks.push(chunk);
    const body = Buffer.concat(chunks).toString("utf8");
    calls.push({ method: req.method, url: req.url, auth: req.headers.authorization ?? null,
                 contentType: req.headers["content-type"] ?? null, body });

    if (req.method === "POST" && req.url === "/api/v1/g01/sessions") {
      const parsed = JSON.parse(body || "{}");
      if (parsed.username === "operator-b" && parsed.password === PASSWORD) {
        return json(res, 200, { session_token: TOKEN, token_type: "bearer" });
      }
      return json(res, 401, { detail: "credentials do not verify" });
    }

    const bearer = (req.headers.authorization ?? "").replace(/^Bearer /, "");
    if (bearer !== TOKEN || revoked.has(bearer)) {
      return json(res, 401, { detail: "session was revoked" });
    }

    if (req.method === "GET" && req.url === "/api/v1/g01/me") {
      return json(res, 200, {
        user_id: "usr-operator-b", session_id: "s-1", roles: [...new Set((places ?? [{ role: "OPERATOR" }]).map((row) => row.role))].sort(),
        memberships: places ?? [{ farm: "farm-a", plot: "plot-1", role: "OPERATOR" },
                      { farm: "farm-b", plot: "plot-9", role: "OPERATOR" }]
      });
    }
    if (req.method === "GET" && req.url === "/api/v1/g01/me/capabilities") {
      return json(res, 200, {
        user_id: "usr-operator-b", roles: ["OPERATOR"],
        scopes: [{ farm: "farm-a", plot: "plot-1", role: "OPERATOR",
                   permissions: ["workflow:evaluate", "alerts:act"] },
                 { farm: "farm-b", plot: "plot-9", role: "OPERATOR",
                   permissions: ["workflow:evaluate"] }]
      });
    }
    if (req.method === "POST" && req.url === "/api/v1/g01/me/password") {
      const parsed = JSON.parse(body || "{}");
      if (parsed.current_password !== PASSWORD) {
        return json(res, 401, { detail: "the current password does not verify" });
      }
      if (String(parsed.new_password ?? "").length < 12) {
        return json(res, 422, { detail: [{ msg: "password must be at least 12 characters" }] });
      }
      return json(res, 200, { changed: true, user_id: "usr-operator-b",
                              sessions_revoked: 2, current_session: "kept" });
    }
    // UX-CP02-B: the farm record and the crop catalogue, as the farm answers them.
    if (req.method === "GET" && req.url === "/api/v1/g01/farms") {
      return json(res, 200, {
        count: 2,
        farms: [
          { farm: "farm-a", label: "North field", timezone: "Africa/Cairo",
            characteristics: {}, revision: 3, described: true, role: "OPERATOR",
            plots: [{ plot: "plot-1", label: "House 1", environment: "greenhouse",
                      revision: 2,
                      characteristics: { ventilation_type: "ridge",
                                         ventilation_capacity_m3_h: 18000 } }] },
          { farm: "farm-b", label: null, timezone: null, characteristics: {}, revision: null,
            described: false, role: "OPERATOR", plots: [] }
        ]
      });
    }
    if (req.method === "PUT" && req.url === "/api/v1/g01/farms/farm-a") {
      const parsed = JSON.parse(body || "{}");
      if (parsed.expected_revision !== null && parsed.expected_revision !== 3) {
        return json(res, 409, { detail: "CONFLICT_REVISION: this farm is at revision 3" });
      }
      return json(res, 200, { farm: "farm-a", label: parsed.label,
                              timezone: parsed.timezone_name, characteristics: {},
                              revision: 4, described: true, role: "OWNER",
                              plots: [] });
    }
    if (req.method === "PUT" && req.url === "/api/v1/g01/farms/farm-a/plots/plot-1") {
      const parsed = JSON.parse(body || "{}");
      if (parsed.characteristics && "ventilation_type" in parsed.characteristics
          && parsed.environment === "open_field") {
        return json(res, 422, { detail: "ventilation_type is not a open_field characteristic" });
      }
      return json(res, 200, { farm: "farm-a", plot: "plot-1", label: parsed.label || "plot-1",
                              environment: parsed.environment,
                              characteristics: parsed.characteristics ?? {},
                              revision: 3 });
    }
    if (req.method === "PUT" && req.url === "/api/v1/g01/farms/farm-b") {
      return json(res, 403, { detail: "this farm is not in the caller's scope" });
    }
    if (req.method === "GET" && req.url === "/api/v1/profiles/crops") {
      return json(res, 200, { crops: [
        { id: "tomato", display_name: "Tomato", enabled: true },
        { id: "cucumber", display_name: "Cucumber", enabled: true },
        { id: "garlic", display_name: "Garlic", enabled: false }
      ] });
    }
    if (req.method === "GET" && req.url === "/api/v1/g01/crops/sessions") {
      return json(res, 200, { count: 3, crop_sessions: [
        { crop_session_id: "cs-1", farm: "farm-a", plot: "plot-1", crop: "tomato",
          status: "ACTIVE", started_at: 1700000000, ended_at: null, revision: 1 },
        { crop_session_id: "cs-2", farm: "farm-b", plot: "plot-9", crop: "garlic",
          status: "ACTIVE", started_at: 1700000100, ended_at: null, revision: 1 },
        // UX-CP04-B: a second live season on the same ground, so the analysis path's
        // "which crop do you mean?" refusal is exercised through the real route.
        { crop_session_id: "cs-3", farm: "farm-b", plot: "plot-9", crop: "cucumber",
          status: "ACTIVE", started_at: 1700000200, ended_at: null, revision: 1 }
      ] });
    }
    if (req.method === "POST" && req.url === "/api/v1/g01/crops/sessions") {
      const parsed = JSON.parse(body || "{}");
      if (parsed.crop === "garlic") {
        return json(res, 400, { detail: "no such crop in the farm's catalogue" });
      }
      return json(res, 200, { crop_session_id: "cs-3", farm: parsed.farm, plot: parsed.plot,
                              crop: parsed.crop, status: "ACTIVE", revision: 1 });
    }
    if (req.method === "POST" && req.url.startsWith("/api/v1/g01/crops/sessions/cs-1/close")) {
      return json(res, 200, { crop_session_id: "cs-1", status: "ENDED", ended_at: 1700000200 });
    }
    if (req.method === "DELETE" && req.url === "/api/v1/g01/sessions/current") {
      revoked.add(bearer);
      return json(res, 200, { status: "revoked" });
    }
    if (req.method === "GET" && req.url.startsWith("/api/v1/captures/requests")) {
      return json(res, 200, {
        contract: "g0-capture-http/1",
        note: "a request is the scheduler's intent; nothing here claims a photograph",
        physical_capture_claimed: false,
        scope_filter: { farm: "farm-a", plot: "plot-1" },
        requests: [{ request_id: "cam-1", job_id: "job-1",
                     capture_identity: "camera:job-1", consumer_state: "UNAVAILABLE",
                     state: "pending_consumer",
                     requested_at_utc: "2026-12-17T08:00:00Z",
                     scope: { farm: "farm-a", plot: "plot-1" } }]
      });
    }
    // UX-CP04-B: the scope's durable capture record, and the crop-specific prediction endpoint.
    if (req.method === "GET" && req.url.startsWith("/api/v1/captures/history")) {
      const url = new URL(req.url, "http://upstream.invalid");
      const farm = url.searchParams.get("farm");
      const plot = url.searchParams.get("plot");
      if (farm === "farm-empty") {
        return json(res, 200, { contract: "g0-capture-http/1", count: 0, captures: [],
          scope_filter: { farm, plot }, physical_capture_claimed: false });
      }
      return json(res, 200, {
        contract: "g0-capture-http/1", count: 2,
        scope_filter: { farm, plot }, physical_capture_claimed: false,
        captures: [
          { capture_id: "capture:job-1", request_id: "cam-1",
            admitted_at_utc: "2026-12-17T08:00:00Z", scope: { farm, plot },
            receipt_id: "rcpt-1", bytes_sha256: "a".repeat(64), byte_length: 6,
            job_id: "infjob-1", job_state: "SUCCEEDED", reason: null,
            crop_binding: { state: "BOUND", crop: "tomato",
                            model_version: "tomato-model-v1.0.0-integration",
                            confidence_unit: "probability" },
            label: "Tomato___Septoria_leaf_spot", confidence: 0.5702,
            confidence_unit: "probability" },
          { capture_id: "capture:legacy", request_id: null,
            admitted_at_utc: "2026-12-16T08:00:00Z", scope: { farm, plot },
            receipt_id: "rcpt-0", bytes_sha256: "c".repeat(64), byte_length: 6,
            job_id: "infjob-0", job_state: "UNAVAILABLE_OR_DEGRADED",
            reason: "CROP_IDENTITY_ABSENT",
            crop_binding: { state: "UNBOUND", crop: null, model_version: null,
                            confidence_unit: null },
            label: null, confidence: null, confidence_unit: null }
        ]
      });
    }
    if (req.method === "POST" && req.url === "/api/v1/captures/direct-analysis") {
      // UX-CP05 P0-4: the analysis boundary takes the SCOPE, and nothing else. The crop and
      // the environment are the farm's answer; a request that carries either has bypassed the
      // record this stub stands for.
      if (!body.includes('name="farm"') || !body.includes('name="plot"')) {
        return json(res, 422, { detail: "a direct analysis names one farm and one plot" });
      }
      if (body.includes('name="crop_type"') || body.includes('name="setting"')) {
        return json(res, 422, { detail: "the crop and the environment are read from the farm" });
      }
      if (body.includes("plot-2")) {
        return json(res, 422, { detail: { code: "CROP_IDENTITY_ABSENT", boundary: "g03-crop",
          detail: "no crop session covers farm-a/plot-2" } });
      }
      if (body.includes("needs-ultralytics")) {
        return json(res, 503, { detail: { code: "ModelUnavailable", boundary: "g03-model",
          detail: "Cucumber v1 needs ultralytics==8.4.192; install deployment requirements. "
            + "No classifier-only fallback is permitted." } });
      }
      return json(res, 200, {
        kind: "direct", crop: "tomato", crop_session_id: "cs-1",
        crop_source: "plot_crop_session",
        environment: "greenhouse", environment_source: "plot_record",
        label: "Tomato___Septoria_leaf_spot",
        rawLabel: "Tomato___Septoria_leaf_spot",
        confidence: 0.570257, confidenceUnit: "probability", status: "classified",
        modelVersion: "tomato-model-v1.0.0-integration",
        releaseStatus: "validation_blocked_development_only",
        rule5: { guidance: [{ action: "remove affected leaves", reviewed: false }] },
        limitations: ["Experimental classification, not a confirmed diagnosis."],
        imageValidation: { valid: true, original_width: 700, original_height: 525,
                           format: "JPEG",
                           content_check: { contentless: false, luminance_stddev: 20.871 } },
        physicalCaptureClaimed: false, diagnosisConfirmed: false, durableCapture: false
      });
    }
    if (req.method === "GET" && req.url === "/api/v1/captures/cap-1") {
      return json(res, 200, {
        contract: "g0-capture-http/1",
        evidence_tier: "DURABLE_UPLOAD_RECEIPT",
        physical_capture_claimed: false,
        receipt_scope: { farm: "farm-a", plot: "plot-1" },
        capture: { attempt: 1, capture_id: "cap-1", confidence: null,
                   inference_state: "UNAVAILABLE_OR_DEGRADED", job_id: "infjob-1",
                   label: null, receipt_id: "rcpt-1", reason: "MODEL_RUNTIME_UNAVAILABLE",
                   state: "pending" }
      });
    }
    if (req.method === "POST" && req.url === "/api/v1/captures/cap-1/inference") {
      return json(res, 200, {
        capture_id: "cap-1", job_id: "infjob-1",
        outcome: { state: "UNAVAILABLE_OR_DEGRADED", reason: "MODEL_RUNTIME_UNAVAILABLE",
                   execution_class: null, result_digest: null, exclusion: {} },
        status: { attempt: 1, capture_id: "cap-1", inference_state: "UNAVAILABLE_OR_DEGRADED",
                  state: "unavailable", label: null, confidence: null },
        note: "a prediction is not a diagnosis and is not an authorization"
      });
    }
    if (req.method === "POST" && req.url === "/api/v1/alerts/sync") {
      const parsed = JSON.parse(body || "{}");
      if (!parsed.farm) {
        return json(res, 400, { detail: "an explicit farm scope is required" });
      }
      return json(res, 200, {
        contract: "g0-alert-http/1", delivery: "disabled",
        scope_filter: { farm: parsed.farm, plot: parsed.plot ?? null },
        captures_considered: 3,
        admitted: parsed.farm === "farm-empty" ? [] : [{
          alert_id: "alr-sync-1", incident_id: "inc-9", state: "ACTIVE", severity: "S1",
          fact_kind: "inference_degraded", source_family: "g03.capture",
          source_record_id: "capture:job-1", source_state: "UNAVAILABLE_OR_DEGRADED",
          scope: { farm: parsed.farm, plot: parsed.plot ?? null }, occurrences: 1,
          state_version: 0, first_seen_utc: "2026-12-17T10:00:00Z",
          last_seen_utc: "2026-12-17T10:00:00Z"
        }],
        skipped: [{ reason: "NOT_DEGRADED" }],
        ...(parsed.farm === "farm-tasks" ? { g02: { available: true,
          admitted: [{ alert_id: "alr-new", state: "ACTIVE" }, { alert_id: "alr-old", state: "ACTIVE", duplicate: true, occurrences: 2 }],
          skipped: [{ event_id: "ev-1", reason: "recovery_evidence" }, { event_id: "ev-2", reason: "FACT_STALE_REFUSED" },
                    { event_id: "ev-3", reason: "P7_REUSE_UNAVAILABLE" }] } } : {}),
        ...(parsed.farm === "farm-new" ? { skipped: [], g02: { available: false, reason: "SCHEDULER_STORE_ABSENT", admitted: [], skipped: [] } } : {}),
        ...(parsed.farm === "farm-empty" ? { g02: { available: false, reason: "G02_ROOT_MISSING", admitted: [], skipped: [] } } : {}),
        note: "an admitted alert is G04's own durable row"
      });
    }
    if (req.method === "GET" && req.url.startsWith("/api/v1/alerts/summary")) {
      return json(res, 200, { contract: "g0-alert-http/1",
        counts: { ACTIVE: 2, ACKNOWLEDGED: 0, RESOLVED: 0, MUTED: 0 },
        scope_filter: { farm: "farm-a", plot: "plot-1" }, delivery: "disabled" });
    }
    if (req.method === "GET" && req.url.startsWith("/api/v1/alerts")) {
      return json(res, 200, { contract: "g0-alert-http/1", delivery: "disabled",
        scope_filter: { farm: "farm-a", plot: "plot-1" },
        alerts: [{ alert_id: "alr-1", incident_id: "inc-1", state: "ACTIVE", severity: "S2",
          fact_kind: "inference_degraded", source_family: "g03.capture",
          source_record_id: "cap-1", source_state: "UNAVAILABLE_OR_DEGRADED",
          scope: { farm: "farm-a", plot: "plot-1" }, occurrences: 2,
          state_version: 0, first_seen_utc: "2026-12-17T08:00:00Z",
          last_seen_utc: "2026-12-17T09:00:00Z", acked_utc: null, acked_by: null,
          resolved_utc: null, resolved_by: null, resolution_evidence_id: null }] });
    }
    if (req.method === "POST" && req.url === "/api/v1/captures") {
      return json(res, 200, {
        capture_id: "capture:job-1", capture_identity: "camera:job-1",
        receipt_id: "rcpt-1", job_id: "infjob-1", request_id: "cam-1",
        inference_state: "PENDING", inference_identity: "inference:infjob-1",
        binding_digest: "b".repeat(64), evidence_tier: "DURABLE_UPLOAD_RECEIPT",
        physical_capture_claimed: false, idempotent: false,
        image: { byte_length: 6, bytes_sha256: "a".repeat(64), width: 160, height: 160,
                 object_key: "captures/capture:job-1.jpg", stored_readback_bytes: 6 },
        exclusion: { excluded: false, reason: null }
      });
    }
    if (req.method === "POST" && req.url === "/api/v1/workflow/evaluate") {
      const parsed = JSON.parse(body || "{}");
      if (parsed.stage === "flowering") {
        // The profile engine's own refusal, as the farm reports it.
        return json(res, 422, { detail:
          "Unknown growth stage 'flowering' for crop 'tomato' in environment 'greenhouse'" });
      }
      if (parsed.scenario === "recommend_crop" && parsed.crop) {
        return json(res, 422, { detail: "recommend_crop must not supply a selected crop" });
      }
      if (parsed.run_climate_cycle) {
        // The farm's own climate branch, as it answers a greenhouse monitoring cycle.
        return json(res, 200, {
          environment: parsed.environment, scenario: parsed.scenario,
          status: "monitoring_partial_without_image",
          executed_components: ["team_climate_model", "rule3_team_greenhouse"],
          skipped_components: ["rule1_missing_soil_data", "disease_model_no_image"],
          weather_advisory: { status: "missing", source: "missing", provider: "none",
                              usable_for_scoring: false, role: "advisory_external_not_planting_clearance",
                              reason: "no weather supplied and no weather_source configured",
                              read: null },
          weather_provenance: { source: "missing", provider: "none" },
          environment_monitoring: {
            status: "completed",
            received: null, required: 6,
            prediction_performed: true,
            scope: { farm: parsed.farm, plot: parsed.plot },
            prediction: { Current_Tair: 18.7, Current_Rhair: 78.84, Predicted_Tair: 18.9,
                          Predicted_Rhair: 79.3, Predicted_Tair_CatBoost: 18.52,
                          temperature_forecast_method: "persistence_fallback",
                          input_diagnostics: { has_distribution_shift_warning: false,
                                               out_of_training_range: {} } },
            input_compatibility: { input_classification: "legacy_scalar_unverified",
                                   scientific_compatibility: "not_established",
                                   physical_model_eligible: false,
                                   actuator_authorized: false,
                                   reason: "Scalar inputs may be regressions, not measurements." },
            decisions: { results: { rule3: { rule: "3_greenhouse", status: "insufficient_data",
                                             reasons: ["PPFD time series is missing; Lux cannot substitute for PPFD."],
                                             missing: ["light"] } } },
            controllers: { irrigation: { mode: "recommendation_only", executed: false,
                                         reason: "Hardware driver not configured." } },
            safety: { actuator_execution_performed: false, pump_command_sent: false }
          },
          ventilation: { device: "ventilation", mode: "recommendation_only", executed: false,
                         status: "insufficient_data",
                         reason: "No movement authorized without a verified light series.",
                         decision: { status: "insufficient_data", reasons: ["light missing"] },
                         windows: {} }
        });
      }
      return json(res, 200, { environment: parsed.environment, scenario: parsed.scenario,
        status: "evaluated", executed_components: ["rule1_team_soil_analysis"],
        skipped_components: ["rule3_control"], actual_crop_recommendations:
          [{ crop: "tomato", score: 0.81 }] });
    }
    if (req.method === "POST" && req.url === "/api/v1/alerts/alr-1/acknowledge") {
      const parsed = JSON.parse(body || "{}");
      // G04's own gate, reproduced: `AlertActIn` is extra="forbid" and the field is
      // `expected_version`. A body naming `version` is refused here exactly as it is there.
      if ("version" in parsed) {
        return json(res, 422, { detail: [{ type: "extra_forbidden", loc: ["body", "version"],
                                           msg: "Extra inputs are not permitted" }] });
      }
      if (parsed.expected_version !== 0) {
        return json(res, 409, { detail: { code: "STATE_CONFLICT",
          boundary: "g04-acknowledge", detail: "the alert has moved on" } });
      }
      return json(res, 200, { contract: "g0-alert-http/1",
        result: { state: "ACKNOWLEDGED" },
        alert: { alert_id: "alr-1", incident_id: "inc-1", state: "ACKNOWLEDGED",
          severity: "S2", fact_kind: "inference_degraded", source_family: "g03.capture",
          source_record_id: "cap-1", source_state: "UNAVAILABLE_OR_DEGRADED",
          scope: { farm: "farm-a", plot: "plot-1" }, occurrences: 2,
          state_version: 1, first_seen_utc: "2026-12-17T08:00:00Z",
          last_seen_utc: "2026-12-17T09:00:00Z", acked_utc: "2026-12-17T09:05:00Z",
          acked_by: "usr-operator-b", resolved_utc: null, resolved_by: null,
          resolution_evidence_id: null } });
    }
    return json(res, 404, { detail: "no such route" });
  });
  upstreamOrigin = await listen(upstreamServer);

  bff = createBff({ upstreamOrigin, distDir: dist, sessionTtlSeconds: 3600 });
  appServer = createServer((req, res) => { void bff.handle(req, res); });
  appOrigin = await listen(appServer);
});

after(async () => {
  await new Promise((resolve) => appServer.close(resolve));
  await new Promise((resolve) => upstreamServer.close(resolve));
});

beforeEach(() => { calls = []; revoked = new Set(); });

const HEADERS = { "content-type": "application/json", "x-notebook-request": "1" };

async function login(password = PASSWORD) {
  const response = await fetch(`${appOrigin}/api/bff/session`, {
    method: "POST", headers: HEADERS,
    body: JSON.stringify({ username: "operator-b", password })
  });
  return response;
}

function cookieFrom(response) {
  const raw = response.headers.get("set-cookie") ?? "";
  return raw.split(";")[0];
}

async function withSession(path, init = {}) {
  const response = await login();
  const cookie = cookieFrom(response);
  return fetch(`${appOrigin}${path}`, {
    ...init, headers: { ...HEADERS, ...(init.headers ?? {}), cookie }
  });
}

describe("the session cookie", () => {
  it("is HttpOnly, host-only and SameSite=Strict", async () => {
    const response = await login();
    const raw = response.headers.get("set-cookie") ?? "";
    assert.match(raw, /HttpOnly/);
    assert.match(raw, /SameSite=Strict/);
    assert.match(raw, /Path=\//);
    assert.doesNotMatch(raw, /Domain=/i);
  });

  it("carries an opaque id, never the farm's bearer token", async () => {
    const response = await login();
    const raw = response.headers.get("set-cookie") ?? "";
    assert.ok(!raw.includes(TOKEN), "the bearer token must never reach the browser");
    const value = cookieFrom(response).split("=")[1];
    assert.ok(value.length >= 40, "the id is a 32-byte random value, not a counter");
    assert.ok(!/[0-9a-f]{40}/.test(value));
  });

  it("is different on every sign-in", async () => {
    const first = cookieFrom(await login());
    const second = cookieFrom(await login());
    assert.notEqual(first, second);
  });

  it("answers a wrong password with one message and no cookie", async () => {
    const response = await login("wrong-password-entirely");
    assert.equal(response.status, 401);
    assert.equal(response.headers.get("set-cookie"), null);
    const body = await response.json();
    assert.equal(body.detail, "credentials do not verify");
  });
});

describe("the session view", () => {
  it("reports the actor and every membership, in the contract's shape", async () => {
    const response = await withSession("/api/bff/session");
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.actor.id, "usr-operator-b");
    assert.equal(body.actor.role, "OPERATOR");
    assert.deepEqual(body.memberships, [{ farm: "farm-a", plot: "plot-1" },
                                        { farm: "farm-b", plot: "plot-9" }]);
    assert.equal(body.scope.farm, "farm-a");
    assert.equal(body.scope.global, false);
    assert.ok(body.expiresAtUtc);
  });

  // UX-R7. The bridge used to take the first name of the farm's sorted list of roles.
  for (const [what, rows, role] of [
    ["an owner of everything", [{ farm: "*", plot: null, role: "OWNER" }], "OWNER"],
    ["the same owner after joining the practice plot", [{ farm: "*", plot: null, role: "OWNER" }, { farm: "synthetic-lab", plot: "bench-1", role: "OPERATOR" }], null],
    ["a viewer of one farm who works on another", [{ farm: "farm-a", plot: null, role: "VIEWER" }, { farm: "farm-b", plot: "plot-9", role: "OPERATOR" }], null],
    ["one role in two places", [{ farm: "farm-a", plot: null, role: "VIEWER" }, { farm: "farm-b", plot: null, role: "VIEWER" }], "VIEWER"],
    ["a place without a role", [{ farm: "farm-a", plot: null, role: null }], null],
    ["no place at all", [], null]
  ]) {
    it(`names one role only when there is one: ${what}`, async () => {
      places = rows;
      try {
        const login = await fetch(`${appOrigin}/api/bff/session`, { method: "POST",
          headers: { "Content-Type": "application/json", "x-notebook-request": "1" }, body: JSON.stringify({ username: "operator-b", password: PASSWORD }) });
        assert.equal(login.status, 200);
        const signedIn = await login.json();
        assert.equal(signedIn.actor.role, role);
        assert.deepEqual(signedIn.memberships, rows.map(({ farm, plot }) => ({ farm, plot })));
        assert.equal(signedIn.scope.global, rows.some((row) => row.farm === "*"));
        const cookie = login.headers.get("set-cookie").split(";")[0];
        const again = await (await fetch(`${appOrigin}/api/bff/session`, { headers: { cookie } })).json();
        assert.equal(again.actor.role, role);
        // What the account may do is still the farm's own list, word for word.
        const account = await (await fetch(`${appOrigin}/api/bff/account`, { headers: { cookie } })).json();
        assert.deepEqual(account.scopes.map((row) => row.permissions), [["workflow:evaluate", "alerts:act"], ["workflow:evaluate"]]);
      } finally { places = null; }
    });
  }

  it("follows a role that changed while the session was open", async () => {
    places = [{ farm: "farm-a", plot: null, role: "OWNER" }];
    try {
      const login = await fetch(`${appOrigin}/api/bff/session`, { method: "POST",
        headers: { "Content-Type": "application/json", "x-notebook-request": "1" }, body: JSON.stringify({ username: "operator-b", password: PASSWORD }) });
      const cookie = login.headers.get("set-cookie").split(";")[0];
      places = [{ farm: "farm-a", plot: null, role: "VIEWER" }];
      const now = await (await fetch(`${appOrigin}/api/bff/session`, { headers: { cookie } })).json();
      assert.equal(now.actor.role, "VIEWER");
    } finally { places = null; }
  });

  it("refuses a request with no cookie", async () => {
    const response = await fetch(`${appOrigin}/api/bff/session`);
    assert.equal(response.status, 401);
  });

  it("refuses a cookie that was never issued", async () => {
    const response = await fetch(`${appOrigin}/api/bff/session`, {
      headers: { cookie: "fn_session=forged-value-that-no-session-owns" }
    });
    assert.equal(response.status, 401);
  });
});

describe("revocation bound to G01", () => {
  it("drops the local session and calls the farm's own logout", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    const out = await fetch(`${appOrigin}/api/bff/session`, {
      method: "DELETE", headers: { ...HEADERS, cookie }
    });
    assert.equal(out.status, 204);
    assert.match(out.headers.get("set-cookie") ?? "", /Max-Age=0/);
    assert.ok(calls.some((call) => call.method === "DELETE"
      && call.url === "/api/v1/g01/sessions/current"), "the farm must be told");
    const after = await fetch(`${appOrigin}/api/bff/session`, { headers: { cookie } });
    assert.equal(after.status, 401);
  });

  it("drops the local session when the farm says the session is gone", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    revoked.add(TOKEN);            // the farm revoked it out of band
    const response = await fetch(`${appOrigin}/api/bff/alerts?farm=farm-a`, {
      headers: { ...HEADERS, cookie }
    });
    assert.equal(response.status, 401);
    const again = await fetch(`${appOrigin}/api/bff/session`, { headers: { cookie } });
    assert.equal(again.status, 401, "the local session must not outlive the farm's verdict");
  });

  it("expires the session on its own clock", async () => {
    let moment = Date.now();
    const shortLived = createBff({ upstreamOrigin, distDir: dist, sessionTtlSeconds: 1,
                                   now: () => moment });
    const shortServer = createServer((req, res) => { void shortLived.handle(req, res); });
    const origin = await listen(shortServer);
    const response = await fetch(`${origin}/api/bff/session`, {
      method: "POST", headers: HEADERS,
      body: JSON.stringify({ username: "operator-b", password: PASSWORD })
    });
    const cookie = cookieFrom(response);
    moment += 2000;
    const expired = await fetch(`${origin}/api/bff/session`, { headers: { cookie } });
    assert.equal(expired.status, 401);
    await new Promise((resolve) => shortServer.close(resolve));
  });
});

describe("cross-origin and CSRF refusal, before any upstream call", () => {
  it("refuses a POST from another origin", async () => {
    const response = await fetch(`${appOrigin}/api/bff/session`, {
      method: "POST",
      headers: { ...HEADERS, origin: "https://attacker.example" },
      body: JSON.stringify({ username: "operator-b", password: PASSWORD })
    });
    assert.equal(response.status, 403);
    assert.equal(calls.length, 0, "the upstream must not be contacted");
  });

  it("refuses a POST without the notebook's own header", async () => {
    const response = await fetch(`${appOrigin}/api/bff/session`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ username: "operator-b", password: PASSWORD })
    });
    assert.equal(response.status, 403);
    assert.equal(calls.length, 0);
  });

  it("refuses a state-changing request that a browser marks cross-site", async () => {
    const response = await fetch(`${appOrigin}/api/bff/session`, {
      method: "POST",
      headers: { ...HEADERS, "sec-fetch-site": "cross-site" },
      body: JSON.stringify({ username: "operator-b", password: PASSWORD })
    });
    assert.equal(response.status, 403);
    assert.equal(calls.length, 0);
  });

  it("emits no CORS header on any answer", async () => {
    const response = await fetch(`${appOrigin}/api/bff/session`, {
      headers: { origin: appOrigin }
    });
    assert.equal(response.headers.get("access-control-allow-origin"), null);
  });

  it("refuses a Host it was not told about", async () => {
    // `fetch` will not let a script forge Host, so this control speaks HTTP directly --
    // which is exactly the situation the check exists for: a raw request with a foreign Host.
    const { request } = await import("node:http");
    const { port } = new URL(appOrigin);
    const status = await new Promise((resolve, reject) => {
      const call = request({ host: "127.0.0.1", port, path: "/api/bff/session",
                             headers: { host: "notebook.attacker.example" } },
        (response) => { response.resume(); resolve(response.statusCode); });
      call.on("error", reject);
      call.end();
    });
    assert.equal(status, 421);
  });
});

describe("the proxy refuses what it was not asked for", () => {
  it("answers 404 for /api/v1/** and calls nothing upstream", async () => {
    const response = await withSession("/api/v1/captures/requests");
    assert.equal(response.status, 404);
    // The sign-in itself makes two upstream calls (sessions, then me) and this request
    // must add none: a browser path outside the table never reaches the farm.
    assert.equal(calls.length, 2, "the proxy must not forward /api/v1/**");
  });

  it("answers 405 for a method a path does not declare", async () => {
    const response = await withSession("/api/bff/alerts", { method: "DELETE" });
    assert.equal(response.status, 405);
  });

  it("answers 400 for a query parameter it does not declare", async () => {
    const response = await withSession("/api/bff/captures/cap-1?farm=farm-a");
    assert.equal(response.status, 400);
  });

  it("refuses an oversized body", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    const response = await fetch(`${appOrigin}/api/bff/journeys`, {
      method: "POST", headers: { ...HEADERS, cookie },
      body: JSON.stringify({ padding: "x".repeat(80 * 1024) })
    });
    assert.equal(response.status, 413);
  });
});

describe("the proxy carries the session and forwards the scope", () => {
  it("sends the farm's bearer token upstream, never to the browser", async () => {
    const response = await withSession("/api/bff/capture-requests?farm=farm-a&plot=plot-1");
    assert.equal(response.status, 200);
    const upstreamCall = calls.find((call) => call.url.startsWith("/api/v1/captures/requests"));
    assert.equal(upstreamCall.auth, `Bearer ${TOKEN}`);
    assert.match(upstreamCall.url, /farm=farm-a/);
    const text = await response.text();
    assert.ok(!text.includes(TOKEN));
  });

  it("projects a capture request without its internal fields", async () => {
    const response = await withSession("/api/bff/capture-requests?farm=farm-a");
    const body = await response.json();
    // The consumer's own state travels beside the request's state: "pending_consumer"
    // and "UNAVAILABLE" are both true, and only one of them is about the request.
    assert.deepEqual(Object.keys(body.requests[0]).sort(),
      ["captureIdentity", "consumerState", "jobId", "requestId", "requestedAtUtc",
       "scope", "state"]);
    assert.equal(body.physicalCaptureClaimed, false);
    assert.ok(!JSON.stringify(body).includes("capture_binding"));
  });

  it("projects an alert list and its summary from the rows G04 serves", async () => {
    const list = await withSession("/api/bff/alerts?farm=farm-a&state=ACTIVE");
    const listBody = await list.json();
    const alert = listBody.alerts[0];
    assert.equal(alert.alertId, "alr-1");
    assert.equal(alert.state, "ACTIVE");
    assert.equal(alert.factKind, "inference_degraded");
    assert.equal(alert.sourceState, "UNAVAILABLE_OR_DEGRADED");
    assert.deepEqual(alert.scope, { farm: "farm-a", plot: "plot-1" });
    // CP02 P0-C: the fence is `state_version`, the timestamps are the farm's own, and
    // nothing is invented where the row has no value.
    assert.equal(alert.version, 0);
    assert.equal(alert.firstSeenUtc, "2026-12-17T08:00:00Z");
    assert.equal(alert.occurrences, 2);
    assert.equal(alert.ackedUtc, null);
    assert.equal(alert.confidence, undefined);
    const summary = await withSession("/api/bff/alerts/summary?farm=farm-a");
    const summaryBody = await summary.json();
    assert.deepEqual(summaryBody.counts, { ACTIVE: 2, ACKNOWLEDGED: 0,
                                           RESOLVED: 0, MUTED: 0 });
    assert.equal(summaryBody.delivery, "disabled");
    assert.ok(!("ready" in summaryBody), "the BFF must not claim a readiness it was not told");
  });

  it("acknowledges an alert through the farm's own route, in the farm's own field", async () => {
    const response = await withSession("/api/bff/alerts/alr-1/acknowledge", {
      method: "POST", body: JSON.stringify({ version: 0 })
    });
    const raw = await response.text();
    assert.equal(response.status, 200, raw);
    const body = JSON.parse(raw);
    assert.equal(body.state, "ACKNOWLEDGED");
    // and the fence advanced: the next act must use this version
    assert.equal(body.version, 1);
    const act = calls.find((call) => call.method === "POST"
      && call.url === "/api/v1/alerts/alr-1/acknowledge");
    assert.deepEqual(JSON.parse(act.body), { expected_version: 0 });
  });

  it("refuses an act that names an unknown field, without asking the farm", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    calls = [];
    const response = await fetch(`${appOrigin}/api/bff/alerts/alr-1/acknowledge`, {
      method: "POST", headers: { ...HEADERS, cookie },
      body: JSON.stringify({ version: 0, note: "resolved by hand" })
    });
    assert.equal(response.status, 400);
    assert.equal(calls.length, 0, "an act G04 would refuse is refused here first");
  });

  it("lets the farm decide when an act names no version at all", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    calls = [];
    const response = await fetch(`${appOrigin}/api/bff/alerts/alr-1/acknowledge`, {
      method: "POST", headers: { ...HEADERS, cookie }, body: "{}"
    });
    const act = calls.find((call) => call.method === "POST"
      && call.url === "/api/v1/alerts/alr-1/acknowledge");
    // G04 requires expected_version === 0 for this row, so a fence-less act is a conflict,
    // not a success: the point is that the BFF forwarded the absence honestly.
    assert.equal(response.status, 409, await response.text());
    assert.equal(act.body, "");
  });

  it("reports the capture's own receipt, not a manufactured state", async () => {
    const response = await withSession("/api/bff/captures/cap-1");
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.captureId, "cap-1");
    assert.equal(body.receiptId, "rcpt-1");
    assert.equal(body.inferenceState, "UNAVAILABLE_OR_DEGRADED");
    assert.equal(body.label, null);
    assert.equal(body.confidence, null);
    assert.equal(body.physicalCaptureClaimed, false);
    assert.deepEqual(body.scope, { farm: "farm-a", plot: "plot-1" });
  });

  it("reports an unavailable inference as unavailable, never as a diagnosis", async () => {
    const response = await withSession("/api/bff/captures/cap-1/inference", { method: "POST" });
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.state, "UNAVAILABLE_OR_DEGRADED");
    assert.equal(body.reason, "MODEL_RUNTIME_UNAVAILABLE");
    assert.equal(body.label, null, "a 200 is not a label");
    assert.equal(body.confidence, null);
    assert.ok(!("available" in body), "no boolean may turn an absence into a feature");
  });

  it("uploads a frame as multipart without touching its bytes", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    const form = new FormData();
    form.set("file", new Blob([new Uint8Array([0xff, 0xd8, 0xff, 0xdb, 0x00, 0x01])],
      { type: "image/jpeg" }), "frame.jpg");
    form.set("farm", "farm-a");
    const response = await fetch(`${appOrigin}/api/bff/captures`, {
      method: "POST", headers: { "x-notebook-request": "1", cookie }, body: form
    });
    const raw = await response.text();
    assert.equal(response.status, 200, raw);
    const body = JSON.parse(raw);
    // CP02 P0-C: the upload answer is flat, and every field is the farm's own.
    assert.equal(body.captureId, "capture:job-1");
    assert.equal(body.receiptId, "rcpt-1");
    assert.equal(body.jobId, "infjob-1");
    assert.equal(body.inferenceState, "PENDING");
    assert.equal(body.evidenceTier, "DURABLE_UPLOAD_RECEIPT");
    assert.equal(body.image.byteLength, 6);
    assert.equal(body.image.bytesSha256, "a".repeat(64));
    assert.ok(!("state" in body), "no state was reported, so none may be invented");
    assert.ok(!("receiptSha256" in body));
    const upstreamCall = calls.find((call) => call.method === "POST"
      && call.url === "/api/v1/captures");
    assert.match(upstreamCall.contentType, /^multipart\/form-data/);
  });

  it("passes the workflow's own refusal through as a refusal", async () => {
    const response = await withSession("/api/bff/journeys", {
      method: "POST",
      body: JSON.stringify({ environment: "open_field", scenario: "recommend_crop",
                             crop: "tomato", farm: "farm-a" })
    });
    assert.equal(response.status, 422);
    const body = await response.json();
    assert.equal(body.refusals[0].message,
      "recommend_crop must not supply a selected crop");
  });

  it("passes a real journey answer through with its provenance", async () => {
    const response = await withSession("/api/bff/journeys", {
      method: "POST",
      body: JSON.stringify({ environment: "open_field", scenario: "plant_selected_crop",
                             crop: "tomato", farm: "farm-a" })
    });
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.decision, "evaluated");
    assert.equal(body.provenance, "rule1_team_soil_analysis");
    // CP05-D/E: the projection now also carries the name, rank, status and reasons the
    // report and the journey page print; a farm answer without them yields nulls, not
    // invented values.
    assert.deepEqual(body.recommendations, [{ crop: "tomato", score: 0.81, name: null,
      rank: null, status: null, reasons: [], checks: [], coverage: null, profileStatus: null }]);
    assert.deepEqual(body.refusals, []);
  });
});

describe("the journey answer, read all the way back (UX-CP02-C)", () => {
  it("carries the components the farm skipped, not only the ones it ran", async () => {
    const response = await withSession("/api/bff/journeys", {
      method: "POST",
      body: JSON.stringify({ environment: "open_field", scenario: "plant_selected_crop",
                             crop: "tomato", farm: "farm-a" })
    });
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.deepEqual(body.skipped, ["rule3_control"]);
  });

  it("refuses a body with no journey at all, without calling the farm", async () => {
    calls = [];
    const response = await withSession("/api/bff/journeys", {
      method: "POST", body: JSON.stringify({ farm: "farm-a", crop: "tomato" })
    });
    assert.equal(response.status, 400);
    assert.equal((await response.json()).detail,
      "a journey needs an environment and a scenario");
    assert.equal(calls.filter((call) => call.url === "/api/v1/workflow/evaluate").length, 0);
  });

  it("refuses a field the workflow contract forbids, without calling the farm", async () => {
    calls = [];
    const response = await withSession("/api/bff/journeys", {
      method: "POST",
      body: JSON.stringify({ environment: "open_field", scenario: "recommend_crop",
                             farm: "farm-a", injected: "x" })
    });
    assert.equal(response.status, 400);
    assert.match((await response.json()).detail, /no such field: injected/);
    assert.equal(calls.filter((call) => call.url === "/api/v1/workflow/evaluate").length, 0);
  });

  it("forwards a declared greenhouse capability as declared, and nothing it was not given",
     async () => {
    calls = [];
    const response = await withSession("/api/bff/journeys", {
      method: "POST",
      body: JSON.stringify({ environment: "greenhouse", scenario: "plant_selected_crop",
                             crop: "tomato", farm: "farm-a", plot: "plot-1", stage: "vegetative",
                             greenhouse_capability: { ventilation_type: "ridge",
                                                      ventilation_capacity_m3_h: 18000,
                                                      wind_shield_installed: false } })
    });
    assert.equal(response.status, 200);
    const sent = JSON.parse(calls.at(-1).body);
    assert.deepEqual(sent.greenhouse_capability, { ventilation_type: "ridge",
      ventilation_capacity_m3_h: 18000, wind_shield_installed: false });
    assert.ok(!("heat_load_kw" in sent.greenhouse_capability),
      "a capability nobody declared must not appear");
    assert.ok(!("co2_ppm" in (sent.greenhouse_observations ?? {})));
  });
});

describe("the account's own surface (UX-CP02-A)", () => {
  it("reports the account and what the authority says it may do", async () => {
    const response = await withSession("/api/bff/account");
    const raw = await response.text();
    assert.equal(response.status, 200, raw);
    const body = JSON.parse(raw);
    assert.deepEqual(body.actor.roles, ["OPERATOR"]);
    assert.equal(body.global, false);
    assert.deepEqual(body.memberships, [{ farm: "farm-a", plot: "plot-1", role: "OPERATOR" },
                                        { farm: "farm-b", plot: "plot-9", role: "OPERATOR" }]);
    assert.equal(body.scopes[0].farm, "farm-a");
    assert.deepEqual(body.scopes[0].permissions, ["workflow:evaluate", "alerts:act"]);
  });

  it("answers 401 without a session", async () => {
    const response = await fetch(`${appOrigin}/api/bff/account`);
    assert.equal(response.status, 401);
  });

  it("changes the password in the authority's own fields", async () => {
    const response = await withSession("/api/bff/account/password", {
      method: "POST",
      body: JSON.stringify({ currentPassword: PASSWORD, newPassword: "a-new-long-password" })
    });
    const raw = await response.text();
    assert.equal(response.status, 200, raw);
    const body = JSON.parse(raw);
    assert.equal(body.changed, true);
    assert.equal(body.sessionsRevoked, 2);
    const call = calls.find((entry) => entry.url === "/api/v1/g01/me/password");
    assert.deepEqual(JSON.parse(call.body),
      { current_password: PASSWORD, new_password: "a-new-long-password" });
    assert.ok(!raw.includes("a-new-long-password"));
  });

  it("says the current password did not verify, in the authority's words", async () => {
    const response = await withSession("/api/bff/account/password", {
      method: "POST",
      body: JSON.stringify({ currentPassword: "not-the-password",
                             newPassword: "a-new-long-password" })
    });
    assert.equal(response.status, 401);
    assert.equal((await response.json()).detail, "the current password does not verify");
  });

  it("passes the farm's rule for a new password through as its own message", async () => {
    const response = await withSession("/api/bff/account/password", {
      method: "POST",
      body: JSON.stringify({ currentPassword: PASSWORD, newPassword: "short" })
    });
    assert.equal(response.status, 422);
    assert.match((await response.json()).detail, /at least 12 characters/);
  });

  it("refuses a field the authority would refuse, without asking the farm", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    calls = [];
    const response = await fetch(`${appOrigin}/api/bff/account/password`, {
      method: "POST", headers: { ...HEADERS, cookie },
      body: JSON.stringify({ currentPassword: PASSWORD, newPassword: "a-new-long-password",
                             userId: "usr-someone-else" })
    });
    assert.equal(response.status, 400);
    assert.equal(calls.length, 0);
  });

  it("does not answer a password change for a revoked session", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    revoked.add(TOKEN);
    const response = await fetch(`${appOrigin}/api/bff/account/password`, {
      method: "POST", headers: { ...HEADERS, cookie },
      body: JSON.stringify({ currentPassword: PASSWORD, newPassword: "a-new-long-password" })
    });
    assert.equal(response.status, 401);
    assert.equal((await response.json()).detail, "the farm revoked this session");
  });
});

describe("the farm and plot record (UX-CP02-B)", () => {
  it("reports a farm the farm has no record for as undescribed, not as its own id", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    const response = await fetch(`${appOrigin}/api/bff/farms`, { headers: { cookie } });
    assert.equal(response.status, 200);
    const body = await response.json();
    const farmB = body.farms.find((row) => row.farm === "farm-b");
    assert.equal(farmB.described, false);
    assert.equal(farmB.label, null);
    assert.equal(farmB.revision, null);
    assert.deepEqual(farmB.plots, []);
    const farmA = body.farms.find((row) => row.farm === "farm-a");
    assert.equal(farmA.label, "North field");
    assert.equal(farmA.plots[0].environment, "greenhouse");
    assert.equal(farmA.plots[0].characteristics.ventilation_capacity_m3_h, 18000);
  });

  it("writes a farm through the farm's own route and returns its new revision", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    calls = [];
    const response = await fetch(`${appOrigin}/api/bff/farms/farm-a`, {
      method: "PUT", headers: { ...HEADERS, cookie },
      body: JSON.stringify({ label: "North field, renamed", timezoneName: "Africa/Cairo",
                             expectedRevision: 3 })
    });
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.label, "North field, renamed");
    assert.equal(body.revision, 4);
    const sent = JSON.parse(calls.at(-1).body);
    assert.deepEqual(sent, { label: "North field, renamed", timezone_name: "Africa/Cairo",
                             expected_revision: 3 });
  });

  it("turns a stale revision into a conflict the grower can act on", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    const response = await fetch(`${appOrigin}/api/bff/farms/farm-a`, {
      method: "PUT", headers: { ...HEADERS, cookie },
      body: JSON.stringify({ label: "Mine", expectedRevision: 1 })
    });
    assert.equal(response.status, 409);
    assert.match((await response.json()).detail, /reload it and try again/);
  });

  it("repeats the farm's refusal without saying whose farm it is", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    const response = await fetch(`${appOrigin}/api/bff/farms/farm-b`, {
      method: "PUT", headers: { ...HEADERS, cookie }, body: JSON.stringify({ label: "Not mine" })
    });
    assert.equal(response.status, 403);
    assert.equal((await response.json()).detail, "you may not change this farm");
  });

  it("refuses a farm write whose body names a field the notebook never had", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    calls = [];
    const response = await fetch(`${appOrigin}/api/bff/farms/farm-a`, {
      method: "PUT", headers: { ...HEADERS, cookie },
      body: JSON.stringify({ label: "Mine", ownerId: "usr-someone-else" })
    });
    assert.equal(response.status, 400);
    assert.equal(calls.length, 0);
  });

  it("writes a greenhouse and keeps only the characteristics the grower filled in", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    calls = [];
    const response = await fetch(`${appOrigin}/api/bff/farms/farm-a/plots/plot-1`, {
      method: "PUT", headers: { ...HEADERS, cookie },
      body: JSON.stringify({ label: "House 1", environment: "greenhouse",
                             characteristics: { ventilation_type: "ridge",
                                               ventilation_capacity_m3_h: null },
                             expectedRevision: 2 })
    });
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.environment, "greenhouse");
    assert.equal(body.revision, 3);
    const sent = JSON.parse(calls.at(-1).body);
    assert.deepEqual(sent.characteristics, { ventilation_type: "ridge" });
  });

  it("refuses an environment the farm does not have, before any upstream call", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    calls = [];
    const response = await fetch(`${appOrigin}/api/bff/farms/farm-a/plots/plot-2`, {
      method: "PUT", headers: { ...HEADERS, cookie },
      body: JSON.stringify({ label: "Orchard", environment: "orchard" })
    });
    assert.equal(response.status, 400);
    assert.equal((await response.json()).detail, "a plot is either an open field or a greenhouse");
    assert.equal(calls.length, 0);
  });

  it("lists the farm's own crops, hiding nothing it offers", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    const response = await fetch(`${appOrigin}/api/bff/crops`, { headers: { cookie } });
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.deepEqual(body.crops.map((row) => row.id), ["tomato", "cucumber", "garlic"]);
    assert.equal(body.crops[2].enabled, false);
  });

  it("lists only the crop sessions on the plot asked for", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    const all = await (await fetch(`${appOrigin}/api/bff/crop-sessions`, { headers: { cookie } }))
      .json();
    assert.deepEqual(all.cropSessions.map((row) => row.cropSessionId),
                     ["cs-1", "cs-2", "cs-3"]);
    const one = await (await fetch(`${appOrigin}/api/bff/crop-sessions?farm=farm-a&plot=plot-1`,
      { headers: { cookie } })).json();
    assert.deepEqual(one.cropSessions.map((row) => row.cropSessionId), ["cs-1"]);
  });

  it("starts a crop on a plot and ends it again", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    const started = await fetch(`${appOrigin}/api/bff/crop-sessions`, {
      method: "POST", headers: { ...HEADERS, cookie },
      body: JSON.stringify({ farm: "farm-a", plot: "plot-1", crop: "tomato" })
    });
    assert.equal(started.status, 200);
    assert.equal((await started.json()).status, "ACTIVE");
    const closed = await fetch(`${appOrigin}/api/bff/crop-sessions/cs-1/close`, {
      method: "POST", headers: { ...HEADERS, cookie },
      body: JSON.stringify({ reason: "season over" })
    });
    assert.equal(closed.status, 200);
    assert.equal((await closed.json()).status, "ENDED");
    assert.match(calls.at(-1).url, /reason=season%20over/);
  });

  it("offers the farm's crops and named plots to the session context", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    const response = await fetch(`${appOrigin}/api/bff/context`, { headers: { cookie } });
    assert.equal(response.status, 200);
    const body = await response.json();
    const farmA = body.farms.find((row) => row.id === "farm-a");
    assert.equal(farmA.label, "North field");
    assert.equal(farmA.described, true);
    assert.deepEqual(farmA.plots.find((plot) => plot.id === "plot-1").label, "House 1");
    assert.equal(body.degraded, null);
    assert.deepEqual(body.crops.map((row) => row.id), ["tomato", "cucumber"]);
  });
});

describe("the application itself", () => {
  it("serves the shell for a real path, so a refresh works", async () => {
    const response = await fetch(`${appOrigin}/journeys`);
    assert.equal(response.status, 200);
    assert.match(await response.text(), /notebook/);
  });

  it("sets a content security policy that forbids third-party script", async () => {
    const response = await fetch(`${appOrigin}/`);
    const csp = response.headers.get("content-security-policy") ?? "";
    assert.match(csp, /default-src 'self'/);
    assert.match(csp, /frame-ancestors 'none'/);
    assert.doesNotMatch(csp, /unsafe-inline|unsafe-eval/);
  });
});

describe("the climate branch, forwarded and projected (UX-CP03-C)", () => {
  it("forwards run_climate_cycle with a concrete farm and plot", async () => {
    calls = [];
    const response = await withSession("/api/bff/journeys", {
      method: "POST",
      body: JSON.stringify({ environment: "greenhouse", scenario: "monitor_existing_crop",
                             crop: "tomato", stage: "fruiting", farm: "farm-a", plot: "plot-1",
                             run_climate_cycle: true })
    });
    assert.equal(response.status, 200);
    const sent = calls.find((call) => call.url === "/api/v1/workflow/evaluate");
    const body = JSON.parse(sent.body);
    assert.equal(body.run_climate_cycle, true);
    assert.equal(body.farm, "farm-a");
    assert.equal(body.plot, "plot-1");
  });

  it("carries the prediction, the rule outcome and the input limits back to the page", async () => {
    const response = await withSession("/api/bff/journeys", {
      method: "POST",
      body: JSON.stringify({ environment: "greenhouse", scenario: "monitor_existing_crop",
                             crop: "tomato", stage: "fruiting", farm: "farm-a", plot: "plot-1",
                             run_climate_cycle: true })
    });
    const body = await response.json();
    assert.equal(body.climate.requested, true);
    assert.equal(body.climate.status, "completed");
    assert.equal(body.climate.prediction.predictedTairC, 18.9);
    assert.equal(body.climate.prediction.method, "persistence_fallback");
    assert.equal(body.climate.rule3.status, "insufficient_data");
    assert.deepEqual(body.climate.rule3.missing, ["light"]);
    assert.equal(body.climate.inputCompatibility.physicalModelEligible, false);
    assert.equal(body.climate.safety.pump_command_sent, false);
    // The farm stated the controller's outcome on `decision.status`; the page shows that,
    // not a dash, because the farm did answer.
    assert.equal(body.climate.ventilation.status, "insufficient_data");
    assert.equal(body.climate.ventilation.executed, false);
  });

  it("keeps the indoor measurement and the outdoor context in separate blocks", async () => {
    const response = await withSession("/api/bff/journeys", {
      method: "POST",
      body: JSON.stringify({ environment: "greenhouse", scenario: "monitor_existing_crop",
                             crop: "tomato", farm: "farm-a", plot: "plot-1",
                             run_climate_cycle: true })
    });
    const body = await response.json();
    assert.equal(body.climate.indoor.airTairC, 18.7);
    assert.equal(body.climate.indoor.source, "climate_buffer");
    assert.equal(body.climate.outdoor.status, "missing");
    assert.equal(body.climate.outdoor.usableForScoring, false);
    // The provider's weather is never presented as an indoor measurement.
    assert.notEqual(body.climate.outdoor.status, body.climate.indoor.source);
  });

  it("keeps the farm's own words when it refuses a declaration the profile engine rejects",
     async () => {
    // The farm answers 422 with the engine's sentence ("Unknown growth stage …"); that
    // sentence is the only thing that tells a grower which field to change.
    const response = await withSession("/api/bff/journeys", {
      method: "POST",
      body: JSON.stringify({ environment: "greenhouse", scenario: "monitor_existing_crop",
                             crop: "tomato", stage: "flowering", farm: "farm-a", plot: "plot-1",
                             run_climate_cycle: true })
    });
    assert.equal(response.status, 422);
    const body = await response.json();
    assert.match(body.detail, /flowering/);
  });

  it("waits longer than a plain read for a journey, because a cycle loads the farm's model",
     async () => {
    // The first climate cycle after a restart loads the prediction model upstream; a fixed
    // 15 s cut would abandon a cycle the farm had already computed. Every other route keeps
    // the short window, so this is the only place a longer one is claimed.
    const long = createBff({ upstreamOrigin, distDir: dist, sessionTtlSeconds: 3600 });
    assert.equal(long.inspect().journeyTimeoutMs, 60_000);
    assert.ok(bff.inspect().journeyTimeoutMs >= 45_000);
  });

  it("does not claim a cycle ran when the page did not ask for one", async () => {
    const response = await withSession("/api/bff/journeys", {
      method: "POST",
      body: JSON.stringify({ environment: "greenhouse", scenario: "monitor_existing_crop",
                             crop: "tomato", farm: "farm-a", plot: "plot-1" })
    });
    const body = await response.json();
    assert.equal(body.climate.requested, false);
    assert.equal(body.climate.prediction, null);
  });
});

describe("the durable capture record and direct analysis (UX-CP04-B)", () => {
  let cookie;

  const signIn = async () => {
    const response = await fetch(`${appOrigin}/api/bff/session`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "x-notebook-request": "1",
                 Origin: appOrigin },
      body: JSON.stringify({ username: "operator-b", password: PASSWORD })
    });
    const header = response.headers.get("set-cookie") ?? "";
    return header.split(";")[0];
  };

  const form = ({ farm = "farm-a", plot = "plot-1", bytes = "frame-bytes",
                  name = "frame.jpg" } = {}) => {
    const data = new FormData();
    data.append("farm", farm);
    data.append("plot", plot);
    data.append("file", new Blob([bytes], { type: "image/jpeg" }), name);
    return data;
  };

  const post = (body) => fetch(`${appOrigin}/api/bff/analysis/direct`, {
    method: "POST", headers: { cookie, "x-notebook-request": "1", Origin: appOrigin },
    body
  });

  beforeEach(async () => {
    cookie = await signIn();
    calls.length = 0;
  });

  it("returns the scope's own durable captures, crop and digest included", async () => {
    const response = await fetch(
      `${appOrigin}/api/bff/captures?farm=farm-a&plot=plot-1`,
      { headers: { cookie, Origin: appOrigin } });
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.count, 2);
    assert.equal(body.physicalCaptureClaimed, false);
    const [bound, legacy] = body.captures;
    assert.equal(bound.crop, "tomato");
    assert.equal(bound.cropBindingState, "BOUND");
    assert.equal(bound.label, "Tomato___Septoria_leaf_spot");
    assert.equal(bound.confidenceUnit, "probability");
    assert.equal(bound.bytesSha256.length, 64);
    // a legacy capture is reported as unbound, never back-filled with today's crop
    assert.equal(legacy.crop, null);
    assert.equal(legacy.cropBindingState, "UNBOUND");
    assert.equal(legacy.label, null);
    // the upstream was asked for the scope that was named, and nothing wildcarded
    const asked = calls.find((call) => call.url.startsWith("/api/v1/captures/history"));
    assert.equal(asked.url, "/api/v1/captures/history?farm=farm-a&plot=plot-1");
  });

  it("refuses a wildcard scope before the farm is asked", async () => {
    for (const query of ["farm=*", "farm=farm-a&plot=*", "plot=plot-1"]) {
      const before = calls.length;
      const response = await fetch(`${appOrigin}/api/bff/captures?${query}`,
        { headers: { cookie, Origin: appOrigin } });
      assert.equal(response.status, 400, query);
      assert.equal(calls.length, before, "a wildcard scope must not reach the farm");
    }
  });

  it("answers with the crop and the environment the plot's records name", async () => {
    const response = await post(form());
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.kind, "direct");
    assert.equal(body.crop, "tomato");
    assert.equal(body.cropSource, "plot_crop_session");
    // UX-CP05 P0-4: the environment is the plot's, and the answer says where it came from.
    assert.equal(body.environment, "greenhouse");
    assert.equal(body.environmentSource, "plot_record");
    assert.equal(body.label, "Tomato___Septoria_leaf_spot");
    assert.equal(body.confidence, 0.570257);
    assert.equal(body.confidenceUnit, "probability");
    assert.equal(body.durableCapture, false);
    assert.equal(body.physicalCaptureClaimed, false);
    assert.equal(body.diagnosisConfirmed, false);
    assert.ok(Array.isArray(body.limitations) && body.limitations.length);
    // The browser chose neither the crop nor the setting: only the scope travelled.
    const forwarded = calls.find((call) => call.url === "/api/v1/captures/direct-analysis");
    assert.ok(forwarded, "the analysis boundary was called");
    assert.match(forwarded.contentType, /multipart\/form-data/);
    assert.match(forwarded.body, /name="farm"\r\n\r\nfarm-a/);
    assert.match(forwarded.body, /name="plot"\r\n\r\nplot-1/);
    assert.ok(!forwarded.body.includes('name="crop_type"'));
    assert.ok(!forwarded.body.includes('name="setting"'));
  });

  it("keeps the boundary's own refusal of a scope with no crop session", async () => {
    const absent = await post(form({ plot: "plot-2" }));
    assert.equal(absent.status, 422);
    const body = await absent.json();
    assert.equal(body.code, "CROP_IDENTITY_ABSENT");
    assert.match(body.detail, /no crop session covers/);
  });

  it("reports the model's own refusal instead of a label", async () => {
    const response = await post(form({ bytes: "needs-ultralytics" }));
    assert.equal(response.status, 503);
    const body = await response.json();
    assert.equal(body.code, "ModelUnavailable");
    assert.match(body.detail, /ultralytics==8\.4\.192/);
    assert.equal(body.label, undefined);
  });

  it("refuses a request that is not a multipart image upload", async () => {
    const before = calls.length;
    const response = await fetch(`${appOrigin}/api/bff/analysis/direct`, {
      method: "POST",
      headers: { cookie, "Content-Type": "application/json", "x-notebook-request": "1",
                 Origin: appOrigin },
      body: JSON.stringify({ farm: "farm-a", plot: "plot-1" })
    });
    assert.equal(response.status, 415);
    assert.equal(calls.length, before);
  });

  it("needs a session before either route answers", async () => {
    const record = await fetch(`${appOrigin}/api/bff/captures?farm=farm-a&plot=plot-1`,
      { headers: { Origin: appOrigin } });
    assert.equal(record.status, 401);
    const analysis = await fetch(`${appOrigin}/api/bff/analysis/direct`, {
      method: "POST", headers: { "x-notebook-request": "1", Origin: appOrigin },
      body: form()
    });
    assert.equal(analysis.status, 401);
  });
});

describe("the alert sweep (UX-CP04-C)", () => {
  let cookie;

  beforeEach(async () => {
    const response = await fetch(`${appOrigin}/api/bff/session`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "x-notebook-request": "1",
                 Origin: appOrigin },
      body: JSON.stringify({ username: "operator-b", password: PASSWORD })
    });
    cookie = (response.headers.get("set-cookie") ?? "").split(";")[0];
    calls.length = 0;
  });

  const sync = (body) => fetch(`${appOrigin}/api/bff/alerts/sync`, {
    method: "POST",
    headers: { cookie, "Content-Type": "application/json", "x-notebook-request": "1",
               Origin: appOrigin },
    body: JSON.stringify(body)
  });

  it("sweeps exactly the scope it was given and reports what was admitted", async () => {
    const response = await sync({ farm: "farm-a", plot: "plot-1" });
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.admittedCount, 1);
    assert.equal(body.skippedCount, 1);
    assert.equal(body.capturesConsidered, 3);
    assert.equal(body.delivery, "disabled");
    assert.equal(body.admitted[0].severity, "S1");
    assert.equal(body.admitted[0].sourceFamily, "g03.capture");
    const forwarded = calls.find((call) => call.url === "/api/v1/alerts/sync");
    assert.deepEqual(JSON.parse(forwarded.body), { farm: "farm-a", plot: "plot-1" });
  });

  it("counts the scheduler's records too, and a record that already had its alert is not new", async () => {
    const body = await (await sync({ farm: "farm-tasks" })).json();
    assert.equal(body.admittedCount, 2);
    assert.equal(body.knownCount, 1);
    assert.equal(body.skippedCount, 4);
    // one ended problem, one too old to raise now, and two that could not be used
    assert.equal(body.oldCount, 1);
    assert.equal(body.unreadCount, 2);
  });

  it("says that a check was incomplete when the scheduler's records could not be opened", async () => {
    const body = await (await sync({ farm: "farm-empty" })).json();
    assert.equal(body.admittedCount, 0);
    assert.equal(body.unreadCount, 2);
    assert.ok(!JSON.stringify(body).includes("G02_ROOT_MISSING"), "the farm's own reason stays on the farm's side");
  });

  it("counts no unread record on a farm that never set up scheduled photos", async () => {
    assert.equal((await (await sync({ farm: "farm-new" })).json()).unreadCount, 0);
  });

  it("refuses a wildcard or absent scope before the farm is asked", async () => {
    for (const body of [{}, { farm: "*" }, { farm: "farm-a", plot: "*" }, { plot: "plot-1" }]) {
      const before = calls.length;
      const response = await sync(body);
      assert.equal(response.status, 400, JSON.stringify(body));
      assert.equal(calls.length, before, "a wildcard sweep must not reach the farm");
    }
  });

  it("needs a session", async () => {
    const response = await fetch(`${appOrigin}/api/bff/alerts/sync`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "x-notebook-request": "1",
                 Origin: appOrigin },
      body: JSON.stringify({ farm: "farm-a" })
    });
    assert.equal(response.status, 401);
  });
});
