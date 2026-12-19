/** AI, Rules & Component Diagnostics: what the backend reports, and nothing it doesn't. */
import { badge, callout, table, el } from "../components/status.js";
import { READ_ONLY_ENDPOINT_COUNT, RESPONSE_CONTRACTS } from "../api/readOnlyAdapter.js";
import { provenanceFromIntegration } from "../domain/ruleProvenance.js";
import { pageHeader, provenanceFooter, dataSourceLine, section, capabilityDisclosure } from "./common.js";

const stateWord = (value) => (value === true ? "yes" : value === false ? "no" : "not reported");

export function renderDiagnostics(container, ctx) {
  const snapshot = ctx.snapshot;
  const live = ctx.profileId === "SIMULATION" || ctx.profileId === "HARDWARE_MONITORING";
  container.appendChild(pageHeader(ctx.t("page.diagnostics.title"),
    "Identity, version and approval state for the components that produce results. A version string is not a support verdict, and no rule is executed here.", {
      status: badge(live ? "healthy" : "unknown", live ? "live backend" : ctx.t("label.unknown"))
    }));

  const body = document.createElement("div");
  body.className = "page__body";
  body.appendChild(dataSourceLine(snapshot?.source ?? "MOCK", ctx.profileId ?? "MOCK"));

  if (!snapshot) {
    body.appendChild(callout("unavailable", ctx.t("state.unavailable"), "No source is loaded."));
    container.appendChild(body);
    return;
  }

  /* ---------------- R1–R5 provenance ---------------- */
  const provenance = provenanceFromIntegration(ctx.backend?.integration);
  const rules = section("R1–R5 provenance",
    live ? "read live from GET /api/v1/integration/status" : "no backend is connected in this profile");
  if (!provenance) {
    rules.appendChild(callout("unavailable", "No rule provenance is available",
      live
        ? "The backend has not reported a component registry, so this page cannot name an active rule identity. It will not quote one from documentation."
        : "MOCK uses fixtures; fixture rule identities are examples. Switch to SIMULATION to read the backend's own registry."));
  } else {
    rules.appendChild(el("p", "small",
      `Workflow ${provenance.workflowVersion ?? "—"} · canonical core ${provenance.canonicalCore ?? "—"} · disease source ${provenance.diseaseSource ?? "—"} · R1–R4 authority ${provenance.authority ?? "—"}`));
    rules.appendChild(table(["Engine", "Active identity", "Version", "Type", "Approval"], provenance.rows.map((row) => [
      `${row.id} — ${row.role}`,
      row.reported ? row.identity : "not reported",
      row.reported ? row.version : "—",
      row.reported ? row.type : "—",
      row.reported ? row.approval : "—"
    ])));
    rules.appendChild(table(["Consumed by", "Scope"], provenance.rows.map((row) => [row.id, row.consumedBy])));
    const guards = document.createElement("ul");
    guards.className = "stack small";
    for (const line of [
      `Specialist approval: ${stateWord(provenance.specialistApproved)} — no disease guidance on this build is specialist-approved.`,
      `Scientific diagnosis certified: ${stateWord(provenance.scientificDiagnosisCertified)}.`,
      `Live hardware actuation enabled: ${stateWord(provenance.liveHardwareActuation)}.`,
      provenance.rollbackAvailable.length
        ? `Rollback identities reported: ${provenance.rollbackAvailable.join(", ")}.`
        : "The backend reports no previous active identity to roll back to.",
      "The studio holds no rule table, threshold, conversion or ranking function, and it never presents its own calculation as a rule outcome."
    ]) {
      const item = document.createElement("li");
      item.textContent = line;
      guards.appendChild(item);
    }
    rules.appendChild(guards);
  }
  body.appendChild(rules);

  /* ---------------- registry ---------------- */
  const crops = section("Crop registry", "reported by the backend; presence is not a quality claim");
  crops.appendChild(table(["Crop", "Trained model", "Pipeline"],
    snapshot.registry.crops.map((c) => [c.id, c.trainedModel ? "present" : "absent", c.pipeline ?? "—"])));
  body.appendChild(crops);

  const components = section("Component versions", "reported as installed identities");
  components.appendChild(table(["Component", "Version", "Note"],
    snapshot.registry.components.map((c) => [c.id, c.version, c.note])));
  body.appendChild(components);

  /* ---------------- readiness ---------------- */
  const health = ctx.backend?.health ?? null;
  const registry = ctx.backend?.registry ?? null;
  const readiness = section("Capability readiness", "measured, not assumed");
  readiness.appendChild(table(["Feature", "Readiness", "Basis"], [
    ["Model inference", live ? "executable" : "unavailable",
      live ? "POST /api/v1/disease/predict, on an uploaded frame only, under the operator's session."
        : "Requires a connected backend; MOCK executes nothing."],
    ["Model loading", live ? (health?.models_loaded ? "loaded" : "not loaded") : "not attempted",
      live ? `GET /api/v1/health reports models_loaded=${JSON.stringify(health?.models_loaded ?? null)}.`
        : "MOCK reads fixtures and never instantiates a model."],
    ["Rule execution", live ? "backend-owned" : "not applicable",
      live ? "R1–R5 run inside the workflow service on every /workflow/evaluate call."
        : "No workflow service is contacted in MOCK."],
    ["Compatibility verdict", "not asserted",
      "The backend exposes no explicit compatibility verdict; this page will not invent one."],
    ["Input feature order", registry?.input_contract?.features?.length ? "reported" : "not reported",
      registry?.input_contract?.features?.length
        ? `${registry.input_contract.features.length} features, ${registry.input_contract.number_of_readings ?? "?"} readings per window.`
        : "The registry did not expose an ordered feature list."],
    ["Actuation", live ? (health?.actuation_enabled ? "enabled" : "disabled") : "not applicable",
      live ? `GET /api/v1/health reports actuation_enabled=${JSON.stringify(health?.actuation_enabled ?? null)}; no physical command is ever issued by this build.`
        : "MOCK has no device path at all."]
  ]));
  body.appendChild(readiness);

  /* ---------------- dependencies ---------------- */
  const dependency = section("Workflow dependencies", "what actually happens when a journey runs");
  dependency.appendChild(el("p", "small",
    live
      ? "A journey sends one POST /api/v1/workflow/evaluate and the service resolves its own dependencies. The studio orchestrates nothing, caches nothing and retries nothing."
      : "MOCK renders the fixture journey plan. No dependency is resolved, fetched or executed."));
  dependency.appendChild(table(["Dependency", "State"], [
    ["Plan graph", live ? "resolved by the workflow service" : "fixture (read-only view)"],
    ["Provider call", "never issued by the studio"],
    ["Model load", live ? "performed by the backend process, not by the browser" : "never issued"],
    ["Actuator command", "never issued by the studio"]
  ]));

  // The service's own plan: which engines each journey runs, in its words.
  const plan = ctx.backend?.plan?.plans ?? null;
  const planSection = section("Journey plans reported by the service", "GET /api/v1/workflow/plan");
  if (plan) {
    planSection.appendChild(table(["Journey", "Engine sequence", "Execution policy"],
      Object.entries(plan).map(([journeyId, entry]) => [
        journeyId,
        (entry.sequence ?? []).join(" → "),
        entry.execution_policy ?? entry.note ?? "—"
      ])));
    planSection.appendChild(el("p", "small muted",
      "This is the service's sequence, not an inference by the studio. No sequence is stored, reordered or short-circuited here."));
  } else {
    planSection.appendChild(callout("unavailable", "Plan not reported",
      live ? "GET /api/v1/workflow/plan returned nothing usable; the studio will not reconstruct a plan from memory." : "MOCK does not fetch the plan."));
  }
  body.appendChild(planSection);

  const deps = ctx.backend?.dependencies ?? null;
  const scheduler = ctx.backend?.scheduler ?? null;
  const depsSection = section("Dependency inventory and durable worker", "as the backend reports them");
  depsSection.appendChild(table(["Item", "Report"], [
    ["Crop profiles", deps?.crop_profiles ? `${deps.crop_profiles.length} reported (${deps.crop_profiles.filter((c) => c.enabled).length} enabled)` : "not reported"],
    ["Climate models", deps?.climate_models ? `${deps.climate_models.length} reported` : "not reported"],
    ["Protected model deletions", deps?.protected_model_deletions ? `${Object.keys(deps.protected_model_deletions).length} crops protected` : "not reported"],
    ["Durable scheduler", scheduler
      ? (scheduler.reachable ? "reachable — GET /api/v1/g02/scheduler/status returned 200" : `unavailable — HTTP ${scheduler.status ?? "?"} ${scheduler.code ?? ""}: ${scheduler.reason ?? "no reason reported"}`)
      : "not probed"]
  ]));
  body.appendChild(depsSection);
  body.appendChild(dependency);

  /* ---------------- abstention ---------------- */
  const abstention = section("Failure and abstention reasons", "recorded, not smoothed away");
  abstention.appendChild(table(["Reason", "Where it appears"], [
    ["Unsupported crop or model", "J5 greenhouse-recommend: the service answers with its own coverage or eligibility text; no fallback crop is substituted."],
    ["Missing reading", "A missing feature is shown as a gap. The studio never sends a zero in its place."],
    ["Stale reading", "A reading outside the freshness window keeps its value and is labelled stale."],
    ["Capture admission blocker", "No camera is commissioned: a heartbeat would not be treated as a capture, and there is no heartbeat to show."],
    ["Window fault", "Window A and B report separately; no combined success is asserted."],
    ["Irrigation acknowledgement", "An acknowledgement is recorded; delivery is never claimed as confirmed."],
    ["Refused request", "The service's status code and reason appear verbatim in the action log."]
  ]));
  body.appendChild(abstention);

  /* ---------------- configured vs loaded ---------------- */
  const loadState = section("Configured versus loaded", "a version string is not a loaded model");
  loadState.appendChild(el("p", "small",
    live
      ? "The registry lists installed identities. Whether a model is actually in memory is reported separately by GET /api/v1/health and is shown above; the two are never presented as the same fact."
      : "MOCK shows registry identities only. Nothing is loaded, instantiated or executed."));
  body.appendChild(loadState);

  const compat = section("Compatibility", "not asserted");
  compat.appendChild(el("p", "small",
    "No compatibility verdict is claimed. This page reports which versions are present and stops there; a green “compatible” badge would be unsupported by anything the backend returns."));
  body.appendChild(compat);

  /* ---------------- read-only inventory ---------------- */
  const readOnly = section("Read-only endpoint inventory", "proposed templates, not runtime-verified routes");
  readOnly.appendChild(el("p", "small",
    `The allowlist proposes ${READ_ONLY_ENDPOINT_COUNT} GET templates with ${Object.keys(RESPONSE_CONTRACTS).length} pinned response contracts. They are an inventory, not ${READ_ONLY_ENDPOINT_COUNT} verified routes; what the studio actually calls is listed in the capability card below.`));
  body.appendChild(readOnly);

  /* ---------------- deliberate absences ---------------- */
  const blocked = section("What is deliberately absent", "recorded gaps, not omissions to fix silently");
  blocked.appendChild(table(["Item", "Disposition"], [
    ["Physical actuation", "Never issued. No command reaches a device from this build."],
    ["Camera capture", "No camera is commissioned; only operator uploads reach inference."],
    ["Hardware monitoring profile", "Unavailable until genuine enrolled hardware reports live data."],
    ["Compatibility verdict", "Not available from the backend; not invented."],
    ["Device identity", "Not asserted. No enrolled device exists in this allocation."],
    ["G05 activation and rollback", "Not implemented in this lane; no shadow registry or plugin loader exists."]
  ]));
  body.appendChild(blocked);

  container.appendChild(body);
  container.appendChild(capabilityDisclosure("diagnostics"));

  container.appendChild(provenanceFooter(snapshot));
}
