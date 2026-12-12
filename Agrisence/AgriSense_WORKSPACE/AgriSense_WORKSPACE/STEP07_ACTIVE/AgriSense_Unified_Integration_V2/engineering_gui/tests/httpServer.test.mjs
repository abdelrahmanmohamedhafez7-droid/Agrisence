import test from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "..");
const SERVER = path.join(ROOT, "serve.mjs");

function freePort() {
  return new Promise((resolve, reject) => {
    const probe = http.createServer();
    probe.on("error", reject);
    probe.listen(0, "127.0.0.1", () => {
      const { port } = probe.address();
      probe.close(() => resolve(port));
    });
  });
}

async function startServer(env = {}) {
  const port = await freePort();
  const child = spawn(process.execPath, [SERVER], {
    cwd: ROOT,
    env: { ...process.env, PORT: String(port), HOST: "127.0.0.1", ...env },
    stdio: ["ignore", "pipe", "pipe"]
  });
  let output = "";
  child.stdout.on("data", (chunk) => { output += chunk; });
  child.stderr.on("data", (chunk) => { output += chunk; });
  const deadline = Date.now() + 5000;
  while (Date.now() < deadline) {
    try {
      const response = await request(port, "/");
      if (response.status === 200) return { port, child, output };
    } catch { /* not listening yet */ }
    await new Promise((resolve) => setTimeout(resolve, 50));
  }
  child.kill("SIGKILL");
  throw new Error(`server did not start: ${output}`);
}

function stop(child) {
  return new Promise((resolve) => {
    if (child.exitCode !== null) return resolve();
    child.once("exit", resolve);
    child.kill("SIGTERM");
    setTimeout(() => { child.kill("SIGKILL"); resolve(); }, 1000).unref();
  });
}

function request(port, requestPath, method = "GET") {
  return new Promise((resolve, reject) => {
    const req = http.request({ host: "127.0.0.1", port, path: requestPath, method }, (res) => {
      const chunks = [];
      res.on("data", (chunk) => chunks.push(chunk));
      res.on("end", () => resolve({
        status: res.statusCode,
        headers: res.headers,
        body: Buffer.concat(chunks).toString("utf8")
      }));
    });
    req.on("error", reject);
    req.end();
  });
}

async function withServer(fn) {
  const server = await startServer();
  try {
    return await fn(server.port);
  } finally {
    await stop(server.child);
  }
}

test("positive controls serve the real application assets", async () => {
  await withServer(async (port) => {
    for (const pathname of ["/", "/index.html", "/src/main.js", "/assets/tokens.css", "/assets/layout.css"]) {
      const response = await request(port, pathname);
      assert.equal(response.status, 200, `${pathname} should be served`);
    }
    const main = await request(port, "/src/main.js");
    assert.match(main.headers["content-type"], /text\/javascript/);
    assert.equal(main.headers["x-content-type-options"], "nosniff");
  });
});

test("a dotfile that exists inside the root is still not served", async () => {
  const marker = path.join(ROOT, ".p3-review-marker");
  fs.writeFileSync(marker, "PROHIBITED-CONTENT\n");
  try {
    await withServer(async (port) => {
      for (const pathname of ["/.p3-review-marker", "/.env", "/.git/config"]) {
        const response = await request(port, pathname);
        assert.equal(response.status, 404, `${pathname} must be refused`);
        assert.doesNotMatch(response.body, /PROHIBITED-CONTENT/);
      }
    });
  } finally {
    fs.rmSync(marker, { force: true });
  }
});

test("raw traversal segments are refused", async () => {
  await withServer(async (port) => {
    for (const pathname of ["/../package.json", "/src/../package.json", "/assets/../../etc/passwd"]) {
      const response = await request(port, pathname);
      assert.ok([400, 403, 404].includes(response.status), `${pathname} refused with ${response.status}`);
    }
  });
});

test("encoded traversal is refused before normalisation", async () => {
  await withServer(async (port) => {
    const cases = [
      "/%2e%2e/package.json",
      "/src/%2e%2e/package.json",
      "/%2e%2e%2f%2e%2e%2fetc/passwd",
      "/%252e%252e/package.json",
      "/..%2f..%2fetc/passwd",
      "/%2e%2e%5c%2e%2e%5cetc%5cpasswd",
      "/..%5c..%5cetc%5cpasswd"
    ];
    for (const pathname of cases) {
      const response = await request(port, pathname);
      assert.ok([400, 403, 404].includes(response.status), `${pathname} refused with ${response.status}`);
    }
  });
});

test("malformed encoding, null bytes and separators are refused with 4xx", async () => {
  await withServer(async (port) => {
    const cases = ["/%zz", "/%", "/%00", "/%0d%0aSet-Cookie:x", "/a\\b"];
    for (const pathname of cases) {
      const response = await request(port, pathname);
      assert.ok(response.status >= 400 && response.status < 500, `${pathname} -> ${response.status}`);
    }
  });
});

test("symlink escape from the served root is refused", async () => {
  const link = path.join(ROOT, ".p3-link-outside");
  const outside = path.join(os.tmpdir(), `p3-outside-${process.pid}.txt`);
  fs.writeFileSync(outside, "OUTSIDE-CONTENT\n");
  try {
    fs.symlinkSync(outside, link, "file");
  } catch {
    return; // platform without symlink support: nothing to assert
  }
  try {
    await withServer(async (port) => {
      const response = await request(port, "/.p3-link-outside");
      assert.ok([403, 404].includes(response.status), `symlink escape -> ${response.status}`);
      assert.doesNotMatch(response.body, /OUTSIDE-CONTENT/);
    });
  } finally {
    fs.rmSync(link, { force: true });
    fs.rmSync(outside, { force: true });
  }
});

test("the allowlist excludes repository files that are not part of the UI", async () => {
  await withServer(async (port) => {
    for (const pathname of ["/package.json", "/tests/domain.test.mjs", "/README.md", "/node_modules/x.js"]) {
      const response = await request(port, pathname);
      assert.equal(response.status, 404, `${pathname} must not be served`);
    }
  });
});

test("only GET and HEAD are accepted", async () => {
  await withServer(async (port) => {
    for (const method of ["POST", "PUT", "DELETE", "OPTIONS"]) {
      const response = await request(port, "/", method);
      assert.equal(response.status, 405, `${method} -> ${response.status}`);
      assert.equal(response.headers.allow, "GET, HEAD");
    }
    const head = await request(port, "/", "HEAD");
    assert.equal(head.status, 200);
  });
});

test("error responses do not leak filesystem paths", async () => {
  await withServer(async (port) => {
    const response = await request(port, "/%zz");
    assert.ok(response.status >= 400 && response.status < 500);
    assert.doesNotMatch(response.body, /home|workspace|ENGINEERING|serve\.mjs/);
  });
});

test("a non-loopback binding is refused without explicit authorization", async () => {
  const port = await freePort();
  const child = spawn(process.execPath, [SERVER], {
    cwd: ROOT,
    env: { ...process.env, PORT: String(port), HOST: "0.0.0.0" },
    stdio: ["ignore", "pipe", "pipe"]
  });
  let stderr = "";
  child.stderr.on("data", (chunk) => { stderr += chunk; });
  const code = await new Promise((resolve) => child.once("exit", resolve));
  assert.equal(code, 1, "server must exit rather than expose a public listener");
  assert.match(stderr, /refusing to bind/);
});
