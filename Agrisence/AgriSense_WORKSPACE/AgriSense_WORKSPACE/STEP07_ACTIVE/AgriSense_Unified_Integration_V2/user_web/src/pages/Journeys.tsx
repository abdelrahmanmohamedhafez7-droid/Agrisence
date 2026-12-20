import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import { JOURNEY_PRESETS } from "../api/contract";
import type { CropOption, FarmRecordView, JourneyAnswer, JourneyId } from "../api/contract";
import { buildJourneyRequest, presetFor } from "../api/journeys";
import { useI18n } from "../i18n/I18nProvider";
import { useSession } from "../state/Session";
import { Button, Card, FailurePanel, Field, PageHead, Pill, StatePanel } from "../components/ui";

const STAGES = ["seedling", "vegetative", "flowering", "fruiting", "harvest"] as const;

type SoilState = { ph: string; nitrogen: string; phosphorus: string; potassium: string;
  organic_matter: string };

const BLANK_SOIL: SoilState = { ph: "", nitrogen: "", phosphorus: "", potassium: "",
  organic_matter: "" };

const SOIL_LABEL = {
  ph: "journeys.soil.ph", nitrogen: "journeys.soil.nitrogen",
  phosphorus: "journeys.soil.phosphorus", potassium: "journeys.soil.potassium",
  organic_matter: "journeys.soil.organicMatter"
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
  const { scope } = useSession();
  const [selected, setSelected] = useState<JourneyId>("open_field:plant_selected_crop");
  const [crop, setCrop] = useState("tomato");
  const [stage, setStage] = useState<(typeof STAGES)[number]>("vegetative");
  const [soil, setSoil] = useState<SoilState>(BLANK_SOIL);
  const [plotKey, setPlotKey] = useState<string>("");
  const [characteristics, setCharacteristics] = useState<Record<string, string | number | boolean>>({});
  const [observations, setObservations] = useState({ air_temperature_c: "", relative_humidity_pct: "" });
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
    if (!target) { setProblem(t("journeys.needScope")); return; }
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

          {preset.requiresSoil ? (
            <div style={{ marginBlockStart: "var(--space-5)" }}>
              <h3>{t("journeys.soil.title")}</h3>
              <p className="card-sub">{t("journeys.soil.body")}</p>
              <div className="form-row" style={{ marginBlockStart: "var(--space-3)" }}>
                {(["ph", "nitrogen", "phosphorus", "potassium", "organic_matter"] as const).map((key) => (
                  <Field key={key} id={`soil-${key}`} label={t(SOIL_LABEL[key])}>
                    <input id={`soil-${key}`} className="input" inputMode="decimal"
                           value={soil[key]}
                           onChange={(event) => setSoil({ ...soil, [key]: event.target.value })} />
                  </Field>
                ))}
              </div>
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
                <ul className="list">
                  {answer.recommendations.map((entry) => (
                    <li key={entry.crop} className="row-item">
                      <span className="row-main">
                        <span className="row-title">{cropLabel(entry.crop)}</span>
                        <span className="row-meta mono">
                          {entry.score === null ? t("common.unknown")
                            : t("journeys.answer.score", { score: entry.score.toFixed(2) })}
                        </span>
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
