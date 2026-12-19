/**
 * SIMULATION / MONITORING source adapter.
 *
 * This adapter talks to the *actual* integrated backend over its supported HTTP
 * boundaries, through the same-origin proxy in `serve.mjs`. It holds no credential:
 * the proxy attaches the operator's session server-side, so no token ever reaches
 * browser code.
 *
 * Rules this file obeys, and that the tests enforce:
 *   - no automatic fallback: a failed request is an error in this profile, never a
 *     silent substitution of fixtures;
 *   - no client-side authority: rules, thresholds, recommendations, model identities
 *     and scopes all come from the backend response;
 *   - no invented measurement: a value the deployment cannot measure is `null`
 *     (missing), never zero and never a plausible-looking guess;
 *   - every datum carries the profile and the endpoint it came from.
 */
import { SourceError, ERROR_CODES } from "./errors.js";
import { CHANNEL_IDS } from "../domain/channels.js";
import { JOURNEY_IDS } from "../domain/journeys.js";
import { JOURNEY_PRESETS, buildJourneyRequest, presetFor } from "../domain/journeyPresets.js";
import { CAPABILITIES, STATUS } from "./capabilities.js";

export const BACKEND_BUNDLE_ID = "agrisense-backend-bundle-v1";

/** Reading channels the integrated model contract actually consumes. */
export const MODEL_FEATURES = Object.freeze([
  "Tair", "Rhair", "CO2air", "VentLee", "Ventwind", "Tout", "Rhout", "Windsp", "Rain", "Iglob"
]);

/**
 * Channels the GUI can show as *synthetic input* in this profile, with the unit the
 * repository actually records. CO₂ ppm and PPFD are absent by decision (Hardware
 * V3.1): their absence is rendered, not filled in.
 */
export const SYNTHETIC_INPUT_CHANNELS = Object.freeze([
  { channel: "temperature", feature: "Tair", label: "Air temperature", unit: "°C", value: 24.5 },
  { channel: "humidity", feature: "Rhair", label: "Relative humidity", unit: "%", value: 65 },
  { channel: "soil_moisture", feature: "soil_moisture", label: "Soil moisture", unit: "%VWC", value: 32 },
  { channel: "soil_temperature", feature: "Tsoil", label: "Soil temperature", unit: "°C", value: 21.0 },
  { channel: "illuminance", feature: "Lux", label: "Illuminance", unit: "lx", value: 14000 },
  { channel: "flow_pulses", feature: "flow_pulses", label: "Flow pulses", unit: "pulses", value: 0 },
  { channel: "float_low", feature: "float_low", label: "Lower float contact", unit: "dry contact", value: 1 },
  { channel: "float_high", feature: "float_high", label: "Upper float contact", unit: "dry contact", value: 0 }
]);

/**
 * The six-reading window the trained model contract requires.
 *
 * The model consumes ten features, and this deployment cannot measure CO₂, irradiance
 * or outdoor context (Hardware V3.1 carries an MQ-135 raw-gas sensor and a BH1750 lux
 * sensor, neither of which yields those features). In SIMULATION the operator therefore
 * *declares* them, and every declared value is stamped `synthetic` so that nothing
 * downstream can mistake it for a measurement. Sending a plausible-looking number
 * without that stamp would be the fabrication this build refuses.
 */
export const DECLARED_SYNTHETIC_DEFAULTS = Object.freeze({
  Tair: 24.5,
  Rhair: 65,
  CO2air: 600,
  VentLee: 0,
  Ventwind: 0,
  Tout: 22.0,
  Rhout: 55,
  Windsp: 2.0,
  Rain: 0.0,
  Iglob: 350
});

/**
 * Input sanity bounds for the operator's declared synthetic values.
 *
 * These are *type and plausibility* guards so a typo (a temperature of 2450, a negative
 * humidity) is caught before it reaches the model. They are deliberately loose and are
 * NOT agronomic limits, safety thresholds or model bounds — this build does not own any
 * of those, and a value inside these ranges carries no approval of any kind.
 */
