/**
 * Source-backed per-journey contract metadata.
 *
 * Two distinct layers are kept apart on purpose:
 *
 *  1. CANONICAL_REQUEST_SCHEMA / CANONICAL_JOURNEY_CONTRACTS describe the
 *     immutable backend request contract pinned at
 *     ad0ee98dfd76346f7e0e341b0558d8a023cf08d3 (api/unified_workflow.py).
 *     They are documentation of the canonical request surface; this shell
 *     never executes it.
 *  2. The per-journey entries below describe what the MOCK view may render and
 *     which fixture constraints apply. They never authorise an action: every
 *     entry keeps the fixture boundary that the journey definitions state
 *     (actuation: none).
 */

export const CANONICAL_REQUEST_SOURCE = Object.freeze({
  commit: "ad0ee98dfd76346f7e0e341b0558d8a023cf08d3",
  path: "api/unified_workflow.py",
  symbol: "WorkflowRequest",
  lines: "69-250",
  validators: Object.freeze([
    "validate_scope_fields (lines 123-158)",
    "validate_scenario (lines 160-249)"
  ]),
  execution: Object.freeze({
    symbol: "evaluate_workflow",
    lines: "1407-1416",
    resultBuilder: "_result (lines 960-1405)"
  }),
  graph: Object.freeze({
    path: "config/workflow_graph.json",
    schemaVersion: "1.0",
    note: "Per-journey node sequences; optional nodes run only with data."
  })
});

/**
 * Complete WorkflowRequest field inventory. `required` reflects the schema
 * validator, not the presence of data: a schema-optional field can still be
 * mandatory for a particular journey (for example `soil` for pre-planting).
 */
