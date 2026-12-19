import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { IRRIGATION_FIXTURES, WINDOW_PAIR_FIXTURES, CAMERA_FIXTURES, ALERT_FIXTURES, summariseWindowPair } from "../src/fixtures/operations.js";
import { IRRIGATION_STATES } from "../src/domain/states.js";
import { CAMERA_BUFFER_KINDS } from "../src/domain/states.js";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "..");
const read = (relative) => fs.readFileSync(path.join(ROOT, relative), "utf8");

test("irrigation fixtures cover the whole lifecycle without inventing delivery", () => {
  const states = new Set();
  for (const fixture of Object.values(IRRIGATION_FIXTURES)) {
    states.add(fixture.state);
    for (const step of fixture.history) states.add(step.state);
    if (fixture.state !== "confirmed") {
      assert.equal(fixture.water.deliveredMl, null, `${fixture.operationId} claims delivery without confirmation`);
    }
    if (fixture.state === "acknowledged") {
      assert.equal(fixture.water.deliveredMl, null);
      assert.equal(fixture.water.uncertainMl, null);
    }
  }
  for (const state of IRRIGATION_STATES) assert.ok(states.has(state), `state ${state} not exercised`);
  assert.ok(IRRIGATION_FIXTURES.duplicate.duplicateAcks > 1);
  assert.equal(IRRIGATION_FIXTURES.stopped.stopCorrelation.correlated, true);
  assert.equal(IRRIGATION_FIXTURES.stopped.water.deliveredMl, 882);
});

test("each ventilation pair keeps independent identities and never asserts aggregate success", () => {
  for (const [name, windows] of Object.entries(WINDOW_PAIR_FIXTURES)) {
    assert.equal(windows.length, 2, `${name} must contain two windows`);
    const ids = windows.map((window) => window.id);
    assert.equal(new Set(ids).size, 2, `${name} reuses a window identity`);
    for (const window of windows) {
      assert.ok(window.state, `${name} window lacks a state`);
      assert.ok(Array.isArray(window.history) && window.history.length > 0, `${name} window lacks history`);
    }
    const summary = summariseWindowPair(windows);
    assert.equal(summary.aggregateSuccess, false, `${name} must not claim combined success`);
  }
  assert.equal(summariseWindowPair(WINDOW_PAIR_FIXTURES.both_nominal).successes, 2);
  assert.equal(summariseWindowPair(WINDOW_PAIR_FIXTURES.a_fault_b_nominal).faults, 1);
  assert.equal(summariseWindowPair(WINDOW_PAIR_FIXTURES.stale_conflicting).conflicts, 1);
  assert.equal(summariseWindowPair(WINDOW_PAIR_FIXTURES.both_unavailable).unknowns, 2);
});

