import test from "node:test";
import assert from "node:assert/strict";

import { CHANNEL_IDS, CHANNEL_DEFINITIONS, makeReading, formatReading, isPresent, QUALITY, PROVENANCE } from "../src/domain/channels.js";
import { JOURNEY_IDS, getJourney, parseJourneyId, assertJourneyId } from "../src/domain/journeys.js";
import { FORBIDDEN_CONVERSIONS, isForbiddenConversion, refuseConversion, unavailableDerived } from "../src/domain/derived.js";
import { IRRIGATION_STATES, VENT_WINDOW_STATES, CAMERA_STAGES, ALERT_LIFECYCLE, isIrrigationState } from "../src/domain/states.js";
import { orderTimeline, makeTimelineEntry, provenanceLabel } from "../src/state/timeline.js";

test("the channel vocabulary has exactly the fifteen documented channels", () => {
  assert.equal(CHANNEL_IDS.length, 15);
  assert.equal(new Set(CHANNEL_IDS).size, 15);
  for (const id of CHANNEL_IDS) assert.ok(CHANNEL_DEFINITIONS[id], `missing definition for ${id}`);
});

test("channel units and kinds match the repository vocabulary", () => {
  assert.equal(CHANNEL_DEFINITIONS.temperature.unit, "°C");
  assert.equal(CHANNEL_DEFINITIONS.humidity.unit, "%");
  assert.equal(CHANNEL_DEFINITIONS.soil_moisture.unit, "%VWC");
  assert.equal(CHANNEL_DEFINITIONS.soil_ec.unit, "mS/cm");
  assert.equal(CHANNEL_DEFINITIONS.illuminance.unit, "lux");
  assert.equal(CHANNEL_DEFINITIONS.raw_adc.kind, "integer");
  assert.equal(CHANNEL_DEFINITIONS.flow_pulses.kind, "integer");
  assert.equal(CHANNEL_DEFINITIONS.float_low.kind, "boolean");
  assert.equal(CHANNEL_DEFINITIONS.float_high.kind, "boolean");
});

test("missing readings carry no value and never become zero", () => {
  const missing = makeReading({ channel: "flow_pulses", value: null, quality: QUALITY.MISSING });
  assert.equal(missing.value, null);
  assert.equal(isPresent(missing), false);
  assert.equal(formatReading(missing), "—");
  assert.throws(() => makeReading({ channel: "flow_pulses", value: 0, quality: QUALITY.MISSING }), /must not carry a value/);
});

test("invalid and conflicting readings keep their value for inspection", () => {
  const invalid = makeReading({ channel: "soil_moisture", value: 148, quality: QUALITY.INVALID });
  assert.equal(invalid.value, 148);
  const conflict = makeReading({ channel: "temperature", value: 25.4, quality: QUALITY.CONFLICT });
  assert.equal(conflict.value, 25.4);
  assert.equal(formatReading(invalid), "148.0 %VWC");
});

test("synthetic provenance is explicit and defaults to true for fixtures", () => {
  const reading = makeReading({ channel: "temperature", value: 21.5 });
  assert.equal(reading.provenance, PROVENANCE.SYNTHETIC);
  assert.equal(reading.synthetic, true);
  const device = makeReading({ channel: "temperature", value: 21.5, provenance: PROVENANCE.DEVICE });
  assert.equal(device.synthetic, false);
});

test("unknown channels are rejected", () => {
  assert.throws(() => makeReading({ channel: "co2_ppm", value: 412 }));
});

test("exactly six canonical journeys exist and parse", () => {
  assert.equal(JOURNEY_IDS.length, 6);
  for (const id of JOURNEY_IDS) {
    const parsed = parseJourneyId(id);
    assert.ok(parsed);
    assert.equal(getJourney(id).actuation, "none");
  }
  assert.equal(parseJourneyId("greenhouse:plant_selected_crop").environment, "greenhouse");
  assert.equal(parseJourneyId("nope"), null);
  assert.throws(() => assertJourneyId("open_field:plant_selected_crop:extra"));
});

test("the four refused conversions are refused, not approximated", () => {
  for (const entry of FORBIDDEN_CONVERSIONS) {
    assert.equal(isForbiddenConversion(entry.id), true);
    assert.throws(() => refuseConversion(entry.id), /refused conversion/);
    const unavailable = unavailableDerived(entry.id);
    assert.equal(unavailable.available, false);
  }
  assert.equal(isForbiddenConversion("temperature"), false);
  assert.equal(refuseConversion("temperature"), null);
});

test("domain vocabularies are closed", () => {
  assert.deepEqual(IRRIGATION_STATES, ["desired", "authorized", "acknowledged", "running", "confirmed", "unknown", "expired", "blocked"]);
  assert.equal(VENT_WINDOW_STATES.includes("open"), true);
  assert.equal(CAMERA_STAGES.length, 8);
  assert.equal(ALERT_LIFECYCLE.includes("duplicate"), true);
  assert.equal(isIrrigationState("confirmed"), true);
  assert.equal(isIrrigationState("delivered"), false);
});

test("timeline ordering preserves ties and states its limitation", () => {
  const entries = [
    makeTimelineEntry({ id: "b", at: "2026-12-12T09:10:02Z", kind: "commanded", label: "command" }),
    makeTimelineEntry({ id: "a", at: "2026-12-12T09:10:01Z", kind: "requested", label: "request" }),
    makeTimelineEntry({ id: "c", at: "2026-12-12T09:10:02Z", kind: "ack", label: "ack" })
  ];
  const ordered = orderTimeline(entries);
  assert.deepEqual(ordered.entries.map((entry) => entry.id), ["a", "b", "c"]);
  assert.equal(ordered.tied.length, 1);
  assert.match(ordered.limitation, /not a complete or authoritative/);
  assert.equal(provenanceLabel("synthetic"), "synthetic fixture");
});