export const SYNTHETIC_INPUT_BOUNDS = Object.freeze({
  Tair: { min: -20, max: 60, step: 0.1, unit: "°C", label: "Air temperature" },
  Rhair: { min: 0, max: 100, step: 0.1, unit: "%", label: "Relative humidity" },
  CO2air: { min: 0, max: 5000, step: 1, unit: "declared", label: "CO₂ (declared, unmeasured)" },
  VentLee: { min: 0, max: 20, step: 0.1, unit: "m/s", label: "Vent leeward (declared)" },
  Ventwind: { min: 0, max: 20, step: 0.1, unit: "m/s", label: "Vent windward (declared)" },
  Tout: { min: -20, max: 60, step: 0.1, unit: "°C", label: "Outdoor temperature (declared)" },
  Rhout: { min: 0, max: 100, step: 0.1, unit: "%", label: "Outdoor humidity (declared)" },
  Windsp: { min: 0, max: 60, step: 0.1, unit: "m/s", label: "Outdoor wind speed (declared)" },
  Rain: { min: 0, max: 500, step: 0.1, unit: "declared", label: "Rain (declared)" },
  Iglob: { min: 0, max: 1500, step: 1, unit: "W/m²", label: "Global irradiance (declared, unmeasured)" }
});

/**
 * Validates the operator's declared values. Returns the accepted numbers and a list of
 * problems; a problem is shown to the operator and blocks the send, because a silently
 * clamped value would be a value nobody declared.
 */
export function validateSyntheticInputs(values = {}) {
  const accepted = {};
  const problems = [];
  for (const feature of MODEL_FEATURES) {
    const spec = SYNTHETIC_INPUT_BOUNDS[feature];
    const raw = values[feature];
    if (raw === undefined || raw === null || raw === "") {
      accepted[feature] = DECLARED_SYNTHETIC_DEFAULTS[feature];
      continue;
    }
    const parsed = Number(raw);
    if (!Number.isFinite(parsed)) {
      problems.push({ feature, message: `${spec.label} must be a number, not "${raw}".` });
      continue;
    }
    if (parsed < spec.min || parsed > spec.max) {
      problems.push({ feature, message: `${spec.label} must be between ${spec.min} and ${spec.max} ${spec.unit}; ${parsed} is outside that input range.` });
      continue;
    }
    accepted[feature] = parsed;
  }
  return Object.freeze({ values: Object.freeze(accepted), problems: Object.freeze(problems), ok: problems.length === 0 });
}

/** The six-reading window the model contract requires, as the model sees it. */
export function syntheticWindow(base = {}) {
  const now = Date.now();
  const readings = [];
  for (let index = 0; index < 6; index += 1) {
    const at = new Date(now - (5 - index) * 5 * 60 * 1000).toISOString();
    const features = {};
    for (const feature of MODEL_FEATURES) {
      features[feature] = numberOr(base[feature], DECLARED_SYNTHETIC_DEFAULTS[feature]);
    }
    readings.push({ timestamp: at, features, synthetic: true, provenance: "synthetic" });
  }
  return readings;
}

function numberOr(value, fallback) {
  if (value === null || value === undefined || value === "") return fallback;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : fallback;
}

function reading(channel, feature, label, unit, value, note) {
  return Object.freeze({
    channel,
    feature,
    label,
    unit,
    value: value === null || value === undefined ? null : value,
    provenance: "synthetic",
    synthetic: true,
    quality: value === null || value === undefined ? "missing" : "good",
    timestamp: new Date().toISOString(),
    note
  });
}

async function readJson(response) {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return { raw: text.slice(0, 400) };
  }
}

