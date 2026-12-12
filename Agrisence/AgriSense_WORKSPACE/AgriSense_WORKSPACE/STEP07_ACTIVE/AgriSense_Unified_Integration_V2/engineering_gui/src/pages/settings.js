/** Diagnostics & Settings: profile, locale, theme, fixture identity and limits. */
import { badge, callout, kvList, table, el } from "../components/status.js";
import { translate, translationCoverage } from "../locale.js";
import { THEMES } from "../theme.js";
import { PROFILES, describeProfile } from "../api/profile.js";
import { pageHeader, provenanceFooter } from "./common.js";

export function renderSettings(container, ctx) {
  container.appendChild(pageHeader(ctx.t("page.settings.title"),
    "Source profile, locale, theme, fixture identity and known limitations. No credentials are entered, stored or transmitted from this page.", {
      status: badge("synthetic", ctx.t("label.synthetic"))
    }));

  const body = document.createElement("div");
  body.className = "page__body";

  const profileSection = document.createElement("section");
  profileSection.className = "card";
  profileSection.appendChild(el("h2", "card__title", ctx.t("control.profile")));
  profileSection.appendChild(table(["Profile", "Status", "Network", "Synthetic", "Default"], [
    ["MOCK", "enabled", "none", "yes", "yes"],
    ["READ_ONLY_BACKEND", "disabled", "loopback only", "no", "no"]
  ]));
  profileSection.appendChild(callout("unavailable", ctx.t("profile.unavailable.reason"), null));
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
    ["No browser engine in this environment", "No real-browser, visual or assistive-technology acceptance is claimed."],
    ["Read-only profile disabled", "No backend request is made; the adapter is present but inert."],
    ["Arabic chrome only", "Navigation, labels and state messages are translated; long-form prose and fixture data remain English."],
    ["Fixture-only data", "No scientific, agronomic or safety conclusion may be drawn."]
  ]));
  body.appendChild(limits);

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

  container.appendChild(body);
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
