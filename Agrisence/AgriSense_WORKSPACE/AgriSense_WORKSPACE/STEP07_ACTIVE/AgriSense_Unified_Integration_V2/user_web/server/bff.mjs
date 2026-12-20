/**
 * The same-origin BFF for the Field Notebook.
 *
 * The browser holds ONE secret: an opaque 32-byte random id in an HttpOnly, host-only,
 * SameSite=Strict cookie. It cannot read it, cannot set it, and cannot forge one. The farm's
 * bearer token lives only in this process's memory, keyed by that id, and never reaches the
 * browser — not as a cookie, not in a header, not in a JSON field, not in localStorage.
 *
 * Everything else is refusal:
 *   - a request whose Host is not on the loopback/typed allowlist      -> 421
 *   - a request target or cookie that cannot be parsed                  -> 4xx, no upstream
 *   - a state-changing request from another origin, or without the
 *     notebook's own request header                                    -> 403
 *   - a path outside the typed table below (including /api/v1/**)      -> 404, no upstream
 *   - a method the path does not declare                              -> 405
 *   - a query parameter the path does not declare                      -> 400
 *   - a body larger than the path's limit                              -> 413
 *
 * Authorization is *not* decided here. The BFF forwards the farm's own bearer token and the
 * backend decides every scope question; a 403 from upstream is passed through as a 403 with
 * the farm's own words, because a page must be able to say "not permitted for your account".
 */
import { createHash, randomBytes, timingSafeEqual } from "node:crypto";
import { createReadStream, existsSync, statSync } from "node:fs";
import { extname, join, normalize, resolve } from "node:path";

const COOKIE_NAME = "fn_session";
const SESSION_BYTES = 32;
const DEFAULT_TTL_SECONDS = 8 * 60 * 60;
const UPSTREAM_TIMEOUT_MS = 15_000;
// A journey can run the farm's own climate cycle, which loads its prediction model on the
// first call after a restart (tens of seconds, once). Every other route keeps the short
// window; only a journey waits for as long as the cycle legitimately takes.
const JOURNEY_TIMEOUT_MS = 60_000;
const CSRF_HEADER = "x-notebook-request";
// A route id is an opaque domain key: capture:job-…, infjob-…, alr…, usr… . A browser
// percent-encodes the colon, so an id is decoded exactly once and then validated; a segment
// that encodes a separator or a NUL is not an id at all and is refused as "not found"
// rather than being decoded into a second, unintended upstream path.
const ROUTE_ID = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/;
const ENCODED_SEPARATOR = /%(2f|5c|00)/i;

function routeIdFrom(raw) {
  if (typeof raw !== "string" || !raw || raw.length > 512) return null;
  if (ENCODED_SEPARATOR.test(raw)) return null;
  let decoded;
  try {
    decoded = decodeURIComponent(raw);
  } catch {
    return null;
  }
  return ROUTE_ID.test(decoded) ? decoded : null;
}

const MIME = {
  ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp",
  ".woff": "font/woff", ".woff2": "font/woff2", ".ttf": "font/ttf", ".map": "application/json",
  ".ico": "image/x-icon"
};

function hash(value) {
  return createHash("sha256").update(String(value)).digest();
}

function sameSecret(a, b) {
  const left = hash(a);
  const right = hash(b);
  return timingSafeEqual(left, right);
}

/* ------------------------------------------------------------------ upstream */

