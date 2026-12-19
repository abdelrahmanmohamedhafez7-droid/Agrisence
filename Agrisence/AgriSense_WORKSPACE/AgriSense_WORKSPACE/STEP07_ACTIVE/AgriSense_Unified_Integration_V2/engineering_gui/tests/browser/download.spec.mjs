import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { flattenExport, protectCsvCell } from "../../src/export.js";

const PORT = Number(process.env.QUALIFICATION_PORT ?? process.env.PORT ?? 8080);
const BASE = `http://127.0.0.1:${PORT}`;
const READING_TABLE = '#page-sensors table[data-role="sensor-readings"]';
const EDITOR_TABLE = '#page-sensors table[data-role="sensor-editor"]';

const SCENARIOS = ["nominal", "missing", "stale", "invalid", "fault", "conflicting"];

function qualityOf(label) {
  const map = {
    Good: "good", Degraded: "degraded", Stale: "stale", Invalid: "invalid",
    Conflicting: "conflict", Missing: "missing", Unknown: "unknown"
  };
  return map[label] ?? label.toLowerCase();
}

async function renderedRows(page) {
  return page.locator(`${READING_TABLE} tbody tr`).evaluateAll((rows) => rows.map((row) => {
    const cells = row.querySelectorAll("td");
    const channel = row.querySelector("button.channel-select");
    return {
      channel: channel?.dataset.channel ?? null,
      label: channel?.textContent.trim() ?? "",
      focusKey: channel?.dataset.focusKey ?? "",
      valueText: (cells[1]?.textContent ?? "").trim(),
      unit: (cells[2]?.textContent ?? "").trim(),
      provenance: (cells[3]?.textContent ?? "").trim(),
      quality: (cells[4]?.querySelector(".badge span:last-child")?.textContent ?? "").trim(),
      freshness: (cells[5]?.textContent ?? "").trim(),
      marker: (cells[6]?.textContent ?? "").trim()
    };
  }));
}

async function detail(page, channel) {
  const row = page.locator(`#page-sensors button.channel-select[data-channel="${channel}"]`);
  await row.click();
  const detailTable = page.locator("#page-sensors table").filter({ has: page.locator("thead th", { hasText: "Field" }) });
  return detailTable.locator("tbody tr").evaluateAll((rows) => rows.map((row) => {
    const cells = row.querySelectorAll("td");
    return [cells[0]?.textContent.trim() ?? "", cells[1]?.textContent.trim() ?? ""];
  }));
}

async function renderedState(page) {
  const rows = await renderedRows(page);
  for (const row of rows) {
    const fields = await detail(page, row.channel);
    row.timestampText = fields.find(([key]) => key === "timestamp")?.[1] ?? "";
  }
  return rows;
}

function assertChannelIdentity(rows) {
  expect(rows).toHaveLength(15);
  expect(new Set(rows.map((row) => row.channel)).size).toBe(15);
  expect(rows.every((row) => row.channel && row.label === row.channel)).toBe(true);
  expect(rows.every((row) => row.focusKey && row.focusKey.startsWith("channel-"))).toBe(true);
  expect(new Set(rows.map((row) => row.focusKey)).size).toBe(15);
}

