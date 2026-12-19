/**
 * Closed state vocabularies for the four safety-sensitive domains.
 *
 * These are UI vocabularies, not backend enums. They exist so that a page
 * cannot invent a state that nothing in the repository defines, and so tests
 * can assert that each vocabulary stays closed.
 */

export const IRRIGATION_STATES = Object.freeze([
  "desired",
  "authorized",
  "acknowledged",
  "running",
  "confirmed",
  "unknown",
  "expired",
  "blocked"
]);

export const IRRIGATION_LABELS = Object.freeze({
  desired: "Desired",
  authorized: "Authorised",
  acknowledged: "Acknowledgement received",
  running: "Running (reported)",
  confirmed: "Physically confirmed",
  unknown: "Unknown",
  expired: "Expired",
  blocked: "Blocked"
});

/**
 * Water accounting. The three quantities are intentionally separate: a command
 * acknowledgement is not delivery, and neither is a physical confirmation.
 */
export const WATER_ACCOUNTING = Object.freeze({
  reserved: "reserved",
  delivered: "delivered",
  uncertain: "uncertain"
});

export const VENT_WINDOW_STATES = Object.freeze([
  "idle",
  "commanded",
  "acknowledged",
  "moving",
  "open",
  "closed",
  "fault",
  "blocked",
  "unknown"
]);

export const VENT_WINDOW_LABELS = Object.freeze({
  idle: "Idle",
  commanded: "Command issued",
  acknowledged: "Acknowledgement received",
  moving: "Moving (reported)",
  open: "Open (reported)",
  closed: "Closed (reported)",
  fault: "Fault",
  blocked: "Blocked",
  unknown: "Unknown"
});

/** Camera pipeline stages. They are ordered but never collapsed. */
export const CAMERA_STAGES = Object.freeze([
  "identity",
  "heartbeat",
  "capture_request",
  "capture_status",
  "upload",
  "image_received",
  "inference",
  "diagnosis"
]);

export const CAMERA_STAGE_LABELS = Object.freeze({
  identity: "Camera identity",
  heartbeat: "Heartbeat",
  capture_request: "Capture request",
  capture_status: "Capture status",
  upload: "Upload",
  image_received: "Image receipt",
  inference: "Inference",
  diagnosis: "Diagnosis"
});

export const CAMERA_BUFFER_KINDS = Object.freeze({
  IMAGE: "image",
  NON_IMAGE: "non-image-buffer",
  NONE: "none"
});

export const ALERT_LIFECYCLE = Object.freeze([
  "intent",
  "feedback",
  "acknowledged",
  "resolved",
  "expired",
  "duplicate",
  "unknown_offline"
]);

export const ALERT_LIFECYCLE_LABELS = Object.freeze({
  intent: "Intent recorded",
  feedback: "Feedback reported",
  acknowledged: "Acknowledged",
  resolved: "Resolved",
  expired: "Expired",
  duplicate: "Duplicate",
  unknown_offline: "Unknown / offline"
});

export const SEVERITY_SOURCES = Object.freeze({
  SYNTHETIC: "synthetic",
  REPORTED: "reported"
});

export function isIrrigationState(value) {
  return IRRIGATION_STATES.includes(value);
}

export function isVentWindowState(value) {
  return VENT_WINDOW_STATES.includes(value);
}

export function isAlertLifecycleState(value) {
  return ALERT_LIFECYCLE.includes(value);
}
