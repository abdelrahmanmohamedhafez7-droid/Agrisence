/**
 * Live-action surface for the SIMULATION profile.
 *
 * The panel is deliberately blunt: it names the endpoint each button calls, shows the
 * HTTP status and the backend's own answer, and refuses to run anything when the
 * profile is not SIMULATION. Nothing here decides a rule, schedules work or writes to
 * a store directly — every action is a request the backend may refuse.
 */
import { SourceError } from "./api/errors.js";
import { STATUS, capabilitiesFor } from "./api/capabilities.js";
import { observationSupport } from "./domain/journeyPresets.js";
import { SYNTHETIC_INPUT_BOUNDS, DECLARED_SYNTHETIC_DEFAULTS, validateSyntheticInputs } from "./api/backendAdapter.js";

function el(tag, className = null, text = null) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== null) node.textContent = text;
  return node;
}

/** Compact status chip used next to each action. */
function actionResultNode(entry) {
  const card = el("div", "state-card");
  card.dataset.state = entry.ok ? "ready" : "error";
  const head = el("p", "state-card__title", `${entry.ok ? "✓" : "✕"} ${entry.label}`);
  const detail = el("p", "state-card__detail", entry.message);
  card.append(head, detail);
  if (entry.endpoint) {
    const endpoint = el("p", "small muted", `boundary: ${entry.endpoint}`);
    card.appendChild(endpoint);
  }
  if (entry.payload) {
    const pre = el("pre", "code-block");
    pre.textContent = entry.payload;
    card.appendChild(pre);
  }
  return card;
}

export function renderActionResult(container, ctx) {
  if (!ctx.actionLog?.length) return;
  const section = el("section", "panel");
  section.appendChild(el("h2", null, "Actions performed in this session"));
  for (const entry of ctx.actionLog.slice().reverse()) {
    section.appendChild(actionResultNode(entry));
  }
  container.appendChild(section);
}

/** Capability table for the current page: implemented / unavailable / external. */
export function renderCapabilityTable(container, ctx, page) {
  const entries = capabilitiesFor(page);
  if (!entries.length) return;
  const section = el("section", "panel");
  section.appendChild(el("h2", null, "Capabilities on this page"));
  section.appendChild(el("p", "small muted",
    "Reconciled against the integrated backend. Unavailable and external capabilities are stated, never simulated."));
  const table = el("table", "table");
  const head = el("thead");
  const headRow = el("tr");
  for (const label of ["Capability", "Status", "Boundary or reason"]) headRow.appendChild(el("th", null, label));
  head.appendChild(headRow);
  table.appendChild(head);
  const body = el("tbody");
  for (const entry of entries) {
    const row = el("tr");
    row.dataset.capability = entry.id;
    row.dataset.status = entry.status;
    row.appendChild(el("td", null, entry.label));
    const statusCell = el("td");
    const chip = el("span", `chip chip--${entry.status}`);
    chip.dataset.status = entry.status;
    chip.textContent = entry.status === STATUS.IMPLEMENTED
      ? "implemented"
      : entry.status === STATUS.UNAVAILABLE ? "unavailable" : "external dependency";
    statusCell.appendChild(chip);
    row.appendChild(statusCell);
    row.appendChild(el("td", "small", entry.route
      ? `${entry.route.method} ${entry.route.path}${entry.note ? ` — ${entry.note}` : ""}`
      : entry.reason ?? ""));
    body.appendChild(row);
  }
  table.appendChild(body);
  section.appendChild(table);
  container.appendChild(section);
}

/**
 * Runs one action and appends its outcome to the session log. The caller decides what
 * to do afterwards (usually: refresh so the page shows authoritative state again).
 */
