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
const CSRF_HEADER = "x-notebook-request";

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
    skipped: Array.isArray(body?.skipped_components) ? body.skipped_components : [],
    recommendations,
    refusals
  };
}

/* ---------------------------------------------------------------- route table */
// Every route the browser may reach. Anything absent is refused before any upstream call.
const ROUTES = [
  { method: "GET", pattern: /^\/api\/bff\/session$/, query: [], auth: false, handler: "session" },
  { method: "POST", pattern: /^\/api\/bff\/session$/, query: [], auth: false, handler: "login" },
  { method: "DELETE", pattern: /^\/api\/bff\/session$/, query: [], auth: true, handler: "logout" },
  { method: "GET", pattern: /^\/api\/bff\/context$/, query: [], auth: true, handler: "context" },

  { method: "GET", pattern: /^\/api\/bff\/capture-requests$/, query: ["farm", "plot"],
    auth: true, handler: "captureRequests" },
  { method: "POST", pattern: /^\/api\/bff\/captures$/, query: [], auth: true, handler: "upload",
    maxBody: 8 * 1024 * 1024, multipart: true },
  { method: "GET", pattern: /^\/api\/bff\/captures\/([^/]+)$/, query: [], auth: true,
    handler: "capture" },
  { method: "POST", pattern: /^\/api\/bff\/captures\/([^/]+)\/inference$/, query: [], auth: true,
    handler: "inference" },

  { method: "GET", pattern: /^\/api\/bff\/alerts$/, query: ["farm", "plot", "state"],
    auth: true, handler: "alerts" },
  { method: "GET", pattern: /^\/api\/bff\/alerts\/summary$/, query: ["farm", "plot"],
    auth: true, handler: "alertSummary" },
  { method: "POST", pattern: /^\/api\/bff\/alerts\/([^/]+)\/acknowledge$/, query: [], auth: true,
    handler: "alertAction", action: "acknowledge" },
  { method: "POST", pattern: /^\/api\/bff\/alerts\/([^/]+)\/resolve$/, query: [], auth: true,
    handler: "alertAction", action: "resolve" },

  { method: "POST", pattern: /^\/api\/bff\/journeys$/, query: [], auth: true,
    handler: "journey", maxBody: 64 * 1024 }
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
  now = () => Date.now(),
  logger = () => {}
} = {}) {
  if (!upstreamOrigin) throw new Error("upstreamOrigin is required");
  if (!distDir) throw new Error("distDir is required");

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
    if (!header) return null;
    for (const part of header.split(";")) {
      const [name, ...rest] = part.trim().split("=");
      if (name === COOKIE_NAME) return decodeURIComponent(rest.join("="));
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
    const host = String(req.headers.host ?? "");
    const bare = host.replace(/:\d+$/, "");
    return allowedHosts.includes(bare);
  }

  function sameOrigin(req) {
    const origin = req.headers.origin;
    if (origin) {
      try {
        const parsed = new URL(origin);
        if (parsed.host !== String(req.headers.host ?? "")) return false;
      } catch {
        return false;
      }
    }
    const site = req.headers["sec-fetch-site"];
    if (site && site !== "same-origin" && site !== "none") return false;
    return true;
  }

  async function readBody(req, limit) {
    const chunks = [];
    let size = 0;
    for await (const chunk of req) {
      size += chunk.length;
      if (size > limit) {
        const error = new Error("BODY_TOO_LARGE");
        error.code = "BODY_TOO_LARGE";
        throw error;
      }
      chunks.push(chunk);
    }
    return Buffer.concat(chunks);
  }

  function dropSession(id) {
    if (id) sessions.delete(id);
  }

  /* ------------------------------------------------------------ static files */
  function serveStatic(req, res, pathname) {
    const head = req.method === "HEAD";
    if (req.method !== "GET" && !head) {
      return send(res, 405, { detail: "method not allowed" }, { Allow: "GET, HEAD" });
    }
    const candidate = normalize(join(root, pathname));
    let file = candidate.startsWith(root) ? candidate : null;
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

  async function handleSession(req, res, session) {
    if (!session) return send(res, 401, { detail: "no session" });
    const me = await upstream(upstreamOrigin, "/api/v1/g01/me", { token: session.token });
    if (me.status === 401) return send(res, 401, { detail: "the farm revoked this session" });
    if (me.status !== 200 || !me.json) return send(res, 503, { detail: "the farm is unavailable" });
    return send(res, 200, sessionView(session, me.json));
  }

  async function handleLogout(req, res, session, id) {
    if (session) {
      await upstream(upstreamOrigin, "/api/v1/g01/sessions/current",
        { method: "DELETE", token: session.token });
    }
    dropSession(id);
    logger("session.closed", {});
    return send(res, 204, undefined, { "Set-Cookie": cookieHeader("", 0) });
  }

  async function handleContext(req, res, session) {
    const me = await upstream(upstreamOrigin, "/api/v1/g01/me", { token: session.token });
    if (me.status === 401) return send(res, 401, { detail: "the farm revoked this session" });
    if (me.status !== 200 || !me.json) return send(res, 503, { detail: "the farm is unavailable" });
    const memberships = me.json.memberships ?? [];
    const farms = new Map();
    for (const row of memberships) {
      if (row.farm === "*") continue;
      if (!farms.has(row.farm)) farms.set(row.farm, new Set());
      if (row.plot) farms.get(row.farm).add(row.plot);
    }
    return send(res, 200, {
      farms: [...farms.entries()].map(([farm, plots]) => ({
        id: farm, label: farm,
        plots: [...plots].map((plot) => ({ id: plot, label: plot }))
      })),
      // There is no crop-catalogue route on this host; an empty list is honest, a
      // guessed one would not be.
      crops: [],
      degraded: null
    });
  }

  function forwardQuery(search, allowed) {
    const params = new URLSearchParams(search);
    for (const key of params.keys()) {
      if (!allowed.includes(key)) return { ok: false, detail: `unknown query parameter: ${key}` };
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
    const url = new URL(req.url ?? "/", `http://${req.headers.host ?? "127.0.0.1"}`);

    if (!hostAllowed(req)) return send(res, 421, { detail: "host not allowed" });

    if (!url.pathname.startsWith("/api/")) {
      return serveStatic(req, res, url.pathname);
    }

    const route = ROUTES.find((entry) => entry.pattern.test(url.pathname)
      && entry.method === req.method);
    if (!route) {
      const known = ROUTES.some((entry) => entry.pattern.test(url.pathname));
      // A path the notebook never declared is *not found*, never "forbidden": a 403 would
      // confirm that something is there.
      return send(res, known ? 405 : 404,
        { detail: known ? "method not allowed" : "not found" });
    }

    if (req.method !== "GET" && req.method !== "HEAD") {
      if (!sameOrigin(req)) return send(res, 403, { detail: "cross-origin request refused" });
      if (req.headers[CSRF_HEADER] !== "1") {
        return send(res, 403, { detail: "the notebook's own request header is required" });
      }
    } else if (!sameOrigin(req)) {
      return send(res, 403, { detail: "cross-origin request refused" });
    }

    const query = forwardQuery(url.search, route.query ?? []);
    if (!query.ok) return send(res, 400, { detail: query.detail });

    const id = readCookie(req);
    const session = id ? sessions.get(id) : null;
    if (session && session.expiresAt <= now()) {
      dropSession(id);
      return send(res, 401, { detail: "the session has expired" });
    }

    const match = route.pattern.exec(url.pathname);

    switch (route.handler) {
      case "session":
        return handleSession(req, res, session);
      case "login":
        return handleLogin(req, res);
      case "logout":
        return handleLogout(req, res, session, id);
      case "context":
        if (!session) return send(res, 401, { detail: "no session" });
        return handleContext(req, res, session);
      default:
        break;
    }

    if (!session) return send(res, 401, { detail: "no session" });

    const token = session.token;

    try {
      if (route.handler === "captureRequests") {
        const result = await upstream(upstreamOrigin,
          `/api/v1/captures/requests${query.text}`, { token });
        if (result.status === 401) { dropSession(id); return send(res, 401, { detail: "revoked" }); }
        if (result.status !== 200 || !result.json) {
          return send(res, result.status === 200 ? 503 : result.status,
            { detail: result.json?.detail ?? "the farm could not answer" });
        }
        return send(res, 200, {
          requests: (result.json.requests ?? []).map((row) => ({
            requestId: String(row.request_id ?? ""),
            jobId: row.job_id ?? null,
            state: String(row.state ?? ""),
            requestedAtUtc: row.requested_at_utc ?? null,
            scope: { farm: row.scope?.farm ?? null, plot: row.scope?.plot ?? null }
          }))
        });
      }

      if (route.handler === "capture") {
        const result = await upstream(upstreamOrigin,
          `/api/v1/captures/${encodeURIComponent(decodeURIComponent(match[1]))}`, { token });
        if (result.status === 401) { dropSession(id); return send(res, 401, { detail: "revoked" }); }
        if (result.status !== 200 || !result.json) {
          return send(res, result.status === 200 ? 503 : result.status,
            { detail: result.json?.detail ?? "the farm could not answer" });
        }
        return send(res, 200, {
          captureId: String(result.json.capture_id ?? result.json.capture?.capture_id ?? ""),
          state: String(result.json.state ?? result.json.capture?.state ?? ""),
          receiptSha256: result.json.receipt_sha256 ?? result.json.receipt?.sha256 ?? null,
          acceptedAtUtc: result.json.accepted_at_utc ?? null
        });
      }

      if (route.handler === "upload") {
        const body = await readBody(req, route.maxBody);
        const result = await upstream(upstreamOrigin, "/api/v1/captures", {
          method: "POST", token, body,
          contentType: req.headers["content-type"] ?? "application/octet-stream"
        });
        if (result.status === 401) { dropSession(id); return send(res, 401, { detail: "revoked" }); }
        if (result.status !== 200 && result.status !== 201) {
          return send(res, result.status, { detail: result.json?.detail ?? "the upload was refused" });
        }
        return send(res, result.status, {
          captureId: String(result.json?.capture_id ?? result.json?.capture?.capture_id ?? ""),
          state: String(result.json?.state ?? "RECEIVED"),
          receiptSha256: result.json?.receipt_sha256 ?? null,
          acceptedAtUtc: result.json?.accepted_at_utc ?? null
        });
      }

      if (route.handler === "inference") {
        const result = await upstream(upstreamOrigin,
          `/api/v1/captures/${encodeURIComponent(decodeURIComponent(match[1]))}/inference`,
          { method: "POST", token });
        if (result.status === 401) { dropSession(id); return send(res, 401, { detail: "revoked" }); }
        if (result.status !== 200) {
          return send(res, result.status, { detail: result.json?.detail ?? "inference refused" });
        }
        return send(res, 200, {
          available: Boolean(result.json?.available ?? result.json?.inference_available),
          status: String(result.json?.status ?? ""),
          reason: result.json?.reason ?? null,
          modelVersion: result.json?.model_version ?? null
        });
      }

      if (route.handler === "alerts" || route.handler === "alertSummary") {
        const path = route.handler === "alerts" ? "/api/v1/alerts" : "/api/v1/alerts/summary";
        const result = await upstream(upstreamOrigin, `${path}${query.text}`, { token });
        if (result.status === 401) { dropSession(id); return send(res, 401, { detail: "revoked" }); }
        if (result.status !== 200 || !result.json) {
          return send(res, result.status === 200 ? 503 : result.status,
            { detail: result.json?.detail ?? "the farm could not answer" });
        }
        if (route.handler === "alertSummary") {
          return send(res, 200, { counts: result.json.counts ?? {}, ready: true });
        }
        return send(res, 200, {
          alerts: (result.json.alerts ?? []).map((row) => ({
            alertId: String(row.alert_id ?? row.id ?? ""),
            state: String(row.state ?? ""),
            severity: String(row.severity ?? ""),
            summary: String(row.summary ?? row.fact_kind ?? row.title ?? ""),
            scope: { farm: row.farm_id ?? row.scope?.farm ?? null,
                     plot: row.plot_id ?? row.scope?.plot ?? null },
            raisedAtUtc: row.raised_at_utc ?? row.created_at_utc ?? null,
            version: Number(row.version ?? 0)
          }))
        });
      }

      if (route.handler === "alertAction") {
        const body = await readBody(req, 8 * 1024);
        const alertId = encodeURIComponent(decodeURIComponent(match[1]));
        const result = await upstream(upstreamOrigin,
          `/api/v1/alerts/${alertId}/${route.action}`,
          { method: "POST", token, body: body.length ? body : undefined,
            contentType: body.length ? "application/json" : undefined });
        if (result.status === 401) { dropSession(id); return send(res, 401, { detail: "revoked" }); }
        if (result.status !== 200) {
          return send(res, result.status,
            { detail: result.json?.detail ?? "the action was refused" });
        }
        const row = result.json?.alert ?? result.json ?? {};
        return send(res, 200, {
          alertId: String(row.alert_id ?? row.id ?? ""),
          state: String(row.state ?? ""),
          severity: String(row.severity ?? ""),
          summary: String(row.summary ?? row.fact_kind ?? row.title ?? ""),
          scope: { farm: row.farm_id ?? null, plot: row.plot_id ?? null },
          raisedAtUtc: row.raised_at_utc ?? row.created_at_utc ?? null,
          version: Number(row.version ?? 0)
        });
      }

      if (route.handler === "journey") {
        const body = await readBody(req, route.maxBody);
        const result = await upstream(upstreamOrigin, "/api/v1/workflow/evaluate",
          { method: "POST", token, body, contentType: "application/json" });
        if (result.status === 401) { dropSession(id); return send(res, 401, { detail: "revoked" }); }
        if (result.status === 200) return send(res, 200, journeyAnswer(result.json ?? {}));
        if (result.status === 422 || result.status === 409 || result.status === 403) {
          return send(res, result.status, journeyAnswer(result.json ?? {}));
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
      upstreamOrigin
    })
  };
}
