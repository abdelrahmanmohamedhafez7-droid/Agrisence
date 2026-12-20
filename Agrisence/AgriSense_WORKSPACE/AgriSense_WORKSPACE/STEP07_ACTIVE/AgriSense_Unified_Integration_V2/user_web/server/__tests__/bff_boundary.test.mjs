/**
 * UX-CP02 P0 (A) — the local exposure and session boundary, as tested behaviour.
 *
 * CP01-D built the same-origin BFF. These controls are the corrections Central's P0 review
 * asked for, and each one is written against a real HTTP upstream that records what it was
 * asked, so "no upstream contact" is an observation and not a claim:
 *
 *   - the process binds loopback by default and refuses an unauthorised network bind;
 *   - the Host header is parsed strictly, including its port;
 *   - a state-changing request needs the exact origin scheme+authority, not "some origin";
 *   - a request target, route id, query string or cookie the BFF cannot parse fails as a
 *     predictable 4xx, never as an internal error and never by reaching the farm;
 *   - signing out is only reported when the farm confirmed the revocation;
 *   - every upstream 401 has one answer, everywhere.
 */
import { after, before, beforeEach, describe, it } from "node:test";
import assert from "node:assert/strict";
import { createServer, request as httpRequest } from "node:http";
import { mkdtempSync, writeFileSync, mkdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createBff } from "../bff.mjs";
import { ExposureRefused, localOrigin, resolveExposure } from "../exposure.mjs";

const PASSWORD = "pw-boundary-2026";
const TOKEN = "upstream-token-bbbbbbbbbbbbbbbbbbbbbb";

let upstreamServer;
let upstreamOrigin;
let appServer;
let appOrigin;
let appPort;
let dist;
let bffHandler = null;
let calls = [];
let revoked = new Set();
let logoutStatus = 200;

async function listen(server) {
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  return server.address().port;
}

function json(res, status, body) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify(body));
}

/** A request whose Host header is ours to choose. `fetch` will not forge one. */
function rawRequest({ path, method = "GET", headers = {}, body = null }) {
  return new Promise((resolve, reject) => {
    const request = httpRequest({
      host: "127.0.0.1", port: appPort, path, method, headers, setHost: false
    }, (response) => {
      const chunks = [];
      response.on("data", (chunk) => chunks.push(chunk));
      response.on("end", () => resolve({
        status: response.statusCode,
        headers: response.headers,
        body: Buffer.concat(chunks).toString("utf8")
      }));
    });
    request.on("error", reject);
    if (body) request.write(body);
    request.end();
  });
}

before(async () => {
  dist = mkdtempSync(join(tmpdir(), "notebook-boundary-"));
  writeFileSync(join(dist, "index.html"), "<!doctype html><title>notebook</title>");
  mkdirSync(join(dist, "assets"));
  writeFileSync(join(dist, "assets", "app.js"), "console.log(1)");

  upstreamServer = createServer(async (req, res) => {
    const chunks = [];
    for await (const chunk of req) chunks.push(chunk);
    calls.push({ method: req.method, url: req.url, body: Buffer.concat(chunks).toString("utf8") });

    if (req.method === "POST" && req.url === "/api/v1/g01/sessions") {
      const parsed = JSON.parse(Buffer.concat(chunks).toString("utf8") || "{}");
      if (parsed.username === "operator-b" && parsed.password === PASSWORD) {
        return json(res, 200, { session_token: TOKEN, token_type: "bearer" });
      }
      return json(res, 401, { detail: "credentials do not verify" });
    }
    const bearer = (req.headers.authorization ?? "").replace(/^Bearer /, "");
    if (bearer !== TOKEN || revoked.has(bearer)) {
      return json(res, 401, { detail: "session was revoked" });
    }
    if (req.method === "GET" && req.url === "/api/v1/g01/me") {
      return json(res, 200, {
        user_id: "usr-operator-b", session_id: "s-1", roles: ["OPERATOR"],
        memberships: [{ farm: "farm-a", plot: "plot-1", role: "OPERATOR" }]
      });
    }
    if (req.method === "DELETE" && req.url === "/api/v1/g01/sessions/current") {
      if (logoutStatus !== 200) return json(res, logoutStatus, { detail: "logout unavailable" });
      revoked.add(bearer);
      return json(res, 200, { status: "revoked" });
    }
    return json(res, 404, { detail: "no such route" });
  });
  const upstreamPort = await listen(upstreamServer);
  upstreamOrigin = `http://127.0.0.1:${upstreamPort}`;

  // The BFF is told the port it will listen on, so the Host check can compare ports.
  appServer = createServer((req, res) => bffHandler(req, res));
  appPort = await listen(appServer);
  appOrigin = `http://127.0.0.1:${appPort}`;
  const bff = createBff({ upstreamOrigin, distDir: dist, port: appPort, sessionTtlSeconds: 3600 });
  bffHandler = (req, res) => { void bff.handle(req, res); };
});

