#!/usr/bin/env node
/**
 * Dependency-free static server for the engineering studio.
 *
 * Usage:  node serve.mjs [port]      (default 8080, or PORT env)
 *
 * Security posture (P3-03A, tightened in P3-03AB-R1):
 *   - binds to loopback only; there is no public-bind escape hatch, because an
 *     environment variable is not separate authorization;
 *   - validates the raw request target BEFORE any URL normalisation, so encoded
 *     traversal survives long enough to be recognised and refused;
 *   - denies dotfiles and hidden path components, raw and encoded traversal,
 *     double-encoded sequences, ambiguous separators, malformed percent
 *     encoding, null bytes and control characters;
 *   - resolves symlinks and refuses anything that escapes the served root;
 *   - serves an explicit allowlist (index.html, assets/, src/) instead of "any
 *     file that happens to exist inside this directory";
 *   - answers malformed or prohibited paths with controlled 4xx responses and
 *     never echoes filesystem paths.
 *
 * GC-M4-B05: same-origin backend proxy.
 *   - `/api/**` is forwarded to AGRISENSE_API_ORIGIN when that origin is configured;
 *     when it is not, the proxy answers 503 and never substitutes fixtures;
 *   - the operator session is attached server-side from AGRISENSE_SESSION_FILE or
 *     AGRISENSE_SESSION_TOKEN, so no credential ever reaches browser code;
 *   - the trusted-adapter credential is attached only for the three routes G01
 *     classifies as TRUSTED_INTERNAL_ENFORCED (reading ingestion/clearance), and only
 *     when AGRISENCE_TRUSTED_ADAPTER_TOKEN is configured;
 *   - `/api/v1/__gui/session` reports only booleans, never a token.
 */

import http from "node:http";
import fs from "node:fs";
import fsp from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { checkSameOrigin, classifyRequest, parseUpstreamOrigin } from "./lib/proxy_policy.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = HERE;
const DEFAULT_HOST = "127.0.0.1";
const LOOPBACK_HOSTS = new Set(["127.0.0.1", "127.0.0.2", "::1", "localhost"]);
const PORT = Number(process.env.PORT ?? process.argv[2] ?? 8080);

/* ---------------- backend proxy configuration (GC-M4-B05) ---------------- */
const API_ORIGIN = (process.env.AGRISENSE_API_ORIGIN ?? "").trim().replace(/\/$/, "");
const SESSION_FILE = (process.env.AGRISENSE_SESSION_FILE ?? "").trim();
const SESSION_ENV = (process.env.AGRISENSE_SESSION_TOKEN ?? "").trim();
const ADAPTER_TOKEN = (process.env.AGRISENCE_TRUSTED_ADAPTER_TOKEN ?? "").trim();
const MAX_PROXY_BYTES = 8 * 1024 * 1024;

/* GC-M4-B05-S01-R1 (R1.1): the egress decision lives in ./lib/proxy_policy.mjs and is
 * evaluated *before* any socket is opened. The list of adapter routes, the method/path
 * allowlist, the query allowlist and the loopback rules are all declared there, so the
 * proxy has no second, softer opinion. */
const UPSTREAM = parseUpstreamOrigin(API_ORIGIN);

function readSessionToken() {
  try {
    if (SESSION_ENV) return SESSION_ENV;
    if (!SESSION_FILE) return "";
    const stat = fs.statSync(SESSION_FILE);
    if (!stat.isFile() || (stat.mode & 0o077) !== 0) return "";
    const parsed = JSON.parse(fs.readFileSync(SESSION_FILE, "utf8"));
    return typeof parsed?.session_token === "string" ? parsed.session_token : "";
  } catch {
    return "";
  }
}

function jsonResponse(res, status, payload) {
  const body = JSON.stringify(payload);
  res.writeHead(status, {
    "content-type": "application/json; charset=utf-8",
    "content-length": String(Buffer.byteLength(body)),
    "cache-control": "no-store"
  });
  res.end(body);
}

