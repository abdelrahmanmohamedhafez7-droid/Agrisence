#!/usr/bin/env node
/**
 * One-command local launcher for the Engineering Studio.
 *
 *   node scripts/launch_local.mjs            # backend + studio, isolated allocation
 *   node scripts/launch_local.mjs --mock-only # studio only (MOCK profile available)
 *
 * What it does, in order:
 *   1. resolves the Python interpreter (AGRISENSE_PYTHON, ../.venv, ./.venv, python3);
 *   2. creates ONE private allocation directory (0700) inside the state directory; the
 *      authority store, the application store and the scheduler store all live inside it,
 *      because the backend's G02 binding requires exactly that (R1.2);
 *   3. provisions a local operator account if absent (scripts/dev_account.py) — the
 *      password lives only in that 0600 file, never in the repository or the logs;
 *   4. generates a per-run trusted-adapter token in memory (never printed);
 *   5. installs the durable scheduler schema in that allocation (`python -m services.g02
 *      --install`, idempotent) and starts the backend (uvicorn, loopback only) with the
 *      isolated databases and a trusted farm-timezone file;
 *   6. starts the studio, which proxies /api to that backend and attaches the session
 *      server-side, so no credential is ever served to the browser.
 *
 * Loopback only. No deployment, no physical actuation, no production credential.
 *
 * Flags:
 *   --mock-only        studio only; no backend, no allocation
 *   --scheduler-once   after the backend is healthy, run one durable worker cycle
 *                      (`python -m services.g02 --once`) and print its summary
 */
import { spawn, spawnSync } from "node:child_process";
import { createServer } from "node:net";
import { randomBytes } from "node:crypto";
import fs from "node:fs";
import fsp from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const STUDIO = path.resolve(HERE, "..");
const LANE = path.resolve(STUDIO, "..");
const args = new Set(process.argv.slice(2));
const MOCK_ONLY = args.has("--mock-only");
const SCHEDULER_ONCE = args.has("--scheduler-once");
const HOST = "127.0.0.1";

const log = (message) => console.log(`[studio] ${message}`);

function freePort() {
  return new Promise((resolve, reject) => {
    const server = createServer();
    server.once("error", reject);
    server.listen(0, HOST, () => {
      const address = server.address();
      const port = typeof address === "object" && address ? address.port : 0;
      server.close(() => resolve(port));
    });
  });
}

function resolvePython() {
  const candidates = [
    process.env.AGRISENSE_PYTHON,
    path.join(LANE, ".venv", "bin", "python"),
    path.join(path.resolve(LANE, ".."), ".venv", "bin", "python"),
    path.join(STUDIO, ".venv", "bin", "python"),
    "python3"
  ].filter(Boolean);
  for (const candidate of candidates) {
    if (candidate === "python3") {
      const probe = spawnSync("python3", ["-c", "import fastapi, uvicorn"], { encoding: "utf8" });
      if (probe.status === 0) return "python3";
      continue;
    }
    if (!fs.existsSync(candidate)) continue;
    const probe = spawnSync(candidate, ["-c", "import fastapi, uvicorn"], { encoding: "utf8" });
    if (probe.status === 0) return candidate;
  }
  return null;
}

async function waitFor(url, timeoutMs = 60_000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(url);
      if (response.ok) return response;
      last = new Error(`HTTP ${response.status}`);
    } catch (error) {
      last = error;
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`did not become ready: ${url} (${last?.message ?? last})`);
}

function stateDir() {
  const base = process.env.AGRISENSE_STUDIO_STATE
    ?? path.join(os.homedir(), ".local", "state", "agrisense-studio");
  return base;
}

