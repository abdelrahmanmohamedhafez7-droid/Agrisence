/**
 * The notebook's only door to the farm: the same-origin BFF (CP01-D).
 *
 * There is no backend URL in this file, no token, and no `/api/v1/**` path. The browser
 * cannot address the backend at all; it names a page-level resource and the BFF decides
 * which upstream call (if any) that means.
 *
 * Every route here is typed, and the BFF must implement exactly these shapes. Anything the
 * BFF cannot serve is refused rather than passed through, so a new upstream route is never
 * reachable from a browser until it is added here on purpose.
 */

export type FarmScope = { farm: string; plot: string | null };

export type SessionView = {
  /** `role` is null when the account holds different roles in different places. `roleAt` answers for one place. */
  actor: { id: string; role: string | null };
  scope: { farm: string; plot: string | null; global: boolean };
  memberships: FarmScope[];
  expiresAtUtc: string;
};

export type PlotView = { id: string; label: string };
export type FarmView = { id: string; label: string; plots: PlotView[] };
export type ContextView = {
  farms: FarmView[];
  crops: string[];
  degraded: { reason: string } | null;
};

/**
 * These mirror what the backend actually serves (UX-CP02 P0-C). Anything absent there is
 * `null` here: a null the page can render as "not reported" is honest, an invented default
 * is not. The `version` on an alert is G04's `state_version`, the token an act fences with.
 */
/** `GET /account` — the account's own view, with what the authority says it may do. */
export type AccountScope = {
  farm: string | null;
  plot: string | null;
  role: string;
  permissions: string[];
};

export type AccountView = {
  actor: { id: string; roles: string[] };
  memberships: FarmScope[];
  scopes: AccountScope[];
  global: boolean;
};

export type PasswordChangeResult = {
  changed: boolean;
  sessionsRevoked: number | null;
};

/** A farm's own record. `label` is null when the farm has no record: it is never its id. */
export type FarmRecordView = {
  farm: string;
  label: string | null;
  timezone: string | null;
  described: boolean;
  revision: number | null;
  role: string | null;
  characteristics: Record<string, string | number | boolean>;
  plots: PlotRecordView[];
};

/** A plot as the grower declared it. Characteristics are assumptions, not measurements. */
export type PlotRecordView = {
  plot: string;
  label: string | null;
  environment: "open_field" | "greenhouse" | null;
  revision: number | null;
  characteristics: Record<string, string | number | boolean>;
};

export type CropOption = {
  id: string; label: string; enabled: boolean;
  /** Can the farm check it in the asked kind of place? `null` when its profile was not read. */
  supported?: boolean | null;
  /** The growth stages the farm holds greenhouse air ranges for. */
  stages?: string[];
  /** Does the farm have a leaf photo check for it? `null` when that was not read. */
  leafCheck?: boolean | null;
};

export type CropSessionView = {
  cropSessionId: string;
  farm: string | null;
  plot: string | null;
  crop: string | null;
  status: string | null;
  startedAt: number | null;
  endedAt: number | null;
  revision: number | null;
};

export type CaptureRequestView = {
  requestId: string;
  jobId: string | null;
  captureIdentity: string | null;
  consumerState: string | null;
  state: string | null;
  requestedAtUtc: string | null;
  scope: FarmScope;
};

/** `GET /captures/:id` — a capture's own receipt state, never a diagnosis. */
export type CaptureView = {
  captureId: string;
  receiptId: string | null;
  jobId: string | null;
  state: string | null;
  inferenceState: string | null;
  label: string | null;
  confidence: number | null;
  reason: string | null;
  attempt: number | null;
  evidenceTier: string | null;
  physicalCaptureClaimed: boolean | null;
  scope: FarmScope;
};

