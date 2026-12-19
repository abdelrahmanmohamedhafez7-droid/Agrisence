/**
 * R1–R5 provenance, as the backend reports it.
 *
 * The studio owns no rule table, threshold, conversion or ranking function. What it can
 * do — and what this module does — is read the identity, version, component type and
 * approval state of each rule engine from `GET /api/v1/integration/status` and show them
 * beside the journeys that exercise them.
 *
 * If the backend does not report an engine, the row says so. Nothing is filled in from
 * memory, from a plan document, or from a plausible-looking version string.
 */
export const RULE_ENGINES = Object.freeze([
  Object.freeze({
    id: "R1",
    key: "rule1",
    role: "Soil validation and normalization: units, missingness and evidence quality.",
    consumedBy: "Every journey that supplies soil evidence (J1–J4)."
  }),
  Object.freeze({
    id: "R2",
    key: "rule2",
    role: "Crop eligibility and coverage-adjusted ranking of candidate crops.",
    consumedBy: "J1 (selected crop assessment) and J2/J5 (crop recommendation)."
  }),
  Object.freeze({
    id: "R3",
    key: "rule3",
    role: "Indoor climate factors and outdoor cooling/dehumidification opportunity.",
    consumedBy: "J4/J6 greenhouse branches, ahead of the ventilation controller."
  }),
  Object.freeze({
    id: "R4",
    key: "rule4",
    role: "Moisture and water safety with bounded dosing and verified accounting.",
    consumedBy: "J3 and J4/J6 irrigation branches, independent of disease or ventilation."
  }),
  Object.freeze({
    id: "R5",
    key: "rule5",
    role: "Disease guidance from the reviewed model output; specialist confirmation required.",
    consumedBy: "Where a disease prediction is available (J3 optional, J6 optional)."
  })
]);

const NOT_REPORTED = "not reported by the backend";

const textOr = (value, fallback = NOT_REPORTED) =>
  (value === null || value === undefined || value === "" ? fallback : String(value));

/**
 * Turns `/api/v1/integration/status` into one row per engine. Returns `null` when the
 * backend has not reported the registry at all, so a page can say "not reported" instead
 * of rendering five empty rows that look like a positive answer.
 */
export function provenanceFromIntegration(integration) {
  const registry = integration?.component_registry;
  if (!registry || typeof registry !== "object") return null;

  const core = registry.authoritative_core_rules ?? {};
  const active = core.active ?? {};
  const components = core.components ?? {};
  const disease = registry.disease_rule5_and_guidance ?? {};
  const rule5Active = disease.active ?? {};
  const rule5Versions = disease.versions ?? {};

  const rows = RULE_ENGINES.map((engine) => {
    if (engine.key === "rule5") {
      const identity = rule5Active.rule5 ?? rule5Active.rule5_guidance ?? null;
      const entry = identity ? rule5Versions.rule5?.[identity] ?? rule5Versions.rule5_guidance?.[identity] : null;
      return Object.freeze({
        ...engine,
        identity: textOr(identity),
        version: textOr(entry?.version),
        type: textOr(entry?.type),
        approval: textOr(entry?.release_status),
        reported: Boolean(identity)
      });
    }
    const identity = active[engine.key] ?? null;
    const entry = identity ? components[engine.key]?.[identity] : null;
    return Object.freeze({
      ...engine,
      identity: textOr(identity),
      version: textOr(entry?.version),
      type: textOr(entry?.type),
      approval: textOr(entry?.release_status,
        registry.specialist_approved === false ? "not specialist approved" : NOT_REPORTED),
      reported: Boolean(identity)
    });
  });

  return Object.freeze({
    rows: Object.freeze(rows),
    previousActive: Object.freeze(core.previous_active ?? {}),
    rollbackAvailable: Object.freeze(Object.keys(core.previous_active ?? {})
      .filter((key) => core.previous_active[key])),
    specialistApproved: registry.specialist_approved ?? null,
    liveHardwareActuation: registry.live_hardware_actuation_enabled ?? null,
    scientificDiagnosisCertified: integration?.scientific_diagnosis_certified ?? null,
    authority: integration?.rules_1_to_4_authority ?? null,
    workflowVersion: integration?.workflow_version ?? null,
    canonicalCore: integration?.canonical_core ?? null,
    diseaseSource: integration?.disease_source ?? null,
    note: "Identities, versions and approval states are read from GET /api/v1/integration/status. The studio executes no rule."
  });
}