export async function runAction(ctx, label, endpoint, operation) {
  if (ctx.profileId !== "SIMULATION") {
    throw new SourceError(
      `actions are only available in SIMULATION (current profile: ${ctx.profileId})`,
      "PROFILE_UNAVAILABLE"
    );
  }
  try {
    const result = await operation();
    const status = result?.status ?? 200;
    const ok = status >= 200 && status < 300;
    const body = result?.result ?? result;
    const detail = typeof body?.detail === "string"
      ? body.detail
      : body?.detail ? JSON.stringify(body.detail)
        : typeof body?.message === "string" ? body.message
          : typeof body?.reason === "string" ? body.reason : null;
    ctx.actionLog.push({
      ok,
      label,
      endpoint,
      at: new Date().toISOString(),
      status,
      message: ok
        ? `HTTP ${status} — the backend accepted the request${detail ? `: ${detail}` : ""}`
        : `HTTP ${status} — the backend refused the request; nothing was written${detail ? `: ${detail}` : ""}`,
      payload: summarize(body)
    });
    return result;
  } catch (error) {
    ctx.actionLog.push({
      ok: false,
      label,
      endpoint,
      at: new Date().toISOString(),
      status: null,
      message: error?.message ?? String(error),
      payload: null
    });
    throw error;
  }
}

function summarize(value) {
  if (!value) return null;
  try {
    const text = JSON.stringify(value, null, 2);
    return text.length > 1600 ? `${text.slice(0, 1600)}\n… (truncated in the panel; the export carries the full view)` : text;
  } catch {
    return String(value).slice(0, 400);
  }
}

/**
 * The journey runner: one row per canonical journey, with an editable crop and the
 * declared soil/greenhouse inputs. The result shown is the backend's response, not a
 * rendering of it.
 */
export function renderJourneyRunner(container, ctx) {
  const section = el("section", "panel");
  section.appendChild(el("h2", null, "Run a canonical journey against the backend"));
  const note = el("p", "small muted",
    "Each run posts to POST /api/v1/workflow/evaluate with the original journey id. The decision, the provenance and any refusal are the service's. The crop above is sent only by the journeys that require one; a recommendation journey never carries it.");
  section.appendChild(note);

  const controls = el("div", "control-row");
  const cropLabel = el("label", "control");
  cropLabel.appendChild(el("span", null, "Crop"));
  const cropSelect = el("select", "control__select");
  cropSelect.id = "journey-runner-crop";
  for (const crop of ["tomato", "cucumber"]) {
    const option = el("option", null, crop);
    option.value = crop;
    cropSelect.appendChild(option);
  }
  cropLabel.appendChild(cropSelect);
  controls.appendChild(cropLabel);

  const farmLabel = el("label", "control");
  farmLabel.appendChild(el("span", null, "Farm"));
  const farmInput = el("input", "control__input");
  farmInput.id = "journey-runner-farm";
  farmInput.value = "Riverside";
  farmLabel.appendChild(farmInput);
  controls.appendChild(farmLabel);

  const plotLabel = el("label", "control");
  plotLabel.appendChild(el("span", null, "Plot"));
  const plotInput = el("input", "control__input");
  plotInput.id = "journey-runner-plot";
  plotInput.value = "p1";
  plotLabel.appendChild(plotInput);
  controls.appendChild(plotLabel);
  section.appendChild(controls);

  const list = el("div", "action-list");
  const journeys = ctx.journeys ?? ctx.snapshot?.journeys ?? [];
  for (const journey of journeys) {
    const row = el("div", "action-row");
    row.dataset.journey = journey.id;
    const label = el("span", "action-row__label", journey.label);
    const button = el("button", "button");
    button.type = "button";
    button.id = `run-${journey.id.replace(/[^a-z0-9]+/gi, "-")}`;
    button.textContent = "Run";
    button.disabled = ctx.profileId !== "SIMULATION";
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await runAction(ctx, `Evaluate ${journey.id}`, "POST /api/v1/workflow/evaluate", () =>
          ctx.actions.evaluate(journey.id, {
            crop: cropSelect.value,
            farm: farmInput.value,
            plot: plotInput.value
          }));
        await ctx.actions.refresh();
      } finally {
        button.disabled = ctx.profileId !== "SIMULATION";
      }
    });
    row.append(label, button);
    list.appendChild(row);
  }
  section.appendChild(list);
  if (ctx.profileId !== "SIMULATION") {
    section.appendChild(el("p", "small muted", "Journeys execute only in SIMULATION; MOCK shows the historical fixtures and makes no request."));
  }
  container.appendChild(section);
}