/** `POST /captures` — the durable upload receipt, flat the way G03 serves it. */
export type UploadReceiptView = {
  captureId: string;
  captureIdentity: string | null;
  receiptId: string | null;
  jobId: string | null;
  requestId: string | null;
  inferenceState: string | null;
  inferenceIdentity: string | null;
  bindingDigest: string | null;
  evidenceTier: string | null;
  physicalCaptureClaimed: boolean | null;
  idempotent: boolean | null;
  image: {
    bytesSha256: string | null;
    byteLength: number | null;
    width: number | null;
    height: number | null;
  };
  exclusion: unknown;
};

/**
 * `POST /captures/:id/inference` — `state` is the runtime's own outcome
 * (`UNAVAILABLE_OR_DEGRADED` when no model is installed). A 200 here means the request was
 * served, not that the model ran, so the page must read `state` and never the status code.
 */
export type InferenceView = {
  captureId: string | null;
  jobId: string | null;
  state: string | null;
  reason: string | null;
  executionClass: string | null;
  resultDigest: string | null;
  exclusion: unknown;
  note: string | null;
  label: string | null;
  confidence: number | null;
  inferenceState: string | null;
  attempt: number | null;
};

export type AlertView = {
  alertId: string;
  incidentId: string | null;
  state: "ACTIVE" | "ACKNOWLEDGED" | "RESOLVED" | "MUTED" | string | null;
  severity: string | null;
  factKind: string | null;
  sourceFamily: string | null;
  sourceRecordId: string | null;
  sourceState: string | null;
  scope: FarmScope;
  occurrences: number | null;
  /** G04 `state_version`, 0-based: the fence the next act must send back. */
  version: number | null;
  firstSeenUtc: string | null;
  lastSeenUtc: string | null;
  ackedUtc: string | null;
  ackedBy: string | null;
  resolvedUtc: string | null;
  resolvedBy: string | null;
  resolutionEvidenceId: string | null;
};

/** `POST /alerts/sync` — what one explicit sweep of the producers' own records admitted. */
export type AlertSyncView = {
  contract: string | null;
  scope: { farm: string | null; plot: string | null } | null;
  capturesConsidered: number | null;
  /** Alerts that did not exist before this check. */
  admittedCount: number;
  /** Records that already had their alert. */
  knownCount?: number;
  skippedCount: number;
  /** Problems recorded too long ago for the farm to raise an alert now. */
  oldCount?: number;
  /** Records the farm could not use. Above zero, "nothing new" is not the whole story. */
  unreadCount?: number;
  /** `disabled` on this host: an alert is a durable record, a notification is only an intent. */
  delivery: string | null;
  admitted: AlertView[];
};

export type AlertSummaryView = {
  contract: string | null;
  counts: Record<string, number>;
  scopeFilter: { farm: string | null; plot: string | null } | null;
  delivery: string | null;
};

/**
 * The farm's own answer to a journey. `decision` is the service's word, verbatim: the
 * notebook does not paraphrase a decision, and it does not upgrade "insufficient_evidence"
 * into an ask. `recommendations` and `skipped` are the parts of the answer a grower can act
 * on, and they were previously dropped.
 */
/**
 * UX-CP03-C: the climate branch of a monitoring journey.
 *
 * Every field is what the workflow service answered, projected without interpretation. The
 * indoor block is the plot's own air as the climate buffer measured it; the outdoor block is
 * provider weather, which describes the sky and never the inside of the plot.
 */
