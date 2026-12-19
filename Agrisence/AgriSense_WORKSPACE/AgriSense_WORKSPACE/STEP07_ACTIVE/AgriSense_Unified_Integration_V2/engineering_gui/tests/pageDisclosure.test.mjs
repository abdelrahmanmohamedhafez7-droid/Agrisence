/**
 * CP02: every page states what it does to the backend, and nothing on it claims a
 * boundary that does not exist. These assertions are structural: they fail if a page is
 * added without a disclosure, or if a capability has no route and no reason.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { JSDOM } from "jsdom";

const ROOT = path.resolve(import.meta.dirname, "..");
const PAGES = ["overview", "sensors", "journeys", "diagnostics", "irrigation",
  "ventilation", "camera", "alerts", "settings"];

async function domFor(page) {
  const dom = new JSDOM("<!doctype html><div id=root></div>", { url: "http://localhost/#/" });
  globalThis.window = dom.window;
  globalThis.document = dom.window.document;
  globalThis.HTMLElement = dom.window.HTMLElement;
  globalThis.Node = dom.window.Node;
  for (const key of Object.keys(dom.window)) {
    if (!(key in globalThis) && typeof dom.window[key] !== "function") globalThis[key] = dom.window[key];
  }
  const { assertNoUnbackedClaim, capabilitiesFor } = await import("../src/api/capabilities.js");
  assert.equal(assertNoUnbackedClaim(), true);
  const { capabilityDisclosure } = await import("../src/pages/common.js");
  const host = document.createElement("div");
  host.appendChild(capabilityDisclosure(page));
  return { host, capabilitiesFor };
}

test("every page renders a backend-action disclosure with a stated boundary", async () => {
  for (const page of PAGES) {
    const { host, capabilitiesFor } = await domFor(page);
    const card = host.querySelector(`[data-capability-page="${page}"]`);
    assert.ok(card, `${page} renders no capability disclosure`);
    const items = capabilitiesFor(page);
    assert.ok(items.length > 0, `${page} declares no capabilities`);
    const text = card.textContent;
    for (const item of items) {
      assert.match(text, new RegExp(item.label.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")),
        `${page} omits ${item.label}`);
      if (item.route) {
        assert.match(text, new RegExp(`${item.route.method} ${item.route.path.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`),
          `${page} omits the boundary for ${item.label}`);
      } else if (item.status !== "implemented") {
        assert.match(text, new RegExp(item.reason.slice(0, 30).replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
      }
    }
    assert.match(text, /nothing else on this page leaves the browser/);
  }
});

test("no page still describes the retired disabled placeholder profile", async () => {
  for (const page of PAGES) {
    const source = fs.readFileSync(path.join(ROOT, "src/pages", `${page}.js`), "utf8");
    assert.doesNotMatch(source, /READ_ONLY_BACKEND/, `${page} still references a retired profile`);
    assert.doesNotMatch(source, /disabled in this build/, `${page} still claims the adapter is disabled`);
    assert.doesNotMatch(source, /No browser engine in this environment/, `${page} still denies browser qualification`);
  }
});

test("each page declares its own data source per profile", async () => {
  const common = fs.readFileSync(path.join(ROOT, "src/pages/common.js"), "utf8");
  for (const phrase of ["MOCK", "SIMULATION", "HARDWARE_MONITORING"]) {
    assert.match(common, new RegExp(phrase), `dataSourceLine has no ${phrase} wording`);
  }
  for (const page of PAGES) {
    const source = fs.readFileSync(path.join(ROOT, "src/pages", `${page}.js`), "utf8");
    assert.match(source, /dataSourceLine\(/, `${page} does not state its data source`);
    assert.match(source, /ctx\.profileId/, `${page} does not read the active profile`);
  }
});
