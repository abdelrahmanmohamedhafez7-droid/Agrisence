/**
 * Local export of the workspace view.
 *
 * The export is generated entirely from browser-side state: the MOCK fixture
 * bundle, the session-local overrides and the selected scenario. It contains
 * no credentials, no tokens, no filesystem paths, no owner data and no raw
 * backend configuration. Every payload carries an explicit synthetic marker.
 */
export const EXPORT_SCHEMA = "agrisense.workspace-export/v1";
export const CSV_FORMULA_PREFIX = "'";

/** Values that spreadsheet software would evaluate as a formula. */
const FORMULA_START = /^[=+\-@\t\r]/;

function cellValue(value) {
  if (value === null || value === undefined) return "";
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

/** Neutralises formula-like text without altering the underlying record. */
export function protectCsvCell(value) {
  const text = cellValue(value);
  if (!text) return text;
  if (FORMULA_START.test(text)) return `${CSV_FORMULA_PREFIX}${text}`;
  if (/^[0-9]+(\.[0-9]+)?$/.test(text) && text.length > 13) return `${CSV_FORMULA_PREFIX}${text}`;
  return text;
}

function quoteField(value) {
  const text = protectCsvCell(value);
  if (/[",\n\r]/.test(text)) return `"${text.replaceAll('"', '""')}"`;
  return text;
}

/** Deterministic key/value flattening; arrays become indexed rows. */
export function flattenExport(payload) {
  const rows = [];
  const walk = (node, path) => {
    if (node === null || typeof node !== "object") {
      rows.push({
        section: path.length > 1 ? path[0] : "",
        key: path.length > 1 ? path.slice(1).join(".") : path.join("."),
        value: node,
        type: typeof node
      });
      return;
    }
    if (Array.isArray(node)) {
      if (!node.length) {
        rows.push({ section: path.length > 1 ? path[0] : "", key: path.length > 1 ? path.slice(1).join(".") : path.join("."), value: [], type: "array" });
        return;
      }
      node.forEach((entry, index) => walk(entry, [...path, String(index)]));
      return;
    }
    const keys = Object.keys(node);
    if (!keys.length) {
      rows.push({ section: path[0] ?? "", key: path.slice(1).join("."), value: {}, type: "object" });
      return;
    }
    for (const key of keys) walk(node[key], [...path, key]);
  };
  walk(payload, []);
  rows.sort((a, b) => (a.section + "/" + a.key < b.section + "/" + b.key ? -1 : a.section + "/" + a.key > b.section + "/" + b.key ? 1 : 0));
  return rows;
}

/** RFC-4180-style CSV with quoting, escaping and formula protection. */
export function toCsv(payload, { header = ["section", "key", "value", "type"] } = {}) {
  const rows = flattenExport(payload);
  const lines = [header.map(quoteField).join(",")];
  for (const row of rows) {
    lines.push([row.section, row.key, row.value, row.type].map(quoteField).join(","));
  }
  return `${lines.join("\r\n")}\r\n`;
}

export function toJson(payload) {
  return `${JSON.stringify(payload, null, 2)}\n`;
}

export function buildExportPayload(ctx = {}) {
  const snapshot = ctx.snapshot ?? null;
  const scenario = ctx.scenario ?? null;
  const overrides = ctx.overrides ?? {};
  const alerts = ctx.alerts ?? [];
  const localInputs = Object.entries(overrides).map(([channel, value]) => Object.freeze({
    channel,
    value: value === undefined ? null : value,
    edited: true,
    synthetic: true
  }));
  const unsupported = [];
  if (scenario?.model?.status === "unsupported") unsupported.push("unsupported model: no trained model for the requested crop");
  if (scenario?.camera?.captureStatus === "UNAVAILABLE") unsupported.push("camera capture unavailable (CAPTURE_ADMISSION_BLOCKER)");
  if (scenario?.degraded) unsupported.push("degraded fixture scenario");
  return Object.freeze({
    schema: EXPORT_SCHEMA,
    generator: Object.freeze({
      product: "AgriSense Engineering Studio",
      version: ctx.version ?? "unversioned",
      synthetic: true
    }),
    sourceProfile: snapshot?.source ?? "MOCK",
    subject: Object.freeze({
      bundleId: snapshot?.bundleId ?? null,
      asOf: snapshot?.asOf ?? null,
      provenance: snapshot?.provenance ?? "synthetic",
      networkCalls: snapshot?.networkCalls ?? 0
    }),
    scenario: scenario ? Object.freeze({
      id: scenario.id ?? null,
      journeyId: scenario.journeyId ?? null,
      actuation: scenario.actuation ?? "none",
      crop: scenario.crop?.id ?? null,
      model: scenario.model ? Object.freeze({ id: scenario.model.id ?? null, status: scenario.model.status ?? null }) : null,
      degraded: scenario.degraded === true
    }) : null,
    localInputs: Object.freeze(localInputs),
    fixtureOutcome: scenario ? Object.freeze({
      readings: scenario.readings?.length ?? 0,
      windows: scenario.windows?.length ?? 0,
      irrigationState: scenario.irrigation?.state ?? null,
      cameraStatus: scenario.camera?.captureStatus ?? null,
      alertRecords: scenario.alerts?.length ?? 0
    }) : null,
    unsupportedOrSkipped: Object.freeze(unsupported),
    events: Object.freeze(alerts.map((alert) => Object.freeze({
      id: alert.id ?? null,
      at: alert.at ?? null,
      lifecycle: alert.lifecycle ?? null,
      severity: alert.severity ?? null,
      severitySource: alert.severitySource ?? null,
      title: alert.title ?? null
    }))),
    capabilityLabels: Object.freeze({
      readOnlyBackend: "disabled",
      browserQualification: "NOT_RUN",
      physicalActuation: "not_performed",
      liveBackendBinding: "none"
    }),
    limitations: Object.freeze([
      "Synthetic fixture data; no measurement, calibration or scientific claim.",
      "No live backend binding; values are invented for interface testing.",
      "Local overrides are session-scoped and disappear on reload.",
      "Not a full localization: technical prose remains English."
    ]),
    syntheticMarker: true
  });
}

/** Returns the download descriptor; the caller performs the browser download. */
export function exportFile(payload, format) {
  if (format === "json") return { filename: "agrisense-workspace-export.json", mime: "application/json", body: toJson(payload) };
  if (format === "csv") return { filename: "agrisense-workspace-export.csv", mime: "text/csv; charset=utf-8", body: toCsv(payload) };
  throw new Error(`unsupported export format: ${String(format)}`);
}