const REQUEST_FIELDS = Object.freeze([
  Object.freeze({ name: "environment", type: "Literal['open_field','greenhouse']", required: true, default: null,
    constraint: "Exactly one of the two environment literals.", journeys: "all six",
    note: "Selects the journey family; open_field forbids greenhouse observations and climate-cycle execution." }),
  Object.freeze({ name: "scenario", type: "Literal['recommend_crop','plant_selected_crop','monitor_existing_crop']", required: true, default: null,
    constraint: "Exactly one of the three scenario literals.", journeys: "all six",
    note: "recommend_crop forbids a crop; the other two require a non-blank crop." }),
  Object.freeze({ name: "crop", type: "str | None", required: false, default: null,
    constraint: "Required non-blank for plant_selected_crop and monitor_existing_crop; must be absent for recommend_crop; must resolve to an enabled profile that supports the environment.",
    journeys: "recommend (must be absent); plant/monitor (required)",
    note: "Rejected with 422 when the crop is unknown, disabled, or unsupported in the environment." }),
  Object.freeze({ name: "soil", type: "dict[str, Any] | None", required: false, default: null,
    constraint: "Required for pre-planting scenarios (plant_selected_crop, recommend_crop); optional for monitoring, where absence yields awaiting_7in1_soil_sensor_data rather than a fabricated reading.",
    journeys: "plant/recommend required; monitor optional", note: "Soil evidence eligibility is decided downstream; incompatible evidence is reported, not replaced." }),
  Object.freeze({ name: "soil_type", type: "str | None", required: false, default: null,
    constraint: "Optional descriptor forwarded to Rule 1/texture analysis.", journeys: "all six" }),
  Object.freeze({ name: "growing_medium", type: "str | None", required: false, default: null,
    constraint: "Optional descriptor forwarded to Rule 1/texture analysis.", journeys: "all six" }),
  Object.freeze({ name: "measurement_methods", type: "dict[str, str]", required: false, default: "{}",
    constraint: "Optional method map; default empty dict.", journeys: "all six" }),
  Object.freeze({ name: "weather", type: "dict[str, Any] | None", required: false, default: null,
    constraint: "Explicit injected weather payload; wins over provider resolution and carries its own provenance.", journeys: "all six",
    note: "Never treated as indoor/greenhouse observation." }),
  Object.freeze({ name: "greenhouse_observations", type: "dict[str, Any] | None", required: false, default: null,
    constraint: "Rejected in open_field; greenhouse only.", journeys: "greenhouse only" }),
  Object.freeze({ name: "stage", type: "str", required: false, default: "\"vegetative\"",
    constraint: "Free string; used by monitoring and disease paths.", journeys: "all six" }),
  Object.freeze({ name: "run_climate_cycle", type: "bool", required: false, default: false,
    constraint: "Rejected in open_field; rejected for pre-planting scenarios; greenhouse monitoring only.", journeys: "greenhouse:monitor_existing_crop only" }),
  Object.freeze({ name: "climate_context", type: "dict[str, Any] | None", required: false, default: null,
    constraint: "Optional climate buffer/context; cannot also carry climate_context.irrigation when an independent irrigation block is supplied.", journeys: "greenhouse:monitor_existing_crop" }),
  Object.freeze({ name: "disease_model_version", type: "str | None", required: false, default: null,
    constraint: "Monitoring only; blank rejected; never overrides the active registry unless explicitly requested.", journeys: "monitor_existing_crop only" }),
  Object.freeze({ name: "weather_source", type: "str | None", required: false, default: null,
    constraint: "Optional explicit provider selection; allowed values fixture|http; absent means no silent provider selection.", journeys: "all six" }),
  Object.freeze({ name: "weather_region", type: "str | None", required: false, default: null,
    constraint: "Optional region hint for live weather resolution.", journeys: "all six" }),
  Object.freeze({ name: "weather_latitude", type: "float | None", required: false, default: null,
    constraint: "Optional latitude for live weather resolution; never a fixed-city fallback.", journeys: "all six" }),
  Object.freeze({ name: "weather_longitude", type: "float | None", required: false, default: null,
    constraint: "Optional longitude for live weather resolution.", journeys: "all six" }),
  Object.freeze({ name: "farm", type: "str | None", required: false, default: null,
    constraint: "Optional non-blank scope identity; canonical scope for climate buffer, light history, irrigation state and response identity (not an auth boundary).", journeys: "all six" }),
  Object.freeze({ name: "plot", type: "str | None", required: false, default: null,
    constraint: "Optional non-blank scope identity paired with farm.", journeys: "all six" }),
  Object.freeze({ name: "month", type: "int | None", required: false, default: null,
    constraint: "Optional integer 1..12; booleans rejected.", journeys: "all six" }),
  Object.freeze({ name: "farm_region", type: "str | None", required: false, default: null,
    constraint: "Optional non-blank region label; caller-declared values are labelled unverified and never elevated to trusted geography.", journeys: "all six" }),
  Object.freeze({ name: "planting_date", type: "str | None", required: false, default: null,
    constraint: "Optional ISO-8601 YYYY-MM-DD date; validated with date.fromisoformat.", journeys: "all six" }),
  Object.freeze({ name: "planting_intent", type: "str | None", required: false, default: null,
    constraint: "Optional enum current_planting|future_planting|perennial_establishment|monitoring; perennial_establishment rejected for monitor_existing_crop.", journeys: "all six" }),
  Object.freeze({ name: "greenhouse_capability", type: "dict[str, Any] | None", required: false, default: null,
    constraint: "Rejected unless environment is greenhouse; advisory structural context, never an assumed capability or sensor substitute.", journeys: "greenhouse only" }),
  Object.freeze({ name: "irrigation", type: "dict[str, Any] | None", required: false, default: null,
    constraint: "Monitoring only. Exactly one of water_source or water_level; water_source.type in tank|network|alternative; simulation/simulation_confirmed must be literal booleans and simulation=true requires the double opt-in; open-field evaluation additionally requires that opt-in.",
    journeys: "monitor_existing_crop only",
    note: "Independent of Rule 3 and the climate cycle; evaluate-only, never actuates." })
]);

/** Canonical component / rule mapping used by the six journeys. */
export const CANONICAL_COMPONENT_MAP = Object.freeze({
  rule1: Object.freeze({ label: "R1 soil analysis", node: "rule1", note: "Evidence-gated; incompatible evidence is reported, not imputed." }),
  rule2: Object.freeze({ label: "R2 crop suitability", node: "rule2", note: "Advisory ranking only; never a planting permit and never a final crop selection." }),
  rule3: Object.freeze({ label: "R3 greenhouse climate / ventilation", node: "rule3", note: "Requires six cadenced readings; no movement is authorized." }),
  rule4: Object.freeze({ label: "R4 irrigation", node: "rule4", note: "Independent of Rule 3; evaluate-only; pump_command_sent is always false." }),
  rule5: Object.freeze({ label: "R5 disease guidance", node: "rule5", note: "Requires a real leaf image and a registered model; no image means no inference." })
});

