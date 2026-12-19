import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { CHANNEL_DEFINITIONS, CHANNEL_IDS } from "../src/domain/channels.js";
import { nominalReadings } from "../src/fixtures/channels.js";
import { applySensorOverrides, projectSensorState, readingsForScenario } from "../src/domain/sensorState.js";
import { buildViewState } from "../src/viewState.js";
import { flattenExport, protectCsvCell, toCsv } from "../src/export.js";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "..");
const read = (relative) => fs.readFileSync(path.join(ROOT, relative), "utf8");

let jsdom = null;
try { jsdom = await import("jsdom"); } catch { jsdom = null; }

const domTest = jsdom
  ? test
  : test.skip;

function renderedValue(text) {
  if (text === "—") return null;
  if (text === "true") return true;
  if (text === "false") return false;
  return Number(text.replace(/\s.*$/, ""));
}

function qualityOf(label) {
  const map = {
    Good: "good", Degraded: "degraded", Stale: "stale", Invalid: "invalid",
    Conflicting: "conflict", Missing: "missing", Unknown: "unknown"
  };
  return map[label] ?? label.toLowerCase();
}

/** Boots the committed application and captures the bytes of the real Download handlers. */
async function boot(hash = "#/sensors") {
  const html = read("index.html");
  const dom = new jsdom.JSDOM(html, { url: `http://127.0.0.1:8080${hash}`, runScripts: "outside-only" });
  const { window } = dom;
  const downloads = [];
  const blobs = new Map();
  let sequence = 0;
  URL.createObjectURL = (blob) => {
    const url = `blob:agrisense-test/${sequence++}`;
    blobs.set(url, blob);
    return url;
  };
  URL.revokeObjectURL = () => {};
  window.HTMLAnchorElement.prototype.click = function click() {
    downloads.push({ href: this.getAttribute("href"), download: this.download });
    if (typeof this.preventDefault === "function") this.preventDefault();
  };
  globalThis.window = window;
  globalThis.document = window.document;
  Object.defineProperty(globalThis, "navigator", { value: window.navigator, configurable: true });
  Object.defineProperty(globalThis, "sessionStorage", { value: window.sessionStorage, configurable: true });
  Object.defineProperty(globalThis, "location", { value: window.location, configurable: true });
  globalThis.Event = window.Event;
  await import(`file://${path.join(ROOT, "src/main.js")}?download=${Date.now()}-${sequence}`);
  return { dom, window, downloads, blobs };
}

function textOf(node) {
  return node ? node.textContent.trim() : "";
}

function sensorTable(window) {
  return window.document.querySelector("#page-sensors table tbody");
}

/** Reads the rendered rows plus the selected-channel detail table. */
function captureRendered(window) {
  const rows = Array.from(sensorTable(window).querySelectorAll("tr"));
  const rendered = rows.map((tr) => {
    const cells = tr.querySelectorAll("td");
    const channelButton = cells[0].querySelector("button");
    const channel = channelButton.dataset.channel;
    const qualityNode = cells[4].querySelector(".badge span:last-child");
    return {
      channel,
      label: channelButton.textContent.trim(),
      focusKey: channelButton.dataset.focusKey,
      valueText: textOf(cells[1]),
      unit: textOf(cells[2]),
      provenance: textOf(cells[3]),
      quality: qualityOf(textOf(qualityNode)),
      freshness: textOf(cells[5]),
      marker: textOf(cells[6])
    };
  });
  for (const entry of rendered) {
    const button = Array.from(sensorTable(window).querySelectorAll("button.channel-select"))
      .find((candidate) => candidate.dataset.channel === entry.channel);
    button.click();
    const detailTable = Array.from(window.document.querySelectorAll("#page-sensors table"))
      .find((table) => textOf(table.querySelector("thead th")) === "Field");
    const fields = new Map();
    for (const tr of detailTable.querySelectorAll("tbody tr")) {
      const cells = tr.querySelectorAll("td");
      fields.set(textOf(cells[0]), textOf(cells[1]));
    }
    entry.timestampText = fields.get("timestamp") ?? "";
    entry.detailQuality = fields.get("quality") ?? "";
    entry.detailValue = fields.get("raw value") ?? "";
  }
  return rendered;
}

function csvRows(text) {
  const rows = [];
  let row = [];
  let field = "";
  let quoted = false;
  for (let index = 0; index < text.length; index += 1) {
    const character = text[index];
    if (quoted) {
      if (character === "\"") {
        if (text[index + 1] === "\"") { field += "\""; index += 1; }
        else quoted = false;
      } else field += character;
    } else if (character === "\"") quoted = true;
    else if (character === ",") { row.push(field); field = ""; }
    else if (character === "\n") { row.push(field); rows.push(row); row = []; field = ""; }
    else if (character !== "\r") field += character;
  }
  if (field !== "" || row.length) { row.push(field); rows.push(row); }
  return rows;
}