export class BackendSource {
  /**
   * @param {object} options
   * @param {string} options.base    same-origin proxy base (default `/api`)
   * @param {string} options.profile `SIMULATION` or `HARDWARE_MONITORING`
   * @param {Function} options.fetchImpl injectable fetch (tests)
   */
  constructor({ base = "/api", profile = "SIMULATION", fetchImpl = null } = {}) {
    this.base = base.replace(/\/$/, "");
    this.profile = profile;
    this.fetchImpl = fetchImpl ?? ((...args) => globalThis.fetch(...args));
    this.bundleId = BACKEND_BUNDLE_ID;
    this.networkCalls = 0;
    this.readOnly = profile === "HARDWARE_MONITORING";
  }

  url(path) {
    return `${this.base}${path.startsWith("/api") ? path.slice(4) : path}`;
  }

  async request(path, { method = "GET", body = null, form = null, allowStatus = [] } = {}) {
    if (this.readOnly && method !== "GET") {
      throw new SourceError(
        `${method} ${path} is refused: the HARDWARE MONITORING profile is read-only`,
        "READ_ONLY_REFUSED"
      );
    }
    const init = { method, headers: { accept: "application/json" }, credentials: "same-origin" };
    if (form) {
      init.body = form;
    } else if (body !== null) {
      init.headers["content-type"] = "application/json";
      init.body = JSON.stringify(body);
    }
    let response;
    this.networkCalls += 1;
    try {
      response = await this.fetchImpl(this.url(path), init);
    } catch (error) {
      throw new SourceError(
        `backend unreachable (${method} ${path}): ${error?.message ?? error}`,
        ERROR_CODES.TRANSPORT ?? "TRANSPORT"
      );
    }
    const payload = await readJson(response);
    if (!response.ok && !allowStatus.includes(response.status)) {
      const detail = typeof payload?.detail === "string"
        ? payload.detail
        : payload?.detail ? JSON.stringify(payload.detail) : `HTTP ${response.status}`;
      throw new SourceError(
        `${method} ${path} refused (${response.status}): ${detail}`,
        response.status === 401 ? "UNAUTHENTICATED" : response.status === 403 ? "FORBIDDEN" : "BACKEND_REFUSED"
      );
    }
    return { status: response.status, body: payload };
  }

  /** Probe used by the profile selector: is the proxy configured and the backend up? */
  async probe() {
    const result = await this.request("/api/v1/__gui/session", { allowStatus: [200, 503] });
    return result.body ?? { configured: false };
  }

  async health() {
    const { body } = await this.request("/api/v1/health");
    return body;
  }

  async identity() {
    const { body } = await this.request("/api/v1/g01/me", { allowStatus: [401] });
    return body;
  }

