/**
 * GC-M4-B05 — real browser qualification against the ACTUAL integrated backend.
 *
 * This suite needs three things and refuses to pretend otherwise:
 *   STUDIO_URL    the studio (serve.mjs) that proxies /api to the backend
 *   BACKEND_URL   the backend origin, used only for negative controls
 *   a running isolated allocation with a provisioned operator session
 *
 * Nothing here screenshots its way to a conclusion: every assertion reads the DOM the
 * browser actually built, or the HTTP status the service actually returned.
 */
import { test, expect } from "@playwright/test";
import zlib from "node:zlib";

const STUDIO = process.env.STUDIO_URL;
const BACKEND = process.env.BACKEND_URL;

const PAGES = ["overview", "sensors", "journeys", "diagnostics", "irrigation",
  "ventilation", "camera", "alerts", "settings"];

/** Minimal RGB PNG encoder: a solid frame and a two-band frame (content-bearing). */
function png(width, height, pixel) {
  const raw = Buffer.alloc((width * 3 + 1) * height);
  let offset = 0;
  for (let y = 0; y < height; y += 1) {
    raw[offset] = 0; // filter: none
    offset += 1;
    for (let x = 0; x < width; x += 1) {
      const [r, g, b] = pixel(x, y);
      raw[offset] = r; raw[offset + 1] = g; raw[offset + 2] = b;
      offset += 3;
    }
  }
  const chunk = (type, data) => {
    const length = Buffer.alloc(4);
    length.writeUInt32BE(data.length);
    const body = Buffer.concat([Buffer.from(type, "ascii"), data]);
    const crc = Buffer.alloc(4);
    crc.writeUInt32BE(crc32(body) >>> 0);
    return Buffer.concat([length, body, crc]);
  };
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(width, 0);
  ihdr.writeUInt32BE(height, 4);
  ihdr[8] = 8; ihdr[9] = 2; ihdr[10] = 0; ihdr[11] = 0; ihdr[12] = 0;
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk("IHDR", ihdr),
    chunk("IDAT", zlib.deflateSync(raw)),
    chunk("IEND", Buffer.alloc(0))
  ]);
}

let crcTable = null;
function crc32(buffer) {
  if (!crcTable) {
    crcTable = [];
    for (let n = 0; n < 256; n += 1) {
      let c = n;
      for (let k = 0; k < 8; k += 1) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
      crcTable[n] = c >>> 0;
    }
  }
  let crc = 0xffffffff;
  for (const byte of buffer) crc = crcTable[(crc ^ byte) & 0xff] ^ (crc >>> 8);
  return (crc ^ 0xffffffff) >>> 0;
}

const leafFrame = () => png(320, 256, (x, y) => [40 + Math.floor(x / 4), 100 + Math.floor(y / 6), 40 + ((x + y) % 50)]);
const solidFrame = () => png(320, 256, () => [120, 120, 120]);

async function gotoStudio(page, hash = "/overview") {
  await page.goto(`${STUDIO}/#${hash}`);
  await page.waitForSelector("#main-content");
}

async function enterSimulation(page) {
  await page.selectOption("#profile-select", "SIMULATION");
  await expect(page.locator("#profile-banner")).toHaveText(/SIMULATION/);
  await page.waitForFunction(() => document.documentElement.dataset.profile === "SIMULATION");
  // Wait for the source state machine to settle: acting during a load is a race, not a test.
  await page.waitForFunction(() => document.documentElement.dataset.sourceState === "ready", null, { timeout: 30_000 });
  await expect(page.locator("#source-indicator")).toHaveText(/SIMULATION/);
}

