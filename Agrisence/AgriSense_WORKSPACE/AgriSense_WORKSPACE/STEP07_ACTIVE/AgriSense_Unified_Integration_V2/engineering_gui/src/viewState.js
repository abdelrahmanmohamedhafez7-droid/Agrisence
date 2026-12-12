/**
 * Single current-view snapshot contract.
 *
 * Pages render from this shape, fixture-match validation reads it, and the
 * exporter serialises it. Keeping one definition prevents a page from showing
 * a fixture outcome that the export (or the match check) would call unmatched.
 */
import { CHANNEL_DEFINITIONS, CHANNEL_IDS, QUALITY } from "./domain/channels.js";
import { CAMERA_STAGES, CAMERA_STAGE_LABELS } from "./domain/states.js";
import { freshnessOf } from "./fixtures/channels.js";
import { summariseAlertRecords } from "./fixtures/operations.js";

export const VIEW_STATE_SCHEMA = "agrisense.view-state/v1";

export const MATCH_STATUS = Object.freeze({
  MATCHED: "MATCHING_FIXTURE_OUTCOME",
  MISSING: "REQUIRED_INPUT_MISSING",
  MISMATCH: "NO_CORRESPONDING_FIXTURE_RESULT",
  UNCONSTRAINED: "NO_CROP_CONSTRAINT"
});

/** Decides whether the selected inputs still describe the fixture scenario. */
export function resolveFixtureMatch(scenario, cropId) {
  const fixtureCrop = scenario?.crop?.id ?? null;
  const selected = typeof cropId === "string" ? cropId : "";
  if (!fixtureCrop) {
    return { status: MATCH_STATUS.UNCONSTRAINED, reason: "fixture declares no crop constraint" };
  }
  if (!selected) {
    return { status: MATCH_STATUS.MISSING, reason: `fixture scenario requires a crop (${fixtureCrop})` };
  }
  if (selected !== fixtureCrop) {
    return { status: MATCH_STATUS.MISMATCH, reason: `selected crop ${selected} does not match fixture crop ${fixtureCrop}` };
  }
  return { status: MATCH_STATUS.MATCHED, reason: "selected crop matches the fixture scenario" };
}

/** Baseline fixture reference — always labelled as a reference, never a result. */
export function baselineFixtureReference(scenario) {
  if (!scenario) return null;
  return Object.freeze({
    id: scenario.id ?? null,
    journeyId: scenario.journeyId ?? null,
    actuation: scenario.actuation ?? "none",
    crop: scenario.crop?.id ?? null,
    model: scenario.model?.id ?? null,
    modelStatus: scenario.model?.status ?? null,
    readings: scenario.readings?.length ?? 0,
    windows: scenario.windows?.length ?? 0,
    irrigationState: scenario.irrigation?.state ?? null,
    cameraStatus: scenario.camera?.captureStatus ?? null,
    alertRecords: scenario.alerts?.length ?? 0
  });
}

/** Outcome that may only be reported when the match status is MATCHED. */
export function matchingFixtureOutcome(scenario, match) {
  if (!scenario || !match || match.status !== MATCH_STATUS.MATCHED) return null;
  return Object.freeze({
    available: true,
    evaluated: false,
    basis: "fixture baseline; local edits are not a scientific evaluation",
    id: scenario.id ?? null,
    readings: scenario.readings?.length ?? 0,
    windows: scenario.windows?.length ?? 0,
    irrigationState: scenario.irrigation?.state ?? null,
    cameraStatus: scenario.camera?.captureStatus ?? null
  });
}

function projectIrrigation(fixture) {
  if (!fixture) return null;
  return Object.freeze({
    operationId: fixture.operationId ?? null,
    resourceId: fixture.resourceId ?? null,
    commandId: fixture.commandId ?? null,
    state: fixture.state ?? null,
    water: fixture.water ? Object.freeze({
      reservedMl: fixture.water.reservedMl ?? null,
      deliveredMl: fixture.water.deliveredMl ?? null,
      uncertainMl: fixture.water.uncertainMl ?? null
    }) : null,
    history: Object.freeze((fixture.history ?? []).map((step) => Object.freeze({
      at: step.at ?? null,
      state: step.state ?? null,
      detail: step.detail ?? null
    }))),
    duplicateAcks: fixture.duplicateAcks ?? null,
    stopCorrelation: fixture.stopCorrelation ? Object.freeze({
      commandId: fixture.stopCorrelation.commandId ?? null,
      correlated: fixture.stopCorrelation.correlated === true,
      detail: fixture.stopCorrelation.detail ?? null
    }) : null,
    blockedReason: fixture.blockedReason ?? null
  });
}

