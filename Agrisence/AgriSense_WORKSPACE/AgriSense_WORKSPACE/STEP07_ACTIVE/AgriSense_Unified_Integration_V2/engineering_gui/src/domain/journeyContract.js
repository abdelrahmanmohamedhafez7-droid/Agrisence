/**
 * Source-backed per-journey contract metadata.
 *
 * These entries describe what a journey view may show and which components it
 * may render. They never authorise an action: every entry keeps the fixture
 * boundary that the journey definitions state (actuation: none).
 */
export const JOURNEY_CONTRACTS = Object.freeze({
  "open_field:plant_selected_crop": Object.freeze({
    requiredInputs: ["crop"],
    optionalInputs: ["local note"],
    unavailableInputs: ["seed command", "irrigation command", "actuator command"],
    backend: {
      canonicalInputs: "not pinned for this journey; the read-only adapter exposes only allowlisted GET data routes",
      allowlistedReads: ["/api/v1/profiles/crops"],
      source: "READ_ONLY_ADAPTER_ALLOWLIST.json v3; no journey-specific request schema or execution endpoint is pinned"
    },
    mockEditable: ["crop", "note"],
    restriction: "Preplant view: no seed, irrigation or actuator command is issued; the fixture renders a plan only.",
    components: Object.freeze(["model_presence", "actuation"])
  }),
  "open_field:recommend_crop": Object.freeze({
    requiredInputs: [],
    optionalInputs: ["local note"],
    unavailableInputs: ["ranking output", "inference result"],
    backend: {
      canonicalInputs: "not pinned; no ranking or inference endpoint is eligible for READ_ONLY_BACKEND",
      allowlistedReads: [],
      source: "READ_ONLY_ADAPTER_ALLOWLIST.json v3; ranking is explicitly unavailable in this shell"
    },
    mockEditable: ["note"],
    restriction: "Open-field recommendation view: the shell lists configured crops; it does not rank them or run a model.",
    components: Object.freeze(["ranking"])
  }),
  "open_field:monitor_existing_crop": Object.freeze({
    requiredInputs: ["crop"],
    optionalInputs: ["local note"],
    unavailableInputs: ["control command", "irrigation command"],
    backend: {
      canonicalInputs: "not pinned for this journey; an existing crop identifier is required by the fixture view only",
      allowlistedReads: ["/api/v1/sensors/registry"],
      source: "READ_ONLY_ADAPTER_ALLOWLIST.json v3; no journey-specific request schema is pinned"
    },
    mockEditable: ["crop", "note"],
    restriction: "Open-field monitoring: no greenhouse ventilation applies and nothing is commanded.",
    components: Object.freeze(["monitoring", "irrigation_lifecycle"])
  }),
  "greenhouse:plant_selected_crop": Object.freeze({
    requiredInputs: ["crop"],
    optionalInputs: ["local note"],
    unavailableInputs: ["valve command", "window command", "inference"],
    backend: {
      canonicalInputs: "not pinned for this journey; crop selection is a fixture-view constraint, not a backend execution request",
      allowlistedReads: ["/api/v1/profiles/crops"],
      source: "READ_ONLY_ADAPTER_ALLOWLIST.json v3; no journey-specific request schema is pinned"
    },
    mockEditable: ["crop", "note"],
    restriction: "Greenhouse planting: the irrigation and window records are fixtures; no command is issued.",
    components: Object.freeze(["model_presence", "actuation", "irrigation_lifecycle", "ventilation"])
  }),
  "greenhouse:recommend_crop": Object.freeze({
    requiredInputs: [],
    optionalInputs: ["local note"],
    unavailableInputs: ["ranking output", "inference result", "fallback model substitution"],
    backend: {
      canonicalInputs: "not pinned; no ranking, fallback substitution or inference endpoint is eligible for READ_ONLY_BACKEND",
      allowlistedReads: [],
      source: "READ_ONLY_ADAPTER_ALLOWLIST.json v3; unsupported-crop behavior is a fixture limitation, not a backend promise"
    },
    mockEditable: ["note"],
    restriction: "Unsupported-crop case: the requested crop has no trained model; the shell reports the gap and does not substitute another model.",
    components: Object.freeze(["ranking", "model_presence"])
  }),
  "greenhouse:monitor_existing_crop": Object.freeze({
    requiredInputs: ["crop"],
    optionalInputs: ["local note"],
    unavailableInputs: ["capture execution", "diagnosis", "window command"],
    backend: {
      canonicalInputs: "not pinned for this journey; an existing crop identifier is required by the fixture view only",
      allowlistedReads: ["/api/v1/sensors/registry"],
      source: "READ_ONLY_ADAPTER_ALLOWLIST.json v3; no journey-specific request schema is pinned"
    },
    mockEditable: ["crop", "note"],
    restriction: "Greenhouse monitoring: a heartbeat is not a capture; the capture blocker is preserved and no diagnosis is fabricated.",
    components: Object.freeze(["monitoring", "camera_capture"])
  })
});

export function contractFor(journeyId) {
  const id = typeof journeyId === "string" ? journeyId : "";
  return Object.prototype.hasOwnProperty.call(JOURNEY_CONTRACTS, id) ? JOURNEY_CONTRACTS[id] : null;
}
