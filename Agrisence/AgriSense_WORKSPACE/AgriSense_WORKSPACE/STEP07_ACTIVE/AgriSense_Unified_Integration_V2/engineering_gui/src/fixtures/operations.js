/**
 * Deterministic fixtures for the safety-sensitive domains.
 *
 * Each fixture is data only. Nothing here simulates a device, commands an
 * actuator or claims a physical outcome. The browser MOCK profile renders these
 * records; it does not execute the backend's PumpSimulation or VentSimulation
 * services (see P3_02_ARCHITECTURE_DECISIONS.md, AD-07).
 */
import { IRRIGATION_STATES, VENT_WINDOW_STATES, CAMERA_STAGES, ALERT_LIFECYCLE } from "../domain/states.js";

/* ------------------------------------------------------------------ */
/* Irrigation                                                          */
/* ------------------------------------------------------------------ */

const IRRIGATION_COMPLETED = Object.freeze({
  operationId: "op-irr-0003",
  resourceId: "zone-north-bed-1",
  commandId: "cmd-irr-0003-01",
  state: "confirmed",
  water: { reservedMl: 900, deliveredMl: 882, uncertainMl: 0 },
  history: [
    { at: "2026-12-12T08:40:00Z", state: "desired", detail: "Desired volume entered in the fixture view." },
    { at: "2026-12-12T08:40:04Z", state: "authorized", detail: "Authorization recorded." },
    { at: "2026-12-12T08:40:05Z", state: "acknowledged", detail: "Controller acknowledged the command." },
    { at: "2026-12-12T08:41:30Z", state: "running", detail: "Flow reported by the controller." },
    { at: "2026-12-12T08:43:10Z", state: "confirmed", detail: "Physical confirmation recorded by the fixture." }
  ]
});

const IRRIGATION_UNKNOWN = Object.freeze({
  operationId: "op-irr-0004",
  resourceId: "zone-north-bed-2",
  commandId: "cmd-irr-0004-01",
  state: "unknown",
  water: { reservedMl: 1500, deliveredMl: null, uncertainMl: 1500 },
  history: [
    { at: "2026-12-12T09:00:00Z", state: "desired", detail: "Desired volume entered." },
    { at: "2026-12-12T09:00:04Z", state: "authorized", detail: "Authorization recorded." },
    { at: "2026-12-12T09:00:05Z", state: "acknowledged", detail: "Controller acknowledged." },
    { at: "2026-12-12T09:01:00Z", state: "unknown", detail: "No delivery confirmation before the confirmation window closed." }
  ]
});

const IRRIGATION_EXPIRED = Object.freeze({
  operationId: "op-irr-0005",
  resourceId: "zone-south-bed-1",
  commandId: "cmd-irr-0005-01",
  state: "expired",
  water: { reservedMl: 600, deliveredMl: null, uncertainMl: null },
  history: [
    { at: "2026-12-12T08:55:00Z", state: "desired", detail: "Desired volume entered." },
    { at: "2026-12-12T08:55:04Z", state: "authorized", detail: "Authorization recorded." },
    { at: "2026-12-12T08:55:05Z", state: "acknowledged", detail: "Controller acknowledged." },
    { at: "2026-12-12T09:05:00Z", state: "expired", detail: "Confirmation window elapsed; no delivery claim is made." }
  ]
});

const IRRIGATION_BLOCKED = Object.freeze({
  operationId: "op-irr-0006",
  resourceId: "zone-south-bed-2",
  commandId: null,
  state: "blocked",
  water: { reservedMl: 0, deliveredMl: null, uncertainMl: null },
  blockedReason: "resource-conflict",
  history: [
    { at: "2026-12-12T09:06:00Z", state: "desired", detail: "Desired volume entered." },
    { at: "2026-12-12T09:06:01Z", state: "blocked", detail: "The fixture adapter reports a resource conflict; no command was issued." }
  ]
});