function parseCsv(text) {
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

test.describe("Sensor Studio export bytes match the rendered effective state", () => {
  test("JSON and CSV downloads carry the selected readings, overrides and absence", async ({ page }) => {
    test.setTimeout(180_000);
    await page.goto(`${BASE}/#/sensors`);
    await expect(page.locator("#page-sensors")).toBeVisible();
    const readingRows = page.locator(`${READING_TABLE} tbody tr`);
    await expect(readingRows).toHaveCount(15);
    assertChannelIdentity(await renderedRows(page));

    const rendered = new Map();
    rendered.set("nominal", await renderedState(page));
    const scenarioSelect = page.locator('[data-focus-key="sensor-scenario"]');
    for (const scenario of SCENARIOS.slice(1)) {
      await scenarioSelect.selectOption({ label: scenario[0].toUpperCase() + scenario.slice(1) });
      const rows = await renderedState(page);
      assertChannelIdentity(rows);
      rendered.set(scenario, rows);
    }
    expect(rendered.get("missing").find((row) => row.channel === "flow_pulses").valueText).toBe("—");
    expect(rendered.get("stale").find((row) => row.channel === "float_high").freshness).toBe("stale");
    expect(qualityOf(rendered.get("invalid").find((row) => row.channel === "soil_moisture").quality)).toBe("invalid");
    expect(qualityOf(rendered.get("fault").find((row) => row.channel === "float_low").quality)).toBe("unknown");
    expect(qualityOf(rendered.get("conflicting").find((row) => row.channel === "temperature").quality)).toBe("conflict");

    await scenarioSelect.selectOption("missing");
    await page.goto(`${BASE}/#/settings`);
    await expect(page.locator("#page-settings")).toBeVisible();
    const scenarioDownloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: "Download JSON" }).click();
    const scenarioDownload = await scenarioDownloadPromise;
    const scenarioPayload = JSON.parse(await readFile(await scenarioDownload.path(), "utf8"));
    expect(scenarioPayload.sensor.scenario).toBe("missing");
    expect(scenarioPayload.sensor.recordCount).toBe(15);
    expect(scenarioPayload.sensor.readings.find((reading) => reading.channel === "flow_pulses")).toMatchObject({ value: null, quality: "missing" });

    await page.goto(`${BASE}/#/sensors`);
    await scenarioSelect.selectOption("nominal");
    const soilButton = page.locator('#page-sensors button.channel-select[data-channel="soil_moisture"]');
    await soilButton.click();
    const editorRow = page.locator(`${EDITOR_TABLE} tbody tr`).filter({ has: page.locator('input[data-channel="soil_moisture"]') });
    await editorRow.locator("input").fill("42.5");
    const applyLocal = editorRow.getByRole("button", { name: "Apply local value" });
    if ((page.viewportSize()?.width ?? 1280) <= 640) {
      // A real touch viewport must not scroll the whole document sideways or
      // clip the editor. The subsequent ordinary click still checks hit testing.
      await expect.poll(() => page.evaluate(() => {
        const root = document.documentElement;
        const wrap = document.querySelector('#page-sensors table[data-role="sensor-editor"]')?.parentElement;
        return Boolean(wrap && root.scrollWidth <= root.clientWidth + 1 && wrap.scrollWidth <= wrap.clientWidth + 1);
      })).toBe(true);
    }
    await applyLocal.scrollIntoViewIfNeeded();
    await applyLocal.click({ timeout: 10_000 });
    let soilRow = page.locator(`${READING_TABLE} tbody tr`).filter({ has: page.locator('button[data-channel="soil_moisture"]') });
    expect(await soilRow.locator("td").nth(1).textContent()).toContain("42.5");
    expect(await soilRow.locator("td").nth(4).locator(".badge span:last-child").textContent()).toBe("Good");

    const clearedRow = page.locator(`${EDITOR_TABLE} tbody tr`).filter({ has: page.locator('input[data-channel="soil_moisture"]') });
    await clearedRow.getByRole("button", { name: "Clear" }).click();
    soilRow = page.locator(`${READING_TABLE} tbody tr`).filter({ has: page.locator('button[data-channel="soil_moisture"]') });
    expect(await soilRow.locator("td").nth(1).textContent()).toBe("—");
    expect(await soilRow.locator("td").nth(4).locator(".badge span:last-child").textContent()).toBe("Missing");
    const cleared = await renderedState(page);
    assertChannelIdentity(cleared);

    await page.goto(`${BASE}/#/settings`);
    await expect(page.locator("#page-settings")).toBeVisible();
    const jsonDownloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: "Download JSON" }).click();
    const jsonDownload = await jsonDownloadPromise;
    expect(jsonDownload.suggestedFilename()).toBe("agrisense-workspace-export.json");
    const jsonPath = await jsonDownload.path();
    const payload = JSON.parse(await readFile(jsonPath, "utf8"));
    expect(payload.schema).toBe("agrisense.workspace-export/v1");
    expect(payload.viewStateSchema).toBe("agrisense.view-state/v1");
    expect(payload.sensor.scenario).toBe("nominal");
    expect(payload.sensor.recordCount).toBe(15);
    expect(payload.sensor.readings).toHaveLength(15);
    const exported = new Map(payload.sensor.readings.map((reading) => [reading.channel, reading]));
    for (const row of cleared) {
      const reading = exported.get(row.channel);
      expect(reading, `${row.channel} is exported`).toBeTruthy();
      expect(reading.quality).toBe(qualityOf(row.quality));
      expect(reading.freshness).toBe(row.freshness);
      expect(reading.provenance).toBe(row.provenance);
      expect(reading.synthetic).toBe(true);
      if (row.valueText === "—") expect(reading.value).toBeNull();
      else if (row.valueText === "true" || row.valueText === "false") expect(reading.value).toBe(row.valueText === "true");
      else expect(reading.value).toBe(Number(row.valueText.replace(/\s.*$/, "")));
      expect(reading.timestamp).toBe(row.timestampText === "—" ? null : row.timestampText);
    }
    expect(exported.get("flow_pulses").value).toBe(128);
    expect(exported.get("temperature").value).toBe(24.6);
    expect(exported.get("soil_moisture")).toMatchObject({
      value: null,
      quality: "missing",
      status: "locally_overridden_missing",
      baselineValue: 31.5,
      baselineQuality: "good",
      overrideApplied: true
    });

    const csvDownloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: "Download CSV" }).click();
    const csvDownload = await csvDownloadPromise;
    expect(csvDownload.suggestedFilename()).toBe("agrisense-workspace-export.csv");
    const csvPath = await csvDownload.path();
    const csvText = await readFile(csvPath, "utf8");
    const rows = parseCsv(csvText);
    expect(rows[0]).toEqual(["section", "key", "value", "type"]);
    const expected = flattenExport(payload);
    expect(rows.length - 1).toBe(expected.length);
    const byKey = new Map(rows.slice(1).map((cells) => [`${cells[0]}/${cells[1]}`, cells]));
    for (const row of expected) {
      const cells = byKey.get(`${row.section}/${row.key}`);
      expect(cells, `${row.section}/${row.key}`).toBeTruthy();
      expect(cells[2]).toBe(protectCsvCell(row.value));
      expect(cells[3]).toBe(row.type);
    }
  });
});