export type ClimateAnswer = {
  requested: boolean;
  status: string | null;
  receivedReadings: number | null;
  requiredReadings: number | null;
  predictionPerformed: boolean | null;
  reason: string | null;
  scope: { farm: string | null; plot: string | null } | null;
  prediction: {
    currentTairC: number | null;
    currentRhairPct: number | null;
    predictedTairC: number | null;
    predictedRhairPct: number | null;
    catboostTairC: number | null;
    /** How far ahead the prediction looks, from the farm's own configuration; null when it was not said. */
    horizonMinutes?: number | null;
    method: string | null;
    distributionShift: boolean | null;
    outOfTrainingRange: unknown[] | null;
  } | null;
  inputCompatibility: {
    classification: string | null;
    scientificCompatibility: string | null;
    physicalModelEligible: boolean | null;
    actuatorAuthorized: boolean | null;
    reason: string | null;
  } | null;
  rule3: { status: string | null; reasons: string[]; missing: string[] } | null;
  ventilation: {
    status: string | null;
    device: string | null;
    mode: string | null;
    executed: boolean | null;
    reason: string | null;
    decision: { status: string | null; reasons: string[] } | null;
    windows: string[];
  } | null;
  irrigationController: { mode: string | null; executed: boolean | null;
                           reason: string | null } | null;
  indoor: { airTairC: number | null; airRhairPct: number | null; source: string } | null;
  outdoor: {
    status: string | null;
    source: string | null;
    provider: string | null;
    usableForScoring: boolean | null;
    role: string | null;
    reason: string | null;
    temperatureC: number | null;
  };
  safety: unknown;
  awaiting: boolean;
};

/** UX-CP05-D: one rule the farm ran, in the farm's own words. */
export type JourneyRule = {
  rule: string;
  status: string;
  missing: string[];
  reasons: string[];
  reason: string | null;
  evaluated?: boolean | null;
  /** Readings the rule was given and could not use. */
  invalid?: string[];
};

/** One model or sensor lane the farm consulted, with its status and its own explanation. */
export type JourneyModel = {
  source: string;
  status: string;
  note: string | null;
  missing: string[];
};

export type JourneyMissing = {
  /** Inputs the farm names as required and optional, grouped by what needs them. */
  groups: { source: string; required: string[]; optional: string[] }[];
  /** Lanes that answered with a waiting status instead of a list. */
  blocked: { source: string; status: string; note: string | null }[];
};

/** A declared limit of the science, quoted rather than summarised. */
export type JourneyLimit = { source: string; text: string };

/** What Rule 4 decided for this journey, and what it did not do. */
export type JourneyIrrigationView = {
  evaluated: boolean | null;
  independentOfClimateModel: boolean | null;
  status: string | null;
  decision: string | null;
  reasons: string[];
  missing: string[];
  reason: string | null;
  pumpCommandSent: boolean | null;
  pumpOn: boolean | null;
  automaticActuation: boolean | null;
  requiresInterlocks: boolean | null;
  simulated: boolean | null;
  mode: string | null;
  simulationNote: string | null;
  simulationSource: string | null;
  doseMl: number | null;
  runS: number | null;
  waitS: number | null;
  moisturePct: number | null;
  thresholdStatus: string | null;
  thresholds: { start: number | null; target: number | null; stop: number | null } | null;
  profile: { id: string | null; source: string | null } | null;
  approval: { status: string | null; note: string | null } | null;
  stageValidation: string | null;
  waterSourceStatus: string | null;
};

/** What the ventilation controller said, window by window, and that it commanded nothing. */
export type JourneyVentilationView = {
  status: string | null;
  rule3Status: string | null;
  reason: string | null;
  mode: string | null;
  executed: boolean | null;
  simulated: boolean | null;
  physicalVentCommand: boolean | null;
  actuationEnabled: boolean | null;
  advisory: { state: string | null; reasons: string[] } | null;
  windows: string[];
  /** Where each window was last reported; null when the farm does not trust the report. */
  positions?: Record<string, string | null>;
};

export type JourneySafetyView = {
  actuatorExecutionPerformed: boolean | null;
  pumpCommandSent: boolean | null;
  automaticTreatment: boolean | null;
  hardwareConnected: boolean | null;
};

/** One comparison behind a crop's score, in the farm's units. */
export type CropCheck = {
  field: string; status: string | null; value: number | null; unit: string | null;
  low: number | null; high: number | null; direction: string | null; critical: boolean; reason: string | null;
};

export type CropRecommendation = {
  crop: string; name: string | null; rank: number | null; score: number | null; status: string | null; reasons: string[];
  checks?: CropCheck[]; coverage?: { evaluated: number; applicable: number } | null; profileStatus?: string | null;
};

