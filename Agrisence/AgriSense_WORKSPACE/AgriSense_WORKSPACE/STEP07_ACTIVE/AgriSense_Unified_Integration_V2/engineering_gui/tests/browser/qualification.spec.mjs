import { test, expect } from "@playwright/test";

const PORT = Number(process.env.PORT ?? 8080);
const BASE = `http://127.0.0.1:${PORT}`;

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

function recordPage(page) {
  const state = { consoleErrors: [], pageErrors: [], externalRequests: [], failedRequests: [] };
  page.on("console", (message) => {
    if (message.type() === "error") state.consoleErrors.push(message.text());
  });
  page.on("pageerror", (error) => state.pageErrors.push(String(error)));
  page.on("request", (request) => {
    const url = request.url();
    if (!url.startsWith(BASE) && !url.startsWith("data:") && !url.startsWith("blob:")) {
      state.externalRequests.push(url);
    }
  });
  page.on("requestfailed", (request) => {
    state.failedRequests.push(`${request.url()} ${request.failure()?.errorText ?? ""}`);
  });
  return state;
}

test.describe("AgriSense engineering GUI — browser qualification", () => {
  test.beforeEach(async ({ page }) => {
    page.state = recordPage(page);
    await page.goto(BASE);
    await expect(page.locator("#main-content")).toBeVisible();
  });

  for (const pageName of PAGES) {
    test(`navigates to ${pageName} and renders one visible page`, async ({ page }) => {
      await page.click(`[data-page-link="${pageName}"]`);
      await expect(page.locator(`#page-${pageName}`)).toBeVisible();
      const visible = await page.locator(".page:not([hidden])").count();
      expect(visible).toBe(1);
      expect(page.state.pageErrors).toEqual([]);
    });
  }

  test("back and forward navigation restore pages", async ({ page }) => {
    await page.click('[data-page-link="sensors"]');
    await expect(page.locator("#page-sensors")).toBeVisible();
    await page.goBack();
    await expect(page.locator("#page-overview")).toBeVisible();
    await page.goForward();
    await expect(page.locator("#page-sensors")).toBeVisible();
  });

  test("repeated typing preserves focus, caret and complete input", async ({ page }) => {
    await page.click('[data-page-link="sensors"]');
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
    await page.click('[data-page-link="sensors"]');
    const button = page.locator('[data-channel="temperature"]');
    await expect(button).toHaveAttribute("aria-pressed", "false");
    await button.click();
    await expect(page.locator('[data-channel="temperature"]')).toHaveAttribute("aria-pressed", "true");
    await expect(page.locator("#page-sensors")).toContainText("raw value");
  });

  test("sensor scenarios switch without losing channel identities", async ({ page }) => {
    await page.click('[data-page-link="sensors"]');
    const scenario = page.locator('[data-focus-key="sensor-scenario"]');
    await scenario.selectOption("missing");
    await expect(page.locator("#page-sensors")).toContainText("flow_pulses is absent");
    await expect(page.locator("[data-channel]")).toHaveCount(15);
    await scenario.selectOption("stale");
    await expect(page.locator("#page-sensors")).toContainText("Freshness is reported separately");
  });

  test("journey selection renders contract and applicability for all six journeys", async ({ page }) => {
    await page.click('[data-page-link="journeys"]');
    const cards = page.locator("[data-journey]");
    await expect(cards).toHaveCount(6);
    for (let index = 0; index < 6; index += 1) {
      await cards.nth(index).click();
      await expect(page.locator("#page-journeys")).toContainText("Journey contract");
      await expect(page.locator("#page-journeys")).toContainText("Component applicability");
    }
  });

  test("journey crop mismatch suppresses the fixture result", async ({ page }) => {
    await page.click('[data-page-link="journeys"]');
    const crop = page.locator('[aria-label="Crop for this scenario view"]');
    await crop.selectOption("cucumber");
    const text = await page.locator("#page-journeys").textContent();
    if (text.includes("tomato")) {
      await expect(page.locator("#page-journeys")).toContainText("NO_CORRESPONDING_FIXTURE_RESULT");
    }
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

  test("responsive layout and scrollable tables at mobile width", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.click('[data-page-link="sensors"]');
    const wrap = page.locator(".table-wrap").first();
    await expect(wrap).toBeVisible();
    const overflow = await wrap.evaluate((node) => getComputedStyle(node).overflowX);
    expect(["auto", "scroll"]).toContain(overflow);
    await expect(page.locator("#page-sensors")).toBeVisible();
  });

  test("keyboard navigation reaches channel buttons", async ({ page }) => {
    await page.click('[data-page-link="sensors"]');
    let tag = "";
    for (let index = 0; index < 40 && tag !== "BUTTON"; index += 1) {
      await page.keyboard.press("Tab");
      tag = await page.evaluate(() => document.activeElement?.tagName ?? "");
    }
    expect(tag).toBe("BUTTON");
    await page.keyboard.press("Space");
  });

  test("ventilation A/B partial failure is not aggregated", async ({ page }) => {
    await page.click('[data-page-link="ventilation"]');
    const buttons = page.locator("#page-ventilation button");
    const count = await buttons.count();
    for (let index = 0; index < count; index += 1) {
      const label = await buttons.nth(index).textContent();
      if (label.startsWith("a fault")) {
        await buttons.nth(index).click();
        await expect(page.locator("#page-ventilation")).toContainText("combined success asserted");
        return;
      }
    }
    throw new Error("no a-fault scenario button rendered");
  });

  test("profile rejection and recovery", async ({ page }) => {
    const select = page.locator("#profile-select");
    await select.selectOption("READ_ONLY_BACKEND");
    await expect(select).toHaveValue("MOCK");
    await expect(page.locator("#main-content")).toContainText("disabled");
    await page.locator("text=Return to MOCK fixtures").click();
    await expect(page.locator("#main-content")).toBeVisible();
  });

  test("confirmed local reset clears local selections", async ({ page }) => {
    await page.click('[data-page-link="sensors"]');
    await page.locator('[data-focus-key="sensor-search"]').fill("temperature");
    await page.click('[data-page-link="diagnostics"]');
    await page.click("text=Reset session-local scenarios");
    await page.click('[data-page-link="sensors"]');
    await expect(page.locator('[data-focus-key="sensor-search"]')).toHaveValue("");
  });

  test("JSON and CSV downloads produce non-empty files", async ({ page }) => {
    const fs = await import("node:fs/promises");
    await page.click('[data-page-link="diagnostics"]');
    const [jsonDownload] = await Promise.all([
      page.waitForEvent("download"),
      page.click("text=Download JSON")
    ]);
    expect(jsonDownload.suggestedFilename()).toContain("agrisense-workspace-export.json");
    const jsonText = await fs.readFile(await jsonDownload.path(), "utf8");
    expect(jsonText).toContain("syntheticMarker");

    const [csvDownload] = await Promise.all([
      page.waitForEvent("download"),
      page.click("text=Download CSV")
    ]);
    expect(csvDownload.suggestedFilename()).toContain("agrisense-workspace-export.csv");
    const csvText = await fs.readFile(await csvDownload.path(), "utf8");
    expect(csvText).toContain("section,key,value,type");
  });

  test("no unexpected external or failed requests", async ({ page }) => {
    for (const name of PAGES) {
      await page.click(`[data-page-link="${name}"]`);
      await expect(page.locator(`#page-${name}`)).toBeVisible();
    }
    expect(page.state.externalRequests).toEqual([]);
    expect(page.state.failedRequests).toEqual([]);
    expect(page.state.pageErrors).toEqual([]);
    expect(page.state.consoleErrors).toEqual([]);
  });
});
EOF
node --check /home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/engineering_gui/tests/browser/qualification.spec.mjs && echo ok