async function upstream(origin, path, { method = "GET", token, body, contentType, signal } = {}) {
  const headers = { Accept: "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (contentType) headers["Content-Type"] = contentType;
  const response = await fetch(`${origin}${path}`, {
    method, headers, body,
    signal: signal ?? AbortSignal.timeout(UPSTREAM_TIMEOUT_MS),
    redirect: "error"
  });
  const text = await response.text();
  let json = null;
  if (text) {
    try { json = JSON.parse(text); } catch { json = null; }
  }
  return { status: response.status, json, text };
}

/* -------------------------------------------------------------- projections */
//
// UX-CP02 P0 (C): these read the shapes the backend actually returns, which were captured
// from the running application (`docs/M3/.../ux/ux_cp02_contract_probe.txt`) rather than
// assumed. Three rules hold throughout:
//   * a value that is not in the response is `null`, never a plausible invention
//     (`state: "RECEIVED"`, `receipt_sha256`, `available: false`, `ready: true` were all
//     fabricated defaults of the CP01 projection and are gone);
//   * the fencing token is G04's `state_version`, and it is forwarded untouched;
//   * a degraded or unavailable outcome keeps its own name: nothing here decides that a
//     capture was diagnosed, or that a model ran.


function sessionView(session, me) {
  const memberships = (me?.memberships ?? []).map((row) => ({
    farm: row.farm, plot: row.plot ?? null, role: row.role
  }));
  const global = memberships.some((row) => row.farm === "*" && !row.plot);
  const first = memberships.find((row) => row.farm !== "*") ?? memberships[0] ?? null;
  return {
    actor: { id: me?.user_id ?? session.userId, role: session.role },
    scope: {
      farm: first?.farm ?? "*", plot: first?.plot ?? null, global
    },
    memberships: memberships.map(({ farm, plot }) => ({ farm, plot })),
    expiresAtUtc: new Date(session.expiresAt).toISOString()
  };
}

/** One alert row, in the shape `_public_alert` actually serves. */
function alertView(row) {
  return {
    alertId: String(row.alert_id ?? ""),
    incidentId: row.incident_id ?? null,
    state: row.state ?? null,
    severity: row.severity ?? null,
    factKind: row.fact_kind ?? null,
    sourceFamily: row.source_family ?? null,
    sourceRecordId: row.source_record_id ?? null,
    sourceState: row.source_state ?? null,
    scope: { farm: row.scope?.farm ?? null, plot: row.scope?.plot ?? null },
    occurrences: typeof row.occurrences === "number" ? row.occurrences : null,
    // `state_version` is G04's optimistic-concurrency token, 0-based. It is what an act
    // must send back as `expected_version`; it is not the number of times anything happened.
    version: typeof row.state_version === "number" ? row.state_version : null,
    firstSeenUtc: row.first_seen_utc ?? null,
    lastSeenUtc: row.last_seen_utc ?? null,
    ackedUtc: row.acked_utc ?? null,
    ackedBy: row.acked_by ?? null,
    resolvedUtc: row.resolved_utc ?? null,
    resolvedBy: row.resolved_by ?? null,
    resolutionEvidenceId: row.resolution_evidence_id ?? null
  };
}

/**
 * The climate-cycle block, projected from the workflow's own `environment_monitoring`.
 *
 * This is the correction UX-CP03-C exists for: the workflow contract already exposes
 * `run_climate_cycle`, and the notebook used to drop it on the floor. What the service says
 * is passed through as words and numbers — the model's prediction, Rule 3's status and its
 * reasons, the ventilation controller's status — and what the service says about its own
 * inputs (legacy scalar, not physically eligible) travels with it.
 *
 * Indoor measurements and outdoor weather are kept in separate blocks on purpose: provider
 * weather describes the sky, not the air inside the plot, and merging them would be the
 * easiest lie to tell on a greenhouse screen.
 */
function climateAnswer(body) {
  const monitoring = body?.environment_monitoring;
  const decisions = monitoring?.decisions ?? null;
  const results = decisions?.results ?? {};
  const prediction = monitoring?.prediction ?? null;
  const rule3 = results.rule3 ?? results["rule3"] ?? null;
  const compatibility = monitoring?.input_compatibility ?? decisions?.input_compatibility ?? null;
  const ventilation = body?.ventilation ?? null;
  const controllers = monitoring?.controllers ?? null;
  const weather = body?.weather_advisory ?? null;

  const number = (value) => (typeof value === "number" && Number.isFinite(value) ? value : null);
  const text = (value) => (typeof value === "string" && value.trim() ? value : null);
  const strings = (value) => (Array.isArray(value)
    ? value.filter((entry) => typeof entry === "string").slice(0, 12) : []);

  const predictionView = prediction === null ? null : {
    currentTairC: number(prediction.Current_Tair),
    currentRhairPct: number(prediction.Current_Rhair),
    predictedTairC: number(prediction.Predicted_Tair),
    predictedRhairPct: number(prediction.Predicted_Rhair),
    catboostTairC: number(prediction.Predicted_Tair_CatBoost),
    method: text(prediction.temperature_forecast_method),
    distributionShift: prediction.input_diagnostics?.has_distribution_shift_warning ?? null,
    outOfTrainingRange: Array.isArray(prediction.input_diagnostics?.out_of_training_range)
      ? prediction.input_diagnostics.out_of_training_range.slice(0, 12) : null
  };

  const cycleStatus = text(monitoring?.status);
  const awaiting = cycleStatus === "awaiting_six_cadenced_readings";

  return {
    requested: cycleStatus !== null && cycleStatus !== "climate_cycle_not_requested",
    status: cycleStatus,
    receivedReadings: number(monitoring?.received),
    requiredReadings: number(monitoring?.required),
    predictionPerformed: monitoring?.prediction_performed ?? (predictionView ? true : null),
    reason: text(monitoring?.reason),
    scope: monitoring?.scope ?? null,
    prediction: predictionView,
    inputCompatibility: compatibility === null ? null : {
      classification: text(compatibility.input_classification),
      scientificCompatibility: text(compatibility.scientific_compatibility),
      physicalModelEligible: compatibility.physical_model_eligible ?? null,
      actuatorAuthorized: compatibility.actuator_authorized ?? null,
      reason: text(compatibility.reason)
    },
    rule3: rule3 === null ? null : {
      status: text(rule3.status),
      reasons: strings(rule3.reasons),
      missing: strings(rule3.missing)
    },
    ventilation: ventilation === null ? null : {
      // The farm reports the controller's verdict on `decision.status`; `status` is only
      // present when the controller itself short-circuited. A screen must not show a blank
      // where the farm did state an outcome.
      status: text(ventilation.status) ?? text(ventilation.decision?.status),
      device: text(ventilation.device),
      mode: text(ventilation.mode),
      executed: ventilation.executed ?? null,
      reason: text(ventilation.reason),
      decision: ventilation.decision === null || ventilation.decision === undefined
        ? null : {
            status: text(ventilation.decision?.status),
            reasons: strings(ventilation.decision?.reasons)
          },
      windows: ventilation.windows && typeof ventilation.windows === "object"
        ? Object.keys(ventilation.windows).slice(0, 4) : []
    },
    irrigationController: controllers?.irrigation === undefined || controllers?.irrigation === null
      ? null : {
        mode: text(controllers.irrigation.mode),
        executed: controllers.irrigation.executed ?? null,
        reason: text(controllers.irrigation.reason)
      },
    indoor: predictionView === null ? null : {
      airTairC: predictionView.currentTairC,
      airRhairPct: predictionView.currentRhairPct,
      source: "climate_buffer"
    },
    outdoor: {
      status: text(weather?.status),
      source: text(weather?.source) ?? text(body?.weather_provenance?.source),
      provider: text(weather?.provider),
      usableForScoring: weather?.usable_for_scoring ?? null,
      role: text(weather?.role),
      reason: text(weather?.reason),
      temperatureC: number(weather?.read?.temperature_c ?? weather?.read?.temperature)
    },
    safety: monitoring?.safety ?? null,
    awaiting: awaiting
  };
}

function journeyAnswer(body) {
  const refusals = [];
  if (body?.detail) {
    if (typeof body.detail === "string") {
      refusals.push({ code: "REFUSED", message: body.detail });
    } else if (Array.isArray(body.detail)) {
      for (const entry of body.detail) {
        refusals.push({ code: String(entry?.loc?.join(".") ?? "REFUSED"),
                        message: String(entry?.msg ?? "refused") });
      }
    }
  }
  const skipped = Array.isArray(body?.skipped_components)
    ? body.skipped_components.filter((entry) => typeof entry === "string") : [];
  const recommendations = Array.isArray(body?.actual_crop_recommendations)
    ? body.actual_crop_recommendations.slice(0, 5).map((entry) => ({
        crop: String(entry?.crop ?? entry?.name ?? ""),
        score: typeof entry?.score === "number" ? entry.score : null
      })).filter((entry) => entry.crop)
    : [];
  return {
    environment: String(body?.environment ?? ""),
    scenario: String(body?.scenario ?? ""),
    // The service's own status word. The BFF does not paraphrase a decision it did not make.
    decision: String(body?.status ?? ""),
    provenance: Array.isArray(body?.executed_components)
      ? body.executed_components.join(", ") : null,
    skipped,
    recommendations,
    refusals,
    // UX-CP03-C: the climate branch travels too, in its own block, with what the service says
    // about its inputs and its limits.
    climate: climateAnswer(body)
  };
}

/* ---------------------------------------------------------------- route table */
// Every route the browser may reach. Anything absent is refused before any upstream call.
const ROUTES = [
  { method: "GET", pattern: /^\/api\/bff\/session$/, query: [], auth: false, handler: "session" },
  { method: "POST", pattern: /^\/api\/bff\/session$/, query: [], auth: false, handler: "login" },
  { method: "DELETE", pattern: /^\/api\/bff\/session$/, query: [], auth: true, handler: "logout" },
  { method: "GET", pattern: /^\/api\/bff\/context$/, query: [], auth: true, handler: "context" },
  // UX-CP02-A: the account's own surface. Both act on the caller's own principal; neither
  // names a user, and the farm's authority decides everything else.
  { method: "GET", pattern: /^\/api\/bff\/account$/, query: [], auth: true, handler: "account" },
  { method: "POST", pattern: /^\/api\/bff\/account\/password$/, query: [], auth: true,
    handler: "password", maxBody: 4 * 1024 },

  { method: "GET", pattern: /^\/api\/bff\/capture-requests$/, query: ["farm", "plot"],
    auth: true, handler: "captureRequests" },
  { method: "POST", pattern: /^\/api\/bff\/captures$/, query: [], auth: true, handler: "upload",
    maxBody: 8 * 1024 * 1024, multipart: true },
  { method: "GET", pattern: /^\/api\/bff\/captures$/, query: ["farm", "plot", "limit"],
    auth: true, handler: "captureHistory" },
  // UX-CP04-C: the durable camera schedule. These are the G02 scheduler's own definitions,
  // read and toggled in one named scope; a request they produce is a request, never a
  // photograph, and this BFF cannot run a worker.
  { method: "GET", pattern: /^\/api\/bff\/captures\/schedules$/, query: ["farm", "plot"],
    auth: true, handler: "schedules" },
  { method: "POST", pattern: /^\/api\/bff\/captures\/schedules$/, query: [], auth: true,
    handler: "scheduleUpsert", maxBody: 4 * 1024 },
  { method: "POST", pattern: /^\/api\/bff\/captures\/schedules\/([^/]+)\/enabled$/, query: [],
    auth: true, handler: "scheduleEnabled", maxBody: 2 * 1024 },
  // UX-CP04-B: direct analysis of a frame the operator supplies. It is a *separate* route from
  // the durable capture path on purpose: this one produces an answer and no durable capture,
  // and the page says so. The crop is not a client field: the BFF resolves it from the scope's
  // own active crop session and refuses when there is none or more than one.
  { method: "POST", pattern: /^\/api\/bff\/analysis\/direct$/, query: [], auth: true,
    handler: "directAnalysis", maxBody: 8 * 1024 * 1024, multipart: true },
  { method: "GET", pattern: /^\/api\/bff\/captures\/([^/]+)$/, query: [], auth: true,
    handler: "capture" },
  { method: "POST", pattern: /^\/api\/bff\/captures\/([^/]+)\/inference$/, query: [], auth: true,
    handler: "inference" },

  { method: "GET", pattern: /^\/api\/bff\/alerts$/, query: ["farm", "plot", "state"],
    auth: true, handler: "alerts" },
  { method: "GET", pattern: /^\/api\/bff\/alerts\/summary$/, query: ["farm", "plot"],
    auth: true, handler: "alertSummary" },
  // UX-CP04-C: one explicit scope, one sweep. This is the only way a browser can ask G04 to
  // look at what its producers actually recorded; it can admit nothing by itself.
  { method: "POST", pattern: /^\/api\/bff\/alerts\/sync$/, query: [], auth: true,
    handler: "alertSync", maxBody: 4 * 1024 },
  { method: "POST", pattern: /^\/api\/bff\/alerts\/([^/]+)\/acknowledge$/, query: [], auth: true,
    handler: "alertAction", action: "acknowledge" },
  { method: "POST", pattern: /^\/api\/bff\/alerts\/([^/]+)\/resolve$/, query: [], auth: true,
    handler: "alertAction", action: "resolve" },

  { method: "POST", pattern: /^\/api\/bff\/journeys$/, query: [], auth: true,
    handler: "journey", maxBody: 64 * 1024 },

  // UX-CP02-B: the farm and plot record, and the crop session that lives on a plot. The
  // notebook may describe a farm it holds a membership on; it may not create one it has no
  // membership on, and G01 decides both.
  // UX-CP05-A: the team. Creating an account is G01's own enrolment authority, forwarded with
  // the caller's token: the BFF can no more widen it than the browser can. Nothing here writes
  // a second user table, and no password is ever read back.
  { method: "GET", pattern: /^\/api\/bff\/team$/, query: ["farm", "plot"], auth: true,
    handler: "team" },
  { method: "POST", pattern: /^\/api\/bff\/team\/accounts$/, query: [], auth: true,
    handler: "teamAccount", maxBody: 4 * 1024 },
  { method: "GET", pattern: /^\/api\/bff\/farms$/, query: [], auth: true, handler: "farms" },
  { method: "PUT", pattern: /^\/api\/bff\/farms\/([^/]+)$/, query: [], auth: true,
    handler: "farm", maxBody: 4 * 1024 },
  { method: "PUT", pattern: /^\/api\/bff\/farms\/([^/]+)\/plots\/([^/]+)$/, query: [],
    auth: true, handler: "plot", maxBody: 8 * 1024 },
  { method: "GET", pattern: /^\/api\/bff\/crops$/, query: [], auth: true, handler: "crops" },
  // UX-CP03-A: accepted sensor history. Read-only, and the only observation route a browser
  // can reach: the ingestion boundary stays device authority and is never proxied here.
  // UX-CP03-B: the two control loops the dashboard summarises. Both are reads of the
  // domain's own state; neither page can actuate anything from here.
  { method: "GET", pattern: /^\/api\/bff\/irrigation\/status$/,
    query: ["farm", "plot"], auth: true, handler: "irrigationStatus" },
  { method: "GET", pattern: /^\/api\/bff\/ventilation\/status$/,
    query: ["farm", "plot"], auth: true, handler: "ventilationStatus" },
  { method: "GET", pattern: /^\/api\/bff\/observations$/,
    query: ["farm", "plot", "hours", "start", "end", "limit"], auth: true,
    handler: "observations" },
  { method: "GET", pattern: /^\/api\/bff\/crop-sessions$/, query: ["farm", "plot"], auth: true,
    handler: "cropSessions" },
  { method: "POST", pattern: /^\/api\/bff\/crop-sessions$/, query: [], auth: true,
    handler: "cropSession", maxBody: 4 * 1024 },
  { method: "POST", pattern: /^\/api\/bff\/crop-sessions\/([^/]+)\/close$/, query: [],
    auth: true, handler: "cropSessionClose", maxBody: 4 * 1024 }
];

const DECLARED_METHODS = new Map();
for (const route of ROUTES) {
  const key = route.pattern.source;
  if (!DECLARED_METHODS.has(key)) DECLARED_METHODS.set(key, new Set());
  DECLARED_METHODS.get(key).add(route.method);
}

/* --------------------------------------------------------------------- BFF */
export function createBff({
  upstreamOrigin,
  distDir,
  allowedHosts = ["127.0.0.1", "localhost", "[::1]"],
  sessionTtlSeconds = DEFAULT_TTL_SECONDS,
  secureCookie = false,
  port = null,
  expectedScheme = "http",
  now = () => Date.now(),
  logger = () => {}
} = {}) {
  if (!upstreamOrigin) throw new Error("upstreamOrigin is required");
  if (!distDir) throw new Error("distDir is required");
  if (port !== null && !Number.isInteger(Number(port))) throw new Error("port must be an integer");
  if (expectedScheme !== "http" && expectedScheme !== "https") {
    throw new Error("expectedScheme must be http or https");
  }

  const sessions = new Map();   // opaque id -> { token, userId, role, expiresAt }
  const root = resolve(distDir);

  function sweep() {
    const moment = now();
    for (const [id, session] of sessions) {
      if (session.expiresAt <= moment) sessions.delete(id);
    }
  }

  function readCookie(req) {
    const header = req.headers.cookie;
    // A cookie the BFF cannot parse is not an error page: it is the absence of a session,
    // and it must not become an internal error or an upstream call.
    if (typeof header !== "string" || header.length > 8192) return null;
    for (const part of header.split(";")) {
      const index = part.indexOf("=");
      if (index <= 0) continue;
      if (part.slice(0, index).trim() !== COOKIE_NAME) continue;
      const raw = part.slice(index + 1).trim();
      try {
        return decodeURIComponent(raw);
      } catch {
        return null;
      }
    }
    return null;
  }

  function cookieHeader(id, maxAgeSeconds) {
    const parts = [
      `${COOKIE_NAME}=${encodeURIComponent(id)}`,
      "Path=/",
      "HttpOnly",
      "SameSite=Strict",
      `Max-Age=${maxAgeSeconds}`
    ];
    // Host-only by construction: no Domain attribute is ever emitted.
    if (secureCookie) parts.push("Secure");
    return parts.join("; ");
  }

  function send(res, status, body, headers = {}) {
    const payload = body === undefined ? "" : JSON.stringify(body);
    res.writeHead(status, {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      // No CORS header is ever emitted: this origin serves this app and nothing else.
      "X-Content-Type-Options": "nosniff",
      "Referrer-Policy": "same-origin",
      ...headers
    });
    res.end(payload);
  }

  function hostAllowed(req) {
    const host = String(req.headers.host ?? "").trim();
    // The Host header is an untrusted string. Parse it strictly before it is compared,
    // and never let it reach URL construction unexamined: `new URL("/", "http://" + host)`
    // with a crafted host is how a request target escapes the origin it claims.
    if (!host || /[\s/\\@?#,]/.test(host)) return false;
    const match = /^(\[[0-9a-fA-F:.]+\]|[A-Za-z0-9.-]+)(?::(\d{1,5}))?$/.exec(host);
    if (!match) return false;
    const bare = match[1];
    const declared = match[2];
    if (endswithDot(bare)) return false;
    if (!allowedHosts.includes(bare)) return false;
    // A host that names a different port names a different origin. When this process
    // knows the port it listens on, the two must agree.
    if (declared !== undefined && port !== null && Number(declared) !== Number(port)) return false;
    return true;
  }

  function endswithDot(host) {
    return host.endsWith(".");
  }

  function sameOrigin(req) {
    const origin = req.headers.origin;
    if (origin !== undefined) {
      // `Origin: null`, an opaque origin and a different scheme are all refusals, not
      // "no origin". Only an exact scheme+authority match to this request's own Host
      // passes, and an origin that carries credentials is never one a browser sends.
      if (typeof origin !== "string" || origin === "null") return false;
      let parsed;
      try {
        parsed = new URL(origin);
      } catch {
        return false;
      }
      if (parsed.protocol !== `${expectedScheme}:`) return false;
      if (parsed.username || parsed.password) return false;
      if (parsed.pathname !== "/" || parsed.search || parsed.hash) return false;
      if (parsed.host !== String(req.headers.host ?? "")) return false;
    }
    const site = req.headers["sec-fetch-site"];
    if (site && site !== "same-origin" && site !== "none") return false;
    return true;
  }

  async function readBody(req, limit) {
    const chunks = [];
    let size = 0;
    let tooLarge = false;
    // A refusal that stops reading mid-body leaves the sender writing into a socket nobody
    // drains, and the browser sees a hang rather than a 413. Consume the body, keep none of
    // it, and refuse afterwards; the cap is only there so a pathological stream cannot be
    // used to occupy the process.
    for await (const chunk of req) {
      size += chunk.length;
      if (size > limit) tooLarge = true;
      if (tooLarge) chunks.length = 0;
      else chunks.push(chunk);
      if (size > limit * 8) break;
    }
    if (tooLarge) {
      const error = new Error("BODY_TOO_LARGE");
      error.code = "BODY_TOO_LARGE";
      throw error;
    }
    return Buffer.concat(chunks);
  }

  function dropSession(id) {
    if (id) sessions.delete(id);
  }

  // One shape for "the farm no longer honours this session", wherever it is learned. The
  // cookie is cleared too: a dead local session should not keep presenting itself.
  function revokedAnswer(res, id) {
    dropSession(id);
    return send(res, 401, { detail: "the farm revoked this session" },
      { "Set-Cookie": cookieHeader("", 0) });
  }

  /* ------------------------------------------------------------ static files */
  function serveStatic(req, res, pathname) {
    const head = req.method === "HEAD";
    if (req.method !== "GET" && !head) {
      return send(res, 405, { detail: "method not allowed" }, { Allow: "GET, HEAD" });
    }
    const candidate = normalize(join(root, pathname));
    // `/srv/app/dist` and `/srv/app/dist-elsewhere` share a prefix; only the first is ours.
    const inside = candidate === root || candidate.startsWith(root.endsWith("/") ? root : `${root}/`);
    let file = inside ? candidate : null;
    if (file && existsSync(file) && statSync(file).isFile()) {
      // served as-is
    } else if (pathname.startsWith("/assets/")) {
      return send(res, 404, { detail: "not found" });
    } else {
      // Single-page app: a real path renders the shell, which then asks the BFF.
      file = join(root, "index.html");
      if (!existsSync(file)) return send(res, 503, { detail: "the application is not built" });
    }
    const type = MIME[extname(file)] ?? "application/octet-stream";
    const cache = file.endsWith("index.html") ? "no-store"
      : "public, max-age=31536000, immutable";
    res.writeHead(200, {
      "Content-Type": type, "Cache-Control": cache,
      "X-Content-Type-Options": "nosniff",
      "X-Frame-Options": "DENY",
      "Content-Security-Policy":
        "default-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; " +
        "style-src 'self'; script-src 'self'; connect-src 'self'; font-src 'self'; " +
        "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    });
    if (head) return res.end();
    createReadStream(file).pipe(res);
  }

  /* ----------------------------------------------------------------- handlers */
  async function handleLogin(req, res) {
    const raw = await readBody(req, 16 * 1024);
    let credentials = null;
    try { credentials = JSON.parse(raw.toString("utf8") || "{}"); } catch { credentials = null; }
    if (!credentials || typeof credentials.username !== "string"
        || typeof credentials.password !== "string") {
      return send(res, 400, { detail: "a username and password are required" });
    }
    const login = await upstream(upstreamOrigin, "/api/v1/g01/sessions", {
      method: "POST",
      body: JSON.stringify({ username: credentials.username, password: credentials.password }),
      contentType: "application/json"
    });
    if (login.status !== 200 || !login.json?.session_token) {
      // One message for every failure: the BFF never enumerates accounts either.
      return send(res, 401, { detail: "credentials do not verify" });
    }
    const token = String(login.json.session_token);
    const me = await upstream(upstreamOrigin, "/api/v1/g01/me", { token });
    if (me.status !== 200 || !me.json) {
      return send(res, 503, { detail: "the farm answered a token it cannot verify" });
    }
    const role = Array.isArray(me.json.roles) && me.json.roles.length
      ? String(me.json.roles[0]) : "VIEWER";
    const id = randomBytes(SESSION_BYTES).toString("base64url");
    const ttl = Number(sessionTtlSeconds);
    const session = { token, userId: String(me.json.user_id ?? ""), role,
                      expiresAt: now() + ttl * 1000 };
    sessions.set(id, session);
    logger("session.opened", { user: session.userId, role });
    const view = sessionView(session, me.json);
    return send(res, 200, view, { "Set-Cookie": cookieHeader(id, ttl) });
  }

  async function handleSession(req, res, session, id) {
    if (!session) return send(res, 401, { detail: "no session" });
    const me = await upstream(upstreamOrigin, "/api/v1/g01/me", { token: session.token });
    if (me.status === 401) return revokedAnswer(res, id);
    if (me.status !== 200 || !me.json) return send(res, 503, { detail: "the farm is unavailable" });
    return send(res, 200, sessionView(session, me.json));
  }

  async function handleLogout(req, res, session, id) {
    if (!session) {
      // Nothing to revoke: the browser is told the cookie is gone, which is the truth.
      return send(res, 204, undefined, { "Set-Cookie": cookieHeader("", 0) });
    }
    let result;
    try {
      result = await upstream(upstreamOrigin, "/api/v1/g01/sessions/current",
        { method: "DELETE", token: session.token });
    } catch (error) {
      // Signing out is a promise that the farm's session ended. If it cannot be kept, say
      // so and leave the session in place: a green "signed out" over a live token is the
      // one wrong answer available here.
      logger("session.revoke_uncharacterised", { message: String(error?.message ?? error) });
      return send(res, 503, {
        detail: "the farm did not confirm the revocation; the session is still open"
      });
    }
    if (result.status === 401) {
      // G01 already considers it gone: authoritative, and the same outcome.
      logger("session.already_revoked", {});
      return send(res, 204, undefined, { "Set-Cookie": cookieHeader("", 0) });
    }
    if (result.status !== 200 && result.status !== 204) {
      logger("session.revoke_refused", { status: result.status });
      return send(res, 503, {
        detail: "the farm did not confirm the revocation; the session is still open"
      });
    }
    dropSession(id);
    logger("session.closed", {});
    return send(res, 204, undefined, { "Set-Cookie": cookieHeader("", 0) });
  }

  async function handleContext(req, res, session, id) {
    const me = await upstream(upstreamOrigin, "/api/v1/g01/me", { token: session.token });
    if (me.status === 401) return revokedAnswer(res, id);
    if (me.status !== 200 || !me.json) return send(res, 503, { detail: "the farm is unavailable" });
    const memberships = me.json.memberships ?? [];
    // The farm's own record, when it has one. The membership is the authority; the record is
    // only a description, and a farm without one keeps `label: null` rather than its id
    // dressed up as a name.
    const record = await upstream(upstreamOrigin, "/api/v1/g01/farms", { token: session.token });
    const described = new Map();
    if (record.status === 200 && record.json) {
      for (const row of record.json.farms ?? []) described.set(row.farm, row);
    }
    const farms = new Map();
    for (const row of memberships) {
      if (row.farm === "*") continue;
      if (!farms.has(row.farm)) farms.set(row.farm, new Set());
      if (row.plot) farms.get(row.farm).add(row.plot);
    }
    for (const [farm, row] of described) {
      if (!farms.has(farm)) farms.set(farm, new Set());
      // A membership covering the whole farm sees every plot the farm describes; a
      // plot-only membership sees only its own plot.
      if (memberships.some((row2) => row2.farm === farm && !row2.plot)) {
        for (const plot of row.plots ?? []) farms.get(farm).add(plot.plot);
      }
    }
    const catalogue = await upstream(upstreamOrigin, "/api/v1/profiles/crops",
      { token: session.token });
    // Readiness is reported, not assumed: when either description is missing the notebook
    // is told which part is degraded and shows what it does have.
    const degraded = [];
    if (record.status !== 200) degraded.push("farm records");
    if (catalogue.status !== 200) degraded.push("crop catalogue");
    return send(res, 200, {
      farms: [...farms.entries()].map(([farm, plots]) => {
        const row = described.get(farm);
        const labels = new Map((row?.plots ?? []).map((plot) => [plot.plot, plot.label]));
        return {
          id: farm,
          label: row?.label ?? null,
          described: row?.described === true,
          environment: (row?.plots ?? []).find((plot) => plot.environment)?.environment ?? null,
          plots: [...plots].map((plot) => ({
            id: plot,
            label: labels.get(plot) ?? null,
            environment: (row?.plots ?? []).find((entry) => entry.plot === plot)
              ?.environment ?? null
          }))
        };
      }),
      crops: catalogue.status === 200
        ? (catalogue.json.crops ?? []).filter((row) => row.enabled !== false)
          .map((row) => ({ id: String(row.id ?? ""), label: row.display_name ?? row.id }))
        : [],
      degraded: degraded.length ? degraded.join(", ") : null
    });
  }

  /** Read a small JSON object body, refusing anything that is not one. */
  async function readObject(req, limit, allowed) {
    let parsed;
    try {
      const raw = await readBody(req, limit);
      parsed = JSON.parse(raw.toString("utf8") || "{}");
    } catch (error) {
      if (error.code === "BODY_TOO_LARGE") return { tooLarge: true };
      return { invalid: "the request body is not JSON" };
    }
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      return { invalid: "the request body is not an object" };
    }
    const unknown = Object.keys(parsed).filter((key) => !allowed.includes(key));
    if (unknown.length) return { invalid: `the request carries no such field: ${unknown[0]}` };
    return { body: parsed };
  }

  function farmView(row) {
    // A farm the authority has no record for is still a real farm this account holds a
    // membership on. `label: null` says exactly that; nothing here invents a name.
    return {
      farm: String(row.farm ?? ""),
      label: row.label ?? null,
      timezone: row.timezone ?? null,
      described: row.described === true,
      revision: typeof row.revision === "number" ? row.revision : null,
      role: row.role ?? null,
      characteristics: row.characteristics ?? {},
      plots: (row.plots ?? []).map((plot) => ({
        plot: String(plot.plot ?? ""),
        label: plot.label ?? null,
        environment: plot.environment ?? null,
        revision: typeof plot.revision === "number" ? plot.revision : null,
        characteristics: plot.characteristics ?? {}
      }))
    };
  }

  async function handleFarms(req, res, session, id) {
    const result = await upstream(upstreamOrigin, "/api/v1/g01/farms", { token: session.token });
    if (result.status === 401) return revokedAnswer(res, id);
    if (result.status !== 200 || !result.json) {
      return send(res, result.status === 200 ? 503 : result.status,
        { detail: result.json?.detail ?? "the farm did not answer" });
    }
    return send(res, 200, {
      count: Array.isArray(result.json.farms) ? result.json.farms.length : 0,
      farms: (result.json.farms ?? []).map(farmView)
    });
  }

  async function handleFarmWrite(req, res, session, id, farm) {
    const read = await readObject(req, 4 * 1024, ["label", "timezoneName", "timezone_name",
      "expectedRevision", "expected_revision"]);
    if (read.tooLarge) return send(res, 413, { detail: "the request body is too large" });
    if (read.invalid) return send(res, 400, { detail: read.invalid });
    const { body } = read;
    if (typeof body.label !== "string" || !body.label.trim()) {
      return send(res, 400, { detail: "a farm needs a label" });
    }
    const timezone = body.timezoneName ?? body.timezone_name ?? "UTC";
    if (typeof timezone !== "string") return send(res, 400, { detail: "the timezone is not text" });
    const revision = body.expectedRevision ?? body.expected_revision ?? null;
    if (revision !== null && (!Number.isInteger(revision) || revision < 0)) {
      return send(res, 400, { detail: "the expected revision is not a revision number" });
    }
    const result = await upstream(upstreamOrigin, `/api/v1/g01/farms/${encodeURIComponent(farm)}`,
      {
        method: "PUT", token: session.token, contentType: "application/json",
        body: JSON.stringify({ label: body.label.trim(), timezone_name: timezone,
          expected_revision: revision })
      });
    if (result.status === 401) return revokedAnswer(res, id);
    if (result.status === 403) {
      return send(res, 403, { detail: "you may not change this farm" });
    }
    if (result.status === 409) {
      return send(res, 409, {
        detail: "somebody changed this farm since this page loaded; reload it and try again"
      });
    }
    if (result.status !== 200 || !result.json) {
      return send(res, result.status === 200 ? 503 : result.status,
        { detail: result.json?.detail ?? "the farm did not answer" });
    }
    logger("farm.written", { farm, revision: result.json.revision ?? null });
    return send(res, 200, farmView({ ...result.json, plots: result.json.plots ?? [] }));
  }

  async function handlePlotWrite(req, res, session, id, params) {
    const [farm, plot] = params;
    const read = await readObject(req, 8 * 1024, ["label", "environment", "characteristics",
      "expectedRevision", "expected_revision"]);
    if (read.tooLarge) return send(res, 413, { detail: "the request body is too large" });
    if (read.invalid) return send(res, 400, { detail: read.invalid });
    const { body } = read;
    if (body.environment !== "open_field" && body.environment !== "greenhouse") {
      return send(res, 400, { detail: "a plot is either an open field or a greenhouse" });
    }
    const label = typeof body.label === "string" ? body.label : "";
    const revision = body.expectedRevision ?? body.expected_revision ?? null;
    if (revision !== null && (!Number.isInteger(revision) || revision < 0)) {
      return send(res, 400, { detail: "the expected revision is not a revision number" });
    }
    let characteristics = body.characteristics ?? null;
    if (characteristics !== null) {
      if (typeof characteristics !== "object" || Array.isArray(characteristics)) {
        return send(res, 400, { detail: "the characteristics are not an object" });
      }
      characteristics = Object.fromEntries(Object.entries(characteristics)
        .filter(([, value]) => value !== null && value !== undefined));
    }
    const result = await upstream(upstreamOrigin,
      `/api/v1/g01/farms/${encodeURIComponent(farm)}/plots/${encodeURIComponent(plot)}`, {
        method: "PUT", token: session.token, contentType: "application/json",
        body: JSON.stringify({ label, environment: body.environment,
          characteristics, expected_revision: revision })
      });
    if (result.status === 401) return revokedAnswer(res, id);
    if (result.status === 403) return send(res, 403, { detail: "you may not change this plot" });
    if (result.status === 409) {
      return send(res, 409, {
        detail: "somebody changed this plot since this page loaded; reload it and try again"
      });
    }
    if (result.status !== 200 || !result.json) {
      return send(res, result.status === 200 ? 503 : result.status,
        { detail: result.json?.detail ?? "the farm did not answer" });
    }
    logger("plot.written", { farm, plot, revision: result.json.revision ?? null });
    return send(res, 200, {
      farm: result.json.farm ?? farm,
      plot: String(result.json.plot ?? plot),
      label: result.json.label ?? null,
      environment: result.json.environment ?? null,
      revision: typeof result.json.revision === "number" ? result.json.revision : null,
      characteristics: result.json.characteristics ?? {}
    });
  }

  /**
   * Accepted sensor history, projected for a dashboard.
   *
   * Freshness is computed here, from the farm's own cadence and the age of the newest point,
   * so every screen says the same thing about the same reading. Nothing is smoothed, filled
   * or interpolated: a gap stays a gap.
   */
  async function handleObservations(req, res, session, id, query) {
    const params = new URLSearchParams(query.text ?? "");
    const farm = (params.get("farm") ?? "").trim();
    const plot = (params.get("plot") ?? "").trim();
    if (!farm || !plot) {
      return send(res, 400, { detail: "a history read names one farm and one plot" });
    }
    // A wildcard is not an address. The farm refuses it too; refusing it here means the
    // browser cannot even ask the question.
    if (farm === "*" || plot === "*") {
      return send(res, 400, { detail: "a history read names one farm and one plot" });
    }
    const upstreamQuery = new URLSearchParams();
    upstreamQuery.set("farm", farm);
    upstreamQuery.set("plot", plot);
    const hours = params.get("hours");
    const start = params.get("start");
    const end = params.get("end");
    if (start && end) {
      upstreamQuery.set("start", start);
      upstreamQuery.set("end", end);
    } else {
      const span = hours === null ? 6 : Number(hours);
      if (!Number.isFinite(span) || span <= 0 || span > 24 * 31) {
        return send(res, 400, { detail: "the history window is a positive number of hours" });
      }
      const until = new Date();
      const since = new Date(until.getTime() - span * 3600 * 1000);
      upstreamQuery.set("start", since.toISOString().replace(/\.\d+Z$/, "Z"));
      upstreamQuery.set("end", until.toISOString().replace(/\.\d+Z$/, "Z"));
    }
    if (params.get("limit")) upstreamQuery.set("limit", params.get("limit"));
    const result = await upstream(upstreamOrigin,
      `/api/v1/observations?${upstreamQuery.toString()}`, { token: session.token });
    if (result.status === 401) return revokedAnswer(res, id);
    if (result.status === 403) {
      return send(res, 403, { detail: "this farm and plot are not in your scope" });
    }
    if (result.status !== 200 || !result.json) {
      return send(res, result.status === 200 ? 503 : result.status,
        { detail: result.json?.detail ?? "the farm could not answer" });
    }
    const cadence = result.json.cadence ?? null;
    const intervalMinutes = Number(cadence?.intervalMinutes ?? 0) || null;
    const toleranceSeconds = Number(cadence?.toleranceSeconds ?? 0);
    const points = (result.json.observations ?? []).map((row) => ({
      observationId: row.observationId,
      observedAtUtc: row.observedAtUtc,
      receivedAtUtc: row.receivedAtUtc,
      sequence: row.sequence,
      origin: row.origin,
      values: row.values ?? {},
      units: row.units ?? {},
      provenance: row.provenance ?? {}
    }));
    const newest = result.json.latest ?? (points.length ? points[points.length - 1] : null);
    let freshness = { state: "MISSING", ageSeconds: null, expectedIntervalSeconds: null,
                      ageReadings: null };
    if (newest) {
      const ageSeconds = Math.max(0,
        Math.round((Date.now() - Date.parse(newest.observedAtUtc)) / 1000));
      const interval = intervalMinutes === null ? null : intervalMinutes * 60;
      let state = "UNKNOWN";
      let ageReadings = null;
      if (interval !== null) {
        ageReadings = Math.round((ageSeconds / interval) * 10) / 10;
        if (ageSeconds <= interval + toleranceSeconds) state = "FRESH";
        else if (ageSeconds <= 2 * interval) state = "LATE";
        else state = "STALE";
      }
      freshness = { state, ageSeconds, expectedIntervalSeconds: interval, ageReadings };
    }
    // A cadence break inside the window is visible in the data and is reported as such
    // rather than smoothed away: a grower looking at a chart must be able to see the gap.
    let irregular = false;
    let largestGapSeconds = null;
    if (intervalMinutes !== null && points.length > 1) {
      for (let index = 1; index < points.length; index += 1) {
        const gap = Math.round((Date.parse(points[index].observedAtUtc)
          - Date.parse(points[index - 1].observedAtUtc)) / 1000);
        if (largestGapSeconds === null || gap > largestGapSeconds) largestGapSeconds = gap;
        if (gap > 2 * intervalMinutes * 60 + toleranceSeconds) irregular = true;
      }
    }
    return send(res, 200, {
      contract: result.json.contract ?? null,
      scope: { farm, plot },
      window: result.json.window ?? null,
      state: result.json.state ?? (points.length ? "RECORDED" : "EMPTY"),
      count: points.length,
      cadence,
      freshness,
      irregular,
      largestGapSeconds,
      points,
      ledger: result.json.ledger ?? null
    });
  }

  /** The concrete farm/plot a status read is about, or a 400 that says why. */
  function statusScope(query) {
    const params = new URLSearchParams(query.text ?? "");
    const farm = (params.get("farm") ?? "").trim();
    const plot = (params.get("plot") ?? "").trim();
    if (!farm || !plot || farm === "*" || plot === "*") return null;
    return { farm, plot };
  }

  /**
   * Irrigation: what the domain has actually accounted for, and nothing more.
   *
   * The numbers are the pump simulation's own accounting (integers of millilitres as the
   * domain reports them). Zero delivered is a real zero — it means no water was recorded,
   * not that the farm is dry — so the page labels it rather than colouring it.
   */
  async function handleIrrigationStatus(req, res, session, id, query) {
    const scope = statusScope(query);
    if (!scope) {
      return send(res, 400, { detail: "a status read names one farm and one plot" });
    }
    const params = new URLSearchParams(scope);
    const [accounting, operations] = await Promise.all([
      upstream(upstreamOrigin, `/api/v1/pump-simulation/accounting?${params}`,
        { token: session.token }),
      upstream(upstreamOrigin, `/api/v1/pump-simulation/operations?${params}`,
        { token: session.token })
    ]);
    if (accounting.status === 401 || operations.status === 401) return revokedAnswer(res, id);
    if (accounting.status === 403 || operations.status === 403) {
      return send(res, 403, { detail: "this farm and plot are not in your scope" });
    }
    if (accounting.status !== 200 || !accounting.json) {
      return send(res, accounting.status === 200 ? 503 : accounting.status,
        { detail: accounting.json?.detail ?? "the irrigation record could not be read" });
    }
    const record = accounting.json.accounting ?? null;
    const list = Array.isArray(operations.json?.operations) ? operations.json.operations : [];
    const last = list.length ? list[list.length - 1] : null;
    return send(res, 200, {
      scope,
      recorded: Boolean(record),
      simulated: operations.json?.simulated ?? null,
      physicalPumpCommand: operations.json?.physical_pump_command ?? null,
      actuationEnabled: operations.json?.actuation_enabled ?? null,
      accounting: record === null ? null : {
        today: record.today ?? null,
        deliveredTodayMl: record.delivered_today_ml ?? null,
        reservedTodayMl: record.reserved_today_ml ?? null,
        uncertainTodayMl: record.uncertain_today_ml ?? null,
        deliveredLifetimeMl: record.delivered_lifetime_ml ?? null,
        currentCycleStatus: record.current_cycle_status ?? null,
        currentCycleBudgetMl: record.current_cycle_budget_ml ?? null,
        currentCycleUsageMl: record.current_cycle_usage_ml ?? null,
        note: record.cycle_note ?? null
      },
      operationCount: list.length,
      lastOperation: last === null ? null : {
        operationId: last.operation_id ?? last.operationId ?? null,
        state: last.state ?? last.status ?? null,
        startedAtUtc: last.started_at ?? last.startedAtUtc ?? null,
        endedAtUtc: last.ended_at ?? last.endedAtUtc ?? null
      }
    });
  }

  /**
   * Ventilation: the domain's own state words, passed through verbatim.
   *
   * `uninitialized` is the honest answer for a window that was never confirmed, and it is
   * shown as the word the domain used. Nothing here becomes "closed", "off" or "ok".
   */
  async function handleVentilationStatus(req, res, session, id, query) {
    const scope = statusScope(query);
    if (!scope) {
      return send(res, 400, { detail: "a status read names one farm and one plot" });
    }
    const params = new URLSearchParams(scope);
    const result = await upstream(upstreamOrigin, `/api/v1/vent-simulation/state?${params}`,
      { token: session.token });
    if (result.status === 401) return revokedAnswer(res, id);
    if (result.status === 403) {
      return send(res, 403, { detail: "this farm and plot are not in your scope" });
    }
    if (result.status !== 200 || !result.json) {
      return send(res, result.status === 200 ? 503 : result.status,
        { detail: result.json?.detail ?? "the ventilation state could not be read" });
    }
    const state = result.json.state ?? null;
    const fault = result.json.fault_assessment ?? null;
    return send(res, 200, {
      scope,
      assessedAtUtc: result.json.assessed_at ?? null,
      state: state === null ? null : {
        state: state.state ?? null,
        reportedState: state.reported_state ?? null,
        reportedQuality: state.reported_quality ?? null,
        positionTrusted: state.position_trusted ?? null,
        initializationConfirmed: state.initialization_confirmed ?? null,
        initializationTimestamp: state.initialization_timestamp ?? null,
        desiredState: state.desired_state ?? null,
        stateVersion: state.state_version ?? null,
        awaitingReconciliation: state.awaiting_reconciliation ?? null,
        manualOverride: state.manual_override ?? null,
        activeVentilationReasons: state.active_ventilation_reasons ?? null
      },
      fault: fault === null ? null : {
        feedbackStatus: fault.feedback_status ?? null,
        feedbackFreshness: fault.feedback_freshness ?? null,
        communicationStatus: fault.communication_status ?? null,
        suspectedActuatorJam: fault.suspected_actuator_jam ?? null,
        issues: Array.isArray(fault.issues) ? fault.issues.slice(0, 20) : []
      }
    });
  }

  async function handleCrops(req, res, session, id) {
    const result = await upstream(upstreamOrigin, "/api/v1/profiles/crops",
      { token: session.token });
    if (result.status === 401) return revokedAnswer(res, id);
    if (result.status !== 200 || !result.json) {
      return send(res, result.status === 200 ? 503 : result.status,
        { detail: result.json?.detail ?? "the farm could not list its crops" });
    }
    // The catalogue's own ids and its own display names. A disabled crop is offered as
    // disabled rather than hidden: a grower whose crop vanished from the list has been told
    // something false about their own farm.
    return send(res, 200, {
      crops: (result.json.crops ?? []).map((row) => ({
        id: String(row.id ?? ""),
        label: row.display_name ?? String(row.id ?? ""),
        enabled: row.enabled !== false
      }))
    });
  }

  async function handleCropSessions(req, res, session, id, query) {
    const result = await upstream(upstreamOrigin, "/api/v1/g01/crops/sessions",
      { token: session.token });
    if (result.status === 401) return revokedAnswer(res, id);
    if (result.status !== 200 || !result.json) {
      return send(res, result.status === 200 ? 503 : result.status,
        { detail: result.json?.detail ?? "the farm could not list the crops on this plot" });
    }
    const wanted = new URLSearchParams(query.text ?? "");
    const farm = wanted.get("farm");
    const plot = wanted.get("plot");
    const rows = (result.json.crop_sessions ?? [])
      .filter((row) => (farm === null || row.farm === farm)
        && (plot === null || row.plot === plot))
      .map((row) => ({
        cropSessionId: String(row.crop_session_id ?? ""),
        farm: row.farm ?? null,
        plot: row.plot ?? null,
        crop: row.crop ?? null,
        status: row.status ?? null,
        startedAt: row.started_at ?? null,
        endedAt: row.ended_at ?? null,
        revision: typeof row.revision === "number" ? row.revision : null
      }));
    return send(res, 200, { count: rows.length, cropSessions: rows });
  }

  async function handleCropSession(req, res, session, id) {
    const read = await readObject(req, 4 * 1024, ["farm", "plot", "crop"]);
    if (read.tooLarge) return send(res, 413, { detail: "the request body is too large" });
    if (read.invalid) return send(res, 400, { detail: read.invalid });
    const { body } = read;
    for (const field of ["farm", "plot", "crop"]) {
      if (typeof body[field] !== "string" || !body[field].trim()) {
        return send(res, 400, { detail: `the ${field} is required` });
      }
    }
    const result = await upstream(upstreamOrigin, "/api/v1/g01/crops/sessions", {
      method: "POST", token: session.token, contentType: "application/json",
      body: JSON.stringify({ farm: body.farm.trim(), plot: body.plot.trim(),
        crop: body.crop.trim() })
    });
    if (result.status === 401) return revokedAnswer(res, id);
    if (result.status === 403) {
      return send(res, 403, { detail: "you may not start a crop on this plot" });
    }
    if (result.status === 422 || result.status === 400) {
      return send(res, 422, { detail: result.json?.detail ?? "the farm refused this crop" });
    }
    if (result.status !== 200 || !result.json) {
      return send(res, result.status === 200 ? 503 : result.status,
        { detail: result.json?.detail ?? "the farm did not answer" });
    }
    logger("crop_session.started", { crop: body.crop, farm: body.farm });
    return send(res, 200, {
      cropSessionId: String(result.json.crop_session_id ?? ""),
      farm: result.json.farm ?? null, plot: result.json.plot ?? null,
      crop: result.json.crop ?? null, status: result.json.status ?? null
    });
  }

  async function handleCropSessionClose(req, res, session, id, cropSessionId) {
    const read = await readObject(req, 4 * 1024, ["reason"]);
    if (read.tooLarge) return send(res, 413, { detail: "the request body is too large" });
    if (read.invalid) return send(res, 400, { detail: read.invalid });
    const reason = typeof read.body.reason === "string" && read.body.reason.trim()
      ? read.body.reason.trim().slice(0, 120) : "ended";
    const target = `/api/v1/g01/crops/sessions/${encodeURIComponent(cropSessionId)}`
      + `/close?reason=${encodeURIComponent(reason)}`;
    const result = await upstream(upstreamOrigin, target, { method: "POST", token: session.token });
    if (result.status === 401) return revokedAnswer(res, id);
    if (result.status === 403) {
      return send(res, 403, { detail: "you may not end a crop on this plot" });
    }
    if (result.status === 404) return send(res, 404, { detail: "no such crop session" });
    if (result.status !== 200 || !result.json) {
      return send(res, result.status === 200 ? 503 : result.status,
        { detail: result.json?.detail ?? "the farm did not answer" });
    }
    logger("crop_session.closed", { cropSessionId });
    return send(res, 200, {
      cropSessionId: String(result.json.crop_session_id ?? cropSessionId),
      status: result.json.status ?? null, endedAt: result.json.ended_at ?? null
    });
  }

  async function handleAccount(req, res, session, id) {
    const me = await upstream(upstreamOrigin, "/api/v1/g01/me", { token: session.token });
    if (me.status === 401) return revokedAnswer(res, id);
    if (me.status !== 200 || !me.json) return send(res, 503, { detail: "the farm is unavailable" });
    const caps = await upstream(upstreamOrigin, "/api/v1/g01/me/capabilities",
      { token: session.token });
    if (caps.status === 401) return revokedAnswer(res, id);
    if (caps.status !== 200 || !caps.json) {
      return send(res, 503, { detail: "the farm could not report what this account may do" });
    }
    return send(res, 200, {
      actor: { id: me.json.user_id, roles: me.json.roles ?? [] },
      memberships: (me.json.memberships ?? []).map((row) => ({
        farm: row.farm, plot: row.plot ?? null, role: row.role
      })),
      // Straight from the authority's own matrix: the page shows what G01 said it may do,
      // and this process keeps no second copy of the rules.
      scopes: (caps.json.scopes ?? []).map((row) => ({
        farm: row.farm ?? null, plot: row.plot ?? null, role: row.role,
        permissions: Array.isArray(row.permissions) ? row.permissions : []
      })),
      global: (me.json.memberships ?? []).some((row) => row.farm === "*" && !row.plot)
    });
  }

  function teamScope(query) {
    const farm = String(query.get("farm") ?? "").trim().toLowerCase();
    const plot = String(query.get("plot") ?? "").trim().toLowerCase();
    if (!farm || farm === "*") return null;
    return { farm, plot: plot || null };
  }

  async function handleTeam(req, res, session, id) {
    const url = new URL(req.url, "http://bff.invalid");
    const scope = teamScope(url.searchParams);
    if (!scope) return send(res, 400, { detail: "a team read names one concrete farm" });
    const params = new URLSearchParams();
    params.set("farm", scope.farm);
    if (scope.plot) params.set("plot", scope.plot);
    const result = await upstream(upstreamOrigin, `/api/v1/g01/users?${params}`,
      { token: session.token });
    if (result.status === 401) return revokedAnswer(res, id);
    if (result.status === 403) {
      return send(res, 403, { detail: "this farm and plot are not yours to administer" });
    }
    if (result.status !== 200 || !result.json) {
      return send(res, result.status === 200 ? 503 : result.status,
        { detail: result.json?.detail ?? "the farm could not list its team" });
    }
    return send(res, 200, {
      scope,
      count: Number(result.json.count ?? 0),
      memberships: (result.json.memberships ?? []).map((row) => ({
        membershipId: row.membership_id ?? null,
        userId: row.user_id ?? null,
        username: row.username ?? null,
        farm: row.farm ?? null,
        plot: row.plot ?? null,
        role: row.role ?? null,
        grantedAt: row.granted_at ?? null,
        grantedBy: row.granted_by ?? null,
        revokedAt: row.revoked_at ?? null
      }))
    });
  }

  async function handleTeamAccount(req, res, session, id) {
    let body = null;
    try {
      body = await readObject(req, 4 * 1024, ["username", "password", "role", "farm", "plot"]);
    } catch {
      return send(res, 400, { detail: "the request could not be read" });
    }
    if (body.tooLarge) return send(res, 413, { detail: "the request is larger than this route accepts" });
    if (body.invalid) return send(res, 400, { detail: body.invalid });
    const payload = body.body ?? {};
    const username = String(payload.username ?? "").trim();
    const password = typeof payload.password === "string" ? payload.password : "";
    const role = String(payload.role ?? "").trim().toUpperCase();
    const farm = String(payload.farm ?? "").trim().toLowerCase();
    const plot = String(payload.plot ?? "").trim().toLowerCase();
    if (!username) return send(res, 422, { detail: "an account needs a username" });
    if (!password) return send(res, 422, { detail: "an account needs a password" });
    if (!farm || farm === "*") {
      return send(res, 422, { detail: "an account is created in one concrete farm" });
    }
    if (!["OWNER", "OPERATOR", "VIEWER"].includes(role)) {
      return send(res, 422, { detail: "role must be OWNER, OPERATOR or VIEWER" });
    }
    const forward = { username, password, role, farm };
    if (plot) forward.plot = plot;
    const result = await upstream(upstreamOrigin, "/api/v1/g01/users", {
      method: "POST", token: session.token,
      body: Buffer.from(JSON.stringify(forward), "utf8"),
      contentType: "application/json"
    });
    if (result.status === 401) return revokedAnswer(res, id);
    if (result.status !== 200) {
      const detail = result.json?.detail;
      return send(res, result.status, {
        detail: typeof detail === "string" ? detail
          : "the farm refused to create this account"
      });
    }
    return send(res, 200, {
      userId: result.json?.user_id ?? null,
      username, role, farm, plot: plot || null,
      // The account exists and may sign in; the notebook says what it did and what it did not.
      note: ("the account was created by the farm's own enrolment authority; its password "
        + "was never stored by this notebook")
    });
  }

  async function handlePassword(req, res, session, id) {
    const raw = await readBody(req, 4 * 1024);
    let body = null;
    try {
      body = JSON.parse(raw.toString("utf8") || "{}");
    } catch {
      return send(res, 400, { detail: "the request body is not JSON" });
    }
    const unknown = Object.keys(body ?? {}).filter(
      (key) => key !== "currentPassword" && key !== "newPassword"
        && key !== "current_password" && key !== "new_password");
    if (!body || typeof body !== "object" || unknown.length) {
      return send(res, 400, { detail: unknown.length
        ? `the request carries no such field: ${unknown[0]}`
        : "a current and a new password are required" });
    }
    const current = body.currentPassword ?? body.current_password;
    const next = body.newPassword ?? body.new_password;
    if (typeof current !== "string" || typeof next !== "string") {
      return send(res, 400, { detail: "a current and a new password are required" });
    }
    // Revalidate the session first. The password route answers 401 both for "this session is
    // no longer honoured" and for "the current password does not verify", and those are two
    // different things to tell a grower: one means sign in again, the other means retype.
    const stillValid = await upstream(upstreamOrigin, "/api/v1/g01/me", { token: session.token });
    if (stillValid.status === 401) return revokedAnswer(res, id);
    if (stillValid.status !== 200) return send(res, 503, { detail: "the farm is unavailable" });

    const result = await upstream(upstreamOrigin, "/api/v1/g01/me/password", {
      method: "POST", token: session.token,
      body: JSON.stringify({ current_password: current, new_password: next }),
      contentType: "application/json"
    });
    if (result.status === 401) {
      // the authority verified the credential; this 401 means it did not verify
      return send(res, 401, { detail: "the current password does not verify" });
    }
    if (result.status === 422) {
      const detail = result.json?.detail;
      const text = typeof detail === "string" ? detail
        : Array.isArray(detail) && detail.length ? String(detail[0]?.msg ?? "")
          : "the new password does not meet the farm's rules";
      return send(res, 422, { detail: text });
    }
    if (result.status !== 200 || !result.json) {
      return send(res, result.status === 200 ? 503 : result.status,
        { detail: result.json?.detail ?? "the farm did not answer" });
    }
    logger("account.password_changed", { sessionsRevoked: result.json.sessions_revoked ?? null });
    return send(res, 200, {
      changed: result.json.changed === true,
      sessionsRevoked: typeof result.json.sessions_revoked === "number"
        ? result.json.sessions_revoked : null
    });
  }

  function forwardQuery(search, allowed) {
    const params = new URLSearchParams(search);
    const seen = new Set();
    for (const [key, value] of params) {
      if (!allowed.includes(key)) return { ok: false, detail: `unknown query parameter: ${key}` };
      // `?farm=a&farm=b` is ambiguous, and `URLSearchParams.get` would silently answer
      // `a`. Refusing the request is the only answer that cannot be read as a filter.
      if (seen.has(key)) return { ok: false, detail: `the query parameter is repeated: ${key}` };
      seen.add(key);
      if (value === "") return { ok: false, detail: `the query parameter is empty: ${key}` };
    }
    const kept = new URLSearchParams();
    for (const key of allowed) {
      const value = params.get(key);
      if (value !== null) kept.set(key, value);
    }
    const text = kept.toString();
    return { ok: true, text: text ? `?${text}` : "" };
  }

  /* ------------------------------------------------------------------ dispatch */
  async function handle(req, res) {
    sweep();

    // Host first: the request target below is resolved against it, so it has to be a host
    // this process is willing to be before anything else looks at the request.
    if (!hostAllowed(req)) return send(res, 421, { detail: "host not allowed" });

    const target = typeof req.url === "string" ? req.url : "";
    if (!target.startsWith("/") || target.length > 4096 || target.includes("\u0000")) {
      return send(res, 400, { detail: "malformed request target" });
    }
    let url;
    try {
      url = new URL(target, `${expectedScheme}://${req.headers.host}`);
    } catch {
      return send(res, 400, { detail: "malformed request target" });
    }

    if (!url.pathname.startsWith("/api/")) {
      return serveStatic(req, res, url.pathname);
    }

    const route = ROUTES.find((entry) => entry.pattern.test(url.pathname)
      && entry.method === req.method);
    if (!route) {
      const declared = DECLARED_METHODS.get(
        ROUTES.find((entry) => entry.pattern.test(url.pathname))?.pattern.source);
      // A path the notebook never declared is *not found*, never "forbidden": a 403 would
      // confirm that something is there.
      return send(res, declared ? 405 : 404,
        { detail: declared ? "method not allowed" : "not found" },
        declared ? { Allow: [...declared, "HEAD"].join(", ") } : {});
    }

    if (req.method !== "GET" && req.method !== "HEAD") {
      if (!sameOrigin(req)) return send(res, 403, { detail: "cross-origin request refused" });
      if (req.headers[CSRF_HEADER] !== "1") {
        return send(res, 403, { detail: "the notebook's own request header is required" });
      }
    } else if (!sameOrigin(req)) {
      return send(res, 403, { detail: "cross-origin request refused" });
    }

    // The table's patterns are literal, so an encoded separator (`%2f`, `%5c`, `%00`) only
    // ever produced a path that happened to match. It does not match anything now: no
    // route decodes an id, and no id is ever passed through to upstream unvalidated.
    const match = route.pattern.exec(url.pathname);
    if (!match) return send(res, 404, { detail: "not found" });
    let routeParam = null;
    const routeParams = [];
    if (match.length > 1) {
      for (const captured of match.slice(1)) {
        const value = routeIdFrom(captured);
        if (!value) return send(res, 404, { detail: "not found" });
        routeParams.push(value);
      }
      routeParam = routeParams[0];
    }

    const query = forwardQuery(url.search, route.query ?? []);
    if (!query.ok) return send(res, 400, { detail: query.detail });

    const id = readCookie(req);
    const session = id ? sessions.get(id) : null;
    if (session && session.expiresAt <= now()) {
      dropSession(id);
      return send(res, 401, { detail: "the session has expired" },
        { "Set-Cookie": cookieHeader("", 0) });
    }

    // Every handler below reads a body, parses a cookie or talks upstream. One boundary
    // catches all of it: a body-size violation must answer 413, not become an internal
    // error, and it must do so on the routes that run before any session is looked at too.
    try {
      switch (route.handler) {
        case "session":
        return await handleSession(req, res, session, id);
        case "login":
          return await handleLogin(req, res);
        case "logout":
          return await handleLogout(req, res, session, id);
        case "context":
          if (!session) return send(res, 401, { detail: "no session" });
          return await handleContext(req, res, session, id);
        case "account":
          if (!session) return send(res, 401, { detail: "no session" });
          return await handleAccount(req, res, session, id);
        case "team":
          if (!session) return send(res, 401, { detail: "no session" });
          return await handleTeam(req, res, session, id);
        case "teamAccount":
          if (!session) return send(res, 401, { detail: "no session" });
          return await handleTeamAccount(req, res, session, id);
        case "password":
          if (!session) return send(res, 401, { detail: "no session" });
          return await handlePassword(req, res, session, id);
        case "farms":
          if (!session) return send(res, 401, { detail: "no session" });
          return await handleFarms(req, res, session, id);
        case "farm":
          if (!session) return send(res, 401, { detail: "no session" });
          return await handleFarmWrite(req, res, session, id, routeParam);
        case "plot":
          if (!session) return send(res, 401, { detail: "no session" });
          return await handlePlotWrite(req, res, session, id, routeParams);
        case "crops":
          if (!session) return send(res, 401, { detail: "no session" });
          return await handleCrops(req, res, session, id);
        case "irrigationStatus":
          if (!session) return send(res, 401, { detail: "no session" });
          return await handleIrrigationStatus(req, res, session, id, query);
        case "ventilationStatus":
          if (!session) return send(res, 401, { detail: "no session" });
          return await handleVentilationStatus(req, res, session, id, query);
        case "observations":
          if (!session) return send(res, 401, { detail: "no session" });
          return await handleObservations(req, res, session, id, query);
        case "cropSessions":
          if (!session) return send(res, 401, { detail: "no session" });
          return await handleCropSessions(req, res, session, id, query);
        case "cropSession":
          if (!session) return send(res, 401, { detail: "no session" });
          return await handleCropSession(req, res, session, id);
        case "cropSessionClose":
          if (!session) return send(res, 401, { detail: "no session" });
          return await handleCropSessionClose(req, res, session, id, routeParam);
        default:
          break;
      }

      if (!session) return send(res, 401, { detail: "no session" });

      const token = session.token;

      if (route.handler === "captureRequests") {
        const result = await upstream(upstreamOrigin,
          `/api/v1/captures/requests${query.text}`, { token });
        if (result.status === 401) return revokedAnswer(res, id);
        if (result.status !== 200 || !result.json) {
          return send(res, result.status === 200 ? 503 : result.status,
            { detail: result.json?.detail ?? "the farm could not answer" });
        }
        return send(res, 200, {
          contract: result.json.contract ?? null,
          physicalCaptureClaimed: result.json.physical_capture_claimed ?? null,
          scopeFilter: result.json.scope_filter ?? null,
          requests: (result.json.requests ?? []).map((row) => ({
            requestId: String(row.request_id ?? ""),
            jobId: row.job_id ?? null,
            captureIdentity: row.capture_identity ?? null,
            // The producer's own word for how far the consumer got, kept separate from the
            // request's own `state`: "pending_consumer" and "UNAVAILABLE" are both true and
            // they mean different things.
            consumerState: row.consumer_state ?? null,
            state: row.state ?? null,
            requestedAtUtc: row.requested_at_utc ?? null,
            scope: { farm: row.scope?.farm ?? null, plot: row.scope?.plot ?? null }
          }))
        });
      }

      if (route.handler === "capture") {
        const result = await upstream(upstreamOrigin,
          `/api/v1/captures/${encodeURIComponent(routeParam)}`, { token });
        if (result.status === 401) return revokedAnswer(res, id);
        if (result.status !== 200 || !result.json) {
          return send(res, result.status === 200 ? 503 : result.status,
            { detail: result.json?.detail ?? "the farm could not answer" });
        }
        const snapshot = result.json.capture ?? {};
        return send(res, 200, {
          captureId: String(snapshot.capture_id ?? ""),
          receiptId: snapshot.receipt_id ?? null,
          jobId: snapshot.job_id ?? null,
          state: snapshot.state ?? null,
          inferenceState: snapshot.inference_state ?? null,
          // A label is reported only where G03 recorded one. `confidence: null` means the
          // runtime produced nothing to be confident about, and is shown as such.
          label: snapshot.label ?? null,
          confidence: typeof snapshot.confidence === "number" ? snapshot.confidence : null,
          reason: snapshot.reason ?? null,
          attempt: typeof snapshot.attempt === "number" ? snapshot.attempt : null,
          evidenceTier: result.json.evidence_tier ?? null,
          physicalCaptureClaimed: result.json.physical_capture_claimed ?? null,
          scope: { farm: result.json.receipt_scope?.farm ?? null,
                   plot: result.json.receipt_scope?.plot ?? null }
        });
      }


      if (route.handler === "schedules") {
        const url = new URL(req.url, "http://bff.invalid");
        const farm = (url.searchParams.get("farm") ?? "").trim();
        const plot = (url.searchParams.get("plot") ?? "").trim();
        if (!farm || farm === "*") {
          return send(res, 400, { detail: "a concrete farm is required" });
        }
        if (plot === "*") return send(res, 400, { detail: "'*' is not a plot" });
        const query = new URLSearchParams({ farm });
        if (plot) query.set("plot", plot);
        const result = await upstream(upstreamOrigin,
          `/api/v1/g02/scheduler/status?${query.toString()}`, { token });
        if (result.status === 401) return revokedAnswer(res, id);
        if (result.status !== 200 || !result.json) {
          return send(res, result.status === 200 ? 503 : result.status,
            { detail: result.json?.detail ?? "the farm could not answer for its scheduler" });
        }
        const schedules = (result.json.schedules ?? [])
          .filter((row) => row.job_family === "camera.capture.request")
          .map((row) => ({
            scheduleId: String(row.schedule_id ?? ""),
            farm: row.farm ?? null, plot: row.plot ?? null,
            intervalSeconds: typeof row.interval_s === "number" ? row.interval_s : null,
            nextDueUtc: row.due_at_utc ?? null,
            enabled: row.enabled === true || row.enabled === 1,
            mode: row.mode ?? null,
            revision: typeof row.revision === "number" ? row.revision : null
          }));
        const requests = (result.json.camera_requests ?? []).map((row) => ({
          requestId: String(row.request_id ?? ""),
          jobId: row.job_id ?? null,
          state: row.state ?? null,
          consumerState: row.consumer_state ?? null,
          requestedAtUtc: row.requested_at_utc ?? null
        }));
        return send(res, 200, {
          scope: { farm, plot: plot || null },
          schedules,
          requests,
          // A worker is a process; its liveness is evidence that schedules are being run,
          // not a claim that a camera exists.
          workers: Array.isArray(result.json.workers)
            ? result.json.workers.map((row) => ({
                state: row.state ?? null,
                lastHeartbeatUtc: row.last_heartbeat_utc ?? null,
                cycles: typeof row.cycles === "number" ? row.cycles : null,
                jobsCompleted: typeof row.jobs_completed === "number" ? row.jobs_completed : null,
                jobsFailed: typeof row.jobs_failed === "number" ? row.jobs_failed : null
              }))
            : [],
          physicalCaptureClaimed: false,
          automaticPhysicalCapture: false
        });
      }

      if (route.handler === "scheduleUpsert") {
        const raw = await readBody(req, route.maxBody);
        let body = null;
        try { body = JSON.parse(raw.toString("utf8") || "{}"); } catch { body = null; }
        const farm = typeof body?.farm === "string" ? body.farm.trim() : "";
        const plot = typeof body?.plot === "string" ? body.plot.trim() : "";
        const minutes = Number(body?.intervalMinutes);
        if (!farm || farm === "*") return send(res, 400, { detail: "a concrete farm is required" });
        if (plot === "*") return send(res, 400, { detail: "'*' is not a plot" });
        if (!Number.isFinite(minutes) || minutes < 1 || minutes > 1440) {
          return send(res, 422, { detail: "the interval must be between 1 and 1440 minutes" });
        }
        // One definition per scope: the id is derived, so asking twice revises rather than
        // accumulating. A job materialized from it runs under the caller's own grant.
        const scheduleId = `camera-capture:${farm}:${plot || "farm"}`;
        const answer = await upstream(upstreamOrigin, "/api/v1/g02/scheduler/schedules", {
          method: "POST", token, contentType: "application/json",
          body: JSON.stringify({ farm, ...(plot ? { plot } : {}), schedule_id: scheduleId,
                                 job_family: "camera.capture.request", mode: "automate",
                                 interval_s: Math.round(minutes * 60), due_in_s: minutes * 60,
                                 payload: { scope: { farm, ...(plot ? { plot } : {}) } } })
        });
        if (answer.status === 401) return revokedAnswer(res, id);
        if (answer.status !== 200 || !answer.json) {
          return send(res, answer.status === 200 ? 503 : answer.status,
            { detail: answer.json?.detail ?? "the farm refused this schedule" });
        }
        return send(res, 200, {
          scheduleId: String(answer.json.schedule_id ?? scheduleId),
          revision: answer.json.revision ?? null,
          intervalMinutes: Math.round(minutes),
          note: "a schedule produces a capture *request*. It does not capture anything itself."
        });
      }

      if (route.handler === "scheduleEnabled") {
        const raw = await readBody(req, route.maxBody);
        let body = null;
        try { body = JSON.parse(raw.toString("utf8") || "{}"); } catch { body = null; }
        if (typeof body?.enabled !== "boolean") {
          return send(res, 422, { detail: "enabled must be true or false" });
        }
        const answer = await upstream(upstreamOrigin,
          `/api/v1/g02/scheduler/schedules/${encodeURIComponent(routeParam)}/enabled`, {
            method: "POST", token, contentType: "application/json",
            body: JSON.stringify({ enabled: body.enabled })
          });
        if (answer.status === 401) return revokedAnswer(res, id);
        if (answer.status !== 200) {
          return send(res, answer.status, { detail: answer.json?.detail
            ?? "the farm refused this change" });
        }
        return send(res, 200, {
          scheduleId: String(routeParam), enabled: body.enabled,
          revision: answer.json?.revision ?? null,
          note: body.enabled
            ? "enabled: the farm's worker will ask for a frame when the schedule falls due"
            : "disabled: no new request will be produced, and accepted work is not deleted"
        });
      }

      if (route.handler === "captureHistory") {
        const url = new URL(req.url, "http://bff.invalid");
        const farm = (url.searchParams.get("farm") ?? "").trim();
        const plot = (url.searchParams.get("plot") ?? "").trim();
        const limit = (url.searchParams.get("limit") ?? "").trim();
        if (!farm || farm === "*") {
          return send(res, 400, { detail: "a concrete farm is required" });
        }
        if (plot === "*") return send(res, 400, { detail: "'*' is not a plot" });
        const query = new URLSearchParams({ farm });
        if (plot) query.set("plot", plot);
        if (limit) query.set("limit", limit);
        const result = await upstream(upstreamOrigin,
          `/api/v1/captures/history?${query.toString()}`, { token });
        if (result.status === 401) return revokedAnswer(res, id);
        if (result.status !== 200 || !result.json) {
          return send(res, result.status === 200 ? 503 : result.status,
            { detail: result.json?.detail ?? "the farm could not answer" });
        }
        const rows = Array.isArray(result.json.captures) ? result.json.captures : [];
        return send(res, 200, {
          scope: { farm: result.json.scope_filter?.farm ?? farm,
                   plot: result.json.scope_filter?.plot ?? (plot || null) },
          count: rows.length,
          // Each row is G03's own durable record. `crop: null` means the capture recorded no
          // crop (a legacy record); it is never filled in from what the plot grows today.
          captures: rows.map((row) => ({
            captureId: String(row.capture_id ?? ""),
            requestId: row.request_id ?? null,
            admittedAtUtc: row.admitted_at_utc ?? null,
            receiptId: row.receipt_id ?? null,
            bytesSha256: row.bytes_sha256 ?? null,
            byteLength: typeof row.byte_length === "number" ? row.byte_length : null,
            jobId: row.job_id ?? null,
            jobState: row.job_state ?? null,
            reason: row.reason ?? null,
            crop: row.crop_binding?.crop ?? null,
            cropBindingState: row.crop_binding?.state ?? "UNBOUND",
            modelVersion: row.crop_binding?.model_version ?? null,
            label: row.label ?? null,
            confidence: typeof row.confidence === "number" ? row.confidence : null,
            confidenceUnit: row.confidence_unit ?? null
          })),
          physicalCaptureClaimed: false
        });
      }

      if (route.handler === "directAnalysis") {
        const raw = await readBody(req, route.maxBody);
        const type = String(req.headers["content-type"] ?? "");
        if (!type.toLowerCase().startsWith("multipart/form-data")) {
          return send(res, 415, { detail: "direct analysis accepts a multipart image upload" });
        }
        let form;
        try {
          form = await new Request("http://bff.invalid/analysis", {
            method: "POST", headers: { "content-type": type }, body: raw
          }).formData();
        } catch {
          return send(res, 400, { detail: "the upload could not be read" });
        }
        const farm = String(form.get("farm") ?? "").trim();
        const plot = String(form.get("plot") ?? "").trim();
        const file = form.get("file");
        if (!farm || farm === "*") return send(res, 400, { detail: "a concrete farm is required" });
        if (!plot) return send(res, 400, { detail: "a concrete plot is required" });
        if (!(file && typeof file === "object" && typeof file.arrayBuffer === "function")) {
          return send(res, 422, { detail: "an image file is required" });
        }
        // UX-CP05 P0-4: the crop AND the environment are the farm's answer, not this page's.
        // The analysis boundary resolves both from the plot's own records — a client field
        // cannot choose either — and the answer says where they came from.
        const forward = new FormData();
        forward.append("file", new Blob([Buffer.from(await file.arrayBuffer())],
          { type: file.type || "image/jpeg" }), file.name || "frame.jpg");
        forward.append("farm", farm);
        forward.append("plot", plot);
        const answer = await upstream(upstreamOrigin, "/api/v1/captures/direct-analysis",
          { method: "POST", token, body: forward });
        if (answer.status === 401) return revokedAnswer(res, id);
        if (answer.status !== 200 || !answer.json) {
          // The model's own refusal is the answer: it names the blocker (a missing runtime pin,
          // an unsupported crop, a plot with no usable record) and is shown as `unavailable`,
          // never replaced with a guess.
          const raw = answer.json?.detail;
          const detail = typeof raw === "string" ? raw : (raw?.detail ?? "the analysis could not run");
          const code = typeof raw === "object" && raw?.code ? String(raw.code) : "ANALYSIS_UNAVAILABLE";
          return send(res, answer.status === 200 ? 503 : answer.status, {
            code,
            crop: typeof raw === "object" ? raw.crop ?? null : null,
            detail
          });
        }
        const body = answer.json;
        return send(res, 200, {
          kind: "direct",
          crop: body.crop ?? null,
          cropSource: body.crop_source ?? null,
          environment: body.environment ?? null,
          environmentSource: body.environment_source ?? null,
          label: body.label ?? null,
          rawLabel: body.rawLabel ?? null,
          confidence: typeof body.confidence === "number" ? body.confidence : null,
          confidenceUnit: body.confidenceUnit ?? "probability",
          status: body.status ?? null,
          modelVersion: body.modelVersion ?? null,
          releaseStatus: body.releaseStatus ?? null,
          rule5: body.rule5 ?? null,
          limitations: Array.isArray(body.limitations) ? body.limitations : [],
          imageValidation: body.imageValidation ?? null,
          // Two statements the page repeats rather than infers: the operator supplied the
          // frame, and a confidence is not a diagnosis.
          physicalCaptureClaimed: false,
          diagnosisConfirmed: false,
          durableCapture: false
        });
      }

      if (route.handler === "upload") {
        const body = await readBody(req, route.maxBody);
        const result = await upstream(upstreamOrigin, "/api/v1/captures", {
          method: "POST", token, body,
          contentType: req.headers["content-type"] ?? "application/octet-stream"
        });
        if (result.status === 401) return revokedAnswer(res, id);
        if (result.status !== 200 && result.status !== 201) {
          return send(res, result.status, { detail: result.json?.detail ?? "the upload was refused" });
        }
        // The upload answer is flat: the receipt, the image's own digest and the inference
        // job are siblings, not a nested `capture`. The receipt is what makes the frame
        // evidence; `inference_state: "PENDING"` is not a diagnosis and is not shown as one.
        return send(res, result.status, {
          captureId: String(result.json?.capture_id ?? ""),
          captureIdentity: result.json?.capture_identity ?? null,
          receiptId: result.json?.receipt_id ?? null,
          jobId: result.json?.job_id ?? null,
          requestId: result.json?.request_id ?? null,
          inferenceState: result.json?.inference_state ?? null,
          inferenceIdentity: result.json?.inference_identity ?? null,
          bindingDigest: result.json?.binding_digest ?? null,
          evidenceTier: result.json?.evidence_tier ?? null,
          physicalCaptureClaimed: result.json?.physical_capture_claimed ?? null,
          idempotent: result.json?.idempotent ?? null,
          image: {
            bytesSha256: result.json?.image?.bytes_sha256 ?? null,
            byteLength: typeof result.json?.image?.byte_length === "number"
              ? result.json.image.byte_length : null,
            width: result.json?.image?.width ?? null,
            height: result.json?.image?.height ?? null
          },
          exclusion: result.json?.exclusion ?? null
        });
      }

      if (route.handler === "inference") {
        const result = await upstream(upstreamOrigin,
          `/api/v1/captures/${encodeURIComponent(routeParam)}/inference`,
          { method: "POST", token });
        if (result.status === 401) return revokedAnswer(res, id);
        if (result.status !== 200) {
          return send(res, result.status, { detail: result.json?.detail ?? "inference refused" });
        }
        const outcome = result.json?.outcome ?? {};
        const status = result.json?.status ?? {};
        return send(res, 200, {
          captureId: result.json?.capture_id ?? null,
          jobId: result.json?.job_id ?? null,
          // outcome.state is the runtime's own word (`UNAVAILABLE_OR_DEGRADED` on a host
          // with no model). 200 means "the request was served", nothing more.
          state: outcome.state ?? null,
          reason: outcome.reason ?? null,
          executionClass: outcome.execution_class ?? null,
          resultDigest: outcome.result_digest ?? null,
          exclusion: outcome.exclusion ?? null,
          note: result.json?.note ?? null,
          label: status.label ?? null,
          confidence: typeof status.confidence === "number" ? status.confidence : null,
          inferenceState: status.inference_state ?? null,
          attempt: typeof status.attempt === "number" ? status.attempt : null
        });
      }

      if (route.handler === "alertSync") {
        const raw = await readBody(req, route.maxBody);
        let body = null;
        try { body = JSON.parse(raw.toString("utf8") || "{}"); } catch { body = null; }
        const farm = typeof body?.farm === "string" ? body.farm.trim() : "";
        const plot = typeof body?.plot === "string" ? body.plot.trim() : "";
        if (!farm || farm === "*") {
          return send(res, 400, { detail: "a concrete farm scope is required to sync alerts" });
        }
        if (plot === "*") return send(res, 400, { detail: "'*' is not a plot" });
        const answer = await upstream(upstreamOrigin, "/api/v1/alerts/sync", {
          method: "POST", token,
          body: JSON.stringify(plot ? { farm, plot } : { farm }),
          contentType: "application/json"
        });
        if (answer.status === 401) return revokedAnswer(res, id);
        if (answer.status !== 200 || !answer.json) {
          return send(res, answer.status === 200 ? 503 : answer.status,
            { detail: answer.json?.detail ?? "the farm could not sweep its producer evidence" });
        }
        const admitted = Array.isArray(answer.json.admitted) ? answer.json.admitted : [];
        const skipped = Array.isArray(answer.json.skipped) ? answer.json.skipped : [];
        return send(res, 200, {
          contract: answer.json.contract ?? null,
          scope: answer.json.scope_filter ?? { farm, plot: plot || null },
          capturesConsidered: typeof answer.json.captures_considered === "number"
            ? answer.json.captures_considered : null,
          admittedCount: admitted.length,
          skippedCount: skipped.length,
          // The sweep's own statement about delivery: an admitted alert is a durable row, a
          // notification is an intent, and nothing is sent from here.
          delivery: answer.json.delivery ?? null,
          admitted: admitted.map((row) => alertView(row))
        });
      }

      if (route.handler === "alerts" || route.handler === "alertSummary") {
        const path = route.handler === "alerts" ? "/api/v1/alerts" : "/api/v1/alerts/summary";
        const result = await upstream(upstreamOrigin, `${path}${query.text}`, { token });
        if (result.status === 401) return revokedAnswer(res, id);
        if (result.status !== 200 || !result.json) {
          return send(res, result.status === 200 ? 503 : result.status,
            { detail: result.json?.detail ?? "the farm could not answer" });
        }
        if (route.handler === "alertSummary") {
          return send(res, 200, {
            contract: result.json.contract ?? null,
            counts: result.json.counts ?? {},
            scopeFilter: result.json.scope_filter ?? null,
            delivery: result.json.delivery ?? null
          });
        }
        return send(res, 200, {
          contract: result.json.contract ?? null,
          scopeFilter: result.json.scope_filter ?? null,
          delivery: result.json.delivery ?? null,
          alerts: (result.json.alerts ?? []).map((row) => alertView(row))
        });
      }

      if (route.handler === "alertAction") {
        const body = await readBody(req, 8 * 1024);
        const alertId = encodeURIComponent(routeParam);
        // The browser names the version it saw; G04's `AlertActIn` is `extra="forbid"` and
        // calls it `expected_version`. Forwarding the browser's body verbatim answered 422
        // `extra_forbidden` for every act, so the translation is done here, once, and an act
        // that names no version is refused here rather than guessed at.
        let expectedVersion;
        if (body.length) {
          let act = null;
          try {
            act = JSON.parse(body.toString("utf8"));
          } catch {
            return send(res, 400, { detail: "the act body is not JSON" });
          }
          if (!act || typeof act !== "object" || Array.isArray(act)) {
            return send(res, 400, { detail: "the act body must be an object" });
          }
          const unknown = Object.keys(act).filter(
            (key) => key !== "version" && key !== "expectedVersion");
          if (unknown.length) {
            return send(res, 400, { detail: `the act carries no such field: ${unknown[0]}` });
          }
          expectedVersion = act.expectedVersion ?? act.version;
          if (expectedVersion !== undefined && expectedVersion !== null) {
            const fence = Number(expectedVersion);
            if (!Number.isInteger(fence) || fence < 0) {
              return send(res, 400, { detail: "the expected version is not a version" });
            }
            expectedVersion = fence;
          } else {
            expectedVersion = undefined;
          }
        }
        const actBody = expectedVersion === undefined
          ? undefined
          : Buffer.from(JSON.stringify({ expected_version: expectedVersion }), "utf8");
        const result = await upstream(upstreamOrigin,
          `/api/v1/alerts/${alertId}/${route.action}`,
          { method: "POST", token, body: actBody,
            contentType: actBody ? "application/json" : undefined });
        if (result.status === 401) return revokedAnswer(res, id);
        if (result.status !== 200) {
          return send(res, result.status,
            { detail: result.json?.detail ?? "the action was refused" });
        }
        // Acknowledgement and resolution answer with the whole alert row, re-projected.
        // The version the next act must fence against is the one the farm just returned.
        return send(res, 200, alertView(result.json?.alert ?? {}));
      }

      if (route.handler === "journey") {
        // UX-CP03-C: the declaration the workflow contract accepts. `run_climate_cycle` was
        // always in the contract and never forwarded, which is why a greenhouse monitoring
        // journey could not reach the farm's own climate branch at all.
        const read = await readObject(req, route.maxBody, ["journey", "environment", "scenario",
          "crop", "stage", "farm", "plot", "soil", "soil_type", "growing_medium",
          "measurement_methods", "greenhouse_capability", "greenhouse_observations",
          "run_climate_cycle", "climate_context", "weather", "weather_source", "weather_region",
          "weather_latitude", "weather_longitude", "irrigation", "month", "farm_region",
          "planting_date", "planting_intent", "disease_model_version"]);
        if (read.tooLarge) return send(res, 413, { detail: "the request is larger than this route accepts" });
        if (read.invalid) return send(res, 400, { detail: read.invalid });
        if (typeof read.body.journey !== "string" && typeof read.body.environment !== "string") {
          // Nothing the farm would recognise: refuse here, with no upstream call and no
          // invented journey.
          return send(res, 400, { detail: "a journey needs an environment and a scenario" });
        }
        const body = Buffer.from(JSON.stringify(read.body), "utf8");
        const result = await upstream(upstreamOrigin, "/api/v1/workflow/evaluate",
          { method: "POST", token, body, contentType: "application/json",
            signal: AbortSignal.timeout(JOURNEY_TIMEOUT_MS) });
        if (result.status === 401) return revokedAnswer(res, id);
        if (result.status === 200) return send(res, 200, journeyAnswer(result.json ?? {}));
        if (result.status === 422 || result.status === 409 || result.status === 403) {
          // A refusal keeps the farm's own sentence. A screen that shows the decision word
          // without the reason it was refused has told the grower nothing they can act on.
          const detail = typeof result.json?.detail === "string" ? result.json.detail : null;
          return send(res, result.status, { ...journeyAnswer(result.json ?? {}), detail });
        }
        return send(res, result.status === 200 ? 503 : result.status,
          { detail: result.json?.detail ?? "the workflow service could not answer" });
      }
    } catch (error) {
      if (error?.code === "BODY_TOO_LARGE") {
        return send(res, 413, { detail: "the request is larger than this route accepts" });
      }
      if (error?.name === "TimeoutError" || error?.name === "AbortError") {
        return send(res, 504, { detail: "the farm did not answer in time" });
      }
      logger("upstream.failure", { message: String(error?.message ?? error) });
      return send(res, 502, { detail: "the farm could not be reached" });
    }

    return send(res, 404, { detail: "not found" });
  }

  return {
    handle,
    // Exposed for tests and for the operator's own inspection; contains no token.
    inspect: () => ({
      sessions: [...sessions.entries()].map(([id, session]) => ({
        idSha256: createHash("sha256").update(id).digest("hex").slice(0, 12),
        user: session.userId, role: session.role, expiresAt: session.expiresAt
      })),
      upstreamOrigin,
      journeyTimeoutMs: JOURNEY_TIMEOUT_MS
    })
  };
}
