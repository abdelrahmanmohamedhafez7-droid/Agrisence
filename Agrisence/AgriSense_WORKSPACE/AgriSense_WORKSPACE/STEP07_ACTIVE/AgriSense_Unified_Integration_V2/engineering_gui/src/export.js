/**
 * Local export of the current view.
 *
 * The exporter serialises the same view-state contract the pages render from
 * (`src/viewState.js`), so a fixture outcome can never be exported as if it
 * were the result of an edited input. The payload carries an explicit
 * synthetic marker and excludes credentials, tokens, filesystem paths, owner
 * data and raw backend configuration.
 */
import { buildViewState, VIEW_STATE_SCHEMA } from "./viewState.js";

export const EXPORT_SCHEMA = "agrisense.workspace-export/v1";
export const CSV_FORMULA_PREFIX = "'";

/** Values that spreadsheet software would evaluate as a formula. */
const FORMULA_START = /^[=+\-@\t\r]/;
const LEADING_WHITESPACE_FORMULA = /^[\s\u00a0]*[=+\-@]/;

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
  // A finite negative number is data, not a formula-like text cell.
  if (typeof value === "number" && Number.isFinite(value) && value < 0) return text;
  if (FORMULA_START.test(text) || LEADING_WHITESPACE_FORMULA.test(text)) return `${CSV_FORMULA_PREFIX}${text}`;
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
  const push = (path, value) => {
    rows.push({
      section: path.length > 1 ? path[0] : "",
      key: path.length > 1 ? path.slice(1).join(".") : path.join("."),
      value,
      type: value === null ? "null" : Array.isArray(value) ? "array" : typeof value
    });
  };
  const walk = (node, path) => {
    if (node === null || typeof node !== "object") { push(path, node); return; }
    if (Array.isArray(node)) {
      if (!node.length) { push(path, []); return; }
      node.forEach((entry, index) => walk(entry, [...path, String(index)]));
      return;
    }
    const keys = Object.keys(node);
    if (!keys.length) { push(path, {}); return; }
    for (const key of keys) walk(node[key], [...path, key]);
  };
  walk(payload, []);
  rows.sort((a, b) => (a.section + "/" + a.key < b.section + "/" + b.key ? -1 : a.section + "/" + a.key > b.section + "/" + b.key ? 1 : 0));
  return rows;
}

/** RFC-4180-style CSV with quoting, escaping and formula protection. */
export function toCsv(payload, { header = ["section", "key", "value", "type"] } = {}) {
  const lines = [header.map(quoteField).join(",")];
  for (const row of flattenExport(payload)) {
    lines.push([row.section, row.key, row.value, row.type].map(quoteField).join(","));
  }
  return `${lines.join("\r\n")}\r\n`;
}

export function toJson(payload) {
  return `${JSON.stringify(payload, null, 2)}\n`;
}

function capabilityLabels() {
  return Object.freeze({
    readOnlyBackend: "disabled",
    browserQualification: "NOT_RUN",
    physicalActuation: "not_performed",
    liveBackendBinding: "none"
  });
}

function limitations() {
  return Object.freeze([
    "Synthetic fixture data; no measurement, calibration or scientific claim.",
    "No live backend binding; values are invented for interface testing.",
    "Local overrides and scenario selections are session-scoped.",
    "Not a full localization: technical prose remains English.",
    "Commit identity is carried by the publication receipt, not embedded in this export."
  ]);
}

/**
 * Accepts either a view-state object or a context bundle that is converted
 * through buildViewState(), so callers cannot drift from the shared contract.
 */
export function buildExportPayload(viewOrContext = {}) {
  const view = viewOrContext && viewOrContext.schema === VIEW_STATE_SCHEMA
    ? viewOrContext
    : buildViewState(viewOrContext);
  return Object.freeze({
    schema: EXPORT_SCHEMA,
    viewStateSchema: VIEW_STATE_SCHEMA,
    generator: Object.freeze({
      product: "AgriSense Engineering Studio",
      version: view.version ?? "unversioned",
      synthetic: true
    }),
    sourceProfile: view.identity.source,
    subject: view.identity,
    journey: Object.freeze({
      journeyId: view.journey.journeyId,
      selectedJourney: view.journey.selectedJourney,
      cropId: view.journey.cropId,
      editableInputs: view.journey.editableInputs,
      freeTextNoteExcluded: true
    }),
    sensor: view.sensor,
    operational: view.operational,
    fixture: view.fixture,
    events: view.events,
    capabilityLabels: capabilityLabels(),
    limitations: limitations(),
    syntheticMarker: true
  });
}