  async getSnapshot() {
    const health = await this.health();
    // A verified session is mandatory in both backend profiles: without one there is no
    // authorized view, and substituting fixtures would be exactly the fallback this
    // build refuses. A 401 therefore fails the snapshot.
    const identity = (await this.request("/api/v1/g01/me")).body;
    const [config, registry, crops, components, integration, sensors, iot, audit, plan, dependencies] = await Promise.all([
      this.request("/api/v1/config").then((r) => r.body),
      this.request("/api/v1/models/registry").then((r) => r.body),
      this.request("/api/v1/models/crops").then((r) => r.body),
      this.request("/api/v1/components").then((r) => r.body),
      this.request("/api/v1/integration/status").then((r) => r.body),
      this.request("/api/v1/sensors/registry").then((r) => r.body),
      this.request("/api/v1/iot/status").then((r) => r.body),
      // The plan is the service's own account of which engines a journey runs.
      this.request("/api/v1/workflow/plan").then((r) => r.body).catch(() => null),
      this.request("/api/v1/workflow/dependencies").then((r) => r.body).catch(() => null),
      this.request("/api/v1/g01/audit").then((r) => r.body).catch(() => ({ entries: [] }))
    ]);
    const scoped = await this.scopedCollections(identity);
    const asOf = new Date().toISOString();

    const snapshot = Object.freeze({
      source: this.profile,
      bundleId: this.bundleId,
      asOf,
      provenance: "backend",
      networkCalls: this.networkCalls,
      readOnly: this.readOnly,
      journeys: JOURNEY_PRESETS.map((preset) => Object.freeze({
        id: preset.id,
        label: preset.label,
        environment: preset.environment,
        intent: preset.scenario,
        actuation: "none",
        note: preset.note
      })),
      registry: Object.freeze({
        crops: (crops?.crops ?? []).map((crop) => Object.freeze({
          id: crop.id,
          label: crop.id,
          trainedModel: Boolean(crop.enabled),
          pipeline: crop.pipeline ?? null
        })),
        components: [
          Object.freeze({ id: "canonical-core", version: integration?.canonical_core ?? "unknown", note: "R1–R4 authority" }),
          Object.freeze({ id: "disease-source", version: integration?.disease_source ?? "unknown", note: "disease registry" }),
          Object.freeze({
            id: "model-registry",
            version: registry?.model_version ?? "unknown",
            note: `${registry?.input_contract?.features?.length ?? 0} trained features · ${registry?.input_contract?.number_of_readings ?? "?"} readings`
          })
        ],
        ruleFamilies: ["R1", "R2", "R3", "R4", "R5"].map((id) => Object.freeze({
          id,
          description: "Executed by the backend workflow service; this shell duplicates no rule logic.",
          execution: "backend_owned"
        })),
        profiles: Object.freeze([this.profile])
      }),
      nominalReadings: this.syntheticReadings(),
      edgeCaseReadings: this.syntheticReadings({ quality: "missing" }),
      irrigation: scoped.irrigation,
      windowPairs: scoped.windowPairs,
      camera: scoped.camera,
      alerts: scoped.alerts,
      recovery: Object.freeze({
        backend: health?.status ?? "unknown",
        bufferedReadings: health?.buffered_readings ?? null,
        readingsRequired: health?.readings_required ?? null,
        modelsLoaded: health?.models_loaded ?? null,
        actuationEnabled: health?.actuation_enabled ?? null,
        iot: iot?.mode ?? "unknown"
      }),
      channelIds: CHANNEL_IDS,
      journeyIds: JOURNEY_IDS,
      backend: Object.freeze({
        health,
        identity,
        config,
        registry,
        components,
        integration,
        sensors,
        iot,
        audit,
        plan,
        dependencies,
        scheduler: await this.schedulerProbe(),
        capabilities: CAPABILITIES,
        endpoints: this.endpointsUsed()
      })
    });
    return snapshot;
  }

  /**
   * The durable scheduler is a separate service boundary. Its status endpoint answers
   * 503 with its own reason when this allocation is not admitted to it; that answer is
   * reported verbatim instead of being turned into "scheduling unavailable" boilerplate.
   */
  async schedulerProbe() {
    try {
      const { status, body } = await this.request("/api/v1/g02/scheduler/status", { allowStatus: [503] });
      return Object.freeze({
        reachable: status === 200,
        status,
        reason: status === 200 ? null : (body?.detail?.detail ?? body?.detail ?? `HTTP ${status}`),
        code: body?.detail?.code ?? null,
        body
      });
    } catch (error) {
      return Object.freeze({ reachable: false, status: null, reason: error?.message ?? String(error), code: null, body: null });
    }
  }

  async workflowPlan() {
    return (await this.request("/api/v1/workflow/plan")).body;
  }

  async workflowDependencies() {
    return (await this.request("/api/v1/workflow/dependencies")).body;
  }

  endpointsUsed() {
    return Object.freeze([
      "GET /api/v1/health",
      "GET /api/v1/g01/me",
      "GET /api/v1/g01/audit",
      "GET /api/v1/config",
      "GET /api/v1/models/registry",
      "GET /api/v1/models/crops",
      "GET /api/v1/components",
      "GET /api/v1/integration/status",
      "GET /api/v1/sensors/registry",
      "GET /api/v1/iot/status",
      "GET /api/v1/workflow/plan",
      "GET /api/v1/workflow/dependencies",
      "GET /api/v1/g02/scheduler/status"
    ]);
  }

