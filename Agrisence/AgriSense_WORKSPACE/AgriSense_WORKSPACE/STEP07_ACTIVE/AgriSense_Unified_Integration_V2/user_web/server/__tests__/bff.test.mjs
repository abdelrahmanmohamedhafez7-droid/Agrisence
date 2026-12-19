/**
 * G01 session and proxy controls for the Field Notebook BFF.
 *
 * A real HTTP upstream stands in for the farm: it verifies the bearer token it is given,
 * records what it was asked, and can revoke a session the way G01 does. Nothing here
 * asserts on a mock of the BFF's own logic.
 */
import { after, before, beforeEach, describe, it } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { mkdtempSync, writeFileSync, mkdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createBff } from "../bff.mjs";

const PASSWORD = "pw-operator-b-2026";
const TOKEN = "upstream-token-aaaaaaaaaaaaaaaaaaaaaaaa";

let upstreamServer;
let upstreamOrigin;
let calls = [];
let revoked = new Set();
let bff;
let appServer;
let appOrigin;
let dist;

async function listen(server) {
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  return `http://127.0.0.1:${address.port}`;
}

function json(res, status, body) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify(body));
}

before(async () => {
  dist = mkdtempSync(join(tmpdir(), "notebook-dist-"));
  writeFileSync(join(dist, "index.html"), "<!doctype html><title>notebook</title>");
  mkdirSync(join(dist, "assets"));
  writeFileSync(join(dist, "assets", "app.js"), "console.log(1)");

  upstreamServer = createServer(async (req, res) => {
    const chunks = [];
    for await (const chunk of req) chunks.push(chunk);
    const body = Buffer.concat(chunks).toString("utf8");
    calls.push({ method: req.method, url: req.url, auth: req.headers.authorization ?? null,
                 contentType: req.headers["content-type"] ?? null, body });

    if (req.method === "POST" && req.url === "/api/v1/g01/sessions") {
      const parsed = JSON.parse(body || "{}");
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
        memberships: [{ farm: "farm-a", plot: "plot-1", role: "OPERATOR" },
                      { farm: "farm-b", plot: "plot-9", role: "OPERATOR" }]
      });
    }
    if (req.method === "DELETE" && req.url === "/api/v1/g01/sessions/current") {
      revoked.add(bearer);
      return json(res, 200, { status: "revoked" });
    }
    if (req.method === "GET" && req.url.startsWith("/api/v1/captures/requests")) {
      return json(res, 200, { requests: [{ request_id: "cam-1", job_id: "job-1",
        state: "PENDING", requested_at_utc: "2026-12-17T08:00:00Z",
        scope: { farm: "farm-a", plot: "plot-1" } }] });
    }
    if (req.method === "GET" && req.url.startsWith("/api/v1/alerts/summary")) {
      return json(res, 200, { counts: { ACTIVE: 2, ACKNOWLEDGED: 0, RESOLVED: 0, MUTED: 0 } });
    }
    if (req.method === "GET" && req.url.startsWith("/api/v1/alerts")) {
      return json(res, 200, { alerts: [{ alert_id: "alr-1", state: "ACTIVE", severity: "S1",
        fact_kind: "g02_terminal_failure", farm_id: "farm-a", plot_id: "plot-1",
        raised_at_utc: "2026-12-17T08:00:00Z", version: 3 }] });
    }
    if (req.method === "POST" && req.url === "/api/v1/captures") {
      return json(res, 201, { capture_id: "cap-1", state: "RECEIVED",
                              receipt_sha256: "a".repeat(64) });
    }
    if (req.method === "POST" && req.url === "/api/v1/workflow/evaluate") {
      const parsed = JSON.parse(body || "{}");
      if (parsed.scenario === "recommend_crop" && parsed.crop) {
        return json(res, 422, { detail: "recommend_crop must not supply a selected crop" });
      }
      return json(res, 200, { environment: parsed.environment, scenario: parsed.scenario,
        status: "evaluated", executed_components: ["rule1_team_soil_analysis"],
        skipped_components: ["rule3_control"], actual_crop_recommendations:
          [{ crop: "tomato", score: 0.81 }] });
    }
    if (req.method === "POST" && req.url === "/api/v1/alerts/alr-1/acknowledge") {
      return json(res, 200, { alert: { alert_id: "alr-1", state: "ACKNOWLEDGED",
        severity: "S1", fact_kind: "g02_terminal_failure", farm_id: "farm-a",
        plot_id: "plot-1", version: 4 } });
    }
    return json(res, 404, { detail: "no such route" });
  });
  upstreamOrigin = await listen(upstreamServer);

  bff = createBff({ upstreamOrigin, distDir: dist, sessionTtlSeconds: 3600 });
  appServer = createServer((req, res) => { void bff.handle(req, res); });
  appOrigin = await listen(appServer);
});

