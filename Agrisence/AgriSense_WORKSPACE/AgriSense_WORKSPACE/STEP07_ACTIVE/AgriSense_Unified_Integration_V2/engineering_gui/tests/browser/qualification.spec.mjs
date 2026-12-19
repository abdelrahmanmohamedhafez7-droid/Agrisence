import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";

const PORT = Number(process.env.QUALIFICATION_PORT ?? process.env.PORT ?? 8080);
const BASE = `http://127.0.0.1:${PORT}`;
const BASE_ORIGIN = new URL(BASE).origin;

const PAGES = [
  "overview",
  "sensors",
  "journeys",
  "diagnostics",
  "irrigation",
  "ventilation",
  "camera",
  "alerts",
  "settings"
];

function originOf(url) {
  try { return new URL(url).origin; } catch { return ""; }
}

function recordPage(page) {
  const state = {
    consoleErrors: [],
    pageErrors: [],
    externalRequests: [],
    failedRequests: [],
    nonGetRequests: []
  };
  page.on("console", (message) => {
    if (message.type() === "error") state.consoleErrors.push(message.text());
  });
  page.on("pageerror", (error) => state.pageErrors.push(String(error)));
  page.on("request", (request) => {
    const url = request.url();
    const origin = originOf(url);
    if (origin === BASE_ORIGIN && request.method() !== "GET") {
      state.nonGetRequests.push(`${request.method()} ${url}`);
    }
    if (origin !== BASE_ORIGIN && !url.startsWith("data:") && !url.startsWith("blob:")) {
      state.externalRequests.push(url);
    }
  });
  page.on("requestfailed", (request) => {
    state.failedRequests.push(`${request.url()} ${request.failure()?.errorText ?? ""}`);
  });
  return state;
}

async function goto(page, name) {
  await page.click(`[data-page-link="${name}"]`);
  await expect(page.locator(`#page-${name}`)).toBeVisible();
}

