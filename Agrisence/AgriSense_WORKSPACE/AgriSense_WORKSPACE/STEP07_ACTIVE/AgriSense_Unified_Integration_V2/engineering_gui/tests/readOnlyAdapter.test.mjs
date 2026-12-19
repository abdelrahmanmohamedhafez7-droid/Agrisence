import test from "node:test";
import assert from "node:assert/strict";

import {
  READ_ONLY_ENDPOINTS,
  READ_ONLY_ENDPOINT_COUNT,
  RESPONSE_CONTRACTS,
  buildRequestUrl,
  validateIdentifier,
  validateOrigin,
  validateIsolationRecord,
  validateResponse,
  projectResponse,
  hasEndpoint,
  endpointKeys,
  hasResponseContract,
  resolveEndpoint,
  ReadOnlyBackendAdapter,
  createReadOnlyAdapter
} from "../src/api/readOnlyAdapter.js";
import { SourceError } from "../src/api/errors.js";

const ORIGIN = "http://127.0.0.1:8765";
const ISOLATION = Object.freeze({ verified: true, isolatedStore: true, note: "private test store" });

function eligible(overrides = {}) {
  return new ReadOnlyBackendAdapter({
    origin: ORIGIN,
    allowBackendAccess: true,
    isolation: ISOLATION,
    fetchImpl: async () => ({ ok: true, status: 200, json: async () => ({ status: "ok", version: "1.4", bufferLength: 7 }) }),
    ...overrides
  });
}

test("the adapter exposes eighteen symbolic GET templates", () => {
  assert.equal(READ_ONLY_ENDPOINT_COUNT, 18);
  assert.equal(Object.keys(READ_ONLY_ENDPOINTS).length, 18);
  for (const endpoint of Object.values(READ_ONLY_ENDPOINTS)) {
    assert.equal(endpoint.path.startsWith("/api/v1/"), true);
    assert.equal(endpoint.path.includes("{"), endpoint.path.includes("{operation_id}") || endpoint.path.includes("{override_id}"));
  }
  assert.equal(resolveEndpoint("health").path, "/api/v1/health");
  assert.throws(() => resolveEndpoint("../../admin"), /not on the allowlist/);
  for (const inherited of ["constructor", "toString", "hasOwnProperty", "__proto__"]) {
    assert.equal(hasEndpoint(inherited), false, `${inherited} must not resolve`);
    assert.throws(() => resolveEndpoint(inherited), /not on the allowlist/);
  }
  assert.deepEqual(endpointKeys().length, 18);
});

test("symbolic identifiers are encoded, never interpolated raw", () => {
  const url = buildRequestUrl("vent-operation", { operation_id: "op-7.2_x" }, ORIGIN);
  assert.equal(url, `${ORIGIN}/api/v1/vent-simulation/operations/op-7.2_x`);
  const encoded = buildRequestUrl("irrigation-state", { day: "2026-12-12" }, ORIGIN);
  assert.equal(encoded, `${ORIGIN}/api/v1/irrigation/state?day=2026-12-12`);
});

test("traversal and URL-substitution identifiers are refused", () => {
  for (const value of ["../etc/passwd", "..", "a/../../b", "http://evil.example", "//evil.example", "op?x=1", "op#frag", "op\\x", "op%2e%2e", "op\u0000"]) {
    assert.throws(() => validateIdentifier("operation_id", value), /identifier/, `accepted ${JSON.stringify(value)}`);
  }
  assert.throws(() => buildRequestUrl("vent-operation", { operation_id: "../etc" }, ORIGIN), SourceError);
});

test("only loopback origins without credentials are accepted", () => {
  assert.equal(validateOrigin("http://127.0.0.1:8080"), "http://127.0.0.1:8080");
  assert.equal(validateOrigin("http://localhost:8080"), "http://localhost:8080");
  assert.throws(() => validateOrigin("http://192.168.1.10:8080"), /not a loopback/);
  assert.throws(() => validateOrigin("https://api.example.com"), /not a loopback/);
  assert.throws(() => validateOrigin("http://user:pw@127.0.0.1:8080"), /credentials/);
  assert.throws(() => validateOrigin("http://127.0.0.1:8080/api"), /base path/);
  assert.throws(() => validateOrigin("file:///etc/passwd"), /http or https/);
});

