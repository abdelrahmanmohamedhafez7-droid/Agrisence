/**
 * UX-CP05-A — accounts and the team, as the notebook's own boundary handles them.
 *
 * The upstream here is a real HTTP server that records every request it receives, so each
 * control below observes what actually crossed the boundary: which scope was asked for, what
 * the enrolment payload contained, and what the BFF handed back to the browser afterwards.
 */
import { after, before, beforeEach, describe, it } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { mkdtempSync, writeFileSync, mkdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createBff } from "../bff.mjs";

const PASSWORD = "pw-team-owner-2026";
const TOKEN = "upstream-token-team-aaaaaaaaaaaaaa";

let upstreamServer;
let upstreamOrigin;
let appServer;
let appOrigin;
let dist;
let calls = [];
let revoked = new Set();
let createAnswer = null;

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
  dist = mkdtempSync(join(tmpdir(), "notebook-team-dist-"));
  writeFileSync(join(dist, "index.html"), "<!doctype html><title>notebook</title>");
  mkdirSync(join(dist, "assets"));
  writeFileSync(join(dist, "assets", "app.js"), "console.log(1)");

  upstreamServer = createServer(async (req, res) => {
    const chunks = [];
    for await (const chunk of req) chunks.push(chunk);
    const body = Buffer.concat(chunks).toString("utf8");
    calls.push({ method: req.method, url: req.url, body });

    if (req.method === "POST" && req.url === "/api/v1/g01/sessions") {
      const parsed = JSON.parse(body || "{}");
      if (parsed.username === "owner-house" && parsed.password === PASSWORD) {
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
        user_id: "usr-owner-house", session_id: "s-team", roles: ["OWNER"],
        memberships: [{ farm: "farm-a", plot: "plot-1", role: "OWNER" }]
      });
    }
    if (req.method === "GET" && req.url === "/api/v1/g01/users?farm=farm-a&plot=plot-1") {
      return json(res, 200, {
        count: 2,
        scope: { farm: "farm-a", plot: "plot-1" },
        memberships: [
          { membership_id: "mem-1", user_id: "usr-owner-house", username: "owner-house",
            display_name: "House owner", farm: "farm-a", plot: "plot-1", role: "OWNER",
            granted_at: 1700000000, granted_by: "usr-root", revoked_at: null,
            deactivated_at: null },
          { membership_id: "mem-2", user_id: "usr-field-op", username: "field-op",
            display_name: null, farm: "farm-a", plot: "plot-1", role: "OPERATOR",
            granted_at: 1700000100, granted_by: "usr-owner-house", revoked_at: null,
            deactivated_at: null }
        ]
      });
    }
    if (req.method === "GET" && req.url === "/api/v1/g01/users?farm=farm-b&plot=plot-9") {
      return json(res, 403, { detail: "this farm and plot are not yours to administer" });
    }
    if (req.method === "POST" && req.url === "/api/v1/g01/users") {
      const parsed = JSON.parse(body || "{}");
      if (createAnswer) return json(res, createAnswer.status, createAnswer.body);
      if (parsed.role === "OWNER" && parsed.username !== "second-owner") {
        return json(res, 403, { detail: "the caller may not grant this role" });
      }
      if (String(parsed.password ?? "").length < 12) {
        return json(res, 422, { detail: "password must be at least 12 characters" });
      }
      return json(res, 200, { user_id: "usr-new", membership_id: "mem-new",
                              username: parsed.username, farm: parsed.farm,
                              plot: parsed.plot ?? null, role: parsed.role });
    }
    return json(res, 404, { detail: "no such route in this upstream" });
  });
  upstreamOrigin = await listen(upstreamServer);

  const bff = createBff({ upstreamOrigin, distDir: dist, sessionTtlSeconds: 3600 });
  appServer = createServer((req, res) => { void bff.handle(req, res); });
  appOrigin = await listen(appServer);
});

after(async () => {
  await new Promise((resolve) => appServer.close(resolve));
  await new Promise((resolve) => upstreamServer.close(resolve));
});

async function signIn() {
  const response = await fetch(`${appOrigin}/api/bff/session`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "x-notebook-request": "1",
               Origin: appOrigin },
    body: JSON.stringify({ username: "owner-house", password: PASSWORD })
  });
  const header = response.headers.get("set-cookie") ?? "";
  return header.split(";")[0];
}

