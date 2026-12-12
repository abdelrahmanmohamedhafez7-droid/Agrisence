/** AI, Rules & Component Diagnostics: versions present, never a support verdict. */
import { badge, callout, table } from "../components/status.js";
import { READ_ONLY_ENDPOINT_COUNT } from "../api/readOnlyAdapter.js";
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
  components.appendChild(table(["Component", "Version", "Note"], snapshot.registry.components.map((c) => [c.id, c.version, c.note])));
  body.appendChild(components);

  const compat = section("Compatibility", "not asserted");
  const compatText = document.createElement("p");
  compatText.className = "small";
  compatText.textContent = "The backend exposes no explicit compatibility verdict. This page therefore reports which versions are present and stops there; a green “compatible” badge would be unsupported.";
  compat.appendChild(compatText);
  body.appendChild(compat);

  const readOnly = section("Read-only endpoint inventory", "proposed templates, not runtime-verified routes");
  const roText = document.createElement("p");
  roText.className = "small";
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