/**
 * Projects every reading actually present in the selected scenario. A channel
 * that the scenario does not carry is omitted rather than filled with a value;
 * the fifteen-channel vocabulary is reported separately so absence stays
 * explicit.
 */
function projectSensor(readings, overrides) {
  const overridesByChannel = new Map(Object.entries(overrides ?? {}));
  const records = (readings ?? []).map((reading) => {
    const channel = reading.channel;
    const definition = CHANNEL_DEFINITIONS[channel] ?? null;
    const overrideApplied = overridesByChannel.has(channel);
    const baselineValue = reading.value ?? null;
    const effectiveValue = overrideApplied ? overridesByChannel.get(channel) : baselineValue;
    return Object.freeze({
      channel,
      label: definition?.label ?? channel,
      unit: reading.unit ?? definition?.unit ?? null,
      value: effectiveValue,
      baselineValue,
      overrideApplied,
      quality: reading.quality ?? null,
      status: overrideApplied && reading.quality === QUALITY.MISSING ? "locally_overridden_missing" : reading.quality ?? null,
      provenance: reading.provenance ?? null,
      synthetic: reading.synthetic === true,
      timestamp: reading.timestamp ?? null,
      freshness: reading.freshness ?? freshnessOf(reading),
      note: reading.note ?? null
    });
  });
  return Object.freeze({
    vocabularySize: CHANNEL_IDS.length,
    presentChannels: Object.freeze(records.map((record) => record.channel)),
    recordCount: records.length,
    localOverrides: Object.freeze(records.filter((record) => record.overrideApplied).map((record) => Object.freeze({
      channel: record.channel,
      baselineValue: record.baselineValue,
      effectiveValue: record.value
    }))),
    readings: Object.freeze(records)
  });
}

function projectWindow(windowRecord) {
  if (!windowRecord) return null;
  const position = windowRecord.position ?? {};
  return Object.freeze({
    id: windowRecord.id ?? null,
    state: windowRecord.state ?? null,
    outcome: windowRecord.outcome ?? null,
    operationId: windowRecord.operationId ?? null,
    desiredState: windowRecord.desiredState ?? null,
    positionKind: position.kind ?? "unconfirmed",
    positionValue: position.value ?? null,
    positionNote: position.note ?? null,
    history: Object.freeze((windowRecord.history ?? []).map((step) => Object.freeze({
      at: step.at ?? null,
      state: step.state ?? null,
      detail: step.detail ?? null
    })))
  });
}

function projectAlertBundle(records, variant, filters) {
  const summary = summariseAlertRecords(records);
  return Object.freeze({
    variant: variant ?? null,
    recordCount: records.length,
    distinctIncidentIds: summary.distinctIds,
    distinctLifecycleStates: summary.distinctLifecycleStates,
    lifecycleTransitions: summary.lifecycleTransitions,
    repeatedRecords: summary.trueDuplicateRecords,
    filters: Object.freeze({ ...filters }),
    records: Object.freeze(records.map((record) => Object.freeze({
      id: record.id ?? null,
      at: record.at ?? null,
      lifecycle: record.lifecycle ?? null,
      severity: record.severity ?? null,
      severitySource: record.severitySource ?? null,
      title: record.title ?? null,
      resourceId: record.resourceId ?? null,
      eventType: record.eventType ?? null,
      detail: record.detail ?? null
    })))
  });
}