after(async () => {
  await new Promise((resolve) => appServer.close(resolve));
  await new Promise((resolve) => upstreamServer.close(resolve));
});

beforeEach(() => {
  calls = [];
  revoked = new Set();
  logoutStatus = 200;
});

const HEADERS = { "content-type": "application/json", "x-notebook-request": "1" };

async function login() {
  return fetch(`${appOrigin}/api/bff/session`, {
    method: "POST", headers: HEADERS,
    body: JSON.stringify({ username: "operator-b", password: PASSWORD })
  });
}

function cookieFrom(response) {
  return (response.headers.get("set-cookie") ?? "").split(";")[0];
}

/* ------------------------------------------------------------------ exposure */
describe("where the process will bind", () => {
  it("defaults to loopback, not a network interface", () => {
    const exposure = resolveExposure({});
    assert.equal(exposure.host, "127.0.0.1");
    assert.equal(exposure.port, 5198);
    assert.equal(exposure.nonLoopback, false);
    assert.equal(localOrigin(exposure), "http://127.0.0.1:5198");
  });

  it("refuses a non-loopback bind that was not authorised", () => {
    assert.throws(() => resolveExposure({ NOTEBOOK_HOST: "0.0.0.0" }), ExposureRefused);
    assert.throws(() => resolveExposure({ NOTEBOOK_HOST: "192.168.1.20" }), ExposureRefused);
    assert.throws(() => resolveExposure({ NOTEBOOK_HOST: "::" }), ExposureRefused);
  });

  it("refuses an authorised non-loopback bind that names no hosts", () => {
    assert.throws(() => resolveExposure({
      NOTEBOOK_HOST: "0.0.0.0", NOTEBOOK_ALLOW_NON_LOOPBACK: "1"
    }), ExposureRefused);
  });

  it("admits an authorised non-loopback bind and reports the exposure", () => {
    const exposure = resolveExposure({
      NOTEBOOK_HOST: "0.0.0.0", NOTEBOOK_ALLOW_NON_LOOPBACK: "1",
      NOTEBOOK_ALLOWED_HOSTS: "127.0.0.1,localhost"
    });
    assert.equal(exposure.nonLoopback, true);
    assert.deepEqual(exposure.allowedHosts, ["127.0.0.1", "localhost"]);
  });

  it("refuses a port that is not one", () => {
    assert.throws(() => resolveExposure({ NOTEBOOK_PORT: "0" }), ExposureRefused);
    assert.throws(() => resolveExposure({ NOTEBOOK_PORT: "eighty" }), ExposureRefused);
    assert.throws(() => resolveExposure({ NOTEBOOK_PORT: "70000" }), ExposureRefused);
  });
});

/* ---------------------------------------------------------------------- host */
describe("the Host header", () => {
  it("admits this origin, with and without its port", async () => {
    for (const host of [`127.0.0.1:${appPort}`, "127.0.0.1", `localhost:${appPort}`, "localhost"]) {
      const response = await rawRequest({ path: "/", headers: { Host: host } });
      assert.equal(response.status, 200, host);
    }
  });

  it("refuses a port this process does not listen on", async () => {
    const response = await rawRequest({ path: "/", headers: { Host: `127.0.0.1:${appPort + 1}` } });
    assert.equal(response.status, 421);
    assert.equal(calls.length, 0);
  });

  it("refuses a host that only looks like loopback", async () => {
    for (const host of ["127.0.0.1.", "127.0.0.1.evil.example", "evil.example",
                        "127.0.0.1@evil.example", "localhost.evil.example"]) {
      const response = await rawRequest({ path: "/", headers: { Host: host } });
      assert.equal(response.status, 421, host);
    }
    assert.equal(calls.length, 0);
  });
});