/** Synthetic-input panel for the Sensor Studio. */
export function renderSyntheticInputs(container, ctx) {
  const section = el("section", "panel");
  section.appendChild(el("h2", null, "Synthetic input window"));
  section.appendChild(el("p", "small muted",
    "Six readings at five-minute spacing, sent to POST /api/v1/readings/batch through the trusted-adapter boundary. Every value is declared by you and labelled synthetic; none of it is a measurement."));

  const supported = observationSupport();
  const unavailable = supported.filter((entry) => !entry.supported);
  if (unavailable.length) {
    const list = el("ul", "small muted");
    for (const entry of unavailable) {
      const item = el("li", null, `${entry.label} (${entry.unit}) is not offered: ${entry.reason}`);
      list.appendChild(item);
    }
    section.appendChild(list);
  }

  // All ten trained features are editable: the model contract consumes ten, and a value
  // the operator cannot see or change would be a value nobody declared.
  const grid = el("div", "synthetic-grid");
  const inputs = new Map();
  for (const feature of Object.keys(SYNTHETIC_INPUT_BOUNDS)) {
    const spec = SYNTHETIC_INPUT_BOUNDS[feature];
    const wrapper = el("label", "control");
    wrapper.appendChild(el("span", null, `${spec.label} — ${feature} (${spec.unit})`));
    const input = el("input", "control__input");
    input.id = `synthetic-${feature}`;
    input.type = "number";
    input.step = String(spec.step);
    input.min = String(spec.min);
    input.max = String(spec.max);
    input.value = String(stagedSynthetic[feature] ?? DECLARED_SYNTHETIC_DEFAULTS[feature]);
    input.dataset.declared = "synthetic";
    wrapper.appendChild(input);
    grid.appendChild(wrapper);
    inputs.set(feature, input);
  }
  section.appendChild(grid);

  const validation = el("p", "small");
  validation.id = "synthetic-validation";
  validation.setAttribute("role", "status");
  validation.setAttribute("aria-live", "polite");
  section.appendChild(validation);

  // Typing validates immediately; the send refuses rather than clamping silently.
  const readInputs = () => {
    const values = {};
    for (const [feature, input] of inputs) values[feature] = input.value;
    return values;
  };
  const revalidate = () => {
    const checked = validateSyntheticInputs(readInputs());
    validation.textContent = checked.ok
      ? "All ten declared values are inside the input range. They are synthetic inputs, not measurements, and the range is a typo guard — not an agronomic limit."
      : checked.problems.map((problem) => problem.message).join(" ");
    validation.dataset.ok = String(checked.ok);
    return checked;
  };
  for (const [feature, input] of inputs) {
    input.addEventListener("input", () => {
      stagedSynthetic[feature] = input.value;
      revalidate();
    });
  }
  revalidate();

  const actions = el("div", "control-row");
  const send = el("button", "button");
  send.type = "button";
  send.id = "send-synthetic-window";
  send.textContent = "Send six synthetic readings";
  send.disabled = ctx.profileId !== "SIMULATION";
  send.addEventListener("click", async () => {
    // Validate the live DOM values, not a closure copy: a refresh may have replaced them.
    const live = {};
    for (const feature of inputs.keys()) {
      const node = document.getElementById(`synthetic-${feature}`);
      live[feature] = node ? node.value : stagedSynthetic[feature];
      stagedSynthetic[feature] = live[feature];
    }
    const checked = validateSyntheticInputs(live);
    if (!checked.ok) {
      ctx.actionLog.push({
        ok: false,
        label: "Ingest synthetic window",
        endpoint: "POST /api/v1/readings/batch",
        at: new Date().toISOString(),
        status: null,
        message: `Refused before sending: ${checked.problems.map((problem) => problem.message).join(" ")}`,
        payload: null
      });
      ctx.rerender?.();
      return;
    }
    send.disabled = true;
    try {
      await runAction(ctx, "Ingest synthetic window", "POST /api/v1/readings/batch", () =>
        ctx.actions.ingest({ ...checked.values, farm: "Riverside", plot: "p1" }));
      await ctx.actions.refresh();
    } finally {
      send.disabled = ctx.profileId !== "SIMULATION";
    }
  });
  actions.appendChild(send);

  const defaults = el("button", "button");
  defaults.type = "button";
  defaults.id = "reset-synthetic-inputs";
  defaults.textContent = "Restore declared defaults";
  defaults.disabled = ctx.profileId !== "SIMULATION";
  defaults.addEventListener("click", () => {
    stagedSynthetic = { ...DECLARED_SYNTHETIC_DEFAULTS };
    for (const [feature, input] of inputs) input.value = String(DECLARED_SYNTHETIC_DEFAULTS[feature]);
    revalidate();
  });
  actions.appendChild(defaults);

  const clear = el("button", "button");
  clear.type = "button";
  clear.id = "clear-buffer";
  clear.textContent = "Clear the in-memory buffer";
  clear.disabled = ctx.profileId !== "SIMULATION";
  clear.title = "DELETE /api/v1/readings for one scope; no durable record is deleted.";
  clear.addEventListener("click", async () => {
    clear.disabled = true;
    try {
      await runAction(ctx, "Clear climate buffer", "DELETE /api/v1/readings", () =>
        ctx.actions.reset());
      await ctx.actions.refresh();
    } finally {
      clear.disabled = ctx.profileId !== "SIMULATION";
    }
  });
  actions.appendChild(clear);
  section.appendChild(actions);
  container.appendChild(section);
}

