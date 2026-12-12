/** Six-Journey Scenario Builder: selection changes what is displayed, never what is sent. */
import { badge, callout, table, timelineList, el } from "../components/status.js";
import { JOURNEY_IDS, getJourney } from "../domain/journeys.js";
import { orderTimeline } from "../state/timeline.js";
import { pageHeader, provenanceFooter, dataSourceLine } from "./common.js";

export function renderJourneys(container, ctx) {
  container.appendChild(pageHeader(ctx.t("page.journeys.title"),
    "Select one of the six canonical journeys to inspect its fixture scenario. Selection highlights and filters fixture records only; it never issues a request and never authorises an action.", {
      status: badge("synthetic", ctx.t("label.synthetic"))
    }));

  const body = document.createElement("div");
  body.className = "page__body";
  body.appendChild(dataSourceLine("MOCK", "MOCK"));
  body.appendChild(callout("warning", ctx.t("label.noActuation"), "Every journey states actuation = none. A scenario choice is a view selection, not a command."));

  const grid = document.createElement("div");
  grid.className = "journey-grid";
  for (const id of JOURNEY_IDS) {
    const journey = getJourney(id);
    const card = document.createElement("button");
    card.type = "button";
    card.className = "journey-card";
    card.dataset.journey = id;
    card.setAttribute("aria-pressed", String(ctx.selectedJourney === id));
    card.appendChild(el("span", "journey-card__id", id));
    card.appendChild(el("p", "journey-card__title", journey.label));
    card.appendChild(el("span", "chip", `actuation: ${journey.actuation}`));
    card.addEventListener("click", () => ctx.onSelectJourney?.(id));
    grid.appendChild(card);
  }
  body.appendChild(grid);

  const selectedId = ctx.selectedJourney ?? JOURNEY_IDS[0];
  const scenario = ctx.snapshot ? ctx.snapshot.journeys?.find((j) => j.id === selectedId) : null;
  const detail = document.createElement("section");
  detail.className = "card";
  const heading = document.createElement("h2");
  heading.className = "card__title";
  heading.textContent = `${selectedId} — fixture scenario`;
  detail.appendChild(heading);

  const facts = table(["Field", "Value"], [
    ["journey id", selectedId],
    ["environment", selectedId.split(":")[0]],
    ["intent", selectedId.split(":")[1]],
    ["fixture", scenario?.fixtureId ?? "—"],
    ["actuation", "none"],
    ["request issued by selection", "none"]
  ]);
  detail.appendChild(facts);

  const scenarioRecord = ctx.scenario ?? null;
  if (scenarioRecord) {
    const meta = table(["Field", "Value"], [
      ["crop", scenarioRecord.crop ? `${scenarioRecord.crop.id} (${scenarioRecord.crop.modelStatus})` : "—"],
      ["model", scenarioRecord.model ? `${scenarioRecord.model.id} · ${scenarioRecord.model.status}` : "—"],
      ["degraded", scenarioRecord.degraded ? "yes — see note" : "no"],
      ["readings", String(scenarioRecord.readings.length)]
    ]);
    detail.appendChild(meta);
    if (scenarioRecord.degraded) {
      detail.appendChild(callout("warning", "Unsupported model or crop", scenarioRecord.model?.note ?? "The requested crop has no trained model in this repository."));
    }
  }

  const timelineSection = document.createElement("div");
  timelineSection.appendChild(document.createElement("h3")).textContent = "Operation records for this scenario";
  const ordered = orderTimeline(scenarioRecord?.timeline ?? []);
  timelineSection.appendChild(timelineList(ordered.entries, ordered));
  detail.appendChild(timelineSection);
  body.appendChild(detail);

  const limitation = document.createElement("p");
  limitation.className = "small muted";
  limitation.textContent = ordered.limitation;
  body.appendChild(limitation);

  container.appendChild(body);
  container.appendChild(provenanceFooter(ctx.snapshot));
}

export function defaultJourneyId() {
  return JOURNEY_IDS[0];
}
