/**
 * UX-CP05 consolidated real-browser acceptance run.
 *
 * Drives a real Chromium against a live BFF and a live backend, in the order a grower would:
 * a journey with typed soil, the irrigation lifecycle, each window on its own, the printable
 * report (produced as a real PDF by the browser's own engine), and the simulation bench.
 *
 * Usage (from the repository root, with the backend on :8099 and the BFF on :8098):
 *
 *   node docs/M3/central_integration/evidence/m4b05/ux/cp05/browser_acceptance.mjs
 *
 * Every assertion below is about what the browser shows: the farm's own words, or the
 * notebook's refusal to invent a word it was not given.
 */
import { createRequire } from "node:module";
import { resolve as resolvePath } from "node:path";

// playwright is a dev dependency of the notebook app, not of this evidence folder
const requireApp = createRequire(resolvePath(process.cwd(), "user_web/package.json"));
const { chromium } = requireApp("playwright");
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const ORIGIN = process.env.CP05_ORIGIN ?? "http://127.0.0.1:8098";
const OUT = process.env.CP05_OUT ?? "/tmp/cp05run/shots";
const USER = process.env.CP05_USER ?? "owner.cp05";
const PASSWORD = process.env.CP05_PASSWORD ?? "cp05-browser-password";

mkdirSync(OUT, { recursive: true });
const log = [];
const record = (step, detail) => {
  log.push({ step, detail, at: new Date().toISOString() });
  process.stdout.write(`${step}: ${JSON.stringify(detail)}\n`);
};

const browser = await chromium.launch({
  executablePath: "/tmp/chromium",
  args: ["--no-sandbox", "--disable-dev-shm-usage"]
});
const context = await browser.newContext({ viewport: { width: 1360, height: 1000 },
                                           locale: "en-GB" });
const page = await context.newPage();
page.on("pageerror", (error) => record("page.error", String(error)));

async function shot(name) {
  await page.screenshot({ path: join(OUT, `${name}.png`), fullPage: true });
}

async function text() {
  return (await page.textContent("body")) ?? "";
}

/** Choose an option by matching its value or its visible label, whatever the farm calls it. */
async function pick(page, selector, matcher) {
  const options = await page.$$eval(`${selector} option`,
    (rows) => rows.map((row) => ({ value: row.value, label: row.textContent ?? "" })));
  const hit = options.find((option) => matcher.test(option.value) || matcher.test(option.label));
  if (!hit) throw new Error(`no option in ${selector} matching ${matcher}; saw ${JSON.stringify(options)}`);
  await page.selectOption(selector, hit.value);
  return hit;
}

async function settle(ms = 700) {
  await page.waitForTimeout(ms);
}

