import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createServer } from "node:net";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = fileURLToPath(new URL(".", import.meta.url));
const BROWSER_DIR = HERE;
const ROOT = fileURLToPath(new URL("../..", import.meta.url));
const SERVER = fileURLToPath(new URL("../../serve.mjs", import.meta.url));

function delay(ms) { return new Promise((resolve) => setTimeout(resolve, ms)); }

async function freePort() {
  return new Promise((resolve, reject) => {
    const server = createServer();
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const address = server.address();
      const port = typeof address === "object" && address ? address.port : null;
      server.close(() => resolve(port));
    });
  });
}

async function waitForUrl(url, timeoutMs = 10_000) {
  const deadline = Date.now() + timeoutMs;
  let lastError = null;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(url);
      if (response.ok) return response;
      lastError = new Error(`HTTP ${response.status}`);
    } catch (error) {
      lastError = error;
    }
    await delay(100);
  }
  throw new Error(`server did not become ready at ${url}: ${lastError?.message ?? lastError}`);
}

async function stop(child) {
  if (!child || child.exitCode !== null || child.signalCode !== null) return;
  child.kill("SIGTERM");
  await Promise.race([new Promise((resolve) => child.once("exit", resolve)), delay(2_000)]);
  if (child.exitCode === null && child.signalCode === null) child.kill("SIGKILL");
}

const serverSource = await readFile(SERVER, "utf8");
assert.ok(serverSource.includes("createServer"), "resolved server is the application static server");
assert.equal(SERVER, path.join(ROOT, "serve.mjs"));

const config = (await import("./playwright.config.mjs")).default;
assert.equal(config.webServer.reuseExistingServer, false, "candidate identity is not delegated to an existing server");
assert.equal(config.webServer.command, `node "${SERVER}"`, "configured command points at the resolved server");
assert.equal(config.webServer.url, `http://127.0.0.1:${config.webServer.env.PORT}`, "webServer URL uses the configured port");

const port = await freePort();
const child = spawn(process.execPath, [SERVER], {
  cwd: ROOT,
  env: { ...process.env, PORT: String(port), HOST: "127.0.0.1" },
  stdio: ["ignore", "pipe", "pipe"]
});
let output = "";
child.stdout.on("data", (chunk) => { output += chunk.toString(); });
child.stderr.on("data", (chunk) => { output += chunk.toString(); });
try {
  const base = `http://127.0.0.1:${port}`;
  await waitForUrl(`${base}/`);
  const index = await fetch(`${base}/`);
  const main = await fetch(`${base}/src/main.js`);
  const tokens = await fetch(`${base}/assets/tokens.css`);
  assert.equal(index.status, 200, "index.html is served");
  assert.equal(main.status, 200, "src/main.js is served");
  assert.equal(tokens.status, 200, "application assets are served");
  assert.match(await index.text(), /<main id="main-content"/);
  assert.match(await main.text(), /export|function/);
  const missing = await fetch(`${base}/does-not-exist.js`);
  assert.equal(missing.status, 404, "missing assets return 404");
} finally {
  await stop(child);
}

const occupied = createServer();
await new Promise((resolve) => occupied.listen(0, "127.0.0.1", resolve));
const occupiedPort = occupied.address().port;
const conflict = spawn(process.execPath, [SERVER], {
  cwd: ROOT,
  env: { ...process.env, PORT: String(occupiedPort), HOST: "127.0.0.1" },
  stdio: ["ignore", "pipe", "pipe"]
});
let conflictOutput = "";
conflict.stdout.on("data", (chunk) => { conflictOutput += chunk.toString(); });
conflict.stderr.on("data", (chunk) => { conflictOutput += chunk.toString(); });
const conflictResult = await Promise.race([
  new Promise((resolve) => conflict.once("exit", (code, signal) => resolve({ code, signal }))),
  delay(3_000).then(() => ({ timeout: true }))
]);
await stop(conflict);
await new Promise((resolve) => occupied.close(resolve));
assert.ok(!conflictResult.timeout, "a server already occupying the port is not silently reused");
assert.ok(conflictResult.code !== 0 || conflictResult.signal !== null, `occupied-port startup fails cleanly: ${conflictOutput}`);
console.log(`browser server preflight OK on 127.0.0.1:${port}`);