const JOURNEY_DEFINITIONS = Object.freeze([
  Object.freeze({
    id: "open_field:plant_selected_crop",
    environment: "open_field",
    scenario: "plant_selected_crop",
    sequence: Object.freeze(["rule1", "weather_context", "rule2"]),
    required: Object.freeze(["environment", "scenario", "crop", "soil"]),
    conditional: Object.freeze([
      "crop must resolve to an enabled profile supporting open_field",
      "weather is advisory only; an injected payload wins over provider resolution"
    ]),
    skipped: Object.freeze(["rule3_control", "rule4_irrigation", "disease_model", "rule5_disease"]),
    components: Object.freeze(["R1 soil analysis", "R2 advisory ranking", "weather_context"]),
    unavailable: Object.freeze(["ventilation control", "irrigation actuation", "disease inference"])
  }),
  Object.freeze({
    id: "open_field:recommend_crop",
    environment: "open_field",
    scenario: "recommend_crop",
    sequence: Object.freeze(["rule1", "weather_context", "rule2"]),
    required: Object.freeze(["environment", "scenario", "soil"]),
    conditional: Object.freeze([
      "crop must be absent (a selected crop is rejected for this scenario)",
      "no final crop recommendation is returned; the ranking is advisory"
    ]),
    skipped: Object.freeze(["rule3_control", "rule4_irrigation", "disease_model", "rule5_disease"]),
    components: Object.freeze(["R1 soil analysis", "R2 advisory ranking", "weather_context"]),
    unavailable: Object.freeze(["final crop selection", "ventilation control", "disease inference"])
  }),
  Object.freeze({
    id: "open_field:monitor_existing_crop",
    environment: "open_field",
    scenario: "monitor_existing_crop",
    sequence: Object.freeze(["rule1", "weather_context", "rule4", "disease_model", "rule5"]),
    required: Object.freeze(["environment", "scenario", "crop"]),
    conditional: Object.freeze([
      "soil is optional; absence is reported as awaiting_7in1_soil_sensor_data",
      "irrigation block is optional and monitoring-only; open-field evaluation requires the software-only simulation double opt-in",
      "disease inference requires a real leaf image and a registered model"
    ]),
    skipped: Object.freeze(["rule3_control"]),
    components: Object.freeze(["R1 soil analysis", "weather_context", "R4 irrigation (optional)", "R5 disease guidance (optional)"]),
    unavailable: Object.freeze(["ventilation control", "physical actuation"])
  }),
  Object.freeze({
    id: "greenhouse:plant_selected_crop",
    environment: "greenhouse",
    scenario: "plant_selected_crop",
    sequence: Object.freeze(["rule1", "greenhouse_observations", "rule2"]),
    required: Object.freeze(["environment", "scenario", "crop", "soil"]),
    conditional: Object.freeze([
      "crop must resolve to an enabled profile supporting greenhouse",
      "greenhouse_observations is optional; greenhouse_capability is optional and advisory"
    ]),
    skipped: Object.freeze(["rule3_control", "rule4_irrigation", "disease_model", "rule5_disease"]),
    components: Object.freeze(["R1 soil analysis", "greenhouse observations", "R2 advisory ranking"]),
    unavailable: Object.freeze(["climate-cycle execution", "irrigation actuation", "disease inference"])
  }),
  Object.freeze({
    id: "greenhouse:recommend_crop",
    environment: "greenhouse",
    scenario: "recommend_crop",
    sequence: Object.freeze(["rule1", "greenhouse_observations", "rule2"]),
    required: Object.freeze(["environment", "scenario", "soil"]),
    conditional: Object.freeze([
      "crop must be absent",
      "ranking is advisory; no fallback model substitution is implied"
    ]),
    skipped: Object.freeze(["rule3_control", "rule4_irrigation", "disease_model", "rule5_disease"]),
    components: Object.freeze(["R1 soil analysis", "greenhouse observations", "R2 advisory ranking"]),
    unavailable: Object.freeze(["final crop selection", "fallback model substitution"])
  }),
  Object.freeze({
    id: "greenhouse:monitor_existing_crop",
    environment: "greenhouse",
    scenario: "monitor_existing_crop",
    sequence: Object.freeze(["rule1", "climate_model", "rule3", "rule4", "disease_model", "rule5"]),
    required: Object.freeze(["environment", "scenario", "crop"]),
    conditional: Object.freeze([
      "soil is optional; absence is reported as awaiting_7in1_soil_sensor_data",
      "run_climate_cycle is optional and defaults to false; when true the cycle requires six cadenced readings",
      "irrigation block is optional and independent of Rule 3",
      "disease inference requires a real leaf image and a registered model"
    ]),
    skipped: Object.freeze([]),
    components: Object.freeze(["R1 soil analysis", "climate model", "R3 climate/ventilation", "R4 irrigation (optional)", "R5 disease guidance (optional)"]),
    unavailable: Object.freeze(["physical actuation", "diagnosis without a real image"])
  })
]);