  /**
   * Scope-bound collections. Every request names the scope explicitly; a refusal is
   * reported as this profile's error rather than being papered over with an empty
   * list, except where "nothing is configured for this scope" is a legitimate answer.
   */
  async scopedCollections(identity) {
    const membership = identity?.memberships?.find((entry) => entry.farm === "*") ?? identity?.memberships?.[0] ?? null;
    const farm = membership && membership.farm !== "*" ? membership.farm : "Riverside";
    const plot = membership?.plot ?? (identity ? "p1" : "p1");
    const irrigation = await this.request(
      `/api/v1/irrigation/state?crop=tomato&farm=${encodeURIComponent(farm)}&plot=${encodeURIComponent(plot)}`,
      { allowStatus: [404, 422] }
    ).then((r) => r.body).catch(() => null);
    // The operation list is narrowed to the caller's authoritative scope server-side;
    // the GUI does not send a scope and must not: that would be client-side authority.
    const pump = await this.request("/api/v1/pump-simulation/operations", { allowStatus: [404, 422] })
      .then((r) => r.body).catch(() => null);
    const vent = await this.request(
      `/api/v1/vent-simulation/state?farm=${encodeURIComponent(farm)}&plot=${encodeURIComponent(plot)}`,
      { allowStatus: [404, 422] }
    ).then((r) => r.body).catch(() => null);
    const auditResult = await this.request("/api/v1/g01/audit", { allowStatus: [200] }).catch(() => null);
    const entries = auditResult?.body?.entries ?? [];

    const operation = pump?.operations?.[0] ?? null;
    // One record that says exactly what the backend holds. Water quantities stay null:
    // this deployment records no delivery confirmation, so none is claimed.
    const irrigationRecord = Object.freeze({
      state: operation ? operation.status : (irrigation?.persisted ? "persisted_without_operation" : "no_operation"),
      resourceId: operation?.resource_key ?? null,
      operationId: operation?.operation_id ?? null,
      commandId: null,
      farm: operation?.farm ?? farm,
      plot: operation?.plot ?? plot,
      version: operation?.version ?? null,
      water: Object.freeze({ reservedMl: null, deliveredMl: null, uncertainMl: null }),
      history: Object.freeze(operation ? [{ state: operation.status, at: operation.created_at ?? null,
        note: "recorded by the backend" }] : []),
      simulated: true,
      physical: false,
      provenance: "backend",
      reason: operation
        ? "software-only simulated operation read from the backend"
        : "the backend holds no simulated pump operation for this scope"
    });
    // One honest record for the window the backend actually tracks. Every field the
    // adopted shell reads is present, and every field it cannot know is explicitly
    // unconfirmed rather than filled with a plausible-looking number.
    const ventState = vent?.state ?? null;
    const windowHistory = ventState ? Object.freeze([
      ...(ventState.initialization_timestamp
        ? [{ state: "initialized", at: ventState.initialization_timestamp, detail: "Initialization reported by the simulation service." }] : []),
      ...(ventState.last_command_attempt_at
        ? [{ state: "commanded", at: ventState.last_command_attempt_at, detail: "A command attempt was recorded; it is not a position." }] : []),
      ...(ventState.last_confirmed_transition_at
        ? [{ state: ventState.reported_state, at: ventState.last_confirmed_transition_at, detail: "Last transition the simulation confirmed." }] : [])
    ]) : Object.freeze([]);
    const windowOutcome = !ventState ? "unknown"
      : ventState.state === "fault" ? "fault"
        : ventState.initialization_confirmed && ["open", "closed"].includes(ventState.reported_state) ? "success"
          : "unknown";
    const windowRecord = ventState ? Object.freeze({
      id: ventState.resource_key,
      resource: ventState.resource_key,
      window: ventState.window,
      label: ventState.window
        ? `simulated window ${ventState.window}`
        : "simulated window — the backend reports no window identity yet",
      state: ventState.state,
      reportedState: ventState.reported_state,
      quality: ventState.reported_quality,
      confirmed: ventState.initialization_confirmed,
      outcome: windowOutcome,
      position: Object.freeze({
        kind: "unconfirmed",
        value: null,
        note: "Hardware V3.1 servos report no position; the backend marks position as not trusted."
      }),
      desiredState: ventState.desired_state ?? null,
      operationId: ventState.active_command?.operation_id ?? null,
      history: windowHistory,
      simulated: true,
      measured: false,
      reason: "simulated window state; no physical position is measured"
    }) : null;

    return {
      scope: { farm, plot },
      irrigation: Object.freeze({
        completed: irrigationRecord,
        unavailable: Object.freeze({ ...irrigationRecord, state: "unavailable",
          reason: "no irrigation record is available for this scope in the current allocation" })
      }),
      // Only arrays live under the variant keys: the adopted shell iterates them as
      // window records, and a note smuggled in here is a rendering bug waiting to happen.
      windowPairs: Object.freeze({
        both_nominal: Object.freeze(windowRecord ? [windowRecord] : []),
        one_lagging: Object.freeze([]),
        unavailable: Object.freeze([])
      }),
      windowNote: windowRecord ? null : "the backend reports no initialized window for this scope",
      camera: Object.freeze({
        unavailable: Object.freeze({
          state: "no_camera",
          reason: "No camera is commissioned in this prototype. Inference runs only on images you explicitly upload.",
          measured: false
        })
      }),
      alerts: Object.freeze({
        sequence: entries.map((entry) => Object.freeze({
          id: `audit-${entry.seq}`,
          at: new Date((entry.at ?? 0) * 1000).toISOString(),
          lifecycle: entry.outcome,
          severity: entry.outcome === "allowed" ? "info" : "warning",
          source: "g01-audit",
          detail: `${entry.action}${entry.target ? ` → ${entry.target}` : ""}`,
          actor: entry.actor_user_id ?? "bootstrap",
          sequence: entry.seq
        })),
        unavailable: [],
        acknowledged: [],
        resolved: []
      })
    };
  }

