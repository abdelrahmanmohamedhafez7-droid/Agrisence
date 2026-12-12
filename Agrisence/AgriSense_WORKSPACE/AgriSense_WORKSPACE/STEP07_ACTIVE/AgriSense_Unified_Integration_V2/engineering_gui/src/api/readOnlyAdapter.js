/**
 * READ_ONLY_BACKEND adapter — allowlist-driven, symbolic identifiers only.
 *
 * Design constraints (see READ_ONLY_ADAPTER_ALLOWLIST.json v3 and
 * P3_02_ARCHITECTURE_DECISIONS.md AD-05):
 *   - the caller names a symbolic endpoint key, never a URL;
 *   - the adapter owns the path template and the allowed query keys;
 *   - identifiers are validated against a per-endpoint pattern and encoded;
 *   - redirects, credentials and non-loopback origins are refused;
 *   - no fallback: every failure surfaces as a typed SourceError.
 *
 * The adapter is inert unless an operator configures a private loopback origin
 * AND authorizes backend access AND an independently established isolation
 * proof is supplied. It is never enabled by default and is never reachable from
 * the MOCK profile.
 *
 * Response handling is contract-driven: an endpoint is executable only when
 * its response shape is pinned in RESPONSE_CONTRACTS. Unknown endpoints,
 * unpinned endpoints, malformed payloads and payloads that do not satisfy the
 * pinned shape are rejected. Nothing is projected from a payload whose shape
 * has not been established, and no generic key-name filter is used as a
 * substitute for validation.
 */
import { SourceError, ERROR_CODES } from "./errors.js";

const IDENTIFIER_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$/;
const LOOPBACK_HOSTS = new Set(["127.0.0.1", "127.0.0.2", "::1", "localhost"]);

/** Identifiers that look like traversal or URL syntax are refused outright. */
export function validateIdentifier(name, value) {
  if (typeof value !== "string" || value.length === 0) {
    throw new SourceError(`missing identifier for ${name}`, ERROR_CODES.INVALID_IDENTIFIER);
  }
  if (value.length > 64) throw new SourceError(`identifier for ${name} is too long`, ERROR_CODES.INVALID_IDENTIFIER);
  if (value === "." || value === ".." || value.includes("..")) {
    throw new SourceError(`identifier for ${name} contains a traversal segment`, ERROR_CODES.INVALID_IDENTIFIER);
  }
  if (/[\\/]/.test(value) || value.includes("?") || value.includes("#") || value.includes("@")) {
    throw new SourceError(`identifier for ${name} contains path or URL syntax`, ERROR_CODES.INVALID_IDENTIFIER);
  }
  if (/%2f|%2e|%5c|%00/i.test(value)) {
    throw new SourceError(`identifier for ${name} contains an encoded separator or null byte`, ERROR_CODES.INVALID_IDENTIFIER);
  }
  if (!IDENTIFIER_PATTERN.test(value)) {
    throw new SourceError(`identifier for ${name} contains characters outside the allowed set`, ERROR_CODES.INVALID_IDENTIFIER);
  }
  return value;
}