test("query parameters are restricted to the endpoint allowlist", () => {
  const url = buildRequestUrl("irrigation-state", { day: "2026-12-12" }, ORIGIN);
  assert.equal(url, `${ORIGIN}/api/v1/irrigation/state?day=2026-12-12`);
  assert.throws(() => buildRequestUrl("irrigation-state", { day: "2026-12-12", token: "leak" }, ORIGIN), /not accepted/);
  assert.throws(() => buildRequestUrl("health", { day: "2026-12-12" }, ORIGIN), /not accepted/);
});

test("only six endpoints have a pinned response contract", () => {
  assert.deepEqual(Object.keys(RESPONSE_CONTRACTS).sort(), [
    "components", "health", "iot-status", "irrigation-state", "profiles-crops", "vent-state"
  ]);
  assert.equal(hasResponseContract("health"), true);
  assert.equal(hasResponseContract("config"), false);
  assert.equal(hasResponseContract("constructor"), false);
});

test("unpinned endpoints are proposed but non-executable", async () => {
  const adapter = eligible();
  await assert.rejects(
    () => adapter.request("config"),
    (error) => error.code === "UNPINNED_CONTRACT"
  );
});

test("explicit projections keep only the named fields and validate first", () => {
  const projected = projectResponse("health", {
    status: "ok", version: "1.4", bufferLength: 7, db_path: "/var/lib/x.sqlite", token: "abc"
  });
  assert.deepEqual(projected, { status: "ok", version: "1.4", bufferLength: 7 });
  assert.equal(validateResponse("health", { status: "ok", version: "1.4", bufferLength: 7 }), null);
  assert.equal(validateResponse("health", { status: "ok", version: "1.4", bufferLength: "seven" }), "field bufferLength: expected number");
  assert.equal(validateResponse("health", { status: "ok", version: "1.4" }), "missing required field bufferLength");
  assert.throws(() => projectResponse("config", { status: "ok" }), /no pinned response projection/);
});

test("invalid isolation records never enable a request", () => {
  for (const record of [null, undefined, "true", 1, {}, { verified: true }, { isolatedStore: true },
    { verified: "true", isolatedStore: "true" }, { verified: true, isolatedStore: 1 }]) {
    const adapter = new ReadOnlyBackendAdapter({ origin: ORIGIN, allowBackendAccess: true, isolation: record });
    assert.equal(adapter.isolationVerified, false, `record ${JSON.stringify(record)} must not verify`);
    assert.equal(adapter.enabled, false);
  }
  assert.equal(validateIsolationRecord(ISOLATION), null);
  assert.equal(validateIsolationRecord({ verified: true, isolatedStore: "yes" }), "isolation.isolatedStore must be the boolean true");
});

test("backend access requires both authorization and isolation (truth table)", () => {
  const cases = [
    [false, false, false],
    [true, false, false],
    [false, true, false],
    [true, true, true]
  ];
  for (const [permission, isolation, expected] of cases) {
    const adapter = new ReadOnlyBackendAdapter({
      origin: ORIGIN,
      allowBackendAccess: permission,
      isolation: isolation ? ISOLATION : null
    });
    assert.equal(adapter.enabled, expected, `permission=${permission} isolation=${isolation}`);
  }
  // A loopback origin alone is never enough.
  assert.equal(new ReadOnlyBackendAdapter({ origin: ORIGIN }).enabled, false);
});

test("the adapter performs a GET with redirects and credentials refused", async () => {
  const seen = [];
  const fetchImpl = async (url, options) => {
    seen.push({ url, options });
    return { ok: true, status: 200, json: async () => ({ status: "ok", version: "1.4", bufferLength: 7 }) };
  };
  const adapter = eligible({ fetchImpl });
  const result = await adapter.request("health", {}, { generation: 3, profile: "READ_ONLY_BACKEND" });
  assert.equal(result.data.status, "ok");
  assert.equal(result.projected, true);
  assert.equal(seen[0].options.method, "GET");
  assert.equal(seen[0].options.redirect, "error");
  assert.equal(seen[0].options.credentials, "omit");
  assert.equal(seen[0].options.referrerPolicy, "no-referrer");
  assert.equal(result.profile, "READ_ONLY_BACKEND");
  assert.equal(result.generation, 3);
});