const IRRIGATION_ACKNOWLEDGED = Object.freeze({
  operationId: "op-irr-0007",
  resourceId: "zone-north-bed-2",
  commandId: "cmd-irr-0007-01",
  state: "acknowledged",
  water: { reservedMl: 1200, deliveredMl: null, uncertainMl: null },
  history: [
    { at: "2026-12-12T09:02:00Z", state: "desired", detail: "Desired volume entered." },
    { at: "2026-12-12T09:02:05Z", state: "authorized", detail: "Authorization recorded." },
    { at: "2026-12-12T09:02:06Z", state: "acknowledged", detail: "Valve controller acknowledged the command; no delivery report follows." }
  ]
});

const IRRIGATION_DUPLICATE = Object.freeze({
  operationId: "op-irr-0008",
  resourceId: "zone-east-bed-1",
  commandId: "cmd-irr-0008-01",
  state: "acknowledged",
  water: { reservedMl: 800, deliveredMl: null, uncertainMl: null },
  duplicateAcks: 2,
  history: [
    { at: "2026-12-12T09:03:00Z", state: "desired", detail: "Desired volume entered." },
    { at: "2026-12-12T09:03:04Z", state: "authorized", detail: "Authorization recorded." },
    { at: "2026-12-12T09:03:05Z", state: "acknowledged", detail: "Acknowledgement received." },
    { at: "2026-12-12T09:03:05Z", state: "acknowledged", detail: "Identical acknowledgement repeated by the fixture; counted once for delivery purposes." }
  ]
});

const IRRIGATION_STOPPED = Object.freeze({
  operationId: "op-irr-0003",
  resourceId: "zone-north-bed-1",
  commandId: "cmd-irr-0003-01",
  state: "confirmed",
  water: { reservedMl: 900, deliveredMl: 882, uncertainMl: 0 },
  stopCorrelation: { commandId: "cmd-irr-0003-stop", correlated: true, detail: "Stop command correlated to the same operation id; delivered volume unchanged." },
  history: [
    { at: "2026-12-12T08:40:00Z", state: "desired", detail: "Desired volume entered." },
    { at: "2026-12-12T08:40:04Z", state: "authorized", detail: "Authorization recorded." },
    { at: "2026-12-12T08:40:05Z", state: "acknowledged", detail: "Controller acknowledged." },
    { at: "2026-12-12T08:41:30Z", state: "running", detail: "Flow reported by the controller." },
    { at: "2026-12-12T08:42:10Z", state: "stop_requested", detail: "Stop requested; correlation recorded against the same operation." },
    { at: "2026-12-12T08:43:10Z", state: "confirmed", detail: "Physical confirmation recorded." }
  ]
});

export const IRRIGATION_FIXTURES = Object.freeze({
  completed: IRRIGATION_COMPLETED,
  unknown: IRRIGATION_UNKNOWN,
  expired: IRRIGATION_EXPIRED,
  blocked: IRRIGATION_BLOCKED,
  acknowledged: IRRIGATION_ACKNOWLEDGED,
  duplicate: IRRIGATION_DUPLICATE,
  stopped: IRRIGATION_STOPPED
});

export function irrigationStateLabel(state) {
  return IRRIGATION_STATES.includes(state) ? state : "unknown";
}

export function isIrrigationTerminal(state) {
  return ["confirmed", "expired", "blocked"].includes(state);
}

/* ------------------------------------------------------------------ */
/* Ventilation windows A and B                                        */
/* ------------------------------------------------------------------ */

const WINDOW_A_SUCCESS = Object.freeze({
  id: "window-A",
  label: "Window A · north ridge",
  state: "open",
  outcome: "success",
  history: [
    { at: "2026-12-12T09:00:01Z", state: "commanded", detail: "Open command issued to the fixture adapter." },
    { at: "2026-12-12T09:00:02Z", state: "acknowledged", detail: "Acknowledgement received." },
    { at: "2026-12-12T09:00:03Z", state: "moving", detail: "Movement reported." },
    { at: "2026-12-12T09:00:09Z", state: "open", detail: "Open position reported." }
  ]
});

const WINDOW_B_FAULT = Object.freeze({
  id: "window-B",
  label: "Window B · east ridge",
  state: "fault",
  outcome: "fault",
  history: [
    { at: "2026-12-12T09:00:01Z", state: "commanded", detail: "Open command issued to the fixture adapter." },
    { at: "2026-12-12T09:00:02Z", state: "fault", detail: "Driver reported an obstruction; no acknowledgement." }
  ]
});

