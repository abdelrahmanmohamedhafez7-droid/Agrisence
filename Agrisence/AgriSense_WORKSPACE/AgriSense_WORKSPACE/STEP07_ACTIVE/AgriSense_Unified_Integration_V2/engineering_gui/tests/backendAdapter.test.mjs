/**
 * GC-M4-B05 — backend adapter controls.
 *
 * A fake fetch stands in for the proxy so the *rules* can be checked without a server:
 * no fallback, no client-side authority, no invented measurement, no credential in the
 * browser, and a read-only profile that cannot write.
 */
import test from "node:test";
import assert from "node:assert/strict";

import { BackendSource, syntheticWindow, MODEL_FEATURES } from "../src/api/backendAdapter.js";

const SNAPSHOT_ROUTES = {
  "/api/v1/health": { status: "ok", buffered_readings: 2, readings_required: 6, models_loaded: false, actuation_enabled: false },
  "/api/v1/g01/me": { user_id: "usr-1", session_id: "ses-1", roles: ["OWNER"], memberships: [{ farm: "*", plot: null, role: "OWNER" }] },
  "/api/v1/g01/audit": { chain_valid: true, entries: [{ seq: 1, at: 1797701084, action: "identity.bootstrap_owner", outcome: "allowed", target: "usr-1" }] },
  "/api/v1/config": { features: MODEL_FEATURES, required_readings: 6 },
  "/api/v1/models/registry": { model_version: "1.2.3", input_contract: { features: MODEL_FEATURES, number_of_readings: 6 } },
  "/api/v1/models/crops": { crops: [{ id: "tomato", enabled: true, pipeline: "p" }, { id: "cucumber", enabled: true }] },
  "/api/v1/components": { authoritative_core_rules: { active: {} } },
  "/api/v1/integration/status": { canonical_core: "team_v1.2.4", disease_source: "v1.5" },
  "/api/v1/sensors/registry": { schema_version: "1.0.0" },
  "/api/v1/iot/status": { mode: "disabled", connected: false },
  "/api/v1/irrigation/state?crop=tomato&farm=Riverside&plot=p1": { state: null, persisted: false },
  "/api/v1/pump-simulation/operations": { operations: [], count: 0 },
  "/api/v1/vent-simulation/state?farm=Riverside&plot=p1": { status: "read", state: null }
};

function fakeFetch({ fail = null, override = {} } = {}) {
  const calls = [];
  const impl = async (url) => {
    calls.push(url);
    if (fail && fail(url)) return { ok: false, status: 401, text: async () => JSON.stringify({ detail: "a bearer session token is required" }) };
    const body = override[url] ?? SNAPSHOT_ROUTES[url];
    if (body === undefined) {
      return { ok: false, status: 404, text: async () => JSON.stringify({ detail: `unmapped ${url}` }) };
    }
    return { ok: true, status: 200, text: async () => JSON.stringify(body) };
  };
  impl.calls = calls;
  return impl;
}

test("a snapshot is assembled from the backend and carries its provenance", async () => {
  const fetchImpl = fakeFetch();
  const source = new BackendSource({ fetchImpl, profile: "SIMULATION" });
  const snapshot = await source.getSnapshot();
  assert.equal(snapshot.source, "SIMULATION");
  assert.equal(snapshot.provenance, "backend");
  assert.equal(snapshot.readOnly, false);
  assert.equal(snapshot.journeys.length, 6);
  assert.equal(snapshot.registry.crops.length, 2);
  assert.equal(snapshot.backend.identity.roles[0], "OWNER");
  assert.ok(snapshot.backend.endpoints.every((entry) => entry.includes("/api/v1/")));
  assert.ok(fetchImpl.calls.length >= 10);
  for (const call of fetchImpl.calls) assert.ok(call.startsWith("/api/"), `not same-origin: ${call}`);
});

