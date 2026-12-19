/**
 * GC-M4-B05-S01-R1 (R1.1) — the privileged proxy's egress policy, with negative controls.
 *
 * Two layers are checked:
 *
 * 1. the decision function, as a pure function (`lib/proxy_policy.mjs`), where every refusal
 *    code is asserted individually;
 * 2. a live studio process in front of a *counting* upstream, where the assertion is the one
 *    that actually matters: a refused request produces **zero** upstream requests, and the
 *    operator's session token never appears in a browser-visible response.
 */
import test from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import net from "node:net";
import { spawn } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

import {
  ROUTE_POLICY,
  LOOPBACK_HOSTNAMES,
  canonicalise,
  checkSameOrigin,
  classifyRequest,
  isLoopbackHostname,
  matchRoute,
  parseUpstreamOrigin
} from "../lib/proxy_policy.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const STUDIO = path.join(HERE, "..", "serve.mjs");

const UPSTREAM = "http://127.0.0.1:43299";
const PORT = 37120;

function decide(rawUrl, overrides = {}) {
  return classifyRequest({
    method: "GET",
    rawUrl,
    hostHeader: `127.0.0.1:${PORT}`,
    originHeader: undefined,
    secFetchSite: undefined,
    listenerPort: PORT,
    upstreamOrigin: UPSTREAM,
    ...overrides
  });
}

/* ----------------------------- loopback rules ----------------------------- */

test("loopback hostnames are exactly the local names", () => {
  for (const name of LOOPBACK_HOSTNAMES) assert.equal(isLoopbackHostname(name), true, name);
  for (const name of ["127.0.0.2", "10.0.0.1", "0.0.0.0", "example.com", "", "127.0.0.1.evil.com"]) {
    assert.equal(isLoopbackHostname(name), false, name);
  }
});

test("an upstream origin must be local, absolute, ported and pathless", () => {
  assert.equal(parseUpstreamOrigin(UPSTREAM).ok, true);
  assert.equal(parseUpstreamOrigin("http://localhost:8000").ok, true);
  assert.equal(parseUpstreamOrigin("").code, "PROXY_UPSTREAM_UNCONFIGURED");
  assert.equal(parseUpstreamOrigin("http://10.1.2.3:8000").code, "PROXY_UPSTREAM_NOT_LOOPBACK");
  assert.equal(parseUpstreamOrigin("https://127.0.0.1:8443").code, "PROXY_UPSTREAM_NOT_LOOPBACK");
  assert.equal(parseUpstreamOrigin("http://user:pw@127.0.0.1:8000").code,
    "PROXY_UPSTREAM_CREDENTIALS_REFUSED");
  assert.equal(parseUpstreamOrigin("http://127.0.0.1").code, "PROXY_UPSTREAM_PORT_REQUIRED");
  assert.equal(parseUpstreamOrigin("http://127.0.0.1:8000/api").code, "PROXY_UPSTREAM_PATH_REFUSED");
  assert.equal(parseUpstreamOrigin("not a url").code, "PROXY_UPSTREAM_INVALID");
});

/* ------------------------------ canonical form ---------------------------- */

test("dot segments, encoded separators and empty segments are refused, never resolved", () => {
  for (const target of [
    "/api/v1/%2e%2e/g01/me",
    "/api/v1/..%2fg01/me",
    "/api/v1/g01/./me",
    "/api/v1/g01/../g01/me",
    "/api/v1//g01/me",
    "/api/v1/g01%2fme",
    "/api/v1\\g01\\me",
    "/api/v1/g01/me\u0000",
    "/api/v1/g01/me#frag",
    "api/v1/g01/me"
  ]) {
    const result = canonicalise(target);
    assert.equal(result.ok, false, `expected refusal for ${JSON.stringify(target)}`);
  }
});

test("a path segment outside the identifier alphabet is refused", () => {
  assert.equal(canonicalise("/api/v1/alerts/%3Cscript%3E").ok, false);
  assert.equal(canonicalise(`/api/v1/alerts/${"a".repeat(65)}`).ok, false);
  assert.equal(canonicalise("/api/v1/alerts/a-1_ok").ok, true);
});

