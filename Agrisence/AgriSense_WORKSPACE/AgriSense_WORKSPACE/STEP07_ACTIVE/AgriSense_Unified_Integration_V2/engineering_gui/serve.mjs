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
 */

import http from "node:http";
import fs from "node:fs";
import fsp from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = HERE;
const DEFAULT_HOST = "127.0.0.1";
const LOOPBACK_HOSTS = new Set(["127.0.0.1", "127.0.0.2", "::1", "localhost"]);
const PORT = Number(process.env.PORT ?? process.argv[2] ?? 8080);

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
      "cache-control": path.basename(resolved.path) === "index.html" ? "no-store" : "public, max-age=60"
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
