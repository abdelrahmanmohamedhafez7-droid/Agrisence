/**
 * Application bootstrap.
 *
 * Order of guarantees:
 *   1. MOCK is the only enabled source; nothing network-related is constructed.
 *   2. Profile switches invalidate outstanding work and clear source-specific
 *      data before a page is rendered.
 *   3. Every page states its data source and provenance.
 */
import "./theme.js";
import "./locale.js";

import { Router, pageFromHash } from "./router.js";
import { LocaleController, readStoredLocale, applyDocumentLocale } from "./locale.js";
import { ThemeController, preferredTheme, readStoredTheme } from "./theme.js";
import { ProfileController, DEFAULT_PROFILE, describeProfile } from "./api/profile.js";
import { SourceState, STATE } from "./state/sourceState.js";
import { createMockSource } from "./api/mockAdapter.js";
import { createBackendSource, probeStudioSession } from "./api/backendAdapter.js";
import { CAPABILITIES } from "./api/capabilities.js";
import {
  renderActionResult, renderCapabilityTable, renderCameraUpload, renderDurableCapture,
  renderAlertLifecycle,
  renderJourneyRunner, renderSyntheticInputs
} from "./live.js";
import { SourceError } from "./api/errors.js";
import { PAGE_ORDER, rendererFor } from "./pages/index.js";
import { buildExportPayload, exportFile, buildEvidencePayload, digestPayload, evidenceFileName } from "./export.js";
import { buildViewState } from "./viewState.js";
import { readingsForScenario } from "./domain/sensorState.js";

const dom = {
  main: document.getElementById("main-content"),
  announce: document.getElementById("route-announce"),
  source: document.getElementById("source-indicator"),
  profile: document.getElementById("profile-select"),
  localeToggle: document.getElementById("locale-toggle"),
  themeToggle: document.getElementById("theme-toggle"),
  banner: document.getElementById("profile-banner"),
  navLinks: Array.from(document.querySelectorAll("[data-page-link]")),
  pages: new Map(PAGE_ORDER.map((id) => [id, document.getElementById(`page-${id}`)])),
  documentElement: document.documentElement
};

const locale = new LocaleController(readStoredLocale() ?? "en");
const theme = new ThemeController(readStoredTheme() ?? preferredTheme());
const router = new Router(pageFromHash(typeof window === "undefined" ? "" : window.location.hash) ?? "overview");
const profile = new ProfileController(DEFAULT_PROFILE);
const state = new SourceState(DEFAULT_PROFILE);
const mockSource = createMockSource();
let source = mockSource;
let backendSource = null;
/** Session log of actions performed in this studio; never a source of truth. */
const actionLog = [];
/** What the proxy reported about the backend (booleans only, never a token). */
let availability = null;
/** Mirrors package.json "version"; kept literal so the browser bundle stays dependency-free. */
const SHELL_VERSION = "0.1.0";

/**
 * A filter change must not destroy the element the user is typing into. The
 * renderer rebuilds the page, so the focused control is identified before the
 * rebuild and restored afterwards, together with its caret position.
 */
function captureFocus() {
  const active = document.activeElement;
  if (!active || !dom.main.contains(active)) return null;
  const key = active.dataset?.focusKey || active.id;
  if (!key) return null;
  const token = { key };
  if (typeof active.selectionStart === "number") {
    token.start = active.selectionStart;
    token.end = active.selectionEnd ?? active.selectionStart;
  }
  return token;
}

function restoreFocus(token) {
  if (!token) return;
  const candidates = dom.main.querySelectorAll("[data-focus-key], [id]");
  for (const node of candidates) {
    const key = node.dataset?.focusKey || node.id;
    if (key !== token.key) continue;
    if (typeof node.focus === "function") node.focus({ preventScroll: true });
    if (token.start !== null && typeof node.setSelectionRange === "function") {
      try { node.setSelectionRange(token.start, token.end); } catch { /* not text-entry */ }
    }
    return;
  }
}

function setOverride(channel, value) {
  overrides = Object.freeze({ ...overrides, [channel]: value });
  editorMessage = `${channel}: local synthetic value applied in this session only; no backend model was run.`;
  render();
}

function resetOverrides() {
  overrides = Object.freeze({});
  editorMessage = "All local inputs cleared; the fixture readings are restored.";
  render();
}

function setJourneyDraft(patch) {
  journeyDraft = Object.freeze({ ...journeyDraft, ...patch });
  render();
}