function projectCamera(camera) {
  if (!camera) return null;
  const stageValues = {
    identity: camera.cameraId ?? null,
    heartbeat: camera.heartbeatAt ?? null,
    capture_request: camera.captureRequest ?? null,
    capture_status: camera.captureStatus ?? null,
    upload: camera.upload ?? null,
    image_received: camera.imageReceipt ?? null,
    inference: camera.inference ?? null,
    diagnosis: camera.diagnosis ?? null
  };
  return Object.freeze({
    cameraId: camera.cameraId ?? null,
    captureStatus: camera.captureStatus ?? null,
    captureBlocker: camera.captureBlocker ?? null,
    bufferKind: camera.buffer?.kind ?? null,
    bufferBytes: camera.buffer?.bytes ?? null,
    inferenceState: camera.inference?.state ?? null,
    diagnosisPresent: camera.diagnosis != null,
    stageHistory: Object.freeze(CAMERA_STAGES.map((stage) => Object.freeze({
      stage,
      label: CAMERA_STAGE_LABELS[stage] ?? stage,
      value: stageValues[stage] ?? null,
      available: stageValues[stage] !== null && stageValues[stage] !== undefined
    })))
  });
}

export function buildViewState(input = {}) {
  const scenario = input.scenario ?? null;
  const cropId = input.journeyDraft?.cropId ?? "";
  const match = resolveFixtureMatch(scenario, cropId);
  const overrides = input.overrides ?? {};
  const alerts = input.alerts ?? [];
  return Object.freeze({
    schema: VIEW_STATE_SCHEMA,
    identity: Object.freeze({
      source: input.snapshot?.source ?? "MOCK",
      bundleId: input.snapshot?.bundleId ?? null,
      asOf: input.snapshot?.asOf ?? null,
      provenance: input.snapshot?.provenance ?? "synthetic",
      networkCalls: input.snapshot?.networkCalls ?? 0
    }),
    journey: Object.freeze({
      journeyId: input.journeyId ?? scenario?.journeyId ?? null,
      selectedJourney: input.selectedJourney ?? null,
      cropId: cropId || null,
      note: input.journeyDraft?.note ?? null,
      editableInputs: ["crop", "note"]
    }),
    sensor: Object.freeze({
      scenario: input.sensorScenario ?? "nominal",
      overrides: Object.freeze(Object.entries(overrides).map(([channel, value]) => Object.freeze({
        channel,
        value: value === undefined ? null : value
      }))),
      ...projectSensor(input.readings ?? scenario?.readings ?? [], overrides)
    }),
    operational: Object.freeze({
      irrigationVariant: input.irrigationVariant ?? null,
      windowVariant: input.windowVariant ?? null,
      cameraVariant: input.cameraVariant ?? null,
      alertVariant: input.alertVariant ?? null,
      irrigation: projectIrrigation(input.snapshot?.irrigation?.[input.irrigationVariant]),
      windows: Object.freeze((input.snapshot?.windowPairs?.[input.windowVariant] ?? []).map(projectWindow)),
      camera: projectCamera(input.snapshot?.camera?.[input.cameraVariant]),
      alertBundle: projectAlertBundle(input.alerts ?? [], input.alertVariant ?? null, {
        source: input.alertSource ?? "",
        severity: input.alertSeverity ?? "",
        lifecycle: input.alertLifecycle ?? "",
        resource: input.alertResource ?? "",
        eventType: input.alertEventType ?? ""
      }),
      alertFilters: Object.freeze({
        source: input.alertSource ?? "",
        severity: input.alertSeverity ?? "",
        lifecycle: input.alertLifecycle ?? "",
        resource: input.alertResource ?? "",
        eventType: input.alertEventType ?? ""
      })
    }),
    fixture: Object.freeze({
      baseline: baselineFixtureReference(scenario),
      matchStatus: match.status,
      matchReason: match.reason,
      localEdits: Object.freeze(Object.keys(overrides).map((channel) => Object.freeze({ channel, value: overrides[channel] === undefined ? null : overrides[channel] }))),
      matchingOutcome: matchingFixtureOutcome(scenario, match)
    }),
    events: Object.freeze(alerts.map((alert) => Object.freeze({
      id: alert.id ?? null,
      at: alert.at ?? null,
      lifecycle: alert.lifecycle ?? null,
      severity: alert.severity ?? null,
      severitySource: alert.severitySource ?? null,
      title: alert.title ?? null,
      resourceId: alert.resourceId ?? null,
      eventType: alert.eventType ?? null
    }))),
    syntheticMarker: true
  });
}
