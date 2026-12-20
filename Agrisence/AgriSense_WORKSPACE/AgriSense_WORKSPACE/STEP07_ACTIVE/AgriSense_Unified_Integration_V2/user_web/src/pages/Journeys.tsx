import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import { JOURNEY_PRESETS } from "../api/contract";
import type { CropOption, FarmRecordView, JourneyAnswer, JourneyId } from "../api/contract";
import type { MessageKey } from "../i18n/catalogue";
import { buildJourneyRequest, presetFor } from "../api/journeys";
import { useI18n } from "../i18n/I18nProvider";
import { useSession } from "../state/Session";
import { rememberJourney } from "../state/lastJourney";
import { Button, Card, FailurePanel, Field, PageHead, Pill, StatePanel } from "../components/ui";

const STAGES = ["seedling", "vegetative", "flowering", "fruiting", "harvest"] as const;

type SoilKey = "ph" | "ec" | "soil_moisture" | "soil_temperature" | "nitrogen"
  | "phosphorus" | "potassium" | "organic_matter";

type SoilState = Record<SoilKey, string>;

// The core four are what the farm's Rule 1 completeness is computed from; NPK and organic
// matter are optional context, and the farm never scores NPK as independent evidence.
const BLANK_SOIL: SoilState = { ph: "", ec: "", soil_moisture: "", soil_temperature: "",
  nitrogen: "", phosphorus: "", potassium: "", organic_matter: "" };

const SOIL_LABEL = {
  ph: "journeys.soil.ph", ec: "journeys.soil.ec",
  soil_moisture: "journeys.soil.moisture", soil_temperature: "journeys.soil.temperature",
  nitrogen: "journeys.soil.nitrogen", phosphorus: "journeys.soil.phosphorus",
  potassium: "journeys.soil.potassium", organic_matter: "journeys.soil.organicMatter"
} as const;

const GH_NUMBER_FIELDS = [
  { key: "ventilation_capacity_m3_h", labelKey: "journeys.gh.ventilationCapacity" },
  { key: "window_area_sqm", labelKey: "journeys.gh.windowArea" },
  { key: "heat_load_kw", labelKey: "journeys.gh.heatLoad" },
  { key: "roof_coverage_percent", labelKey: "journeys.gh.roofCoverage" }
] as const;

const GH_BOOLEAN_FIELDS = [
  { key: "wind_shield_installed", labelKey: "journeys.gh.windShield" },
  { key: "roof_insulation_installed", labelKey: "journeys.gh.roofInsulation" },
  { key: "ventilation_controls_present", labelKey: "journeys.gh.controls" }
] as const;

/** Text for a blank control, and only a blank one. A declared 0 stays "0". */
function fieldText(value: string | number | boolean | undefined): string {
  if (value === undefined || value === null) return "";
  return typeof value === "string" ? value : String(value);
}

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
  hold: "journeys.status.hold"
};

function StatusWord({ status }: { status: string | null | undefined }) {
  const { t } = useI18n();
  if (!status) return <span className="mono">—</span>;
  const key = STATUS_LABEL[status];
  return key ? <span>{t(key)}</span> : <span className="mono">{status}</span>;
}

/**
 * UX-CP05-D: the whole answer, not just its first line.
 *
 * What ran, what each rule concluded, what the models returned, what the farm is still missing,
 * what the irrigation and ventilation lanes said, and the limits the farm declares about its
 * own science. Every sentence in here is the farm's; the labels are the notebook's.
 */
