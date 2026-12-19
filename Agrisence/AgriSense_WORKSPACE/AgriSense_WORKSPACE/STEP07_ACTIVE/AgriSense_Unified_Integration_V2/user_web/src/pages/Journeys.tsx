import { useMemo, useState } from "react";
import type { FormEvent } from "react";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import { DEFAULT_GREENHOUSE, DEFAULT_OBSERVATIONS, JOURNEY_PRESETS } from "../api/contract";
import type { JourneyAnswer, JourneyId } from "../api/contract";
import { buildJourneyRequest, presetFor } from "../api/journeys";
import { useI18n } from "../i18n/I18nProvider";
import { useSession } from "../state/Session";
import { Button, Card, FailurePanel, Field, PageHead, Pill, StatePanel } from "../components/ui";

const STAGES = ["seedling", "vegetative", "flowering", "fruiting", "harvest"] as const;

type SoilState = { ph: string; nitrogen: string; phosphorus: string; potassium: string;
  organic_matter: string };

const BLANK_SOIL: SoilState = { ph: "", nitrogen: "", phosphorus: "", potassium: "",
  organic_matter: "" };

export function JourneysPage() {
  const { t } = useI18n();
  const { scope } = useSession();
  const [selected, setSelected] = useState<JourneyId>("open_field:plant_selected_crop");
  const [crop, setCrop] = useState("tomato");
  const [stage, setStage] = useState<(typeof STAGES)[number]>("vegetative");
  const [soil, setSoil] = useState<SoilState>(BLANK_SOIL);
  const [greenhouse, setGreenhouse] = useState({ ...DEFAULT_GREENHOUSE });
  const [observations, setObservations] = useState({ ...DEFAULT_OBSERVATIONS });
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState<JourneyAnswer | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  const preset = useMemo(() => presetFor(selected), [selected]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!scope) { setProblem(t("journeys.needScope")); return; }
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
        greenhouse: preset.requiresGreenhouse ? greenhouse : null,
        observations: preset.requiresObservations ? observations : null
      }, scope);
      const result = await api.evaluateJourney(body);
      if (result.state === "ok") setAnswer(result.data);
      else setFailure(result);
    } catch (error) {
      setProblem(error instanceof Error && error.message === "CROP_REQUIRED"
        ? t("journeys.field.crop.hint") : t("journeys.invalid"));
    } finally {
      setBusy(false);
    }
  };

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
            <Pill tone="muted">{scope ? scope.farm : t("journeys.needScope")}</Pill>
          </div>

          <div className="form-row">
            {preset.requiresCrop ? (
              <Field id="journey-crop" label={t("journeys.field.crop")}
                     hint={t("journeys.field.crop.hint")} required>
                <input id="journey-crop" className="input" value={crop} list="crop-list"
                       onChange={(event) => setCrop(event.target.value)} />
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
                  <Field key={key} id={`soil-${key}`}
                         label={t(({
                           ph: "journeys.soil.ph", nitrogen: "journeys.soil.nitrogen",
                           phosphorus: "journeys.soil.phosphorus",
                           potassium: "journeys.soil.potassium",
                           organic_matter: "journeys.soil.organicMatter"
                         } as const)[key])}>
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
              <p className="card-sub">{t("journeys.assumptions.body")}</p>
              <div className="form-row" style={{ marginBlockStart: "var(--space-3)" }}>
                <Field id="gh-capacity" label={t("journeys.gh.ventilationCapacity")}>
                  <input id="gh-capacity" className="input" inputMode="numeric"
                         value={greenhouse.ventilation_capacity_m3_h}
                         onChange={(event) => setGreenhouse({
                           ...greenhouse, ventilation_capacity_m3_h: Number(event.target.value) })} />
                </Field>
                <Field id="gh-window" label={t("journeys.gh.windowArea")}>
                  <input id="gh-window" className="input" inputMode="numeric"
                         value={greenhouse.window_area_sqm}
                         onChange={(event) => setGreenhouse({
                           ...greenhouse, window_area_sqm: Number(event.target.value) })} />
                </Field>
                <Field id="gh-roof" label={t("journeys.gh.roofCoverage")}>
                  <input id="gh-roof" className="input" inputMode="numeric"
                         value={greenhouse.roof_coverage_percent}
                         onChange={(event) => setGreenhouse({
                           ...greenhouse, roof_coverage_percent: Number(event.target.value) })} />
                </Field>
              </div>
            </div>
          ) : null}

          {preset.requiresObservations ? (
            <div style={{ marginBlockStart: "var(--space-5)" }}>
              <h3>{t("journeys.obs.title")}</h3>
              <p className="card-sub">{t("journeys.obs.body")}</p>
              <div className="form-row" style={{ marginBlockStart: "var(--space-3)" }}>
                <Field id="obs-temp" label={t("journeys.obs.airTemperature")}>
                  <input id="obs-temp" className="input" inputMode="decimal"
                         value={observations.air_temperature_c}
                         onChange={(event) => setObservations({
                           ...observations, air_temperature_c: Number(event.target.value) })} />
                </Field>
                <Field id="obs-humidity" label={t("journeys.obs.humidity")}>
                  <input id="obs-humidity" className="input" inputMode="decimal"
                         value={observations.relative_humidity_pct}
                         onChange={(event) => setObservations({
                           ...observations, relative_humidity_pct: Number(event.target.value) })} />
                </Field>
              </div>
            </div>
          ) : null}

          <div style={{ marginBlockStart: "var(--space-5)" }}>
            <Field id="journey-note" label={t("journeys.note.label")} hint={t("journeys.note.body")}>
              <textarea id="journey-note" className="input" rows={3} value={note}
                        onChange={(event) => setNote(event.target.value)} />
            </Field>
          </div>

          <div className="panel-actions">
            <Button variant="primary" type="submit" disabled={busy || !scope}>
              {busy ? t("common.sending") : t("common.submit")}
            </Button>
            {!scope ? <Pill tone="warn">{t("journeys.needScope")}</Pill> : null}
          </div>
          {problem ? <p className="field-error" role="alert">{problem}</p> : null}
        </Card>
      </form>

      <datalist id="crop-list">
        <option value="tomato" /><option value="cucumber" /><option value="pepper" />
        <option value="lettuce" /><option value="wheat" />
      </datalist>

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
              <p>{answer.decision || "—"}</p>
            </div>
            {answer.provenance ? (
              <div>
                <p className="eyebrow">{t("journeys.answer.provenance")}</p>
                <p className="mono">{answer.provenance}</p>
              </div>
            ) : null}
            {answer.refusals.length ? (
              <ul className="list">
                {answer.refusals.map((refusal) => (
                  <li key={refusal.code} className="row-item">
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