function resetScenarios() {
  overrides = Object.freeze({});
  selectedChannel = null;
  selectedJourney = null;
  journeyDraft = Object.freeze({ cropId: "", note: "" });
  sensorScenario = "nominal";
  irrigationVariant = "completed";
  cameraVariant = "unavailable";
  windowVariant = "both_nominal";
  alertVariant = "sequence";
  alertSource = "";
  alertSeverity = "";
  alertLifecycle = "";
  editorMessage = null;
  query = "";
  qualityFilter = "";
  render();
}

function downloadExport(format) {
  const view = buildViewState({
    snapshot,
    scenario: currentScenario(),
    journeyId: selectedJourney,
    selectedJourney,
    journeyDraft,
    sensorScenario,
    overrides,
    readings: readingsForScenario(snapshot, sensorScenario),
    irrigationVariant,
    windowVariant,
    cameraVariant,
    alertVariant,
    alertSource,
    alertSeverity,
    alertLifecycle,
    alerts: snapshot?.alerts?.[alertVariant] ?? []
  });
  const payload = buildExportPayload({ ...view, version: SHELL_VERSION });
  const file = exportFile(payload, format);
  const url = URL.createObjectURL(new Blob([file.body], { type: file.mime }));
  const link = document.createElement("a");
  link.href = url;
  link.download = file.filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  editorMessage = `${file.filename} exported from the current view.`;
  render();
}