export const CANONICAL_REQUEST_SCHEMA = Object.freeze({
  schemaVersion: "1.0",
  source: CANONICAL_REQUEST_SOURCE,
  fieldCount: REQUEST_FIELDS.length,
  fields: REQUEST_FIELDS,
  componentMap: CANONICAL_COMPONENT_MAP,
  journeys: JOURNEY_DEFINITIONS
});

/**
 * Machine-readable record shipped as CANONICAL_JOURNEY_CONTRACT.json. Kept as a
 * pure projection of the exported constants so the JSON and the module cannot
 * drift; tests/canonicalContract.test.mjs asserts byte equality.
 */
export function buildCanonicalContractRecord() {
  return {
    schema: "agrisense.canonical-journey-contract/v1",
    checkpoint: "P3_04_R2_FINAL_MOCK_QUALIFICATION",
    note: "Documentation of the immutable canonical request surface. The MOCK shell never executes this contract; no backend endpoint, model inference or actuation is authorised.",
    requestSchema: {
      schemaVersion: CANONICAL_REQUEST_SCHEMA.schemaVersion,
      source: CANONICAL_REQUEST_SOURCE,
      fieldCount: CANONICAL_REQUEST_SCHEMA.fieldCount,
      fields: CANONICAL_REQUEST_SCHEMA.fields.map((field) => ({ ...field })),
      componentMap: Object.fromEntries(Object.entries(CANONICAL_COMPONENT_MAP).map(([key, value]) => [key, { ...value }]))
    },
    provenance: Object.freeze({
      schemaRequired: "required reflects the WorkflowRequest schema validator; a false value does not mean optional for every journey.",
      conditionalDomainRequirements: "journey.requiredInputs and conditionalRequirements describe domain preconditions; they never change schema-required.",
      validationVsEligibility: "Request validation (422 rejection) is distinct from downstream evidence eligibility; an accepted request can still yield awaiting_* outcomes or skipped components.",
      skippedExecution: "skippedComponents names components not executed; skipped is not failed and not evaluated.",
      nestedContractScope: Object.freeze({
        soil: Object.freeze({ status: "request-level", detail: "soil is required or optional per journey; nested keys are not enumerated and eligibility is decided downstream." }),
        weather: Object.freeze({ status: "payload-level", detail: "weather is an opaque injected payload; provider resolution and nested keys are not asserted." }),
        climate_context: Object.freeze({ status: "mutual-exclusion-validated", detail: "climate_context.irrigation cannot coexist with an independent irrigation block; nested climate keys are not enumerated." }),
        irrigation: Object.freeze({ status: "nested-validation-documented", detail: "water_source/water_level exclusivity and the simulation double opt-in are validated; no nested contract is inferred from fixtures." })
      }),
      fixtureProvenance: "Fixtures illustrate rendering only; they are not a backend contract and do not prove field acceptance.",
      mockEditability: "MOCK editability is limited to crop and note in the journey draft; it does not imply backend writeback, model execution or actuation."
    }),
    journeys: CANONICAL_REQUEST_SCHEMA.journeys.map((journey) => ({
      id: journey.id,
      environment: journey.environment,
      scenario: journey.scenario,
      sequence: [...journey.sequence],
      requiredInputs: [...journey.required],
      conditionalRequirements: [...journey.conditional],
      skippedComponents: [...journey.skipped],
      applicableComponents: [...journey.components],
      unavailableCapabilities: [...journey.unavailable],
      mockEditable: journey.id.endsWith("recommend_crop") ? ["note"] : ["crop", "note"]
    }))
  };
}