export type NutritionView = {
  status: string; supplied: string[]; eligible: string[]; missing: string[];
  ineligible: { nutrient: string; reason: string }[]; note: string | null;
};
export type TextureView = {
  status: string; label: string | null; measured: string | null; applies: string | null;
  drainage: string | null; waterRetention: string | null;
};

export type JourneyAnswer = {
  decision: string;
  scenario: string;
  environment: string;
  provenance: string | null;
  recommendations: CropRecommendation[];
  /** How many crops were compared; more than are listed when the list was cut. */
  ranked?: number | null;
  /** Crops the farm compared but did not put in its own short list. */
  others?: { crop: string; name: string | null; score: number | null; status: string | null }[];
  excluded?: { crop: string; name: string | null; reason: string }[];
  nutrition?: NutritionView | null;
  texture?: TextureView | null;
  versions?: { workflow: string | null; planting: string | null };
  skipped: string[];
  refusals: { code: string; message: string }[];
  climate: ClimateAnswer | null;
  scope: { farm: string; plot: string } | null;
  rulePlan: string[];
  rules: JourneyRule[];
  models: JourneyModel[];
  missing: JourneyMissing;
  limits: JourneyLimit[];
  irrigation: JourneyIrrigationView | null;
  ventilation: JourneyVentilationView | null;
  safety: JourneySafetyView | null;
};

/** The six canonical journeys, mirroring `POST /api/v1/workflow/evaluate`. */
export type JourneyId =
  | "open_field:plant_selected_crop"
  | "open_field:recommend_crop"
  | "open_field:monitor_existing_crop"
  | "greenhouse:plant_selected_crop"
  | "greenhouse:recommend_crop"
  | "greenhouse:monitor_existing_crop";

export type JourneyPreset = {
  id: JourneyId;
  environment: "open_field" | "greenhouse";
  scenario: "recommend_crop" | "plant_selected_crop" | "monitor_existing_crop";
  requiresCrop: boolean;
  requiresSoil: boolean;
  labelKey: "journeys.j1.name" | "journeys.j2.name" | "journeys.j3.name"
    | "journeys.j4.name" | "journeys.j5.name" | "journeys.j6.name";
  descKey: "journeys.j1.desc" | "journeys.j2.desc" | "journeys.j3.desc"
    | "journeys.j4.desc" | "journeys.j5.desc" | "journeys.j6.desc";
};

export const JOURNEY_PRESETS: readonly JourneyPreset[] = [
  { id: "open_field:plant_selected_crop", environment: "open_field",
    scenario: "plant_selected_crop", requiresCrop: true, requiresSoil: true,
    labelKey: "journeys.j1.name", descKey: "journeys.j1.desc" },
  { id: "open_field:recommend_crop", environment: "open_field",
    scenario: "recommend_crop", requiresCrop: false, requiresSoil: true,
    labelKey: "journeys.j2.name", descKey: "journeys.j2.desc" },
  { id: "open_field:monitor_existing_crop", environment: "open_field",
    scenario: "monitor_existing_crop", requiresCrop: true, requiresSoil: false,
    labelKey: "journeys.j3.name", descKey: "journeys.j3.desc" },
  { id: "greenhouse:plant_selected_crop", environment: "greenhouse",
    scenario: "plant_selected_crop", requiresCrop: true, requiresSoil: true,
    labelKey: "journeys.j4.name", descKey: "journeys.j4.desc" },
  { id: "greenhouse:recommend_crop", environment: "greenhouse",
    scenario: "recommend_crop", requiresCrop: false, requiresSoil: true,
    labelKey: "journeys.j5.name", descKey: "journeys.j5.desc" },
  { id: "greenhouse:monitor_existing_crop", environment: "greenhouse",
    scenario: "monitor_existing_crop", requiresCrop: true, requiresSoil: false,
    labelKey: "journeys.j6.name", descKey: "journeys.j6.desc" },
] as const;

