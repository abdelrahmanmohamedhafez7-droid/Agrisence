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
    "Each run posts to POST /api/v1/workflow/evaluate with the original journey id. The decision, the provenance and any refusal are the service's.");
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
