import test from "node:test";
import assert from "node:assert/strict";

import { buildExportPayload, exportFile, flattenExport, protectCsvCell, toCsv, toJson } from "../src/export.js";
import { buildViewState, MATCH_STATUS } from "../src/viewState.js";
import { IRRIGATION_FIXTURES, WINDOW_PAIR_FIXTURES, CAMERA_FIXTURES, ALERT_FIXTURES } from "../src/fixtures/operations.js";

const SNAPSHOT = Object.freeze({
  source: "MOCK",
  bundleId: "agrisense-mock-bundle-v1",
  asOf: "2026-12-12T09:15:05Z",
  provenance: "synthetic",
  networkCalls: 0,
  irrigation: IRRIGATION_FIXTURES,
  windowPairs: WINDOW_PAIR_FIXTURES,
  camera: CAMERA_FIXTURES,
  alerts: ALERT_FIXTURES
});

const SCENARIO = Object.freeze({
  id: "j1-open-field-plant",
  journeyId: "open_field:plant_selected_crop",
  actuation: "none",
  crop: Object.freeze({ id: "tomato" }),
  model: Object.freeze({ id: "crop-router/tomato", status: "configured" }),
  readings: Object.freeze([]),
  windows: Object.freeze([]),
  alerts: Object.freeze([])
});

function context(overrides = {}) {
  return {
    snapshot: SNAPSHOT,
    scenario: SCENARIO,
    journeyId: SCENARIO.journeyId,
    journeyDraft: Object.freeze({ cropId: "tomato", note: "" }),
    sensorScenario: "nominal",
    overrides: Object.freeze({}),
    irrigationVariant: "completed",
    windowVariant: "both_nominal",
    cameraVariant: "unavailable",
    alertVariant: "sequence",
    alerts: ALERT_FIXTURES.sequence,
    ...overrides
  };
}

test("the payload carries identity, view state and synthetic markers", () => {
  const payload = buildExportPayload(context());
  assert.equal(payload.schema, "agrisense.workspace-export/v1");
  assert.equal(payload.sourceProfile, "MOCK");
  assert.equal(payload.subject.bundleId, "agrisense-mock-bundle-v1");
  assert.equal(payload.syntheticMarker, true);
  assert.equal(payload.generator.synthetic, true);
  assert.equal(payload.fixture.matchStatus, MATCH_STATUS.MATCHED);
  assert.equal(payload.fixture.matchingOutcome.available, true);
  assert.equal(payload.fixture.matchingOutcome.evaluated, false);
  assert.equal(payload.fixture.localEdits.length, 0);
  assert.equal(payload.sensor.scenario, "nominal");
  assert.equal(payload.operational.irrigationVariant, "completed");
  assert.equal(payload.capabilityLabels.readOnlyBackend, "disabled");
});

test("an unmatched crop never exports a matching outcome", () => {
  const payload = buildExportPayload(context({ journeyDraft: Object.freeze({ cropId: "cucumber", note: "" }) }));
  assert.equal(payload.fixture.matchStatus, MATCH_STATUS.MISMATCH);
  assert.equal(payload.fixture.matchingOutcome, null);
  assert.equal(payload.fixture.baseline.crop, "tomato");
});

test("a missing required crop is reported as missing, not as matched", () => {
  const payload = buildExportPayload(context({ journeyDraft: Object.freeze({ cropId: "", note: "" }) }));
  assert.equal(payload.fixture.matchStatus, MATCH_STATUS.MISSING);
  assert.equal(payload.fixture.matchingOutcome, null);
  assert.ok(payload.fixture.matchReason.includes("requires a crop"));
});