/** Structural assumptions a greenhouse answer depends on. Declared, not assumed silently. */
export type GreenhouseAssumptions = {
  ventilation_type: string;
  ventilation_capacity_m3_h: number;
  window_area_sqm: number;
  heat_load_kw: number;
  wind_shield_installed: boolean;
  roof_coverage_percent: number;
  roof_insulation_installed: boolean;
  ventilation_controls_present: boolean;
};

/** The names the farm accepts. Any other name is refused with a 422 before planting. */
export type IndoorObservations = {
  air_temperature?: number;
  air_humidity?: number;
  co2_ppm?: number;
};

/** Every ability below is optional: an undeclared ability is absent, never a default. */
export type DeclaredGreenhouse = Partial<GreenhouseAssumptions>;

export type JourneyDeclaration = {
  journey: JourneyId;
  crop: string | null;
  stage: string;
  soil: Record<string, number | null> | null;
  greenhouse: GreenhouseAssumptions | null;
  observations: IndoorObservations | null;
};

/**
 * UX-CP03-B: the dashboard's readings come from the accepted-reading ledger, through the BFF,
 * and nowhere else. A point is a measurement the ingestion path accepted; the interface never
 * fills a gap, smooths a curve or invents an endpoint.
 */
export type ObservationOrigin = "field_sensor" | "synthetic_demo" | "unspecified";
export type FreshnessState = "FRESH" | "LATE" | "STALE" | "MISSING" | "UNKNOWN";

export type ObservationPoint = {
  observationId: string;
  observedAtUtc: string;
  receivedAtUtc: string | null;
  sequence: number | null;
  origin: ObservationOrigin;
  values: Record<string, number>;
  units: Record<string, string>;
  /** Per value: `field_sensor` (the packet carried it) or `external_provider`. */
  provenance: Record<string, string>;
};

export type ObservationHistoryView = {
  contract: string | null;
  scope: FarmScope;
  window: { startUtc: string; endUtc: string; limit: number | null } | null;
  state: "RECORDED" | "EMPTY";
  count: number;
  cadence: { requiredReadings: number; intervalMinutes: number; toleranceSeconds: number } | null;
  freshness: {
    state: FreshnessState;
    ageSeconds: number | null;
    expectedIntervalSeconds: number | null;
    ageReadings: number | null;
  };
  irregular: boolean;
  largestGapSeconds: number | null;
  points: ObservationPoint[];
  /** Set by this client when the range held more rows than it reads: nothing after this was read. */
  readTo?: string;
  ledger: { count: number | null; firstObservedAtUtc: string | null; lastObservedAtUtc: string | null } | null;
};

/** `GET /irrigation/status` — the pump simulation's own accounting, as integers of millilitres. */
export type IrrigationStatusView = {
  scope: FarmScope;
  recorded: boolean;
  simulated: boolean | null;
  physicalPumpCommand: boolean | null;
  actuationEnabled: boolean | null;
  accounting: {
    today: string | null;
    deliveredTodayMl: number | null;
    reservedTodayMl: number | null;
    uncertainTodayMl: number | null;
    deliveredLifetimeMl: number | null;
    currentCycleStatus: string | null;
    currentCycleBudgetMl: number | null;
    currentCycleUsageMl: number | null;
    note: string | null;
  } | null;
  readAtUtc?: string | null;
  /** False when the list could not be read; the rows below then say nothing about the plot. */
  operationsRead?: boolean;
  /** Every operation the farm listed, not the number of rows in `history`. */
  operationCount: number | null;
  lastOperation: PumpOperationView | null;
  /** The plot's own simulated cycles, newest first (UX-CP05-C). */
  history: PumpOperationView[];
};

