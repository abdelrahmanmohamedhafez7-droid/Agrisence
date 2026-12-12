import { defineConfig } from "@playwright/test";
import { fileURLToPath } from "node:url";

const PORT = Number(process.env.QUALIFICATION_PORT ?? 8080);
const SERVER = fileURLToPath(new URL("../../serve.mjs", import.meta.url));
const ROOT = fileURLToPath(new URL("../..", import.meta.url));

const baseUse = {
  baseURL: `http://127.0.0.1:${PORT}`,
  viewport: { width: 1280, height: 800 },
  locale: "en-US",
  timezoneId: "UTC",
  trace: "retain-on-failure",
  screenshot: "only-on-failure"
};

export default defineConfig({
  testDir: ".",
  testMatch: "**/*.spec.mjs",
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  reporter: [["list"], ["html", { open: "never" }]],
  use: baseUse,
  projects: [
    { name: "chromium-desktop", use: { ...baseUse, viewport: { width: 1280, height: 800 } } },
    { name: "chromium-mobile", use: { ...baseUse, viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true } }
  ],
  webServer: {
    command: `node "${SERVER}"`,
    cwd: ROOT,
    url: `http://127.0.0.1:${PORT}`,
    reuseExistingServer: false,
    timeout: 30_000,
    env: { PORT: String(PORT), HOST: "127.0.0.1" }
  }
});
