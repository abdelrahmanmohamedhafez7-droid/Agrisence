import type { ClimateAnswer, JourneyAnswer } from "../api/contract";
import type { MessageKey } from "../i18n/catalogue";
import { farmSays, fieldName } from "../i18n/farmWords";
import { useI18n } from "../i18n/I18nProvider";
import { statusLabel } from "../i18n/status";
import { exactly } from "../i18n/number";
import { exactMoisture } from "./AnswerParts";

/**
 * The full working of a farm answer: the part a reader opens when they want to know how, shared
 * by the crop guide and the printed report. The short answer is written elsewhere.
 */

/** The farm's rule names, as this notebook is allowed to name them. */
const RULE_LABEL: Record<string, MessageKey> = {
  rule1_soil_analysis: "journeys.rules.rule1",
  rule2_crop_suitability: "journeys.rules.rule2",
  rule3_ventilation: "journeys.rules.rule3",
  rule4_irrigation: "journeys.rules.rule4",
  rule1: "journeys.rules.rule1",
  rule2: "journeys.rules.rule2"
};

const MODEL_LABEL: Record<string, MessageKey> = {
  disease_model: "journeys.models.disease",
  soil_sensor: "journeys.models.soil",
  climate_model: "journeys.models.climate",
  nutrition: "journeys.models.nutrition",
  soil_texture: "journeys.models.texture",
  supplementary_observations: "journeys.models.observations"
};

const MISSING_SOURCE: Record<string, MessageKey> = {
  soil_reading: "journeys.missing.soil",
  rule4_irrigation: "journeys.missing.rule4",
  rule3_ventilation: "journeys.missing.rule3",
  disease_model: "journeys.models.disease",
  soil_sensor: "journeys.models.soil",
  climate_model: "journeys.models.climate"
};

const LIMIT_SOURCE: Record<string, MessageKey> = {
  recommendation: "journeys.limits.recommendation",
  recommendation_contract: "journeys.limits.recommendation",
  recommendation_basis: "journeys.limits.recommendation",
  observation_policy: "journeys.limits.observation",
  season_region: "journeys.limits.season",
  input_compatibility: "journeys.limits.inputs",
  weather: "journeys.limits.weather",
  ventilation: "journeys.limits.ventilation",
  supplementary_observations: "journeys.models.observations"
};

/**
 * The statuses the farm actually returns on these six journeys, in the grower's language.
 *
 * A status word is the farm's conclusion, not the notebook's. Unknown words are shown as the
 * farm's own quoted token rather than bent into a meaning this screen cannot vouch for.
 */
export const STATUS_LABEL: Record<string, MessageKey> = {
  ok: "journeys.status.ok",
  complete: "journeys.status.complete",
  partial: "journeys.status.partial",
  insufficient_data: "journeys.status.insufficientData",
  monitoring_partial_without_image: "journeys.status.partialWithoutImage",
  awaiting_leaf_image: "journeys.status.awaitingImage",
  awaiting_7in1_soil_sensor_data: "journeys.status.awaitingSoilSensor",
  awaiting_six_cadenced_readings: "journeys.status.awaitingReadings",
  climate_cycle_unavailable: "word.climateFailed",
  awaiting_climate_history: "journeys.status.awaitingClimateHistory",
  climate_cycle_not_requested: "journeys.status.climateNotRequested",
  not_requested: "journeys.status.notRequested",
  not_applicable: "journeys.status.notApplicable",
  missing: "journeys.status.missing",
  absent: "journeys.status.absent",
  received_not_used_for_monitoring_decisions: "journeys.status.receivedNotUsed",
  pending_full_environment_and_agronomic_validation: "journeys.status.pendingValidation",
  irrigate_recommended: "journeys.status.irrigateRecommended",
  withhold_irrigation: "journeys.status.withhold",
  not_evaluated: "journeys.status.notEvaluated",
  provisional_unverified_not_for_production: "journeys.status.provisional",
  weather_context_only_not_scored: "journeys.status.weatherContextOnly",
  provisional_simulation: "journeys.status.provisionalSimulation",
  profile_validated: "journeys.status.profileValidated",
  available: "journeys.status.available",
  hold: "journeys.status.hold",
  evaluated: "word.evaluated",
  completed: "word.completed",
  blocked: "word.blocked",
  partial_assessment: "word.partialCheck",
  suitable_per_available: "word.good",
  needs_adjustment: "word.adjust",
  critical_stress_advisory: "word.stress",
  weather_exposure_risk_advisory: "word.weather",
  target_reached: "word.target",
  recommendation_only: "word.simulationOnly",
  persistence_fallback: "word.persistence",
  legacy_scalar_unverified: "word.unverified",
  not_established: "word.notEstablished",
  request_payload: "word.fromYou",
  mineral_soil_capacitive_calibrated: "word.sample"
};

