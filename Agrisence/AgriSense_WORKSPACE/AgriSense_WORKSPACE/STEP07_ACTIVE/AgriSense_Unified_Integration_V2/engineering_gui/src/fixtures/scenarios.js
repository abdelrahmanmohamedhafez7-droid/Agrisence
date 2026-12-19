/**
 * The six journey fixtures (J1–J6).
 *
 * A scenario is a description of a *view*, not a run. Selecting a scenario
 * changes which fixture records the pages render; it never issues a request and
 * never authorises an action. Each scenario states its own limits.
 */
import { assertJourneyId } from "../domain/journeys.js";
import { nominalReadings } from "./channels.js";

function pick(readings, ids) {
  return readings.filter((r) => ids.includes(r.channel));
}

function scenario(id, journeyId, overrides) {
  assertJourneyId(journeyId);
  return Object.freeze({
    id,
    journeyId,
    environment: journeyId.split(":")[0],
    intent: journeyId.split(":")[1],
    actuation: "none",
    summary: "",
    crop: null,
    model: null,
    readings: [],
    windows: [],
    irrigation: null,
    camera: null,
    alerts: [],
    timeline: [],
    recovery: null,
    degraded: false,
    ...overrides
  });
}

const J1 = scenario("j1-open-field-plant", "open_field:plant_selected_crop", {
  summary: "Open-field planting window for a selected crop. Fixtures only: no seed, irrigation or actuator command is issued.",
  crop: { id: "tomato", label: "Tomato", modelStatus: "trained" },
  model: { id: "crop-router/tomato", status: "configured", note: "Model availability is a configuration fact, not a prediction." },
  readings: pick(nominalReadings(), [
    "temperature", "humidity", "soil_temperature", "soil_moisture", "soil_ph", "illuminance"
  ]),
  timeline: [
    { at: "2026-12-12T09:14:58Z", kind: "plan_loaded", provenance: "operation", label: "Journey plan loaded from the fixture graph." },
    { at: "2026-12-12T09:15:00Z", kind: "readings_rendered", provenance: "synthetic", label: "Six synthetic channel readings rendered." }
  ]
});

const J2 = scenario("j2-open-field-recommend", "open_field:recommend_crop", {
  summary: "Recommendation view. The shell displays the candidate list; it does not rank crops or run a model.",
  crop: null,
  model: { id: "crop-router/registry", status: "configured", note: "Two crops are configured in the repository; recommendation logic is not duplicated here." },
  readings: pick(nominalReadings(), ["temperature", "humidity", "soil_moisture", "soil_ph", "soil_ec", "soil_nitrogen"]),
  timeline: [
    { at: "2026-12-12T09:14:59Z", kind: "registry_read", provenance: "operation", label: "Configured crop list read from the fixture registry." }
  ]
});

const J3 = scenario("j3-open-field-monitor", "open_field:monitor_existing_crop", {
  summary: "Monitoring view for an established crop. One channel is deliberately stale so the gap is visible rather than smoothed.",
  crop: { id: "cucumber", label: "Cucumber", modelStatus: "trained" },
  model: { id: "crop-router/cucumber", status: "configured", note: "Model presence is not evidence of current model quality." },
  readings: [
    ...pick(nominalReadings(), ["temperature", "humidity", "soil_moisture", "soil_temperature", "soil_ph", "illuminance", "pressure"]),
    {
      channel: "flow_pulses",
      value: null,
      unit: "count",
      provenance: "synthetic",
      quality: "missing",
      timestamp: null,
      freshness: "unknown",
      synthetic: true,
      note: "No pulse reading in this window; shown as a gap."
    }
  ],
  timeline: [
    { at: "2026-12-12T09:14:57Z", kind: "plan_loaded", provenance: "operation", label: "Monitoring plan loaded." },
    { at: "2026-12-12T09:15:00Z", kind: "gap_recorded", provenance: "synthetic", label: "flow_pulses absent; no zero substituted." }
  ]
});

