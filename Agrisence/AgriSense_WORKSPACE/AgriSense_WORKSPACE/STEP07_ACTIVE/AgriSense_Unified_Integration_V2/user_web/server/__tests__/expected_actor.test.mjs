/**
 * UX-R8 — a page of one account never changes anything under another account.
 *
 * Two tabs share one cookie. The page says for whom it was drawn, and the bridge compares that with
 * the session of the cookie before it sends anything on. A real HTTP server stands in for the farm.
 */
import { after, before, beforeEach, describe, it } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createBff } from "../bff.mjs";

let farm; let web; let origin; let calls = []; let logged = []; let barred = false; let first; let second;
const listen = async (server) => { await new Promise((done) => server.listen(0, "127.0.0.1", done)); return `http://127.0.0.1:${server.address().port}`; };
const head = (extra = {}) => ({ "Content-Type": "application/json", "x-notebook-request": "1", Origin: origin, ...extra });
const signIn = async (username, extra = {}) => {
  const answer = await fetch(`${origin}/api/bff/session`, { method: "POST", headers: head(extra), body: JSON.stringify({ username, password: "pw-throwaway-2026" }) });
  assert.equal(answer.status, 200);
  return answer.headers.get("set-cookie").split(";")[0];
};
const send = (method, path, cookie, expected, body = "{}") => fetch(`${origin}${path}`, { method, headers: head({ cookie, ...(expected ? { "x-notebook-expected-actor": expected } : {}) }), body });