test("query parameters are decoded once, named plainly and never duplicated", () => {
  const ok = canonicalise("/api/v1/irrigation/state?crop=tomato&farm=Riverside&plot=p1");
  assert.equal(ok.ok, true);
  assert.deepEqual({ ...ok.query }, { crop: "tomato", farm: "Riverside", plot: "p1" });
  assert.equal(canonicalise("/api/v1/alerts?token=abc").ok, true, "canonical form allows it; policy decides");
  assert.equal(canonicalise("/api/v1/alerts?Farm=x").code, "PROXY_QUERY_KEY_REFUSED");
  assert.equal(canonicalise("/api/v1/alerts?farm=a&farm=b").code, "PROXY_QUERY_DUPLICATE");
  assert.equal(canonicalise("/api/v1/alerts?farm=a%00b").code, "PROXY_QUERY_VALUE_REFUSED");
  assert.equal(canonicalise("/api/v1/alerts?farm=a&b=c&d=e&f=g&h=i&j=k&l=m&n=o&p=q").ok, false);
});

/* -------------------------------- allowlist ------------------------------- */

test("every declared route compiles, and an unlisted route is not forwarded", () => {
  assert.ok(ROUTE_POLICY.length > 20);
  for (const route of ROUTE_POLICY) {
    assert.ok(route.methods.length > 0, route.path);
    assert.equal(route.path.startsWith("/api/v1/"), true, route.path);
  }
  assert.equal(matchRoute("GET", "/api/v1/g01/me") !== undefined, true);
  assert.equal(matchRoute("GET", "/api/v1/admin/export"), undefined);
  assert.equal(decide("/api/v1/admin/export").code, "PROXY_ROUTE_NOT_ALLOWED");
  assert.equal(decide("/api/v1/logs").code, "PROXY_ROUTE_NOT_ALLOWED");
  assert.equal(decide("/api/v1/g01/me", { method: "DELETE" }).code, "PROXY_ROUTE_NOT_ALLOWED");
  assert.equal(decide("/api/v1/health", { method: "CONNECT" }).code, "PROXY_METHOD_NOT_ALLOWED");
});

test("undeclared query parameters are refused even on a declared route", () => {
  assert.equal(decide("/api/v1/g02/scheduler/status?farm=x").code, "PROXY_QUERY_NOT_ALLOWED");
  assert.equal(decide("/api/v1/irrigation/state?crop=tomato&farm=a&plot=b").ok, true);
  assert.equal(decide("/api/v1/alerts?farm=a&plot=b&state=open").ok, true);
  assert.equal(decide("/api/v1/alerts?farm=a&state=open&severity=fault").code, "PROXY_QUERY_NOT_ALLOWED");
});

test("the adapter class is a property of the route, not of the request", () => {
  assert.equal(decide("/api/v1/readings", { method: "POST" }).adapter, true);
  assert.equal(decide("/api/v1/readings/batch", { method: "POST" }).adapter, true);
  assert.equal(decide("/api/v1/readings?farm=a&plot=b", { method: "DELETE" }).adapter, true);
  assert.equal(decide("/api/v1/readings?farm=a", { method: "DELETE" }).ok, true);
  assert.equal(decide("/api/v1/readings?scope=all", { method: "DELETE" }).code,
    "PROXY_QUERY_NOT_ALLOWED");
  for (const target of ["/api/v1/health", "/api/v1/g01/me", "/api/v1/alerts", "/api/v1/captures/requests"]) {
    assert.equal(Boolean(decide(target).adapter), false, target);
  }
});

test("a declared target is rebuilt from the canonical parts, not echoed", () => {
  const result = decide("/api/v1/irrigation/state?crop=tomato&farm=Riverside&plot=p1");
  assert.equal(result.ok, true);
  assert.equal(result.target, `${UPSTREAM}/api/v1/irrigation/state?crop=tomato&farm=Riverside&plot=p1`);
  assert.equal(result.routeName, "/api/v1/irrigation/state");
  assert.equal(result.path, "/api/v1/irrigation/state");
});

/* ------------------------------- same origin ------------------------------ */