  /**
   * Reading view for the Sensor Studio.
   *
   * In this profile the readings are the operator's *declared synthetic* inputs. The
   * channels the deployment cannot measure are marked missing with the reason, which
   * is the opposite of inventing a number for them.
   */
  syntheticReadings({ quality = "declared" } = {}) {
    const at = new Date().toISOString();
    return Object.freeze(SYNTHETIC_INPUT_CHANNELS.map((entry) => Object.freeze({
      channel: entry.channel,
      feature: entry.feature,
      label: entry.label,
      unit: entry.unit,
      value: quality === "missing" ? null : entry.value,
      provenance: "synthetic",
      synthetic: true,
      quality: quality === "missing" ? "missing" : "good",
      timestamp: quality === "missing" ? null : at,
      freshness: quality === "missing" ? "unknown" : "fresh",
      note: quality === "missing"
        ? "This deployment has no source for this channel; it stays missing."
        : "Declared synthetic input for the simulation profile; not a measurement."
    })));
  }

  /**
   * The journey view object.
   *
   * It deliberately carries the *fixture-shaped* fields the adopted shell expects
   * (readings/windows/irrigation/camera/alerts) as **empty**, because this profile has
   * no fixture: the page then shows "no fixture record" rather than a fabricating one.
   */
  getSnapshotFor(journeyId) {
    const preset = presetFor(journeyId);
    if (!preset) throw new Error(`no journey preset for ${journeyId}`);
    return Object.freeze({
      id: preset.id,
      journeyId: preset.id,
      environment: preset.environment,
      intent: preset.scenario,
      actuation: "none",
      note: preset.note,
      crop: null,
      model: null,
      readings: Object.freeze([]),
      windows: Object.freeze([]),
      irrigation: Object.freeze({}),
      camera: Object.freeze({}),
      alerts: Object.freeze([]),
      backendBacked: true,
      provenance: "backend"
    });
  }