if (!jsdom) {
  domTest("the application download regression executes with pinned jsdom", { skip: "jsdom is not installed" }, () => {});
} else {
  domTest("the application download regression executes with pinned jsdom", async () => {
    const { window, downloads, blobs } = await boot("#/sensors");
    assert.equal(sensorTable(window).querySelectorAll("tr").length, 15, "Sensor Studio renders fifteen records");

    const nominal = captureRendered(window);
    assert.equal(nominal.length, 15);
    assert.equal(new Set(nominal.map((entry) => entry.channel)).size, 15);
    assert.ok(nominal.every((entry) => entry.label === entry.channel && entry.label.length > 0));
    assert.equal(new Set(nominal.map((entry) => entry.focusKey)).size, 15);
    assert.ok(nominal.every((entry) => entry.focusKey === `channel-${entry.channel}`));
    const nominalFlow = nominal.find((entry) => entry.channel === "flow_pulses");
    assert.equal(nominalFlow.valueText, "128", "the nominal pulse count is rendered, not substituted");

    const scenarios = ["nominal", "missing", "stale", "invalid", "fault", "conflicting"];
    const renderedByScenario = new Map();
    renderedByScenario.set("nominal", nominal);
    const select = window.document.querySelector('[data-focus-key="sensor-scenario"]');
    for (const scenario of scenarios.slice(1)) {
      select.value = scenario;
      select.dispatchEvent(new window.Event("change"));
      const rendered = captureRendered(window);
      assert.equal(rendered.length, 15, `${scenario} keeps every channel identity`);
      assert.equal(new Set(rendered.map((entry) => entry.channel)).size, 15, `${scenario} keeps distinct identities`);
      renderedByScenario.set(scenario, rendered);
      if (scenario === "missing") {
        const missing = rendered.find((entry) => entry.channel === "flow_pulses");
        assert.equal(missing.valueText, "—", "a missing reading is never rendered as zero");
        assert.equal(missing.quality, "missing");
      }
      if (scenario === "invalid") {
        const invalid = rendered.find((entry) => entry.channel === "soil_moisture");
        assert.equal(invalid.quality, "invalid");
      }
      if (scenario === "fault") {
        const fault = rendered.find((entry) => entry.channel === "float_low");
        assert.equal(fault.quality, "unknown");
        assert.equal(fault.valueText, "—");
      }
      if (scenario === "conflicting") {
        const conflict = rendered.find((entry) => entry.channel === "temperature");
        assert.equal(conflict.quality, "conflict");
      }
      if (scenario === "stale") {
        const stale = rendered.find((entry) => entry.channel === "float_high");
        assert.equal(stale.freshness, "stale");
      }
    }

    // The selected scenario, not the journey fixture, must drive the export.
    select.value = "missing";
    select.dispatchEvent(new window.Event("change"));
    window.location.hash = "#/settings";
    window.dispatchEvent(new window.Event("hashchange"));
    Array.from(window.document.querySelectorAll("#page-settings button"))
      .find((button) => button.textContent === "Download JSON").click();
    const scenarioBlob = blobs.get(downloads[0].href);
    const scenarioPayload = JSON.parse(await scenarioBlob.text());
    const scenarioFlow = scenarioPayload.sensor.readings.find((reading) => reading.channel === "flow_pulses");
    assert.equal(scenarioPayload.sensor.scenario, "missing");
    assert.equal(scenarioFlow.value, null);
    assert.equal(scenarioFlow.quality, "missing");
    assert.equal(scenarioPayload.sensor.recordCount, 15);

    window.location.hash = "#/sensors";
    window.dispatchEvent(new window.Event("hashchange"));
    // A local edit must change the rendered quality and the exported quality together.
    select.value = "nominal";
    select.dispatchEvent(new window.Event("change"));
    const soilButton = Array.from(sensorTable(window).querySelectorAll("button.channel-select"))
      .find((button) => button.dataset.channel === "soil_moisture");
    soilButton.click();
    const soilRow = Array.from(window.document.querySelectorAll("#page-sensors table tbody tr"))
      .find((tr) => tr.querySelector("button")?.dataset.channel === "soil_moisture");
    const editorRow = Array.from(window.document.querySelectorAll("#page-sensors table tbody tr"))
      .find((tr) => tr.querySelector("input")?.dataset.channel === "soil_moisture");
    const input = editorRow.querySelector("input");
    input.value = "42.5";
    Array.from(editorRow.querySelectorAll("button")).find((button) => button.textContent === "Apply local value").click();
    const edited = captureRendered(window);
    const editedSoil = edited.find((entry) => entry.channel === "soil_moisture");
    assert.equal(editedSoil.valueText, "42.5 %VWC", "the edited value is rendered");
    assert.equal(editedSoil.quality, "good", "an edited numeric value renders as good quality");

    const clearedRow = Array.from(window.document.querySelectorAll("#page-sensors table tbody tr"))
      .find((tr) => tr.querySelector("input")?.dataset.channel === "soil_moisture");
    Array.from(clearedRow.querySelectorAll("button")).find((button) => button.textContent === "Clear").click();
    const cleared = captureRendered(window);
    const clearedSoil = cleared.find((entry) => entry.channel === "soil_moisture");
    assert.equal(clearedSoil.valueText, "—", "a cleared override renders as missing");
    assert.equal(clearedSoil.quality, "missing", "a cleared override never renders as good quality");

    // JSON download: the bytes must describe the rendered effective state.
    window.location.hash = "#/settings";
    window.dispatchEvent(new window.Event("hashchange"));
    const jsonButton = Array.from(window.document.querySelectorAll("#page-settings button"))
      .find((button) => button.textContent === "Download JSON");
    assert.ok(jsonButton, "the real JSON download control is rendered");
    jsonButton.click();
    assert.equal(downloads.length, 2);
    const jsonBlob = blobs.get(downloads[1].href);
    assert.ok(jsonBlob, "the download handler created a Blob");
    const jsonText = await jsonBlob.text();
    const payload = JSON.parse(jsonText);
    assert.equal(payload.schema, "agrisense.workspace-export/v1");
    assert.equal(payload.viewStateSchema, "agrisense.view-state/v1");
    assert.equal(payload.sensor.scenario, "nominal");
    assert.equal(payload.sensor.recordCount, 15);
    assert.equal(payload.sensor.readings.length, 15);
    assert.equal(payload.sensor.localOverrides.length, 1, "the cleared override remains visible as a local edit");
    assert.equal(payload.sensor.localOverrides[0].channel, "soil_moisture");
    assert.equal(payload.sensor.localOverrides[0].effectiveValue, null);
    assert.equal(payload.sensor.localOverrides[0].baselineValue, 31.5);
    assert.deepEqual([...payload.sensor.presentChannels].sort(), [...CHANNEL_IDS].sort());

    const exported = new Map(payload.sensor.readings.map((reading) => [reading.channel, reading]));
    for (const entry of cleared) {
      const reading = exported.get(entry.channel);
      assert.ok(reading, `${entry.channel} is exported`);
      assert.equal(reading.label, CHANNEL_DEFINITIONS[entry.channel].label, `${entry.channel} keeps its label`);
      assert.equal(reading.unit, entry.unit);
      assert.equal(reading.provenance, entry.provenance);
      assert.equal(reading.quality, entry.quality, `${entry.channel} exports the rendered quality`);
      assert.equal(reading.freshness, entry.freshness, `${entry.channel} exports the rendered freshness`);
      assert.equal(reading.synthetic, true);
      assert.equal(reading.overrideApplied, entry.channel === "soil_moisture", `${entry.channel} records its local-override status`);
      if (entry.valueText === "—") {
        assert.equal(reading.value, null);
        if (entry.channel !== "soil_moisture") assert.equal(reading.baselineValue, null);
      } else {
        assert.equal(reading.value, renderedValue(entry.valueText), `${entry.channel} exports the rendered value`);
      }
      if (entry.timestampText === "—") assert.equal(reading.timestamp, null);
      else assert.equal(reading.timestamp, entry.timestampText);
      if (entry.channel === "soil_moisture") {
        assert.equal(reading.value, null, "the cleared override exports no value");
        assert.equal(reading.quality, "missing", "the cleared override exports missing quality");
        assert.equal(reading.status, "locally_overridden_missing");
        assert.equal(reading.baselineValue, 31.5, "the baseline value survives a cleared override");
        assert.equal(reading.baselineQuality, "good");
      }
    }
    assert.equal(exported.get("flow_pulses").value, 128, "the selected Sensor Studio reading is exported");
    assert.equal(exported.get("temperature").value, 24.6);

    // CSV download: the same leaf set, serialized as rows.
    const csvButton = Array.from(window.document.querySelectorAll("#page-settings button"))
      .find((button) => button.textContent === "Download CSV");
    csvButton.click();
    assert.equal(downloads.length, 3);
    const csvBlob = blobs.get(downloads[2].href);
    assert.ok(csvBlob, "the CSV handler created a Blob");
    const csvText = await csvBlob.text();
    const rows = csvRows(csvText);
    assert.deepEqual(rows[0], ["section", "key", "value", "type"]);
    const expected = flattenExport(payload);
    assert.equal(rows.length - 1, expected.length, "CSV carries one row per JSON leaf");
    const byKey = new Map(rows.slice(1).map((cells) => [`${cells[0]}/${cells[1]}`, cells]));
    for (const row of expected) {
      const cells = byKey.get(`${row.section}/${row.key}`);
      assert.ok(cells, `CSV carries ${row.section}/${row.key}`);
      const expectedValue = row.value === null ? "" : String(row.value);
      assert.equal(cells[2], expectedValue, `${row.key} has the same value in CSV and JSON`);
      assert.equal(cells[3], row.type, `${row.key} keeps its type in CSV`);
    }
    assert.equal(byKey.size, expected.length);
  });
}

