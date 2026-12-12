#!/usr/bin/env node
import { spawn } from "node:child_process";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const DELIVERY = path.resolve(HERE, "..", "..");
const GUI = path.resolve(DELIVERY, "..", "..", "..", "..", "engineering_gui");
const REPO = process.cwd();

function run(command, cwd, extraEnv = {}) {
  return new Promise((resolve) => {
    const child = spawn(command, { cwd, shell: true, env: { ...process.env, ...extraEnv } });
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (chunk) => { stdout += chunk.toString(); });
    child.stderr.on("data", (chunk) => { stderr += chunk.toString(); });
    child.on("error", (error) => resolve({ command, cwd, code: null, signal: null, stdout, stderr: `${stderr}${error.message}` }));
    child.on("close", (code, signal) => resolve({ command, cwd, code, signal, stdout, stderr }));
  });
}

function counts(result) {
  const text = `${result.stdout}\n${result.stderr}`;
  const picked = {};
  for (const key of ["tests", "pass", "fail", "skipped", "todo"]) {
    const match = text.match(new RegExp(`^# ${key} (\\d+)`, "m"));
    if (match) picked[key] = Number(match[1]);
  }
  return picked;
}

const results = [];
async function record(name, command, cwd, options = {}) {
  const result = await run(command, cwd, options.env);
  const entry = {
    name,
    command,
    cwd: path.relative(REPO, cwd) || ".",
    exit_code: result.code,
    signal: result.signal,
    counts: counts(result),
    stdout_tail: result.stdout.trim().split("\n").slice(-6).join("\n"),
    stderr_tail: result.stderr.trim().split("\n").slice(-4).join("\n")
  };
  results.push(entry);
  return entry;
}

await record("dom_enabled_full_suite", "node --test tests/*.test.mjs", GUI);
await record("dom_tooling_install", "npm ci", path.join(GUI, "tests"));
await record("dom_tooling_suite", "npm test", path.join(GUI, "tests"));

const scratch = await mkdtemp(path.join(tmpdir(), "agrisence-gui-clean-"));
try {
  const tar = await run(`tar -C "${GUI}" --exclude='./tests/node_modules' --exclude='./tests/browser/node_modules' --exclude='./tests/browser/playwright-report' -cf - . | tar -C "${scratch}" -xf -`, REPO);
  if (tar.code !== 0) throw new Error(`clean extraction failed: ${tar.stderr}`);
  console.error("scratch:", scratch);
  await record("dependency_free_extraction_suite", "node --test tests/*.test.mjs", scratch);
} finally {
  await rm(scratch, { recursive: true, force: true });
}

const syntaxFiles = [
  "src/main.js", "src/viewState.js", "src/export.js", "src/fixtures/operations.js",
  "src/domain/journeyContract.js", "src/pages/settings.js", "src/pages/alerts.js",
  "src/pages/journeys.js", "src/pages/irrigation.js", "src/pages/ventilation.js",
  "src/pages/camera.js", "src/pages/sensors.js", "src/pages/overview.js"
];
for (const file of syntaxFiles) {
  const target = path.join(GUI, file);
  const result = await run(`node --check "${target}"`, REPO);
  results.push({
    name: `syntax_${path.basename(file)}`,
    command: `node --check ${file}`,
    cwd: path.relative(REPO, GUI) || ".",
    exit_code: result.code,
    signal: result.signal,
    counts: {},
    stdout_tail: result.stdout.trim(),
    stderr_tail: result.stderr.trim()
  });
}

await record("browser_server_preflight", "node preflight.mjs", path.join(GUI, "tests", "browser"));
await record("browser_discovery", "npx playwright test --list", path.join(GUI, "tests", "browser"));
await record("guide_parity", "node tests/checkGuideParity.mjs", GUI);
await record("structural_validator", `python3 docs/M3/parallel/P3-engineering-gui/evidence/P3-01-R1/validate_p3_01_r1.py --entry b75030a9861e92ba94b8c998ff69aa0db19bc95c`, REPO);

const summary = {
  schema: "p3-engineering-gui/p3-04-r1-validation/v1",
  generated_at: new Date().toISOString(),
  environment: {
    node: process.version,
    platform: `${process.platform}-${process.arch}`,
    browser: "no browser available; real-browser execution NOT_RUN",
    jsdom: "24.1.3 (development-only test tooling)"
  },
  commands: results,
  totals: {
    commands: results.length,
    passed: results.filter((entry) => entry.exit_code === 0).length,
    failed: results.filter((entry) => entry.exit_code !== 0).length
  },
  accounting_note: "Static syntax checks, DOM checks and browser discovery are reported separately. A discovery or preflight success is never counted as browser execution."
};
await writeFile(path.join(HERE, "VALIDATION_RESULTS.json"), `${JSON.stringify(summary, null, 2)}\n`);
console.log(`validation recorded: ${summary.totals.passed}/${summary.totals.commands} commands exit 0`);