/** Every request of the bridge's own table that is not a read, except signing in. */
const WRITES = [...readFileSync(new URL("../bff.mjs", import.meta.url), "utf8").matchAll(/\{ method: "(POST|PUT|PATCH|DELETE)", pattern: \/\^(.+?)\$\//g)]
  .map(([, method, pattern]) => [method, pattern.replaceAll("\\/", "/").replaceAll("([^/]+)", "x-1")]).filter(([method, path]) => !(method === "POST" && path === "/api/bff/session"));

before(async () => {
  const dist = mkdtempSync(join(tmpdir(), "notebook-actor-dist-")); writeFileSync(join(dist, "index.html"), "<!doctype html>");
  farm = createServer(async (req, res) => {
    let body = ""; for await (const chunk of req) body += chunk;
    const json = (status, value) => { res.writeHead(status, { "Content-Type": "application/json" }); res.end(JSON.stringify(value)); };
    const who = /^Bearer token-(\w+)-/.exec(req.headers.authorization ?? "")?.[1] ?? null;
    calls.push({ line: `${req.method} ${req.url}`, who });
    if (req.url === "/api/v1/g01/sessions") return json(200, { session_token: `token-${JSON.parse(body).username}-aaaaaaaaaaaaaaaaaaaa` });
    if (barred) return json(403, { detail: "no active membership for this session" });
    if (req.url === "/api/v1/g01/sessions/current") return json(200, { revoked: true });
    if (req.url === "/api/v1/g01/me") return json(200, { user_id: `usr-${who}`, memberships: [{ farm: "farm-a", plot: "plot-1", role: "OWNER" }] });
    if (req.url === "/api/v1/alerts/a-1/acknowledge" || req.url.includes("/transitions")) return json(200, { operation: { operation_id: "sim-1", status: "awaiting_confirmation", version: 3 } });
    if (req.url.startsWith("/api/v1/pump-simulation/operations/sim-1")) return json(200, { operation: { operation_id: "sim-1", status: "simulated_running", version: 2 } });
    return json(404, {});
  });
  const upstreamOrigin = await listen(farm);
  const bff = createBff({ upstreamOrigin, distDir: dist, sessionTtlSeconds: 3600, logger: (event, detail) => logged.push(JSON.stringify({ event, ...detail })) });
  web = createServer((req, res) => { void bff.handle(req, res); });
  origin = await listen(web);
});
after(async () => { await new Promise((done) => web.close(done)); await new Promise((done) => farm.close(done)); });
beforeEach(async () => { barred = false; first = await signIn("first"); second = await signIn("second"); calls = []; logged = []; });

describe("a request from a page of another account", () => {
  it("covers every request that can change something", () => { assert.ok(WRITES.length >= 24, String(WRITES.length)); });

  for (const [method, path] of WRITES) {
    it(`${method} ${path} is refused before the farm hears of it`, async () => {
      const answer = await send(method, path, second, "usr-first");
      assert.equal(answer.status, 409);
      assert.equal((await answer.json()).code, "ACTOR_CHANGED");
      assert.equal(answer.headers.get("x-notebook-actor"), "usr-second");
      assert.equal(answer.headers.get("set-cookie"), null);
      assert.deepEqual(calls, []);
    });
  }

  it("does not end or change the session that is there now", async () => {
    await send("DELETE", "/api/bff/session", second, "usr-first");
    assert.equal((await fetch(`${origin}/api/bff/session`, { headers: head({ cookie: second }) })).status, 200);
  });

  it("writes no account name and no key into the log", async () => {
    await send("POST", "/api/bff/irrigation/simulation", second, "usr-first");
    assert.deepEqual(logged, [JSON.stringify({ event: "session.other_account" })]);
  });
});

describe("what stays as it was", () => {
  const step = (cookie, expected) => send("POST", "/api/bff/irrigation/simulation/transition", cookie, expected,
    JSON.stringify({ farm: "farm-a", plot: "plot-1", operationId: "sim-1", eventType: "stop", tankLevelPct: 80 }));
  it("lets the page of the signed-in account through, with that account's own key", async () => {
    assert.equal((await step(second, "usr-second")).status, 200);
    assert.ok(calls.some((call) => call.line.includes("/transitions")) && calls.every((call) => call.who === "second"));
  });
  it("grants nothing: the farm still refuses what the account may not do", async () => {
    barred = true;
    assert.equal((await step(second, "usr-second")).status, 403);
    assert.equal(calls.every((call) => call.who === "second"), true);
  });
  it("cannot be used to act as the named account", async () => {
    await step(second, "usr-first"); await step(first, "usr-first");
    assert.ok(calls.length > 0 && calls.every((call) => call.who === "first"));
  });
  it("answers a request without a session as before, whatever it names", async () => {
    assert.equal((await step("none=1", "usr-first")).status, 401);
    assert.deepEqual(calls, []);
  });
  it("lets a person sign in over another account, and reads are told apart by their answer", async () => {
    await signIn("second", { cookie: first, "x-notebook-expected-actor": "usr-first" });
    const read = await fetch(`${origin}/api/bff/session`, { headers: head({ cookie: second, "x-notebook-expected-actor": "usr-first" }) });
    assert.equal(read.status, 200); assert.equal(read.headers.get("x-notebook-actor"), "usr-second");
  });
  it("still asks for the notebook's own header first", async () => {
    const answer = await fetch(`${origin}/api/bff/irrigation/simulation`, { method: "POST", headers: { cookie: second, Origin: origin, "x-notebook-expected-actor": "usr-second" }, body: "{}" });
    assert.equal(answer.status, 403); assert.deepEqual(calls, []);
  });
});

describe("signing out of an account whose last place was taken away", () => {
  it("ends the notebook's session: cookie cleared, session dropped, old cookie useless, and the farm was asked once", async () => {
    barred = true;
    const answer = await send("DELETE", "/api/bff/session", first, "usr-first");
    assert.equal(answer.status, 204);
    const cookie = answer.headers.get("set-cookie");
    assert.match(cookie, /^[^=;]+=;/); assert.match(cookie, /Max-Age=0/); assert.match(cookie, /HttpOnly/); assert.match(cookie, /SameSite=Strict/);
    // The farm said 403, so its own record of the key was not ended here. Only the notebook's copy is gone.
    assert.deepEqual(calls, [{ line: "DELETE /api/v1/g01/sessions/current", who: "first" }]);
    calls = []; barred = false; // even if the place comes back, the old cookie opens nothing
    for (const [method, path] of [["GET", "/api/bff/session"], ["GET", "/api/bff/context"], ["GET", "/api/bff/farms"], ["POST", "/api/bff/irrigation/simulation"]]) {
      assert.equal((await fetch(`${origin}${path}`, { method, headers: head({ cookie: first }), ...(method === "POST" ? { body: "{}" } : {}) })).status, 401, path);
    }
    assert.deepEqual(calls, []);
    assert.equal(logged.some((line) => /usr-|token-/.test(line)), false);
    // Somebody else's session in the same bridge is not touched.
    assert.equal((await fetch(`${origin}/api/bff/session`, { headers: head({ cookie: second }) })).status, 200);
  });
  it("works for a page that never learned who it is", async () => {
    barred = true;
    assert.equal((await send("DELETE", "/api/bff/session", first, null)).status, 204);
    assert.equal((await fetch(`${origin}/api/bff/session`, { headers: head({ cookie: first }) })).status, 401);
  });
});