/** The eighteen proposed GET templates, keyed symbolically. */
export const READ_ONLY_ENDPOINTS = Object.freeze({
  "health": Object.freeze({ path: "/api/v1/health", params: {}, description: "Process liveness and buffer length." }),
  "iot-status": Object.freeze({ path: "/api/v1/iot/status", params: {}, description: "Adapter presence; no connection attempt." }),
  "iot-contracts": Object.freeze({ path: "/api/v1/iot/contracts", params: {}, description: "Static contract example payload." }),
  "config": Object.freeze({ path: "/api/v1/config", params: {}, description: "Feature contract and documentation notes." }),
  "providers": Object.freeze({ path: "/api/v1/providers", params: {}, description: "Registered provider listing." }),
  "models-registry": Object.freeze({ path: "/api/v1/models/registry", params: {}, description: "Model adapter families; no crop pipeline construction." }),
  "sensors-registry": Object.freeze({ path: "/api/v1/sensors/registry", params: {}, description: "Validated sensor registry." }),
  "sensors-mapping": Object.freeze({ path: "/api/v1/sensors/mapping", params: {}, description: "Feature mapping." }),
  "workflow-plan": Object.freeze({ path: "/api/v1/workflow/plan", params: {}, description: "Workflow graph definition." }),
  "workflow-dependencies": Object.freeze({ path: "/api/v1/workflow/dependencies", params: {}, description: "Dependency preview; no execution." }),
  "components": Object.freeze({ path: "/api/v1/components", params: {}, description: "Component and rule versions." }),
  "integration-status": Object.freeze({ path: "/api/v1/integration/status", params: {}, description: "Identity and rule authority reporting." }),
  "profiles-crops": Object.freeze({ path: "/api/v1/profiles/crops", params: {}, description: "Crop-profile catalogue." }),
  "irrigation-state": Object.freeze({
    path: "/api/v1/irrigation/state",
    params: { day: { pattern: "^\\d{4}-\\d{2}-\\d{2}$", description: "ISO calendar day (YYYY-MM-DD)." } },
    query: ["day"],
    description: "Irrigation state; a newer requested day returns a derived, non-persisted view."
  }),
  "vent-state": Object.freeze({ path: "/api/v1/vent-simulation/state", params: {}, description: "Vent safety snapshot and projection." }),
  "vent-operation": Object.freeze({
    path: "/api/v1/vent-simulation/operations/{operation_id}",
    params: { operation_id: { pattern: "^[A-Za-z0-9._-]{1,64}$", description: "Operation identifier." } },
    description: "Read-only projection of one vent operation."
  }),
  "vent-overrides": Object.freeze({ path: "/api/v1/vent-simulation/overrides", params: {}, description: "Override listing." }),
  "vent-override": Object.freeze({
    path: "/api/v1/vent-simulation/overrides/{override_id}",
    params: { override_id: { pattern: "^[A-Za-z0-9._-]{1,64}$", description: "Override identifier." } },
    description: "One override record; the handler never mutates storage."
  })
});

export const READ_ONLY_ENDPOINT_COUNT = Object.freeze(Object.keys(READ_ONLY_ENDPOINTS).length);

/**
 * Pinned response shapes. A field is either an explicit type string
 * ("string", "number", "boolean", "object", "array", optionally suffixed
 * with "|null") or an inline object shape. The shell consumes exactly these
 * fields; anything else in a payload is dropped by projection, never trusted.
 */
const TYPE_CHECKS = Object.freeze({
  string: (value) => typeof value === "string",
  number: (value) => typeof value === "number" && Number.isFinite(value),
  boolean: (value) => typeof value === "boolean",
  object: (value) => value !== null && typeof value === "object" && !Array.isArray(value),
  array: (value) => Array.isArray(value),
  null: (value) => value === null
});

const WATER_SHAPE = Object.freeze({
  type: "object",
  fields: Object.freeze({
    reservedMl: "number|null",
    deliveredMl: "number|null",
    uncertainMl: "number|null"
  })
});

export const RESPONSE_CONTRACTS = Object.freeze({
  health: Object.freeze({
    fields: Object.freeze({ status: "string", version: "string", bufferLength: "number" })
  }),
  "iot-status": Object.freeze({
    fields: Object.freeze({ connected: "boolean", adapters: "array" })
  }),
  "irrigation-state": Object.freeze({
    fields: Object.freeze({ day: "string", state: "string", water: WATER_SHAPE })
  }),
  "vent-state": Object.freeze({
    fields: Object.freeze({ state: "string", windows: "array" })
  }),
  components: Object.freeze({
    fields: Object.freeze({ components: "array", ruleVersions: "object" })
  }),
  "profiles-crops": Object.freeze({
    fields: Object.freeze({ profiles: "array", count: "number" })
  })
});

/** Endpoints without a pinned contract stay proposed and non-executable. */
export function hasResponseContract(key) {
  return typeof key === "string" && Object.prototype.hasOwnProperty.call(RESPONSE_CONTRACTS, key);
}

export function contractKeys() {
  return Object.freeze(Object.keys(RESPONSE_CONTRACTS));
}

