/** Camera: identity, heartbeat, capture, receipt, inference and diagnosis stay separate. */
import { badge, callout, table, el } from "../components/status.js";
import { CAMERA_STAGES, CAMERA_STAGE_LABELS, CAMERA_BUFFER_KINDS } from "../domain/states.js";
import { pageHeader, provenanceFooter, dataSourceLine, section, capabilityDisclosure } from "./common.js";

const STAGE_BADGE = Object.freeze({
  identity: ["healthy", "Known"],
  heartbeat: ["healthy", "Live"],
  capture_request: ["warning", "Requested"],
  capture_status: ["warning", "Reported"],
  upload: ["warning", "Reported"],
  image_received: ["healthy", "Received"],
  inference: ["unknown", "Not performed"],
  diagnosis: ["unknown", "Not performed"]
});

function stageState(camera, stage) {
  switch (stage) {
    case "identity": return camera.cameraId ? "present" : "absent";
    case "heartbeat": return camera.heartbeatAt ? "present" : "absent";
    case "capture_request": return camera.captureRequest ? camera.captureRequest.status : "not_requested";
    case "capture_status": return camera.captureStatus ?? "not_reported";
    case "upload": return camera.upload ? camera.upload.state : "not_started";
    case "image_received": return camera.imageReceipt ? "received" : "absent";
    case "inference": return camera.inference ? camera.inference.state : "not_requested";
    case "diagnosis": return camera.diagnosis ? camera.diagnosis.state : "not_available";
    default: return "unknown";
  }
}

