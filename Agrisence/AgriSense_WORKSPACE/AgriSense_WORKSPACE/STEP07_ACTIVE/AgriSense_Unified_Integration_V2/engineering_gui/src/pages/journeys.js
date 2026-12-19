/** Six-Journey Scenario Builder: selection changes what is displayed, never what is sent. */
import { badge, callout, table, timelineList, el, kvList } from "../components/status.js";
import { JOURNEY_IDS, getJourney } from "../domain/journeys.js";
import { contractFor } from "../domain/journeyContract.js";
import { resolveFixtureMatch } from "../viewState.js";
import { orderTimeline } from "../state/timeline.js";
import { pageHeader, provenanceFooter, dataSourceLine, section, capabilityDisclosure } from "./common.js";

export function renderJourneys(container, ctx) {
  const live = (ctx.profileId ?? "MOCK") === "SIMULATION";
  container.appendChild(pageHeader(ctx.t("page.journeys.title"),
    live
      ? "Select one of the six canonical journeys. In SIMULATION each journey can be executed through POST /api/v1/workflow/evaluate; the decision, provenance and any refusal are the service's."
      : "Select one of the six canonical journeys to inspect its fixture scenario. Selection highlights and filters fixture records only; it never issues a request and never authorises an action.", {
      status: badge("synthetic", ctx.t("label.synthetic"))
    }));

  const body = document.createElement("div");
  body.className = "page__body";
  body.appendChild(dataSourceLine(ctx.snapshot?.source ?? ctx.profileId ?? "MOCK", ctx.profileId ?? "MOCK"));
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
  const scenarioRecord = ctx.scenario ?? null;
  const draftCropEarly = (ctx.journeyDraft ?? {}).cropId ?? "";
  const match = resolveFixtureMatch(scenarioRecord, draftCropEarly);

  const draft = ctx.journeyDraft ?? { cropId: "", note: "" };
  const cropOptions = Array.from(new Set(ctx.journeyCrops ?? []));
  const editor = section("Scenario inputs", "edited inputs are local to this view");
  const cropSelect = document.createElement("select");
  cropSelect.setAttribute("aria-label", "Crop for this scenario view");
  cropSelect.value = draft.cropId ?? "";
  const noneOption = document.createElement("option");
  noneOption.value = "";
  noneOption.textContent = "— no crop selected —";
  cropSelect.appendChild(noneOption);
  for (const crop of cropOptions) {
    const option = document.createElement("option");
    option.value = crop;
    option.textContent = crop;
    cropSelect.appendChild(option);
  }
  cropSelect.addEventListener("change", (event) => ctx.onJourneyDraft?.({ cropId: event.target.value }));
  editor.appendChild(cropSelect);
  const noteInput = document.createElement("input");
  noteInput.type = "text";
  noteInput.placeholder = "Optional note for this view";
  noteInput.value = draft.note ?? "";
  noteInput.setAttribute("aria-label", "Optional note for this scenario view");
  noteInput.addEventListener("input", (event) => ctx.onJourneyDraft?.({ note: event.target.value }));
  editor.appendChild(noteInput);
  const draftSummary = document.createElement("p");
  draftSummary.className = "small muted";
  draftSummary.textContent = "These fields do not run a model and do not change the fixture records below unless the crop selection no longer matches them.";
  editor.appendChild(draftSummary);
  body.appendChild(editor);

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
    ["fixture match", match.status === "MATCHING_FIXTURE_OUTCOME" ? "matching fixture outcome" : match.status === "NO_CROP_CONSTRAINT" ? "no crop constraint" : match.status],
    ["actuation", "none"],
    ["request issued by selection", "none"]
  ]);
  detail.appendChild(facts);

  const contract = contractFor(selectedId);
  if (contract) {
    detail.appendChild(section("Journey contract", "what this view may require, and what it cannot execute"));
    detail.appendChild(table(["Contract item", "Value"], [
      ["fixture-required input", contract.requiredInputs.length ? contract.requiredInputs.join(", ") : "none"],
      ["optional input", contract.optionalInputs.join(", ")],
      ["editable in this view", (contract.mockEditable ?? ["crop", "note"]).join(", ")],
      ["canonical source pin", `${contract.canonicalSource?.commit ?? "unpinned"} · ${contract.canonicalSource?.path ?? "api/unified_workflow.py"} · ${contract.canonicalSource?.symbol ?? "WorkflowRequest"} (lines ${contract.canonicalSource?.lines ?? "69-250"})`],
      ["canonical required inputs", (contract.canonicalRequirements ?? []).join(", ") || "none"],
      ["backend contract (pinned source)", `${contract.backend?.source ?? "no pinned backend contract"} — canonical inputs: ${contract.backend?.canonicalInputs ?? "not pinned"}; allowlisted reads: ${(contract.backend?.allowlistedReads ?? []).join(", ") || "none"}`],
      ["unavailable in this shell", contract.unavailableInputs.join(", ")],
      ["not executable here", (contract.unavailableComponents ?? []).join(", ")],
      ["restriction", contract.restriction]
    ]));
    detail.appendChild(section("Component applicability", "executed, skipped and unavailable are distinct"));
    const rows = [];
    for (const key of contract.components) {
      if (key === "model_presence") {
        rows.push(["Model presence", scenarioRecord?.model ? `${scenarioRecord.model.id} · ${scenarioRecord.model.status}` : "no model fixture",
          scenarioRecord?.model?.status === "unsupported" ? "unavailable — no trained model" : "reported — never executed"]);
      } else if (key === "ranking") {
        rows.push(["Ranking / recommendation", "no ranking fixture", "skipped — no ranking or inference performed"]);
      } else if (key === "actuation") {
        rows.push(["Actuation", "actuation: none", "unavailable — no command authorised"]);
      } else if (key === "irrigation_lifecycle") {
        rows.push(["Irrigation lifecycle", scenarioRecord?.irrigation ? `${scenarioRecord.irrigation.operationId} · ${scenarioRecord.irrigation.state}` : "no fixture",
          scenarioRecord?.irrigation ? "rendered from fixture" : "unavailable — no fixture in this journey"]);
      } else if (key === "ventilation") {
        rows.push(["Ventilation windows", scenarioRecord?.windows?.length ? `${scenarioRecord.windows.length} window identities` : "no fixture",
          scenarioRecord?.windows?.length ? "rendered from fixture" : "unavailable — no fixture in this journey"]);
      } else if (key === "monitoring") {
        rows.push(["Monitoring readings", `${scenarioRecord?.readings?.length ?? 0} channel readings`, "rendered from fixture"]);
      } else if (key === "camera_capture") {
        rows.push(["Camera capture", scenarioRecord?.camera?.captureStatus ?? "no fixture",
          scenarioRecord?.camera ? "unavailable — capture path blocked" : "unavailable — no fixture in this journey"]);
      }
    }
    detail.appendChild(table(["Component", "Fixture basis", "Status"], rows));
  }

  const draftCrop = draft.cropId ?? "";

  if (match.status === "REQUIRED_INPUT_MISSING") {
    detail.appendChild(callout("warning", "Required input missing", "Select the crop this view is inspecting. No fixture result is asserted until a crop is chosen."));
  }
  if (match.status === "NO_CORRESPONDING_FIXTURE_RESULT") {
    detail.appendChild(callout("unavailable", "NO_CORRESPONDING_FIXTURE_RESULT",
      "The selected crop does not match the fixture scenario. The shell will not invent a recommendation or a computed result for an edited input; only the user's selection is shown."));
  }
  if (scenarioRecord && match.status !== "REQUIRED_INPUT_MISSING" && match.status !== "NO_CORRESPONDING_FIXTURE_RESULT") {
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

  if (draft.note) {
    const noteNode = document.createElement("p");
    noteNode.className = "small";
    noteNode.textContent = `Local note (not part of the fixture): ${draft.note}`;
    detail.appendChild(noteNode);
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
  // The service's own sequence for the selected journey: displayed, never re-derived.
  const planEntry = ctx.backend?.plan?.plans?.[selectedId] ?? null;
  const planSection = section("Engine sequence for this journey", "GET /api/v1/workflow/plan");
  if (planEntry) {
    planSection.appendChild(el("p", "small",
      `${selectedId}: ${(planEntry.sequence ?? []).join(" → ")}`));
    planSection.appendChild(el("p", "small muted",
      `${planEntry.execution_policy ?? ""}${planEntry.note ? ` · ${planEntry.note}` : ""}`));
  } else {
    planSection.appendChild(el("p", "small muted",
      ctx.profileId === "MOCK"
        ? "MOCK does not fetch the service plan; the sequence is shown only when a backend is connected."
        : "The service did not report a plan for this journey, so none is shown."));
  }
  body.appendChild(planSection);

  container.appendChild(capabilityDisclosure("journeys"));

  container.appendChild(provenanceFooter(ctx.snapshot));
}

export function defaultJourneyId() {
  return JOURNEY_IDS[0];
}
