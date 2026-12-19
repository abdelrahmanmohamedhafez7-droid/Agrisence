/** Alerts & Event Timeline: intent, feedback, acknowledgement and resolution stay distinct. */
import { badge, callout, table, timelineList, el } from "../components/status.js";
import { ALERT_LIFECYCLE, ALERT_LIFECYCLE_LABELS, SEVERITY_SOURCES } from "../domain/states.js";
import { dedupeAlerts, latestLifecycle, summariseAlertRecords } from "../fixtures/operations.js";
import { orderTimeline } from "../state/timeline.js";
import { pageHeader, provenanceFooter, dataSourceLine, section, capabilityDisclosure } from "./common.js";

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
  const filters = {
    source: ctx.alertSource ?? "",
    severity: ctx.alertSeverity ?? "",
    lifecycle: ctx.alertLifecycle ?? "",
    resource: ctx.alertResource ?? "",
    eventType: ctx.alertEventType ?? ""
  };
  const alerts = source.filter((alert) => {
    if (filters.source && (alert.severitySource ?? SEVERITY_SOURCES.SYNTHETIC) !== filters.source) return false;
    if (filters.severity && alert.severity !== filters.severity) return false;
    if (filters.lifecycle && alert.lifecycle !== filters.lifecycle) return false;
    if (filters.resource && (alert.resourceId ?? "") !== filters.resource) return false;
    if (filters.eventType && (alert.eventType ?? "") !== filters.eventType) return false;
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
  body.appendChild(dataSourceLine(ctx.snapshot?.source ?? ctx.profileId ?? "MOCK", ctx.profileId ?? "MOCK"));
  const liveAlerts = ctx.profileId === "SIMULATION" || ctx.profileId === "HARDWARE_MONITORING";
  if (liveAlerts) {
    const auditEntries = ctx.backend?.audit?.entries ?? [];
    const backendAlerts = section("Backend alert boundary", "what this page can and cannot read");
    backendAlerts.appendChild(table(["Ask", "Answer in this profile"], [
      ["Authoritative audit sequence",
        `live — GET /api/v1/g01/audit returned ${auditEntries.length} ${auditEntries.length === 1 ? "entry" : "entries"}; read-only, newest first, never edited here`],
      ["Alert rows",
        "live — GET /api/v1/alerts returns G04's own rows in this scope, admitted from durable producer evidence; the panel below reads them"],
      ["Acknowledge an alert",
        "live — POST /api/v1/alerts/{alert_id}/acknowledge records G04's fenced transition; a stale version is refused rather than merged"],
      ["Resolve an alert",
        "refused without producer evidence — G04 resolves only on the producer's durable recovery record, so a click alone never closes an incident"],
      ["Notification delivery status",
        "intent only — GET /api/v1/notifications reads the outbox; no dispatcher is configured, so delivery is neither performed nor inferred"],
      ["Alert severity",
        "not reported — the audit sequence records allow/deny outcomes, not device fault severities, so none is invented"]
    ]));
    const controls = document.createElement("div");
    controls.className = "control-row";
    for (const [id, label, reason] of [
      ["alert-acknowledge", "Acknowledge selected alert",
        "This control is the statement of the boundary, not the way to act: the live control is in the Alert lifecycle (G04) panel below, which acknowledges a real alert id through POST /api/v1/alerts/{alert_id}/acknowledge."],
      ["alert-resolve", "Resolve selected alert",
        "A resolution requires the producer's durable recovery record; G04 refuses without one, so this page offers no optimistic resolution and the panel reports the refusal verbatim."],
      ["alert-notify", "Send notification",
        "No dispatcher is configured on this host; notification intents are readable but delivery is neither performed nor claimed."]
    ]) {
      const button = el("button", "button");
      button.type = "button";
      button.id = id;
      button.textContent = label;
      button.disabled = true;
      button.dataset.disabledReason = reason;
      button.title = reason;
      controls.appendChild(button);
      const why = el("p", "small muted alert-disabled-reason", `${label}: ${reason}`);
      why.dataset.for = id;
      controls.appendChild(why);
    }
    backendAlerts.appendChild(controls);
    body.appendChild(backendAlerts);
  } else {
    body.appendChild(callout("synthetic", "Synthetic severity", "Severity values in this fixture are invented for interface testing. They are not device-reported faults and must never be mixed with a real reported fault in the same list without a visible separator."));
  }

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
  for (const [value, label] of [["", "All sources"], ["synthetic", "synthetic severity"], ["reported", "reported severity"]]) {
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
  for (const value of ["", "fault", "warning", "info"]) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = value === "" ? "All severities" : value;
    severityFilter.appendChild(option);
  }
  severityFilter.value = filters.severity;
  severityFilter.addEventListener("change", (event) => ctx.onAlertFilter?.({ severity: event.target.value }));
  filterBar.appendChild(severityFilter);
  const lifecycleFilter = document.createElement("select");
  lifecycleFilter.setAttribute("aria-label", "Filter alerts by lifecycle state");
  for (const value of ["", ...ALERT_LIFECYCLE]) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = value === "" ? "All lifecycle states" : ALERT_LIFECYCLE_LABELS[value];
    lifecycleFilter.appendChild(option);
  }
  lifecycleFilter.value = filters.lifecycle;
  lifecycleFilter.addEventListener("change", (event) => ctx.onAlertFilter?.({ lifecycle: event.target.value }));
  filterBar.appendChild(lifecycleFilter);
  const resourceFilter = document.createElement("select");
  resourceFilter.setAttribute("aria-label", "Filter alerts by resource");
  const resourceOption = document.createElement("option");
  resourceOption.value = "";
  resourceOption.textContent = "All resources (not exposed by this fixture)";
  resourceFilter.appendChild(resourceOption);
  resourceFilter.value = filters.resource;
  resourceFilter.disabled = true;
  filterBar.appendChild(resourceFilter);
  const eventTypeFilter = document.createElement("select");
  eventTypeFilter.setAttribute("aria-label", "Filter alerts by event type");
  const eventTypeOption = document.createElement("option");
  eventTypeOption.value = "";
  eventTypeOption.textContent = "All event types (not exposed by this fixture)";
  eventTypeFilter.appendChild(eventTypeOption);
  eventTypeFilter.value = filters.eventType;
  eventTypeFilter.disabled = true;
  filterBar.appendChild(eventTypeFilter);
  const clear = el("button", "button button--quiet");
  clear.type = "button";
  clear.textContent = "Clear filters";
  clear.addEventListener("click", () => ctx.onAlertFilter?.({ source: "", severity: "", lifecycle: "", resource: "", eventType: "" }));
  filterBar.appendChild(clear);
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

  const dedupe = section("Duplicate handling", "lifecycle transitions are not duplicates");
  const summary = summariseAlertRecords(alerts);
  dedupe.appendChild(table(["Measure", "Value"], [
    ["records in this fixture", String(summary.records)],
    ["distinct alert ids", String(summary.distinctIds)],
    ["distinct lifecycle states", String(summary.distinctLifecycleStates)],
    ["lifecycle transitions", String(summary.lifecycleTransitions)],
    ["true duplicate records", String(summary.trueDuplicateRecords)],
    ["acknowledged records", String(summary.acknowledged)],
    ["resolved records", String(summary.resolved)],
    ["expired records", String(summary.expired)],
    ["unknown/offline records", String(summary.unknownOffline)],
    ["deduplication rule", "only repeated id+lifecycle records are duplicates; distinct lifecycle states remain separate events"]
  ]));
  body.appendChild(dedupe);

  const boundary = section("Delivery boundary", "what the shell does not do");
  boundary.appendChild(table(["Boundary", "Behaviour"], [
    ["notification delivery", "not attempted: intents and dispatch belong to the G04 boundary, which this application does not mount"],
    ["severity provenance", "each alert records whether its severity is synthetic or reported"],
    ["resolution", "only an explicit resolution record clears an alert; an acknowledgement does not, and neither can be written here"],
    ["unknown / offline", "shown as unknown_offline; never converted to zero or to resolved"]
  ]));
  body.appendChild(boundary);

  const identityNote = el("p", "small muted");
  identityNote.textContent = "Resource and event-type filters are labelled unavailable because this fixture does not expose those fields; no resource identifier is invented.";
  body.appendChild(identityNote);

  const timelineSection = section("Event timeline", "records from the selected scenario only");
  const scenarioTimeline = (ctx.snapshot?.alerts?.[variant] ?? alerts).map((alert) => ({
    id: `${alert.id}-${alert.lifecycle}`,
    at: alert.at,
    kind: alert.lifecycle,
    provenance: alert.severitySource ?? "synthetic",
    label: alert.detail ?? alert.title
  }));
  const ordered = orderTimeline(scenarioTimeline);
  timelineSection.appendChild(timelineList(ordered.entries, ordered));
  body.appendChild(timelineSection);

  const limitation = document.createElement("p");
  limitation.className = "small muted";
  limitation.textContent = ordered.limitation;
  body.appendChild(limitation);

  container.appendChild(body);
  container.appendChild(capabilityDisclosure("alerts"));

  container.appendChild(provenanceFooter(ctx.snapshot));
}