after(async () => {
  await new Promise((resolve) => appServer.close(resolve));
  await new Promise((resolve) => upstreamServer.close(resolve));
});

beforeEach(() => { calls = []; revoked = new Set(); });

const HEADERS = { "content-type": "application/json", "x-notebook-request": "1" };

async function login(password = PASSWORD) {
  const response = await fetch(`${appOrigin}/api/bff/session`, {
    method: "POST", headers: HEADERS,
    body: JSON.stringify({ username: "operator-b", password })
  });
  return response;
}

function cookieFrom(response) {
  const raw = response.headers.get("set-cookie") ?? "";
  return raw.split(";")[0];
}

async function withSession(path, init = {}) {
  const response = await login();
  const cookie = cookieFrom(response);
  return fetch(`${appOrigin}${path}`, {
    ...init, headers: { ...HEADERS, ...(init.headers ?? {}), cookie }
  });
}

describe("the session cookie", () => {
  it("is HttpOnly, host-only and SameSite=Strict", async () => {
    const response = await login();
    const raw = response.headers.get("set-cookie") ?? "";
    assert.match(raw, /HttpOnly/);
    assert.match(raw, /SameSite=Strict/);
    assert.match(raw, /Path=\//);
    assert.doesNotMatch(raw, /Domain=/i);
  });

  it("carries an opaque id, never the farm's bearer token", async () => {
    const response = await login();
    const raw = response.headers.get("set-cookie") ?? "";
    assert.ok(!raw.includes(TOKEN), "the bearer token must never reach the browser");
    const value = cookieFrom(response).split("=")[1];
    assert.ok(value.length >= 40, "the id is a 32-byte random value, not a counter");
    assert.ok(!/[0-9a-f]{40}/.test(value));
  });

  it("is different on every sign-in", async () => {
    const first = cookieFrom(await login());
    const second = cookieFrom(await login());
    assert.notEqual(first, second);
  });

  it("answers a wrong password with one message and no cookie", async () => {
    const response = await login("wrong-password-entirely");
    assert.equal(response.status, 401);
    assert.equal(response.headers.get("set-cookie"), null);
    const body = await response.json();
    assert.equal(body.detail, "credentials do not verify");
  });
});

describe("the session view", () => {
  it("reports the actor and every membership, in the contract's shape", async () => {
    const response = await withSession("/api/bff/session");
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.actor.id, "usr-operator-b");
    assert.equal(body.actor.role, "OPERATOR");
    assert.deepEqual(body.memberships, [{ farm: "farm-a", plot: "plot-1" },
                                        { farm: "farm-b", plot: "plot-9" }]);
    assert.equal(body.scope.farm, "farm-a");
    assert.equal(body.scope.global, false);
    assert.ok(body.expiresAtUtc);
  });

  it("refuses a request with no cookie", async () => {
    const response = await fetch(`${appOrigin}/api/bff/session`);
    assert.equal(response.status, 401);
  });

  it("refuses a cookie that was never issued", async () => {
    const response = await fetch(`${appOrigin}/api/bff/session`, {
      headers: { cookie: "fn_session=forged-value-that-no-session-owns" }
    });
    assert.equal(response.status, 401);
  });
});