function matchesType(value, type) {
  const nullable = type.endsWith("|null");
  const base = nullable ? type.slice(0, -"|null".length) : type;
  if (nullable && value === null) return true;
  const check = TYPE_CHECKS[base];
  return check ? check(value) : false;
}

function fieldProblem(value, spec) {
  if (typeof spec === "string") {
    return matchesType(value, spec) ? null : `expected ${spec}`;
  }
  if (spec && typeof spec === "object" && typeof spec.type === "string") {
    if (!matchesType(value, spec.type)) return `expected ${spec.type}`;
    if (spec.type === "object" && spec.fields) return objectProblem(value, spec.fields);
    if (spec.type === "array" && spec.items) {
      for (const item of value) {
        const problem = fieldProblem(item, spec.items);
        if (problem) return `array item: ${problem}`;
      }
    }
    return null;
  }
  return null;
}

function objectProblem(payload, fields) {
  for (const [name, spec] of Object.entries(fields)) {
    if (!Object.prototype.hasOwnProperty.call(payload, name)) return `missing required field ${name}`;
    const problem = fieldProblem(payload[name], spec);
    if (problem) return `field ${name}: ${problem}`;
  }
  return null;
}

/** Returns a human-readable problem, or null when the payload satisfies the contract. */
export function validateResponse(key, payload) {
  const contract = hasResponseContract(key) ? RESPONSE_CONTRACTS[key] : null;
  if (!contract) return `no pinned response contract for ${String(key)}; the endpoint remains proposed and non-executable`;
  if (payload === null || typeof payload !== "object" || Array.isArray(payload)) {
    return "expected a top-level JSON object";
  }
  return objectProblem(payload, contract.fields);
}

function define(target, name, value) {
  Object.defineProperty(target, name, { value, enumerable: true, writable: true, configurable: true });
}

function projectValue(value, spec) {
  if (typeof spec === "string") return value;
  if (spec && typeof spec === "object" && spec.type === "object" && spec.fields) {
    if (value === null || typeof value !== "object" || Array.isArray(value)) return value;
    const out = {};
    for (const name of Object.keys(spec.fields)) {
      if (Object.prototype.hasOwnProperty.call(value, name)) define(out, name, projectValue(value[name], spec.fields[name]));
    }
    return out;
  }
  if (spec && typeof spec === "object" && spec.type === "array" && spec.items && Array.isArray(value)) {
    return value.map((entry) => projectValue(entry, spec.items));
  }
  return value;
}

/** Explicit field-level projection; throws when the endpoint has no contract. */
export function projectResponse(key, payload) {
  const contract = hasResponseContract(key) ? RESPONSE_CONTRACTS[key] : null;
  if (!contract) throw new SourceError(`no pinned response projection for ${String(key)}`, ERROR_CODES.UNPINNED_CONTRACT);
  if (payload === null || typeof payload !== "object" || Array.isArray(payload)) return payload;
  const out = {};
  for (const name of Object.keys(contract.fields)) {
    if (Object.prototype.hasOwnProperty.call(payload, name)) define(out, name, projectValue(payload[name], contract.fields[name]));
  }
  return out;
}

export function validateIsolationRecord(record) {
  if (record === null || typeof record !== "object" || Array.isArray(record)) {
    return "isolation record must be an object with verified:true and isolatedStore:true";
  }
  if (record.verified !== true) return "isolation.verified must be the boolean true";
  if (record.isolatedStore !== true) return "isolation.isolatedStore must be the boolean true";
  return null;
}

export function hasEndpoint(key) {
  return typeof key === "string" && Object.prototype.hasOwnProperty.call(READ_ONLY_ENDPOINTS, key);
}

export function endpointKeys() {
  return Object.freeze(Object.keys(READ_ONLY_ENDPOINTS));
}

export function resolveEndpoint(key) {
  if (!hasEndpoint(key)) {
    throw new SourceError(`endpoint not on the allowlist: ${String(key)}`, ERROR_CODES.UNKNOWN_ENDPOINT);
  }
  const endpoint = READ_ONLY_ENDPOINTS[key];
  if (endpoint.path.includes("{param}")) {
    for (const [name, rule] of Object.entries(endpoint.params)) {
      if (!rule.pattern) throw new SourceError(`endpoint ${key} lacks an identifier rule`, ERROR_CODES.UNKNOWN_ENDPOINT);
    }
  }
  return endpoint;
}

