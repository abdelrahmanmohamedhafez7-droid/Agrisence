/**
 * GC-M4-B05 — capability catalogue reconciliation.
 *
 * The catalogue is the contract between what the studio shows and what the integrated
 * backend actually serves. These controls refuse the two ways it could rot: an
 * "implemented" capability with no boundary, and an "unavailable"/"external" one with
 * no stated reason.
 */
import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

import {
  CAPABILITIES, STATUS, assertNoUnbackedClaim, byStatus, capabilitiesFor, capabilityById
} from "../src/api/capabilities.js";

const PAGES = ["overview", "sensors", "journeys", "diagnostics", "irrigation",
  "ventilation", "camera", "alerts", "settings"];

test("every capability status is one of the three declared states", () => {
  for (const entry of CAPABILITIES) {
    assert.ok(Object.values(STATUS).includes(entry.status), `${entry.id}: ${entry.status}`);
  }
});

test("an implemented capability always names a real backend boundary", () => {
  for (const entry of byStatus(STATUS.IMPLEMENTED)) {
    if (entry.id === "evidence-export") {
      assert.equal(entry.route, undefined, "export is assembled client-side from the current view");
      continue;
    }
    assert.ok(entry.route?.path?.startsWith("/api/v1/"), `${entry.id} has no backend path`);
    assert.ok(["GET", "POST", "PUT", "DELETE"].includes(entry.route.method), `${entry.id} method`);
  }
});

test("an unavailable or external capability always states why", () => {
  for (const entry of [...byStatus(STATUS.UNAVAILABLE), ...byStatus(STATUS.EXTERNAL)]) {
    assert.equal(typeof entry.reason, "string", `${entry.id} has no reason`);
    assert.ok(entry.reason.length > 20, `${entry.id} reason is not a real explanation`);
  }
});

test("the catalogue refuses a fabricated claim", () => {
  assert.throws(() => assertNoUnbackedClaim([
    { id: "bogus", page: "overview", label: "x", status: STATUS.IMPLEMENTED }
  ]), /implemented without a backend route/);
  assert.throws(() => assertNoUnbackedClaim([
    { id: "bogus", page: "overview", label: "x", status: STATUS.UNAVAILABLE }
  ]), /without a stated reason/);
  assert.throws(() => assertNoUnbackedClaim([
    { id: "dup", page: "overview", label: "x", status: STATUS.IMPLEMENTED, route: { method: "GET", path: "/api/v1/x" } },
    { id: "dup", page: "overview", label: "y", status: STATUS.IMPLEMENTED, route: { method: "GET", path: "/api/v1/y" } }
  ]), /duplicate capability id/);
});

test("all nine studio pages carry a reconciled capability statement", () => {
  for (const page of PAGES) {
    assert.ok(capabilitiesFor(page).length > 0, `${page} has no capability record`);
  }
});

test("the Hardware V3.1 prohibitions are recorded as external, not simulated", () => {
  for (const id of ["co2-ppm", "ppfd", "tank-percent", "actuator-position", "physical-delivery"]) {
    const entry = capabilityById(id);
    assert.ok(entry, `${id} missing from the catalogue`);
    assert.equal(entry.status, STATUS.EXTERNAL, `${id} must not be presented as implemented`);
  }
});

test("the alert and capture boundaries state exactly what is mounted (R1.3)", () => {
  // GC-M4-B05-S01-R1: both lifecycles are now reachable, so the catalogue must say so and
  // must still refuse to claim what is not there -- no delivery, no minted capture request.
  const alerts = capabilityById("alerts-store");
  assert.equal(alerts.status, STATUS.IMPLEMENTED);
  assert.equal(alerts.route.path, "/api/v1/alerts");
  assert.match(alerts.note, /G04/);
  assert.match(alerts.note, /durable recovery record/);

  const capture = capabilityById("capture-receipt");
  assert.equal(capture.status, STATUS.IMPLEMENTED);
  assert.equal(capture.route.path, "/api/v1/captures");
  assert.equal(capture.route.method, "POST");

  const request = capabilityById("capture-request");
  assert.equal(request.status, STATUS.IMPLEMENTED);
  assert.equal(request.route.path, "/api/v1/captures/requests");
  assert.equal(request.route.method, "GET");
  assert.match(request.note, /cannot mint one/);

  const notifications = capabilityById("notification-delivery");
  assert.equal(notifications.status, STATUS.EXTERNAL);
  assert.match(notifications.reason, /no dispatcher/);
  assert.match(notifications.reason, /neither performed nor inferred/);
});

test("no capability claims actuation or a physical command", async () => {
  const source = await readFile(new URL("../src/api/capabilities.js", import.meta.url), "utf8");
  assert.ok(!/actuation_enabled\s*:\s*true/.test(source));
  for (const entry of CAPABILITIES) {
    assert.ok(!/physical command (is )?enabled/i.test(entry.note ?? ""), `${entry.id}`);
  }
});