describe("revocation bound to G01", () => {
  it("drops the local session and calls the farm's own logout", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    const out = await fetch(`${appOrigin}/api/bff/session`, {
      method: "DELETE", headers: { ...HEADERS, cookie }
    });
    assert.equal(out.status, 204);
    assert.match(out.headers.get("set-cookie") ?? "", /Max-Age=0/);
    assert.ok(calls.some((call) => call.method === "DELETE"
      && call.url === "/api/v1/g01/sessions/current"), "the farm must be told");
    const after = await fetch(`${appOrigin}/api/bff/session`, { headers: { cookie } });
    assert.equal(after.status, 401);
  });

  it("drops the local session when the farm says the session is gone", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    revoked.add(TOKEN);            // the farm revoked it out of band
    const response = await fetch(`${appOrigin}/api/bff/alerts?farm=farm-a`, {
      headers: { ...HEADERS, cookie }
    });
    assert.equal(response.status, 401);
    const again = await fetch(`${appOrigin}/api/bff/session`, { headers: { cookie } });
    assert.equal(again.status, 401, "the local session must not outlive the farm's verdict");
  });

  it("expires the session on its own clock", async () => {
    let moment = Date.now();
    const shortLived = createBff({ upstreamOrigin, distDir: dist, sessionTtlSeconds: 1,
                                   now: () => moment });
    const shortServer = createServer((req, res) => { void shortLived.handle(req, res); });
    const origin = await listen(shortServer);
    const response = await fetch(`${origin}/api/bff/session`, {
      method: "POST", headers: HEADERS,
      body: JSON.stringify({ username: "operator-b", password: PASSWORD })
    });
    const cookie = cookieFrom(response);
    moment += 2000;
    const expired = await fetch(`${origin}/api/bff/session`, { headers: { cookie } });
    assert.equal(expired.status, 401);
    await new Promise((resolve) => shortServer.close(resolve));
  });
});

describe("cross-origin and CSRF refusal, before any upstream call", () => {
  it("refuses a POST from another origin", async () => {
    const response = await fetch(`${appOrigin}/api/bff/session`, {
      method: "POST",
      headers: { ...HEADERS, origin: "https://attacker.example" },
      body: JSON.stringify({ username: "operator-b", password: PASSWORD })
    });
    assert.equal(response.status, 403);
    assert.equal(calls.length, 0, "the upstream must not be contacted");
  });

  it("refuses a POST without the notebook's own header", async () => {
    const response = await fetch(`${appOrigin}/api/bff/session`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ username: "operator-b", password: PASSWORD })
    });
    assert.equal(response.status, 403);
    assert.equal(calls.length, 0);
  });

  it("refuses a state-changing request that a browser marks cross-site", async () => {
    const response = await fetch(`${appOrigin}/api/bff/session`, {
      method: "POST",
      headers: { ...HEADERS, "sec-fetch-site": "cross-site" },
      body: JSON.stringify({ username: "operator-b", password: PASSWORD })
    });
    assert.equal(response.status, 403);
    assert.equal(calls.length, 0);
  });

  it("emits no CORS header on any answer", async () => {
    const response = await fetch(`${appOrigin}/api/bff/session`, {
      headers: { origin: appOrigin }
    });
    assert.equal(response.headers.get("access-control-allow-origin"), null);
  });

  it("refuses a Host it was not told about", async () => {
    // `fetch` will not let a script forge Host, so this control speaks HTTP directly --
    // which is exactly the situation the check exists for: a raw request with a foreign Host.
    const { request } = await import("node:http");
    const { port } = new URL(appOrigin);
    const status = await new Promise((resolve, reject) => {
      const call = request({ host: "127.0.0.1", port, path: "/api/bff/session",
                             headers: { host: "notebook.attacker.example" } },
        (response) => { response.resume(); resolve(response.statusCode); });
      call.on("error", reject);
      call.end();
    });
    assert.equal(status, 421);
  });
});

describe("the proxy refuses what it was not asked for", () => {
  it("answers 404 for /api/v1/** and calls nothing upstream", async () => {
    const response = await withSession("/api/v1/captures/requests");
    assert.equal(response.status, 404);
    // The sign-in itself makes two upstream calls (sessions, then me) and this request
    // must add none: a browser path outside the table never reaches the farm.
    assert.equal(calls.length, 2, "the proxy must not forward /api/v1/**");
  });

  it("answers 405 for a method a path does not declare", async () => {
    const response = await withSession("/api/bff/alerts", { method: "DELETE" });
    assert.equal(response.status, 405);
  });

  it("answers 400 for a query parameter it does not declare", async () => {
    const response = await withSession("/api/bff/captures/cap-1?farm=farm-a");
    assert.equal(response.status, 400);
  });

  it("refuses an oversized body", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    const response = await fetch(`${appOrigin}/api/bff/journeys`, {
      method: "POST", headers: { ...HEADERS, cookie },
      body: JSON.stringify({ padding: "x".repeat(80 * 1024) })
    });
    assert.equal(response.status, 413);
  });
});