const J4 = scenario("j4-greenhouse-plant", "greenhouse:plant_selected_crop", {
  summary: "Greenhouse planting view. The irrigation lifecycle and the independent window identities are rendered from fixtures; nothing is commanded.",
  crop: { id: "tomato", label: "Tomato", modelStatus: "trained" },
  model: { id: "crop-router/tomato", status: "configured", note: "Configured, not evaluated." },
  readings: pick(nominalReadings(), ["temperature", "humidity", "pressure", "soil_moisture", "soil_temperature", "soil_ph", "illuminance"]),
  windows: [
    {
      id: "window-A",
      label: "Window A · north ridge",
      state: "acknowledged",
      outcome: "partial",
      history: [
        { at: "2026-12-12T09:10:02Z", state: "commanded", detail: "Command accepted by the fixture adapter." },
        { at: "2026-12-12T09:10:03Z", state: "acknowledged", detail: "Acknowledgement received; position not reported." },
        { at: "2026-12-12T09:10:04Z", state: "fault", detail: "Position feedback unavailable; no open/closed claim." }
      ]
    },
    {
      id: "window-B",
      label: "Window B · east ridge",
      state: "fault",
      outcome: "fault",
      history: [
        { at: "2026-12-12T09:10:02Z", state: "commanded", detail: "Command accepted by the fixture adapter." },
        { at: "2026-12-12T09:10:03Z", state: "fault", detail: "Driver reported an obstruction; no acknowledgement." }
      ]
    }
  ],
  irrigation: {
    operationId: "op-irr-0007",
    resourceId: "zone-north-bed-2",
    commandId: "cmd-irr-0007-01",
    state: "acknowledged",
    water: { reservedMl: 1200, deliveredMl: null, uncertainMl: null },
    history: [
      { at: "2026-12-12T09:02:00Z", state: "desired", detail: "Desired state recorded by the operator view." },
      { at: "2026-12-12T09:02:05Z", state: "authorized", detail: "Authorization recorded in the fixture adapter." },
      { at: "2026-12-12T09:02:06Z", state: "acknowledged", detail: "Valve controller acknowledged the command." }
    ]
  },
  timeline: [
    { at: "2026-12-12T09:02:06Z", kind: "irrigation_acknowledged", provenance: "operation", label: "Irrigation command acknowledged; delivery not confirmed." },
    { at: "2026-12-12T09:10:04Z", kind: "window_a_fault", provenance: "operation", label: "Window A position feedback unavailable." },
    { at: "2026-12-12T09:10:03Z", kind: "window_b_fault", provenance: "operation", label: "Window B driver fault." }
  ]
});

const J5 = scenario("j5-greenhouse-recommend", "greenhouse:recommend_crop", {
  summary: "Recommendation view where the requested crop has no trained model. The shell reports the gap; it does not substitute another model.",
  crop: null,
  model: { id: "crop-router/wheat", status: "unsupported", note: "Requested crop has no trained model in this repository; archived profiles exist but are not eligible." },
  readings: pick(nominalReadings(), ["temperature", "humidity", "soil_moisture", "soil_ph", "soil_ec"]),
  degraded: true,
  timeline: [
    { at: "2026-12-12T09:14:59Z", kind: "model_lookup", provenance: "operation", label: "Requested crop has no trained model; no fallback applied." }
  ]
});

const J6 = scenario("j6-greenhouse-monitor", "greenhouse:monitor_existing_crop", {
  summary: "Monitoring view with a camera heartbeat and an unavailable capture path. The durable capture blocker is preserved; no image or diagnosis is fabricated.",
  crop: { id: "cucumber", label: "Cucumber", modelStatus: "trained" },
  model: { id: "crop-router/cucumber", status: "configured", note: "Configured, not evaluated." },
  readings: pick(nominalReadings(), ["temperature", "humidity", "pressure", "soil_moisture", "soil_temperature", "illuminance", "raw_adc"]),
  camera: {
    cameraId: "cam-greenhouse-02",
    heartbeatAt: "2026-12-12T09:14:59Z",
    captureRequest: { id: "cap-00042", requestedAt: "2026-12-12T09:15:01Z", status: "unavailable" },
    captureStatus: "UNAVAILABLE",
    captureBlocker: "CAPTURE_ADMISSION_BLOCKER",
    captureBlockerDetail: "capture_status is an accepted F01 up kind but is excluded from INBOUND_DELIVERY_KINDS; no F02 capture path exists.",
    upload: null,
    imageReceipt: null,
    buffer: { kind: "non-image-buffer", bytes: 0, note: "Empty test buffer; not an image." },
    inference: null,
    diagnosis: null
  },
  alerts: [
    {
      id: "alert-00019",
      title: "Camera capture unavailable",
      severity: "warning",
      severitySource: "synthetic",
      lifecycle: "intent",
      detail: "The fixture reports an unavailable capture path; no image was requested or received."
    }
  ],
  timeline: [
    { at: "2026-12-12T09:14:59Z", kind: "heartbeat", provenance: "operation", label: "Heartbeat received; liveness only, not image health." },
    { at: "2026-12-12T09:15:01Z", kind: "capture_unavailable", provenance: "operation", label: "Capture request declined; blocker retained." }
  ]
});

export const SCENARIOS = Object.freeze([J1, J2, J3, J4, J5, J6]);
export const SCENARIO_BY_ID = Object.freeze(Object.fromEntries(SCENARIOS.map((s) => [s.id, s])));
export const SCENARIO_BY_JOURNEY = Object.freeze(Object.fromEntries(SCENARIOS.map((s) => [s.journeyId, s])));

export function getScenario(id) {
  return SCENARIO_BY_ID[id] ?? null;
}

export function scenarioForJourney(journeyId) {
  return SCENARIO_BY_JOURNEY[journeyId] ?? null;
}

export function scenarioList() {
  return SCENARIOS;
}