async function proxySession(res) {
  const token = readSessionToken();
  if (!UPSTREAM.ok) {
    // R1.1: an origin that is *configured but refused* (remote host, https, embedded
    // credentials, a path) reports the refusal instead of pretending to be unconfigured.
    const unset = UPSTREAM.code === "PROXY_UPSTREAM_UNCONFIGURED";
    jsonResponse(res, 200, {
      configured: false, authenticated: false,
      backend: unset ? "unconfigured" : "refused",
      adapterConfigured: Boolean(ADAPTER_TOKEN), enrolledHardware: false, actionsEnabled: false,
      refusal: unset ? null : UPSTREAM.code,
      reason: unset
        ? "AGRISENSE_API_ORIGIN is not set; start the studio with the local launcher or set the origin."
        : UPSTREAM.detail
    });
    return;
  }
  if (!token) {
    jsonResponse(res, 200, {
      configured: true, authenticated: false, backend: "unknown",
      adapterConfigured: Boolean(ADAPTER_TOKEN), enrolledHardware: false, actionsEnabled: false,
      reason: "the proxy holds no verified session; provision a local account and pass its session file"
    });
    return;
  }
  let backend = "down";
  let identity = null;
  try {
    const health = await fetch(`${UPSTREAM.origin}/api/v1/health`, { headers: { accept: "application/json" } });
    backend = health.ok ? "up" : "down";
    const me = await fetch(`${UPSTREAM.origin}/api/v1/g01/me`, {
      headers: { accept: "application/json", authorization: `Bearer ${token}` }
    });
    if (me.ok) identity = await me.json();
  } catch {
    backend = "down";
  }
  jsonResponse(res, 200, {
    configured: true,
    authenticated: Boolean(identity),
    backend,
    adapterConfigured: Boolean(ADAPTER_TOKEN),
    enrolledHardware: false,
    actionsEnabled: Boolean(identity) && Boolean(ADAPTER_TOKEN),
    roles: identity?.roles ?? null,
    memberships: (identity?.memberships ?? []).map((entry) => ({ farm: entry.farm, plot: entry.plot, role: entry.role })),
    reason: identity ? null : "the session is absent, expired or revoked"
  });
}

/**
 * Answer a refusal without opening a socket. `forwarded: false` is not decoration: it is the
 * statement the negative controls assert, and it is true by construction because this
 * function is only ever reached before a `fetch` call.
 */
function refuseProxy(res, decision) {
  jsonResponse(res, decision.status, {
    detail: decision.detail,
    refused: decision.code,
    forwarded: false,
    fallback: "none"
  });
}

async function proxyApi(req, res, rawUrl) {
  // R1.1: one decision, taken before anything else. It covers the method, the browser
  // origin, the upstream origin, the canonical form of the target, the route allowlist and
  // the query allowlist. A refusal here cannot have contacted the backend.
  const decision = classifyRequest({
    method: req.method,
    rawUrl,
    hostHeader: req.headers.host,
    originHeader: req.headers.origin,
    secFetchSite: req.headers["sec-fetch-site"],
    listenerPort: PORT,
    upstreamOrigin: API_ORIGIN
  });
  if (!decision.ok) {
    refuseProxy(res, decision);
    return;
  }

  const token = readSessionToken();
  const headers = { accept: req.headers.accept ?? "application/json" };
  if (req.headers["content-type"]) headers["content-type"] = req.headers["content-type"];
  if (token) headers.authorization = `Bearer ${token}`;
  if (decision.adapter) {
    if (!ADAPTER_TOKEN) {
      jsonResponse(res, 503, {
        detail: "this studio has no trusted-adapter credential configured, so reading ingestion is refused here",
        refused: "PROXY_ADAPTER_CREDENTIAL_ABSENT",
        forwarded: false
      });
      return;
    }
    headers["x-agrisence-trusted-adapter-token"] = ADAPTER_TOKEN;
  }
  const init = { method: decision.method, headers, redirect: "manual" };
  if (!["GET", "HEAD"].includes(decision.method)) {
    const chunks = [];
    let size = 0;
    for await (const chunk of req) {
      size += chunk.length;
      if (size > MAX_PROXY_BYTES) {
        jsonResponse(res, 413, { detail: "request body too large for the studio proxy" });
        return;
      }
      chunks.push(chunk);
    }
    init.body = Buffer.concat(chunks);
  }
  try {
    const upstream = await fetch(decision.target, init);
    const buffer = Buffer.from(await upstream.arrayBuffer());
    res.writeHead(upstream.status, {
      "content-type": upstream.headers.get("content-type") ?? "application/json",
      "content-length": String(buffer.length),
      "cache-control": "no-store",
      "x-content-type-options": "nosniff"
    });
    res.end(buffer);
  } catch (error) {
    jsonResponse(res, 502, {
      detail: `backend unreachable at ${decision.origin}: ${error?.message ?? error}`,
      fallback: "none"
    });
  }
}

const DEFAULT_DENIED = new Set([
  "node_modules", "__pycache__", ".git", ".hg", ".svn", ".cache", ".arena", "config"
]);

/** Names that must never be served even when a symlink points at them. */
const PRIVATE_NAMES = new Set([
  ".env", ".env.local", ".env.production", ".npmrc", ".netrc", ".git-credentials",
  "credentials.json", "secrets.json", "private.key", "id_rsa", "id_ed25519"
]);