try {
  // ---------------------------------------------------------------- sign in
  await page.goto(`${ORIGIN}/login`, { waitUntil: "domcontentloaded" });
  await page.fill('input[name="username"], #username', USER);
  await page.fill('input[name="password"], #password', PASSWORD);
  await page.click('button[type="submit"]');
  await page.waitForURL((url) => !url.pathname.startsWith("/login"), { timeout: 20000 });
  await settle();
  record("signin", { url: page.url(), title: await page.title() });

  // ---------------------------------------------------------------- the six journeys (Rule 1 populated)
  await page.goto(`${ORIGIN}/journeys`, { waitUntil: "domcontentloaded" });
  await settle(1200);
  // open-field, plant a selected crop, with the four core soil readings typed by the grower
  await page.locator(".journey-card", { hasText: "open_field:plant_selected_crop" }).first().click();
  await settle(500);
  const plotPicked = await pick(page, "#journey-plot", /plot-2/).catch(async () => {
    const options = await page.$$eval("#journey-plot option",
      (rows) => rows.map((row) => row.value));
    record("journeys.plotOptions", options);
    return null;
  });
  record("journeys.plot", plotPicked);
  await settle(400);
  await page.fill("#soil-ph", "6.4");
  await page.fill("#soil-ec", "1150");
  await page.fill("#soil-soil_moisture", "42");
  await page.fill("#soil-soil_temperature", "21");
  await page.fill("#journey-outdoor-temp", "24");
  await page.click('form button[type="submit"]');
  await settle(2500);
  const journeyText = await text();
  record("journey.open_field", {
    decision: /Decision/.test(journeyText),
    rule1Shown: /Rule 1 — soil analysis/.test(journeyText),
    rule1Populated: /partial_assessment|insufficient_data/.test(journeyText),
    recommendations: /What the farm recommended/.test(journeyText),
    limitations: /What this answer cannot do/.test(journeyText),
    noActuation: /Nothing was executed, no command was sent/.test(journeyText)
  });
  await shot("01-journey-open-field");

  // ---------------------------------------------------------------- irrigation lifecycle
  await page.goto(`${ORIGIN}/irrigation`, { waitUntil: "domcontentloaded" });
  await settle(1500);
  record("irrigation.stage", await pick(page, "#irr-stage", /vegetative/i));
  record("irrigation.medium", await pick(page, "#irr-medium", /mineral/i));
  await page.fill("#irr-moisture", "25");
  await page.fill("#irr-dose", "150").catch(() => {});
  await page.fill("#irr-tank", "80").catch(() => {});
  await settle(300);
  await page.click('[data-action="irrigation-advice"]');
  await settle(3000);
  const adviceText = await text();
  record("irrigation.advice", {
    decision: (adviceText.match(/irrigate_recommended|irrigate_withheld|insufficient_data/) ?? ["-"])[0],
    reasons: /below start threshold/.test(adviceText)
  });
  await shot("02-irrigation-advice");

  // open the simulated cycle, then walk it to a terminal state
  await page.click('[data-action="irrigation-run"]');
  await settle(2500);
  const walk = [];
  for (const label of ["Acknowledge", "Start (simulated)", "Stop (simulated)", "Confirm delivery"]) {
    const button = page.getByRole("button", { name: label, exact: true }).first();
    if (await button.count()) {
      if (label === "Confirm delivery") await page.fill("#pump-delivered", "148").catch(() => {});
      await button.click();
      await settle(1300);
      walk.push(label);
    } else {
      record("irrigation.missingButton", label);
    }
  }
  const cycleText = await text();
  record("irrigation.cycle", {
    walked: walk,
    states: (cycleText.match(/awaiting_confirmation|command_acknowledged|running|delivery_confirmed|completed/g) ?? []).slice(0, 8),
    simulatedFlag: /simulated/i.test(cycleText),
    noPhysicalClaim: /no water moves|no pump, valve or window is commanded/i.test(cycleText),
    deliveredOrUncertain: /Delivered today|Uncertain today/i.test(cycleText)
  });
  await shot("03-irrigation-cycle");

  // ---------------------------------------------------------------- window A, then window B
  await page.goto(`${ORIGIN}/ventilation`, { waitUntil: "domcontentloaded" });
  await settle(1500);
  await page.click('[data-window="a"]');
  await settle(600);
  const establish = page.getByRole("button", { name: /Establish: closed/i }).first();
  if (await establish.count()) { await establish.click(); await settle(1500); }
  await page.fill("#vent-air-t", "30.5").catch(() => {});
  await page.fill("#vent-air-rh", "70").catch(() => {});
  await page.click('[data-action="vent-evaluate"]');
  await settle(2500);
  const ventAText = await text();
  const reasons = (ventAText.match(/The farm's reasons[\s\S]{0,300}/) ?? [""])[0].slice(0, 220);
  record("ventilation.windowA", {
    reasonsText: reasons,
    rule3: /Rule 3|insufficient|Light and CO2/i.test(ventAText),
    noActuation: /no pump, valve or window is commanded/i.test(ventAText)
  });
  await shot("04-ventilation-window-a");

  const openMovement = page.locator('[data-action="vent-open"]');
  if (await openMovement.isEnabled().catch(() => false)) {
    await openMovement.click();
    await settle(1500);
    for (const label of ["Acknowledge", "Start movement (simulated)", "Mark result pending"]) {
      const button = page.getByRole("button", { name: label, exact: true }).first();
      if (await button.count()) { await button.click(); await settle(900); }
      else record("ventilation.missingButton", label);
    }
    const confirmPosition = page.getByRole("button", { name: /Confirm position/i }).first();
    if (await confirmPosition.count()) { await confirmPosition.click(); await settle(1500); }
  } else {
    record("ventilation.movement", "the farm held the movement for window A");
  }
  record("ventilation.windowA.after", { text: ((await text()).match(/Window (a|b)[^\n]{0,60}/g) ?? []).slice(0, 4) });
  await shot("05-ventilation-window-a-moved");

  await page.click('[data-window="b"]');
  await settle(700);
  const establishB = page.getByRole("button", { name: /Establish: closed/i }).first();
  if (await establishB.count()) { await establishB.click(); await settle(1500); }
  await page.fill("#vent-air-t", "33.5").catch(() => {});
  await page.fill("#vent-air-rh", "55").catch(() => {});
  await page.click('[data-action="vent-evaluate"]');
  await settle(2500);
  const ventBText = await text();
  record("ventilation.windowB", {
    independent: /Window b/i.test(ventBText),
    uninitialized: /uninitialized|not established|Establish/i.test(ventBText)
  });
  await shot("06-ventilation-window-b");

  // ---------------------------------------------------------------- the report, as a real PDF
  await page.goto(`${ORIGIN}/reports`, { waitUntil: "domcontentloaded" });
  await settle(2500);
  const reportText = await text();
  record("report.en", {
    sections: ["The plot", "Water", "Air", "What this document does not claim"]
      .filter((needle) => reportText.includes(needle)),
    chart: await page.locator("svg.report-chart").count(),
    journeyCarried: /Rules this journey ran|No journey has been answered/.test(reportText),
    limits: /Nothing in this document was actuated/.test(reportText)
  });
  await shot("07-report-en");
  await page.emulateMedia({ media: "print" });
  await page.pdf({ path: join(OUT, "report-en.pdf"), format: "A4", printBackground: true });
  await page.emulateMedia({ media: "screen" });

  // ---------------------------------------------------------------- the same report in Arabic
  await page.evaluate(() => window.localStorage.setItem("agrisense.notebook.locale", "ar"));
  await page.reload({ waitUntil: "domcontentloaded" });
  await settle(2500);
  const rtl = await page.getAttribute("article.report", "dir");
  const arabicReport = await text();
  record("report.ar", {
    dir: rtl,
    arabic: /[\u0600-\u06FF]/.test(arabicReport),
    sections: ["القطعة", "المياه", "الهواء"].filter((needle) => arabicReport.includes(needle))
  });
  await shot("08-report-ar");
  await page.emulateMedia({ media: "print" });
  await page.pdf({ path: join(OUT, "report-ar.pdf"), format: "A4", printBackground: true });
  await page.emulateMedia({ media: "screen" });
  await page.evaluate(() => window.localStorage.setItem("agrisense.notebook.locale", "en"));

  // ---------------------------------------------------------------- the simulation bench
  await page.goto(`${ORIGIN}/simulation`, { waitUntil: "domcontentloaded" });
  await settle(1200);
  await page.getByRole("button", { name: /Prepare the bench plot/i }).click();
  await settle(2500);
  await page.getByRole("button", { name: /Run the whole bench/i }).click();
  await settle(15000);
  const labText = await text();
  record("lab", {
    steps: ["Rule 1 — soil", "Rule 2 — crop suitability", "Irrigation — evaluation and simulated cycle",
            "Window a — initialize, evaluate, move", "Window b — initialize, evaluate, move",
            "Camera", "Alerts"].filter((needle) => labText.includes(needle)),
    isolation: /synthetic-lab/.test(labText),
    noActuation: /the software-only simulation lane/i.test(labText)
  });
  await shot("09-simulation-lab");

  // ---------------------------------------------------------------- responsive sanity
  await page.setViewportSize({ width: 420, height: 900 });
  await page.goto(`${ORIGIN}/overview`, { waitUntil: "domcontentloaded" });
  await settle(1500);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth
    - document.documentElement.clientWidth);
  record("responsive.narrow", { horizontalOverflowPx: overflow });
  await shot("10-overview-narrow");
} catch (error) {
  record("fatal", String(error));
  await shot("99-failure");
} finally {
  writeFileSync(join(OUT, "browser-acceptance.json"), JSON.stringify(log, null, 2));
  await browser.close();
}