describe("the team of one scope (UX-CP05-A)", () => {
  let cookie;

  beforeEach(async () => {
    createAnswer = null;
    cookie = await signIn();
    calls.length = 0;
  });

  it("lists the members the farm reports, without a verifier or a session", async () => {
    const response = await fetch(`${appOrigin}/api/bff/team?farm=farm-a&plot=plot-1`,
      { headers: { cookie, Origin: appOrigin } });
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.count, 2);
    assert.deepEqual(body.scope, { farm: "farm-a", plot: "plot-1" });
    assert.equal(body.memberships[1].username, "field-op");
    assert.equal(body.memberships[1].role, "OPERATOR");
    assert.equal(body.memberships[1].grantedBy, "usr-owner-house");
    for (const row of body.memberships) {
      assert.equal("verifier" in row, false);
      assert.equal("sessionId" in row, false);
      assert.equal("password" in row, false);
    }
  });

  it("asks the farm nothing when the page names no concrete scope", async () => {
    for (const path of ["/api/bff/team", "/api/bff/team?farm=*"]) {
      const response = await fetch(`${appOrigin}${path}`, { headers: { cookie, Origin: appOrigin } });
      assert.equal(response.status, 400);
      assert.match((await response.json()).detail, /concrete farm/);
    }
    assert.equal(calls.some((call) => call.url.includes("/g01/users")), false);
  });

  it("passes the farm's refusal of a foreign scope through unchanged", async () => {
    const response = await fetch(`${appOrigin}/api/bff/team?farm=farm-b&plot=plot-9`,
      { headers: { cookie, Origin: appOrigin } });
    assert.equal(response.status, 403);
    assert.match((await response.json()).detail, /not yours to administer/);
  });

  it("creates an account through the farm's own enrolment authority", async () => {
    const response = await fetch(`${appOrigin}/api/bff/team/accounts`, {
      method: "POST",
      headers: { cookie, "x-notebook-request": "1", Origin: appOrigin,
                 "Content-Type": "application/json" },
      body: JSON.stringify({ username: "field-op-2", password: "pw-field-op-two-2026",
                             role: "operator", farm: "farm-a", plot: "plot-1" })
    });
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.username, "field-op-2");
    assert.equal(body.role, "OPERATOR");
    assert.match(body.note, /never stored by this notebook/);

    const sent = calls.find((call) => call.method === "POST" && call.url === "/api/v1/g01/users");
    assert.ok(sent, "the creation must reach the farm's enrolment route");
    const payload = JSON.parse(sent.body);
    assert.deepEqual(Object.keys(payload).sort(), ["farm", "password", "plot", "role", "username"]);
    assert.equal(payload.role, "OPERATOR");
    assert.equal("user_id" in payload, false);
  });

  it("carries the farm's refusal of a role the caller may not grant", async () => {
    const response = await fetch(`${appOrigin}/api/bff/team/accounts`, {
      method: "POST",
      headers: { cookie, "x-notebook-request": "1", Origin: appOrigin,
                 "Content-Type": "application/json" },
      body: JSON.stringify({ username: "sneaky", password: "pw-sneaky-owner-2026",
                             role: "OWNER", farm: "farm-a" })
    });
    assert.equal(response.status, 403);
    assert.match((await response.json()).detail, /may not grant this role/);
  });

  it("refuses an account that names no farm, or a role outside the three", async () => {
    for (const payload of [
      { username: "x", password: "pw-xxxxxxxxxxxx-2026", role: "OPERATOR", farm: "*" },
      { username: "x", password: "pw-xxxxxxxxxxxx-2026", role: "SUPERUSER", farm: "farm-a" },
      { username: "", password: "pw-xxxxxxxxxxxx-2026", role: "OPERATOR", farm: "farm-a" },
      { username: "x", password: "", role: "OPERATOR", farm: "farm-a" }
    ]) {
      const response = await fetch(`${appOrigin}/api/bff/team/accounts`, {
        method: "POST",
        headers: { cookie, "x-notebook-request": "1", Origin: appOrigin,
                   "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      assert.equal(response.status, 422);
    }
    assert.equal(calls.some((call) => call.method === "POST" && call.url === "/api/v1/g01/users"),
                 false);
  });

  it("never invents a member when the farm's answer is an outage", async () => {
    createAnswer = { status: 503, body: { detail: "the authority is unavailable" } };
    const response = await fetch(`${appOrigin}/api/bff/team/accounts`, {
      method: "POST",
      headers: { cookie, "x-notebook-request": "1", Origin: appOrigin,
                 "Content-Type": "application/json" },
      body: JSON.stringify({ username: "field-op-3", password: "pw-field-op-three-2026",
                             role: "OPERATOR", farm: "farm-a" })
    });
    assert.equal(response.status, 503);
    assert.equal((await response.json()).username, undefined);
  });

  it("asks for nothing at all without a session", async () => {
    const listing = await fetch(`${appOrigin}/api/bff/team?farm=farm-a&plot=plot-1`,
      { headers: { Origin: appOrigin } });
    assert.equal(listing.status, 401);
    const creation = await fetch(`${appOrigin}/api/bff/team/accounts`, {
      method: "POST",
      headers: { "x-notebook-request": "1", Origin: appOrigin,
                 "Content-Type": "application/json" },
      body: JSON.stringify({ username: "x", password: "pw-xxxxxxxxxxxx-2026",
                             role: "OPERATOR", farm: "farm-a" })
    });
    assert.equal(creation.status, 401);
    assert.equal(calls.some((call) => call.url.includes("/g01/users")), false);
  });
});
