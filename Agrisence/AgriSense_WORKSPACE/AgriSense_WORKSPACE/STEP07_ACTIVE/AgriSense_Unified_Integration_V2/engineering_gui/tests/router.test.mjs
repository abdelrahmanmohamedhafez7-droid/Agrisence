import test from "node:test";
import assert from "node:assert/strict";

import { PAGE_IDS, Router, hashFor, pageFromHash } from "../src/router.js";

test("the root hash resolves to Overview and known hashes resolve to their page", () => {
  assert.equal(pageFromHash(""), "overview");
  assert.equal(pageFromHash("#"), "overview");
  for (const id of PAGE_IDS) assert.equal(pageFromHash(`#/${id}`), id);
  assert.equal(pageFromHash("#/unknown"), null);
  assert.equal(pageFromHash("#/sensors/extra"), null);
  assert.equal(hashFor("overview"), "#/overview");
  assert.equal(hashFor("unknown"), "#/overview");
});

test("syncFromLocation restores Overview when the hash returns to root", () => {
  globalThis.window = { location: { hash: "" } };
  const router = new Router("sensors");
  router.syncFromLocation();
  assert.equal(router.current, "overview");
  globalThis.window.location.hash = "#/sensors";
  router.syncFromLocation();
  assert.equal(router.current, "sensors");
  globalThis.window.location.hash = "#";
  router.syncFromLocation();
  assert.equal(router.current, "overview");
});

test("an unrelated fragment does not displace the current page", () => {
  globalThis.window = { location: { hash: "#/sensors" } };
  const router = new Router("sensors");
  globalThis.window.location.hash = "#/unknown";
  router.syncFromLocation();
  assert.equal(router.current, "sensors");
});