const WINDOW_A_BLOCKED = Object.freeze({
  id: "window-A",
  label: "Window A · north ridge",
  state: "blocked",
  outcome: "blocked",
  history: [
    { at: "2026-12-12T09:01:00Z", state: "commanded", detail: "Open command issued." },
    { at: "2026-12-12T09:01:01Z", state: "blocked", detail: "Interlock reported; actuator did not move." }
  ]
});

const WINDOW_B_UNKNOWN = Object.freeze({
  id: "window-B",
  label: "Window B · east ridge",
  state: "unknown",
  outcome: "unknown",
  history: [
    { at: "2026-12-12T09:01:00Z", state: "commanded", detail: "Open command issued." },
    { at: "2026-12-12T09:01:05Z", state: "unknown", detail: "No feedback within the reporting interval." }
  ]
});

const WINDOW_A_FAULT = Object.freeze({
  id: "window-A",
  label: "Window A · north ridge",
  state: "fault",
  outcome: "fault",
  operationId: "op-vent-0009",
  desiredState: "open",
  position: { kind: "unconfirmed", note: "Position feedback unavailable after the driver fault." },
  history: [
    { at: "2026-12-12T09:01:10Z", state: "commanded", detail: "Open command issued to the fixture adapter." },
    { at: "2026-12-12T09:01:11Z", state: "fault", detail: "Driver reported an obstruction; no acknowledgement." }
  ]
});

const WINDOW_B_SUCCESS = Object.freeze({
  id: "window-B",
  label: "Window B · east ridge",
  state: "open",
  outcome: "success",
  operationId: "op-vent-0010",
  desiredState: "open",
  position: { kind: "reported", value: "open", note: "Reported position; still not a physical measurement." },
  history: [
    { at: "2026-12-12T09:01:10Z", state: "commanded", detail: "Open command issued to the fixture adapter." },
    { at: "2026-12-12T09:01:11Z", state: "acknowledged", detail: "Acknowledgement received." },
    { at: "2026-12-12T09:01:19Z", state: "open", detail: "Open position reported." }
  ]
});

const WINDOW_A_UNKNOWN = Object.freeze({
  id: "window-A",
  label: "Window A · north ridge",
  state: "unknown",
  outcome: "unknown",
  operationId: "op-vent-0011",
  desiredState: "open",
  position: { kind: "unconfirmed", note: "No feedback within the reporting interval." },
  history: [
    { at: "2026-12-12T09:01:20Z", state: "commanded", detail: "Open command issued." },
    { at: "2026-12-12T09:01:25Z", state: "unknown", detail: "No feedback within the reporting interval." }
  ]
});

const WINDOW_A_STALE = Object.freeze({
  id: "window-A",
  label: "Window A · north ridge",
  state: "unknown",
  outcome: "unknown",
  operationId: "op-vent-0012",
  desiredState: "open",
  position: { kind: "stale", note: "Last report is older than the reporting window; not treated as current." },
  history: [
    { at: "2026-12-12T08:58:00Z", state: "moving", detail: "Movement reported." },
    { at: "2026-12-12T09:01:20Z", state: "unknown", detail: "No newer feedback; the earlier report is stale." }
  ]
});

const WINDOW_B_CONFLICT = Object.freeze({
  id: "window-B",
  label: "Window B · east ridge",
  state: "unknown",
  outcome: "conflict",
  operationId: "op-vent-0013",
  desiredState: "open",
  position: { kind: "conflicting", note: "Two sources disagree; no position is asserted." },
  history: [
    { at: "2026-12-12T09:01:30Z", state: "acknowledged", detail: "One source acknowledges the command." },
    { at: "2026-12-12T09:01:31Z", state: "unknown", detail: "A second source reports no movement; the reports conflict." }
  ]
});

export const WINDOW_FIXTURES = Object.freeze({
  A_success: WINDOW_A_SUCCESS,
  B_fault: WINDOW_B_FAULT,
  A_blocked: WINDOW_A_BLOCKED,
  B_unknown: WINDOW_B_UNKNOWN
});