test("only this studio's own origin may spend its authority", () => {
  assert.equal(decide("/api/v1/g01/me", { originHeader: `http://127.0.0.1:${PORT}` }).ok, true);
  assert.equal(decide("/api/v1/g01/me", { originHeader: "http://127.0.0.1:9999" }).code,
    "PROXY_ORIGIN_PORT_MISMATCH");
  assert.equal(decide("/api/v1/g01/me", { originHeader: "http://evil.example" }).code,
    "PROXY_ORIGIN_NOT_LOOPBACK");
  assert.equal(decide("/api/v1/g01/me", { originHeader: `https://127.0.0.1:${PORT}` }).code,
    "PROXY_ORIGIN_SCHEME");
  assert.equal(decide("/api/v1/g01/me", { originHeader: "null" }).code, "PROXY_ORIGIN_INVALID");
  assert.equal(decide("/api/v1/g01/me", { secFetchSite: "cross-site" }).code, "PROXY_CROSS_SITE");
  assert.equal(decide("/api/v1/g01/me", { secFetchSite: "same-origin" }).ok, true);
  assert.equal(decide("/api/v1/g01/me", { hostHeader: "evil.example:80" }).code,
    "PROXY_HOST_NOT_LOOPBACK");
  assert.equal(decide("/api/v1/g01/me", { hostHeader: `127.0.0.1:${PORT + 1}` }).code,
    "PROXY_HOST_PORT_MISMATCH");
  assert.equal(decide("/api/v1/g01/me", { hostHeader: "" }).code, "PROXY_HOST_HEADER_MISSING");
  assert.equal(checkSameOrigin({ hostHeader: `localhost:${PORT}`, listenerPort: PORT }).ok, true);
});

/* --------------------------- live negative control ------------------------ */

function freePort() {
  return new Promise((resolve, reject) => {
    const probe = net.createServer();
    probe.on("error", reject);
    probe.listen(0, "127.0.0.1", () => {
      const { port } = probe.address();
      probe.close(() => resolve(port));
    });
  });
}

function countingUpstream() {
  const seen = [];
  const server = http.createServer((req, res) => {
    seen.push({ method: req.method, url: req.url, authorization: req.headers.authorization ?? null,
      adapter: req.headers["x-agrisence-trusted-adapter-token"] ?? null });
    const body = JSON.stringify({ upstream: true, path: req.url, sawAuthorization: Boolean(req.headers.authorization) });
    res.writeHead(200, { "content-type": "application/json", "content-length": String(Buffer.byteLength(body)) });
    res.end(body);
  });
  return new Promise((resolve) => {
    server.listen(0, "127.0.0.1", () => resolve({ server, seen, origin: `http://127.0.0.1:${server.address().port}` }));
  });
}

function startStudio({ port, origin, adapterToken = "adapter-secret-value", session = "session-secret-value" }) {
  const child = spawn(process.execPath, [STUDIO], {
    cwd: path.join(HERE, ".."),
    env: {
      ...process.env,
      PORT: String(port),
      AGRISENSE_API_ORIGIN: origin,
      AGRISENSE_SESSION_TOKEN: session,
      AGRISENCE_TRUSTED_ADAPTER_TOKEN: adapterToken
    },
    stdio: ["ignore", "pipe", "pipe"]
  });
  const output = [];
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`studio did not start: ${output.join("")}`)), 8000);
    child.stdout.on("data", (chunk) => {
      output.push(String(chunk));
      if (output.join("").includes("listening on")) {
        clearTimeout(timer);
        resolve({ child, output });
      }
    });
    child.stderr.on("data", (chunk) => output.push(String(chunk)));
    child.on("exit", (code) => {
      clearTimeout(timer);
      reject(new Error(`studio exited ${code}: ${output.join("")}`));
    });
  });
}

function request(port, { method = "GET", path: target, headers = {}, body = null }) {
  return new Promise((resolve, reject) => {
    const req = http.request({ host: "127.0.0.1", port, method, path: target, headers }, (res) => {
      const chunks = [];
      res.on("data", (chunk) => chunks.push(chunk));
      res.on("end", () => {
        const text = Buffer.concat(chunks).toString("utf8");
        let json = null;
        try { json = JSON.parse(text); } catch { /* not json */ }
        resolve({ status: res.statusCode, headers: res.headers, text, json });
      });
    });
    req.on("error", reject);
    if (body !== null) req.write(body);
    req.end();
  });
}