/** Explicit admission rules: these entries, and no others, are servable. */
const SERVED_ENTRIES = new Set(["index.html"]);
const SERVED_ROOTS = new Set(["assets", "src"]);
const SERVED_EXTENSIONS = new Set([
  ".html", ".htm", ".js", ".mjs", ".css", ".json", ".svg", ".png", ".jpg",
  ".jpeg", ".webp", ".ico", ".txt", ".map"
]);

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".ico": "image/x-icon"
};

class HttpError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

/**
 * Loopback only. ALLOW_NON_LOOPBACK was removed deliberately: an environment
 * variable is not separate authorization, so a non-loopback request fails
 * unconditionally instead of being negotiated.
 */
function resolveHost() {
  const requested = process.env.HOST ?? DEFAULT_HOST;
  if (LOOPBACK_HOSTS.has(requested)) return requested;
  throw new Error(
    `refusing to bind ${requested}: this server is loopback-only and exposes no public listener`
  );
}

const HOST = resolveHost();

function decodeSegment(segment) {
  try {
    return decodeURIComponent(segment);
  } catch {
    throw new HttpError(400, "Malformed percent encoding");
  }
}

/**
 * Validate the raw request target before URL parsing normalises it away.
 * Returns the decoded pathname (still starting with "/") and the raw query.
 */
function validateRawTarget(rawTarget) {
  if (typeof rawTarget !== "string" || rawTarget.length === 0) {
    throw new HttpError(400, "Missing request target");
  }
  if (/[\u0000-\u001f\u007f]/.test(rawTarget)) {
    throw new HttpError(400, "Control characters are not permitted in a request target");
  }
  if (rawTarget.includes("\\")) {
    throw new HttpError(400, "Backslash separators are not permitted");
  }

  const hashIndex = rawTarget.indexOf("#");
  const withoutFragment = hashIndex === -1 ? rawTarget : rawTarget.slice(0, hashIndex);
  const queryIndex = withoutFragment.indexOf("?");
  const rawPath = queryIndex === -1 ? withoutFragment : withoutFragment.slice(0, queryIndex);
  const query = queryIndex === -1 ? "" : withoutFragment.slice(queryIndex + 1);

  if (!rawPath.startsWith("/")) throw new HttpError(400, "Request target must be an absolute path");

  const segments = rawPath.split("/");
  for (const rawSegment of segments) {
    if (rawSegment === "") continue;
    if (/%25/i.test(rawSegment)) {
      throw new HttpError(400, "Double-encoded path segments are not permitted");
    }
    const decoded = decodeSegment(rawSegment);
    if (decoded === "." || decoded === "..") {
      throw new HttpError(400, "Traversal segments are not permitted");
    }
    if (/[\u0000-\u001f\u007f]/.test(decoded)) {
      throw new HttpError(400, "Control characters are not permitted in path segments");
    }
    if (decoded.includes("/") || decoded.includes("\\")) {
      throw new HttpError(400, "Encoded separators are not permitted");
    }
    if (decoded.startsWith(".")) {
      throw new HttpError(404, "Hidden files and directories are not served");
    }
    if (DEFAULT_DENIED.has(decoded)) {
      throw new HttpError(404, "This path is not part of the standalone UI");
    }
  }

  const decodedPath = segments.map((segment) => (segment === "" ? "" : decodeSegment(segment))).join("/");
  return { pathname: decodedPath, query };
}

/** Explicit allowlist: the standalone UI assets, not "anything under the root". */
function isServable(relativePath) {
  const normalized = path.posix.normalize(relativePath).replace(/^\/+/, "");
  if (normalized === "" || normalized === ".") return true;
  if (SERVED_ENTRIES.has(normalized)) return true;
  const [root] = normalized.split("/");
  if (!SERVED_ROOTS.has(root) || normalized.split("/").length < 2) return false;
  const extension = path.posix.extname(normalized).toLowerCase();
  return SERVED_EXTENSIONS.has(extension);
}

function hasHiddenSegment(relativePath) {
  return relativePath.split("/").some((segment) => segment.startsWith("."));
}

function isPrivateRelative(relativePath) {
  if (hasHiddenSegment(relativePath)) return true;
  const segments = relativePath.split("/");
  if (segments.some((segment) => DEFAULT_DENIED.has(segment))) return true;
  const base = segments[segments.length - 1] ?? "";
  if (PRIVATE_NAMES.has(base)) return true;
  if (base.startsWith(".env")) return true;
  if (/(^|\.)(pem|key|p12|pfx)$/i.test(base)) return true;
  return false;
}