test.describe("Engineering Studio against the actual backend", () => {
  test("MOCK is the default profile and makes no backend request", async ({ page }) => {
    const apiCalls = [];
    page.on("request", (request) => {
      // Only real API traffic counts: /src/api/*.js are module files, not endpoints.
      const pathname = new URL(request.url()).pathname;
      if (pathname.startsWith("/api/")) apiCalls.push(pathname);
    });
    await gotoStudio(page);
    await expect(page.locator("#profile-select")).toHaveValue("MOCK");
    await expect(page.locator("#source-indicator")).toHaveText(/MOCK/);
    await expect(page.locator("#profile-banner")).toBeHidden();
    for (const p of PAGES) {
      await page.click(`a[data-page-link="${p}"]`);
      await page.waitForTimeout(120);
    }
    // The only permitted backend call in MOCK is the profile-availability probe, which
    // asks whether a backend *could* be used. No data endpoint may be touched.
    const dataCalls = apiCalls.filter((pathname) => pathname !== "/api/v1/__gui/session");
    expect(dataCalls).toEqual([]);
  });

  test("availability is measured: SIMULATION is offered, monitoring is refused with its reason", async ({ page }) => {
    await gotoStudio(page);
    const options = await page.locator("#profile-select option").evaluateAll((nodes) =>
      nodes.map((node) => ({ value: node.value, disabled: node.disabled, title: node.title })));
    const simulation = options.find((option) => option.value === "SIMULATION");
    const monitoring = options.find((option) => option.value === "HARDWARE_MONITORING");
    expect(simulation.disabled).toBe(false);
    expect(monitoring.disabled).toBe(true);
    expect(monitoring.title).toMatch(/enrolled hardware/);
  });

  test("SIMULATION is served by the actual backend through the verified session", async ({ page, request }) => {
    await gotoStudio(page);
    await enterSimulation(page);
    const me = await request.get(`${STUDIO}/api/v1/g01/me`);
    expect(me.status()).toBe(200);
    const identity = await me.json();
    expect(identity.roles).toContain("OWNER");
    expect(identity.session_id).toMatch(/^ses-/);
    await expect(page.locator("#source-indicator")).toHaveText(/no physical command/);
  });

  test("all nine pages render in SIMULATION without a page error", async ({ page }) => {
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await gotoStudio(page);
    await enterSimulation(page);
    for (const p of PAGES) {
      await page.click(`a[data-page-link="${p}"]`);
      await page.waitForTimeout(250);
      const text = await page.locator("#main-content").innerText();
      expect(text.length, `${p} rendered nothing`).toBeGreaterThan(80);
    }
    expect(errors).toEqual([]);
  });

  test("each page states which of its controls reach the backend", async ({ page }) => {
    await gotoStudio(page);
    await enterSimulation(page);
    for (const p of PAGES) {
      await page.click(`a[data-page-link="${p}"]`);
      const card = page.locator(`[data-capability-page="${p}"]`);
      await expect(card, `${p} has no capability disclosure`).toHaveCount(1);
      const text = await card.innerText();
      expect(text).toMatch(/nothing else on this page leaves the browser/);
      // Every declared boundary is either a concrete route or a stated reason.
      expect(text).not.toMatch(/coming soon|TBD|TODO/);
      expect(text).toMatch(/\/api\/v1\//);
    }
  });

  test("Arabic and dark mode survive the profile-aware rewrites on every page", async ({ page }) => {
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await gotoStudio(page);
    await enterSimulation(page);
    await page.click("#theme-toggle");
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await page.click("#locale-toggle");
    await expect(page.locator("html")).toHaveAttribute("lang", "ar");
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    for (const p of PAGES) {
      await page.click(`a[data-page-link="${p}"]`);
      await page.waitForTimeout(200);
      const text = await page.locator("#main-content").innerText();
      expect(text.length, `${p} rendered nothing in Arabic`).toBeGreaterThan(80);
      // The Arabic chrome is a translation of the shell, not a transliteration of it.
      expect(/[\u0600-\u06FF]/.test(text), `${p} shows no Arabic chrome`).toBe(true);
      await expect(page.locator(`[data-capability-page="${p}"]`)).toHaveCount(1);
    }
    expect(errors).toEqual([]);
    // And the profile banner stays in the unmistakable SIMULATION wording, in Arabic too.
    await expect(page.locator("#profile-banner")).toBeVisible();
  });

  test("J1–J6 execute through the real workflow service and report their provenance", async ({ page }) => {
    await gotoStudio(page, "/journeys");
    await enterSimulation(page);
    const journeys = ["open-field-plant-selected-crop", "open-field-recommend-crop",
      "open-field-monitor-existing-crop", "greenhouse-plant-selected-crop",
      "greenhouse-recommend-crop", "greenhouse-monitor-existing-crop"];
    for (const id of journeys) {
      await page.click(`#run-${id}`);
      await expect(page.locator("section.panel", { hasText: "Actions performed" }))
        .toContainText("HTTP 200", { timeout: 30_000 });
      const panel = await page.locator("section.panel", { hasText: "Actions performed" }).innerText();
      expect(panel).toMatch(/scenario_id/);
      expect(panel).toMatch(/environment/);
    }
  });

  test("the synthetic six-reading window is accepted by the backend", async ({ page }) => {
    await gotoStudio(page, "/sensors");
    await enterSimulation(page);
    await page.click("#clear-buffer");
    await expect(page.locator("section.panel", { hasText: "Actions performed" }))
      .toContainText("Clear climate buffer");
    await page.waitForTimeout(600);
    await page.click("#send-synthetic-window");
    await expect(page.locator("section.panel", { hasText: "Actions performed" }))
      .toContainText("HTTP 200", { timeout: 30_000 });
    const panel = await page.locator("section.panel", { hasText: "Actions performed" }).innerText();
    expect(panel).toMatch(/readings_collected|accepted/);
  });

  test("approved inference runs on a real upload and refuses a contentless frame", async ({ page }) => {
    await gotoStudio(page, "/camera");
    await enterSimulation(page);
    await page.setInputFiles("#camera-upload", { name: "leaf.png", mimeType: "image/png", buffer: leafFrame() });
    await page.click("#run-inference");
    await expect(page.locator("section.panel", { hasText: "Actions performed" }))
      .toContainText("HTTP 200", { timeout: 60_000 });
    const panel = await page.locator("section.panel", { hasText: "Actions performed" }).innerText();
    expect(panel).toMatch(/predicted_class|model_version/);

    // Negative control: a uniform frame has no usable content and must be refused by
    // the reviewed input guard at the public boundary — not "classified".
    await page.setInputFiles("#camera-upload", { name: "solid.png", mimeType: "image/png", buffer: solidFrame() });
    await page.click("#run-inference");
    await expect(page.locator("section.panel", { hasText: "Actions performed" }))
      .toContainText("HTTP 422", { timeout: 60_000 });
  });

  test("an anonymous caller is refused by the backend itself", async ({ request }) => {
    const response = await request.get(`${BACKEND}/api/v1/g01/me`);
    expect(response.status()).toBe(401);
    const body = await response.json();
    expect(JSON.stringify(body)).toMatch(/bearer session token/);
  });

  test("the proxy forwards no undeclared mutation, and the domain still answers 404", async ({ request }) => {
    // GC-M4-B05-S01-R1 (R1.1): before the egress allowlist, this route was forwarded by the
    // studio even though no page offers it. That is the defect the guard closes: the proxy is
    // not a general-purpose tunnel for the operator's authority.
    const before = await (await request.get(`${STUDIO}/api/v1/pump-simulation/operations`)).json();
    const throughStudio = await request.post(
      `${STUDIO}/api/v1/pump-simulation/operations/op-does-not-exist/transitions`,
      { data: { event_id: "evt-neg", event_type: "acknowledge", expected_version: 1, simulation: true, simulation_confirmed: true } }
    );
    expect(throughStudio.status()).toBe(403);
    const refusal = await throughStudio.json();
    expect(refusal.refused).toBe("PROXY_ROUTE_NOT_ALLOWED");
    expect(refusal.forwarded).toBe(false);

    // The backend's own contract is unchanged: an unknown operation is still a 404/422, and
    // the population is not written. Asking it directly proves the domain, not the proxy.
    const direct = await request.post(
      `${BACKEND}/api/v1/pump-simulation/operations/op-does-not-exist/transitions`,
      { data: { event_id: "evt-neg", event_type: "acknowledge", expected_version: 1, simulation: true, simulation_confirmed: true } }
    );
    expect([401, 404, 422]).toContain(direct.status());

    const after = await (await request.get(`${STUDIO}/api/v1/pump-simulation/operations`)).json();
    expect(after.count).toBe(before.count);
  });

  test("switching back to MOCK leaves no backend datum behind", async ({ page }) => {
    await gotoStudio(page);
    await enterSimulation(page);
    await page.waitForTimeout(600);
    await page.selectOption("#profile-select", "MOCK");
    await expect(page.locator("#source-indicator")).toHaveText(/MOCK/);
    await expect(page.locator("#profile-banner")).toBeHidden();
    await page.click('a[data-page-link="journeys"]');
    await expect(page.locator("#run-open-field-plant-selected-crop")).toHaveCount(0);
    const overview = await page.locator("#main-content").innerText();
    expect(overview).not.toMatch(/Actions performed/);
  });

  test("synthetic inputs are editable, validated and never silently clamped", async ({ page }) => {
    await gotoStudio(page);
    await enterSimulation(page);
    await page.click('a[data-page-link="sensors"]');
    await expect(page.locator("#send-synthetic-window")).toHaveCount(1);
    // Ten declared features are editable: the model contract consumes ten.
    for (const feature of ["Tair", "Rhair", "CO2air", "VentLee", "Ventwind", "Tout", "Rhout", "Windsp", "Rain", "Iglob"]) {
      await expect(page.locator(`#synthetic-${feature}`)).toHaveCount(1);
    }
    await page.fill("#synthetic-Tair", "2450");
    await expect(page.locator("#synthetic-validation")).toHaveAttribute("data-ok", "false");
    const before = await page.locator("section.panel", { hasText: "Actions performed" }).count();
    await page.click("#send-synthetic-window");
    await page.waitForTimeout(400);
    // The refusal is shown and nothing was sent: an out-of-range value is not clamped.
    const panel = await page.locator("section.panel", { hasText: "Actions performed" }).first().innerText();
    expect(panel).toMatch(/Refused before sending/);
    expect(panel).toMatch(/must be between/);
    await expect(page.locator("#synthetic-validation")).toHaveAttribute("data-ok", "false");

    // A declared value inside the range is accepted by the backend.
    await page.fill("#synthetic-Tair", "25.5");
    await expect(page.locator("#synthetic-validation")).toHaveAttribute("data-ok", "true");
    await page.click("#clear-buffer");
    await page.waitForTimeout(700);
    await page.click("#send-synthetic-window");
    await expect(page.locator("section.panel", { hasText: "Actions performed" }))
      .toContainText("HTTP 200", { timeout: 30_000 });
    expect(before).toBeGreaterThanOrEqual(0);
  });

  test("R1-R5 provenance is read from the service, not remembered", async ({ page }) => {
    await gotoStudio(page);
    await enterSimulation(page);
    await page.click('a[data-page-link="diagnostics"]');
    await expect(page.locator('[data-capability-page="diagnostics"]')).toBeVisible({ timeout: 30_000 });
    const text = await page.locator("#main-content").innerText();
    expect(text).toMatch(/R1–R5 provenance/);
    expect(text).toMatch(/rule2_comprehensive_v3/, "the active R2 identity must come from the backend");
    expect(text).toMatch(/team-v1\.2\.4-patch01/);
    expect(text).toMatch(/not specialist approved/);
    expect(text).toMatch(/GET \/api\/v1\/workflow\/plan/);
    // R1.2: the scheduler now binds, so the page reports durable state instead of the
    // binding defect the previous run had to report.
    expect(text).toMatch(/GET \/api\/v1\/g02\/scheduler\/status/);
    expect(text).not.toMatch(/G02_BINDING_MISMATCH/);
  });

  test("the alert lifecycle is exercised through G04, and an assertion is not a resolution", async ({ page }) => {
    await gotoStudio(page);
    await enterSimulation(page);
    await page.click('a[data-page-link="alerts"]');

    // The old boundary controls remain statements, not actions: the live control is the
    // panel, and no disabled button pretends to acknowledge anything.
    for (const id of ["alert-acknowledge", "alert-resolve", "alert-notify"]) {
      const control = page.locator(`#${id}`);
      await expect(control).toBeDisabled();
      await expect(control).toHaveAttribute("data-disabled-reason", /G04|durable recovery|dispatcher/i);
    }

    // R1.3: the real route answers, and the answer is reported verbatim.
    await expect(page.locator("#alert-lifecycle")).toBeVisible({ timeout: 30_000 });
    await page.click("#alert-refresh");
    await expect(page.locator("section.panel", { hasText: "Actions performed" }))
      .toContainText("List alerts", { timeout: 30_000 });
    const afterList = await page.locator("#main-content").innerText();
    expect(afterList).toMatch(/GET \/api\/v1\/alerts/);
    expect(afterList).toMatch(/no alerts in this scope|alert\(s\) in this scope/);

    // Sync asks G04 to re-read its producers; it cannot mint an alert.
    await page.click("#alert-sync");
    await expect(page.locator("section.panel", { hasText: "Actions performed" }))
      .toContainText("Sync alerts", { timeout: 60_000 });
    const afterSync = await page.locator("#main-content").innerText();
    expect(afterSync).toMatch(/POST \/api\/v1\/alerts\/sync/);
    expect(afterSync).toMatch(/admitted/);
  });

  test("the camera lifecycle names every stage it cannot serve", async ({ page }) => {
    await gotoStudio(page);
    await enterSimulation(page);
    await page.click('a[data-page-link="camera"]');
    await expect(page.locator('[data-capability-page="camera"]')).toBeVisible();
    const text = await page.locator("#main-content").innerText();
    for (const stage of ["Commission", "Heartbeat", "Capture request", "Image receipt", "Inference", "Diagnosis"]) {
      expect(text).toContain(stage);
    }
    expect(text).toMatch(/not commissioned/);
    expect(text).toMatch(/operator upload against a request/);
  });

  test("the durable capture plane lists requests and never mints one", async ({ page }) => {
    await gotoStudio(page);
    await enterSimulation(page);
    await page.click('a[data-page-link="camera"]');
    await expect(page.locator("#durable-capture")).toBeVisible({ timeout: 30_000 });
    const panel = await page.locator("#durable-capture").innerText();
    expect(panel).toMatch(/services\.g02 --root/);
    expect(panel).toMatch(/Physical capture stays disabled/);

    await page.click("#capture-requests");
    await expect(page.locator("section.panel", { hasText: "Actions performed" }))
      .toContainText("List capture requests", { timeout: 30_000 });
    const after = await page.locator("#durable-capture").innerText();
    // Either a request exists (a worker ran) or the page says none does — both are truthful,
    // and neither is fabricated by the studio.
    expect(after).toMatch(/pending request|no pending request/);

    // An upload without a selected request is refused in the panel, not sent anywhere.
    await page.click("#capture-upload");
    await expect(page.locator("#capture-request-status")).toContainText(/choose a frame|list the pending requests/);
  });

  test("session evidence downloads with a digest and no credential", async ({ page }) => {
    await gotoStudio(page);
    await enterSimulation(page);
    await page.click('a[data-page-link="settings"]');
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.click("#export-session-evidence")
    ]);
    expect(download.suggestedFilename()).toMatch(/^agrisense-session-evidence-simulation-.*\.json$/);
    const stream = await download.createReadStream();
    const chunks = [];
    for await (const chunk of stream) chunks.push(chunk);
    const body = Buffer.concat(chunks).toString("utf8");
    const parsed = JSON.parse(body);
    expect(parsed.schema).toBe("agrisense.engineering-session-evidence/v1");
    expect(parsed.profile.id).toBe("SIMULATION");
    expect(parsed.evidence_sha256).toMatch(/^[0-9a-f]{64}$/);
    expect(parsed.backend.endpoints_used.length).toBeGreaterThan(5);
    expect(body).not.toMatch(/Bearer|ses-|session_token|password/i);
  });

  test("a transport failure surfaces an error and never falls back to fixtures", async ({ page }) => {
    await gotoStudio(page);
    await enterSimulation(page);
    await expect(page.locator("#source-indicator")).toHaveText(/SIMULATION/);
    // Cut the transport at the browser boundary: every API call now fails.
    await page.route("**/api/v1/**", (route) => route.abort("failed"));
    await page.click('a[data-page-link="settings"]');
    await page.click("#refresh-source");
    await page.waitForTimeout(1200);
    const text = await page.locator("#main-content").innerText();
    expect(text).toMatch(/unreachable|Last error|transport/i);
    // The view does not become MOCK, and no fixture value appears in its place.
    await expect(page.locator("#profile-select")).toHaveValue("SIMULATION");
    await expect(page.locator("#source-indicator")).toHaveText(/SIMULATION/);
    // Restore the transport: an explicit refresh recovers, with no silent auto-retry.
    await page.unroute("**/api/v1/**");
    await page.click("#refresh-source");
    await page.waitForTimeout(1200);
    await expect(page.locator("#source-indicator")).toHaveText(/SIMULATION/);
    const recovered = await page.locator("#main-content").innerText();
    expect(recovered).not.toMatch(/backend unreachable/i);
  });

  test("the studio does not poll: an idle view makes no further requests", async ({ page }) => {
    await gotoStudio(page);
    await enterSimulation(page);
    const after = [];
    page.on("request", (request) => {
      if (new URL(request.url()).pathname.startsWith("/api/")) after.push(new URL(request.url()).pathname);
    });
    await page.waitForTimeout(8000);
    // No timer, no interval, no background refresh: monitoring is request/response only.
    expect(after).toEqual([]);
  });

  test("scope is the backend's decision: no client scope claim is ever sent", async ({ page }) => {
    const urls = [];
    page.on("request", (request) => urls.push(request.url()));
    await gotoStudio(page);
    await enterSimulation(page);
    await page.waitForTimeout(800);
    // /pump-simulation/operations narrows by the caller's authoritative scope server-side;
    // sending farm/plot there would be client-side authority.
    const pumpCalls = urls.filter((url) => url.includes("/pump-simulation/operations"));
    expect(pumpCalls.length).toBeGreaterThan(0);
    for (const url of pumpCalls) expect(url).not.toMatch(/[?&](farm|plot|scope)=/);
    // Irrigagation/window reads do name a scope, and it must be the verified one.
    const ventCalls = urls.filter((url) => url.includes("/vent-simulation/state"));
    for (const url of ventCalls) expect(url).toMatch(/farm=Riverside&plot=p1/);
  });

  test("a device-authority route refuses a caller-supplied device header", async ({ request }) => {
    const response = await request.post(`${STUDIO}/api/v1/readings`, {
      data: { timestamp: new Date().toISOString(), features: {} },
      headers: { "x-agrisense-device-node": "esp32-forged" }
    });
    expect([401, 403, 422]).toContain(response.status());
    const body = await response.text();
    expect(body).not.toMatch(/accepted/i);
  });

  test("the backend reset states its scope and only clears the readings buffer", async ({ page, request }) => {
    await gotoStudio(page);
    await enterSimulation(page);
    await page.click('a[data-page-link="settings"]');
    const panel = page.locator("section.card", { hasText: "Reset simulation state (backend)" });
    const text = await panel.innerText();
    expect(text).toMatch(/DELETE \/api\/v1\/readings/);
    expect(text).toMatch(/not touched/i); // table headers are uppercased by CSS
    expect(text).toMatch(/identity and authority store/);
    await page.click("#reset-backend-simulation");
    await expect(page.locator("#confirm-reset-backend-simulation")).toBeVisible();
    await page.click("#confirm-reset-backend-simulation");
    await page.waitForTimeout(1200);
    const health = await (await request.get(`${STUDIO}/api/v1/health`)).json();
    expect(health.buffered_readings).toBe(0);
    // The durable side is untouched: the session still authenticates afterwards.
    const me = await request.get(`${STUDIO}/api/v1/g01/me`);
    expect(me.status()).toBe(200);
  });

  test("the studio writes nothing to browser storage", async ({ page }) => {
    await gotoStudio(page);
    await enterSimulation(page);
    for (const p of PAGES) {
      await page.click(`a[data-page-link="${p}"]`);
      await page.waitForTimeout(120);
    }
    const storage = await page.evaluate(() => ({ local: { ...localStorage }, session: { ...sessionStorage } }));
    // A6 reconciliation for this milestone: the studio introduces NO storage of its own.
    // The only key is the adopted shell's theme preference, which is a display setting.
    const keys = [...Object.keys(storage.local), ...Object.keys(storage.session)];
    expect(keys.filter((key) => key !== "agrisense.theme" && !key.startsWith("agrisense.locale"))).toEqual([]);
    expect(JSON.stringify(storage)).not.toMatch(/ses-|Bearer|token|farm|Riverside/i);
  });

  test("no credential reaches browser code or browser storage", async ({ page }) => {
    await gotoStudio(page);
    await enterSimulation(page);
    const stored = await page.evaluate(() => ({
      local: { ...localStorage },
      session: { ...sessionStorage },
      globals: Object.keys(window).filter((key) => /token|credential|bearer/i.test(key))
    }));
    expect(JSON.stringify(stored)).not.toMatch(/ses-|Bearer|token=/i);
    for (const path of ["/src/main.js", "/src/api/backendAdapter.js", "/src/api/profile.js"]) {
      const response = await page.request.get(`${STUDIO}${path}`);
      const text = await response.text();
      expect(text).not.toMatch(/Bearer\s+[A-Za-z0-9._-]{8,}/);
      expect(text).not.toMatch(/session_token["']?\s*[:=]\s*["'][^"']+/);
    }
  });
});
