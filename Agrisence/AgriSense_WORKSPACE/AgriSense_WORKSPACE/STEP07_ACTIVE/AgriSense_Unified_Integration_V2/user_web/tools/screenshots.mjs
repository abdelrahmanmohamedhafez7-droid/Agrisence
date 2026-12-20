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
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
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

const only = args.get("only");
// The frame the analysis is asked about: a real photograph from the runtime evidence, never
// a synthetic image and never a substitute for one.
const SAMPLE = args.get("sample")
  ?? process.env.CP04_SAMPLE
  ?? "../docs/M3/central_integration/evidence/g06/s02-runtime/artifacts/"
    + "cucumber-leaf-closeup-plant-disease-symp-1.jpg";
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
  { name: "report", path: "/reports", auth: true },
  // UX-CP03-C: the farm's own climate cycle, run from the notebook. The shot is taken after
  // the farm answers, so the frame shows its answer and not a spinner.
  { name: "journey-climate", path: "/journeys", auth: true, action: "climate",
    fullPage: true },
  // The same screen when the buffer does not yet hold six cadenced readings: the farm's
  // refusal to predict, in its own words.
  // Opt-in only: the frame is only honest while the buffer is empty, so the operator empties
  // it first and asks for this shot alone. A census run would otherwise show two identical
  // frames and call one of them "awaiting".
  { name: "journey-climate-awaiting", path: "/journeys", auth: true, action: "climate",
    fullPage: true, optIn: true },
  // UX-CP04: the two paths the camera page separates, the schedule that produces a request,
  // and the alert sweep. Each frame is taken after the farm has answered, and the frame is
  // what this script can prove: it chose a file, clicked a button, and waited.
  { name: "camera-analysis", path: "/camera", auth: true, action: "direct", fullPage: true,
    needsPlace: true },
  { name: "camera-schedule", path: "/camera", auth: true, action: "schedule", fullPage: true,
    needsPlace: true },
  { name: "alerts-swept", path: "/alerts", auth: true, action: "sync", fullPage: true,
    needsPlace: true }
];

/**
 * Run the greenhouse monitoring journey up to the point where the farm has answered.
 *
 * Nothing here is a shortcut past a control: the plot is chosen from the plot list, the
 * readings are typed into the two fields, the cycle is asked for with the cycle's own
 * checkbox, and the form is submitted. The frame therefore shows what a grower would see.
 */
async function runClimateJourney(page) {
  await page.locator(".journey-card", { hasText: "greenhouse:monitor_existing_crop" })
    .first().click();
  const plot = page.locator("#journey-plot");
  await plot.waitFor({ timeout: 20_000 });
  const options = await plot.locator("option").count();
  if (options < 2) throw new Error("no plot to choose; the journey cannot name a scope");
  await plot.selectOption({ index: 1 });
  await page.fill("#obs-temp", "24.5");
  await page.fill("#obs-humidity", "61");
  await page.check("#journey-climate");
  await page.click("form button[type=submit]");
  // A cycle that loads the farm's model is slow once; the shot waits for the answer block.
  await page.locator(".climate-answer").waitFor({ timeout: 120_000 });
  await page.waitForLoadState("networkidle");
  return page.locator(".climate-answer").innerText();
}

/**
 * Choose the sample frame, ask for a direct analysis, and wait for the answer card.
 *
 * The file is the same real photograph the runtime evidence uses; choosing it is the
 * operator's act, and the page labels the frame as a file rather than a camera capture.
 */
async function runDirectAnalysis(page, samplePath) {
  await page.locator("#camera-file").setInputFiles(samplePath);
  await page.locator('[data-action="analyse-directly"]').click();
  await page.locator(".analysis-result").waitFor({ timeout: 180_000 });
  await page.waitForLoadState("networkidle");
  return (await page.locator(".analysis-result").innerText()).slice(0, 1500);
}

/** Save the schedule the page already offers, and wait for the farm's own record of it. */
async function runSaveSchedule(page) {
  await page.locator(".capture-schedule").waitFor({ timeout: 30_000 });
  const save = page.locator('[data-action="save-schedule"]');
  if (await save.count()) {
    await save.click();
    await page.waitForLoadState("networkidle");
  }
  await page.waitForTimeout(600);
  return (await page.locator(".capture-schedule").innerText()).slice(0, 1500);
}

/** Ask G04 to re-read its producers' records for this scope, and wait for its answer. */
async function runAlertSweep(page) {
  const sweep = page.locator('[data-action="sync-alerts"]');
  await sweep.waitFor({ timeout: 30_000 });
  await sweep.click();
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(600);
  return (await page.locator(".card").nth(1).innerText()).slice(0, 1500);
}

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
          if (only && shot.name !== only) continue;
          if (shot.optIn && shot.name !== only) continue;
          // A concrete scope is the grower's choice, not this script's guess: the notebook's
          // camera and alert screens act in one plot, so the run selects that plot the way a
          // grower does — from the overview's own place list — and only then navigates.
          if (shot.needsPlace) {
            await page.goto(`${origin}/overview`, { waitUntil: "networkidle" });
            const place = page.locator(".chip").first();
            if (await place.count()) {
              await place.click();
              await page.waitForLoadState("networkidle");
            }
          }
          await page.goto(`${origin}${shot.path}`, { waitUntil: "networkidle" });
          if (shot.selectFirstPlace) {
            const chip = page.locator(".chip").first();
            if (await chip.count()) {
              await chip.click();
              await page.waitForLoadState("networkidle");
              await page.waitForTimeout(600);
            }
          }
          let climateAnswer = null;
          let actionText = null;
          if (shot.action === "climate") {
            climateAnswer = (await runClimateJourney(page)).slice(0, 2000);
          }
          if (shot.action === "direct") {
            actionText = await runDirectAnalysis(page, SAMPLE);
          }
          if (shot.action === "schedule") {
            actionText = await runSaveSchedule(page);
          }
          if (shot.action === "sync") {
            actionText = await runAlertSweep(page);
          }
          // Wait for the shell to settle rather than screenshotting a spinner.
          await page.waitForTimeout(400);
          const file = join(out, `${slug([shot.name, locale, theme, viewportName])}.png`);
          await page.screenshot({ path: file, fullPage: Boolean(shot.fullPage) });
          const dir = await page.evaluate(() => document.documentElement.dir);
          const lang = await page.evaluate(() => document.documentElement.lang);
          note({ file, screen: shot.name, locale, theme, viewport: viewportName,
                 dir, lang, console: logs.slice(-5),
                 ...(climateAnswer ? { climateAnswer } : {}),
                 ...(actionText ? { actionText } : {}) });
          logs.length = 0;
        }

        await context.close();
      }
    }
  }
  // The record is a catalogue, not the transcript of the last run: a filtered run (--only)
  // must not erase the frames it did not take. Existing entries for the same screen, locale,
  // theme and viewport are replaced; everything else is kept.
  const key = (entry) => [entry.screen, entry.locale, entry.theme, entry.viewport].join("|");
  const cataloguePath = join(out, "screenshots.json");
  const previous = existsSync(cataloguePath)
    ? JSON.parse(readFileSync(cataloguePath, "utf8")) : [];
  const merged = new Map(previous.map((entry) => [key(entry), entry]));
  for (const entry of record) merged.set(key(entry), entry);
  writeFileSync(cataloguePath, JSON.stringify([...merged.values()], null, 2));
  console.log(JSON.stringify({ screenshots: record.length, out }));
} finally {
  await browser.close();
}
