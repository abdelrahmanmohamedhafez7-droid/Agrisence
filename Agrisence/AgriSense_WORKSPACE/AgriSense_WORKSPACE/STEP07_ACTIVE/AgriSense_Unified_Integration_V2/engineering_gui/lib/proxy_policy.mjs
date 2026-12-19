/**
 * GC-M4-B05-S01-R1 (R1.1): the studio proxy's egress policy.
 *
 * The studio shell is a *privileged* process: it holds the operator's verified session
 * token and, on adapter routes, the trusted-adapter secret. Anything that turns a browser
 * request into an authenticated backend request is therefore an authority path, and an
 * authority path needs an allowlist rather than a URL parser that trusts its input.
 *
 * This module exists as its own file, with no imports at all, so the policy can be tested
 * as a pure function and so `serve.mjs` cannot accidentally route around it. The rules are:
 *
 * 1. **Allowlist, not blacklist.** A request is forwarded only when its canonical
 *    `METHOD /path` matches a declared route *and* every query parameter is declared for
 *    that route. Everything else is refused with no upstream connection attempt.
 * 2. **Canonicalise before deciding.** Percent-encoding is decoded exactly once, segments
 *    are rejected if they are not plain identifiers, and `.`/`..`/empty/duplicate-slash
 *    segments are refused. A path that only *becomes* a different route after decoding
 *    (e.g. `%2F..%2F`) never reaches the upstream at all.
 * 3. **Loopback upstream only.** `AGRISENSE_API_ORIGIN` must be a plain `http://` loopback
 *    origin with an explicit port. A remote origin is refused, not rewritten.
 * 4. **Same-origin browser requests only.** A cross-origin `Origin` (or a `cross-site`
 *    fetch metadata) is refused before anything else happens, so another page cannot use
 *    the operator's browser to spend the operator's authority.
 * 5. **Credentials are attached by route class, never by request.** Only the routes G01
 *    classifies TRUSTED_INTERNAL_ENFORCED receive the adapter secret, and only when the
 *    secret is configured.
 */

export const LOOPBACK_HOSTNAMES = Object.freeze(["127.0.0.1", "localhost", "::1", "[::1]"]);

/** Longest URL the studio will even look at. Longer is a refusal, not a truncation. */
export const MAX_RAW_URL = 2048;

/** A route segment: no slash, no dot-only values, bounded length. */
const SEGMENT = "[A-Za-z0-9._~:@+-]{1,64}";
const QUERY_VALUE = /^[A-Za-z0-9 ._:@+~-]{0,96}$/;

/**
 * The declared egress policy. `path` is a template; `{name}` is one path segment matched by
 * `SEGMENT`. `query` lists the query parameters the route may carry (absent = none).
 * `adapter: true` means G01 classifies the route TRUSTED_INTERNAL_ENFORCED and the proxy
 * attaches the trusted-adapter secret when one is configured.
 *
 * A route that is not in this table is not reachable through the studio. That is the point:
 * the studio is a shell for the operator's own scope, not a general-purpose backend tunnel.
 */
