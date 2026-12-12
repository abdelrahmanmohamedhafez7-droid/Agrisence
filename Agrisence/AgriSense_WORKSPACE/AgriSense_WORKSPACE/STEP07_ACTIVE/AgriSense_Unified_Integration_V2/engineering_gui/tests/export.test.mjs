import test from "node:test";
import assert from "node:assert/strict";

import {
  EXPORT_SCHEMA,
  buildExportPayload,
  exportFile,
  flattenExport,
  protectCsvCell,
  toCsv,
  toJson
} from "../src/export.js";

const BASE_CTX = Object.freeze({
  version: "1.0.0",
  snapshot: Object.freeze({
    source: "MOCK",
    bundleId: "agrisense-mock-bundle-v1",
    asOf: "2026-12-12T09:15:05Z",
    provenance: "synthetic",
    networkCalls: 0
  }),
  overrides: Object.freeze({ temperature: 31.5, float_low: false }),
  alerts: Object.freeze([
    Object.freeze({ id: "alert-00021", at: "2026-12-12T09:12:04Z", lifecycle: "acknowledged", severity: "warning", severitySource: "synthetic", title: "Soil moisture below threshold" })
  ]),
  scenario: Object.freeze({
    id: "j3-open-field-monitor",
    journeyId: "open_field:monitor_existing_crop",
    actuation: "none",
    crop: Object.freeze({ id: "cucumber" }),
    model: Object.freeze({ id: "crop-router/cucumber", status: "configured" }),
    degraded: false,
    readings: Object.freeze([]),
    windows: Object.freeze([]),
    alerts: Object.freeze([])
  })
});

test("the payload carries identity, synthetic markers and capability labels", () => {
  const payload = buildExportPayload(BASE_CTX);
  assert.equal(payload.schema, EXPORT_SCHEMA);
  assert.equal(payload.sourceProfile, "MOCK");
  assert.equal(payload.subject.bundleId, "agrisense-mock-bundle-v1");
  assert.equal(payload.syntheticMarker, true);
  assert.equal(payload.generator.synthetic, true);
  assert.equal(payload.capabilityLabels.readOnlyBackend, "disabled");
  assert.equal(payload.localInputs.length, 2);
  assert.equal(payload.localInputs[0].channel, "temperature");
  assert.equal(payload.scenario.actuation, "none");
});

test("the payload excludes credentials, tokens and private paths", () => {
  const json = toJson(buildExportPayload(BASE_CTX));
  assert.doesNotMatch(json, /token/i);
  assert.doesNotMatch(json, /password/i);
  assert.doesNotMatch(json, /\/home\//);
  assert.doesNotMatch(json, /serve\.mjs/);
});

test("CSV quoting survives commas, quotation marks and line breaks", () => {
  const payload = buildExportPayload({ ...BASE_CTX, overrides: Object.freeze({ note: 'a,"b"' }) });
  const csv = toCsv(payload);
  assert.ok(csv.startsWith("section,key,value,type\r\n"));
  assert.ok(csv.endsWith("\r\n"));
  const line = csv.split("\r\n").find((row) => row.includes('"a,""b"""'));
  assert.ok(line, "the embedded quote is doubled and the field is quoted");
  const newline = toCsv(buildExportPayload({ ...BASE_CTX, overrides: Object.freeze({ note: "line1\nline2" }) }));
  assert.ok(newline.includes('"line1\nline2"'), "newlines are preserved inside a quoted field");
});

test("formula-like text is neutralised in the value column", () => {
  for (const value of ["=SUM(A1)", "+1", "-2", "@cmd", "\tcmd", "=HYPERLINK(1)"]) {
    const protectedValue = protectCsvCell(value);
    assert.equal(protectedValue.startsWith("'"), true, `${value} must be prefixed`);
    assert.ok(protectedValue.includes(value));
  }
  const csv = toCsv(buildExportPayload({ ...BASE_CTX, overrides: Object.freeze({ note: "=1+1" }) }));
  assert.ok(csv.includes("'=1+1"), "the serialized cell is protected");
  assert.equal(protectCsvCell("0"), "0");
  assert.equal(protectCsvCell(false), "false");
  assert.equal(protectCsvCell(null), "");
});

test("flattenExport is deterministic and keeps numeric-looking ids intact", () => {
  const rows = flattenExport(buildExportPayload(BASE_CTX));
  assert.ok(rows.length > 10);
  const keys = rows.map((row) => `${row.section}/${row.key}`);
  assert.deepEqual(keys, [...keys].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0)));
  assert.ok(rows.some((row) => row.key === "sourceProfile" && row.value === "MOCK"));
});

test("exportFile names and media types are explicit", () => {
  const payload = buildExportPayload(BASE_CTX);
  const json = exportFile(payload, "json");
  assert.equal(json.filename, "agrisense-workspace-export.json");
  assert.equal(json.mime, "application/json");
  assert.equal(json.body, toJson(payload));
  const csv = exportFile(payload, "csv");
  assert.equal(csv.filename, "agrisense-workspace-export.csv");
  assert.equal(csv.mime, "text/csv; charset=utf-8");
  assert.throws(() => exportFile(payload, "xlsx"), /unsupported export format/);
});

test("unsupported and skipped components are labelled, not omitted", () => {
  const payload = buildExportPayload({
    ...BASE_CTX,
    scenario: Object.freeze({ ...BASE_CTX.scenario, degraded: true, model: Object.freeze({ id: "crop-router/wheat", status: "unsupported" }), camera: Object.freeze({ captureStatus: "UNAVAILABLE" }) })
  });
  assert.ok(payload.unsupportedOrSkipped.some((item) => item.includes("unsupported model")));
  assert.ok(payload.unsupportedOrSkipped.some((item) => item.includes("capture unavailable")));
  assert.equal(payload.scenario.degraded, true);
});
