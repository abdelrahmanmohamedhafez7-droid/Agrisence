import test from "node:test";
import assert from "node:assert/strict";

import { buildExportPayload, exportFile, flattenExport, protectCsvCell, toCsv, toJson } from "../src/export.js";
import { buildViewState, MATCH_STATUS } from "../src/viewState.js";
import { IRRIGATION_FIXTURES, WINDOW_PAIR_FIXTURES, CAMERA_FIXTURES, ALERT_FIXTURES } from "../src/fixtures/operations.js";
import { nominalReadings, edgeCaseReadings } from "../src/fixtures/channels.js";
import { CHANNEL_IDS } from "../src/domain/channels.js";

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

test("the nominal sensor scenario exports all fifteen channel records", () => {
  const payload = buildExportPayload(context({ readings: nominalReadings() }));
  assert.equal(payload.sensor.vocabularySize, 15);
  assert.equal(payload.sensor.recordCount, 15);
  assert.deepEqual(payload.sensor.presentChannels, CHANNEL_IDS);
  for (const record of payload.sensor.readings) {
    assert.ok(record.label);
    assert.ok(record.unit);
    assert.equal(typeof record.synthetic, "boolean");
    assert.ok(record.freshness);
    assert.ok("baselineValue" in record && "overrideApplied" in record);
  }
  const floats = payload.sensor.readings.filter((record) => record.channel.startsWith("float"));
  assert.deepEqual(floats.map((record) => record.value), [false, true], "boolean readings stay boolean");
});

test("missing, stale, invalid and conflicting readings stay distinct", () => {
  const payload = buildExportPayload(context({ readings: edgeCaseReadings() }));
  const byChannel = new Map(payload.sensor.readings.map((record) => [record.channel, record]));
  assert.equal(byChannel.get("flow_pulses").value, null);
  assert.equal(byChannel.get("flow_pulses").quality, "missing");
  assert.equal(byChannel.get("float_high").freshness, "stale");
  assert.equal(byChannel.get("soil_moisture").quality, "invalid");
  assert.equal(byChannel.get("temperature").quality, "conflict");
  assert.notEqual(byChannel.get("flow_pulses").value, 0);
});

test("a local override keeps the baseline visible", () => {
  const payload = buildExportPayload(context({ readings: nominalReadings(), overrides: Object.freeze({ temperature: 0 }) }));
  const temperature = payload.sensor.readings.find((record) => record.channel === "temperature");
  assert.equal(temperature.baselineValue, 24.6);
  assert.equal(temperature.value, 0);
  assert.equal(temperature.overrideApplied, true);
  assert.equal(payload.sensor.overrides.length, 1);
  assert.equal(payload.sensor.overrides[0].value, 0);
  assert.equal(payload.sensor.localOverrides.length, 1);
  assert.equal(payload.fixture.matchingOutcome.evaluated, false);
});

test("irrigation exports lifecycle history, stop correlation and duplicate acknowledgements", () => {
  const stopped = buildExportPayload(context({ irrigationVariant: "stopped" }));
  assert.deepEqual(stopped.operational.irrigation.history.map((step) => step.state), [
    "desired", "authorized", "acknowledged", "running", "stop_requested", "confirmed"
  ]);
  assert.equal(stopped.operational.irrigation.stopCorrelation.commandId, "cmd-irr-0003-stop");
  assert.equal(stopped.operational.irrigation.stopCorrelation.correlated, true);
  const duplicate = buildExportPayload(context({ irrigationVariant: "duplicate" }));
  assert.equal(duplicate.operational.irrigation.duplicateAcks, 2);
  assert.equal(duplicate.operational.irrigation.history.length, 4);
  const expired = buildExportPayload(context({ irrigationVariant: "expired" }));
  assert.equal(expired.operational.irrigation.state, "expired");
  assert.equal(expired.operational.irrigation.water.deliveredMl, null);
  assert.equal(expired.operational.irrigation.water.uncertainMl, null);
});

