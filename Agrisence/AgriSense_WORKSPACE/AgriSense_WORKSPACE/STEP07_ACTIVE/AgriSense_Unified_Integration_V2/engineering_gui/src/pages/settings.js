/** Diagnostics & Settings: profile, locale, theme, fixture identity and limits. */
import { badge, callout, kvList, table, el } from "../components/status.js";
import { translate, translationCoverage } from "../locale.js";
import { THEMES } from "../theme.js";
import { PROFILES, describeProfile } from "../api/profile.js";
import { READ_ONLY_ENDPOINT_COUNT, RESPONSE_CONTRACTS } from "../api/readOnlyAdapter.js";
import { buildExportPayload, exportFile } from "../export.js";
import { pageHeader, provenanceFooter, dataSourceLine, capabilityDisclosure } from "./common.js";

export function renderSettings(container, ctx) {
  container.appendChild(pageHeader(ctx.t("page.settings.title"),
    "Source profile, locale, theme, fixture identity and known limitations. No credentials are entered, stored or transmitted from this page.", {
      status: badge("synthetic", ctx.t("label.synthetic"))
    }));

  const body = document.createElement("div");
  body.className = "page__body";

  body.appendChild(dataSourceLine(ctx.snapshot?.source, ctx.profileId));

  const profileSection = document.createElement("section");
  profileSection.className = "card";
  profileSection.appendChild(el("h2", "card__title", ctx.t("control.profile")));
  profileSection.appendChild(table(["Profile", "Status", "Network", "Synthetic", "Persistent", "Default"],
    ["MOCK", "SIMULATION", "HARDWARE_MONITORING"].map((name) => {
      const profile = PROFILES[name];
      const availability = ctx.profileId === name ? "active"
        : ctx.unavailableReason?.(name) ?? "selectable";
      return [name, availability, profile.network ? "this machine's backend" : "none",
        profile.synthetic ? "yes" : "no", profile.persistent ? "yes" : "no",
        name === "MOCK" ? "yes" : "no"];
    })));
  profileSection.appendChild(callout("unavailable",
    `HARDWARE_MONITORING is read-only and stays unavailable until genuine enrolled hardware reports: ${ctx.unavailableReason?.("HARDWARE_MONITORING") ?? "no hardware is enrolled in this allocation"}.`, null));
  body.appendChild(profileSection);

  const localeSection = document.createElement("section");
  localeSection.className = "card";
  localeSection.appendChild(el("h2", "card__title", ctx.t("control.locale")));
  localeSection.appendChild(kvList([
    ["active locale", ctx.locale],
    ["text direction", ctx.localeDirection],
    ["translation coverage", `${translationCoverage().translated}/${translationCoverage().total} authored strings`]
  ]));
  const localeNote = document.createElement("p");
  localeNote.className = "small muted";
  localeNote.textContent = "Arabic covers the shell chrome and the quick-start documentation. Product data and long-form prose remain English-only; this is not a claim of complete localization.";
  localeSection.appendChild(localeNote);
  body.appendChild(localeSection);

  const themeSection = document.createElement("section");
  themeSection.className = "card";
  themeSection.appendChild(el("h2", "card__title", ctx.t("control.theme")));
  themeSection.appendChild(kvList([
    ["active theme", ctx.theme],
    ["token source", "assets/tokens.css"],
    ["motion preference", "prefers-reduced-motion is honoured"]
  ]));
  body.appendChild(themeSection);

  const identity = document.createElement("section");
  identity.className = "card";
  identity.appendChild(el("h2", "card__title", "Fixture identity"));
  identity.appendChild(kvList([
    ["bundle", ctx.snapshot?.bundleId ?? "not loaded"],
    ["as-of", ctx.snapshot?.asOf ?? "—"],
    ["provenance", ctx.snapshot?.provenance ?? "synthetic"],
    ["network calls", String(ctx.snapshot?.networkCalls ?? 0)]
  ]));
  body.appendChild(identity);

  const limits = document.createElement("section");
  limits.className = "card";
  limits.appendChild(el("h2", "card__title", "Known limitations"));
  limits.appendChild(table(["Limitation", "Effect"], [
    ["No physical hardware in this prototype", "Readings are synthetic, positions and levels are unconfirmed, and no actuator feedback exists."],
    ["Hardware monitoring unavailable", "The read-only profile needs genuine enrolled hardware; without it the profile is refused with a reason, never simulated."],
    ["Arabic chrome only", "Navigation, labels and state messages are translated; long-form prose and fixture data remain English."],
    ["No agronomic decision authority", "The studio displays service results; it draws no scientific, agronomic or safety conclusion of its own."]
  ]));
  body.appendChild(limits);

  const exportSection = document.createElement("section");
  exportSection.className = "card";
  exportSection.appendChild(el("h2", "card__title", "Export this view"));
  exportSection.appendChild(el("p", "small", "JSON and CSV are generated from the current fixture view and session-local inputs only. They carry an explicit synthetic marker and exclude credentials, tokens, filesystem paths and owner data."));
  const exportRow = document.createElement("div");
  exportRow.className = "button-row";
  for (const format of ["json", "csv"]) {
    const button = el("button", "button");
    button.type = "button";
    button.textContent = format === "json" ? "Download JSON" : "Download CSV";
    button.addEventListener("click", () => ctx.onExport?.(format));
    exportRow.appendChild(button);
  }
  exportSection.appendChild(exportRow);
  body.appendChild(exportSection);

  const compatibility = document.createElement("section");
  compatibility.className = "card";
  compatibility.appendChild(el("h2", "card__title", "Compatibility and adapter availability"));
  compatibility.appendChild(table(["Item", "State", "Note"], [
    ["Model compatibility verdict", "not asserted", "No explicit verdict is exposed by the pinned source."],
    ["Backend adapter", ctx.profileId === "MOCK" ? "not used in MOCK" : "in use", "Requests go to this machine's backend through the studio proxy, under the operator's own session."],
    ["Pinned response contracts", `${Object.keys(RESPONSE_CONTRACTS).length} of ${READ_ONLY_ENDPOINT_COUNT} templates`, "Only contracted endpoints could ever execute; none is reachable from MOCK."],
    ["Proposed templates", `${READ_ONLY_ENDPOINT_COUNT}`, "Proposal inventory, not runtime-verified routes."]
  ]));
  body.appendChild(compatibility);

  const provenance = document.createElement("section");
  provenance.className = "card";
  provenance.appendChild(el("h2", "card__title", "Version provenance"));
  provenance.appendChild(kvList([
    ["shell version", ctx.version ?? "unversioned"],
    ["fixture bundle", ctx.snapshot?.bundleId ?? "not loaded"],
    ["fixture as-of", ctx.snapshot?.asOf ?? "—"],
    ["recorded at", ctx.snapshot ? "fixture timestamp" : "—"]
  ]));
  body.appendChild(provenance);

  const recovery = document.createElement("section");
  recovery.className = "card";
  recovery.appendChild(el("h2", "card__title", "Session-local reset"));
  recovery.appendChild(table(["Action", "Effect"], [
    ["Reset scenarios", "clears local overrides, journey draft, scenario selections and alert filters in this tab"],
    ["Backend calls", "none — the reset never contacts a backend endpoint"],
    ["Owner data", "untouched — no stored record is deleted"],
    ["Real devices", "untouched — no command is issued"]
  ]));
  const reset = el("button", "button");
  reset.type = "button";
  reset.textContent = "Reset session-local scenarios";
  reset.addEventListener("click", () => {
    if (reset.dataset.confirming === "true") return;
    reset.dataset.confirming = "true";
    const confirmRow = document.createElement("div");
    confirmRow.className = "reset-confirm";
    confirmRow.setAttribute("role", "group");
    confirmRow.setAttribute("aria-label", "Confirm local reset");
    const question = el("p", "small");
    question.textContent = "This clears local synthetic state in this tab only. Locale and theme are preserved.";
    const cancel = el("button", "button button--quiet");
    cancel.type = "button";
    cancel.textContent = "Cancel";
    cancel.addEventListener("click", () => {
      confirmRow.remove();
      reset.dataset.confirming = "false";
      reset.textContent = "Reset session-local scenarios";
      reset.focus();
    });
    const confirm = el("button", "button");
    confirm.type = "button";
    confirm.textContent = "Confirm reset";
    confirm.addEventListener("click", () => {
      confirmRow.remove();
      ctx.onResetScenarios?.();
    });
    confirmRow.append(question, cancel, confirm);
    recovery.appendChild(confirmRow);
    cancel.focus();
  });
  recovery.appendChild(reset);
  body.appendChild(recovery);

  if (ctx.error) {
    const copy = el("button", "button");
    copy.type = "button";
    copy.textContent = "Copy error information";
    copy.addEventListener("click", () => ctx.onCopyError?.(ctx.error));
    const errorCard = document.createElement("section");
    errorCard.className = "card";
    errorCard.appendChild(el("h2", "card__title", "Last error"));
    errorCard.appendChild(callout("fault", ctx.error.code ?? "error", ctx.error.message ?? "unknown"));
    errorCard.appendChild(copy);
    body.appendChild(errorCard);
  }

  const docs = document.createElement("section");
  docs.className = "card";
  docs.appendChild(el("h2", "card__title", "Documentation"));
  docs.appendChild(table(["Document", "Repository-relative path"], [
    ["UX and architecture specification", "docs/M3/parallel/P3-engineering-gui/P3_02_UX_ARCHITECTURE_SPECIFICATION.md"],
    ["Architecture decisions", "docs/M3/parallel/P3-engineering-gui/P3_02_ARCHITECTURE_DECISIONS.md"],
    ["Design tokens", "docs/M3/parallel/P3-engineering-gui/UI_DESIGN_TOKENS.md"],
    ["Page contracts", "docs/M3/parallel/P3-engineering-gui/UI_PAGE_CONTRACTS.json"],
    ["State and source contract", "docs/M3/parallel/P3-engineering-gui/UI_STATE_AND_SOURCE_CONTRACT.md"],
    ["Fixture contract", "docs/M3/parallel/P3-engineering-gui/SCENARIO_FIXTURE_CONTRACT.json"]
  ]));
  const pathNote = document.createElement("p");
  pathNote.className = "small muted";
  pathNote.textContent = "Paths are repository-relative. This shell is served from engineering_gui/, so links that point above that root are intentionally shown as text rather than links.";
  docs.appendChild(pathNote);
  body.appendChild(docs);

  // Backend simulation reset: the one write this page performs, with its exact scope.
  // Explicit recovery: one button, no timer, no retry loop.
  const session = document.createElement("section");
  session.className = "card";
  session.appendChild(el("h2", "card__title", "Refresh the source"));
  session.appendChild(el("p", "small",
    "Refresh re-reads the active source once. There is no polling loop and no automatic retry: if the backend is unreachable the error stays visible until you ask again."));
  const refreshButton = el("button", "button");
  refreshButton.type = "button";
  refreshButton.id = "refresh-source";
  refreshButton.textContent = "Refresh source now";
  refreshButton.addEventListener("click", async () => {
    refreshButton.disabled = true;
    try {
      await ctx.onRefresh?.();
    } finally {
      refreshButton.disabled = false;
    }
  });
  session.appendChild(refreshButton);
  if (ctx.error) {
    const line = el("p", "small");
    line.id = "refresh-error-line";
    line.textContent = `Last error: ${ctx.error.code ?? "error"} — ${ctx.error.message ?? ""}`;
    session.appendChild(line);
  }
  body.appendChild(session);

  const backendReset = document.createElement("section");
  backendReset.className = "card";
  backendReset.appendChild(el("h2", "card__title", "Reset simulation state (backend)"));
  backendReset.appendChild(el("p", "small",
    "DELETE /api/v1/readings drops the in-memory readings buffer for this scope. Nothing else is reset, and the button says so before it runs."));
  backendReset.appendChild(table(["Touched", "Not touched"], [[
    "the in-memory climate readings buffer for farm Riverside, plot p1",
    "the G01 identity and authority store · the G02 durable scheduler · irrigation state · ventilation state and overrides · any audit or evidence record · anything physical"
  ]]));
  const resetBackend = el("button", "button");
  resetBackend.type = "button";
  resetBackend.id = "reset-backend-simulation";
  const liveProfile = ctx.profileId === "SIMULATION";
  resetBackend.disabled = !liveProfile;
  resetBackend.textContent = "Clear the readings buffer";
  if (!liveProfile) {
    const reason = "Only SIMULATION can write to the backend. MOCK keeps fixtures and the read-only profile refuses every write.";
    resetBackend.dataset.disabledReason = reason;
    resetBackend.title = reason;
    const why = el("p", "small muted");
    why.id = "reset-backend-reason";
    why.textContent = reason;
    backendReset.appendChild(why);
  }
  resetBackend.addEventListener("click", async () => {
    if (resetBackend.dataset.confirming === "true") return;
    resetBackend.dataset.confirming = "true";
    const row = document.createElement("div");
    row.className = "reset-confirm";
    row.setAttribute("role", "group");
    row.setAttribute("aria-label", "Confirm simulation reset");
    const question = el("p", "small");
    question.textContent = "Clear the readings buffer for Riverside · p1? No durable record is deleted.";
    const cancel = el("button", "button button--quiet");
    cancel.type = "button";
    cancel.textContent = "Cancel";
    cancel.addEventListener("click", () => {
      row.remove();
      resetBackend.dataset.confirming = "false";
      resetBackend.focus();
    });
    const confirm = el("button", "button");
    confirm.type = "button";
    confirm.id = "confirm-reset-backend-simulation";
    confirm.textContent = "Confirm clear";
    confirm.addEventListener("click", async () => {
      row.remove();
      resetBackend.dataset.confirming = "false";
      resetBackend.disabled = true;
      try {
        await ctx.actions.reset();
        await ctx.actions.refresh();
      } finally {
        resetBackend.disabled = ctx.profileId !== "SIMULATION";
      }
    });
    row.append(question, cancel, confirm);
    backendReset.appendChild(row);
    cancel.focus();
  });
  backendReset.appendChild(resetBackend);
  body.appendChild(backendReset);

  // Session evidence: the artefact a reviewer checks instead of a screenshot.
  const evidence = document.createElement("section");
  evidence.className = "card";
  evidence.appendChild(el("h2", "card__title", "Session evidence export"));
  evidence.appendChild(el("p", "small",
    "One JSON file recording the active profile, what the proxy reported, the endpoints this session called, every action with its HTTP status, and a SHA-256 over the payload. It contains no credential, token, cookie or filesystem path."));
  evidence.appendChild(table(["Included", "Excluded"], [[
    "profile · proxy availability · roles and memberships · endpoints used · health · scheduler status · model and actuation flags · action log · provenance · stated limits",
    "session tokens · cookies · passwords · filesystem paths · owner personal data · anything the studio did not actually receive"
  ]]));
  const exportEvidence = el("button", "button");
  exportEvidence.type = "button";
  exportEvidence.id = "export-session-evidence";
  exportEvidence.textContent = "Download session evidence (JSON)";
  exportEvidence.addEventListener("click", () => ctx.onExportEvidence?.());
  evidence.appendChild(exportEvidence);
  body.appendChild(evidence);

  container.appendChild(body);
  container.appendChild(capabilityDisclosure("settings"));

  container.appendChild(provenanceFooter(ctx.snapshot));
}

export function profileStatusTable() {
  return Object.values(PROFILES).map((definition) => ({
    id: definition.id,
    label: definition.label,
    enabledByDefault: definition.enabledByDefault,
    network: definition.network,
    synthetic: definition.synthetic
  }));
}

export const THEME_IDS = Object.freeze(Object.keys(THEMES));
export const DEFAULT_LOCALE = "en";

export function t(key, locale = "en") { return translate(key, locale); }