export const WINDOW_PAIR_FIXTURES = Object.freeze({
  both_nominal: Object.freeze([WINDOW_A_SUCCESS, WINDOW_B_SUCCESS]),
  a_fault_b_nominal: Object.freeze([WINDOW_A_FAULT, WINDOW_B_SUCCESS]),
  b_fault_a_nominal: Object.freeze([WINDOW_A_SUCCESS, WINDOW_B_FAULT]),
  independent_failure: Object.freeze([WINDOW_A_SUCCESS, WINDOW_B_FAULT]),
  both_unavailable: Object.freeze([WINDOW_A_UNKNOWN, WINDOW_B_UNKNOWN]),
  unconfirmed_position: Object.freeze([WINDOW_A_UNKNOWN, WINDOW_B_SUCCESS]),
  stale_conflicting: Object.freeze([WINDOW_A_STALE, WINDOW_B_CONFLICT]),
  blocked_and_unknown: Object.freeze([WINDOW_A_BLOCKED, WINDOW_B_UNKNOWN])
});

/**
 * Returns a combined outcome. It deliberately refuses to produce a single
 * aggregate verdict: the pair is reported as separate outcomes plus a count.
 */
export function summariseWindowPair(windows) {
  const outcomes = windows.map((w) => w.outcome);
  const successes = outcomes.filter((o) => o === "success").length;
  const faults = outcomes.filter((o) => o === "fault" || o === "blocked").length;
  const unknowns = outcomes.filter((o) => o === "unknown").length;
  const conflicts = outcomes.filter((o) => o === "conflict").length;
  return Object.freeze({
    outcomes,
    successes,
    faults,
    unknowns,
    conflicts,
    aggregateSuccess: false,
    note: "No combined success is asserted while any window is not confirmed."
  });
}

/* ------------------------------------------------------------------ */
/* Camera                                                              */
/* ------------------------------------------------------------------ */

const CAMERA_HEARTBEAT_ONLY = Object.freeze({
  cameraId: "cam-greenhouse-01",
  heartbeatAt: "2026-12-12T09:14:59Z",
  captureRequest: null,
  captureStatus: "NOT_REQUESTED",
  captureBlocker: null,
  upload: null,
  imageReceipt: null,
  buffer: { kind: "none", bytes: 0 },
  inference: null,
  diagnosis: null
});

const CAMERA_UNAVAILABLE = Object.freeze({
  cameraId: "cam-greenhouse-02",
  heartbeatAt: "2026-12-12T09:14:59Z",
  captureRequest: { id: "cap-00042", requestedAt: "2026-12-12T09:15:01Z", status: "unavailable" },
  captureStatus: "UNAVAILABLE",
  captureBlocker: "CAPTURE_ADMISSION_BLOCKER",
  upload: null,
  imageReceipt: null,
  buffer: { kind: "none", bytes: 0 },
  inference: null,
  diagnosis: null
});

const CAMERA_NON_IMAGE_BUFFER = Object.freeze({
  cameraId: "cam-greenhouse-03",
  heartbeatAt: "2026-12-12T09:14:59Z",
  captureRequest: { id: "cap-00043", requestedAt: "2026-12-12T09:15:01Z", status: "buffer_received" },
  captureStatus: "BUFFER_RECEIVED",
  captureBlocker: null,
  upload: { state: "not_started", note: "No image to upload." },
  imageReceipt: null,
  buffer: { kind: "non-image-buffer", bytes: 32, note: "32-byte test buffer; header check failed, so it is not an image." },
  inference: null,
  diagnosis: null
});

const CAMERA_IMAGE_RECEIVED_NO_DIAGNOSIS = Object.freeze({
  cameraId: "cam-greenhouse-04",
  heartbeatAt: "2026-12-12T09:14:59Z",
  captureRequest: { id: "cap-00044", requestedAt: "2026-12-12T09:15:01Z", status: "completed" },
  captureStatus: "COMPLETED",
  captureBlocker: null,
  upload: { state: "uploaded", note: "Bytes accepted by the fixture adapter." },
  imageReceipt: { receiptId: "rcpt-00044", bytes: 184320, contentType: "image/jpeg", checksum: "fixture-checksum-44" },
  buffer: { kind: "image", bytes: 184320 },
  inference: { state: "not_requested" },
  diagnosis: null
});

