/**
 * Playwright configuration for the GC-M4-B05 backend qualification.
 *
 * The studio and backend are started by scripts/qualify_local.mjs, which passes
 * STUDIO_URL/BACKEND_URL in. This config never starts a server of its own: the point is
 * to test the deployment the operator actually runs.
 *
 * Browser binary: a standard installation uses `npx playwright install chromium`. In a
 * sandbox without the Playwright CDN, `CHROMIUM_PATH` (or @sparticuz/chromium, which
 * ships a Chromium in the npm package) points at an equivalent build.
 */
import { defineConfig, devices } from "@playwright/test";

const executablePath = process.env.CHROMIUM_PATH || undefined;

export default defineConfig({
  testDir: ".",
  testMatch: "backend.spec.mjs",
  timeout: 120_000,
  expect: { timeout: 30_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"], ["junit", { outputFile: process.env.JUNIT_OUT ?? "backend-qualification.xml" }]],
  use: {
    ...devices["Desktop Chrome"],
    baseURL: process.env.STUDIO_URL,
    launchOptions: {
      executablePath,
      args: ["--no-sandbox", "--disable-dev-shm-usage"],
      env: {
        ...process.env,
        LD_LIBRARY_PATH: process.env.CHROMIUM_LIBS ?? ""
      }
    }
  }
});