/* -------------------------------------------------------------------- origin */
describe("the request origin", () => {
  it("admits exactly this scheme and authority", async () => {
    const response = await rawRequest({
      path: "/api/bff/session", method: "POST",
      headers: { ...HEADERS, Host: `127.0.0.1:${appPort}`, Origin: appOrigin },
      body: JSON.stringify({ username: "operator-b", password: PASSWORD })
    });
    assert.equal(response.status, 200);
    assert.ok(response.headers["set-cookie"]);
  });

  it("refuses a different scheme, a different port, an opaque origin and userinfo", async () => {
    for (const origin of [`https://127.0.0.1:${appPort}`, "http://127.0.0.1:1",
                          "null", `http://user:pw@127.0.0.1:${appPort}`,
                          `http://127.0.0.1:${appPort}/somewhere`, "http://evil.example"]) {
      const response = await rawRequest({
        path: "/api/bff/session", method: "POST",
        headers: { ...HEADERS, Host: `127.0.0.1:${appPort}`, Origin: origin },
        body: JSON.stringify({ username: "operator-b", password: PASSWORD })
      });
      assert.equal(response.status, 403, origin);
    }
    assert.equal(calls.length, 0, "a refused origin must not reach the farm");
  });

  it("refuses a cross-site fetch even with no Origin at all", async () => {
    const response = await rawRequest({
      path: "/api/bff/session", method: "POST",
      headers: { ...HEADERS, Host: `127.0.0.1:${appPort}`, "sec-fetch-site": "cross-site" },
      body: JSON.stringify({ username: "operator-b", password: PASSWORD })
    });
    assert.equal(response.status, 403);
    assert.equal(calls.length, 0);
  });
});

/* ------------------------------------------------------------ request target */
describe("the request target and route ids", () => {
  it("refuses an absolute-form target before it resolves anything", async () => {
    const response = await rawRequest({
      path: `http://evil.example/api/bff/session`, headers: { Host: `127.0.0.1:${appPort}` }
    });
    assert.equal(response.status, 400);
    assert.equal(calls.length, 0);
  });

  it("decodes an id once, and refuses an encoded separator instead of following it", async () => {
    // A colon arrives percent-encoded from a browser. It is decoded once and validated;
    // the farm is asked for the id the table declared.
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    calls = [];
    const legitimate = await fetch(`${appOrigin}/api/bff/captures/capture%3Ajob-1`,
      { headers: { cookie } });
    assert.equal(legitimate.status, 404, "the upstream has no such capture");
    assert.equal(calls.length, 1);
    assert.equal(calls[0].url, "/api/v1/captures/capture%3Ajob-1");

    calls = [];
    for (const path of ["/api/bff/captures/..%2f..%2fetc%2fpasswd",
                        "/api/bff/captures/%2e%2e%2f%2e%2e%2fetc",
                        "/api/bff/captures/a%5cb"]) {
      const response = await rawRequest({ path, headers: { Host: `127.0.0.1:${appPort}`, cookie } });
      assert.equal(response.status, 404, `${path} -> ${response.status}`);
    }
    const nul = await rawRequest({
      path: "/api/bff/alerts/a%00b/acknowledge", method: "POST",
      headers: { Host: `127.0.0.1:${appPort}`, Origin: appOrigin,
                 "x-notebook-request": "1", cookie }
    });
    assert.equal(nul.status, 404, `encoded NUL -> ${nul.status}`);
    assert.equal(calls.length, 0, "a separator is not an id, so nothing is forwarded");
  });

  it("refuses an id that is not an id", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    calls = [];
    for (const path of ["/api/bff/captures/has%20space", "/api/bff/captures/-leading",
                        "/api/bff/captures/a/b", "/api/bff/captures/%zz"]) {
      const response = await fetch(`${appOrigin}${path}`, { headers: { cookie } });
      assert.equal(response.status, 404, path);
    }
    assert.equal(calls.length, 0, "an unparseable id must not be forwarded");
  });

  it("refuses a repeated, empty or undeclared query parameter", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    calls = [];
    for (const path of ["/api/bff/alerts?farm=farm-a&farm=farm-b", "/api/bff/alerts?farm=",
                        "/api/bff/alerts?scope=farm-a", "/api/bff/alerts?farm=farm-a&state="]) {
      const response = await fetch(`${appOrigin}${path}`, { headers: { cookie } });
      assert.equal(response.status, 400, path);
    }
    assert.equal(calls.length, 0);
  });
});