export function StatusWord({ status }: { status: string | null | undefined }) {
  const { t } = useI18n();
  if (!status) return <span>—</span>;
  const key = STATUS_LABEL[status];
  // A word this page does not know is quoted as the farm's, never bent into another meaning.
  return key ? <span>{t(key)}</span> : <q lang="en" dir="ltr">{status.replace(/_/g, " ")}</q>;
}

/** The farm's sentence in plain words, or quoted exactly when this page does not know it. */
export function Says({ text }: { text: string }) {
  const { t, locale } = useI18n();
  const said = farmSays(t, locale, text);
  return said.own ? <q lang="en" dir="ltr">{said.text}</q> : <>{said.text}</>;
}

/**
 * UX-CP05-D: the whole answer, not just its first line.
 *
 * What ran, what each rule concluded, what the models returned, what the farm is still missing,
 * what the irrigation and ventilation lanes said, and the limits the farm declares about its
 * own science. Every sentence in here is the farm's; the labels are the notebook's.
 */
export function JourneyReading({ answer }: { answer: JourneyAnswer }) {
  const { t, locale, formatNumber } = useI18n();
  const names = (ids: string[]) => ids.map((id) => fieldName(t, id)).join(" · ");
  const irrigation = answer.irrigation;
  const moisture = exactMoisture(answer);
  const positions = Object.entries(answer.ventilation?.positions ?? {}).filter(([, position]) => position);
  const versions = [answer.versions?.workflow, answer.versions?.planting].filter((entry): entry is string => Boolean(entry));
  const ventilation = answer.ventilation;
  // Defensive only: the BFF always sends these blocks. An answer from an older bridge, or a
  // refusal answered before the journey ran, has none of them — and then the screen says
  // nothing rather than inventing an empty result.
  const rules = answer.rules ?? [];
  const models = answer.models ?? [];
  const limits = answer.limits ?? [];
  // The farm repeats a sentence under several headings. It is said once here.
  const seen = new Set<string>();
  const shownLimits = limits.map((limit) => ({ limit, said: farmSays(t, locale, limit.text) }))
    .filter(({ said }) => !seen.has(said.text) && Boolean(seen.add(said.text)));
  const missing = answer.missing ?? { groups: [], blocked: [] };

  return (
    <div className="stack">
      {rules.length ? (
        <div>
          <p className="eyebrow">{t("journeys.rules.title")}</p>
          <ul className="list">
            {rules.map((rule) => (
              <li key={`${rule.rule}:${rule.status}`} className="row-item">
                <span className="row-main">
                  <span className="row-title">
                    {RULE_LABEL[rule.rule] ? t(RULE_LABEL[rule.rule]!) : t("journeys.rules.other")}
                  </span>
                  <span className="row-meta"><StatusWord status={rule.status} /></span>
                  {rule.reason ? <span className="row-meta"><Says text={rule.reason} /></span> : null}
                  {rule.reasons.map((reason) => (
                    <span key={reason} className="row-meta"><Says text={reason} /></span>
                  ))}
                  {rule.missing.length ? (
                    <span className="row-meta">
                      {t("journeys.rules.missing")}: {names(rule.missing)}
                    </span>
                  ) : null}
                  {rule.invalid?.length ? (
                    <span className="row-meta">{t("working.invalid")}: {names(rule.invalid)}</span>
                  ) : null}
                  {rule.evaluated === false ? (
                    <span className="row-meta">{t("journeys.rules.notEvaluated")}</span>
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {irrigation ? (
        <div>
          <p className="eyebrow">{t("journeys.irrigation.title")}</p>
          <dl className="facts">
            <div>
              <dt>{t("journeys.irrigation.decision")}</dt>
              <dd><StatusWord status={irrigation.decision ?? irrigation.status} /></dd>
            </div>
            {irrigation.doseMl !== null ? (
              <div>
                <dt>{t("journeys.irrigation.dose")}</dt>
                <dd>{formatNumber(irrigation.doseMl)} ml</dd>
              </div>
            ) : null}
            {irrigation.runS !== null ? (
              <div>
                <dt>{t("journeys.irrigation.runTime")}</dt>
                <dd>
                  {formatNumber(irrigation.runS, { maximumFractionDigits: 1 })}
                  <span className="metric-unit">s</span>
                </dd>
              </div>
            ) : null}
            {moisture !== null ? (
              <div>
                <dt>{t("journeys.irrigation.moisture")}</dt>
                <dd>{formatNumber(moisture, exactly(moisture))} %VWC</dd>
              </div>
            ) : null}
            {irrigation.thresholds ? (
              <div>
                <dt>{t("journeys.irrigation.thresholds")}</dt>
                <dd>
                  {irrigation.thresholds.start === null ? "—"
                    : formatNumber(irrigation.thresholds.start, exactly(irrigation.thresholds.start))}
                  {" / "}
                  {irrigation.thresholds.target === null ? "—"
                    : formatNumber(irrigation.thresholds.target, exactly(irrigation.thresholds.target))}
                  {" / "}
                  {irrigation.thresholds.stop === null ? "—"
                    : formatNumber(irrigation.thresholds.stop, exactly(irrigation.thresholds.stop))}
                </dd>
              </div>
            ) : null}
            {irrigation.profile ? (
              <div>
                <dt>{t("journeys.irrigation.profile")}</dt>
                <dd><StatusWord status={irrigation.profile.id} /></dd>
              </div>
            ) : null}
            {irrigation.thresholdStatus ? (
              <div>
                <dt>{t("journeys.irrigation.basis")}</dt>
                <dd><StatusWord status={irrigation.thresholdStatus} /></dd>
              </div>
            ) : null}
            {irrigation.approval?.status ? (
              <div>
                <dt>{t("journeys.irrigation.approval")}</dt>
                <dd><StatusWord status={irrigation.approval.status} /></dd>
              </div>
            ) : null}
          </dl>
          {irrigation.reasons.map((reason) => <p key={reason} className="hint"><Says text={reason} /></p>)}
          {irrigation.reason ? <p className="hint"><Says text={irrigation.reason} /></p> : null}
          {irrigation.simulationNote ? (
            <p className="hint">
              {t("journeys.irrigation.simulation")}: <Says text={irrigation.simulationNote} />
            </p>
          ) : null}
          {irrigation.requiresInterlocks ? (
            <p className="hint">{t("journeys.irrigation.interlocks")}</p>
          ) : null}
          {irrigation.missing.length ? (
            <p className="hint">
              {t("journeys.rules.missing")}: {names(irrigation.missing)}
            </p>
          ) : null}
          <p className="hint">{t("journeys.irrigation.noCommand")}</p>
        </div>
      ) : null}

      {ventilation ? (
        <div>
          <p className="eyebrow">{t("journeys.ventilation.title")}</p>
          <dl className="facts">
            <div>
              <dt>{t("journeys.ventilation.rule3")}</dt>
              <dd><StatusWord status={ventilation.rule3Status ?? ventilation.status} /></dd>
            </div>
            {ventilation.advisory?.state ? (
              <div>
                <dt>{t("journeys.ventilation.advisory")}</dt>
                <dd><StatusWord status={ventilation.advisory.state} /></dd>
              </div>
            ) : null}
            {positions.length ? positions.map(([id, position]) => (
              <div key={id}><dt>{t("working.window", { id: id.replace(/^.*[_-]/, "").toUpperCase() })}</dt><dd>{statusLabel(t, position)}</dd></div>
            )) : ventilation.windows.length ? (
              <div>
                <dt>{t("journeys.ventilation.windows")}</dt>
                <dd>{ventilation.windows.join(" · ")}</dd>
              </div>
            ) : null}
          </dl>
          {ventilation.advisory?.reasons.map((reason) => (
            <p key={reason} className="hint"><Says text={reason} /></p>
          ))}
          {ventilation.reason ? <p className="hint"><Says text={ventilation.reason} /></p> : null}
          <p className="hint">{t("journeys.ventilation.noActuation")}</p>
        </div>
      ) : null}

      {models.length ? (
        <div>
          <p className="eyebrow">{t("journeys.models.title")}</p>
          <ul className="list">
            {models.map((model) => (
              <li key={`${model.source}:${model.status}`} className="row-item">
                <span className="row-main">
                  <span className="row-title">
                    {MODEL_LABEL[model.source] ? t(MODEL_LABEL[model.source]!)
                      : t("journeys.models.other")}
                  </span>
                  <span className="row-meta"><StatusWord status={model.status} /></span>
                  {model.note ? <span className="row-meta"><Says text={model.note} /></span> : null}
                  {model.missing.length ? (
                    <span className="row-meta">
                      {t("journeys.rules.missing")}: {names(model.missing)}
                    </span>
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {missing.groups.length || missing.blocked.length ? (
        <div>
          <p className="eyebrow">{t("journeys.missing.title")}</p>
          <ul className="list">
            {missing.groups.map((group) => (
              <li key={`missing:${group.source}`} className="row-item">
                <span className="row-main">
                  <span className="row-title">
                    {MISSING_SOURCE[group.source] ? t(MISSING_SOURCE[group.source]!)
                      : t("journeys.missing.other")}
                  </span>
                  {group.required.length ? (
                    <span className="row-meta">
                      {t("journeys.missing.required")}: {names(group.required)}
                    </span>
                  ) : null}
                  {group.optional.length ? (
                    <span className="row-meta">
                      {t("journeys.missing.optional")}: {names(group.optional)}
                    </span>
                  ) : null}
                </span>
              </li>
            ))}
            {missing.blocked.map((entry) => (
              <li key={`blocked:${entry.source}`} className="row-item">
                <span className="row-main">
                  <span className="row-title">
                    {MISSING_SOURCE[entry.source] ? t(MISSING_SOURCE[entry.source]!)
                      : t("journeys.missing.other")}
                  </span>
                  <span className="row-meta"><StatusWord status={entry.status} /></span>
                  {entry.note ? <span className="row-meta"><Says text={entry.note} /></span> : null}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <p className="hint">{t("journeys.missing.none")}</p>
      )}

      {limits.length ? (
        <div>
          <p className="eyebrow">{t("journeys.limits.title")}</p>
          <ul className="list">
            {shownLimits.map(({ limit, said }) => (
              <li key={`limit:${limit.source}:${limit.text}`} className="row-item">
                <span className="row-main">
                  <span className="row-meta">
                    {LIMIT_SOURCE[limit.source] ? t(LIMIT_SOURCE[limit.source]!)
                      : t("journeys.limits.other")}
                  </span>
                  <span>{said.own ? <q lang="en" dir="ltr">{said.text}</q> : said.text}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {versions.length ? <p className="hint">{t("working.versions", { list: versions.join(" · ") })}</p> : null}

      <div>
        <p className="eyebrow">{t("journeys.safety.title")}</p>
        <p className="hint">{t("journeys.safety.none")}</p>
        {answer.safety
          && (answer.safety.actuatorExecutionPerformed === null
            || answer.safety.pumpCommandSent === null) ? (
          <p className="hint">{t("journeys.safety.unknown")}</p>
        ) : null}
      </div>
    </div>
  );
}

/** What the farm's climate branch did, when the grower asked for it. */
export function ClimateReading({ climate }: { climate: ClimateAnswer }) {
  const { t, formatNumber } = useI18n();
  const word = (token: string | null) => {
    if (!token) return "—";
    const key = STATUS_LABEL[token];
    return key ? t(key) : `“${token.replace(/_/g, " ")}”`;
  };
  return (
    <div className="climate-answer">
      {climate.awaiting ? (
        <p className="hint">
          {t("journeys.climate.awaiting", {
            received: formatNumber(climate.receivedReadings ?? 0),
            required: formatNumber(climate.requiredReadings ?? 0)
          })}
        </p>
      ) : null}
      {climate.reason ? (
        <p className="hint"><Says text={climate.reason} /></p>
      ) : null}
  
      {climate.indoor ? (
        <div className="climate-block">
          <p className="eyebrow">{t("journeys.climate.indoor")}</p>
          <div className="metric-grid">
            <div className="metric">
              <span className="metric-label">{t("dash.metric.air")}</span>
              <span className="metric-value">
                {climate.indoor.airTairC === null ? "—"
                  : formatNumber(climate.indoor.airTairC, exactly(climate.indoor.airTairC))}
                <span className="metric-unit">°C</span>
              </span>
              <span className="metric-source">{t("journeys.climate.fromBuffer")}</span>
            </div>
            <div className="metric">
              <span className="metric-label">{t("dash.metric.humidity")}</span>
              <span className="metric-value">
                {climate.indoor.airRhairPct === null ? "—"
                  : formatNumber(climate.indoor.airRhairPct, exactly(climate.indoor.airRhairPct))}
                <span className="metric-unit">%RH</span>
              </span>
              <span className="metric-source">{t("journeys.climate.fromBuffer")}</span>
            </div>
          </div>
        </div>
      ) : null}
  
      {climate.prediction ? (
        <div className="climate-block">
          <p className="eyebrow">{t("journeys.climate.prediction")}</p>
          <p>{climate.prediction.horizonMinutes ? t("journeys.climate.ahead", { minutes: formatNumber(climate.prediction.horizonMinutes) }) : t("journeys.climate.aheadUnknown")}</p>
          <dl className="facts">
            <div>
              <dt>{t("journeys.climate.predictedAir")}</dt>
              <dd>{climate.prediction.predictedTairC === null ? "—"
                : `${formatNumber(climate.prediction.predictedTairC,
                                  { maximumFractionDigits: 1 })} °C`}</dd>
            </div>
            <div>
              <dt>{t("journeys.climate.predictedHumidity")}</dt>
              <dd>{climate.prediction.predictedRhairPct === null ? "—"
                : `${formatNumber(climate.prediction.predictedRhairPct,
                                  { maximumFractionDigits: 1 })} %RH`}</dd>
            </div>
            <div>
              <dt>{t("journeys.climate.method")}</dt>
              <dd><StatusWord status={climate.prediction.method} /></dd>
            </div>
            {climate.prediction.catboostTairC !== null && climate.prediction.catboostTairC !== undefined ? (
              <div>
                <dt>{t(climate.prediction.method === "persistence_fallback" ? "working.rawModel" : "working.rawModelUsed")}</dt>
                <dd>{formatNumber(climate.prediction.catboostTairC, { maximumFractionDigits: 1 })} °C</dd>
              </div>
            ) : null}
          </dl>
          {climate.prediction.method === "persistence_fallback" ? <p>{t("working.fallback")}</p> : null}
          {climate.prediction.outOfTrainingRange?.length ? (
            <p>{t("working.untrained", { list: climate.prediction.outOfTrainingRange.map((id) => fieldName(t, String(id))).join(" · ") })}</p>
          ) : null}
          {climate.prediction.distributionShift ? (
            <p className="hint">{t("journeys.climate.shift")}</p>
          ) : null}
          {climate.inputCompatibility ? (
            <p className="hint">
              {t("journeys.climate.inputs", {
                classification: word(climate.inputCompatibility.classification),
                compatibility: word(climate.inputCompatibility.scientificCompatibility)
              })}
              {" "}
              {climate.inputCompatibility.physicalModelEligible === false
                ? t("journeys.climate.notPhysical") : null}
            </p>
          ) : null}
        </div>
      ) : null}
  
      {climate.rule3 ? (
        <div className="climate-block">
          <p className="eyebrow">{t("journeys.climate.rule3")}</p>
          <p><StatusWord status={climate.rule3.status} /></p>
          {climate.rule3.reasons.length ? (
            <ul className="list">
              {climate.rule3.reasons.map((reason) => (
                <li key={reason} className="row-item">
                  <span className="row-main"><span><Says text={reason} /></span></span>
                </li>
              ))}
            </ul>
          ) : null}
          {climate.rule3.missing.length ? (
            <p className="hint">
              {t("journeys.climate.missing")}: {climate.rule3.missing.map((id) => fieldName(t, id)).join(" · ")}
            </p>
          ) : null}
        </div>
      ) : null}
  
      {climate.outdoor ? (
        <div className="climate-block">
          <p className="eyebrow">{t("journeys.climate.outdoor")}</p>
          <p>
            <StatusWord status={climate.outdoor.status ?? climate.outdoor.source} />
          </p>
          {climate.outdoor.reason ? (
            <p className="hint"><Says text={climate.outdoor.reason} /></p>
          ) : null}
          <p className="hint">{t("journeys.climate.outdoorNotInside")}</p>
        </div>
      ) : null}
  
      {climate.ventilation ? (
        <div className="climate-block">
          <p className="eyebrow">{t("dash.ventilation.title")}</p>
          <p>
            <StatusWord status={climate.ventilation.status} />
            {climate.ventilation.executed === false
              ? ` · ${t("journeys.climate.notExecuted")}` : ""}
          </p>
          {climate.ventilation.reason ? (
            <p className="hint"><Says text={climate.ventilation.reason} /></p>
          ) : null}
        </div>
      ) : null}
  
      <p className="hint">{t("journeys.climate.noActuation")}</p>
    </div>
  );
}