async function main() {
  const state = stateDir();
  await fsp.mkdir(state, { recursive: true, mode: 0o700 });
  await fsp.chmod(state, 0o700);
  const children = [];
  const shutdown = () => {
    for (const child of children) {
      try { child.kill("SIGTERM"); } catch { /* already gone */ }
    }
  };
  process.on("SIGINT", () => { shutdown(); process.exit(0); });
  process.on("SIGTERM", () => { shutdown(); process.exit(0); });

  const studioPort = await freePort();
  const env = { ...process.env };

  if (!MOCK_ONLY) {
    const python = resolvePython();
    if (!python) {
      log("no Python interpreter with fastapi+uvicorn was found; starting MOCK-only.");
      log("install the backend requirements and re-run (see M4B05_LOCAL_VERIFICATION.md).");
    } else {
      const allocation = path.join(state, "allocation");
      const provision = spawnSync(python, [path.join(HERE, "dev_account.py"),
        "--state-dir", state, "--allocation", allocation],
        { encoding: "utf8", cwd: LANE });
      if (provision.status !== 0) {
        console.error(provision.stderr || provision.stdout);
        throw new Error("account provisioning failed; see the message above");
      }
      const accountFile = path.join(state, "account.json");
      log(`local operator account: ${accountFile} (0600, generated; not in Git)`);

      const locations = path.join(state, "farm-locations.json");
      await fsp.writeFile(locations, JSON.stringify({
        farms: {
          Riverside: { timezone: "Africa/Cairo" },
          North: { timezone: "Africa/Cairo" }
        }
      }, null, 2), { mode: 0o600 });

      const backendPort = await freePort();
      const adapterToken = randomBytes(24).toString("base64url"); // per run, in memory only
      // R1.2: ONE allocation root. The backend refuses a G02 binding whose database files
      // are not direct children of AGRISENSE_G02_ROOT, and a scheduler that cannot bind is
      // a scheduler the studio can only report as unreachable. Both stores live inside it.
      const backendEnv = {
        ...env,
        AGRISENCE_G01_DB: path.join(allocation, "authority.sqlite3"),
        AGRISENSE_DB_PATH: path.join(allocation, "app.sqlite3"),
        AGRISENCE_FARM_LOCATIONS: locations,
        AGRISENCE_TRUSTED_ADAPTER_TOKEN: adapterToken,
        AGRISENSE_G02_ROOT: allocation,
        AGRISENSE_G02_ENV: "broker",
        YOLO_AUTOINSTALL: "False",
        CUDA_VISIBLE_DEVICES: "-1",
        OMP_NUM_THREADS: "1",
        PYTHONDONTWRITEBYTECODE: "1"
      };
      const schedulerInstalled = spawnSync(python,
        ["-m", "services.g02", "--root", allocation, "--environment", "broker", "--install"],
        { encoding: "utf8", cwd: LANE });
      if (schedulerInstalled.status === 0) {
        log(`durable scheduler schema installed in ${allocation}`);
      } else {
        log("the durable scheduler schema was NOT installed; the studio will report the "
          + "scheduler as unavailable rather than invent one:");
        log((schedulerInstalled.stdout || schedulerInstalled.stderr || "").trim());
      }
      log(`allocation: ${allocation} (0700; authority, application and scheduler stores)`);

      log(`starting the backend on http://${HOST}:${backendPort} (isolated allocation ${state})`);
      const backend = spawn(python, ["-m", "uvicorn", "api.app:app",
        "--host", HOST, "--port", String(backendPort)], { cwd: LANE, env: backendEnv, stdio: ["ignore", "pipe", "pipe"] });
      children.push(backend);
      backend.stdout.on("data", (chunk) => process.stdout.write(`[backend] ${chunk}`));
      backend.stderr.on("data", (chunk) => process.stderr.write(`[backend] ${chunk}`));
      await waitFor(`http://${HOST}:${backendPort}/api/v1/health`);
      log("backend is healthy");

      if (SCHEDULER_ONCE) {
        const cycle = spawnSync(python,
          ["-m", "services.g02", "--root", allocation, "--environment", "broker", "--once"],
          { encoding: "utf8", cwd: LANE, env: backendEnv });
        log("one durable worker cycle (no GUI involved):");
        log((cycle.stdout || cycle.stderr || "").trim());
      }

      env.AGRISENSE_API_ORIGIN = `http://${HOST}:${backendPort}`;
      env.AGRISENSE_SESSION_FILE = accountFile;
      env.AGRISENCE_TRUSTED_ADAPTER_TOKEN = adapterToken;
    }
  }

  log(`starting the studio on http://${HOST}:${studioPort}`);
  const studio = spawn(process.execPath, [path.join(STUDIO, "serve.mjs"), String(studioPort)],
    { cwd: STUDIO, env, stdio: "inherit" });
  children.push(studio);

  log("---------------------------------------------");
  log(`Engineering Studio:  http://${HOST}:${studioPort}`);
  if (!MOCK_ONLY && env.AGRISENSE_API_ORIGIN) {
    log(`Backend (proxied):   ${env.AGRISENSE_API_ORIGIN}`);
    log(`Durable worker:      python -m services.g02 --root ${path.join(state, "allocation")} `
      + "--environment broker --once");
    log("Profiles: MOCK (fixtures) · SIMULATION (this backend) · MONITORING (unavailable: no hardware)");
  } else {
    log("Profiles: MOCK only (no backend configured)");
  }
  log("Press Ctrl+C to stop both processes.");
  studio.on("exit", (code) => { shutdown(); process.exit(code ?? 0); });
}

main().catch((error) => {
  console.error(`[studio] ${error.message}`);
  process.exit(1);
});