export const ROUTE_POLICY = Object.freeze([
  // -- liveness and identity ------------------------------------------------
  { methods: ["GET"], path: "/api/v1/health", query: [] },
  { methods: ["GET"], path: "/api/v1/g01/me", query: [] },
  { methods: ["GET"], path: "/api/v1/g01/audit", query: [] },
  // -- inventories the shell renders ---------------------------------------
  { methods: ["GET"], path: "/api/v1/config", query: [] },
  { methods: ["GET"], path: "/api/v1/components", query: [] },
  { methods: ["GET"], path: "/api/v1/integration/status", query: [] },
  { methods: ["GET"], path: "/api/v1/models/registry", query: [] },
  { methods: ["GET"], path: "/api/v1/models/crops", query: [] },
  { methods: ["GET"], path: "/api/v1/profiles/crops", query: [] },
  { methods: ["GET"], path: "/api/v1/sensors/registry", query: [] },
  { methods: ["GET"], path: "/api/v1/sensors/mapping", query: [] },
  { methods: ["GET"], path: "/api/v1/iot/status", query: [] },
  { methods: ["GET"], path: "/api/v1/iot/contracts", query: [] },
  { methods: ["GET"], path: "/api/v1/providers", query: [] },
  // -- workflow ------------------------------------------------------------
  { methods: ["GET"], path: "/api/v1/workflow/plan", query: [] },
  { methods: ["GET"], path: "/api/v1/workflow/dependencies", query: [] },
  { methods: ["POST"], path: "/api/v1/workflow/evaluate", query: [] },
  { methods: ["POST"], path: "/api/v1/workflow/monitor", query: [] },
  // -- scoped operational reads -------------------------------------------
  { methods: ["GET"], path: "/api/v1/irrigation/state", query: ["crop", "farm", "plot"] },
  { methods: ["GET"], path: "/api/v1/vent-simulation/state", query: ["farm", "plot"] },
  { methods: ["GET"], path: "/api/v1/vent-simulation/overrides", query: ["farm", "plot"] },
  { methods: ["GET"], path: "/api/v1/vent-simulation/overrides/{override_id}", query: ["farm", "plot"] },
  { methods: ["GET"], path: "/api/v1/vent-simulation/operations/{operation_id}", query: ["farm", "plot"] },
  { methods: ["GET"], path: "/api/v1/pump-simulation/operations", query: ["farm", "plot"] },
  // -- model inference -----------------------------------------------------
  { methods: ["POST"], path: "/api/v1/disease/predict", query: [] },
  { methods: ["POST"], path: "/api/v1/rules/{rule_id}/evaluate", query: [] },
  // -- sensor ingestion (trusted internal adapter) -------------------------
  { methods: ["POST"], path: "/api/v1/readings", query: [], adapter: true },
  { methods: ["POST"], path: "/api/v1/readings/batch", query: [], adapter: true },
  { methods: ["DELETE"], path: "/api/v1/readings", query: ["farm", "plot"], adapter: true },
  // -- durable scheduler (G02) --------------------------------------------
  { methods: ["GET"], path: "/api/v1/g02/scheduler/status", query: [] },
  { methods: ["GET"], path: "/api/v1/g02/scheduler/schedules", query: [] },
  // The studio may *arm* a schedule; it never executes one. Execution is the durable
  // worker's own process (`python -m services.g02 --once`), which is the point of R1.2.
  { methods: ["POST"], path: "/api/v1/g02/scheduler/schedules", query: [] },
  { methods: ["POST"], path: "/api/v1/g02/scheduler/schedules/{schedule_id}/enabled", query: [] },
  // -- camera capture lifecycle (G03, R1.3) -------------------------------
  { methods: ["GET"], path: "/api/v1/captures/requests", query: ["farm", "plot"] },
  { methods: ["POST"], path: "/api/v1/captures", query: [] },
  { methods: ["GET"], path: "/api/v1/captures/{capture_id}", query: [] },
  { methods: ["POST"], path: "/api/v1/captures/{capture_id}/inference", query: [] },
  // -- alert lifecycle (G04, R1.3) ----------------------------------------
  { methods: ["GET"], path: "/api/v1/alerts", query: ["farm", "plot", "state"] },
  { methods: ["GET"], path: "/api/v1/alerts/summary", query: [] },
  { methods: ["GET"], path: "/api/v1/alerts/{alert_id}", query: [] },
  { methods: ["POST"], path: "/api/v1/alerts/sync", query: [] },
  { methods: ["POST"], path: "/api/v1/alerts/{alert_id}/acknowledge", query: [] },
  { methods: ["POST"], path: "/api/v1/alerts/{alert_id}/resolve", query: [] },
  { methods: ["GET"], path: "/api/v1/notifications", query: [] }
]);

/** A route in the studio's own namespace; never proxied. */
export const SESSION_ROUTE = "/api/v1/__gui/session";