/** Camera upload panel: real inference on a file the operator chooses. */
// A refresh replaces the whole panel, and a detached <input type=file> cannot be
// repopulated. Keep the staged File itself so a profile switch or a refresh between
// "choose file" and "run" cannot silently discard the operator's selection.
let stagedImage = null;

// Declared synthetic values survive a re-render. A refused send must not silently reset
// the numbers the operator typed; only the explicit "restore defaults" button does that.
let stagedSynthetic = { ...DECLARED_SYNTHETIC_DEFAULTS };

export function renderCameraUpload(container, ctx) {
  const section = el("section", "panel");
  section.appendChild(el("h2", null, "Upload an image for approved inference"));
  section.appendChild(el("p", "small muted",
    "The image is sent to POST /api/v1/disease/predict. The model identity, confidence and any refusal come back from the service; no capture is claimed because no camera is commissioned."));
  const row = el("div", "control-row");
  const fileLabel = el("label", "control");
  fileLabel.appendChild(el("span", null, "Image file"));
  const file = el("input", "control__input");
  file.type = "file";
  file.accept = "image/png,image/jpeg";
  file.id = "camera-upload";
  file.addEventListener("change", () => {
    stagedImage = file.files?.[0] ?? null;
  });
  fileLabel.appendChild(file);
  row.appendChild(fileLabel);

  const cropLabel = el("label", "control");
  cropLabel.appendChild(el("span", null, "Crop"));
  const crop = el("select", "control__select");
  crop.id = "camera-crop";
  for (const value of ["tomato", "cucumber"]) {
    const option = el("option", null, value);
    option.value = value;
    crop.appendChild(option);
  }
  cropLabel.appendChild(crop);
  row.appendChild(cropLabel);
  section.appendChild(row);

  const button = el("button", "button");
  button.type = "button";
  button.id = "run-inference";
  button.textContent = "Run inference";
  button.disabled = ctx.profileId !== "SIMULATION";
  button.addEventListener("click", async () => {
    // Prefer the live DOM input, fall back to the staged File from an earlier render.
    const liveInput = document.getElementById("camera-upload");
    const selected = liveInput?.files?.[0] ?? stagedImage ?? file.files?.[0];
    if (!selected) {
      ctx.actionLog.push({
        ok: false, label: "Inference", endpoint: "POST /api/v1/disease/predict",
        at: new Date().toISOString(), status: null,
        message: "choose an image file first", payload: null
      });
      await ctx.actions.refresh();
      return;
    }
    button.disabled = true;
    try {
      await runAction(ctx, `Infer ${selected.name}`, "POST /api/v1/disease/predict", () =>
        ctx.actions.predict(selected, { cropType: crop.value }));
      await ctx.actions.refresh();
    } finally {
      button.disabled = ctx.profileId !== "SIMULATION";
    }
  });
  section.appendChild(button);
  container.appendChild(section);
}