test("camera exports the complete displayed stage history", () => {
  const payload = buildExportPayload(context({ cameraVariant: "unavailable" }));
  assert.equal(payload.operational.camera.stageHistory.length, 8);
  const stages = payload.operational.camera.stageHistory.map((stage) => stage.stage);
  assert.deepEqual(stages, ["identity", "heartbeat", "capture_request", "capture_status", "upload", "image_received", "inference", "diagnosis"]);
  const capture = payload.operational.camera.stageHistory.find((stage) => stage.stage === "capture_status");
  assert.equal(capture.value, "UNAVAILABLE");
  assert.equal(capture.available, true);
  const diagnosis = payload.operational.camera.stageHistory.find((stage) => stage.stage === "diagnosis");
  assert.equal(diagnosis.available, false);
  assert.equal(payload.operational.camera.diagnosisPresent, false);
});

test("the alert bundle records the selected variant, filters and full record set", () => {
  const payload = buildExportPayload(context({ alertVariant: "partialFailure", alertSeverity: "warning", alerts: ALERT_FIXTURES.partialFailure }));
  const bundle = payload.operational.alertBundle;
  assert.equal(bundle.variant, "partialFailure");
  assert.equal(bundle.recordCount, ALERT_FIXTURES.partialFailure.length);
  assert.equal(bundle.records.length, bundle.recordCount);
  assert.equal(bundle.filters.severity, "warning");
  assert.ok(bundle.distinctLifecycleStates >= 2);
  assert.equal(payload.events.length, bundle.recordCount);
});

test("JSON and CSV serialize the same leaf set", () => {
  const payload = buildExportPayload(context({ readings: nominalReadings() }));
  const rows = flattenExport(payload);
  const csv = toCsv(payload);
  assert.ok(csv.startsWith("section,key,value,type\r\n"));
  assert.ok(csv.endsWith("\r\n"));
  const leafPaths = new Set(rows.map((row) => `${row.section}.${row.key}`));
  assert.ok(leafPaths.size > 400, `expected a substantial leaf set, saw ${leafPaths.size}`);
  assert.ok(leafPaths.has("sensor.readings.0.channel"));
  assert.ok(leafPaths.has("operational.irrigation.history.0.state"));
  assert.ok(leafPaths.has("operational.camera.stageHistory.7.available"));
  assert.ok(leafPaths.has("operational.alertBundle.records.0.lifecycle"));
  assert.equal(csv.split("\r\n").length - 2, rows.length, "one CSV row per flattened leaf");
});

test("formula protection covers leading operators and whitespace without mangling numbers", () => {
  assert.equal(protectCsvCell("=1+1"), "'=1+1");
  assert.equal(protectCsvCell("+cmd"), "'+cmd");
  assert.equal(protectCsvCell("  -2"), "'  -2");
  assert.equal(protectCsvCell("\t@SUM(A1)"), "'\t@SUM(A1)");
  assert.equal(protectCsvCell("0"), "0");
  assert.equal(protectCsvCell("24.6"), "24.6");
  assert.equal(protectCsvCell("false"), "false");
  assert.equal(protectCsvCell(""), "");
});

test("reset defaults re-export a missing-input state without inventing a crop", () => {
  const reset = buildExportPayload(context({
    journeyDraft: Object.freeze({ cropId: "", note: "" }),
    overrides: Object.freeze({}),
    irrigationVariant: "completed",
    cameraVariant: "unavailable",
    alertVariant: "sequence"
  }));
  assert.equal(reset.fixture.matchStatus, MATCH_STATUS.MISSING);
  assert.equal(reset.fixture.matchingOutcome, null);
  assert.equal(reset.journey.cropId, null);
  assert.equal(reset.sensor.localOverrides.length, 0);
  assert.equal(reset.sensor.recordCount, 0, "no readings are fabricated without a sensor scenario");
});