async function resolveServable(decodedPath) {
  const relative = decodedPath.replace(/^\/+/, "");
  const normalized = path.posix.normalize(relative);
  if (normalized.startsWith("../") || normalized === ".." || normalized.includes("/../")) {
    return { kind: "outside" };
  }
  if (!isServable(normalized)) return { kind: "not_allowed" };
  const candidate = path.resolve(ROOT, normalized);
  if (candidate !== ROOT && !candidate.startsWith(ROOT + path.sep)) return { kind: "outside" };
  try {
    const real = await fsp.realpath(candidate);
    if (real !== ROOT && !real.startsWith(ROOT + path.sep)) return { kind: "outside" };
    // Re-apply the admission rules to the *resolved* path: a symlink alias must
    // not smuggle in a hidden file, private configuration or a non-servable
    // file that lives inside the root.
    const resolvedRelative = path.relative(ROOT, real).split(path.sep).join("/");
    if (isPrivateRelative(resolvedRelative)) return { kind: "private" };
    if (!isServable(resolvedRelative)) return { kind: "not_allowed" };
    return { kind: "ok", path: real };
  } catch {
    return { kind: "missing" };
  }
}

function send(res, status, headers, body) {
  res.writeHead(status, headers);
  res.end(body);
}

function plain(message, extra = {}) {
  return { "content-type": "text/plain; charset=utf-8", ...extra };
}

const server = http.createServer(async (req, res) => {
  try {
    const rawTarget = req.url ?? "";
    const [rawPath] = rawTarget.split("?");
    if (rawPath === "/api/v1/__gui/session") {
      // R1.1: even the shell's own status route is same-origin only. It reports no token,
      // but it does report whether the proxy holds one, which is not public information.
      const sameOrigin = checkSameOrigin({
        hostHeader: req.headers.host,
        originHeader: req.headers.origin,
        secFetchSite: req.headers["sec-fetch-site"],
        listenerPort: PORT
      });
      if (!sameOrigin.ok) {
        refuseProxy(res, sameOrigin);
        return;
      }
      await proxySession(res);
      return;
    }
    if (rawPath === "/api" || rawPath.startsWith("/api/")) {
      await proxyApi(req, res, rawTarget);
      return;
    }
    if (req.method !== "GET" && req.method !== "HEAD") {
      send(res, 405, plain("Method Not Allowed\n", { allow: "GET, HEAD" }), "Method Not Allowed\n");
      return;
    }

    const { pathname } = validateRawTarget(req.url ?? "");
    const relative = pathname === "/" ? "index.html" : pathname.replace(/^\/+/, "");
    const resolved = await resolveServable(relative);

    if (resolved.kind === "outside") {
      send(res, 403, plain("Forbidden\n"), "Forbidden\n");
      return;
    }
    if (resolved.kind === "not_allowed" || resolved.kind === "private") {
      send(res, 404, plain("Not Found\n"), "Not Found\n");
      return;
    }

    let stat = null;
    try { stat = await fsp.stat(resolved.path); } catch { stat = null; }
    if (!stat || !stat.isFile()) {
      send(res, 404, plain("Not Found\n"), "Not Found\n");
      return;
    }

    const headers = {
      "content-type": MIME[path.extname(resolved.path).toLowerCase()] ?? "application/octet-stream",
      "content-length": String(stat.size),
      "x-content-type-options": "nosniff",
      "referrer-policy": "no-referrer",
      "cross-origin-resource-policy": "same-origin",
      // Local engineering studio: source changes must take effect on reload. Caching a
      // module for a minute silently served a stale shell during qualification, which is
      // exactly the kind of "it works on my machine" gap this build refuses.
      "cache-control": /\.(png|jpe?g|webp|ico|svg)$/i.test(resolved.path) ? "public, max-age=300" : "no-store"
    };
    if (req.method === "HEAD") {
      res.writeHead(200, headers);
      res.end();
      return;
    }
    const body = await fsp.readFile(resolved.path);
    send(res, 200, headers, body);
  } catch (error) {
    if (error instanceof HttpError) {
      send(res, error.status, plain(`${error.message}\n`), `${error.message}\n`);
      return;
    }
    send(res, 400, plain(400, "Bad Request\n"), "Bad Request\n");
  }
});

try {
  server.listen(PORT, HOST, () => {
    console.log(`AgriSense engineering studio listening on http://${HOST}:${PORT}`);
    console.log(`Serving ${ROOT}`);
  });
} catch (error) {
  console.error(`failed to start: ${error.message}`);
  process.exit(1);
}

for (const sig of ["SIGINT", "SIGTERM"]) {
  process.on(sig, () => server.close(() => process.exit(0)));
}

export { server, ROOT, HOST, PORT };