export const JOURNEY_CONTRACTS = Object.freeze({
  "open_field:plant_selected_crop": Object.freeze({
    requiredInputs: ["crop"],
    optionalInputs: ["local note"],
    unavailableInputs: ["seed command", "irrigation command", "actuator command"],
    backend: {
      canonicalInputs: "environment, scenario, crop, soil (see CANONICAL_REQUEST_SCHEMA)",
      allowlistedReads: ["/api/v1/profiles/crops"],
      source: "READ_ONLY_ADAPTER_ALLOWLIST.json v3; canonical request fields documented from api/unified_workflow.py at ad0ee98d, not from an allowlist"
    },
    canonicalSource: Object.freeze({
      commit: CANONICAL_REQUEST_SOURCE.commit,
      path: CANONICAL_REQUEST_SOURCE.path,
      symbol: "WorkflowRequest",
      lines: "69-250",
      journeys: "config/workflow_graph.json plans.open_field:plant_selected_crop"
    }),
    mockEditable: ["crop", "note"],
    restriction: "Preplant view: no seed, irrigation or actuator command is issued; the fixture renders a plan only.",
    components: Object.freeze(["model_presence", "actuation"]),
    canonicalRequirements: Object.freeze(["environment", "scenario", "crop", "soil"]),
    unavailableComponents: Object.freeze(["ventilation control", "irrigation actuation", "disease inference"])
  }),
  "open_field:recommend_crop": Object.freeze({
    requiredInputs: [],
    optionalInputs: ["local note"],
    unavailableInputs: ["ranking output", "inference result"],
    backend: {
      canonicalInputs: "environment, scenario, soil; crop must be absent",
      allowlistedReads: [],
      source: "READ_ONLY_ADAPTER_ALLOWLIST.json v3; ranking is explicitly unavailable in this shell"
    },
    canonicalSource: Object.freeze({
      commit: CANONICAL_REQUEST_SOURCE.commit,
      path: CANONICAL_REQUEST_SOURCE.path,
      symbol: "WorkflowRequest",
      lines: "69-250",
      journeys: "config/workflow_graph.json plans.open_field:recommend_crop"
    }),
    mockEditable: ["note"],
    restriction: "Open-field recommendation view: the shell lists configured crops; it does not rank them or run a model.",
    components: Object.freeze(["ranking"]),
    canonicalRequirements: Object.freeze(["environment", "scenario", "soil"]),
    unavailableComponents: Object.freeze(["final crop selection", "ventilation control", "disease inference"])
  }),
  "open_field:monitor_existing_crop": Object.freeze({
    requiredInputs: ["crop"],
    optionalInputs: ["local note"],
    unavailableInputs: ["control command", "irrigation command"],
    backend: {
      canonicalInputs: "environment, scenario, crop; soil optional; irrigation block optional and monitoring-only",
      allowlistedReads: ["/api/v1/sensors/registry"],
      source: "READ_ONLY_ADAPTER_ALLOWLIST.json v3; canonical request fields documented from api/unified_workflow.py at ad0ee98d, not from an allowlist"
    },
    canonicalSource: Object.freeze({
      commit: CANONICAL_REQUEST_SOURCE.commit,
      path: CANONICAL_REQUEST_SOURCE.path,
      symbol: "WorkflowRequest",
      lines: "69-250",
      journeys: "config/workflow_graph.json plans.open_field:monitor_existing_crop"
    }),
    mockEditable: ["crop", "note"],
    restriction: "Open-field monitoring: no greenhouse ventilation applies and nothing is commanded.",
    components: Object.freeze(["monitoring", "irrigation_lifecycle"]),
    canonicalRequirements: Object.freeze(["environment", "scenario", "crop"]),
    unavailableComponents: Object.freeze(["ventilation control", "physical actuation"])
  }),
  "greenhouse:plant_selected_crop": Object.freeze({
    requiredInputs: ["crop"],
    optionalInputs: ["local note"],
    unavailableInputs: ["valve command", "window command", "inference"],
    backend: {
      canonicalInputs: "environment, scenario, crop, soil; greenhouse_capability optional",
      allowlistedReads: ["/api/v1/profiles/crops"],
      source: "READ_ONLY_ADAPTER_ALLOWLIST.json v3; canonical request fields documented from api/unified_workflow.py at ad0ee98d, not from an allowlist"
    },
    canonicalSource: Object.freeze({
      commit: CANONICAL_REQUEST_SOURCE.commit,
      path: CANONICAL_REQUEST_SOURCE.path,
      symbol: "WorkflowRequest",
      lines: "69-250",
      journeys: "config/workflow_graph.json plans.greenhouse:plant_selected_crop"
    }),
    mockEditable: ["crop", "note"],
    restriction: "Greenhouse planting: the irrigation and window records are fixtures; no command is issued.",
    components: Object.freeze(["model_presence", "actuation", "irrigation_lifecycle", "ventilation"]),
    canonicalRequirements: Object.freeze(["environment", "scenario", "crop", "soil"]),
    unavailableComponents: Object.freeze(["climate-cycle execution", "irrigation actuation", "disease inference"])
  }),
  "greenhouse:recommend_crop": Object.freeze({
    requiredInputs: [],
    optionalInputs: ["local note"],
    unavailableInputs: ["ranking output", "inference result", "fallback model substitution"],
    backend: {
      canonicalInputs: "environment, scenario, soil; crop must be absent",
      allowlistedReads: [],
      source: "READ_ONLY_ADAPTER_ALLOWLIST.json v3; unsupported-crop behavior is a fixture limitation, not a backend promise"
    },
    canonicalSource: Object.freeze({
      commit: CANONICAL_REQUEST_SOURCE.commit,
      path: CANONICAL_REQUEST_SOURCE.path,
      symbol: "WorkflowRequest",
      lines: "69-250",
      journeys: "config/workflow_graph.json plans.greenhouse:recommend_crop"
    }),
    mockEditable: ["note"],
    restriction: "Unsupported-crop case: the requested crop has no trained model; the shell reports the gap and does not substitute another model.",
    components: Object.freeze(["ranking", "model_presence"]),
    canonicalRequirements: Object.freeze(["environment", "scenario", "soil"]),
    unavailableComponents: Object.freeze(["final crop selection", "fallback model substitution"])
  }),
  "greenhouse:monitor_existing_crop": Object.freeze({
    requiredInputs: ["crop"],
    optionalInputs: ["local note"],
    unavailableInputs: ["capture execution", "diagnosis", "window command"],
    backend: {
      canonicalInputs: "environment, scenario, crop; soil optional; run_climate_cycle optional; irrigation block optional",
      allowlistedReads: ["/api/v1/sensors/registry"],
      source: "READ_ONLY_ADAPTER_ALLOWLIST.json v3; canonical request fields documented from api/unified_workflow.py at ad0ee98d, not from an allowlist"
    },
    canonicalSource: Object.freeze({
      commit: CANONICAL_REQUEST_SOURCE.commit,
      path: CANONICAL_REQUEST_SOURCE.path,
      symbol: "WorkflowRequest",
      lines: "69-250",
      journeys: "config/workflow_graph.json plans.greenhouse:monitor_existing_crop"
    }),
    mockEditable: ["crop", "note"],
    restriction: "Greenhouse monitoring: a heartbeat is not a capture; the capture blocker is preserved and no diagnosis is fabricated.",
    components: Object.freeze(["monitoring", "camera_capture"]),
    canonicalRequirements: Object.freeze(["environment", "scenario", "crop"]),
    unavailableComponents: Object.freeze(["physical actuation", "diagnosis without a real image"])
  })
});

export function contractFor(journeyId) {
  const id = typeof journeyId === "string" ? journeyId : "";
  return Object.prototype.hasOwnProperty.call(JOURNEY_CONTRACTS, id) ? JOURNEY_CONTRACTS[id] : null;
}
