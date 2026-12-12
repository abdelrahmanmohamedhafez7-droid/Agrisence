/** Alerts & Event Timeline: intent, feedback, acknowledgement and resolution stay distinct. */
import { badge, callout, table, timelineList, el } from "../components/status.js";
import { ALERT_LIFECYCLE, ALERT_LIFECYCLE_LABELS, SEVERITY_SOURCES } from "../domain/states.js";
import { dedupeAlerts, latestLifecycle } from "../fixtures/operations.js";
import { orderTimeline } from "../state/timeline.js";
import { pageHeader, provenanceFooter, dataSourceLine, section } from "./common.js";

const SEVERITY_BADGE = Object.freeze({
  fault: ["fault", "Fault"],
  warning: ["warning", "Warning"],
  info: ["unknown", "Information"]
});

const LIFECYCLE_BADGE = Object.freeze({
  intent: ["unknown", "Intent"],
  feedback: ["warning", "Feedback"],
  acknowledged: ["warning", "Acknowledged"],
  resolved: ["healthy", "Resolved"],
  expired: ["fault", "Expired"],
  duplicate: ["offline", "Duplicate"],
  unknown_offline: ["fault", "Unknown / offline"]
});

export function renderAlerts(container, ctx) {
  const scenarios = ctx.snapshot?.alerts ?? {};
  const variant = ctx.alertVariant && scenarios[ctx.alertVariant] ? ctx.alertVariant : "sequence";
  const source = ctx.alerts ?? scenarios[variant] ?? [];
  const filters = { source: ctx.alertSource ?? "", severity: ctx.alertSeverity ?? "", lifecycle: ctx.alertLifecycle ?? "" };
  const alerts = source.filter((alert) => {
    if (filters.source && (alert.severitySource ?? SEVERITY_SOURCES.SYNTHETIC) !== filters.source) return false;
    if (filters.severity && alert.severity !== filters.severity) return false;
    if (filters.lifecycle && alert.lifecycle !== filters.lifecycle) return false;
    return true;
  });
  const deduped = dedupeAlerts(alerts);
  const latest = latestLifecycle(alerts);
  container.appendChild(pageHeader(ctx.t("page.alerts.title"),
    "Intent, feedback, acknowledgement and resolution are separate states, and synthetic severity is never presented as a real reported fault. The timeline is a view of operation records, not an authoritative event ledger.", {
      status: badge("warning", ctx.t("label.synthetic"))
    }));

  const body = document.createElement("div");
  body.className = "page__body";
  body.appendChild(dataSourceLine("MOCK", "MOCK"));
  body.appendChild(callout("synthetic", "Synthetic severity", "Severity values in this fixture are invented for interface testing. They are not device-reported faults and must never be mixed with a real reported fault in the same list without a visible separator."));

  const scenarioBar = document.createElement("div");
  scenarioBar.className = "sensor-filters";
  for (const key of Object.keys(scenarios)) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "button button--small";
    button.textContent = key.replaceAll("_", " ");
    button.setAttribute("aria-pressed", String(variant === key));
    button.addEventListener("click", () => ctx.onAlertVariant?.(key));
    scenarioBar.appendChild(button);
  }
  body.appendChild(scenarioBar);

  const filterBar = document.createElement("div");
  filterBar.className = "sensor-filters";
  const sourceFilter = document.createElement("select");
  sourceFilter.setAttribute("aria-label", "Filter alerts by severity source");
  for (const [value, label] of [["synthetic", "synthetic severity"], ["reported", "reported severity"]]) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    sourceFilter.appendChild(option);
  }
  sourceFilter.value = filters.source;
  sourceFilter.addEventListener("change", (event) => ctx.onAlertFilter?.({ source: event.target.value }));
  filterBar.appendChild(sourceFilter);
  const severityFilter = document.createElement("select");
  severityFilter.setAttribute("aria-label", "Filter alerts by severity");
  for (const value of ["fault", "warning", "info"]) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = value;
    severityFilter.appendChild(option);
  }
  severityFilter.value = filters.severity;
  severityFilter.addEventListener("change", (event) => ctx.onAlertFilter?.({ severity: event.target.value }));
  filterBar.appendChild(severityFilter);
  const lifecycleFilter = document.createElement("select");
  lifecycleFilter.setAttribute("aria-label", "Filter alerts by lifecycle state");
  for (const value of ALERT_LIFECYCLE) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = ALERT_LIFECYCLE_LABELS[value];
    lifecycleFilter.appendChild(option);
  }
  lifecycleFilter.value = filters.lifecycle;
  lifecycleFilter.addEventListener("change", (event) => ctx.onAlertFilter?.({ lifecycle: event.target.value }));
  filterBar.appendChild(lifecycleFilter);
  body.appendChild(filterBar);

  const grid = document.createElement("div");
  grid.className = "alert-grid";
  for (const alert of alerts) {
    const card = document.createElement("article");
    card.className = "alert";
    card.dataset.severitySource = alert.severitySource ?? SEVERITY_SOURCES.SYNTHETIC;
    const head = document.createElement("div");
    head.className = "alert__head";
    head.appendChild(el("p", "alert__title", alert.title));
    head.appendChild(el("span", "alert__id", alert.id));
    card.appendChild(head);
    const meta = document.createElement("div");
    meta.className = "alert__meta";
    meta.appendChild(badge(SEVERITY_BADGE[alert.severity]?.[0] ?? "warning", `${alert.severity} · ${alert.severitySource}`));
    meta.appendChild(el("span", null, alert.at ?? "—"));
    meta.appendChild(el("span", null, `delivery: not attempted`));
    card.appendChild(meta);
    const states = document.createElement("div");
    states.className = "alert__states";
    states.appendChild(badge(LIFECYCLE_BADGE[alert.lifecycle]?.[0] ?? "unknown", LIFECYCLE_BADGE[alert.lifecycle]?.[1] ?? alert.lifecycle));
    card.appendChild(states);
    const detail = document.createElement("p");
    detail.className = "small";
    detail.textContent = alert.detail ?? "";
    card.appendChild(detail);
    grid.appendChild(card);
  }
  body.appendChild(grid);

  const scenarioNote = el("p", "small muted");
  scenarioNote.textContent = `Scenario "${variant.replaceAll("_", " ")}": filters narrow the rendered records only; the scenario label identifies the synthetic bundle and is not a backend filter.`;
  body.appendChild(scenarioNote);

  const lifecycle = section("Lifecycle vocabulary", "closed list; duplicates are not new alerts");
  lifecycle.appendChild(table(["State", "Meaning in this shell"], ALERT_LIFECYCLE.map((state) => [state, ALERT_LIFECYCLE_LABELS[state]])));
  body.appendChild(lifecycle);

  const dedupe = section("Duplicate handling", "same id, same alert");
  const duplicateCount = alerts.length - latest.size;
  dedupe.appendChild(table(["Measure", "Value"], [
    ["records in this fixture", String(alerts.length)],
    ["distinct alert ids", String(latest.size)],
    ["records treated as duplicates", String(duplicateCount)],
    ["deduplication rule", "first occurrence wins for display; later records are marked duplicate, never merged into a new alert"]
  ]));
  body.appendChild(dedupe);

  const boundary = section("Delivery boundary", "what the shell does not do");
  boundary.appendChild(table(["Boundary", "Behaviour"], [
    ["notification delivery", "not attempted; no push, email or device notification exists in this shell"],
    ["severity provenance", "each alert records whether its severity is synthetic or reported"],
    ["resolution", "only an explicit resolution record clears an alert; an acknowledgement does not"],
    ["unknown / offline", "shown as unknown_offline; never converted to zero or to resolved"]
  ]));
  body.appendChild(boundary);

  const timelineSection = section("Event timeline", "operation records only");
  const ordered = orderTimeline(ctx.timeline ?? []);
  timelineSection.appendChild(timelineList(ordered.entries, ordered));
  body.appendChild(timelineSection);

  const limitation = document.createElement("p");
  limitation.className = "small muted";
  limitation.textContent = ordered.limitation;
  body.appendChild(limitation);

  container.appendChild(body);
  container.appendChild(provenanceFooter(ctx.snapshot));
}