test("camera fixtures keep non-image buffers out of image rendering", () => {
  const names = Object.keys(CAMERA_FIXTURES);
  assert.deepEqual(names.sort(), ["heartbeatOnly", "imageReceivedNoDiagnosis", "nonImageBuffer", "unavailable"]);
  for (const camera of Object.values(CAMERA_FIXTURES)) {
    if (camera.buffer?.kind === CAMERA_BUFFER_KINDS.NON_IMAGE) {
      assert.notEqual(camera.buffer.kind, CAMERA_BUFFER_KINDS.IMAGE);
      assert.equal(camera.imageReceipt, null);
    }
    assert.equal(camera.diagnosis, null, `${camera.cameraId} fabricates a diagnosis`);
  }
  const source = read("src/pages/camera.js");
  assert.doesNotMatch(source, /new Image\(/);
  assert.doesNotMatch(source, /createElement\("canvas"\)/);
  assert.doesNotMatch(source, /\.getContext\(/);
  assert.doesNotMatch(source, /createObjectURL/);
  assert.match(source, /Not decoded as JPEG/);
  assert.match(source, /Heartbeat is not capture/);
});

test("alert scenarios and lifecycle coverage stay explicit", () => {
  assert.deepEqual(Object.keys(ALERT_FIXTURES).sort(), ["partialFailure", "reboot", "reconnection", "sequence", "unknownDelivery"]);
  const lifecycles = new Set(ALERT_FIXTURES.sequence.map((alert) => alert.lifecycle));
  for (const lifecycle of ["intent", "feedback", "acknowledged", "resolved", "expired", "duplicate", "unknown_offline"]) {
    assert.ok(lifecycles.has(lifecycle), `sequence lacks lifecycle ${lifecycle}`);
  }
  const partial = ALERT_FIXTURES.partialFailure;
  assert.ok(partial.some((alert) => alert.lifecycle === "unknown_offline"));
  const reboot = ALERT_FIXTURES.reboot;
  assert.ok(reboot.some((alert) => alert.lifecycle === "unknown_offline"));
  const page = read("src/pages/alerts.js");
  assert.match(page, /Filter alerts by severity source/);
  assert.match(page, /Filter alerts by severity/);
  assert.match(page, /Filter alerts by lifecycle state/);
  assert.match(page, /notification delivery/);
});

test("settings exposes local-only reset and real export controls", () => {
  const page = read("src/pages/settings.js");
  assert.match(page, /Reset session-local scenarios/);
  assert.match(page, /onResetScenarios/);
  assert.match(page, /Download JSON/);
  assert.match(page, /Download CSV/);
  assert.match(page, /never contacts a backend endpoint/);
  const main = read("src/main.js");
  assert.match(main, /function resetScenarios\(\)/);
  assert.match(main, /function downloadExport\(format\)/);
  assert.match(main, /URL\.createObjectURL/);
});

test("the site never advertises a public bind or a generic response filter", () => {
  const server = read("serve.mjs");
  assert.doesNotMatch(server, /ALLOW_NON_LOOPBACK === "1"/);
  const adapter = read("src/api/readOnlyAdapter.js");
  assert.doesNotMatch(adapter, /sanitizeResponse/);
  assert.doesNotMatch(adapter, /SENSITIVE_KEY/);
});

// Optional DOM-level exercise; jsdom is not a package dependency.
let jsdom = null;
try { jsdom = await import("jsdom"); } catch { jsdom = null; }
const domTest = jsdom
  ? test("operational scenario switching renders independent outcomes", async () => {
      const html = read("index.html");
      const dom = new jsdom.JSDOM(html, { url: "http://127.0.0.1:8080/#/ventilation", runScripts: "outside-only" });
      const { window } = dom;
      globalThis.window = window;
      globalThis.document = window.document;
      try { Object.defineProperty(globalThis, "navigator", { value: window.navigator, configurable: true }); } catch { /* read-only */ }
      try { Object.defineProperty(globalThis, "sessionStorage", { value: window.sessionStorage, configurable: true }); } catch { /* read-only */ }
      try { Object.defineProperty(globalThis, "location", { value: window.location, configurable: true }); } catch { /* read-only */ }
      globalThis.Event = window.Event;
      await import(`file://${path.join(ROOT, "src/main.js")}`);

      const page = window.document.getElementById("page-ventilation");
      assert.equal(window.document.querySelectorAll("[data-outcome]").length, 2, "two independent windows render");
      assert.equal(window.document.getElementById("page-ventilation").dataset.combinedSuccess, "true", "both nominal windows are confirmed");
      const buttons = Array.from(window.document.querySelectorAll("#page-ventilation button"));
      const bothUnavailable = buttons.find((button) => button.textContent.startsWith("both unavailable"));
      bothUnavailable.click();
      assert.equal(window.document.querySelectorAll("[data-outcome]").length, 2);
      assert.equal(window.document.getElementById("page-ventilation").dataset.combinedSuccess, "false", "a partial failure is never combined success");
      assert.equal(window.document.querySelectorAll("[data-outcome='fault']").length, 0, "the both-unavailable variant carries no fault outcome");
      assert.equal(window.document.querySelectorAll("[data-outcome='unknown']").length, 2, "both windows remain unknown");

      window.location.hash = "#/irrigation";
      window.dispatchEvent(new window.Event("hashchange"));
      const ack = Array.from(window.document.querySelectorAll("#page-irrigation button")).find((button) => button.textContent.startsWith("acknowledged"));
      ack.click();
      assert.match(window.document.getElementById("page-irrigation").textContent, /Acknowledgement is not delivery/);

      window.location.hash = "#/alerts";
      window.dispatchEvent(new window.Event("hashchange"));
      const alertPage = window.document.getElementById("page-alerts");
      const scenario = Array.from(window.document.querySelectorAll("#page-alerts button")).find((button) => button.textContent.includes("partialFailure"));
      scenario.click();
      assert.match(alertPage.textContent, /Partial delivery feedback/);
    })
  : test("operational scenario switching", { skip: "jsdom is not installed" }, () => {});
domTest;
