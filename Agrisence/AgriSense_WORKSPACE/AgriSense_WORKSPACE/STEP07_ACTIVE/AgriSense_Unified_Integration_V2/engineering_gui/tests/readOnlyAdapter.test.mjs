import test from "node:test";
import assert from "node:assert/strict";

import {
  READ_ONLY_ENDPOINTS,
  READ_ONLY_ENDPOINT_COUNT,
  buildRequestUrl,
  validateIdentifier,
  validateOrigin,
  sanitizeResponse,
  projectResponse,
  hasEndpoint,
  endpointKeys,
  resolveEndpoint,
  ReadOnlyBackendAdapter
} from "../src/api/readOnlyAdapter.js";
import { SourceError } from "../src/api/errors.js";

const ORIGIN = "http://127.0.0.1:8765";

test("the adapter exposes eighteen symbolic GET templates", () => {
  assert.equal(READ_ONLY_ENDPOINT_COUNT, 18);
  assert.equal(Object.keys(READ_ONLY_ENDPOINTS).length, 18);
  for (const endpoint of Object.values(READ_ONLY_ENDPOINTS)) {
    assert.equal(endpoint.path.startsWith("/api/v1/"), true);
    assert.equal(endpoint.path.includes("{"), endpoint.path.includes("{operation_id}") || endpoint.path.includes("{override_id}"));
  }
  assert.equal(resolveEndpoint("health").path, "/api/v1/health");
  assert.throws(() => resolveEndpoint("../../admin"), /not on the allowlist/);
  // Prototype-inherited names must never be mistaken for allowlisted keys.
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
  assert.throws(() => buildRequestUrl("irrigation-state", { day: "2026-12-12", token: "leak" }, ORIGIN),
    /not accepted/);
  assert.throws(() => buildRequestUrl("health", { day: "2026-12-12" }, ORIGIN), /not accepted/);
});

test("explicit projections keep only named fields", () => {
  const projected = projectResponse("health", {
    status: "ok", version: "1.4", bufferLength: 7, db_path: "/var/lib/x.sqlite", token: "abc"
  });
  assert.deepEqual(projected, { status: "ok", version: "1.4", bufferLength: 7 });
  const fallback = projectResponse("config", { status: "ok", db_path: "/var/lib/x.sqlite" });
  assert.deepEqual(fallback, { status: "ok" });
});

test("response sanitisation drops internal paths and credentials", () => {
  const cleaned = sanitizeResponse({
    status: "ok",
    db_path: "/var/lib/secret.sqlite",
    nested: { token: "abc", value: 3 },
    list: [{ file: "/etc/hosts", ok: true }]
  });
  assert.deepEqual(cleaned, { status: "ok", nested: { value: 3 }, list: [{ ok: true }] });
});

test("the adapter is inert without a configured origin", async () => {
  const adapter = new ReadOnlyBackendAdapter({ origin: null });
  assert.equal(adapter.enabled, false);
  await assert.rejects(() => adapter.request("health"), /not configured/);
});

test("a loopback origin alone does not enable backend access", async () => {
  const adapter = new ReadOnlyBackendAdapter({ origin: ORIGIN, fetchImpl: async () => ({ ok: true, status: 200, json: async () => ({}) }) });
  assert.equal(adapter.enabled, false);
  await assert.rejects(() => adapter.request("health"), /not configured/);
  const verified = new ReadOnlyBackendAdapter({
    origin: ORIGIN,
    isolation: { verified: true, isolatedStore: true, note: "private test store" },
    fetchImpl: async () => ({ ok: true, status: 200, json: async () => ({ status: "ok" }) })
  });
  assert.equal(verified.enabled, true);
  assert.equal(verified.isolationVerified, true);
});

test("the adapter performs a GET with redirects and credentials refused", async () => {
  const seen = [];
  const fetchImpl = async (url, options) => {
    seen.push({ url, options });
    return { ok: true, status: 200, json: async () => ({ status: "ok", value: 1 }) };
  };
  const adapter = new ReadOnlyBackendAdapter({ origin: ORIGIN, fetchImpl, allowBackendAccess: true });
  const result = await adapter.request("health", {}, { generation: 3, profile: "READ_ONLY_BACKEND" });
  assert.equal(result.data.status, "ok");
  assert.equal(seen[0].options.method, "GET");
  assert.equal(seen[0].options.redirect, "error");
  assert.equal(seen[0].options.credentials, "omit");
  assert.equal(result.profile, "READ_ONLY_BACKEND");
});

test("HTTP failures surface as typed errors with no fallback", async () => {
  const adapter = new ReadOnlyBackendAdapter({
    origin: ORIGIN,
    allowBackendAccess: true,
    fetchImpl: async () => ({ ok: false, status: 503, json: async () => ({}) })
  });
  await assert.rejects(() => adapter.request("health"), (error) => error.code === "HTTP_STATUS" && error.details.status === 503);
});

test("network failures and aborts are distinguishable", async () => {
  const failing = new ReadOnlyBackendAdapter({ origin: ORIGIN, allowBackendAccess: true, fetchImpl: async () => { throw new Error("ECONNREFUSED"); } });
  await assert.rejects(() => failing.request("health"), (error) => error.code === "NETWORK");
  const controller = new AbortController();
  controller.abort();
  await assert.rejects(() => failing.request("health", {}, { signal: controller.signal }), /cancelled/);
});

test("invalid JSON and unexpected shapes are rejected", async () => {
  const adapter = new ReadOnlyBackendAdapter({
    origin: ORIGIN,
    allowBackendAccess: true,
    fetchImpl: async () => ({ ok: true, status: 200, json: async () => { throw new SyntaxError("bad"); } })
  });
  await assert.rejects(() => adapter.request("health"), /invalid JSON/);
});