test("a refused request never reaches the upstream, and no token leaks back", async () => {
  const upstream = await countingUpstream();
  const port = await freePort();
  const studio = await startStudio({ port, origin: upstream.origin });
  try {
    const refused = [
      ["GET", "/api/v1/admin/export"],
      ["GET", "/api/v1/g01/%2e%2e/g01/me"],
      ["GET", "/api/v1/g02/scheduler/status?farm=x"],
      ["POST", "/api/v1/health"],
      ["GET", "/api/v1/alerts?token=abc"],
      ["DELETE", "/api/v1/g01/me"]
    ];
    for (const [method, target] of refused) {
      const res = await request(port, { method, path: target, headers: { host: `127.0.0.1:${port}` } });
      assert.ok([403, 400].includes(res.status), `${method} ${target} -> ${res.status}`);
      assert.equal(res.json?.forwarded, false, `${method} ${target} forwarded flag`);
      assert.ok(res.json?.refused, `${method} ${target} refusal code`);
      assert.equal(res.text.includes("session-secret-value"), false, "no session token in a refusal");
      assert.equal(res.text.includes("adapter-secret-value"), false, "no adapter secret in a refusal");
    }
    // cross-origin page, wrong host, cross-site metadata: three ways to look same-ish
    const crossOrigin = await request(port, {
      method: "POST", path: "/api/v1/workflow/evaluate",
      headers: { host: `127.0.0.1:${port}`, origin: `http://127.0.0.1:${port + 7}`, "content-type": "application/json" },
      body: "{}"
    });
    assert.equal(crossOrigin.status, 403);
    const foreignHost = await request(port, {
      method: "GET", path: "/api/v1/g01/me", headers: { host: "attacker.example:80" }
    });
    assert.equal(foreignHost.status, 421);
    const crossSite = await request(port, {
      method: "GET", path: "/api/v1/g01/me",
      headers: { host: `127.0.0.1:${port}`, "sec-fetch-site": "cross-site" }
    });
    assert.equal(crossSite.status, 403);
    const sessionProbe = await request(port, {
      method: "GET", path: "/api/v1/__gui/session", headers: { host: "attacker.example:80" }
    });
    assert.equal(sessionProbe.status, 421);

    assert.equal(upstream.seen.length, 0, `upstream saw: ${JSON.stringify(upstream.seen)}`);

    // ... and the same studio does forward a declared route, with the session attached
    const allowed = await request(port, {
      method: "GET", path: "/api/v1/g01/me", headers: { host: `127.0.0.1:${port}` }
    });
    assert.equal(allowed.status, 200);
    assert.equal(allowed.json?.upstream, true);
    assert.equal(allowed.json?.sawAuthorization, true);
    assert.equal(allowed.text.includes("session-secret-value"), false);
    assert.equal(upstream.seen.length, 1);
    assert.equal(upstream.seen[0].authorization, "Bearer session-secret-value");
    assert.equal(upstream.seen[0].adapter, null, "the adapter secret is not attached to a normal route");

    // an adapter route receives the secret; a normal one does not
    const adapter = await request(port, {
      method: "POST", path: "/api/v1/readings/batch",
      headers: { host: `127.0.0.1:${port}`, "content-type": "application/json" },
      body: "[]"
    });
    assert.equal(adapter.status, 200);
    assert.equal(upstream.seen.length, 2);
    assert.equal(upstream.seen[1].adapter, "adapter-secret-value");
    assert.equal(adapter.text.includes("adapter-secret-value"), false);
  } finally {
    studio.child.kill("SIGTERM");
    upstream.server.close();
  }
});

test("a remote upstream is refused rather than rewritten", async () => {
  const port = await freePort();
  const studio = await startStudio({ port, origin: "http://10.9.8.7:8000" });
  try {
    const res = await request(port, { method: "GET", path: "/api/v1/g01/me", headers: { host: `127.0.0.1:${port}` } });
    assert.equal(res.status, 503);
    assert.equal(res.json?.refused, "PROXY_UPSTREAM_NOT_LOOPBACK");
    const session = await request(port, { method: "GET", path: "/api/v1/__gui/session", headers: { host: `127.0.0.1:${port}` } });
    assert.equal(session.json?.configured, false);
    assert.equal(session.json?.backend, "refused");
  } finally {
    studio.child.kill("SIGTERM");
  }
});