test("ventilation A/B exports independent outcomes and never an aggregate verdict", () => {
  const partial = buildExportPayload(context({ windowVariant: "a_fault_b_nominal" }));
  const windows = partial.operational.windows;
  assert.equal(windows.length, 2);
  assert.equal(new Set(windows.map((window) => window.id)).size, 2);
  assert.deepEqual(windows.map((window) => window.outcome), ["fault", "success"]);
  assert.deepEqual(windows.map((window) => window.state), ["fault", "open"]);
  assert.equal(partial.operational.windows.some((window) => window.aggregateSuccess !== undefined), false);
  const bothUnknown = buildExportPayload(context({ windowVariant: "both_unavailable" }));
  assert.deepEqual(bothUnknown.operational.windows.map((window) => window.outcome), ["unknown", "unknown"]);
  assert.equal(bothUnknown.operational.windows.some((window) => window.outcome === "success"), false);
});

test("camera exports stage identifiers, unavailable stages and non-image buffers", () => {
  const received = buildExportPayload(context({ cameraVariant: "imageReceivedNoDiagnosis" }));
  const camera = received.operational.camera;
  assert.equal(camera.cameraId, CAMERA_FIXTURES.imageReceivedNoDiagnosis.cameraId);
  assert.equal(camera.diagnosisPresent, false);
  const imageStage = camera.stageHistory.find((stage) => stage.stage === "image_received");
  assert.equal(imageStage.value.receiptId, "rcpt-00044");
  assert.equal(imageStage.available, true);
  const inference = camera.stageHistory.find((stage) => stage.stage === "inference");
  assert.equal(inference.value.state, "not_requested");
  assert.equal(inference.available, true);
  const nonImage = buildExportPayload(context({ cameraVariant: "nonImageBuffer" }));
  assert.equal(nonImage.operational.camera.bufferKind, "non-image-buffer");
  assert.equal(nonImage.operational.camera.stageHistory.find((stage) => stage.stage === "image_received").available, false);
  assert.equal(nonImage.operational.camera.diagnosisPresent, false);
});

test("the alert bundle distinguishes the full selected bundle from the filtered record list", () => {
  const payload = buildExportPayload(context({ alertVariant: "partialFailure", alertLifecycle: "unknown_offline", alerts: ALERT_FIXTURES.partialFailure }));
  const bundle = payload.operational.alertBundle;
  assert.equal(bundle.recordCount, ALERT_FIXTURES.partialFailure.length);
  assert.equal(bundle.timelineRecordCount, bundle.recordCount);
  assert.equal(bundle.filteredRecordCount, ALERT_FIXTURES.partialFailure.filter((alert) => alert.lifecycle === "unknown_offline").length);
  assert.ok(bundle.filteredRecordCount < bundle.recordCount);
  assert.equal(bundle.records.length, bundle.recordCount, "records remain the full selected bundle");
  const unfiltered = buildExportPayload(context({ alertVariant: "partialFailure", alerts: ALERT_FIXTURES.partialFailure }));
  assert.equal(unfiltered.operational.alertBundle.filteredRecordCount, unfiltered.operational.alertBundle.recordCount);
});

test("irrigation exports keep delivery, acknowledgement and stop correlation separate", () => {
  const stopped = buildExportPayload(context({ irrigationVariant: "stopped" }));
  assert.equal(stopped.operational.irrigation.stopCorrelation.correlated, true);
  assert.equal(stopped.operational.irrigation.water.deliveredMl, 882);
  assert.equal(stopped.operational.irrigation.water.uncertainMl, 0, "zero uncertainty is not missing data");
  assert.equal(stopped.operational.irrigation.duplicateAcks, null);
  const duplicate = buildExportPayload(context({ irrigationVariant: "duplicate" }));
  assert.equal(duplicate.operational.irrigation.duplicateAcks, 2);
  assert.equal(duplicate.operational.irrigation.water.deliveredMl, null, "a repeated acknowledgement is not additional delivery");
});