function escapeLiteral(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function templateToRegExp(template) {
  const source = template
    .split("/")
    .map((part) => {
      if (part === "") return "";
      if (/^\{[a-z_]+\}$/.test(part)) return SEGMENT;
      return escapeLiteral(part);
    })
    .join("/");
  return new RegExp(`^${source}$`);
}

const COMPILED = ROUTE_POLICY.map((route) => Object.freeze({
  ...route,
  regex: templateToRegExp(route.path),
  query: Object.freeze([...(route.query ?? [])]),
  adapter: Boolean(route.adapter)
}));

export function refusal(status, code, detail) {
  return Object.freeze({ ok: false, status, code, detail });
}

/** True when `host` is a loopback name. `[::1]` is normalised before the check. */
export function isLoopbackHostname(host) {
  if (typeof host !== "string" || host === "") return false;
  const normalised = host.trim().toLowerCase().replace(/^\[|\]$/g, "");
  if (normalised === "::1") return true;
  return normalised === "127.0.0.1" || normalised === "localhost";
}

/**
 * Validate the configured upstream origin. Returns `{ ok, origin, port }` or a refusal.
 * Only `http://` loopback origins with an explicit port are accepted: the studio talks to
 * a process on the same machine, and there is no configuration in which it should talk to
 * anyone else.
 */
export function parseUpstreamOrigin(raw) {
  const value = String(raw ?? "").trim();
  if (value === "") {
    return refusal(503, "PROXY_UPSTREAM_UNCONFIGURED",
      "no backend is configured for this studio (AGRISENSE_API_ORIGIN is unset); no fixture is substituted");
  }
  let parsed;
  try {
    parsed = new URL(value);
  } catch {
    return refusal(503, "PROXY_UPSTREAM_INVALID",
      "AGRISENSE_API_ORIGIN is not a parsable absolute origin; refusing to forward anything");
  }
  if (parsed.protocol !== "http:") {
    return refusal(503, "PROXY_UPSTREAM_NOT_LOOPBACK",
      "AGRISENSE_API_ORIGIN must be a plain http:// origin; a scheme that can reach a remote host is refused");
  }
  if (parsed.username || parsed.password) {
    return refusal(503, "PROXY_UPSTREAM_CREDENTIALS_REFUSED",
      "AGRISENSE_API_ORIGIN must not embed credentials; the studio never forwards an origin's userinfo");
  }
  if (!isLoopbackHostname(parsed.hostname)) {
    return refusal(503, "PROXY_UPSTREAM_NOT_LOOPBACK",
      `AGRISENSE_API_ORIGIN host ${parsed.hostname} is not loopback; the studio forwards only to the local backend`);
  }
  if (parsed.port === "") {
    return refusal(503, "PROXY_UPSTREAM_PORT_REQUIRED",
      "AGRISENSE_API_ORIGIN needs an explicit port so the studio knows exactly which local process it is talking to");
  }
  if (parsed.pathname !== "/" || parsed.search !== "" || parsed.hash !== "") {
    return refusal(503, "PROXY_UPSTREAM_PATH_REFUSED",
      "AGRISENSE_API_ORIGIN must be an origin only (no path, query or fragment)");
  }
  return Object.freeze({ ok: true, origin: parsed.origin, port: parsed.port });
}

/**
 * Canonicalise a request target. Decodes each segment exactly once and refuses anything
 * that is not a plain identifier, so a decoded route can never differ from the matched one.
 */
export function canonicalise(rawUrl) {
  if (typeof rawUrl !== "string" || rawUrl === "") {
    return refusal(400, "PROXY_TARGET_MISSING", "the request has no target");
  }
  if (rawUrl.length > MAX_RAW_URL) {
    return refusal(414, "PROXY_TARGET_TOO_LONG", "the request target is longer than this proxy will consider");
  }
  // eslint-disable-next-line no-control-regex
  if (/[\u0000-\u001f\u007f]/.test(rawUrl)) {
    return refusal(400, "PROXY_TARGET_CONTROL_CHARS", "the request target contains control characters");
  }
  if (rawUrl.includes("#")) {
    return refusal(400, "PROXY_TARGET_FRAGMENT", "a fragment is not part of a request target");
  }
  if (rawUrl.includes("\\")) {
    return refusal(400, "PROXY_TARGET_BACKSLASH", "a backslash is never a path separator here");
  }
  const mark = rawUrl.indexOf("?");
  const rawPath = mark === -1 ? rawUrl : rawUrl.slice(0, mark);
  const rawQuery = mark === -1 ? "" : rawUrl.slice(mark + 1);
  if (!rawPath.startsWith("/")) {
    return refusal(400, "PROXY_TARGET_NOT_ABSOLUTE", "the request target must be an absolute path");
  }
  if (rawPath.includes("//")) {
    return refusal(400, "PROXY_TARGET_EMPTY_SEGMENT", "an empty path segment is refused rather than normalised");
  }

  const decoded = [];
  for (const segment of rawPath.split("/").slice(1)) {
    if (segment === "") {
      return refusal(400, "PROXY_TARGET_EMPTY_SEGMENT", "an empty path segment is refused rather than normalised");
    }
    let value;
    try {
      value = decodeURIComponent(segment);
    } catch {
      return refusal(400, "PROXY_TARGET_BAD_ESCAPE", "the request target has a malformed percent-escape");
    }
    if (value === "." || value === ".." || value.includes("/") || value.includes("\\")) {
      return refusal(403, "PROXY_TARGET_TRAVERSAL", "a dot-segment or encoded separator is refused, not resolved");
    }
    if (!new RegExp(`^${SEGMENT}$`).test(value)) {
      return refusal(403, "PROXY_TARGET_SEGMENT_REFUSED",
        `path segment ${JSON.stringify(value.slice(0, 32))} is outside the identifier alphabet this proxy forwards`);
    }
    decoded.push(value);
  }

  const params = [];
  if (rawQuery !== "") {
    for (const pair of rawQuery.split("&")) {
      if (pair === "") {
        return refusal(400, "PROXY_QUERY_EMPTY", "an empty query component is refused");
      }
      const equals = pair.indexOf("=");
      const rawKey = equals === -1 ? pair : pair.slice(0, equals);
      const rawValue = equals === -1 ? "" : pair.slice(equals + 1);
      let key;
      let value;
      try {
        key = decodeURIComponent(rawKey);
        value = decodeURIComponent(rawValue);
      } catch {
        return refusal(400, "PROXY_QUERY_BAD_ESCAPE", "the query string has a malformed percent-escape");
      }
      if (key === "" || !/^[a-z][a-z0-9_]{0,31}$/.test(key)) {
        return refusal(403, "PROXY_QUERY_KEY_REFUSED", "query parameter names must be plain lowercase identifiers");
      }
      if (!QUERY_VALUE.test(value)) {
        return refusal(403, "PROXY_QUERY_VALUE_REFUSED",
          `the value of query parameter ${JSON.stringify(key)} is outside the alphabet this proxy forwards`);
      }
      params.push([key, value]);
    }
    if (params.length > 8) {
      return refusal(400, "PROXY_QUERY_TOO_LONG", "this proxy accepts at most 8 query parameters");
    }
    const keys = params.map(([key]) => key);
    if (new Set(keys).size !== keys.length) {
      return refusal(400, "PROXY_QUERY_DUPLICATE", "a duplicated query parameter is refused rather than resolved by order");
    }
  }

  return Object.freeze({
    ok: true,
    path: `/${decoded.join("/")}`,
    params: Object.freeze(params),
    query: Object.freeze(Object.fromEntries(params))
  });
}

/** Find the declared route for a canonical path. Returns `undefined` when unlisted. */
export function matchRoute(method, path) {
  for (const route of COMPILED) {
    if (!route.methods.includes(method)) continue;
    if (route.regex.test(path)) return route;
  }
  return undefined;
}

/**
 * The browser-side half of the decision: a request that did not come from this studio's own
 * page on loopback is refused. `Origin` is authoritative when present; the fetch metadata is
 * a second, independent signal.
 */
export function checkSameOrigin({ originHeader, hostHeader, secFetchSite, listenerPort }) {
  if (typeof hostHeader !== "string" || hostHeader.trim() === "") {
    return refusal(421, "PROXY_HOST_HEADER_MISSING", "the request carries no Host header");
  }
  const host = hostHeader.trim();
  const hostMatch = /^([A-Za-z0-9.\-:[\]]+?)(?::(\d{1,5}))?$/.exec(host);
  if (!hostMatch) {
    return refusal(421, "PROXY_HOST_HEADER_REFUSED", "the Host header is not a plain host[:port]");
  }
  const hostName = hostMatch[1];
  const hostPort = hostMatch[2] ?? String(listenerPort ?? "");
  if (!isLoopbackHostname(hostName)) {
    return refusal(421, "PROXY_HOST_NOT_LOOPBACK",
      "this studio answers loopback requests only; a non-loopback Host is refused rather than rebased");
  }
  if (listenerPort && hostPort !== String(listenerPort)) {
    return refusal(421, "PROXY_HOST_PORT_MISMATCH",
      "the Host port is not the port this studio listens on");
  }
  if (secFetchSite && String(secFetchSite).toLowerCase() === "cross-site") {
    return refusal(403, "PROXY_CROSS_SITE", "a cross-site fetch may not spend this studio's authority");
  }
  if (originHeader) {
    let origin;
    try {
      origin = new URL(String(originHeader));
    } catch {
      return refusal(403, "PROXY_ORIGIN_INVALID", "the Origin header is not a parsable origin");
    }
    if (origin.protocol !== "http:") {
      return refusal(403, "PROXY_ORIGIN_SCHEME", "the Origin scheme does not match this studio");
    }
    if (!isLoopbackHostname(origin.hostname)) {
      return refusal(403, "PROXY_ORIGIN_NOT_LOOPBACK", "the Origin is not a loopback origin");
    }
    if (String(origin.port || "80") !== String(hostPort)) {
      return refusal(403, "PROXY_ORIGIN_PORT_MISMATCH",
        "the Origin port is not this studio's port; a different port is a different origin");
    }
  }
  return Object.freeze({ ok: true, hostName, hostPort });
}

/**
 * The whole decision, in order: same-origin, upstream, canonical form, allowlist, query.
 * A caller must treat `ok: false` as "do not connect upstream" — the returned `status` is the
 * answer the browser gets, and there is no partial state in between.
 */
export function classifyRequest({ method, rawUrl, hostHeader, originHeader, secFetchSite,
  listenerPort, upstreamOrigin }) {
  const effectiveMethod = String(method ?? "").toUpperCase();
  if (!["GET", "HEAD", "POST", "PUT", "DELETE", "OPTIONS"].includes(effectiveMethod)) {
    return refusal(405, "PROXY_METHOD_NOT_ALLOWED", "method not allowed");
  }
  const sameOrigin = checkSameOrigin({ originHeader, hostHeader, secFetchSite, listenerPort });
  if (!sameOrigin.ok) return sameOrigin;

  const upstream = parseUpstreamOrigin(upstreamOrigin);
  if (!upstream.ok) return upstream;

  const canonical = canonicalise(rawUrl);
  if (!canonical.ok) return canonical;

  const route = matchRoute(effectiveMethod, canonical.path);
  if (!route) {
    return refusal(403, "PROXY_ROUTE_NOT_ALLOWED",
      `this studio does not forward ${effectiveMethod} ${canonical.path}`);
  }
  const allowed = new Set(route.query);
  for (const [key] of canonical.params) {
    if (!allowed.has(key)) {
      return refusal(403, "PROXY_QUERY_NOT_ALLOWED",
        `this studio does not forward the query parameter ${JSON.stringify(key)} to ${route.path}`);
    }
  }
  const search = canonical.params.length
    ? `?${canonical.params.map(([key, value]) => `${key}=${encodeURIComponent(value)}`).join("&")}`
    : "";
  return Object.freeze({
    ok: true,
    method: effectiveMethod,
    routeName: route.path,
    adapter: route.adapter,
    target: `${upstream.origin}${canonical.path}${search}`,
    origin: upstream.origin,
    path: canonical.path
  });
}