test("a cleared override projects as missing, never as good-quality null", () => {
  const readings = nominalReadings();
  const cleared = applySensorOverrides(readings, { soil_moisture: null });
  const soil = cleared.find((entry) => entry.channel === "soil_moisture");
  assert.equal(soil.value, null);
  assert.equal(soil.quality, "missing");
  const projected = projectSensorState(readings, { soil_moisture: null });
  const record = projected.readings.find((entry) => entry.channel === "soil_moisture");
  assert.equal(record.value, null);
  assert.equal(record.quality, "missing");
  assert.equal(record.status, "locally_overridden_missing");
  assert.equal(record.baselineValue, 31.5);
  assert.equal(record.baselineQuality, "good");
  assert.equal(record.overrideApplied, true);
});

test("the shared projection keeps null, zero and false distinct", () => {
  const readings = [
    { channel: "soil_moisture", value: 0, unit: "%VWC", provenance: "synthetic", quality: "good", timestamp: "2026-12-12T09:15:00Z", synthetic: true },
    { channel: "float_low", value: false, unit: "boolean", provenance: "synthetic", quality: "good", timestamp: "2026-12-12T09:15:00Z", synthetic: true },
    { channel: "flow_pulses", value: null, unit: "count", provenance: "synthetic", quality: "missing", timestamp: null, synthetic: true }
  ];
  const projected = projectSensorState(readings, {});
  const byChannel = new Map(projected.readings.map((entry) => [entry.channel, entry]));
  assert.equal(byChannel.get("soil_moisture").value, 0);
  assert.equal(byChannel.get("float_low").value, false);
  assert.equal(byChannel.get("flow_pulses").value, null);
  assert.equal(byChannel.get("float_low").quality, "good");
  assert.equal(byChannel.get("flow_pulses").quality, "missing");
});