export function buildRequestUrl(key, params = {}, origin) {
  const endpoint = resolveEndpoint(key);
  let pathname = endpoint.path;
  for (const [name, rule] of Object.entries(endpoint.params)) {
    const raw = params[name];
    if (raw === undefined || raw === null || raw === "") {
      throw new SourceError(`missing identifier ${name} for ${key}`, ERROR_CODES.INVALID_IDENTIFIER);
    }
    validateIdentifier(name, raw);
    if (!new RegExp(rule.pattern).test(raw)) {
      throw new SourceError(`identifier ${name} for ${key} does not match ${rule.pattern}`, ERROR_CODES.INVALID_IDENTIFIER);
    }
    pathname = pathname.replace(`{${name}}`, encodeURIComponent(raw));
  }
  const allowedParams = new Set([
    ...Object.keys(endpoint.params ?? {}),
    ...(endpoint.query ?? [])
  ]);
  for (const name of Object.keys(params)) {
    if (!allowedParams.has(name)) {
      throw new SourceError(`parameter ${name} is not accepted by ${key}`, ERROR_CODES.INVALID_IDENTIFIER);
    }
  }
  const base = validateOrigin(origin);
  const search = new URLSearchParams();
  for (const name of endpoint.query ?? []) {
    if (params[name] === undefined || params[name] === null) continue;
    validateIdentifier(name, params[name]);
    search.set(name, params[name]);
  }
  const suffix = search.toString() ? `?${search.toString()}` : "";
  return `${base}${pathname}${suffix}`;
}

/** Accepts only http(s) loopback origins without credentials. */
export function validateOrigin(origin) {
  if (typeof origin !== "string" || origin.length === 0) {
    throw new SourceError("no backend origin configured", ERROR_CODES.NON_LOOPBACK_ORIGIN);
  }
  let url;
  try { url = new URL(origin); } catch { throw new SourceError("backend origin is not a valid URL", ERROR_CODES.NON_LOOPBACK_ORIGIN); }
  if (url.username || url.password) throw new SourceError("credentials must not be embedded in a backend origin", ERROR_CODES.NON_LOOPBACK_ORIGIN);
  if (url.protocol !== "http:" && url.protocol !== "https:") throw new SourceError("backend origin must be http or https", ERROR_CODES.NON_LOOPBACK_ORIGIN);
  if (url.search || url.hash) throw new SourceError("backend origin must not carry a query or fragment", ERROR_CODES.NON_LOOPBACK_ORIGIN);
  if (!LOOPBACK_HOSTS.has(url.hostname)) throw new SourceError(`backend origin ${url.hostname} is not a loopback address`, ERROR_CODES.NON_LOOPBACK_ORIGIN);
  if (url.pathname !== "/" && url.pathname !== "") throw new SourceError("backend origin must not carry a base path", ERROR_CODES.NON_LOOPBACK_ORIGIN);
  return url.origin;
}

export class ReadOnlyBackendAdapter {
  /**
   * @param {object} options
   * @param {string|null} options.origin loopback origin; a hostname alone proves nothing
   * @param {boolean} [options.allowBackendAccess=false] explicit operator authorization
   * @param {{verified?: boolean, isolatedStore?: boolean, note?: string}|null} [options.isolation]
   *        record of the isolation proof for the private test backend
   */
  constructor({ origin = null, fetchImpl = globalThis.fetch, timeoutMs = 5000,
    allowBackendAccess = false, isolation = null } = {}) {
    this.origin = origin;
    this.fetchImpl = fetchImpl;
    this.timeoutMs = Number.isFinite(timeoutMs) && timeoutMs > 0 ? timeoutMs : 5000;
    this.allowBackendAccess = allowBackendAccess === true;
    this.isolation = isolation ?? null;
  }