/** Returns the download descriptor; the caller performs the browser download. */
export function exportFile(payload, format) {
  if (format === "json") return { filename: "agrisense-workspace-export.json", mime: "application/json", body: toJson(payload) };
  if (format === "csv") return { filename: "agrisense-workspace-export.csv", mime: "text/csv; charset=utf-8", body: toCsv(payload) };
  throw new Error(`unsupported export format: ${String(format)}`);
}

/* ------------------------------------------------------------------ */
/* Session evidence                                                    */
/* ------------------------------------------------------------------ */

export const EVIDENCE_SCHEMA = "agrisense.engineering-session-evidence/v1";

/**
 * Evidence a reviewer can check: which profile was active, what the proxy reported, which
 * endpoints the studio actually called, what each action returned, and where the data in
 * the view came from. It contains no token, no cookie, no password and no filesystem path.
 */
export function buildEvidencePayload({
  profileId,
  availability = null,
  snapshot = null,
  actionLog = [],
  scheduler = null,
  version = null,
  locale = null,
  theme = null,
  capturedAt = new Date().toISOString(),
  limits = []
} = {}) {
  return {
    schema: EVIDENCE_SCHEMA,
    captured_at: capturedAt,
    studio: { version: version ?? null, locale: locale ?? null, theme: theme ?? null },
    profile: {
      id: profileId ?? null,
      synthetic: true,
      note: "Values in this session were declared synthetic inputs or backend-computed results. No measurement was taken and no physical command was issued."
    },
    proxy: availability
      ? {
        configured: Boolean(availability.configured),
        authenticated: Boolean(availability.authenticated),
        backend: availability.backend ?? null,
        enrolled_hardware: Boolean(availability.enrolledHardware),
        actions_enabled: Boolean(availability.actionsEnabled),
        roles: availability.roles ?? [],
        memberships: availability.memberships ?? []
      }
      : null,
    backend: snapshot?.backend
      ? {
        endpoints_used: snapshot.backend.endpoints ?? [],
        health: snapshot.backend.health ?? null,
        session_roles: snapshot.backend.identity?.roles ?? [],
        scheduler: scheduler ?? snapshot.backend.scheduler ?? null,
        workflow_version: snapshot.backend.integration?.workflow_version ?? null,
        canonical_core: snapshot.backend.integration?.canonical_core ?? null,
        models_loaded: snapshot.backend.health?.models_loaded ?? null,
        actuation_enabled: snapshot.backend.health?.actuation_enabled ?? null
      }
      : null,
    provenance: {
      bundle_id: snapshot?.bundleId ?? null,
      as_of: snapshot?.asOf ?? null,
      source: snapshot?.source ?? null,
      network_calls: snapshot?.networkCalls ?? null
    },
    actions: actionLog.map((entry) => ({
      label: entry.label ?? null,
      endpoint: entry.endpoint ?? null,
      ok: Boolean(entry.ok),
      status: entry.status ?? null,
      at: entry.at ?? entry.timestamp ?? null,
      detail: entry.detail ?? entry.message ?? entry.reason ?? null
    })),
    limits: limits.length ? limits : [
      "No physical hardware was contacted, commissioned or commanded.",
      "No measurement was taken; synthetic inputs are declared as such.",
      "Alert acknowledgement, resolution and notification delivery are not exposed by this application.",
      "Camera capture is not available; only operator uploads reached inference."
    ],
    exclusions: ["credentials", "session tokens", "cookies", "filesystem paths", "owner personal data"]
  };
}

/** SHA-256 over the canonical JSON of the payload, so a reviewer can detect an edit. */
export async function digestPayload(payload) {
  const bytes = new TextEncoder().encode(JSON.stringify(payload));
  const digest = await globalThis.crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

export function evidenceFileName(profileId, capturedAt) {
  const stamp = String(capturedAt ?? new Date().toISOString()).replace(/[:.]/g, "-");
  return `agrisense-session-evidence-${(profileId ?? "unknown").toLowerCase()}-${stamp}.json`;
}