/* ------------------------------------------------------------------ */
/* R1.3: durable capture and alert lifecycle panels                    */
/* ------------------------------------------------------------------ */

// Session state that must survive a re-render. A refresh replaces the whole panel, so the
// selection, the staged frame and the last result live here rather than in the DOM.
let pendingSelection = null;
let stagedCaptureFrame = null;
let lastCapture = null;
let captureStatusMessage = "not asked yet — press “List pending requests”";
let lastAlertId = null;
let alertStatusMessage = "not asked yet — press “Refresh alerts”";

function resultBlock(payload, { empty = "the service returned nothing" } = {}) {
  const pre = el("pre", "code-block");
  pre.textContent = payload === undefined || payload === null
    ? empty
    : typeof payload === "string" ? payload : JSON.stringify(payload, null, 2);
  return pre;
}

/**
 * The capture plane, stated as it is: a pending request exists only because the durable
 * worker executed an armed schedule. The studio lists requests, uploads a frame against one
 * server-side and reports G03's own receipt, inference state and refusal verbatim. It cannot
 * create a request, and it never claims a camera produced the image.
 */
export function renderDurableCapture(container, ctx) {
  const section = el("section", "panel");
  section.id = "durable-capture";
  section.appendChild(el("h2", null, "Durable capture lifecycle (G02 → G03)"));
  section.appendChild(el("p", "small muted",
    "A pending capture request exists because the durable worker ran an armed schedule: "
    + "python -m services.g02 --root <allocation> --environment broker --once. The studio "
    + "lists requests and binds an upload to one server-side. Physical capture stays disabled."));

  const output = el("div");
  output.id = "capture-result";
  if (lastCapture) output.appendChild(resultBlock(lastCapture));

  const controls = el("div", "control-row");
  const listButton = el("button", "button");
  listButton.type = "button";
  listButton.id = "capture-requests";
  listButton.textContent = "List pending requests";
  listButton.disabled = ctx.profileId !== "SIMULATION";
  listButton.title = "GET /api/v1/captures/requests";
  listButton.addEventListener("click", async () => {
    listButton.disabled = true;
    try {
      const result = await runAction(ctx, "List capture requests",
        "GET /api/v1/captures/requests", () => ctx.actions.captureRequests({}));
      const requests = result?.requests ?? [];
      if (requests.length) {
        const newest = requests[requests.length - 1];
        pendingSelection = newest.request_id;
        captureStatusMessage = `${requests.length} pending request(s) · target ${newest.request_id}`
          + ` · ${newest.scope.farm}/${newest.scope.plot} · ${newest.consumer_state}`;
      } else {
        captureStatusMessage = "no pending request: arm a camera schedule and run the durable worker once";
      }
      await ctx.actions.refresh();
    } catch (error) {
      captureStatusMessage = `refused: ${error?.message ?? error}`;
      await ctx.actions.refresh();
    } finally {
      listButton.disabled = ctx.profileId !== "SIMULATION";
    }
  });
  controls.appendChild(listButton);

  const upload = el("button", "button");
  upload.type = "button";
  upload.id = "capture-upload";
  upload.textContent = "Upload against the selected request";
  upload.disabled = ctx.profileId !== "SIMULATION";
  upload.title = "POST /api/v1/captures (multipart: file, request_id, media_type)";
  upload.addEventListener("click", async () => {
    const liveInput = document.getElementById("capture-file");
    const chosen = liveInput?.files?.[0] ?? stagedCaptureFrame ?? null;
    if (!chosen) {
      captureStatusMessage = "choose a frame first; the studio will not invent one";
      await ctx.actions.refresh();
      return;
    }
    if (!pendingSelection) {
      captureStatusMessage = "list the pending requests first; an upload must bind to a real request";
      await ctx.actions.refresh();
      return;
    }
    upload.disabled = true;
    try {
      const result = await runAction(ctx, `Upload ${chosen.name}`,
        "POST /api/v1/captures", () => ctx.actions.uploadCapture({
          file: chosen,
          requestId: pendingSelection,
          mediaType: chosen.type === "image/png" ? "image/png" : "image/jpeg"
        }));
      const receipt = result?.receipt ?? {};
      lastCapture = receipt;
      captureStatusMessage = receipt.receipt_id
        ? `receipt ${receipt.receipt_id} · inference ${receipt.inference_state} · evidence ${receipt.evidence_tier}`
        : `HTTP ${result?.status ?? "?"} — see the action log`;
      await ctx.actions.refresh();
    } catch (error) {
      captureStatusMessage = `refused: ${error?.message ?? error}`;
      await ctx.actions.refresh();
    } finally {
      upload.disabled = ctx.profileId !== "SIMULATION";
    }
  });
  controls.appendChild(upload);

  const infer = el("button", "button");
  infer.type = "button";
  infer.id = "capture-inference";
  infer.textContent = "Run the registered inference job";
  infer.disabled = ctx.profileId !== "SIMULATION";
  infer.title = "POST /api/v1/captures/{capture_id}/inference";
  infer.addEventListener("click", async () => {
    const captureId = lastCapture?.capture_id;
    if (!captureId) {
      captureStatusMessage = "no capture in this session yet; upload a frame first";
      await ctx.actions.refresh();
      return;
    }
    infer.disabled = true;
    try {
      const result = await runAction(ctx, `Inference ${captureId}`,
        "POST /api/v1/captures/{capture_id}/inference",
        () => ctx.actions.runCaptureInference(captureId));
      const outcome = result?.result ?? {};
      const state = outcome.status?.state ?? outcome.outcome?.state ?? "unknown";
      captureStatusMessage = state === "completed"
        ? `inference completed · label ${outcome.status?.label ?? "(none)"}`
        : `inference ${state} · reason ${outcome.status?.reason ?? "not stated"}`;
      lastCapture = { ...lastCapture, ...(outcome.status ?? {}) };
      await ctx.actions.refresh();
    } catch (error) {
      captureStatusMessage = `refused: ${error?.message ?? error}`;
      await ctx.actions.refresh();
    } finally {
      infer.disabled = ctx.profileId !== "SIMULATION";
    }
  });
  controls.appendChild(infer);
  section.appendChild(controls);

  const selection = el("p", "small muted");
  selection.id = "capture-selection";
  selection.textContent = pendingSelection
    ? `upload target: ${pendingSelection}`
    : "upload target: none selected";
  section.appendChild(selection);

  const fileLabel = el("label", "control");
  fileLabel.appendChild(el("span", null, "Frame (JPEG or PNG)"));
  const file = el("input", "control__input");
  file.type = "file";
  file.accept = "image/jpeg,image/png";
  file.id = "capture-file";
  file.addEventListener("change", () => { stagedCaptureFrame = file.files?.[0] ?? null; });
  fileLabel.appendChild(file);
  section.appendChild(fileLabel);

  const status = el("p", "small muted");
  status.id = "capture-request-status";
  status.textContent = captureStatusMessage;
  section.appendChild(status);
  section.appendChild(output);
  container.appendChild(section);
}

