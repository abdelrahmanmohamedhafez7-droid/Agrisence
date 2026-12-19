#!/usr/bin/env node
/**
 * The Field Notebook's host process.
 *
 *   NOTEBOOK_UPSTREAM=http://127.0.0.1:8000  node server/main.mjs
 *
 * It serves the built application and the BFF on ONE origin. There is no second origin, no
 * CORS header, and no environment variable that puts a backend address into the browser.
 *
 * The upstream must be loopback. An owner who wants the notebook on a LAN address puts a
 * reverse proxy in front of *this* process; the process itself will not become reachable
 * from a network interface it was not told about.
 */
import { createServer } from "node:http";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";
import { createBff } from "./bff.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const APP = resolve(HERE, "..");

const LOOPBACK = new Set(["127.0.0.1", "::1", "localhost"]);

function fail(message) {
  process.stderr.write(`field-notebook: ${message}\n`);
  process.exit(2);
}

const upstreamRaw = process.env.NOTEBOOK_UPSTREAM;
if (!upstreamRaw) fail("NOTEBOOK_UPSTREAM is required (the farm backend's loopback origin)");

let upstream;
try {
  upstream = new URL(upstreamRaw);
} catch {
  fail("NOTEBOOK_UPSTREAM is not a URL");
}
if (!LOOPBACK.has(upstream.hostname)) {
  fail(`NOTEBOOK_UPSTREAM must be loopback, got ${upstream.hostname}`);
}
if (upstream.protocol !== "http:" && upstream.protocol !== "https:") {
  fail("NOTEBOOK_UPSTREAM must be http or https");
}

const port = Number(process.env.NOTEBOOK_PORT ?? 5198);
const host = process.env.NOTEBOOK_HOST ?? "0.0.0.0";
const allowedHosts = (process.env.NOTEBOOK_ALLOWED_HOSTS ?? "127.0.0.1,localhost,[::1]")
  .split(",").map((entry) => entry.trim()).filter(Boolean);
const secureCookie = process.env.NOTEBOOK_SECURE_COOKIE === "true";
const ttl = Number(process.env.NOTEBOOK_SESSION_TTL_SECONDS ?? 8 * 60 * 60);

const bff = createBff({
  upstreamOrigin: `${upstream.protocol}//${upstream.host}`,
  distDir: process.env.NOTEBOOK_DIST ?? resolve(APP, "dist"),
  allowedHosts,
  sessionTtlSeconds: ttl,
  secureCookie,
  logger: (event, detail) => {
    // Structured, and deliberately free of tokens, cookies and credentials.
    process.stdout.write(`${JSON.stringify({ at: new Date().toISOString(), event, ...detail })}\n`);
  }
});

const server = createServer((req, res) => {
  bff.handle(req, res).catch((error) => {
    process.stderr.write(`field-notebook: ${String(error?.message ?? error)}\n`);
    if (!res.headersSent) {
      res.writeHead(500, { "Content-Type": "application/json; charset=utf-8" });
    }
    res.end(JSON.stringify({ detail: "internal error" }));
  });
});

server.listen(port, host, () => {
  process.stdout.write(JSON.stringify({
    at: new Date().toISOString(), event: "listening",
    origin: `http://${host === "0.0.0.0" ? "127.0.0.1" : host}:${port}`,
    upstream: `${upstream.protocol}//${upstream.host}`,
    allowedHosts, secureCookie, sessionTtlSeconds: ttl
  }) + "\n");
});

for (const signal of ["SIGINT", "SIGTERM"]) {
  process.on(signal, () => {
    server.close(() => process.exit(0));
  });
}