export function JourneyReading({ answer }: { answer: JourneyAnswer }) {
  const { t, formatNumber } = useI18n();
  const irrigation = answer.irrigation;
  const ventilation = answer.ventilation;
  // Defensive only: the BFF always sends these blocks. An answer from an older bridge, or a
  // refusal answered before the journey ran, has none of them — and then the screen says
  // nothing rather than inventing an empty result.
  const rules = answer.rules ?? [];
  const models = answer.models ?? [];
  const limits = answer.limits ?? [];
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
                  {rule.reason ? <span className="row-meta">{rule.reason}</span> : null}
                  {rule.reasons.map((reason) => (
                    <span key={reason} className="row-meta">{reason}</span>
                  ))}
                  {rule.missing.length ? (
                    <span className="row-meta">
                      {t("journeys.rules.missing")}: {rule.missing.join(" · ")}
                    </span>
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
            {irrigation.moisturePct !== null ? (
              <div>
                <dt>{t("journeys.irrigation.moisture")}</dt>
                <dd>{formatNumber(irrigation.moisturePct, { maximumFractionDigits: 1 })} %VWC</dd>
              </div>
            ) : null}
            {irrigation.thresholds ? (
              <div>
                <dt>{t("journeys.irrigation.thresholds")}</dt>
                <dd className="mono">
                  {irrigation.thresholds.start === null ? "—"
                    : formatNumber(irrigation.thresholds.start, { maximumFractionDigits: 1 })}
                  {" / "}
                  {irrigation.thresholds.target === null ? "—"
                    : formatNumber(irrigation.thresholds.target, { maximumFractionDigits: 1 })}
                  {" / "}
                  {irrigation.thresholds.stop === null ? "—"
                    : formatNumber(irrigation.thresholds.stop, { maximumFractionDigits: 1 })}
                </dd>
              </div>
            ) : null}
            {irrigation.profile ? (
              <div>
                <dt>{t("journeys.irrigation.profile")}</dt>
                <dd className="mono">{irrigation.profile.id ?? "—"}</dd>
              </div>
            ) : null}
            {irrigation.thresholdStatus ? (
              <div>
                <dt>{t("journeys.irrigation.thresholds")}</dt>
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
          {irrigation.reasons.map((reason) => <p key={reason} className="hint">{reason}</p>)}
          {irrigation.reason ? <p className="hint">{irrigation.reason}</p> : null}
          {irrigation.simulationNote ? (
            <p className="hint">
              {t("journeys.irrigation.simulation")}: {irrigation.simulationNote}
            </p>
          ) : null}
          {irrigation.requiresInterlocks ? (
            <p className="hint">{t("journeys.irrigation.interlocks")}</p>
          ) : null}
          {irrigation.missing.length ? (
            <p className="hint">
              {t("journeys.rules.missing")}: {irrigation.missing.join(" · ")}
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
            {ventilation.windows.length ? (
              <div>
                <dt>{t("journeys.ventilation.windows")}</dt>
                <dd>{ventilation.windows.join(" · ")}</dd>
              </div>
            ) : null}
          </dl>
          {ventilation.advisory?.reasons.map((reason) => (
            <p key={reason} className="hint">{reason}</p>
          ))}
          {ventilation.reason ? <p className="hint">{ventilation.reason}</p> : null}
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
                  {model.note ? <span className="row-meta">{model.note}</span> : null}
                  {model.missing.length ? (
                    <span className="row-meta">
                      {t("journeys.rules.missing")}: {model.missing.join(" · ")}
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
                      {t("journeys.missing.required")}: {group.required.join(" · ")}
                    </span>
                  ) : null}
                  {group.optional.length ? (
                    <span className="row-meta">
                      {t("journeys.missing.optional")}: {group.optional.join(" · ")}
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
                  {entry.note ? <span className="row-meta">{entry.note}</span> : null}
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
            {limits.map((limit) => (
              <li key={`limit:${limit.source}:${limit.text}`} className="row-item">
                <span className="row-main">
                  <span className="row-meta">
                    {LIMIT_SOURCE[limit.source] ? t(LIMIT_SOURCE[limit.source]!)
                      : t("journeys.limits.other")}
                  </span>
                  <span className="row-title">{limit.text}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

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

/**
 * The six canonical journeys.
 *
 * Two rules hold this screen together. Every input is the grower's: soil readings they typed,
 * and a greenhouse structure read from the plot's own record (`/api/bff/farms`) — never a
 * built-in default. And the answer is the farm's: the decision word is displayed verbatim,
 * with the crops it recommended and the components it skipped, and the page says plainly that
 * an evaluation performs nothing.
 */
export function JourneysPage() {
  const { t, formatNumber } = useI18n();
  const { scope, session } = useSession();
  const [selected, setSelected] = useState<JourneyId>("open_field:plant_selected_crop");
  const [crop, setCrop] = useState("tomato");
  const [stage, setStage] = useState<(typeof STAGES)[number]>("vegetative");
  const [soil, setSoil] = useState<SoilState>(BLANK_SOIL);
  const [plotKey, setPlotKey] = useState<string>("");
  const [characteristics, setCharacteristics] = useState<Record<string, string | number | boolean>>({});
  const [observations, setObservations] = useState({ air_temperature_c: "", relative_humidity_pct: "" });
  const [outdoorTemperature, setOutdoorTemperature] = useState("");
  const [note, setNote] = useState("");
  const [runClimateCycle, setRunClimateCycle] = useState(false);
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState<JourneyAnswer | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [farms, setFarms] = useState<FarmRecordView[]>([]);
  const [crops, setCrops] = useState<CropOption[]>([]);

  const preset = useMemo(() => presetFor(selected), [selected]);

  const load = useCallback(async () => {
    const [farmResult, cropResult] = await Promise.all([api.farms(), api.crops()]);
    if (farmResult.state === "ok") setFarms(farmResult.data.farms);
    if (cropResult.state === "ok") setCrops(cropResult.data.crops);
  }, []);

  useEffect(() => { void load(); }, [load]);

  const plots = useMemo(() => {
    const entries: { key: string; farm: string; plot: string; label: string;
                     environment: string | null;
                     characteristics: Record<string, string | number | boolean> }[] = [];
    for (const farm of farms) {
      for (const plot of farm.plots ?? []) {
        entries.push({
          key: `${farm.farm}:${plot.plot}`,
          farm: farm.farm,
          plot: plot.plot,
          label: plot.label ?? plot.plot,
          environment: plot.environment,
          characteristics: plot.characteristics ?? {}
        });
      }
    }
    return entries;
  }, [farms]);

  // A greenhouse journey starts from what the chosen plot declares. Choosing the plot is the
  // whole prefill: a field nobody declared is empty, and stays empty.
  useEffect(() => {
    const chosen = plots.find((entry) => entry.key === plotKey);
    setCharacteristics(chosen?.characteristics ?? {});
  }, [plotKey, plots]);

  const scopeFor = () => {
    const chosen = plots.find((entry) => entry.key === plotKey);
    if (chosen) return { farm: chosen.farm, plot: chosen.plot };
    return scope ? { farm: scope.farm, plot: scope.plot } : null;
  };

  const setCharacteristic = (key: string, value: string) => {
    setCharacteristics((current) => ({ ...current, [key]: value }));
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const target = scopeFor();
    // A journey is about one plot: an answer with no plot has nowhere to belong.
    if (!target || !target.plot) { setProblem(t("journeys.needScope")); return; }
    const plot = target.plot;
    setProblem(null);
    setBusy(true);
    setFailure(null);
    setAnswer(null);
    try {
      const body = buildJourneyRequest({
        journey: selected,
        crop: preset.requiresCrop ? crop : null,
        stage,
        soil: preset.requiresSoil
          ? Object.fromEntries(Object.entries(soil).map(
              ([key, value]) => [key, value === "" ? null : Number(value)]))
          : null,
        airTemperatureC: outdoorTemperature.trim() === "" ? null : outdoorTemperature,
        greenhouse: preset.requiresGreenhouse ? characteristics : null,
        observations: preset.requiresObservations
          ? {
              air_temperature_c: observations.air_temperature_c === ""
                ? null : Number(observations.air_temperature_c),
              relative_humidity_pct: observations.relative_humidity_pct === ""
                ? null : Number(observations.relative_humidity_pct)
            }
          : null,
        runClimateCycle: climateApplicable && runClimateCycle
      }, target);
      const result = await api.evaluateJourney(body);
      if (result.state === "ok") {
        setAnswer(result.data);
        // The report is a document about an answer that already happened — so the entry says
        // which user, which plot, which question and which moment, and the report will only
        // print it for that same plot.
        rememberJourney(result.data, {
          actorId: session?.actor.id ?? null,
          farm: target.farm,
          plot,
          scenario: preset.scenario ?? null,
          savedAt: new Date().toISOString()
        });
      } else setFailure(result);
    } catch (error) {
      const code = error instanceof Error ? error.message : "";
      setProblem(code === "CROP_REQUIRED" ? t("journeys.field.crop.hint")
        : code === "GREENHOUSE_NOT_DECLARED" ? t("journeys.gh.notDeclared")
          : code === "OBSERVATIONS_REQUIRED" ? t("journeys.obs.required")
          : code === "PLOT_REQUIRED_FOR_CLIMATE" ? t("journeys.climate.needPlot")
          : code === "CLIMATE_CYCLE_NOT_APPLICABLE" ? t("journeys.climate.notApplicable")
            : t("journeys.invalid"));
    } finally {
      setBusy(false);
    }
  };

  const climateApplicable = preset.environment === "greenhouse"
    && preset.scenario === "monitor_existing_crop";

  const cropLabel = (id: string) => crops.find((entry) => entry.id === id)?.label ?? id;

  return (
    <>
      <PageHead title={t("journeys.title")} lede={t("journeys.lede")} eyebrow={t("nav.group.work")} />

      <Card>
        <div className="card-head"><h2>{t("journeys.pick")}</h2></div>
        <div className="journey-grid" role="group" aria-label={t("journeys.pick")}>
          {JOURNEY_PRESETS.map((entry) => (
            <button key={entry.id} type="button" className="journey-card"
                    aria-pressed={selected === entry.id}
                    onClick={() => { setSelected(entry.id); setAnswer(null); setFailure(null); }}>
              <span className="journey-code">{entry.id}</span>
              <span className="journey-name">{t(entry.labelKey)}</span>
              <span className="journey-desc">{t(entry.descKey)}</span>
            </button>
          ))}
        </div>
      </Card>

      <form onSubmit={submit}>
        <Card>
          <div className="card-head">
            <h2>{t(preset.labelKey)}</h2>
            <Pill tone="muted">{scopeFor()?.farm ?? t("journeys.needScope")}</Pill>
          </div>

          <div className="form-row">
            <Field id="journey-plot" label={t("journeys.field.plot")}
                   hint={t("journeys.field.plot.hint")}>
              <select id="journey-plot" className="input" value={plotKey}
                      onChange={(event) => setPlotKey(event.target.value)}>
                <option value="">{t("journeys.field.plot.none")}</option>
                {plots.map((entry) => (
                  <option key={entry.key} value={entry.key}>
                    {entry.label} — {entry.farm}/{entry.plot}
                  </option>
                ))}
              </select>
            </Field>

            {preset.requiresCrop ? (
              <Field id="journey-crop" label={t("journeys.field.crop")}
                     hint={t("journeys.field.crop.hint")} required>
                <select id="journey-crop" className="input" value={crop}
                        onChange={(event) => setCrop(event.target.value)}>
                  {crops.map((entry) => (
                    <option key={entry.id} value={entry.id} disabled={!entry.enabled}>
                      {entry.label}{entry.enabled ? "" : ` — ${t("setup.crop.disabled")}`}
                    </option>
                  ))}
                </select>
              </Field>
            ) : (
              <Field id="journey-no-crop" label={t("journeys.field.crop")}>
                <p className="hint">{t("journeys.field.crop.notTaken")}</p>
              </Field>
            )}

            <Field id="journey-stage" label={t("journeys.field.stage")}>
              <select id="journey-stage" className="input" value={stage}
                      onChange={(event) => setStage(event.target.value as (typeof STAGES)[number])}>
                {STAGES.map((value) => (
                  <option key={value} value={value}>{t(`journeys.stage.${value}` as const)}</option>
                ))}
              </select>
            </Field>
          </div>

          <Field id="journey-outdoor-temp" label={t("journeys.outdoor.label")}
                 hint={t("journeys.outdoor.hint")}>
            <input id="journey-outdoor-temp" className="input" inputMode="decimal"
                   value={outdoorTemperature}
                   onChange={(event) => setOutdoorTemperature(event.target.value)} />
          </Field>

          {preset.requiresSoil ? (
            <div style={{ marginBlockStart: "var(--space-5)" }}>
              <h3>{t("journeys.soil.title")}</h3>
              <p className="card-sub">{t("journeys.soil.body")}</p>
              <div className="form-row" style={{ marginBlockStart: "var(--space-3)" }}>
                {(["ph", "ec", "soil_moisture", "soil_temperature"] as const).map((key) => (
                  <Field key={key} id={`soil-${key}`} label={t(SOIL_LABEL[key])}>
                    <input id={`soil-${key}`} className="input" inputMode="decimal"
                           value={soil[key]}
                           onChange={(event) => setSoil({ ...soil, [key]: event.target.value })} />
                  </Field>
                ))}
              </div>
              <p className="hint">{t("journeys.soil.core")}</p>
              <div className="form-row">
                {(["nitrogen", "phosphorus", "potassium", "organic_matter"] as const).map((key) => (
                  <Field key={key} id={`soil-${key}`} label={t(SOIL_LABEL[key])}>
                    <input id={`soil-${key}`} className="input" inputMode="decimal"
                           value={soil[key]}
                           onChange={(event) => setSoil({ ...soil, [key]: event.target.value })} />
                  </Field>
                ))}
              </div>
              <p className="hint">{t("journeys.soil.optional")}</p>
            </div>
          ) : null}

          {preset.requiresGreenhouse ? (
            <div style={{ marginBlockStart: "var(--space-5)" }}>
              <h3>{t("journeys.assumptions.title")}</h3>
              <p className="card-sub">{t("journeys.assumptions.record")}</p>
              <div className="form-row" style={{ marginBlockStart: "var(--space-3)" }}>
                <Field id="gh-vent-type" label={t("journeys.gh.ventilationType")}>
                  <input id="gh-vent-type" className="input"
                         value={fieldText(characteristics.ventilation_type)}
                         onChange={(event) => setCharacteristic("ventilation_type", event.target.value)} />
                </Field>
                {GH_NUMBER_FIELDS.map((entry) => (
                  <Field key={entry.key} id={`gh-${entry.key}`} label={t(entry.labelKey)}>
                    <input id={`gh-${entry.key}`} className="input" inputMode="decimal"
                           value={fieldText(characteristics[entry.key])}
                           onChange={(event) => setCharacteristic(entry.key, event.target.value)} />
                  </Field>
                ))}
              </div>
              <div className="form-row" style={{ marginBlockStart: "var(--space-3)" }}>
                {GH_BOOLEAN_FIELDS.map((entry) => (
                  <label key={entry.key} className="check">
                    <input type="checkbox" checked={characteristics[entry.key] === true}
                           onChange={(event) => setCharacteristics((current) => ({
                             ...current, [entry.key]: event.target.checked
                           }))} />
                    {t(entry.labelKey)}
                  </label>
                ))}
              </div>
              <p className="hint">{t("journeys.gh.declaredOnly")}</p>
            </div>
          ) : null}

          {preset.requiresObservations ? (
            <div style={{ marginBlockStart: "var(--space-5)" }}>
              <h3>{t("journeys.obs.title")}</h3>
              <p className="card-sub">{t("journeys.obs.body")}</p>
              <div className="form-row" style={{ marginBlockStart: "var(--space-3)" }}>
                <Field id="obs-temp" label={t("journeys.obs.airTemperature")} required>
                  <input id="obs-temp" className="input" inputMode="decimal"
                         value={observations.air_temperature_c}
                         onChange={(event) => setObservations({
                           ...observations, air_temperature_c: event.target.value })} />
                </Field>
                <Field id="obs-humidity" label={t("journeys.obs.humidity")} required>
                  <input id="obs-humidity" className="input" inputMode="decimal"
                         value={observations.relative_humidity_pct}
                         onChange={(event) => setObservations({
                           ...observations, relative_humidity_pct: event.target.value })} />
                </Field>
              </div>
              {observations.air_temperature_c === "" && observations.relative_humidity_pct === "" ? (
                <p className="hint">{t("journeys.obs.required")}</p>
              ) : null}
            </div>
          ) : null}

          {climateApplicable ? (
            <div style={{ marginBlockStart: "var(--space-5)" }}>
              <h3>{t("journeys.climate.title")}</h3>
              <p className="card-sub">{t("journeys.climate.body")}</p>
              <label className="check">
                <input id="journey-climate" type="checkbox" checked={runClimateCycle}
                       onChange={(event) => setRunClimateCycle(event.target.checked)} />
                {t("journeys.climate.toggle")}
              </label>
              <p className="hint">{t("journeys.climate.needsSix")}</p>
            </div>
          ) : null}

          <div style={{ marginBlockStart: "var(--space-5)" }}>
            <Field id="journey-note" label={t("journeys.note.label")} hint={t("journeys.note.body")}>
              <textarea id="journey-note" className="input" rows={3} value={note}
                        onChange={(event) => setNote(event.target.value)} />
            </Field>
          </div>

          <div className="panel-actions">
            <Button variant="primary" type="submit" disabled={busy || !scopeFor()}>
              {busy ? t("common.sending") : t("common.submit")}
            </Button>
            {!scopeFor() ? <Pill tone="warn">{t("journeys.needScope")}</Pill> : null}
          </div>
          {busy && runClimateCycle && climateApplicable
            ? <p className="hint">{t("journeys.climate.running")}</p> : null}
          <p className="hint">{t("journeys.noActuation")}</p>
          {problem ? <p className="field-error" role="alert">{problem}</p> : null}
        </Card>
      </form>

      <Card>
        <div className="card-head"><h2>{t("journeys.answer.title")}</h2></div>
        {failure ? <FailurePanel failure={failure} /> : null}
        {!failure && !answer
          ? <StatePanel kind="custom" title={t("journeys.answer.empty")} body="" /> : null}
        {answer ? (
          <div className="stack">
            <div className="inline">
              <Pill tone={answer.refusals.length ? "warn" : "ok"}>
                {answer.refusals.length ? t("journeys.answer.refused") : t("journeys.sent")}
              </Pill>
              <span className="row-meta">{answer.environment} · {answer.scenario}</span>
            </div>
            <div>
              <p className="eyebrow">{t("journeys.answer.decision")}</p>
              <p className="mono">{answer.decision || "—"}</p>
            </div>
            <JourneyReading answer={answer} />
            {answer.climate && answer.climate.requested ? (
              <div className="climate-answer">
                <div className="card-head">
                  <h3>{t("journeys.climate.title")}</h3>
                  <Pill tone={answer.climate.predictionPerformed ? "ok"
                    : answer.climate.awaiting ? "warn" : "muted"}>
                    {answer.climate.status ?? t("common.unknown")}
                  </Pill>
                </div>

                {answer.climate.awaiting ? (
                  <p className="hint">
                    {t("journeys.climate.awaiting", {
                      received: formatNumber(answer.climate.receivedReadings ?? 0),
                      required: formatNumber(answer.climate.requiredReadings ?? 0)
                    })}
                  </p>
                ) : null}
                {answer.climate.reason ? (
                  <p className="hint">{answer.climate.reason}</p>
                ) : null}

                {answer.climate.indoor ? (
                  <div className="climate-block">
                    <p className="eyebrow">{t("journeys.climate.indoor")}</p>
                    <div className="metric-grid">
                      <div className="metric">
                        <span className="metric-label">{t("dash.metric.air")}</span>
                        <span className="metric-value">
                          {answer.climate.indoor.airTairC === null ? "—"
                            : formatNumber(answer.climate.indoor.airTairC, { maximumFractionDigits: 1 })}
                          <span className="metric-unit">°C</span>
                        </span>
                        <span className="metric-source">{t("journeys.climate.fromBuffer")}</span>
                      </div>
                      <div className="metric">
                        <span className="metric-label">{t("dash.metric.humidity")}</span>
                        <span className="metric-value">
                          {answer.climate.indoor.airRhairPct === null ? "—"
                            : formatNumber(answer.climate.indoor.airRhairPct, { maximumFractionDigits: 1 })}
                          <span className="metric-unit">%RH</span>
                        </span>
                        <span className="metric-source">{t("journeys.climate.fromBuffer")}</span>
                      </div>
                    </div>
                  </div>
                ) : null}

                {answer.climate.prediction ? (
                  <div className="climate-block">
                    <p className="eyebrow">{t("journeys.climate.prediction")}</p>
                    <dl className="facts">
                      <div>
                        <dt>{t("journeys.climate.predictedAir")}</dt>
                        <dd>{answer.climate.prediction.predictedTairC === null ? "—"
                          : `${formatNumber(answer.climate.prediction.predictedTairC,
                                            { maximumFractionDigits: 1 })} °C`}</dd>
                      </div>
                      <div>
                        <dt>{t("journeys.climate.predictedHumidity")}</dt>
                        <dd>{answer.climate.prediction.predictedRhairPct === null ? "—"
                          : `${formatNumber(answer.climate.prediction.predictedRhairPct,
                                            { maximumFractionDigits: 1 })} %RH`}</dd>
                      </div>
                      <div>
                        <dt>{t("journeys.climate.method")}</dt>
                        <dd className="mono">{answer.climate.prediction.method ?? "—"}</dd>
                      </div>
                    </dl>
                    {answer.climate.prediction.distributionShift ? (
                      <p className="hint">{t("journeys.climate.shift")}</p>
                    ) : null}
                    {answer.climate.inputCompatibility ? (
                      <p className="hint">
                        {t("journeys.climate.inputs", {
                          classification: answer.climate.inputCompatibility.classification ?? "—",
                          compatibility: answer.climate.inputCompatibility.scientificCompatibility ?? "—"
                        })}
                        {" "}
                        {answer.climate.inputCompatibility.physicalModelEligible === false
                          ? t("journeys.climate.notPhysical") : null}
                      </p>
                    ) : null}
                  </div>
                ) : null}

                {answer.climate.rule3 ? (
                  <div className="climate-block">
                    <p className="eyebrow">{t("journeys.climate.rule3")}</p>
                    <p className="mono">{answer.climate.rule3.status ?? "—"}</p>
                    {answer.climate.rule3.reasons.length ? (
                      <ul className="list">
                        {answer.climate.rule3.reasons.map((reason) => (
                          <li key={reason} className="row-item">
                            <span className="row-main"><span className="row-title">{reason}</span></span>
                          </li>
                        ))}
                      </ul>
                    ) : null}
                    {answer.climate.rule3.missing.length ? (
                      <p className="hint">
                        {t("journeys.climate.missing")}: {answer.climate.rule3.missing.join(", ")}
                      </p>
                    ) : null}
                  </div>
                ) : null}

                {answer.climate.outdoor ? (
                  <div className="climate-block">
                    <p className="eyebrow">{t("journeys.climate.outdoor")}</p>
                    <p className="mono">
                      {answer.climate.outdoor.status ?? "—"}
                      {answer.climate.outdoor.source
                        && answer.climate.outdoor.source !== answer.climate.outdoor.status
                        ? ` · ${answer.climate.outdoor.source}` : ""}
                    </p>
                    {answer.climate.outdoor.reason ? (
                      <p className="hint">{answer.climate.outdoor.reason}</p>
                    ) : null}
                    <p className="hint">{t("journeys.climate.outdoorNotInside")}</p>
                  </div>
                ) : null}

                {answer.climate.ventilation ? (
                  <div className="climate-block">
                    <p className="eyebrow">{t("dash.ventilation.title")}</p>
                    <p className="mono">
                      {answer.climate.ventilation.status ?? "—"}
                      {answer.climate.ventilation.executed === false
                        ? ` · ${t("journeys.climate.notExecuted")}` : ""}
                    </p>
                    {answer.climate.ventilation.reason ? (
                      <p className="hint">{answer.climate.ventilation.reason}</p>
                    ) : null}
                  </div>
                ) : null}

                <p className="hint">{t("journeys.climate.noActuation")}</p>
              </div>
            ) : null}

            {answer.recommendations.length ? (
              <div>
                <p className="eyebrow">{t("journeys.answer.recommendations")}</p>
                <p className="hint">{t("journeys.answer.scoreNote")}</p>
                <ul className="list">
                  {answer.recommendations.map((entry) => (
                    <li key={`${entry.rank ?? ""}:${entry.crop}`} className="row-item">
                      <span className="row-main">
                        <span className="row-title">
                          {entry.rank === null ? "" : `${entry.rank}. `}
                          {entry.name ?? cropLabel(entry.crop)}
                        </span>
                        <span className="row-meta mono">
                          {entry.score === null
                            ? t("journeys.answer.noIndex")
                            : t("journeys.answer.score", { score: entry.score.toFixed(1) })}
                          {entry.status ? ` · ${entry.status}` : ""}
                        </span>
                        {entry.reasons.map((reason) => (
                          <span key={reason} className="row-meta">{reason}</span>
                        ))}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            {answer.skipped.length ? (
              <div>
                <p className="eyebrow">{t("journeys.answer.skipped")}</p>
                <p className="mono">{answer.skipped.join(", ")}</p>
              </div>
            ) : null}
            {answer.provenance ? (
              <div>
                <p className="eyebrow">{t("journeys.answer.provenance")}</p>
                <p className="mono">{answer.provenance}</p>
              </div>
            ) : null}
            {answer.refusals.length ? (
              <ul className="list">
                {answer.refusals.map((refusal) => (
                  <li key={`${refusal.code}:${refusal.message}`} className="row-item">
                    <span className="row-main">
                      <span className="row-title">{refusal.message}</span>
                      <span className="row-meta mono">{refusal.code}</span>
                    </span>
                  </li>
                ))}
              </ul>
            ) : null}
            {note.trim() ? (
              <div className="panel">
                <div>
                  <h3>{t("journeys.note.kept")}</h3>
                  <p>{note.trim()}</p>
                </div>
              </div>
            ) : null}
          </div>
        ) : null}
      </Card>
    </>
  );
}