test("the payload excludes credentials, tokens, private paths and free-text notes", () => {
  const payload = buildExportPayload(context({ journeyDraft: Object.freeze({ cropId: "tomato", note: "PRIVATE_MARKER_DO_NOT_EXPORT" }) }));
  const json = toJson(payload);
  assert.doesNotMatch(json, /token/i);
  assert.doesNotMatch(json, /password/i);
  assert.doesNotMatch(json, /\/home\//);
  assert.doesNotMatch(json, /serve\.mjs/);
  assert.doesNotMatch(json, /PRIVATE_MARKER_DO_NOT_EXPORT/);
  assert.equal(payload.journey.freeTextNoteExcluded, true);
  assert.equal("note" in payload.journey, false);
});

test("null, zero and false survive serialization as distinct values", () => {
  const payload = buildExportPayload(context({ overrides: Object.freeze({ temperature: 0, float_low: false, flow_pulses: null }) }));
  const values = payload.sensor.overrides.map((entry) => [entry.channel, entry.value]);
  assert.deepEqual(values, [["temperature", 0], ["float_low", false], ["flow_pulses", null]]);
  const json = toJson(payload);
  assert.ok(json.includes('"channel": "temperature"'));
  assert.ok(json.includes('"value": 0'));
  assert.ok(json.includes('"value": false'));
  assert.ok(json.includes('"value": null'));
});

test("a local sensor edit never turns the fixture baseline into an evaluation", () => {
  const payload = buildExportPayload(context({ overrides: Object.freeze({ temperature: 0 }) }));
  assert.equal(payload.fixture.matchStatus, MATCH_STATUS.MATCHED);
  assert.equal(payload.fixture.matchingOutcome.available, true);
  assert.equal(payload.fixture.matchingOutcome.evaluated, false);
  assert.equal(payload.fixture.localEdits.length, 1);
  assert.equal(payload.fixture.localEdits[0].channel, "temperature");
  assert.equal(payload.sensor.overrides[0].value, 0);
  assert.equal(payload.fixture.baseline.readings, 0);
});

test("CSV quoting survives commas, quotation marks and line breaks", () => {
  const payload = buildExportPayload(context({ overrides: Object.freeze({ temperature: 'a,"b"' }) }));
  const csv = toCsv(payload);
  assert.ok(csv.startsWith("section,key,value,type\r\n"));
  assert.ok(csv.endsWith("\r\n"));
  assert.ok(csv.includes('"a,""b"""'), "the embedded quote is doubled and the field is quoted");
  const newline = toCsv(buildExportPayload(context({ overrides: Object.freeze({ temperature: "line1\nline2" }) })));
  assert.ok(newline.includes('"line1\nline2"'), "newlines stay inside a quoted field");
});

test("formula-like text is neutralised, including leading whitespace and control characters", () => {
  for (const value of ["=SUM(A1)", "+1", "-2", "@cmd", "\tcmd", "  =1+1", "\u00a0+1"]) {
    const protectedValue = protectCsvCell(value);
    assert.ok(protectedValue.startsWith("'"), `${value} must be prefixed`);
    assert.ok(protectedValue.includes(value));
  }
  const csv = toCsv(buildExportPayload(context({ overrides: Object.freeze({ temperature: " =1+1" }) })));
  assert.ok(csv.includes("' =1+1"), "the serialized cell is protected");
  assert.equal(protectCsvCell("0"), "0");
  assert.equal(protectCsvCell(false), "false");
  assert.equal(protectCsvCell(null), "");
  assert.equal(protectCsvCell("42"), "42");
});

test("flattenExport is deterministic and keeps keys stable", () => {
  const rows = flattenExport(buildExportPayload(context()));
  assert.ok(rows.length > 10);
  const keys = rows.map((row) => `${row.section}/${row.key}`);
  assert.deepEqual(keys, [...keys].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0)));
  assert.ok(rows.some((row) => row.key === "sourceProfile" && row.value === "MOCK"));
});

test("variant selections export their actual selected records", () => {
  const payload = buildExportPayload(context({
    sensorScenario: "missing",
    irrigationVariant: "expired",
    windowVariant: "a_fault_b_nominal",
    cameraVariant: "nonImageBuffer",
    alertVariant: "reboot",
    alerts: ALERT_FIXTURES.reboot
  }));
  assert.equal(payload.sensor.scenario, "missing");
  assert.equal(payload.operational.irrigationVariant, "expired");
  assert.equal(payload.operational.irrigation.state, "expired");
  assert.equal(payload.operational.irrigation.water.deliveredMl, null);
  assert.equal(payload.operational.windowVariant, "a_fault_b_nominal");
  assert.equal(payload.operational.windows.length, 2);
  assert.equal(payload.operational.windows.filter((window) => window.outcome === "fault").length, 1);
  assert.equal(payload.operational.cameraVariant, "nonImageBuffer");
  assert.equal(payload.operational.camera.captureStatus, "BUFFER_RECEIVED");
  assert.equal(payload.operational.camera.bufferKind, "non-image-buffer");
  assert.equal(payload.operational.alertVariant, "reboot");
  assert.equal(payload.events.length, ALERT_FIXTURES.reboot.length);
  assert.equal(payload.events[1].lifecycle, "unknown_offline");
});

test("exportFile names and media types are explicit", () => {
  const payload = buildExportPayload(context());
  const json = exportFile(payload, "json");
  assert.equal(json.filename, "agrisense-workspace-export.json");
  assert.equal(json.mime, "application/json");
  assert.equal(json.body, toJson(payload));
  const csv = exportFile(payload, "csv");
  assert.equal(csv.filename, "agrisense-workspace-export.csv");
  assert.equal(csv.mime, "text/csv; charset=utf-8");
  assert.throws(() => exportFile(payload, "xlsx"), /unsupported export format/);
});

test("view state distinguishes baseline reference from matching outcome", () => {
  const view = buildViewState(context());
  assert.equal(view.fixture.baseline.actuation, "none");
  assert.equal(view.fixture.matchingOutcome.readings, 0);
  assert.equal(view.fixture.matchingOutcome.evaluated, false);
  assert.equal(view.fixture.localEdits.length, 0);
  const unmatched = buildViewState(context({ journeyDraft: Object.freeze({ cropId: "cucumber" }) }));
  assert.equal(unmatched.fixture.matchingOutcome, null);
  assert.equal(unmatched.fixture.baseline.crop, "tomato");
});