/** `GET /ventilation/status` — the domain's own state words, passed through verbatim. */
export type VentilationStatusView = {
  scope: FarmScope;
  /** The window this read was narrowed to, or null for the plot's group state. */
  window?: string | null;
  assessedAtUtc: string | null;
  /** The movement still open on this one window, or null. Absent on a read of the whole plot. */
  activeOperation?: VentOperationView | null;
  /** `null` when the farm holds no state for this window yet — it is not an empty state. */
  state: {
    state: string | null;
    reportedState: string | null;
    reportedQuality: string | null;
    positionTrusted: boolean | null;
    initializationConfirmed: boolean | null;
    initializationTimestamp: string | null;
    /** When the last movement's result was recorded; null when it never moved since it was set. */
    lastConfirmedAtUtc?: string | null;
    desiredState: string | null;
    stateVersion: number | null;
    awaitingReconciliation: boolean | null;
    manualOverride: unknown;
    activeVentilationReasons: unknown;
  } | null;
  fault: {
    feedbackStatus: string | null;
    feedbackFreshness: string | null;
    communicationStatus: string | null;
    suspectedActuatorJam: string | null;
    issues: unknown[];
  } | null;
};

/** `GET /captures` — the scope's durable capture records, newest first (UX-CP04-B). */
export type CaptureHistoryRow = {
  captureId: string;
  requestId: string | null;
  admittedAtUtc: string | null;
  receiptId: string | null;
  bytesSha256: string | null;
  byteLength: number | null;
  jobId: string | null;
  jobState: string | null;
  reason: string | null;
  /** the crop the capture was bound to, or null when it recorded none (a legacy record) */
  crop: string | null;
  cropBindingState: string;
  modelVersion: string | null;
  label: string | null;
  confidence: number | null;
  confidenceUnit: string | null;
};

export type CaptureHistoryView = {
  scope: FarmScope;
  count: number;
  captures: CaptureHistoryRow[];
  physicalCaptureClaimed: boolean;
};

/**
 * `POST /analysis/direct` — an answer about a frame the operator supplied.
 *
 * `durableCapture: false` is the point of the route: nothing was admitted, no request was
 * consumed, and no camera is claimed to have taken the picture. `confidence` is a model
 * score in `confidenceUnit`, never an accuracy and never a diagnosis.
 */
export type DirectAnalysisView = {
  kind: "direct";
  crop: string;
  label: string | null;
  rawLabel: string | null;
  confidence: number | null;
  confidenceUnit: string | null;
  status: string | null;
  modelVersion: string | null;
  releaseStatus: string | null;
  rule5: unknown;
  limitations: string[];
  imageValidation: unknown;
  physicalCaptureClaimed: boolean;
  diagnosisConfirmed: boolean;
  durableCapture: boolean;
};

/** `GET /captures/schedules` — the scope's own camera schedule and the requests it produced. */
export type CameraScheduleView = {
  scheduleId: string;
  farm: string | null;
  plot: string | null;
  intervalSeconds: number | null;
  nextDueUtc: string | null;
  enabled: boolean;
  mode: string | null;
  revision: number | null;
};

export type SchedulerWorkerView = {
  state: string | null;
  lastHeartbeatUtc: string | null;
  cycles: number | null;
  jobsCompleted: number | null;
  jobsFailed: number | null;
};

export type CaptureSchedulesView = {
  scope: FarmScope;
  schedules: CameraScheduleView[];
  requests: { requestId: string; jobId: string | null; state: string | null;
              consumerState: string | null; requestedAtUtc: string | null }[];
  workers: SchedulerWorkerView[];
  physicalCaptureClaimed: boolean;
  /** always false: a schedule asks for a frame, it never takes one */
  automaticPhysicalCapture: boolean;
};

/** UX-CP05-A: one member of a scope, as the authority lists them. */
export type TeamMemberView = {
  membershipId: string | null;
  userId: string | null;
  username: string | null;
  farm: string | null;
  plot: string | null;
  role: string | null;
  grantedAt: string | number | null;
  revokedAt: string | number | null;
};

export type TeamView = {
  scope: { farm: string; plot: string | null };
  count: number;
  memberships: TeamMemberView[];
};

/** What creating an account answered: the farm's own identity for it, and no password. */
export type AccountCreatedView = {
  userId: string | null;
  username: string;
  role: string;
  farm: string;
  plot: string | null;
  note: string;
};