async function downloadEvidence() {
  const payload = buildEvidencePayload({
    profileId: state.profile,
    availability,
    snapshot,
    actionLog,
    scheduler: snapshot?.backend?.scheduler ?? null,
    version: SHELL_VERSION,
    locale: locale.locale,
    theme: theme.theme
  });
  const digest = await digestPayload(payload);
  const withDigest = { ...payload, evidence_sha256: digest };
  const body = JSON.stringify(withDigest, null, 2);
  const filename = evidenceFileName(state.profile, payload.captured_at);
  const url = URL.createObjectURL(new Blob([body], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  editorMessage = `${filename} exported · sha256 ${digest.slice(0, 16)}… · ${actionLog.length} action ${actionLog.length === 1 ? "record" : "records"}`;
  render();
}

function copyError() {
  const text = lastError ? `${lastError.code ?? "ERROR"}: ${lastError.message ?? ""}` : "";
  const done = () => { editorMessage = "Error text copied to the clipboard."; render(); };
  const failed = () => { editorMessage = "Clipboard unavailable; the error remains visible below."; render(); };
  try {
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(failed);
      return;
    }
    throw new Error("no clipboard");
  } catch {
    failed();
  }
}

function resetToMock() {
  lastError = null;
  state.reset();
  profile.select("MOCK");
  refresh();
}

let snapshot = null;
let selectedJourney = null;
let selectedChannel = null;
let query = "";
let qualityFilter = "";
let irrigationVariant = "completed";
let cameraVariant = "unavailable";
let windowVariant = "both_nominal";
let alertVariant = "sequence";
let alertSource = "";
let alertSeverity = "";
let alertLifecycle = "";
let overrides = Object.freeze({});
let editorMessage = null;
let sensorScenario = "nominal";
let journeyDraft = Object.freeze({ cropId: "", note: "" });

let lastError = null;

/**
 * Loads the current profile's snapshot.
 *
 * MOCK is synchronous and calls no network code. SIMULATION/MONITORING await the real
 * backend; a failure becomes an error state in that profile — never a fixture fallback.
 */
async function refresh({ announce = false } = {}) {
  const startedFor = { profile: profile.profile, generation: profile.generation };
  if (startedFor.profile === "MOCK") {
    try {
      source = mockSource;
      snapshot = source.getSnapshot();
      state.apply({
        generation: startedFor.generation,
        profile: startedFor.profile,
        data: snapshot,
        provenance: "synthetic",
        state: STATE.READY,
        actionsEnabled: false
      });
      lastError = null;
    } catch (error) {
      state.fail(error);
      lastError = error;
    }
    render({ announce });
    return;
  }

  if (profile.unavailableReason(startedFor.profile)) {
    lastError = new SourceError(profile.unavailableReason(startedFor.profile), "PROFILE_UNAVAILABLE");
    state.unavailable(lastError);
    render({ announce });
    return;
  }

  state.state = STATE.LOADING;
  render({ announce });
  try {
    if (!backendSource || backendSource.profile !== startedFor.profile) {
      backendSource = createBackendSource({ profile: startedFor.profile });
    }
    source = backendSource;
    const loaded = await source.getSnapshot();
    if (!profile.accepts(startedFor)) {
      throw new SourceError("result belongs to an invalidated generation", "STALE_RESPONSE");
    }
    snapshot = loaded;
    state.apply({
      generation: startedFor.generation,
      profile: startedFor.profile,
      data: snapshot,
      provenance: "backend",
      state: STATE.READY,
      actionsEnabled: true
    });
    lastError = null;
  } catch (error) {
    lastError = error;
    // A stale result from another profile must not overwrite the current state.
    if (error?.code === "STALE_RESPONSE") return;
    state.fail(error);
  }
  render({ announce });
}

function journeyCrops() {
  if (!snapshot) return [];
  const ids = snapshot.journeyIds ?? [];
  const crops = new Set();
  for (const id of ids) {
    try {
      const crop = source.getSnapshotFor(id)?.crop?.id;
      if (crop) crops.add(crop);
    } catch { /* a scenario without a fixture must not break the page */ }
  }
  return Object.freeze(Array.from(crops));
}

function currentScenario() {
  if (!snapshot) return null;
  const id = selectedJourney ?? snapshot.journeys?.[0]?.id;
  if (!id) return null;
  try { return source.getSnapshotFor(id); } catch { return null; }
}

/**
 * The live-action surface handed to pages. Every member is a request the backend may
 * refuse; none of them decides anything locally. Actions exist only in SIMULATION.
 */
function liveActions() {
  const ensure = () => {
    if (state.profile !== "SIMULATION") {
      throw new SourceError(
        `actions are only available in SIMULATION (current profile: ${state.profile})`,
        "PROFILE_UNAVAILABLE"
      );
    }
    if (!backendSource) throw new SourceError("no backend source is attached", "NO_BACKEND");
    return backendSource;
  };
  return Object.freeze({
    evaluate: (journeyId, inputs) => ensure().evaluateJourney(journeyId, inputs),
    monitor: (journeyId, inputs) => ensure().monitorJourney(journeyId, inputs),
    ingest: (base) => ensure().ingestWindow({ farm: base?.farm ?? "Riverside", plot: base?.plot ?? "p1", base }),
    predict: (file, options) => ensure().predictImage(file, options),
    reset: () => ensure().resetBuffer({ farm: "Riverside", plot: "p1" }),
    scheduler: () => ensure().schedulerStatus(),
    captureRequests: (scope) => ensure().captureRequests(scope),
    uploadCapture: (payload) => ensure().uploadCapture(payload),
    captureStatus: (captureId) => ensure().captureStatus(captureId),
    runCaptureInference: (captureId) => ensure().runCaptureInference(captureId),
    listAlerts: (scope) => ensure().listAlerts(scope),
    syncAlerts: (payload) => ensure().syncAlerts(payload),
    acknowledgeAlert: (alertId) => ensure().acknowledgeAlert(alertId),
    notifications: () => ensure().listNotifications(),
    refresh: () => refresh()
  });
}

/** Asks the studio proxy what it can reach. Booleans only — no token is returned. */
async function probeAvailability() {
  // The request lives in the adapter so that network access stays confined to one
  // module (enforced by tests/staticStructure.test.mjs).
  availability = await probeStudioSession();
  profile.setAvailability({ backends: availability });
  syncProfileOptions();
  return availability;
}

/** Enables/disables profile options from measured availability, and states why. */
function syncProfileOptions() {
  const reasons = {
    SIMULATION: profile.unavailableReason("SIMULATION"),
    HARDWARE_MONITORING: profile.unavailableReason("HARDWARE_MONITORING")
  };
  for (const option of Array.from(dom.profile?.options ?? [])) {
    const reason = reasons[option.value];
    if (reason === undefined) continue;
    option.disabled = Boolean(reason);
    option.title = reason ?? "";
    option.textContent = reason
      ? `${option.dataset.label} — unavailable: ${reason}`
      : option.dataset.label;
  }
}

function renderSourceFailure(container, ctx) {
  const heading = document.createElement("h1");
  heading.textContent = ctx.t(`page.${router.current}.title`);
  const purpose = document.createElement("p");
  purpose.className = "page__purpose";
  purpose.textContent = ctx.t("state.unavailable");
  container.appendChild(heading);
  container.appendChild(purpose);
  const card = document.createElement("div");
  card.className = "state-card";
  card.dataset.state = state.state;
  const icon = document.createElement("span");
  icon.className = "state-card__icon";
  icon.textContent = state.state === "error" ? "✕" : "⊘";
  const title = document.createElement("p");
  title.className = "state-card__title";
  title.textContent = state.state === "error" ? ctx.t("state.error") : ctx.t("state.unavailable");
  const detail = document.createElement("p");
  detail.className = "state-card__detail";
  detail.textContent = lastError?.message ?? ctx.t("profile.unavailable.reason");
  card.append(icon, title, detail);
  container.appendChild(card);
  const noteNode = document.createElement("p");
  noteNode.className = "small muted";
  noteNode.textContent = "No automatic fallback was performed. Retry the same source, or switch to MOCK explicitly if you want fixtures instead.";
  container.appendChild(noteNode);

  // Recovery is explicit in both directions: ask the same source again, or deliberately
  // switch to fixtures. Nothing happens on a timer and nothing swaps behind the operator.
  const retry = document.createElement("button");
  retry.type = "button";
  retry.className = "button";
  retry.id = "refresh-source";
  retry.textContent = "Retry this source now";
  retry.addEventListener("click", async () => {
    retry.disabled = true;
    try {
      await refresh({ announce: true });
    } finally {
      retry.disabled = false;
    }
  });
  container.appendChild(retry);

  const recovery = document.createElement("button");
  recovery.type = "button";
  recovery.className = "button button--quiet";
  recovery.id = "return-to-mock";
  recovery.textContent = "Return to MOCK fixtures";
  recovery.addEventListener("click", () => resetToMock());
  container.appendChild(recovery);
}

function render({ announce = false } = {}) {
  const pageId = router.current;
  for (const [id, node] of dom.pages) node.hidden = id !== pageId;
  for (const link of dom.navLinks) {
    const active = link.dataset.pageLink === pageId;
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  const definition = describeProfile(state.profile);
  dom.source.textContent = definition?.banner ?? state.profile;
  dom.source.dataset.source = state.profile;
  dom.source.setAttribute("aria-label", `Active source: ${state.profile}`);
  if (dom.banner) {
    dom.banner.textContent = definition?.banner ?? state.profile;
    dom.banner.dataset.profile = state.profile;
    dom.banner.hidden = state.profile === "MOCK";
  }
  dom.documentElement.dataset.profile = state.profile;
  // The state machine's own state, exposed so a stylesheet (or a test) can tell a settled
  // page from one still loading instead of guessing from timing.
  dom.documentElement.dataset.sourceState = state.state;

  const container = dom.pages.get(pageId);
  const focusToken = captureFocus();
  while (container.firstChild) container.removeChild(container.firstChild);

  const ctx = {
    snapshot,
    profileId: state.profile,
    profileDefinition: definition,
    // Pages state why a profile cannot be chosen instead of inventing their own copy.
    unavailableReason: (name) => profile.unavailableReason(name),
    availability,
    capabilities: CAPABILITIES,
    actionLog,
    backend: snapshot?.backend ?? null,
    actions: liveActions(),
    state: state.state,
    error: lastError,
    t: (key) => locale.t(key),
    locale: locale.locale,
    version: SHELL_VERSION,
    localeDirection: locale.direction,
    theme: theme.theme,
    selectedJourney,
    selectedChannel,
    query,
    qualityFilter,
    sensorScenario,
    editorMessage,
    onFilterChange: (patch) => {
      if (typeof patch.query === "string") query = patch.query;
      if (typeof patch.quality === "string") qualityFilter = patch.quality;
      render();
    },
    onScenarioChange: (value) => {
      sensorScenario = typeof value === "string" ? value : "nominal";
      editorMessage = null;
      render();
    },
    onSelectJourney: (id) => { selectedJourney = id; render(); },
    onSelectChannel: (channel) => { selectedChannel = channel; render(); },
    overrides,
    onSetOverride: (channel, value) => setOverride(channel, value),
    onResetOverrides: resetOverrides,
    onResetScenarios: resetScenarios,
    onCopyError: copyError,
    onExport: downloadExport,
    onExportEvidence: downloadEvidence,
    onRefresh: () => refresh({ announce: true }),
    rerender: () => render(),
    journeyDraft,
    onJourneyDraft: setJourneyDraft,
    journeyCrops: journeyCrops(),
    scenario: currentScenario(),
    irrigationVariant,
    onIrrigationVariant: (value) => { irrigationVariant = value; render(); },
    windowVariant,
    onWindowVariant: (value) => { windowVariant = typeof value === "string" ? value : "both_nominal"; render(); },
    windows: snapshot?.windowPairs?.[windowVariant] ?? [],
    camera: snapshot?.camera?.[cameraVariant] ?? null,
    cameraVariant,
    onCameraVariant: (value) => { cameraVariant = value; render(); },
    alertVariant,
    alertSource,
    alertSeverity,
    alertLifecycle,
    onAlertVariant: (value) => { alertVariant = typeof value === "string" ? value : "sequence"; render(); },
    onAlertFilter: (patch) => {
      if (typeof patch.source === "string") alertSource = patch.source;
      if (typeof patch.severity === "string") alertSeverity = patch.severity;
      if (typeof patch.lifecycle === "string") alertLifecycle = patch.lifecycle;
      render();
    },
    alerts: snapshot?.alerts?.[alertVariant] ?? [],
    timeline: snapshot?.alerts?.sequence?.map((alert) => ({ id: `${alert.id}-${alert.lifecycle}`, at: alert.at, kind: alert.lifecycle, provenance: "synthetic", label: alert.detail })) ?? []
  };

  if (state.state === "unavailable" || state.state === "error") {
    renderSourceFailure(container, ctx);
    return;
  }
  const renderer = rendererFor(pageId);
  if (!renderer) {
    container.appendChild(document.createTextNode("Unknown page"));
    return;
  }
  renderer(container, ctx);
  if (state.profile !== "MOCK") {
    if (pageId === "journeys") renderJourneyRunner(container, ctx);
    if (pageId === "sensors") renderSyntheticInputs(container, ctx);
    if (pageId === "camera") renderCameraUpload(container, ctx);
    if (pageId === "camera") renderDurableCapture(container, ctx);
    if (pageId === "alerts") renderAlertLifecycle(container, ctx);
    renderCapabilityTable(container, ctx, pageId);
    renderActionResult(container, ctx);
  }
  restoreFocus(focusToken);
  if (announce) dom.announce.textContent = `Showing ${pageId}`;
}

/* ------------------------------------------------------------------ */
/* Wiring                                                              */
/* ------------------------------------------------------------------ */

router.subscribe((pageId) => {
  render({ announce: true });
  if (dom.main) dom.main.focus({ preventScroll: false });
});

if (typeof window !== "undefined") {
  window.addEventListener("hashchange", () => {
    router.syncFromLocation();
    render({ announce: true });
  });
}

dom.profile.addEventListener("change", async (event) => {
  const next = event.target.value;
  if (next === profile.profile) return;
  const reason = profile.unavailableReason(next);
  if (reason) {
    lastError = new SourceError(`${next} is unavailable: ${reason}`, "PROFILE_UNAVAILABLE");
    state.unavailable(lastError);
    event.target.value = profile.profile;
    render({ announce: true });
    return;
  }
  try {
    profile.select(next);
  } catch (error) {
    lastError = error;
    state.unavailable(error);
    event.target.value = profile.profile;
    render({ announce: true });
    return;
  }
  // A profile switch discards every datum of the previous profile; nothing is carried over.
  actionLog.length = 0;
  state.clearForProfile(next);
  await refresh({ announce: true });
});

dom.localeToggle.addEventListener("click", () => {
  const next = locale.locale === "en" ? "ar" : "en";
  locale.set(next);
  applyDocumentLocale(next);
  dom.localeToggle.setAttribute("aria-pressed", String(next === "ar"));
  dom.localeToggle.textContent = next === "ar" ? "EN" : "AR";
  render();
});

dom.themeToggle.addEventListener("click", () => {
  theme.toggle();
  dom.themeToggle.textContent = theme.theme === "dark" ? "Light" : "Dark";
  dom.themeToggle.setAttribute("aria-pressed", String(theme.theme === "dark"));
});

/* Initialise document-level locale and theme before the first paint of pages. */
applyDocumentLocale(locale.locale);
theme.set(theme.theme);
dom.themeToggle.textContent = theme.theme === "dark" ? "Light" : "Dark";
dom.themeToggle.setAttribute("aria-pressed", String(theme.theme === "dark"));
dom.localeToggle.setAttribute("aria-pressed", String(locale.locale === "ar"));

await probeAvailability();
await refresh();

export { locale, theme, router, profile, state, snapshot, availability };
