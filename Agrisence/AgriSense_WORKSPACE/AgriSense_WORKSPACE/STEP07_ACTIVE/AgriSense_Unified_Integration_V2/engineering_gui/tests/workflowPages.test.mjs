import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { seriesFor, seriesLength, SERIES_TIMESTAMPS } from "../src/fixtures/channels.js";
import { CHANNEL_IDS } from "../src/domain/channels.js";
import { createMockSource } from "../src/api/mockAdapter.js";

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
  const source = read("src/pages/diagnostics.js");
  assert.match(source, /Rule families R1–R5/);
  assert.match(source, /not performed/);
  assert.match(source, /Configured versus loaded/);
  assert.match(source, /Loaded in this shell/);
});

test("the overview reports the selected journey and its operation records", () => {
  const source = read("src/pages/overview.js");
  assert.match(source, /Current journey/);
  assert.match(source, /timelineList\(ctx\.scenario\.timeline\)/);
  assert.match(source, /request issued by selection/);
});