  /** Strict: only an explicit boolean true for both fields counts. */
  get isolationVerified() {
    const problem = validateIsolationRecord(this.isolation);
    return problem === null;
  }

  /** Explains why an otherwise configured adapter is still disabled. */
  get isolationProblem() {
    return validateIsolationRecord(this.isolation);
  }

  get enabled() {
    if (!this.origin) return false;
    if (!this.allowBackendAccess) return false;
    if (!this.isolationVerified) return false;
    try { validateOrigin(this.origin); return true; } catch { return false; }
  }

  async request(key, params = {}, { signal, generation = null, profile = "READ_ONLY_BACKEND" } = {}) {
    if (!this.enabled) throw new SourceError("read-only backend is not configured", ERROR_CODES.PROFILE_UNAVAILABLE);
    if (!hasResponseContract(key)) {
      throw new SourceError(
        `endpoint ${String(key)} has no pinned response contract and remains proposed`,
        ERROR_CODES.UNPINNED_CONTRACT
      );
    }
    const url = buildRequestUrl(key, params, this.origin);
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeoutMs);
    const onAbort = () => controller.abort();
    if (signal) {
      if (signal.aborted) { clearTimeout(timer); throw new SourceError("request cancelled", ERROR_CODES.ABORTED); }
      signal.addEventListener("abort", onAbort, { once: true });
    }
    let response;
    try {
      response = await this.fetchImpl(url, {
        method: "GET",
        redirect: "error",
        credentials: "omit",
        referrerPolicy: "no-referrer",
        signal: controller.signal,
        headers: { accept: "application/json" }
      });
    } catch (error) {
      if (error?.name === "AbortError") {
        throw new SourceError("request cancelled or timed out", ERROR_CODES.ABORTED);
      }
      throw new SourceError(`network request failed: ${error.message}`, ERROR_CODES.NETWORK, { cause: String(error) });
    }
    try {
      if (!response.ok) throw new httpError(response.status, url);
      if (signal?.aborted) throw new SourceError("request cancelled", ERROR_CODES.ABORTED);
      let payload;
      try {
        payload = await readBody(response, controller.signal);
      } catch (error) {
        if (error?.name === "AbortError") throw new SourceError("request cancelled or timed out", ERROR_CODES.ABORTED);
        throw new SourceError("backend returned invalid JSON", ERROR_CODES.INVALID_RESPONSE);
      }
      const problem = validateResponse(key, payload);
      if (problem) {
        throw new SourceError(`backend response rejected: ${problem}`, ERROR_CODES.INVALID_RESPONSE, { key });
      }
      return Object.freeze({
        key,
        url,
        generation,
        profile,
        data: Object.freeze(projectResponse(key, payload)),
        projected: true
      });
    } finally {
      clearTimeout(timer);
      if (signal) signal.removeEventListener("abort", onAbort);
    }
  }
}

/**
 * Reads the body while the timeout/cancellation signal is still armed, so an
 * abort or a timeout during consumption is reported as an abort rather than as
 * a silent partial success.
 */
async function readBody(response, signal) {
  const body = Promise.resolve().then(() => response.json());
  if (!signal) return body;
  if (signal.aborted) {
    const error = new Error("The operation was aborted.");
    error.name = "AbortError";
    throw error;
  }
  return new Promise((resolve, reject) => {
    const onAbort = () => {
      const error = new Error("The operation was aborted.");
      error.name = "AbortError";
      reject(error);
    };
    signal.addEventListener("abort", onAbort, { once: true });
    body.then(
      (value) => { signal.removeEventListener("abort", onAbort); resolve(value); },
      (error) => { signal.removeEventListener("abort", onAbort); reject(error); }
    );
  });
}

function httpError(status, url) {
  return new SourceError(`backend returned HTTP ${status}`, ERROR_CODES.HTTP_STATUS, { status, url });
}

export function createReadOnlyAdapter(config = {}) {
  return new ReadOnlyBackendAdapter({
    origin: config?.origin ?? null,
    timeoutMs: config?.timeoutMs ?? 5000,
    allowBackendAccess: config?.allowBackendAccess === true,
    isolation: config?.isolation ?? null
  });
}
