import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "..");
const DOCS = path.resolve(ROOT, "..", "docs", "M3", "parallel", "P3-engineering-gui");
const readJson = (relative) => JSON.parse(fs.readFileSync(path.join(DOCS, relative), "utf8"));

import { PAGE_ORDER, rendererFor } from "../src/pages/index.js";
import { SCENARIOS } from "../src/fixtures/scenarios.js";
import { IRRIGATION_FIXTURES, WINDOW_PAIR_FIXTURES, CAMERA_FIXTURES, ALERT_FIXTURES, RECOVERY_FIXTURE } from "../src/fixtures/operations.js";
import { edgeCaseReadings, freshnessOf, nominalReadings } from "../src/fixtures/channels.js";
import { IRRIGATION_STATES, ALERT_LIFECYCLE } from "../src/domain/states.js";

test("page contracts cover exactly the nine rendered pages", () => {
  const contracts = readJson("UI_PAGE_CONTRACTS.json");
  assert.equal(contracts.pages.length, 9);
  assert.deepEqual(contracts.pages.map((page) => page.id).sort(), [...PAGE_ORDER].sort());
  for (const page of contracts.pages) {
    assert.equal(typeof page.purpose, "string");
    assert.equal(typeof page.layout, "string");
    assert.ok(page.navigation);
    assert.ok(Array.isArray(page.feature_ids) && page.feature_ids.length > 0);
    assert.ok(page.data_source);
    assert.ok(page.states);
    assert.ok(Array.isArray(page.synthetic_labels));
    assert.ok(Array.isArray(page.tests));
    assert.equal(typeof rendererFor(page.id), "function");
  }
});

test("every page contract names a renderer that exists", () => {
  for (const id of PAGE_ORDER) {
    assert.equal(typeof rendererFor(id), "function", `no renderer for ${id}`);
  }
});

test("fixture contract journey mapping matches the implemented scenarios", () => {
  const contract = readJson("SCENARIO_FIXTURE_CONTRACT.json");
  assert.equal(contract.journey_scenarios.count, 6);
  for (const scenario of SCENARIOS) {
    const mapping = contract.journey_scenarios.mapping[scenario.id];
    assert.equal(mapping, scenario.journeyId);
    assert.equal(scenario.actuation, contract.journey_scenarios.actuation);
  }
});

test("fixture contract quality coverage is realised by the fixtures", () => {
  const contract = readJson("SCENARIO_FIXTURE_CONTRACT.json");
  const readings = edgeCaseReadings();
  const expectations = {
    nominal: nominalReadings().length === 15,
    missing: readings.some((r) => r.quality === "missing" && r.value === null),
    stale: readings.some((r) => freshnessOf(r) === "stale"),
    invalid: readings.some((r) => r.quality === "invalid"),
    conflict: readings.some((r) => r.quality === "conflict")
  };
  for (const entry of contract.quality_coverage) {
    assert.equal(expectations[entry.case], true, `contract case ${entry.case} is not realised`);
  }
});

test("fixture contract domain coverage matches the fixtures", () => {
  const contract = readJson("SCENARIO_FIXTURE_CONTRACT.json");
  const states = new Set();
  for (const fixture of Object.values(IRRIGATION_FIXTURES)) {
    states.add(fixture.state);
    for (const step of fixture.history) states.add(step.state);
  }
  for (const state of contract.domain_fixtures.irrigation.states_covered) {
    assert.ok(states.has(state), `irrigation state ${state} not covered`);
  }
  assert.equal(contract.domain_fixtures.ventilation_windows.pairs.length, Object.keys(WINDOW_PAIR_FIXTURES).length);
  for (const variant of contract.domain_fixtures.camera.variants) {
    assert.ok(CAMERA_FIXTURES[variant], `camera variant ${variant} missing`);
  }
  const alertStates = new Set(ALERT_FIXTURES.sequence.map((alert) => alert.lifecycle));
  for (const state of contract.domain_fixtures.alerts.lifecycle_covered) {
    assert.ok(alertStates.has(state), `alert state ${state} not covered`);
  }
  assert.deepEqual(RECOVERY_FIXTURE.sequence.map((step) => step.phase), contract.domain_fixtures.recovery.phases);
  assert.ok(IRRIGATION_STATES.length >= contract.domain_fixtures.irrigation.states_covered.length);
  assert.ok(ALERT_LIFECYCLE.length >= contract.domain_fixtures.alerts.lifecycle_covered.length);
});