test.describe("AgriSense engineering GUI — browser qualification", () => {
  test.beforeEach(async ({ page }) => {
    page.state = recordPage(page);
    await page.goto(BASE);
    await expect(page.locator("#main-content")).toBeVisible();
  });

  for (const pageName of PAGES) {
    test(`navigates to ${pageName} and renders one visible page`, async ({ page }) => {
      await goto(page, pageName);
      const visible = await page.locator(".page:not([hidden])").count();
      expect(visible).toBe(1);
      expect(page.state.pageErrors).toEqual([]);
      expect(page.state.consoleErrors).toEqual([]);
    });
  }

  test("back and forward navigation restore pages", async ({ page }) => {
    await goto(page, "sensors");
    await page.goBack();
    await expect(page.locator("#page-overview")).toBeVisible();
    await expect(page.locator("#page-sensors")).toBeHidden();
    await expect(page.locator('[data-page-link="overview"]')).toHaveAttribute("aria-current", "page");
    await page.goForward();
    await expect(page.locator("#page-sensors")).toBeVisible();
    await expect(page.locator("#page-overview")).toBeHidden();
    await expect(page.locator('[data-page-link="sensors"]')).toHaveAttribute("aria-current", "page");
  });

  test("repeated typing preserves focus, caret and complete input", async ({ page }) => {
    await goto(page, "sensors");
    const search = page.locator('[data-focus-key="sensor-search"]');
    await search.click();
    await search.press("End");
    await search.type("temperature", { delay: 20 });
    await expect(search).toHaveValue("temperature");
    await expect(search).toBeFocused();
    const rebuilt = page.locator('[data-focus-key="sensor-search"]');
    await expect(rebuilt).toHaveValue("temperature");
    await expect(rebuilt).toBeFocused();
  });

  test("channel selection exposes a pressed state and a detail panel", async ({ page }) => {
    await goto(page, "sensors");
    const button = page.locator('button[data-channel="temperature"]');
    await expect(button).toHaveAttribute("aria-pressed", "false");
    await button.click();
    await expect(page.locator('button[data-channel="temperature"]')).toHaveAttribute("aria-pressed", "true");
    await expect(page.locator("#page-sensors")).toContainText("raw value");
  });

  test("sensor scenarios switch without losing channel identities", async ({ page }) => {
    await goto(page, "sensors");
    const scenario = page.locator('[data-focus-key="sensor-scenario"]');
    await scenario.selectOption("missing");
    await expect(page.locator("#page-sensors")).toContainText("flow_pulses is absent");
    await expect(page.locator("button.channel-select")).toHaveCount(15);
    await scenario.selectOption("stale");
    await expect(page.locator("#page-sensors")).toContainText("Freshness is reported separately");
  });

  test("journey selection renders a contract for all six journeys", async ({ page }) => {
    await goto(page, "journeys");
    const cards = page.locator("[data-journey]");
    await expect(cards).toHaveCount(6);
    for (let index = 0; index < 6; index += 1) {
      await cards.nth(index).click();
      const pageText = page.locator("#page-journeys");
      await expect(pageText).toContainText("Journey contract");
      await expect(pageText).toContainText("Component applicability");
      await expect(pageText).toContainText("fixture-required input");
    }
  });

  test("journey crop mismatch suppresses the fixture result", async ({ page }) => {
    await goto(page, "journeys");
    const crop = page.locator('[aria-label="Crop for this scenario view"]');
    await crop.selectOption("cucumber");
    const text = await page.locator("#page-journeys").textContent();
    expect(text).toContain("NO_CORRESPONDING_FIXTURE_RESULT");
    expect(text).toContain("fixture match");
  });

  test("theme and locale switch with synchronized pressed state", async ({ page }) => {
    const locale = page.locator("#locale-toggle");
    const theme = page.locator("#theme-toggle");
    await locale.click();
    await expect(page.locator("html")).toHaveAttribute("lang", "ar");
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await expect(locale).toHaveAttribute("aria-pressed", "true");
    await theme.click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await expect(theme).toHaveAttribute("aria-pressed", "true");
    await locale.click();
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
  });

  test("responsive layout keeps critical controls inside the viewport", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await goto(page, "settings");
    const clipped = await page.evaluate(() => {
      const width = document.documentElement.clientWidth;
      const selectors = ["#profile-select", "#locale-toggle", "#theme-toggle", ".button-row button"];
      return selectors.flatMap((selector) => Array.from(document.querySelectorAll(selector)).map((element) => {
        const rect = element.getBoundingClientRect();
        return { selector, left: rect.left, right: rect.right };
      })).filter((rect) => rect.left < -1 || rect.right > width + 1);
    });
    expect(clipped).toEqual([]);
    const wrap = page.locator(".table-wrap").first();
    await expect(wrap).toBeVisible();
    const overflow = await wrap.evaluate((node) => getComputedStyle(node).overflowX);
    expect(["auto", "scroll"]).toContain(overflow);
  });

  test("keyboard navigation reaches a channel button and activates it", async ({ page }) => {
    await goto(page, "sensors");
    let tag = "";
    let channel = "";
    for (let index = 0; index < 60 && tag !== "BUTTON"; index += 1) {
      await page.keyboard.press("Tab");
      tag = await page.evaluate(() => document.activeElement?.tagName ?? "");
      channel = await page.evaluate(() => document.activeElement?.dataset?.channel ?? "");
    }
    expect(tag).toBe("BUTTON");
    expect(channel).toBe("temperature");
    await page.keyboard.press("Space");
    await expect(page.locator('button[data-channel="temperature"]')).toHaveAttribute("aria-pressed", "true");
  });

  test("ventilation A/B partial failure is not aggregated", async ({ page }) => {
    await goto(page, "ventilation");
    const buttons = page.locator("#page-ventilation button");
    const count = await buttons.count();
    let clicked = false;
    for (let index = 0; index < count; index += 1) {
      const label = await buttons.nth(index).textContent();
      if (label.startsWith("a fault")) {
        await buttons.nth(index).click();
        clicked = true;
        break;
      }
    }
    expect(clicked).toBe(true);
    const pageNode = page.locator("#page-ventilation");
    await expect(pageNode).toHaveAttribute("data-combined-success", "false");
    await expect(page.locator('#page-ventilation [data-outcome="fault"]')).toHaveCount(1);
    await expect(pageNode).toContainText("no aggregate success");
  });

  test("profile rejection and forced-invalid recovery", async ({ page }) => {
    const select = page.locator("#profile-select");
    await select.selectOption("READ_ONLY_BACKEND");
    await expect(select).toHaveValue("MOCK");
    await expect(page.locator("#main-content")).toContainText("disabled");
    await select.evaluate((node) => {
      node.value = "constructor";
      node.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await expect(select).toHaveValue("MOCK");
    expect(page.state.pageErrors).toEqual([]);
  });

  test("confirmed local reset clears local selections and cancel preserves them", async ({ page }) => {
    await goto(page, "sensors");
    await page.locator('[data-focus-key="sensor-search"]').fill("temperature");
    await page.locator('button[data-channel="temperature"]').click();
    await goto(page, "journeys");
    await page.locator('[data-journey="open_field:plant_selected_crop"]').click();
    await goto(page, "settings");
    const reset = page.locator("#page-settings").getByRole("button", { name: "Reset session-local scenarios", exact: true });
    await reset.click();
    const confirmGroup = page.locator(".reset-confirm");
    await expect(confirmGroup).toBeVisible();
    await expect(confirmGroup).toHaveAttribute("role", "group");
    await confirmGroup.getByRole("button", { name: "Cancel", exact: true }).click();
    await expect(confirmGroup).toHaveCount(0);
    await goto(page, "sensors");
    await expect(page.locator('[data-focus-key="sensor-search"]')).toHaveValue("temperature");
    await expect(page.locator('button[data-channel="temperature"]')).toHaveAttribute("aria-pressed", "true");
    await goto(page, "journeys");
    await expect(page.locator('[data-journey="open_field:plant_selected_crop"]')).toHaveAttribute("aria-pressed", "true");
    await goto(page, "settings");
    await page.locator("#page-settings").getByRole("button", { name: "Reset session-local scenarios", exact: true }).click();
    await page.locator(".reset-confirm").getByRole("button", { name: "Confirm reset", exact: true }).click();
    await expect(page.locator(".reset-confirm")).toHaveCount(0);
    await expect(page.locator("#locale-toggle")).toHaveAttribute("aria-pressed", "false");
    await expect(page.locator("#theme-toggle")).toHaveAttribute("aria-pressed", "false");
    expect(page.state.nonGetRequests).toEqual([]);
    expect(page.state.externalRequests).toEqual([]);
    await goto(page, "sensors");
    await expect(page.locator('[data-focus-key="sensor-search"]')).toHaveValue("");
    await expect(page.locator('button[data-channel="temperature"]')).toHaveAttribute("aria-pressed", "false");
    await goto(page, "journeys");
    await expect(page.locator('[data-journey="open_field:plant_selected_crop"]')).toHaveAttribute("aria-pressed", "false");
  });

  test("alert timeline follows the selected scenario", async ({ page }) => {
    await goto(page, "alerts");
    const timeline = page.locator("#page-alerts .timeline");
    await expect(timeline).toBeVisible();
    await page.locator('#page-alerts button', { hasText: "partialFailure" }).click();
    await expect(page.locator("#page-alerts")).toContainText("Partial delivery feedback");
    await expect(timeline).not.toContainText("Reconnected after transport interruption");
    await page.locator('#page-alerts button', { hasText: "reconnection" }).click();
    await expect(page.locator("#page-alerts")).toContainText("Reconnected after transport interruption");
    await expect(timeline).not.toContainText("Partial delivery feedback");
  });

  test("alert filters expose All options and can be cleared", async ({ page }) => {
    await goto(page, "alerts");
    const optionLabels = await page.evaluate(() => Array.from(document.querySelectorAll("#page-alerts select")).map((select) => Array.from(select.options).map((option) => option.textContent)));
    expect(optionLabels.some((labels) => labels.includes("All sources"))).toBe(true);
    expect(optionLabels.some((labels) => labels.includes("All severities"))).toBe(true);
    expect(optionLabels.some((labels) => labels.includes("All lifecycle states"))).toBe(true);
    const severityFilter = page.locator('#page-alerts select[aria-label="Filter alerts by severity"]');
    const lifecycleFilter = page.locator('#page-alerts select[aria-label="Filter alerts by lifecycle state"]');
    const resourceFilter = page.locator('#page-alerts select[aria-label="Filter alerts by resource"]');
    const eventTypeFilter = page.locator('#page-alerts select[aria-label="Filter alerts by event type"]');
    expect(await resourceFilter.isDisabled()).toBe(true);
    expect(await eventTypeFilter.isDisabled()).toBe(true);
    const fullBundleCount = await page.locator("#page-alerts .alert").count();
    expect(fullBundleCount).toBeGreaterThan(1);

    await severityFilter.selectOption("fault");
    expect(await severityFilter.inputValue()).toBe("fault");
    await expect(page.locator("#page-alerts .alert")).toHaveCount(1);
    await expect(page.locator("#page-alerts")).toContainText("driver fault");

    const clear = page.locator("#page-alerts").getByRole("button", { name: "Clear filters", exact: true });
    await expect(clear).toBeVisible();
    await clear.click();
    expect(await severityFilter.inputValue()).toBe("");
    expect(await lifecycleFilter.inputValue()).toBe("");
    await expect(page.locator("#page-alerts .alert")).toHaveCount(fullBundleCount);
    await expect(page.locator("#page-alerts")).toContainText("driver fault");

    await lifecycleFilter.selectOption("resolved");
    expect(await lifecycleFilter.inputValue()).toBe("resolved");
    await expect(page.locator("#page-alerts .alert")).toHaveCount(1);
    await clear.click();
    expect(await lifecycleFilter.inputValue()).toBe("");
    await expect(page.locator("#page-alerts .alert")).toHaveCount(fullBundleCount);
  });

  test("JSON and CSV downloads contain the serialized current view", async ({ page }) => {
    const fs = await import("node:fs/promises");
    await goto(page, "journeys");
    await page.locator('[data-journey="open_field:plant_selected_crop"]').click();
    await page.locator('[aria-label="Crop for this scenario view"]').selectOption("tomato");
    await goto(page, "settings");
    const [jsonDownload] = await Promise.all([
      page.waitForEvent("download"),
      page.click("text=Download JSON")
    ]);
    expect(jsonDownload.suggestedFilename()).toBe("agrisense-workspace-export.json");
    const jsonText = await fs.readFile(await jsonDownload.path(), "utf8");
    const payload = JSON.parse(jsonText);
    expect(payload.schema).toBe("agrisense.workspace-export/v1");
    expect(payload.syntheticMarker).toBe(true);
    expect(payload.generator.version).toBe("0.1.0");
    expect(payload.fixture.matchStatus).toBe("MATCHING_FIXTURE_OUTCOME");
    expect(payload.sourceProfile).toBe("MOCK");
    expect(payload.capabilityLabels.readOnlyBackend).toBe("disabled");
    expect(jsonText).not.toMatch(/token|password|api[_-]?key/i);

    const [csvDownload] = await Promise.all([
      page.waitForEvent("download"),
      page.click("text=Download CSV")
    ]);
    expect(csvDownload.suggestedFilename()).toBe("agrisense-workspace-export.csv");
    const csvText = await fs.readFile(await csvDownload.path(), "utf8");
    expect(csvText.startsWith("section,key,value,type\r\n")).toBe(true);
    expect(csvText.endsWith("\r\n")).toBe(true);
    expect(csvText).toContain("fixture,matchStatus,MATCHING_FIXTURE_OUTCOME");
    expect(csvText).not.toMatch(/token|password/i);
  });

  test("initial journey state reports a required crop as missing", async ({ page }) => {
    const fs = await import("node:fs/promises");
    await goto(page, "settings");
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.click("text=Download JSON")
    ]);
    const payload = JSON.parse(await fs.readFile(await download.path(), "utf8"));
    expect(payload.fixture.matchStatus).toBe("REQUIRED_INPUT_MISSING");
    expect(payload.fixture.matchingOutcome).toBeNull();
    expect(payload.fixture.localEdits).toEqual([]);
  });

  test("an unmatched crop exports no matching outcome", async ({ page }) => {
    const fs = await import("node:fs/promises");
    await goto(page, "journeys");
    await page.locator('[data-journey="open_field:plant_selected_crop"]').click();
    await page.locator('[aria-label="Crop for this scenario view"]').selectOption("cucumber");
    await goto(page, "settings");
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.click("text=Download JSON")
    ]);
    const payload = JSON.parse(await fs.readFile(await download.path(), "utf8"));
    expect(payload.fixture.matchStatus).toBe("NO_CORRESPONDING_FIXTURE_RESULT");
    expect(payload.fixture.matchingOutcome).toBeNull();
    expect(payload.fixture.baseline.crop).toBe("tomato");
  });

  test("no external, failed or non-GET backend requests", async ({ page }) => {
    for (const name of PAGES) {
      await goto(page, name);
    }
    expect(page.state.externalRequests).toEqual([]);
    expect(page.state.failedRequests).toEqual([]);
    expect(page.state.nonGetRequests).toEqual([]);
    expect(page.state.pageErrors).toEqual([]);
    expect(page.state.consoleErrors).toEqual([]);
  });
});