export const CAMERA_FIXTURES = Object.freeze({
  heartbeatOnly: CAMERA_HEARTBEAT_ONLY,
  unavailable: CAMERA_UNAVAILABLE,
  nonImageBuffer: CAMERA_NON_IMAGE_BUFFER,
  imageReceivedNoDiagnosis: CAMERA_IMAGE_RECEIVED_NO_DIAGNOSIS
});

export function cameraStageCount(camera) {
  return camera ? CAMERA_STAGES.filter((stage) => camera[stage] !== null && camera[stage] !== undefined).length : 0;
}

/* ------------------------------------------------------------------ */
/* Alerts                                                              */
/* ------------------------------------------------------------------ */

const ALERT_SEQUENCE = Object.freeze([
  {
    id: "alert-00021",
    title: "Soil moisture below threshold",
    severity: "warning",
    severitySource: "synthetic",
    lifecycle: "intent",
    at: "2026-12-12T09:12:00Z",
    detail: "Fixture threshold crossed; intent recorded only."
  },
  {
    id: "alert-00021",
    title: "Soil moisture below threshold",
    severity: "warning",
    severitySource: "synthetic",
    lifecycle: "feedback",
    at: "2026-12-12T09:12:01Z",
    detail: "A delivery attempt was reported by the fixture channel."
  },
  {
    id: "alert-00021",
    title: "Soil moisture below threshold",
    severity: "warning",
    severitySource: "synthetic",
    lifecycle: "acknowledged",
    at: "2026-12-12T09:12:04Z",
    detail: "Operator acknowledgement recorded."
  },
  {
    id: "alert-00021",
    title: "Soil moisture below threshold",
    severity: "warning",
    severitySource: "synthetic",
    lifecycle: "resolved",
    at: "2026-12-12T09:31:00Z",
    detail: "Reading returned to range; resolution recorded."
  },
  {
    id: "alert-00022",
    title: "Vent window B fault",
    severity: "fault",
    severitySource: "reported",
    lifecycle: "unknown_offline",
    at: "2026-12-12T09:10:03Z",
    detail: "The adapter reported a driver fault; no resolution is available in this fixture."
  },
  {
    id: "alert-00023",
    title: "Stale pressure reading",
    severity: "warning",
    severitySource: "synthetic",
    lifecycle: "expired",
    at: "2026-12-12T09:15:05Z",
    detail: "The alert's validity window closed without a resolution."
  },
  {
    id: "alert-00021",
    title: "Soil moisture below threshold (duplicate)",
    severity: "warning",
    severitySource: "synthetic",
    lifecycle: "duplicate",
    at: "2026-12-12T09:12:02Z",
    detail: "Same alert delivered twice; deduplicated by alert id."
  }
]);

const ALERT_RECONNECT = Object.freeze([
  {
    id: "alert-00026",
    title: "Reconnected after transport interruption",
    severity: "info",
    severitySource: "reported",
    lifecycle: "intent",
    at: "2026-12-12T09:21:03Z",
    detail: "Session reconnected; cached alerts were retained and no new values were invented."
  },
  {
    id: "alert-00021",
    title: "Soil moisture below threshold",
    severity: "warning",
    severitySource: "synthetic",
    lifecycle: "acknowledged",
    at: "2026-12-12T09:21:04Z",
    detail: "The previously acknowledged alert remains acknowledged after reconnection."
  }
]);

const ALERT_REBOOT = Object.freeze([
  {
    id: "alert-00027",
    title: "Controller rebooted",
    severity: "info",
    severitySource: "reported",
    lifecycle: "intent",
    at: "2026-12-12T09:22:00Z",
    detail: "Fixture reports a reboot; in-memory state is reported as unknown rather than restored."
  },
  {
    id: "alert-00021",
    title: "Soil moisture below threshold",
    severity: "warning",
    severitySource: "synthetic",
    lifecycle: "unknown_offline",
    at: "2026-12-12T09:22:01Z",
    detail: "After the reboot the acknowledgement state is unknown; it is not silently reset to intent."
  }
]);

