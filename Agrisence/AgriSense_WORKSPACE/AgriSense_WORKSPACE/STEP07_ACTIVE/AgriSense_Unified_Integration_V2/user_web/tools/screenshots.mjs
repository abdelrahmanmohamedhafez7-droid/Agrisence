#!/usr/bin/env node
/**
 * Responsive screenshot evidence for the Field Notebook.
 *
 * Real Chromium, the real BFF, the real backend, a real G01 account. The only thing this
 * script chooses is the viewport, the language and the theme — everything on screen is what
 * the running services answered.
 *
 *   node tools/screenshots.mjs --origin http://127.0.0.1:5198 \
 *        --out ../../docs/M3/central_integration/evidence/m4b05/ux/screenshots \
 *        --username owner --password-file /tmp/ux-cp01-notebook/account.json
 */
import { chromium } from "@playwright/test";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const args = new Map();
for (let index = 2; index < process.argv.length; index += 2) {
  args.set(process.argv[index].replace(/^--/, ""), process.argv[index + 1]);
}

const origin = args.get("origin") ?? "http://127.0.0.1:5198";
const out = args.get("out") ?? "screenshots";
const username = args.get("username") ?? "owner";
const passwordFile = args.get("password-file");
const password = passwordFile
  ? JSON.parse(readFileSync(passwordFile, "utf8")).password
  : process.env.NOTEBOOK_PASSWORD;
if (!password) {
  console.error("a password (or --password-file) is required");
  process.exit(2);
}

const CHROMIUM = process.env.CHROMIUM_PATH ?? "/tmp/chromium";
const LIBS = process.env.CHROMIUM_LIBS ?? "/tmp/al2023/lib";

const VIEWPORTS = {
  desktop: { width: 1440, height: 900 },
  mobile: { width: 390, height: 844, isMobile: true, deviceScaleFactor: 2 }
};

const SHOTS = [
  { name: "login", path: "/login", auth: false },
  // The dashboard's scope is *selected*, never guessed: a global principal starts with no
  // concrete farm, so the evidence run performs the same click a grower would.
  { name: "dashboard", path: "/overview", auth: true, selectFirstPlace: true,
    fullPage: true },
  { name: "journey-input", path: "/journeys", auth: true },
  { name: "camera", path: "/camera", auth: true },
  { name: "alerts", path: "/alerts", auth: true },
  // UX-CP02: the screens this checkpoint changed. Each one reads a real route and shows only
  // what the farm answered — an undeclared farm, or an unrun component, is visible as such.
  { name: "setup", path: "/setup", auth: true },
  { name: "settings", path: "/settings", auth: true },
  { name: "report", path: "/reports", auth: true }
];

const LANGUAGES = ["en", "ar"];
const THEMES = ["light", "dark"];

function slug(parts) {
  return parts.filter(Boolean).join("-");
}

const record = [];
mkdirSync(out, { recursive: true });

const browser = await chromium.launch({
  executablePath: CHROMIUM,
  args: ["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
  env: { ...process.env, LD_LIBRARY_PATH: LIBS }
});

function note(entry) {
  record.push(entry);
}

try {
  for (const [viewportName, viewport] of Object.entries(VIEWPORTS)) {
    for (const locale of LANGUAGES) {
      for (const theme of THEMES) {
        const context = await browser.newContext({
          viewport: { width: viewport.width, height: viewport.height },
          isMobile: Boolean(viewport.isMobile),
          deviceScaleFactor: viewport.deviceScaleFactor ?? 1,
          locale: locale === "ar" ? "ar-EG" : "en-GB",
          colorScheme: theme
        });
        await context.addInitScript(({ locale, theme }) => {
          window.localStorage.setItem("agrisense.notebook.locale", locale);
          window.localStorage.setItem("agrisense.notebook.theme", theme);
        }, { locale, theme });

        const page = await context.newPage();
        const logs = [];
        page.on("console", (message) => logs.push(`${message.type()}: ${message.text()}`));
        page.on("pageerror", (error) => logs.push(`pageerror: ${error.message}`));

        // Sign in once per context, through the real form, so every authenticated shot is a
        // shot of a genuinely authenticated session.
        await page.goto(`${origin}/login`, { waitUntil: "networkidle" });
        if (await page.locator("#login-username").count()) {
          await page.fill("#login-username", username);
          await page.fill("#login-password", password);
          await Promise.all([
            page.waitForURL(/\/overview/, { timeout: 30_000 }),
            page.click("button[type=submit]")
          ]);
          await page.waitForLoadState("networkidle");
        }

        for (const shot of SHOTS) {
          await page.goto(`${origin}${shot.path}`, { waitUntil: "networkidle" });
          if (shot.selectFirstPlace) {
            const chip = page.locator(".chip").first();
            if (await chip.count()) {
              await chip.click();
              await page.waitForLoadState("networkidle");
              await page.waitForTimeout(600);
            }
          }
          // Wait for the shell to settle rather than screenshotting a spinner.
          await page.waitForTimeout(400);
          const file = join(out, `${slug([shot.name, locale, theme, viewportName])}.png`);
          await page.screenshot({ path: file, fullPage: Boolean(shot.fullPage) });
          const dir = await page.evaluate(() => document.documentElement.dir);
          const lang = await page.evaluate(() => document.documentElement.lang);
          note({ file, screen: shot.name, locale, theme, viewport: viewportName,
                 dir, lang, console: logs.slice(-5) });
          logs.length = 0;
        }

        await context.close();
      }
    }
  }
  writeFileSync(join(out, "screenshots.json"), JSON.stringify(record, null, 2));
  console.log(JSON.stringify({ screenshots: record.length, out }));
} finally {
  await browser.close();
}
