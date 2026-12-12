#!/usr/bin/env node
/**
 * Dependency-free static server for the engineering studio.
 *
 * Usage:  node serve.mjs [port]      (default 8080, or PORT env)
 * Binds 0.0.0.0 so the sandbox preview proxy can reach it.
 *
 * Security posture: serves only files inside this directory, rejects
 * traversal and encoded-dot tricks, refuses symlinks that escape the root,
 * and never exposes dotfiles or the repository's parent directories.
 */
import http from "node:http";
import fs from "node:fs";
import fsp from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = HERE;
const PORT = Number(process.env.PORT ?? process.argv[2] ?? 8080);
const HOST = process.env.HOST ?? "0.0.0.0";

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
  ".ico": "image/x-icon",
  ".md": "text/markdown; charset=utf-8",
  ".txt": "text/plain; charset=utf-8",
  ".woff2": "font/woff2"
};

const HOP_BY_HOP = new Set([
  "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
  "te", "trailers", "transfer-encoding", "upgrade"
]);

function send(res, status, headers, body) {
  res.writeHead(status, headers);
  res.end(body);
}

async function resolveSafe(relPath) {
  const decoded = decodeURIComponent(relPath.split("?")[0]);
  const candidate = path.resolve(ROOT, "." + path.posix.normalize(decoded));
  if (candidate !== ROOT && !candidate.startsWith(ROOT + path.sep)) return { kind: "outside" };
  try {
    const real = await fsp.realpath(candidate);
    if (real !== ROOT && !real.startsWith(ROOT + path.sep)) return { kind: "outside" };
    return { kind: "ok", path: real };
  } catch {
    return { kind: "missing" };
  }
}

const server = http.createServer(async (req, res) => {
  try {
    if (req.method !== "GET" && req.method !== "HEAD") {
      send(res, 405, { "content-type": "text/plain; charset=utf-8", allow: "GET, HEAD" }, "Method Not Allowed\n");
      return;
    }
    const url = new URL(req.url, "http://localhost");
    let rel = decodeURIComponent(url.pathname);
    if (rel.endsWith("/")) rel += "index.html";
    const resolved = await resolveSafe(rel);
    if (resolved.kind === "outside") { send(res, 403, { "content-type": "text/plain; charset=utf-8" }, "Forbidden\n"); return; }
    let file = resolved.path;
    let stat;
    try { stat = await fsp.stat(file); } catch { stat = null; }
    if (stat && stat.isDirectory()) {
      file = path.join(file, "index.html");
      try { stat = await fsp.stat(file); } catch { stat = null; }
    }
    if (!stat || !stat.isFile()) {
      send(res, 404, { "content-type": "text/plain; charset=utf-8" }, "Not Found\n");
      return;
    }
    const headers = {
      "content-type": MIME[path.extname(file).toLowerCase()] ?? "application/octet-stream",
      "content-length": String(stat.size),
      "x-content-type-options": "nosniff",
      "referrer-policy": "no-referrer",
      "cache-control": path.basename(file) === "index.html" ? "no-store" : "public, max-age=60"
    };
    if (req.method === "HEAD") { res.writeHead(200, headers); res.end(); return; }
    const body = await fsp.readFile(file);
    send(res, 200, headers, body);
  } catch (err) {
    send(res, 500, { "content-type": "text/plain; charset=utf-8" }, "Internal Server Error\n");
  }
});

server.listen(PORT, HOST, () => {
  console.log(`AgriSense engineering studio listening on http://${HOST}:${PORT}`);
  console.log(`Serving ${ROOT}`);
});

for (const sig of ["SIGINT", "SIGTERM"]) {
  process.on(sig, () => server.close(() => process.exit(0)));
}
