#!/usr/bin/env node
/**
 * The Field Notebook's host process.
 *
 *   NOTEBOOK_UPSTREAM=http://127.0.0.1:8000  node server/main.mjs
 *
 * It serves the built application and the BFF on ONE origin. There is no second origin, no
 * CORS header, and no environment variable that puts a backend address into the browser.
 *
 * The upstream must be loopback, and so is the bind: the Term-1 local profile is a process
 * on the owner's own machine. An operator who wants the notebook on a LAN address opts in
 * explicitly (`NOTEBOOK_ALLOW_NON_LOOPBACK=1` plus the hosts it may answer), or puts a
 * reverse proxy in front of a loopback process. The default is not reachable.
 */
import { createServer } from "node:http";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";
import { createBff } from "./bff.mjs";
import { ExposureRefused, localOrigin, resolveExposure } from "./exposure.mjs";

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

let exposure;
try {
  exposure = resolveExposure(process.env);
} catch (error) {
  if (error instanceof ExposureRefused) fail(error.message);
  throw error;
}

const secureCookie = process.env.NOTEBOOK_SECURE_COOKIE === "true";
const ttl = Number(process.env.NOTEBOOK_SESSION_TTL_SECONDS ?? 8 * 60 * 60);

const bff = createBff({
  upstreamOrigin: `${upstream.protocol}//${upstream.host}`,
  distDir: process.env.NOTEBOOK_DIST ?? resolve(APP, "dist"),
  allowedHosts: exposure.allowedHosts,
  sessionTtlSeconds: ttl,
  secureCookie,
  port: exposure.port,
  expectedScheme: secureCookie ? "https" : "http",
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

// A client that resets a connection must not take the notebook down with it.
server.on("clientError", (error, socket) => {
  if (socket.writable) socket.end("HTTP/1.1 400 Bad Request\r\nConnection: close\r\n\r\n");
});

server.listen(exposure.port, exposure.host, () => {
  process.stdout.write(JSON.stringify({
    at: new Date().toISOString(), event: "listening",
    origin: localOrigin(exposure),
    bind: exposure.host,
    exposure: exposure.nonLoopback ? "non-loopback-authorized" : "loopback",
    upstream: `${upstream.protocol}//${upstream.host}`,
    allowedHosts: exposure.allowedHosts, secureCookie, sessionTtlSeconds: ttl
  }) + "\n");
});

for (const signal of ["SIGINT", "SIGTERM"]) {
  process.on(signal, () => {
    server.close(() => process.exit(0));
  });
}