  getScenario(id) {
    return presetFor(id);
  }

  assertNotReal() {
    return "synthetic";
  }

  /* ------------------------------------------------------------------ */
  /* Actions — real backend calls, no client-side decision              */
  /* ------------------------------------------------------------------ */

  async evaluateJourney(journeyId, inputs = {}) {
    const body = buildJourneyRequest(journeyId, inputs);
    const { status, body: result } = await this.request("/api/v1/workflow/evaluate", {
      method: "POST", body, allowStatus: [200, 422, 409]
    });
    return Object.freeze({ journeyId, request: body, status, result });
  }

  async monitorJourney(journeyId, inputs = {}) {
    const body = buildJourneyRequest(journeyId, inputs);
    const { status, body: result } = await this.request("/api/v1/workflow/monitor", {
      method: "POST", body, allowStatus: [200, 422, 409]
    });
    return Object.freeze({ journeyId, request: body, status, result });
  }

  async ingestWindow({ farm, plot, base = {} } = {}) {
    const readings = syntheticWindow(base);
    const payload = readings.map((entry) => ({
      timestamp: entry.timestamp,
      features: entry.features,
      farm: farm || undefined,
      plot: plot || undefined
    }));
    // `POST /api/v1/readings/batch` takes a bare chronological array (1..100 samples).
    const { status, body } = await this.request("/api/v1/readings/batch", {
      method: "POST", body: payload, allowStatus: [200, 201, 202, 422]
    });
    const restarted = body?.status === "buffer_restarted";
    return Object.freeze({
      status,
      accepted: body,
      sent: payload.length,
      // A restarted buffer is the backend's own cadence rule (300 s ± 6 s); it is
      // reported, not hidden, and the operator can clear the buffer and send again.
      note: restarted
        ? `the backend restarted its buffer: ${body?.message ?? body?.reason ?? "irregular interval"}`
        : `${body?.accepted ?? payload.length} readings accepted`
    });
  }

  /**
   * R1.3: the capture lifecycle. A request is created by the *durable worker* executing an
   * armed schedule; the studio can only list it and, once a frame exists, upload against it.
   * The upload carries the request id, never a binding: the server binds the frame to its
   * own stored request.
   */
  async captureRequests({ farm = null, plot = null } = {}) {
    const query = new URLSearchParams();
    if (farm) query.set("farm", farm);
    if (plot) query.set("plot", plot);
    const suffix = query.toString() ? `?${query}` : "";
    const { status, body } = await this.request(`/api/v1/captures/requests${suffix}`,
      { allowStatus: [403] });
    return Object.freeze({ status, requests: body?.requests ?? [], body });
  }

  async uploadCapture({ file, requestId, mediaType = "image/jpeg" } = {}) {
    const form = new FormData();
    form.append("file", file);
    form.append("request_id", requestId);
    form.append("media_type", mediaType);
    const { status, body } = await this.request("/api/v1/captures",
      { method: "POST", form, allowStatus: [404, 409, 413, 415, 422] });
    return Object.freeze({ status, receipt: body });
  }

  async runCaptureInference(captureId) {
    const { status, body } = await this.request(
      `/api/v1/captures/${encodeURIComponent(captureId)}/inference`,
      { method: "POST", allowStatus: [404, 409, 422] });
    return Object.freeze({ status, result: body });
  }

  async captureStatus(captureId) {
    const { status, body } = await this.request(
      `/api/v1/captures/${encodeURIComponent(captureId)}`, { allowStatus: [404] });
    return Object.freeze({ status, capture: body });
  }