test("a backend failure is an error in this profile, never a fixture fallback", async () => {
  const source = new BackendSource({
    fetchImpl: fakeFetch({ fail: (url) => url.includes("/api/v1/g01/me") }),
    profile: "SIMULATION"
  });
  await assert.rejects(() => source.getSnapshot(), /a bearer session token is required/);
});

test("an unreachable backend is named as such", async () => {
  const source = new BackendSource({
    fetchImpl: async () => { throw new Error("ECONNREFUSED"); },
    profile: "SIMULATION"
  });
  await assert.rejects(() => source.getSnapshot(), /backend unreachable/);
});

test("the read-only profile refuses every write before it is sent", async () => {
  const fetchImpl = fakeFetch();
  const source = new BackendSource({ fetchImpl, profile: "HARDWARE_MONITORING" });
  await assert.rejects(() => source.ingestWindow({ farm: "Riverside", plot: "p1" }), /read-only/);
  await assert.rejects(() => source.evaluateJourney("open_field:recommend_crop", {}), /read-only/);
  assert.equal(fetchImpl.calls.length, 0, "no request may leave a read-only profile");
});

test("the synthetic window is six readings of the ten trained features, all labelled", () => {
  const window = syntheticWindow({ Tair: 30 });
  assert.equal(window.length, 6);
  for (const reading of window) {
    assert.deepEqual(Object.keys(reading.features).sort(), [...MODEL_FEATURES].sort());
    assert.equal(reading.synthetic, true);
    for (const value of Object.values(reading.features)) assert.equal(Number.isFinite(value), true);
  }
  assert.equal(window[0].features.Tair, 30, "an operator value wins over the default");
  const times = window.map((entry) => Date.parse(entry.timestamp));
  for (let index = 1; index < times.length; index += 1) {
    assert.equal(times[index] - times[index - 1], 300_000, "five-minute spacing, as the contract requires");
  }
});

test("sensor readings never invent a value for an unmeasurable channel", async () => {
  const source = new BackendSource({ fetchImpl: fakeFetch(), profile: "SIMULATION" });
  const readings = source.syntheticReadings({ quality: "missing" });
  for (const reading of readings) {
    assert.equal(reading.value, null);
    assert.equal(reading.quality, "missing");
  }
  const declared = source.syntheticReadings();
  for (const reading of declared) {
    assert.equal(reading.synthetic, true);
    assert.match(reading.note, /not a measurement/);
  }
});

test("the journey view carries no fixture record to mistake for a result", () => {
  const source = new BackendSource({ fetchImpl: fakeFetch(), profile: "SIMULATION" });
  const view = source.getSnapshotFor("greenhouse:monitor_existing_crop");
  assert.equal(view.actuation, "none");
  assert.equal(view.readings.length, 0);
  assert.equal(view.windows.length, 0);
  assert.equal(view.crop, null);
  assert.equal(view.backendBacked, true);
});

test("the adapter exposes no credential in anything it returns", async () => {
  const source = new BackendSource({ fetchImpl: fakeFetch(), profile: "SIMULATION" });
  const snapshot = await source.getSnapshot();
  const text = JSON.stringify(snapshot);
  assert.ok(!/session_token|bearer|password|adapter_token/i.test(text));
});

test("an evaluate call posts the canonical request and reports the refusal verbatim", async () => {
  const calls = [];
  const fetchImpl = async (url, init) => {
    calls.push({ url, init });
    return { ok: false, status: 422, text: async () => JSON.stringify({ detail: "a soil object is required" }) };
  };
  const source = new BackendSource({ fetchImpl, profile: "SIMULATION" });
  // A contract refusal is a *result* the operator must see, not a transport failure.
  const refused = await source.evaluateJourney("open_field:plant_selected_crop", { crop: "tomato" });
  assert.equal(refused.status, 422);
  assert.equal(refused.result.detail, "a soil object is required");
  assert.equal(calls[0].url, "/api/v1/workflow/evaluate");
  assert.equal(calls[0].init.method, "POST");
  const sent = JSON.parse(calls[0].init.body);
  assert.equal(sent.environment, "open_field");
  assert.equal(sent.crop, "tomato");
});
