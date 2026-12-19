import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { seriesFor, seriesLength, SERIES_TIMESTAMPS } from "../src/fixtures/channels.js";
import { CHANNEL_IDS } from "../src/domain/channels.js";
import { createMockSource } from "../src/api/mockAdapter.js";
import { SENSOR_SCENARIOS, readingsForScenario, valueTextFor } from "../src/pages/sensors.js";
import { JOURNEY_CONTRACTS } from "../src/domain/journeyContract.js";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "..");
const read = (relative) => fs.readFileSync(path.join(ROOT, relative), "utf8");

test("every channel has a deterministic synthetic series with preserved gaps", () => {
  assert.ok(seriesLength() > 1);
  assert.equal(SERIES_TIMESTAMPS.length, seriesLength());
  for (const channel of CHANNEL_IDS) {
    const series = seriesFor(channel);
    assert.equal(series.length, seriesLength(), `${channel} series length`);
    for (const point of series) {
      assert.equal(typeof point.at, "string");
      assert.equal(point.synthetic, true);
    }
  }
  const pulseGaps = seriesFor("flow_pulses").filter((point) => point.value === null);
  assert.ok(pulseGaps.length >= 1, "flow_pulses must expose at least one genuine gap");
  const lightGaps = seriesFor("illuminance").filter((point) => point.value === null);
  assert.ok(lightGaps.length >= 1, "illuminance must expose at least one genuine gap");
});

test("series gaps are missing, never zero", () => {
  for (const channel of ["flow_pulses", "illuminance", "raw_adc"]) {
    for (const point of seriesFor(channel)) {
      if (point.value === null) assert.equal(point.quality, "missing");
      else assert.notEqual(point.value, 0);
    }
  }
});

test("every sensor scenario keeps all fifteen channel identities", () => {
  const snapshot = createMockSource().getSnapshot();
  assert.equal(SENSOR_SCENARIOS.length, 6);
  for (const scenario of SENSOR_SCENARIOS) {
    const readings = readingsForScenario(snapshot, scenario.id);
    assert.equal(new Set(readings.map((entry) => entry.channel)).size, 15, `${scenario.id} lost a channel`);
    assert.equal(readings.length, 15);
  }
  const missing = readingsForScenario(snapshot, "missing").find((entry) => entry.channel === "flow_pulses");
  assert.equal(missing.value, null);
  assert.equal(missing.quality, "missing");
  const stale = readingsForScenario(snapshot, "stale").find((entry) => entry.channel === "float_high");
  assert.equal(stale.value, true);
  assert.equal(stale.quality, "good");
  assert.notEqual(stale.timestamp, snapshot.nominalReadings.find((entry) => entry.channel === "float_high").timestamp);
  const invalid = readingsForScenario(snapshot, "invalid").find((entry) => entry.channel === "soil_moisture");
  assert.equal(invalid.quality, "invalid");
  const fault = readingsForScenario(snapshot, "fault").find((entry) => entry.channel === "float_low");
  assert.equal(fault.value, null);
  assert.equal(fault.quality, "unknown");
  const conflict = readingsForScenario(snapshot, "conflicting").find((entry) => entry.channel === "temperature");
  assert.equal(conflict.quality, "conflict");
  assert.equal(readingsForScenario(snapshot, "unknown").length, 15);
});

test("value formatting preserves zero and false without inventing a value", () => {
  assert.equal(valueTextFor({ value: 0, unit: "count" }), "0");
  assert.equal(valueTextFor({ value: false, unit: "boolean" }), "false");
  assert.equal(valueTextFor({ value: true, unit: "boolean" }), "true");
  assert.equal(valueTextFor({ value: null, unit: "%" }), "—");
  assert.equal(valueTextFor({ value: undefined, unit: "%" }), "—");
  assert.equal(valueTextFor({ value: 24.6, unit: "°C" }), "24.6 °C");
});

test("each journey declares a source-backed contract", () => {
  const ids = ["open_field:plant_selected_crop", "open_field:recommend_crop", "open_field:monitor_existing_crop",
    "greenhouse:plant_selected_crop", "greenhouse:recommend_crop", "greenhouse:monitor_existing_crop"];
  for (const id of ids) {
    const contract = JOURNEY_CONTRACTS[id];
    assert.ok(contract, `missing contract for ${id}`);
    assert.ok(contract.requiredInputs.every((item) => typeof item === "string"));
    assert.ok(contract.unavailableInputs.length > 0, `${id} must state what it cannot execute`);
    assert.ok(contract.restriction.length > 0);
    assert.ok(contract.components.length > 0);
  }
  // Ranked-alternative journeys must not require a crop unless their contract does.
  assert.deepEqual(JOURNEY_CONTRACTS["open_field:recommend_crop"].requiredInputs, []);
  assert.deepEqual(JOURNEY_CONTRACTS["greenhouse:recommend_crop"].requiredInputs, []);
});

test("the mock registry exposes R1–R5 as descriptions, not executions", () => {
  const snapshot = createMockSource().getSnapshot();
  assert.equal(snapshot.registry.ruleFamilies.length, 5);
  for (const rule of snapshot.registry.ruleFamilies) {
    assert.equal(rule.execution, "not_performed");
    assert.equal(typeof rule.description, "string");
  }
});

test("the sensor studio exposes local synthetic input and series charts", () => {
  const source = read("src/pages/sensors.js");
  assert.match(source, /Local synthetic input/);
  assert.match(source, /onSetOverride/);
  assert.match(source, /onResetOverrides/);
  assert.match(source, /seriesFor\(selected\.channel\)/);
  assert.match(source, /hatched segments are preserved gaps/);
  assert.match(source, /Number\.isFinite\(parsed\)/);
});

test("journey editing cannot fabricate a fixture result", () => {
  const source = read("src/pages/journeys.js");
  assert.match(source, /NO_CORRESPONDING_FIXTURE_RESULT/);
  assert.match(source, /Required input missing/);
  assert.match(source, /onJourneyDraft/);
  assert.match(source, /request issued by selection/);
});

test("diagnostics distinguish configured from loaded and executed", () => {
  // GC-M4-B05 replaced the P3 wording: the page now reads the backend's registry live,
  // so "not performed" would be false and "Loaded in this shell" was never the right
  // question. The invariant the old test protected is kept and tightened: the page must
  // separate configured identities from loaded state, name the boundary it reads, and
  // still refuse to execute or simulate a rule.
  const source = read("src/pages/diagnostics.js");
  assert.match(source, /R1–R5 provenance/);
  assert.match(source, /Configured versus loaded/);
  assert.match(source, /\/api\/v1\/integration\/status/);
  assert.match(source, /models_loaded/);
  assert.match(source, /holds no rule table, threshold, conversion or ranking function/);
  assert.doesNotMatch(source, /executes R1|runs the rule engine|rule result computed/);
});

test("the overview reports the selected journey and its operation records", () => {
  const source = read("src/pages/overview.js");
  assert.match(source, /Current journey/);
  assert.match(source, /timelineList\(ctx\.scenario\.timeline\)/);
  assert.match(source, /request issued by selection/);
});
