/** Irrigation: lifecycle, identities and three-way water accounting. */
import { badge, callout, metric, table, timelineList } from "../components/status.js";
import { IRRIGATION_STATES, IRRIGATION_LABELS, WATER_ACCOUNTING } from "../domain/states.js";
import { pageHeader, provenanceFooter, dataSourceLine, section, capabilityDisclosure } from "./common.js";

const STATE_BADGE = Object.freeze({
  desired: ["unknown", "Desired"],
  authorized: ["unknown", "Authorised"],
  acknowledged: ["warning", "Acknowledged"],
  running: ["warning", "Running"],
  confirmed: ["healthy", "Confirmed"],
  unknown: ["unknown", "Unknown"],
  expired: ["fault", "Expired"],
  blocked: ["fault", "Blocked"]
});

export function renderIrrigation(container, ctx) {
  const fixture = ctx.snapshot?.irrigation?.[ctx.irrigationVariant ?? "completed"] ?? ctx.snapshot?.irrigation?.completed;
  container.appendChild(pageHeader(ctx.t("page.irrigation.title"),
    "One operation, shown as separate states. A command acknowledgement is not delivery, and neither is a physical confirmation; reserved, delivered and uncertain water are never summed into one number.", {
      status: badge(fixture?.state === "confirmed" ? "healthy" : fixture?.state === "blocked" || fixture?.state === "expired" ? "fault" : "warning", fixture ? fixture.state : ctx.t("label.unknown"))
    }));

  const body = document.createElement("div");
  body.className = "page__body";
  body.appendChild(dataSourceLine(ctx.snapshot?.source ?? ctx.profileId ?? "MOCK", ctx.profileId ?? "MOCK"));
  body.appendChild(callout("synthetic", "Synthetic fixture", "This operation record is invented for interface testing. It is not a backend record and proves nothing about a real valve."));

  if (!fixture) {
    body.appendChild(callout("unavailable", ctx.t("state.unavailable"), "No irrigation fixture is loaded."));
    container.appendChild(body);
    return;
  }

  const variants = document.createElement("div");
  variants.className = "sensor-filters";
  for (const key of Object.keys(ctx.snapshot.irrigation)) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "button";
    button.textContent = `${key} — ${ctx.snapshot.irrigation[key].state}`;
    button.setAttribute("aria-pressed", String((ctx.irrigationVariant ?? "completed") === key));
    button.addEventListener("click", () => ctx.onIrrigationVariant?.(key));
    variants.appendChild(button);
  }
  body.appendChild(variants);

  const identities = section("Resource, operation and command identities", "kept distinct on purpose");
  identities.appendChild(table(["Identity", "Value"], [
    ["resource", fixture.resourceId],
    ["operation", fixture.operationId],
    ["command", fixture.commandId ?? "none issued"]
  ]));
  body.appendChild(identities);

  const water = section("Water accounting", "three separate quantities");
  const waterGrid = document.createElement("div");
  waterGrid.className = "metric-grid";
  waterGrid.appendChild(metric("Reserved", fixture.water.reservedMl === null ? "—" : String(fixture.water.reservedMl), "mL", "the volume the command asked for"));
  waterGrid.appendChild(metric("Delivered", fixture.water.deliveredMl === null ? "—" : String(fixture.water.deliveredMl), "mL", fixture.water.deliveredMl === null ? "no delivery confirmation exists" : "physically confirmed volume"));
  waterGrid.appendChild(metric("Uncertain", fixture.water.uncertainMl === null ? "—" : String(fixture.water.uncertainMl), "mL", fixture.water.uncertainMl === null ? "not recorded" : "volume that cannot be attributed either way"));
  water.appendChild(waterGrid);
  if (fixture.state === "acknowledged") {
    water.appendChild(callout("warning", "Acknowledgement is not delivery", "The controller accepted the command. No flow, valve-position or delivery evidence is present in this record."));
  }
  if (fixture.state === "unknown") {
    water.appendChild(callout("warning", "Unconfirmed delivery", "The confirmation window closed without a physical report. The full reserved volume is carried as uncertain, not as delivered."));
  }
  body.appendChild(water);

  if (typeof fixture.duplicateAcks === "number" && fixture.duplicateAcks > 1) {
    body.appendChild(callout("warning", "Duplicate acknowledgement",
      `${fixture.duplicateAcks} identical acknowledgements were received. They are counted once for delivery purposes; duplication is not evidence of extra water.`));
  }

  const correlation = section("Correlation", "how a stop or repeat relates to this operation");
  const correlationRows = [];
  if (fixture.stopCorrelation) {
    correlationRows.push(["stop command", fixture.stopCorrelation.commandId ?? "—"]);
    correlationRows.push(["correlated to this operation", fixture.stopCorrelation.correlated ? "yes" : "no"]);
    correlationRows.push(["effect on delivered volume", fixture.stopCorrelation.detail ?? "—"]);
  } else {
    correlationRows.push(["stop command", "none in this record"]);
  }
  if (typeof fixture.duplicateAcks === "number" && fixture.duplicateAcks > 1) {
    correlationRows.push(["duplicate acknowledgements", String(fixture.duplicateAcks)]);
  }
  correlation.appendChild(table(["Item", "Value"], correlationRows));
  body.appendChild(correlation);

  const lifecycle = section("Lifecycle", "states observed in this record");
  const list = document.createElement("ol");
  list.className = "lifecycle";
  const observed = new Set(fixture.history.map((entry) => entry.state));
  for (const state of IRRIGATION_STATES) {
    const step = document.createElement("li");
    step.className = "lifecycle__step";
    step.dataset.active = String(state === fixture.state);
    step.dataset.observed = String(observed.has(state));
    const heading = document.createElement("h3");
    heading.textContent = IRRIGATION_LABELS[state];
    step.appendChild(heading);
    const detail = document.createElement("p");
    detail.textContent = observed.has(state)
      ? "observed in this fixture"
      : "not observed in this fixture";
    step.appendChild(detail);
    list.appendChild(step);
  }
  lifecycle.appendChild(list);
  body.appendChild(lifecycle);

  const history = section("History", "client-visible operation records");
  history.appendChild(timelineList(fixture.history.map((entry, index) => ({
    id: `${fixture.operationId}-${index}`,
    at: entry.at,
    kind: entry.state,
    provenance: "fixture",
    label: entry.detail
  }))));
  body.appendChild(history);

  const guard = section("Control boundary", "why there are no buttons here");
  guard.appendChild(callout("unavailable", "No actuation controls", "This page renders a fixture record. Issuing, cancelling or modifying an irrigation command would require a trusted adapter and a separate authorization; neither exists in this shell."));
  body.appendChild(guard);

  container.appendChild(body);
  container.appendChild(capabilityDisclosure("irrigation"));

  container.appendChild(provenanceFooter(ctx.snapshot));
}

export const WATER_ACCOUNTING_KEYS = Object.freeze(Object.keys(WATER_ACCOUNTING));
