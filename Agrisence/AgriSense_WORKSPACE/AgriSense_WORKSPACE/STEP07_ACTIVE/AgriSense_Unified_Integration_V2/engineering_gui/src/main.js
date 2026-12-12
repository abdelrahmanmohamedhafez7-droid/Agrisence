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
import { ProfileController, DEFAULT_PROFILE } from "./api/profile.js";
import { SourceState, STATE } from "./state/sourceState.js";
import { createMockSource } from "./api/mockAdapter.js";
import { SourceError } from "./api/errors.js";
import { PAGE_ORDER, rendererFor } from "./pages/index.js";
import { buildExportPayload, exportFile } from "./export.js";
import { buildViewState } from "./viewState.js";
import { readingsForScenario } from "./domain/sensorState.js";

const dom = {
  main: document.getElementById("main-content"),
  announce: document.getElementById("route-announce"),
  source: document.getElementById("source-indicator"),
  profile: document.getElementById("profile-select"),
  localeToggle: document.getElementById("locale-toggle"),
  themeToggle: document.getElementById("theme-toggle"),
  navLinks: Array.from(document.querySelectorAll("[data-page-link]")),
  pages: new Map(PAGE_ORDER.map((id) => [id, document.getElementById(`page-${id}`)])),
  documentElement: document.documentElement
};

const locale = new LocaleController(readStoredLocale() ?? "en");
const theme = new ThemeController(readStoredTheme() ?? preferredTheme());
const router = new Router(pageFromHash(typeof window === "undefined" ? "" : window.location.hash) ?? "overview");
const profile = new ProfileController(DEFAULT_PROFILE);
const state = new SourceState(DEFAULT_PROFILE);
const source = createMockSource();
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

function refresh({ announce = false } = {}) {
  try {
    snapshot = source.getSnapshot();
    state.apply({
      generation: profile.generation,
      profile: profile.profile,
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
  noteNode.textContent = "No fallback to another source is performed. The MOCK profile remains available and unaffected.";
  container.appendChild(noteNode);

  const recovery = document.createElement("button");
  recovery.type = "button";
  recovery.className = "button";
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
  dom.source.textContent = state.profile === "READ_ONLY_BACKEND"
    ? "READ_ONLY_BACKEND · not configured"
    : "MOCK · synthetic fixtures";
  dom.source.dataset.source = state.profile;
  dom.source.setAttribute("aria-label", `Active source: ${state.profile}`);

  const container = dom.pages.get(pageId);
  const focusToken = captureFocus();
  while (container.firstChild) container.removeChild(container.firstChild);

  const ctx = {
    snapshot,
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

dom.profile.addEventListener("change", (event) => {
  const next = event.target.value;
  if (next === "READ_ONLY_BACKEND") {
    lastError = new SourceError(
      "READ_ONLY_BACKEND is disabled until a private isolated test backend is configured and verified",
      "PROFILE_DISABLED"
    );
    state.unavailable(lastError);
    event.target.value = "MOCK";
    render({ announce: true });
    return;
  }
  if (next === profile.profile) return;
  try {
    profile.select(next);
  } catch (error) {
    lastError = error;
    state.unavailable(error);
    event.target.value = profile.profile;
    render({ announce: true });
    return;
  }
  state.clearForProfile(next);
  render({ announce: true });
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

refresh();

export { locale, theme, router, profile, state, source, snapshot };