const ALERT_PARTIAL = Object.freeze([
  {
    id: "alert-00028",
    title: "Partial delivery feedback",
    severity: "warning",
    severitySource: "reported",
    lifecycle: "feedback",
    at: "2026-12-12T09:23:00Z",
    detail: "One channel reported a delivery attempt; the other did not. Partial feedback is not treated as full delivery."
  },
  {
    id: "alert-00028",
    title: "Partial delivery feedback",
    severity: "warning",
    severitySource: "reported",
    lifecycle: "unknown_offline",
    at: "2026-12-12T09:23:01Z",
    detail: "The unanswered channel is unknown; no success is inferred from the partial report."
  }
]);

const ALERT_UNKNOWN_DELIVERY = Object.freeze([
  {
    id: "alert-00029",
    title: "Delivery outcome unknown",
    severity: "warning",
    severitySource: "reported",
    lifecycle: "unknown_offline",
    at: "2026-12-12T09:24:00Z",
    detail: "The adapter returned no delivery confirmation; the outcome is unknown, not delivered and not failed."
  }
]);

export const ALERT_FIXTURES = Object.freeze({
  sequence: ALERT_SEQUENCE,
  reconnection: ALERT_RECONNECT,
  reboot: ALERT_REBOOT,
  partialFailure: ALERT_PARTIAL,
  unknownDelivery: ALERT_UNKNOWN_DELIVERY
});

export function dedupeAlerts(alerts) {
  const seen = new Map();
  for (const alert of alerts) {
    if (!seen.has(alert.id)) seen.set(alert.id, []);
    seen.get(alert.id).push(alert);
  }
  return seen;
}

export function summariseAlertRecords(alerts) {
  const ids = new Set();
  const lifecycleKeys = new Map();
  for (const alert of alerts) {
    ids.add(alert.id);
    const key = `${alert.id}\u0000${alert.lifecycle}`;
    lifecycleKeys.set(key, (lifecycleKeys.get(key) ?? 0) + 1);
  }
  let trueDuplicateRecords = 0;
  for (const count of lifecycleKeys.values()) trueDuplicateRecords += Math.max(0, count - 1);
  return Object.freeze({
    records: alerts.length,
    distinctIds: ids.size,
    distinctLifecycleStates: lifecycleKeys.size,
    lifecycleTransitions: Math.max(0, lifecycleKeys.size - ids.size),
    trueDuplicateRecords,
    acknowledged: alerts.filter((alert) => alert.lifecycle === "acknowledged").length,
    resolved: alerts.filter((alert) => alert.lifecycle === "resolved").length,
    expired: alerts.filter((alert) => alert.lifecycle === "expired").length,
    unknownOffline: alerts.filter((alert) => alert.lifecycle === "unknown_offline").length
  });
}

export function latestLifecycle(alerts) {
  const map = new Map();
  for (const alert of alerts) {
    const order = ALERT_LIFECYCLE.indexOf(alert.lifecycle);
    const current = map.get(alert.id);
    if (!current || order > current.order) map.set(alert.id, { alert, order });
  }
  return new Map([...map].map(([id, entry]) => [id, entry.alert]));
}

/* ------------------------------------------------------------------ */
/* Recovery / reconnection                                             */
/* ------------------------------------------------------------------ */

const RECOVERY_SEQUENCE = Object.freeze([
  { at: "2026-12-12T09:20:00Z", phase: "connected", detail: "Mock source serving fixture bundle." },
  { at: "2026-12-12T09:20:11Z", phase: "disconnected", detail: "Session-local transport interruption simulated." },
  { at: "2026-12-12T09:20:12Z", phase: "stale", detail: "Cached readings retained and marked stale; no new values invented." },
  { at: "2026-12-12T09:21:03Z", phase: "reconnected", detail: "Fixture bundle re-read; provenance re-attached." },
  { at: "2026-12-12T09:21:04Z", phase: "resynced", detail: "Freshness recomputed against the new as-of time." }
]);

export const RECOVERY_FIXTURE = Object.freeze({
  sequence: RECOVERY_SEQUENCE,
  staleOnDisconnect: true,
  inventedValuesOnReconnect: false
});

export function recoveryPhase(name) {
  return RECOVERY_SEQUENCE.find((entry) => entry.phase === name)?.detail ?? null;
}
