/** AI, Rules & Component Diagnostics: versions present, never a support verdict. */
import { badge, callout, table, el } from "../components/status.js";
import { READ_ONLY_ENDPOINT_COUNT, RESPONSE_CONTRACTS } from "../api/readOnlyAdapter.js";
import { JOURNEY_IDS } from "../domain/journeys.js";
import { pageHeader, provenanceFooter, dataSourceLine, section } from "./common.js";

export function renderDiagnostics(container, ctx) {
  const snapshot = ctx.snapshot;
  container.appendChild(pageHeader(ctx.t("page.diagnostics.title"),
    "Version and registry reporting. A compatibility indicator may say which versions are present; it may not claim that a combination is supported.", {
      status: badge("unknown", ctx.t("label.unknown"))
    }));

  const body = document.createElement("div");
  body.className = "page__body";
  body.appendChild(dataSourceLine(snapshot?.source ?? "MOCK", snapshot?.source ?? "MOCK"));

  if (!snapshot) {
    body.appendChild(callout("unavailable", ctx.t("state.unavailable"), "The fixture bundle is not loaded."));
    container.appendChild(body);
    return;
  }

  const crops = section("Crop registry", "configured crops; presence is not a quality claim");
  crops.appendChild(table(["Crop", "Trained model", "Note"], snapshot.registry.crops.map((c) => [c.id, c.trainedModel ? "present" : "absent", "Fixture registry entry."])));
  body.appendChild(crops);

  const components = section("Components and rule versions", "reported as installed versions");
  components.appendChild(table(["Component", "Version", "Loaded in this shell", "Note"], snapshot.registry.components.map((c) => [c.id, c.version, "no — static fixture", c.note])));
  body.appendChild(components);

  const rules = section("Rule families R1–R5", "described by the registry; not executed here");
  rules.appendChild(table(["Family", "Description", "Execution in this shell"], snapshot.registry.ruleFamilies.map((rule) => [rule.id, rule.description, rule.execution === "not_performed" ? "not performed" : rule.execution])));
  rules.appendChild(el("p", "small muted", "This page reports which families exist. It contains no rule table, threshold or conversion, and it never presents a rule outcome as a backend result."));
  body.appendChild(rules);

  const availability = section("Rule-family availability by journey", "declared globally; no journey-specific claim is invented");
  const journeyHeaders = ["Family", ...JOURNEY_IDS.map((id) => id.replace(":", " · "))];
  const availabilityRows = snapshot.registry.ruleFamilies.map((rule) => [
    rule.id,
    ...JOURNEY_IDS.map(() => "declared; not executed")
  ]);
  availability.appendChild(table(journeyHeaders, availabilityRows));
  availability.appendChild(el("p", "small muted", "The pinned source exposes no per-journey rule manifest, so this matrix reports declaration only. It is not a claim that any family is active in any journey, and it never presents a rule outcome as a backend result."));
  body.appendChild(availability);

  const readiness = section("Feature readiness", "present, skipped or unavailable — never assumed");
  readiness.appendChild(table(["Feature", "Readiness", "Reason"], [
    ["Model inference", "unavailable", "No evaluation context is configured in this shell; nothing is executed."],
    ["Model loading", "unavailable", "The registry reports presence only; no adapter is instantiated."],
    ["Rule execution", "skipped", "R1–R5 are declared with execution marked not performed."],
    ["Compatibility verdict", "unavailable", "The backend exposes no explicit verdict; none is invented."],
    ["Input feature order", "unavailable", "No ordered feature list is exposed by the pinned source."],
    ["Workflow dependency preview", "unavailable", "The dependency endpoint is proposed but not executable (no pinned response contract)."],
    ["G05 activation and rollback", "unavailable", "Not implemented in this lane; no shadow registry or plugin loader exists."]
  ]));
  body.appendChild(readiness);

  const dependency = section("Workflow dependencies", "preview only; nothing is executed");
  dependency.appendChild(el("p", "small", "Journey plans are fixture graphs. Their dependency edges are rendered as operation records; no dependency is resolved, fetched or executed, and no provider is called."));
  dependency.appendChild(table(["Dependency", "State"], [
    ["Plan graph", "fixture (read-only view)"],
    ["Provider call", "never issued"],
    ["Model load", "never issued"],
    ["Actuator command", "never issued"]
  ]));
  body.appendChild(dependency);

  const abstention = section("Failure and abstention reasons", "recorded, not smoothed away");
  abstention.appendChild(table(["Reason", "Where it appears"], [
    ["Unsupported crop or model", "J5 greenhouse-recommend: requested crop has no trained model; no fallback applied."],
    ["Missing reading", "J3 flow_pulses absent; shown as a gap, never zero."],
    ["Stale reading", "J3/J6 freshness window exceeded; value retained and labelled stale."],
    ["Capture admission blocker", "J6: capture status unavailable; heartbeat is not treated as capture."],
    ["Window fault", "J4: window A and B report separate faults; no combined success is asserted."],
    ["Irrigation acknowledgement", "J4: acknowledgement recorded; delivery not confirmed."]
  ]));
  body.appendChild(abstention);

  const loadState = section("Configured versus loaded", "a version string is not a loaded model");
  const loadText = document.createElement("p");
  loadText.className = "small";
  loadText.textContent = "The registry below reports installed identities and versions. Nothing in this shell loads a model, instantiates a provider or executes a rule family, so no row can be read as evidence that a component is currently active.";
  loadState.appendChild(loadText);
  body.appendChild(loadState);

  const compat = section("Compatibility", "not asserted");
  const compatText = document.createElement("p");
  compatText.className = "small";
  compatText.textContent = "The backend exposes no explicit compatibility verdict. This page therefore reports which versions are present and stops there; a green “compatible” badge would be unsupported.";
  compat.appendChild(compatText);
  body.appendChild(compat);

  const readOnly = section("Read-only endpoint inventory", "proposed templates, not runtime-verified routes");
  const roText = document.createElement("p");
  roText.className = "small";
  roText.textContent = `Of the ${READ_ONLY_ENDPOINT_COUNT} proposed GET templates, ${Object.keys(RESPONSE_CONTRACTS).length} have a pinned response contract and are executable only when a private isolated backend is configured and verified; the remainder stay proposed and non-executable. None is exposed in this shell while the profile is disabled.`;
  roText.textContent = `The allowlist proposes ${READ_ONLY_ENDPOINT_COUNT} GET templates. They are not ${READ_ONLY_ENDPOINT_COUNT} runtime-verified routes, and the nineteen read-only-eligible feature records refer to a smaller set of distinct templates. None is exposed in this shell while the profile is disabled.`;
  readOnly.appendChild(roText);
  body.appendChild(readOnly);

  const blocked = section("What is deliberately absent", "recorded gaps, not omissions to fix silently");
  blocked.appendChild(table(["Item", "Disposition"], [
    ["Inference execution", "Not performed here; would require a separately authorized evaluation context."],
    ["Model loading", "Not performed; /api/v1/models/crops is excluded because it lazily constructs a router."],
    ["Compatibility verdict", "Not available from the backend; not invented."],
    ["Device identity", "Not asserted; fixture identifiers are synthetic."]
  ]));
  body.appendChild(blocked);

  container.appendChild(body);
  container.appendChild(provenanceFooter(snapshot));
}