test("every scenario keeps all fifteen channels and keeps absence explicit", () => {
  const snapshot = { nominalReadings: nominalReadings() };
  for (const scenario of ["nominal", "missing", "stale", "invalid", "fault", "conflicting"]) {
    const readings = readingsForScenario(snapshot, scenario);
    assert.equal(readings.length, 15, `${scenario} keeps fifteen channels`);
    assert.deepEqual(readings.map((entry) => entry.channel).sort(), [...CHANNEL_IDS].sort());
  }
  const missing = readingsForScenario(snapshot, "missing").find((entry) => entry.channel === "flow_pulses");
  assert.equal(missing.value, null);
  assert.equal(missing.quality, "missing");
  const nominal = readingsForScenario(snapshot, "nominal").find((entry) => entry.channel === "flow_pulses");
  assert.equal(nominal.value, 128);
});

test("the current-view snapshot reads the supplied readings, not journey fixtures", () => {
  const view = buildViewState({ readings: nominalReadings(), sensorScenario: "nominal" });
  assert.equal(view.sensor.recordCount, 15);
  assert.equal(view.sensor.readings.find((entry) => entry.channel === "flow_pulses").value, 128);
  assert.equal(view.sensor.readings.find((entry) => entry.channel === "temperature").value, 24.6);
});

test("the Download handler supplies the selected scenario readings", () => {
  const source = read("src/main.js");
  assert.match(source, /readings: readingsForScenario\(snapshot, sensorScenario\)/);
  assert.doesNotMatch(source, /readings: snapshot\?\.nominalReadings/);
});

test("a negative numeric reading stays numeric rather than becoming formula text", () => {
  const readings = nominalReadings().map((entry) => entry.channel === "temperature" ? Object.freeze({ ...entry, value: -4.5 }) : entry);
  const projected = projectSensorState(readings, {});
  const temperature = projected.readings.find((entry) => entry.channel === "temperature");
  assert.equal(temperature.value, -4.5);
  assert.equal(typeof temperature.value, "number");
  assert.equal(temperature.quality, "good");
  assert.equal(protectCsvCell(temperature.value), "-4.5");
  assert.equal(protectCsvCell("-4.5"), "'-4.5");
  assert.match(toCsv({ sensor: { temperature: temperature.value } }), /sensor,temperature,-4\.5,number\r\n/);
});