/* ------------------------------------------------------------- UX-CP05-C: control */
export type SimulationProfileView = {
  profileId: string | null; media: string | null; method: string | null;
  unit: string | null; start: number | null; target: number | null; stop: number | null;
  status: string | null; verified: boolean; source: string | null;
};

export type CropProfileView = {
  crop: string; environment: "open_field" | "greenhouse";
  media: string[]; stages: string[];
  moisture: { unit: string | null; min: number | null; max: number | null;
              methods: string[]; note: string | null };
};

export type Rule4View = {
  evaluated: boolean | null; status: string | null; decision: string | null;
  reasons: string[]; missing: string[]; pumpCommandSent: boolean | null;
  simulated: boolean | null; stateSource: string | null;
  approval: { status: string | null; note: string | null };
  profile: { id: string | null; source: string | null };
  policy: Record<string, number | null>;
  projection: Record<string, number | null>;
  estimatedRunS?: number | null; waitRemainingS?: number | null;
  recommendation: { doseMl: number | null; endpoint: string | null; note: string | null };
  skipped: string[];
};

export type IrrigationAdviceView = {
  scope: { farm: string; plot: string }; crop: string; environment: string;
  cropSource: string; environmentSource: string; rule4: Rule4View;
};

export type PumpOperationView = {
  operationId: string | null; status: string | null; version: number | null;
  cycleNumber: number | null; doseMl: number | null; reservedMl: number | null;
  reservationMl: number | null; estimatedRunS: number | null; authorizedRunS: number | null;
  deliveredMl: number | null; uncertainMl: number | null; running: boolean | null;
  requestedMl?: number | null; flowMlPerMin?: number | null; startedAtUtc?: string | null;
  /** The farm's own stop event. Null when none is recorded; absent when it was not read. */
  stoppedAtUtc?: string | null;
  /** What the recorded amount rests on. Null when nothing is confirmed; absent when it was not read. */
  deliveryBasis?: string | null;
  /** The id the page gave to the request that opened it. Null when it was opened without one. */
  attempt?: string | null;
  /** True when this signed-in account opened it, false when another did, null when unrecorded. */
  mine?: boolean | null;
  createdAtUtc: string | number | null; updatedAtUtc: string | number | null;
  simulated: boolean; physicalPumpCommand: boolean;
};

export type PumpStepView = {
  status: string | null; operation: PumpOperationView | null; readAtUtc?: string | null;
  simulated: boolean; physicalPumpCommand: boolean; actuationEnabled: boolean;
};

export type VentDecisionView = {
  status: string | null; desiredState: string | null; hold: boolean | null;
  rule3: { status: string | null; missing: string[]; reasons: string[];
           factors: Record<string, string> | null;
           targets: { t: number[] | null; rh: number[] | null }; assessment: string | null };
  advisory: { to: string | null; reason: string | null; eligible: boolean | null } | null;
  temperatureDemand: boolean | null; humidityDemand: boolean | null;
  reasons: string[]; missing: string[]; activeReasons: string[]; blocked: string | null;
  controlEnabled: boolean | null;
  safety: { indoor: Record<string, unknown> | null; outdoor: Record<string, unknown> | null };
  fault: { feedbackStatus: string | null; feedbackFreshness: string | null;
           communicationStatus: string | null; suspectedActuatorJam: string | null;
           issues: string[] } | null;
};

export type VentEvaluateView = {
  scope: { farm: string; plot: string }; window: string; crop: string;
  assessedAtUtc: string | null; decision: VentDecisionView;
  simulated: boolean; physicalVentCommand: boolean; actuationEnabled: boolean;
};

export type VentOperationView = {
  operationId: string | null; status: string | null; version: number | null;
  window: string | null; desiredState: string | null; previousState: string | null;
  createdAtUtc: string | number | null; updatedAtUtc: string | number | null;
  events: { eventType: string | null; at: string | number | null }[];
};