test("HTTP failures surface as typed errors with no fallback", async () => {
  const adapter = eligible({ fetchImpl: async () => ({ ok: false, status: 503, json: async () => ({}) }) });
  await assert.rejects(() => adapter.request("health"), (error) => error.code === "HTTP_STATUS" && error.details.status === 503);
});

test("network failures and aborts are distinguishable", async () => {
  const failing = eligible({ fetchImpl: async () => { throw new Error("ECONNREFUSED"); } });
  await assert.rejects(() => failing.request("health"), (error) => error.code === "NETWORK");
  const controller = new AbortController();
  controller.abort();
  await assert.rejects(() => failing.request("health", {}, { signal: controller.signal }), (error) => error.code === "ABORTED");
});

test("invalid JSON, wrong payload types and missing fields are rejected", async () => {
  const cases = [
    ["invalid JSON", async () => { throw new SyntaxError("bad"); }, "invalid JSON"],
    ["top-level array", async () => [1, 2], "top-level JSON object"],
    ["top-level string", async () => "ok", "top-level JSON object"],
    ["missing field", async () => ({ status: "ok", version: "1" }), "missing required field"],
    ["wrong type", async () => ({ status: "ok", version: "1", bufferLength: "7" }), "expected number"],
    ["null field", async () => ({ status: "ok", version: null, bufferLength: 7 }), "expected string"],
    ["unknown-only payload", async () => ({ unexpected: "not a health response" }), "missing required field"]
  ];
  for (const [label, payload, expected] of cases) {
    const adapter = eligible({ fetchImpl: async () => ({ ok: true, status: 200, json: payload }) });
    await assert.rejects(() => adapter.request("health"), (error) => error.code === "INVALID_RESPONSE" && error.message.includes(expected), label);
  }
  // A rejected payload must never be reported as healthy.
  const adapter = eligible({ fetchImpl: async () => ({ ok: true, status: 200, json: async () => ({ unexpected: true }) }) });
  await assert.rejects(() => adapter.request("health"), (error) => error.code === "INVALID_RESPONSE");
});

test("nested water accounting is validated field by field", () => {
  const good = { day: "2026-12-12", state: "acknowledged", water: { reservedMl: 1200, deliveredMl: null, uncertainMl: null } };
  assert.equal(validateResponse("irrigation-state", good), null);
  assert.equal(validateResponse("irrigation-state", { ...good, water: { reservedMl: 1200, deliveredMl: "none" } }),
    "field water: field deliveredMl: expected number|null");
  assert.equal(validateResponse("irrigation-state", { ...good, water: null }), "field water: expected object");
  const projected = projectResponse("irrigation-state", { ...good, extra: "dropped" });
  assert.deepEqual(projected, good);
});

test("response body consumption honours cancellation and the timeout", async () => {
  // The body never settles; cancellation must come from the adapter's signal
  // handling rather than from the body itself.
  const hanging = () => new Promise(() => {});
  const adapter = eligible({ fetchImpl: async () => ({ ok: true, status: 200, json: hanging }) });
  const controller = new AbortController();
  const pending = adapter.request("health", {}, { signal: controller.signal });
  controller.abort();
  await assert.rejects(() => pending, (error) => error.code === "ABORTED");
  const timeoutAdapter = eligible({ timeoutMs: 20, fetchImpl: async () => ({ ok: true, status: 200, json: hanging }) });
  await assert.rejects(() => timeoutAdapter.request("health"), (error) => error.code === "ABORTED");
});

test("createReadOnlyAdapter forwards the authorization and isolation options", () => {
  const adapter = createReadOnlyAdapter({ origin: ORIGIN, allowBackendAccess: true, isolation: ISOLATION });
  assert.equal(adapter.enabled, true);
  const disabled = createReadOnlyAdapter({ origin: ORIGIN });
  assert.equal(disabled.enabled, false);
});