/* -------------------------------------------------------------- cookie / body */
describe("a cookie or body the BFF cannot parse", () => {
  it("treats an undecodable cookie as no session", async () => {
    calls = [];
    for (const cookie of ["fn_session=%zz", "fn_session", "fn_session=", "other=1",
                          `fn_session=${"a".repeat(9000)}`]) {
      const response = await fetch(`${appOrigin}/api/bff/session`, { headers: { cookie } });
      assert.equal(response.status, 401, cookie.slice(0, 20));
    }
    assert.equal(calls.length, 0, "no session, so nothing to ask the farm");
  });

  it("answers malformed sign-in JSON with a 400 and no upstream call", async () => {
    const response = await fetch(`${appOrigin}/api/bff/session`, {
      method: "POST", headers: HEADERS, body: "{not json"
    });
    assert.equal(response.status, 400);
    assert.equal(calls.length, 0);
  });

  it("answers an oversized body with a 413 and no upstream call", async () => {
    const response = await fetch(`${appOrigin}/api/bff/session`, {
      method: "POST", headers: HEADERS,
      body: JSON.stringify({ username: "operator-b", password: "x".repeat(20_000) })
    });
    assert.equal(response.status, 413);
    assert.equal(calls.length, 0);
  });
});

/* -------------------------------------------------------------------- logout */
describe("signing out", () => {
  it("reports success only when the farm confirmed the revocation", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    const out = await fetch(`${appOrigin}/api/bff/session`, {
      method: "DELETE", headers: { ...HEADERS, cookie }
    });
    assert.equal(out.status, 204);
    assert.match(out.headers.get("set-cookie") ?? "", /Max-Age=0/);
    assert.ok(calls.some((call) => call.method === "DELETE"));
    const after = await fetch(`${appOrigin}/api/bff/session`, { headers: { cookie } });
    assert.equal(after.status, 401);
  });

  it("does not claim a sign-out the farm refused, and keeps the session", async () => {
    logoutStatus = 500;
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    const out = await fetch(`${appOrigin}/api/bff/session`, {
      method: "DELETE", headers: { ...HEADERS, cookie }
    });
    assert.equal(out.status, 503);
    assert.equal(out.headers.get("set-cookie"), null, "the cookie must not be cleared");
    const body = await out.json();
    assert.match(body.detail, /did not confirm the revocation/);
    assert.ok(calls.some((call) => call.method === "DELETE"),
      "the BFF must have asked the farm, not just given up");
    // the session is still usable, because the farm never ended it
    const still = await fetch(`${appOrigin}/api/bff/session`, { headers: { cookie } });
    assert.equal(still.status, 200);
  });

  it("treats the farm's own 401 as an authoritative revocation", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    revoked.add(TOKEN);   // revoked out of band, so DELETE answers 401
    logoutStatus = 401;
    const out = await fetch(`${appOrigin}/api/bff/session`, {
      method: "DELETE", headers: { ...HEADERS, cookie }
    });
    assert.equal(out.status, 204);
    assert.match(out.headers.get("set-cookie") ?? "", /Max-Age=0/);
  });
});

/* ------------------------------------------------------------- one 401, always */
describe("an upstream revocation", () => {
  const routes = [
    ["GET", "/api/bff/session", null],
    ["GET", "/api/bff/context", null],
    ["GET", "/api/bff/capture-requests?farm=farm-a", null],
    ["GET", "/api/bff/captures/cap-1", null],
    ["POST", "/api/bff/captures/cap-1/inference", null],
    ["GET", "/api/bff/alerts?farm=farm-a", null],
    ["GET", "/api/bff/alerts/summary?farm=farm-a", null],
    ["POST", "/api/bff/journeys", { environment: "open_field", scenario: "recommend_crop" }]
  ];

  for (const [method, path, body] of routes) {
    it(`answers ${method} ${path.split("?")[0]} with one message and drops the session`, async () => {
      const signedIn = await login();
      const cookie = cookieFrom(signedIn);
      revoked.add(TOKEN);
      const response = await fetch(`${appOrigin}${path}`, {
        method, headers: { ...HEADERS, cookie },
        body: body ? JSON.stringify(body) : undefined
      });
      const text = await response.text();
      assert.equal(response.status, 401, text);
      assert.equal(JSON.parse(text).detail, "the farm revoked this session");
      assert.match(response.headers.get("set-cookie") ?? "", /Max-Age=0/);
      const again = await fetch(`${appOrigin}/api/bff/session`, { headers: { cookie } });
      assert.equal(again.status, 401, "the local session must not outlive the farm's verdict");
    });
  }
});