/**
 * The alert plane. `sync` is a *request to G04 to re-read its producers' durable records* —
 * it cannot manufacture an alert, and an acknowledgement is G04's own fenced transition.
 * Delivery is stated as disabled rather than implied by an alert's state.
 */
export function renderAlertLifecycle(container, ctx) {
  const section = el("section", "panel");
  section.id = "alert-lifecycle";
  section.appendChild(el("h2", null, "Alert lifecycle (G04)"));
  section.appendChild(el("p", "small muted",
    "Sync asks G04 to re-derive alerts from the durable producer evidence it already holds "
    + "(G02 handoff events, G03 capture receipts). Acknowledgement is a fenced transition on "
    + "G04's own row. Notification delivery is disabled on this host and is never inferred "
    + "from an alert's state."));

  const output = el("div");
  output.id = "alert-list";

  const row = el("div", "control-row");
  const refreshButton = el("button", "button");
  refreshButton.type = "button";
  refreshButton.id = "alert-refresh";
  refreshButton.textContent = "Refresh alerts";
  refreshButton.disabled = ctx.profileId !== "SIMULATION";
  refreshButton.title = "GET /api/v1/alerts";
  refreshButton.addEventListener("click", async () => {
    refreshButton.disabled = true;
    try {
      const result = await runAction(ctx, "List alerts", "GET /api/v1/alerts",
        () => ctx.actions.listAlerts({}));
      const alerts = result?.alerts ?? [];
      lastAlertId = alerts.length ? alerts[alerts.length - 1].alert_id : null;
      alertStatusMessage = alerts.length
        ? `${alerts.length} alert(s) in this scope · target ${lastAlertId}`
        : "no alerts in this scope; sync admits whatever the producers actually recorded";
      await ctx.actions.refresh();
    } catch (error) {
      alertStatusMessage = `refused: ${error?.message ?? error}`;
      await ctx.actions.refresh();
    } finally {
      refreshButton.disabled = ctx.profileId !== "SIMULATION";
    }
  });
  row.appendChild(refreshButton);

  const syncButton = el("button", "button");
  syncButton.type = "button";
  syncButton.id = "alert-sync";
  syncButton.textContent = "Sync from durable producers";
  syncButton.disabled = ctx.profileId !== "SIMULATION";
  syncButton.title = "POST /api/v1/alerts/sync";
  syncButton.addEventListener("click", async () => {
    syncButton.disabled = true;
    try {
      const result = await runAction(ctx, "Sync alerts", "POST /api/v1/alerts/sync",
        () => ctx.actions.syncAlerts({}));
      const body = result?.result ?? {};
      alertStatusMessage = `${(body.admitted ?? []).length} admitted · `
        + `${(body.skipped ?? []).length} skipped · ${body.captures_considered ?? 0} capture(s) considered`;
      await ctx.actions.refresh();
    } catch (error) {
      alertStatusMessage = `refused: ${error?.message ?? error}`;
      await ctx.actions.refresh();
    } finally {
      syncButton.disabled = ctx.profileId !== "SIMULATION";
    }
  });
  row.appendChild(syncButton);

  const ack = el("button", "button");
  ack.type = "button";
  ack.id = "alert-ack";
  ack.textContent = "Acknowledge the selected alert";
  ack.disabled = ctx.profileId !== "SIMULATION";
  ack.title = "POST /api/v1/alerts/{alert_id}/acknowledge";
  ack.addEventListener("click", async () => {
    if (!lastAlertId) {
      alertStatusMessage = "refresh the list first; an acknowledgement needs a real alert id";
      await ctx.actions.refresh();
      return;
    }
    ack.disabled = true;
    try {
      const result = await runAction(ctx, `Acknowledge ${lastAlertId}`,
        "POST /api/v1/alerts/{alert_id}/acknowledge",
        () => ctx.actions.acknowledgeAlert(lastAlertId));
      const alert = result?.result?.alert ?? {};
      alertStatusMessage = alert.state
        ? `alert ${alert.alert_id} is now ${alert.state} (version ${alert.state_version})`
        : `HTTP ${result?.status ?? "?"} — see the action log`;
      await ctx.actions.refresh();
    } catch (error) {
      alertStatusMessage = `refused: ${error?.message ?? error}`;
      await ctx.actions.refresh();
    } finally {
      ack.disabled = ctx.profileId !== "SIMULATION";
    }
  });
  row.appendChild(ack);
  section.appendChild(row);

  const target = el("p", "small muted");
  target.id = "alert-target";
  target.textContent = lastAlertId ? `target: ${lastAlertId}` : "target: none";
  section.appendChild(target);

  const status = el("p", "small muted");
  status.id = "alert-status";
  status.textContent = alertStatusMessage;
  section.appendChild(status);
  section.appendChild(output);
  container.appendChild(section);
}
