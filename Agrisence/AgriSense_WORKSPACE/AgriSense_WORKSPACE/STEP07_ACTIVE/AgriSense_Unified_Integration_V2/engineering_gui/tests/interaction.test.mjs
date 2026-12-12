import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "..");
const read = (relative) => fs.readFileSync(path.join(ROOT, relative), "utf8");

test("the sensor filter keeps a stable focus key and a controlled value", () => {
  const source = read("src/pages/sensors.js");
  assert.match(source, /dataset\.focusKey = "sensor-search"/);
  assert.match(source, /search\.value = query/);
  assert.match(source, /search\.addEventListener\("input"/);
});

test("the sensor table distinguishes missing from zero and false", () => {
  const source = read("src/pages/sensors.js");
  assert.match(source, /reading\.value === null \|\| reading\.value === undefined/);
  assert.doesNotMatch(source, /missing: !reading\.value/);
  assert.match(source, /if \(absent\) return "—";/);
  assert.match(source, /valueTextFor\(reading\)/);
});

test("sensor scenarios are selectable and keep every channel identity", () => {
  const source = read("src/pages/sensors.js");
  assert.match(source, /SENSOR_SCENARIOS/);
  assert.match(source, /readingsForScenario\(snapshot, scenarioId\)/);
  assert.match(source, /onScenarioChange/);
  assert.match(source, /dataset\.focusKey = "sensor-scenario"/);
  assert.match(source, /Freshness is reported separately from quality/);
});

test("local edit feedback survives a rerender", () => {
  const source = read("src/pages/sensors.js");
  assert.match(source, /ctx\.editorMessage/);
});

test("channel selection is keyboard-operable and reports its pressed state", () => {
  const source = read("src/pages/sensors.js");
  assert.match(source, /button\.type = "button"/);
  assert.match(source, /setAttribute\("aria-pressed"/);
  assert.match(source, /onSelectChannel\?\.\(row\[0\]\.channel\)/);
});

test("the renderer restores focus and caret after a rebuild", () => {
  const source = read("src/main.js");
  assert.match(source, /function captureFocus\(\)/);
  assert.match(source, /function restoreFocus\(/);
  assert.match(source, /const focusToken = captureFocus\(\)/);
  assert.match(source, /restoreFocus\(focusToken\)/);
  assert.match(source, /setSelectionRange\(token\.start, token\.end\)/);
});

test("a disabled profile exposes an explicit recovery path", () => {
  const source = read("src/main.js");
  assert.match(source, /Return to MOCK fixtures/);
  assert.match(source, /function resetToMock\(\)/);
  assert.match(source, /state\.unavailable\(lastError\)/);
});

test("locale and theme pressed states are synchronized with the active value", () => {
  const source = read("src/main.js");
  assert.match(source, /dom\.localeToggle\.setAttribute\("aria-pressed", String\(next === "ar"\)\)/);
  assert.match(source, /dom\.themeToggle\.setAttribute\("aria-pressed", String\(theme\.theme === "dark"\)\)/);
});

test("the read-only adapter refuses prototype-inherited endpoint names", () => {
  const source = read("src/api/readOnlyAdapter.js");
  assert.match(source, /Object\.prototype\.hasOwnProperty\.call\(READ_ONLY_ENDPOINTS, key\)/);
  assert.match(source, /allowBackendAccess/);
  assert.match(source, /isolationVerified/);
  assert.match(source, /projectResponse\(key, payload\)/);
});

test("the static server defaults to loopback and rejects dotfiles", () => {
  const source = read("serve.mjs");
  assert.match(source, /DEFAULT_HOST = "127\.0\.0\.1"/);
  assert.match(source, /refusing to bind/);
  assert.match(source, /Hidden files and directories are not served/);
  assert.match(source, /double-encoded/i);
});

// Optional DOM-level exercise. jsdom is not a package dependency; when it is
// unavailable the static invariants above still run.
let jsdom = null;
try {
  jsdom = await import("jsdom");
} catch {
  jsdom = null;
}

const domTest = jsdom
  ? test("sensor filtering and selection survive a rebuild", async () => {
      const html = read("index.html");
      const dom = new jsdom.JSDOM(html, {
        url: "http://127.0.0.1:8080/#/sensors",
        runScripts: "outside-only"
      });
      const { window } = dom;
      globalThis.window = window;
      globalThis.document = window.document;
      try { Object.defineProperty(globalThis, "navigator", { value: window.navigator, configurable: true }); } catch { /* read-only */ }
      try { Object.defineProperty(globalThis, "sessionStorage", { value: window.sessionStorage, configurable: true }); } catch { /* read-only */ }
      try { Object.defineProperty(globalThis, "location", { value: window.location, configurable: true }); } catch { /* read-only */ }
      globalThis.Event = window.Event;

      await import(`file://${path.join(ROOT, "src/main.js")}?dom=filter`);

      const search = window.document.querySelector('[data-focus-key="sensor-search"]');
      assert.ok(search, "the filter input exists");
      search.focus();
      search.value = "temp";
      search.dispatchEvent(new window.Event("input", { bubbles: true }));

      const rebuilt = window.document.querySelector('[data-focus-key="sensor-search"]');
      assert.equal(rebuilt.value, "temp", "typed input is preserved");
      assert.equal(window.document.activeElement, rebuilt, "focus returns to the filter input");

      const button = window.document.querySelector('[data-channel="temperature"]');
      assert.ok(button, "the matching channel row is rendered");
      button.click();
      const pressed = window.document.querySelector('[data-channel="temperature"]');
      assert.equal(pressed.getAttribute("aria-pressed"), "true");
      assert.match(window.document.getElementById("page-sensors").textContent, /raw value/);
    })
  : test("sensor filtering and selection", { skip: "jsdom is not installed" }, () => {});

const domTest2 = jsdom
  ? test("journey selection and sensor scenario switching render their contracts", async () => {
      const html = read("index.html");
      const dom = new jsdom.JSDOM(html, {
        url: "http://127.0.0.1:8080/#/journeys",
        runScripts: "outside-only"
      });
      const { window } = dom;
      globalThis.window = window;
      globalThis.document = window.document;
      try { Object.defineProperty(globalThis, "navigator", { value: window.navigator, configurable: true }); } catch { /* read-only */ }
      try { Object.defineProperty(globalThis, "sessionStorage", { value: window.sessionStorage, configurable: true }); } catch { /* read-only */ }
      try { Object.defineProperty(globalThis, "location", { value: window.location, configurable: true }); } catch { /* read-only */ }
      globalThis.Event = window.Event;
      await import(`file://${path.join(ROOT, "src/main.js")}?dom=journeys`);

      const cards = Array.from(window.document.querySelectorAll("[data-journey]"));
      assert.equal(cards.length, 6, "six journey cards render");
      for (const card of cards) {
        card.click();
        const page = window.document.getElementById("page-journeys");
        assert.match(page.textContent, /Journey contract/, `${card.dataset.journey} renders its contract`);
        assert.match(page.textContent, /Component applicability/, `${card.dataset.journey} renders applicability`);
      }
      // Return to a crop-constrained journey before testing a mismatch.
      cards[0].click();
      const cropSelect = window.document.querySelector('[aria-label="Crop for this scenario view"]');
      cropSelect.value = "cucumber";
      cropSelect.dispatchEvent(new window.Event("change", { bubbles: true }));
      const mismatched = window.document.getElementById("page-journeys").textContent;
      assert.match(mismatched, /NO_CORRESPONDING_FIXTURE_RESULT/, "a crop mismatch suppresses the fixture result");
      assert.match(mismatched, /fixture match/, "the fixture-match fact row remains visible");

      window.location.hash = "#/sensors";
      window.dispatchEvent(new window.Event("hashchange"));
      const scenarioSelect = window.document.querySelector('[data-focus-key="sensor-scenario"]');
      assert.ok(scenarioSelect, "the scenario selector exists");
      scenarioSelect.value = "missing";
      scenarioSelect.dispatchEvent(new window.Event("change", { bubbles: true }));
      const sensorText = window.document.getElementById("page-sensors").textContent;
      assert.match(sensorText, /missing: flow_pulses is absent/);
      assert.equal(window.document.querySelectorAll("button.channel-select").length, 15, "all fifteen channels remain selectable");
    })
  : test("journey and scenario interaction", { skip: "jsdom is not installed" }, () => {});

domTest;
domTest2;