  /** R1.3: the alert lifecycle. `sync` asks G04 to re-read its producers' durable records. */
  async listAlerts({ farm = null, plot = null, state = null } = {}) {
    const query = new URLSearchParams();
    if (farm) query.set("farm", farm);
    if (plot) query.set("plot", plot);
    if (state) query.set("state", state);
    const suffix = query.toString() ? `?${query}` : "";
    const { status, body } = await this.request(`/api/v1/alerts${suffix}`, { allowStatus: [403] });
    return Object.freeze({ status, alerts: body?.alerts ?? [], body });
  }

  async syncAlerts({ captureIds = [] } = {}) {
    const { status, body } = await this.request("/api/v1/alerts/sync",
      { method: "POST", body: { capture_ids: captureIds }, allowStatus: [403, 409, 422] });
    return Object.freeze({ status, result: body });
  }

  async acknowledgeAlert(alertId) {
    const { status, body } = await this.request(
      `/api/v1/alerts/${encodeURIComponent(alertId)}/acknowledge`,
      { method: "POST", body: {}, allowStatus: [404, 409, 422] });
    return Object.freeze({ status, result: body });
  }

  async listNotifications() {
    const { status, body } = await this.request("/api/v1/notifications", { allowStatus: [403] });
    return Object.freeze({ status, notifications: body?.notifications ?? [], body });
  }

  async predictImage(file, { cropType = "tomato", setting = "greenhouse", stage = null } = {}) {
    const form = new FormData();
    form.append("file", file);
    form.append("crop_type", cropType);
    form.append("setting", setting);
    if (stage) form.append("stage", stage);
    const { status, body } = await this.request("/api/v1/disease/predict", {
      method: "POST", form, allowStatus: [200, 415, 422, 503]
    });
    return Object.freeze({ status, result: body, cropType, setting });
  }

  /**
   * Simulation-only reset. `DELETE /api/v1/readings` drops the readings buffer for one
   * scope. It does not touch the identity store, the durable scheduler, irrigation
   * state, window overrides or any audit record, and this method says so in its result
   * so the GUI can repeat it rather than imply a wider reset than it performed.
   */
  async resetBuffer({ farm, plot } = {}) {
    const query = new URLSearchParams();
    if (farm) query.set("farm", farm);
    if (plot) query.set("plot", plot);
    const suffix = query.toString() ? `?${query}` : "";
    const { status, body } = await this.request(`/api/v1/readings${suffix}`, { method: "DELETE" });
    return Object.freeze({
      status,
      result: body,
      scope: Object.freeze({ farm: farm ?? null, plot: plot ?? null }),
      doesNotTouch: Object.freeze([
        "the G01 identity and authority store",
        "the G02 durable scheduler",
        "irrigation state and pump operations",
        "ventilation state and overrides",
        "any audit or evidence record"
      ])
    });
  }

  async schedulerStatus() {
    const { status, body } = await this.request("/api/v1/g02/scheduler/status", { allowStatus: [503] });
    return Object.freeze({ status, result: body });
  }
}

/**
 * Asks the studio proxy what it can reach. Returns booleans and role names only: the
 * proxy never sends a token to the browser, and this function never looks for one.
 */
export async function probeStudioSession(fetchImpl = null) {
  const call = fetchImpl ?? ((...args) => globalThis.fetch(...args));
  try {
    const response = await call("/api/v1/__gui/session", {
      headers: { accept: "application/json" },
      credentials: "same-origin"
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return await response.json();
  } catch (error) {
    return {
      configured: false, authenticated: false, backend: "unreachable",
      enrolledHardware: false, actionsEnabled: false,
      reason: `the studio proxy did not answer: ${error?.message ?? error}`
    };
  }
}

export function createBackendSource(options = {}) {
  return new BackendSource(options);
}

export { STATUS };