describe("the proxy carries the session and forwards the scope", () => {
  it("sends the farm's bearer token upstream, never to the browser", async () => {
    const response = await withSession("/api/bff/capture-requests?farm=farm-a&plot=plot-1");
    assert.equal(response.status, 200);
    const upstreamCall = calls.find((call) => call.url.startsWith("/api/v1/captures/requests"));
    assert.equal(upstreamCall.auth, `Bearer ${TOKEN}`);
    assert.match(upstreamCall.url, /farm=farm-a/);
    const text = await response.text();
    assert.ok(!text.includes(TOKEN));
  });

  it("projects a capture request without its internal fields", async () => {
    const response = await withSession("/api/bff/capture-requests?farm=farm-a");
    const body = await response.json();
    assert.deepEqual(Object.keys(body.requests[0]).sort(),
      ["jobId", "requestId", "requestedAtUtc", "scope", "state"]);
  });

  it("projects an alert list and its summary", async () => {
    const list = await withSession("/api/bff/alerts?farm=farm-a&state=ACTIVE");
    const listBody = await list.json();
    assert.equal(listBody.alerts[0].alertId, "alr-1");
    assert.equal(listBody.alerts[0].state, "ACTIVE");
    const summary = await withSession("/api/bff/alerts/summary?farm=farm-a");
    assert.deepEqual((await summary.json()).counts, { ACTIVE: 2, ACKNOWLEDGED: 0,
                                                      RESOLVED: 0, MUTED: 0 });
  });

  it("acknowledges an alert through the farm's own route", async () => {
    const response = await withSession("/api/bff/alerts/alr-1/acknowledge", {
      method: "POST", body: JSON.stringify({ version: 3 })
    });
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.state, "ACKNOWLEDGED");
    assert.equal(body.version, 4);
  });

  it("uploads a frame as multipart without touching its bytes", async () => {
    const signedIn = await login();
    const cookie = cookieFrom(signedIn);
    const form = new FormData();
    form.set("file", new Blob([new Uint8Array([0xff, 0xd8, 0xff, 0xdb, 0x00, 0x01])],
      { type: "image/jpeg" }), "frame.jpg");
    form.set("farm", "farm-a");
    const response = await fetch(`${appOrigin}/api/bff/captures`, {
      method: "POST", headers: { "x-notebook-request": "1", cookie }, body: form
    });
    assert.equal(response.status, 201);
    const body = await response.json();
    assert.equal(body.captureId, "cap-1");
    const upstreamCall = calls.find((call) => call.method === "POST"
      && call.url === "/api/v1/captures");
    assert.match(upstreamCall.contentType, /^multipart\/form-data/);
  });

  it("passes the workflow's own refusal through as a refusal", async () => {
    const response = await withSession("/api/bff/journeys", {
      method: "POST",
      body: JSON.stringify({ environment: "open_field", scenario: "recommend_crop",
                             crop: "tomato", farm: "farm-a" })
    });
    assert.equal(response.status, 422);
    const body = await response.json();
    assert.equal(body.refusals[0].message,
      "recommend_crop must not supply a selected crop");
  });

  it("passes a real journey answer through with its provenance", async () => {
    const response = await withSession("/api/bff/journeys", {
      method: "POST",
      body: JSON.stringify({ environment: "open_field", scenario: "plant_selected_crop",
                             crop: "tomato", farm: "farm-a" })
    });
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.decision, "evaluated");
    assert.equal(body.provenance, "rule1_team_soil_analysis");
    assert.deepEqual(body.recommendations, [{ crop: "tomato", score: 0.81 }]);
    assert.deepEqual(body.refusals, []);
  });
});

describe("the application itself", () => {
  it("serves the shell for a real path, so a refresh works", async () => {
    const response = await fetch(`${appOrigin}/journeys`);
    assert.equal(response.status, 200);
    assert.match(await response.text(), /notebook/);
  });

  it("sets a content security policy that forbids third-party script", async () => {
    const response = await fetch(`${appOrigin}/`);
    const csp = response.headers.get("content-security-policy") ?? "";
    assert.match(csp, /default-src 'self'/);
    assert.match(csp, /frame-ancestors 'none'/);
    assert.doesNotMatch(csp, /unsafe-inline|unsafe-eval/);
  });
});
