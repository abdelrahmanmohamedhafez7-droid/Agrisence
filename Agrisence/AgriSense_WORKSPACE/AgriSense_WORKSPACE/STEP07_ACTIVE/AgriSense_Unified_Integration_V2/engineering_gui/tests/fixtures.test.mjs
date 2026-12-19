import test from "node:test";
import assert from "node:assert/strict";

import { SCENARIOS, SCENARIO_BY_JOURNEY, scenarioForJourney } from "../src/fixtures/scenarios.js";
import { nominalReadings, edgeCaseReadings, missingChannels, freshnessOf, FIXTURE_AS_OF } from "../src/fixtures/channels.js";
import { IRRIGATION_FIXTURES, WINDOW_PAIR_FIXTURES, summariseWindowPair, CAMERA_FIXTURES, ALERT_FIXTURES, latestLifecycle, dedupeAlerts, summariseAlertRecords, RECOVERY_FIXTURE } from "../src/fixtures/operations.js";
import { JOURNEY_IDS } from "../src/domain/journeys.js";
import { IRRIGATION_STATES, ALERT_LIFECYCLE, CAMERA_BUFFER_KINDS } from "../src/domain/states.js";

test("all six journeys have exactly one fixture scenario", () => {
  assert.equal(SCENARIOS.length, 6);
  for (const journeyId of JOURNEY_IDS) {
    const scenario = scenarioForJourney(journeyId);
    assert.ok(scenario, `missing scenario for ${journeyId}`);
    assert.equal(scenario.journeyId, journeyId);
    assert.equal(scenario.actuation, "none");
  }
  assert.equal(SCENARIO_BY_JOURNEY[JOURNEY_IDS[0]], SCENARIOS[0]);
});

test("every scenario states that it issues no request", () => {
  for (const scenario of SCENARIOS) {
    assert.equal(scenario.actuation, "none");
    assert.ok(Array.isArray(scenario.timeline));
  }
});

test("nominal fixtures cover all fifteen channels with values", () => {
  const readings = nominalReadings();
  assert.equal(readings.length, 15);
  assert.equal(new Set(readings.map((r) => r.channel)).size, 15);
  for (const reading of readings) assert.notEqual(reading.value, null);
});

test("edge-case fixtures exercise missing, stale, invalid and conflicting data", () => {
  const readings = edgeCaseReadings();
  assert.ok(readings.some((r) => r.quality === "missing" && r.value === null));
  assert.ok(readings.some((r) => freshnessOf(r, FIXTURE_AS_OF) === "stale"));
  assert.ok(readings.some((r) => r.quality === "invalid" && r.value !== null));
  assert.ok(readings.some((r) => r.quality === "conflict"));
  assert.equal(freshnessOf({ ...readings.find((r) => r.quality === "good") }, FIXTURE_AS_OF), "fresh");
});

test("missing channels are reported as missing rather than zero", () => {
  const readings = nominalReadings().filter((r) => r.channel !== "pressure");
  const missing = missingChannels(readings);
  assert.deepEqual(missing, ["pressure"]);
});

test("the irrigation fixtures cover every lifecycle state", () => {
  const states = new Set();
  for (const fixture of Object.values(IRRIGATION_FIXTURES)) {
    states.add(fixture.state);
    for (const step of fixture.history) states.add(step.state);
  }
  for (const state of IRRIGATION_STATES) assert.ok(states.has(state), `no fixture reaches ${state}`);
});

test("water accounting never collapses reserved, delivered and uncertain", () => {
  const acknowledged = IRRIGATION_FIXTURES.completed;
  assert.deepEqual(Object.keys(acknowledged.water).sort(), ["deliveredMl", "reservedMl", "uncertainMl"]);
  assert.equal(IRRIGATION_FIXTURES.unknown.water.deliveredMl, null);
  assert.equal(IRRIGATION_FIXTURES.unknown.water.uncertainMl, 1500);
  assert.equal(IRRIGATION_FIXTURES.blocked.commandId, null);
});

test("window outcomes stay independent and never aggregate to success", () => {
  const pair = WINDOW_PAIR_FIXTURES.independent_failure;
  assert.equal(pair.length, 2);
  assert.notEqual(pair[0].id, pair[1].id);
  const summary = summariseWindowPair(pair);
  assert.equal(summary.successes, 1);
  assert.equal(summary.faults, 1);
  assert.equal(summary.aggregateSuccess, false);
  assert.equal(summariseWindowPair([pair[0]]).aggregateSuccess, false);
});

test("camera fixtures distinguish image, non-image buffer and unavailable capture", () => {
  assert.equal(CAMERA_FIXTURES.nonImageBuffer.buffer.kind, CAMERA_BUFFER_KINDS.NON_IMAGE);
  assert.equal(CAMERA_FIXTURES.nonImageBuffer.imageReceipt, null);
  assert.equal(CAMERA_FIXTURES.imageReceivedNoDiagnosis.imageReceipt.contentType, "image/jpeg");
  assert.equal(CAMERA_FIXTURES.imageReceivedNoDiagnosis.diagnosis, null);
  assert.equal(CAMERA_FIXTURES.unavailable.captureBlocker, "CAPTURE_ADMISSION_BLOCKER");
  assert.equal(CAMERA_FIXTURES.heartbeatOnly.captureRequest, null);
});

test("alerts cover every lifecycle state including duplicate and unknown/offline", () => {
  const states = new Set(ALERT_FIXTURES.sequence.map((alert) => alert.lifecycle));
  for (const state of ALERT_LIFECYCLE) assert.ok(states.has(state), `no alert reaches ${state}`);
});

test("duplicate alert records are counted, not merged", () => {
  const alerts = ALERT_FIXTURES.sequence;
  const deduped = dedupeAlerts(alerts);
  assert.equal(deduped.get("alert-00021").length, 5);
  const summary = summariseAlertRecords(alerts);
  assert.equal(summary.records, alerts.length);
  assert.equal(summary.trueDuplicateRecords, 0, "the duplicate lifecycle is a distinct state, not a repeated record");
  assert.equal(summary.lifecycleTransitions, 4);
  assert.equal(summary.distinctLifecycleStates, 7);
  assert.equal(latestLifecycle(alerts).size, 3);
});

test("severity provenance is explicit for every alert", () => {
  for (const alert of ALERT_FIXTURES.sequence) {
    assert.ok(alert.severitySource === "synthetic" || alert.severitySource === "reported");
  }
});

test("recovery never invents values on reconnect", () => {
  assert.equal(RECOVERY_FIXTURE.staleOnDisconnect, true);
  assert.equal(RECOVERY_FIXTURE.inventedValuesOnReconnect, false);
  assert.deepEqual(RECOVERY_FIXTURE.sequence.map((step) => step.phase), ["connected", "disconnected", "stale", "reconnected", "resynced"]);
});