export function renderCamera(container, ctx) {
  const camera = ctx.camera ?? ctx.snapshot?.camera?.unavailable;
  container.appendChild(pageHeader(ctx.t("page.camera.title"),
    "Capture identity, heartbeat, capture status, upload and image receipt are distinct from inference and diagnosis. A buffer that is not an image is never rendered as a photograph.", {
      status: badge(camera?.captureBlocker ? "fault" : camera?.imageReceipt ? "healthy" : "warning", camera?.captureStatus ?? ctx.t("label.unknown"))
    }));

  const body = document.createElement("div");
  body.className = "page__body";
  body.appendChild(dataSourceLine(ctx.snapshot?.source ?? ctx.profileId ?? "MOCK", ctx.profileId ?? "MOCK"));

  if (!camera) {
    body.appendChild(callout("unavailable", ctx.t("state.unavailable"), "No camera fixture is loaded."));
    container.appendChild(body);
    return;
  }

  const variants = document.createElement("div");
  variants.className = "sensor-filters";
  for (const key of Object.keys(ctx.snapshot.camera)) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "button";
    button.textContent = key;
    button.setAttribute("aria-pressed", String(ctx.cameraVariant === key));
    button.addEventListener("click", () => ctx.onCameraVariant?.(key));
    variants.appendChild(button);
  }
  body.appendChild(variants);

  const identity = section("Identity and heartbeat", "liveness is not image health");
  identity.appendChild(table(["Field", "Value"], [
    ["camera id", camera.cameraId],
    ["heartbeat at", camera.heartbeatAt ?? "—"],
    ["heartbeat meaning", "liveness signal only; it does not imply that a capture path works"]
  ]));
  body.appendChild(identity);
  body.appendChild(callout("warning", "Heartbeat is not capture", "A heartbeat proves liveness only. It says nothing about whether a capture request can be admitted or whether an image was received."));

  const stageList = section("Pipeline stages", "each stage reports only what exists");
  const stageRows = CAMERA_STAGES.map((stage) => {
    const state = stageState(camera, stage);
    const badgeKind = stage === "image_received" && state === "received" ? "healthy"
      : stage === "diagnosis" ? "unknown"
      : stage === "inference" ? "unknown"
      : state === "absent" || state === "not_requested" || state === "not_available" || state === "not_started" ? "offline"
      : "warning";
    return [stage, STAGE_BADGE[stage]?.[1] ?? stage, badge(badgeKind, String(state))];
  });
  stageList.appendChild(table(["Stage", "Label", "Reported value"], stageRows));
  body.appendChild(stageList);

  const frameSection = section("Buffer and receipt", "rendering rules are enforced here");
  const frame = document.createElement("div");
  frame.className = "camera__frame";
  const buffer = camera.buffer ?? { kind: "none" };
  if (buffer.kind === CAMERA_BUFFER_KINDS.IMAGE && camera.imageReceipt) {
    frame.dataset.kind = "image";
    const placeholder = document.createElement("p");
    placeholder.className = "camera__placeholder";
    placeholder.textContent = `image/jpeg received · ${camera.imageReceipt.bytes} bytes · receipt ${camera.imageReceipt.receiptId}`;
    frame.appendChild(placeholder);
  } else if (buffer.kind === CAMERA_BUFFER_KINDS.NON_IMAGE) {
    frame.dataset.kind = "buffer";
    const placeholder = document.createElement("p");
    placeholder.className = "camera__placeholder";
    placeholder.textContent = `Not an image (${buffer.bytes} bytes). Rendered as a labelled placeholder; it is not displayed as a photograph.`;
    frame.appendChild(placeholder);
  } else {
    frame.dataset.kind = "none";
    const placeholder = document.createElement("p");
    placeholder.className = "camera__placeholder";
    placeholder.textContent = "No buffer received in this fixture.";
    frame.appendChild(placeholder);
  }
  frameSection.appendChild(frame);
  if (buffer.kind !== CAMERA_BUFFER_KINDS.IMAGE) {
    frameSection.appendChild(callout("unavailable", "Not decoded as JPEG", "The shell never decodes a buffer whose kind is not `image`; no canvas, Image element or byte-to-picture path exists in this page."));
  }
  frameSection.appendChild(table(["Field", "Value"], [
    ["buffer kind", buffer.kind],
    ["buffer bytes", buffer.bytes ?? "—"],
    ["image receipt", camera.imageReceipt ? `${camera.imageReceipt.receiptId} · ${camera.imageReceipt.contentType}` : "none"],
    ["upload", camera.upload ? camera.upload.state : "not started"]
  ]));
  body.appendChild(frameSection);

  const blocker = section("Capture admission", "the durable blocker is preserved, not bypassed");
  if (camera.captureBlocker) {
    blocker.appendChild(callout("fault", "Capture unavailable", `${camera.captureBlocker}: ${camera.captureBlockerDetail ?? ""}`));
  } else {
    blocker.appendChild(callout("healthy", "No blocker recorded", "This fixture does not claim a capture path; it only shows what a receipt would look like."));
  }
  body.appendChild(blocker);

  const inference = section("Inference and diagnosis", "never fabricated");
  inference.appendChild(table(["Stage", "State", "Note"], [
    ["inference", camera.inference ? camera.inference.state : "not_requested", camera.inference?.note ?? "No inference was executed in this fixture."],
    ["diagnosis", camera.diagnosis ? camera.diagnosis.state : "not_available", camera.diagnosis?.note ?? "A diagnosis is not derived from a buffer, an upload or a receipt."]
  ]));
  inference.appendChild(callout("warning", "No fabricated diagnosis", "A non-image buffer, an empty upload or a missing receipt cannot produce a diagnosis. The shell reports the absence instead of filling it."));
  body.appendChild(inference);

  // The camera lifecycle, stated stage by stage in this profile. Every stage that the
  // deployment cannot serve is named as unavailable with its reason; none is drawn as a
  // greyed-out success.
  const liveCamera = ctx.profileId === "SIMULATION" || ctx.profileId === "HARDWARE_MONITORING";
  const lifecycle = section("Camera lifecycle in this profile", "commission → heartbeat → capture request → receipt → inference");
  const capture = ctx.snapshot?.camera?.unavailable ?? null;
  lifecycle.appendChild(table(["Stage", "State", "Basis"], [
    ["Commission", liveCamera ? "not commissioned" : "fixture only",
      liveCamera ? "The backend exposes no camera registry or commissioning route; no device identity is asserted." : "MOCK shows a fixture camera identity; no device exists."],
    ["Heartbeat", "none received",
      "No heartbeat route is exposed, so no liveness signal exists. A missing heartbeat is shown as absent, never as healthy or as stale-by-assumption."],
    ["Capture request", "durable, worker-executed",
      "A request is created when the durable worker executes an armed camera schedule (POST /api/v1/g02/scheduler/schedules arms it; python -m services.g02 --once runs it). The studio lists requests and cannot mint one."],
    ["Image receipt", "operator upload against a request",
      "The frame is the file the operator selects, uploaded to POST /api/v1/captures against a real pending request. G03 returns a durable receipt; the studio never presents it as a camera capture. Approved inference is also available on the same frame through POST /api/v1/disease/predict."],
    ["Inference", liveCamera ? "available on the registered job" : "not executable",
      liveCamera ? "POST /api/v1/captures/{capture_id}/inference executes G03's registered job through the approved runtime; a runtime that cannot be imported is reported as MODEL_RUNTIME_UNAVAILABLE rather than replaced by a label." : "MOCK executes nothing; the fixtures illustrate the shape of a result."],
    ["Diagnosis", "not asserted",
      "A prediction is not an authorization and not a specialist diagnosis. The studio repeats the service's own release status."]
  ]));
  if (capture?.reason) lifecycle.appendChild(el("p", "small muted", capture.reason));
  body.appendChild(lifecycle);

  container.appendChild(body);
  container.appendChild(capabilityDisclosure("camera"));

  container.appendChild(provenanceFooter(ctx.snapshot));
}
