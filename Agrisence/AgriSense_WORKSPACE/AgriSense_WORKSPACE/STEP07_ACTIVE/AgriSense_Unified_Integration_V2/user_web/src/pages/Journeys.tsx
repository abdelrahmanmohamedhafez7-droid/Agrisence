import { useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import type { CropOption, JourneyAnswer, JourneyId, PlotRecordView } from "../api/contract";
import type { MessageKey } from "../i18n/catalogue";
import { INTL_LOCALE } from "../i18n/catalogue";
import { cropName } from "../i18n/crops";
import { farmSaysAll, partName } from "../i18n/farmWords";
import { readNumber } from "../i18n/number";
import { buildJourneyRequest, presetFor } from "../api/journeys";
import { useI18n } from "../i18n/I18nProvider";
import { useSession } from "../state/Session";
import { rememberJourney } from "../state/lastJourney";
import type { AskedJourney } from "../state/lastJourney";
import { navigate } from "../app/router";
import { Button, FailurePanel, Icons, StatePanel } from "../components/ui";
import { ClimateReading, JourneyReading, STATUS_LABEL, StatusWord } from "../components/JourneyReading";
import { SceneStage } from "../scene/SceneStage";
import { ChoosePlace } from "./Overview";

export { JourneyReading, STATUS_LABEL };

/**
 * The crop guide: the six canonical journeys, asked as two plain choices.
 *
 * Where (open field or greenhouse) and what (find crops, check one crop, check a growing crop)
 * name exactly one journey, and only the fields that journey reads are shown. Every input is the
 * grower's or the plot record's; an empty one is left out and never guessed. The answer is the
 * farm's: this page puts it in plain words, says why, and offers one next step. An answer
 * belongs to the inputs it was given for, so changing any of them removes it.
 */

type Environment = "open_field" | "greenhouse";
type Goal = "recommend_crop" | "plant_selected_crop" | "monitor_existing_crop";
type Step = "choose" | "details" | "answer";

const GOALS: { id: Goal; key: "recommend" | "plant" | "monitor"; icon: keyof typeof Icons }[] = [
  { id: "recommend_crop", key: "recommend", icon: "soil" },
  { id: "plant_selected_crop", key: "plant", icon: "sprout" },
  { id: "monitor_existing_crop", key: "monitor", icon: "eye" }
];

type NumberSpec = { id: string; label: MessageKey; hint?: MessageKey; unit: string; min?: number; max?: number };

// The limits are the farm's own physical limits for each reading (rule 1 and the greenhouse
// observation contract). A number outside them is refused there; here it is explained first.
export const SOIL: (NumberSpec & { how: [string, MessageKey][] })[] = [
  { id: "ph", label: "guide.soil.ph", hint: "guide.soil.ph.hint", unit: "pH", min: 3, max: 9,
    how: [["soil_water_1:2", "guide.how.mix2"], ["soil_water_1:1", "guide.how.mix1"], ["saturated_paste", "guide.how.paste"]] },
  { id: "ec", label: "guide.soil.ec", hint: "guide.soil.ec.hint", unit: "µS/cm", min: 0, max: 20000,
    how: [["saturated_paste", "guide.how.paste"]] },
  { id: "soil_moisture", label: "guide.soil.moisture", hint: "guide.soil.moisture.hint", unit: "%VWC", min: 0, max: 100,
    how: [["capacitance_calibrated", "guide.how.calibrated"], ["capacitance_generic", "guide.how.generic"],
          ["gravimetric", "guide.how.weighed"]] },
  { id: "soil_temperature", label: "guide.soil.temperature", hint: "guide.soil.temperature.hint", unit: "°C", min: -40, max: 80,
    how: [["thermistor", "guide.how.probe"], ["device_temp", "guide.how.device"]] }
];
export const MORE: NumberSpec[] = [
  { id: "nitrogen", label: "guide.nitrogen", unit: "mg/kg", min: 0, max: 2999 },
  { id: "phosphorus", label: "guide.phosphorus", unit: "mg/kg", min: 0, max: 2999 },
  { id: "potassium", label: "guide.potassium", unit: "mg/kg", min: 0, max: 2999 },
  { id: "organic_matter", label: "guide.organic", unit: "%", min: 0, max: 100 }
];
export const OUTDOOR: NumberSpec = { id: "outdoor", label: "guide.outdoor", unit: "°C" };
export const AIR: NumberSpec[] = [
  { id: "air_temperature", label: "guide.air.temperature", unit: "°C", min: -10, max: 60 },
  { id: "air_humidity", label: "guide.air.humidity", unit: "%RH", min: 0, max: 100 },
  { id: "co2_ppm", label: "guide.air.co2", unit: "ppm", min: 0, max: 10000 },
  { id: "dli_mol", label: "guide.air.light", hint: "guide.air.light.hint", unit: "mol/m²", min: 0 }
];

const STAGES = ["seedling", "vegetative", "flowering", "fruiting", "harvest"] as const;
/** The stages the farm holds greenhouse air ranges for. Another one is refused with a 422. */
const AIR_STAGES = ["vegetative", "fruiting"] as const;

export const GH_NUMBERS: { key: string; label: MessageKey }[] = [
  { key: "ventilation_capacity_m3_h", label: "journeys.gh.ventilationCapacity" },
  { key: "window_area_sqm", label: "journeys.gh.windowArea" },
  { key: "heat_load_kw", label: "journeys.gh.heatLoad" },
  { key: "roof_coverage_percent", label: "journeys.gh.roofCoverage" }
];
export const GH_FLAGS: { key: string; label: MessageKey }[] = [
  { key: "wind_shield_installed", label: "journeys.gh.windShield" },
  { key: "roof_insulation_installed", label: "journeys.gh.roofInsulation" },
  { key: "ventilation_controls_present", label: "journeys.gh.controls" }
];

// A complete, valid question for a reader who has no readings at hand. It only fills the form,
// and the page, the answer and the report keep saying that it is an example.
const EXAMPLE_VALUES: Record<string, string> = { ph: "6.5", ec: "1500", soil_moisture: "35", soil_temperature: "24" };
const EXAMPLE_HOW: Record<string, string> = {
  ph: "soil_water_1:2", ec: "saturated_paste", soil_moisture: "capacitance_calibrated", soil_temperature: "thermistor"
};

type Form = {
  values: Record<string, string>; how: Record<string, string>;
  crop: string; stage: string; period: string; month: string;
  house: Record<string, string | number | boolean>; climate: boolean; example: boolean;
};
const BLANK: Form = { values: {}, how: {}, crop: "", stage: "", period: "", month: "", house: {}, climate: false, example: false };

export function JourneysPage() {
  const { scope, session } = useSession();
  if (!scope?.farm || scope.farm === "*" || !scope.plot) {
    return <ChoosePlace farm={scope?.farm && scope.farm !== "*" ? scope.farm : null} />;
  }
  const actor = session?.actor.id ?? null;
  // Another account or plot is another question: its form and answer start empty, and a reply
  // still on its way to the old one has nowhere left to land.
  return <Guide key={JSON.stringify([actor, scope.farm, scope.plot])} actor={actor} farm={scope.farm} plot={scope.plot} />;
}

function Guide({ actor, farm, plot }: { actor: string | null; farm: string; plot: string }) {
  const { t, locale, formatNumber, formatDateTime } = useI18n();
  const [step, setStep] = useState<Step>("choose");
  const [environment, setEnvironment] = useState<Environment | null>(null);
  const [changing, setChanging] = useState(false);
  const [goal, setGoal] = useState<Goal>("recommend_crop");
  const [form, setForm] = useState<Form>(BLANK);
  const [note, setNote] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState<{ data: JourneyAnswer; example: boolean } | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [record, setRecord] = useState<PlotRecordView | null>(null);
  const [crops, setCrops] = useState<CropOption[]>([]);
  const [growing, setGrowing] = useState<string | null>(null);
  const [filled, setFilled] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [unread, setUnread] = useState<Failure | null>(null);
  const [round, setRound] = useState(0);
  // Counts questions. Only the reply to the newest one may be shown.
  const ask = useRef(0);
  const heading = useRef<HTMLHeadingElement>(null);
  const first = useRef(true);

  useEffect(() => {
    let gone = false;
    void (async () => {
      const [farms, options, sessions] = await Promise.all([
        api.farms(), api.crops(), api.cropSessions({ farm, plot })]);
      if (gone) return;
      const found = farms.state === "ok"
        ? (farms.data.farms ?? []).find((entry) => entry.farm === farm)?.plots?.find((entry) => entry.plot === plot) ?? null
        : null;
      setRecord(found);
      if (found?.environment === "greenhouse" || found?.environment === "open_field") setEnvironment((now) => now ?? found.environment as Environment);
      setForm((now) => ({ ...now, house: { ...(found?.characteristics ?? {}), ...now.house } }));
      if (options.state === "ok") setCrops(options.data.crops ?? []);
      const active = sessions.state === "ok" ? (sessions.data.cropSessions ?? []).filter((entry) =>
        entry.status === "ACTIVE" && entry.farm === farm && entry.plot === plot) : [];
      setGrowing(active[active.length - 1]?.crop ?? null);
      setUnread(options.state !== "ok" ? options : farms.state !== "ok" ? farms : null);
      setLoaded(true);
    })();
    return () => { gone = true; ask.current += 1; };
  }, [farm, plot, round]);

  // A new step is a new screen: the reader and the keyboard start at its heading.
  useEffect(() => {
    if (first.current) { first.current = false; return; }
    heading.current?.focus({ preventScroll: true });
    window.scrollTo({ top: 0 });
  }, [step]);

  const preset = useMemo(
    () => (environment ? presetFor(`${environment}:${goal}` as JourneyId) : null), [environment, goal]);
  const place = record?.label ?? plot;
  const planting = goal !== "monitor_existing_crop";
  const goalKey = GOALS.find((entry) => entry.id === goal)!.key;
  const known = record?.environment === "greenhouse" || record?.environment === "open_field" ? record.environment : null;
  const recordHasHouse = Object.keys(record?.characteristics ?? {}).length > 0;
  const nameOf = (id: string) => cropName(locale, id, crops.find((entry) => entry.id === id)?.label);

  /** Any change makes the old answer an answer to another question. */
  const change = (patch: Partial<Form>, touched?: string) => {
    ask.current += 1;
    setBusy(false);
    setAnswer(null);
    setFailure(null);
    setForm((now) => ({ ...now, ...patch }));
    setErrors((now) => {
      if (!touched || !now[touched]) return now;
      const { [touched]: _gone, ...rest } = now;
      return rest;
    });
  };
  const setValue = (id: string, value: string) => change({ values: { ...form.values, [id]: value } }, id);

  const open = (next: Goal) => {
    setGoal(next);
    change({ crop: form.crop || (next === "monitor_existing_crop" ? growing ?? "" : "") });
    setErrors({});
    setStep("details");
  };

  const pickEnvironment = (next: Environment) => {
    setEnvironment(next);
    // The soil stays the same soil. A growth stage or an inside reading does not carry over.
    change({ stage: "", period: "", climate: false,
             values: Object.fromEntries(Object.entries(form.values).filter(([id]) =>
               !AIR.some((entry) => entry.id === id) && id !== "outdoor")) });
  };

  const fillExample = () => {
    const inside = environment === "greenhouse";
    change({
      values: { ...form.values, ...EXAMPLE_VALUES, ...(inside
        ? { air_temperature: "24", air_humidity: "65", co2_ppm: "700", dli_mol: "20" } : { outdoor: "24" }) },
      how: { ...EXAMPLE_HOW }, month: "4",
      ...(inside ? { stage: "vegetative", period: "day" } : {}), example: true
    });
    setErrors({});
  };
  const clearAll = () => { change({ ...BLANK, crop: form.crop, house: form.house }); setErrors({}); setFilled(null); };

  const fillAir = async () => {
    const id = ask.current;
    const result = await api.observations({ farm, plot }, 24);
    if (ask.current !== id) return;
    const last = result.state === "ok" ? result.data.points[result.data.points.length - 1] : null;
    const temperature = last?.values.Tair;
    const humidity = last?.values.Rhair;
    if (!last || (typeof temperature !== "number" && typeof humidity !== "number")) { setFilled(""); return; }
    change({ values: { ...form.values,
      ...(typeof temperature === "number" ? { air_temperature: String(Number(temperature.toFixed(1))) } : {}),
      ...(typeof humidity === "number" ? { air_humidity: String(Number(humidity.toFixed(1))) } : {}) } }, "air_temperature");
    setFilled(formatDateTime(last.observedAtUtc));
  };

  const airTyped = AIR.some((entry) => (form.values[entry.id] ?? "").trim() !== "");

  /** Checks what is on screen, in the order it is on screen. */
  const check = (): Record<string, string> => {
    const found: Record<string, string> = {};
    if (!preset) return found;
    const number = (spec: NumberSpec) => {
      const value = readNumber(form.values[spec.id] ?? "");
      if (value === null) return;
      if (Number.isNaN(value)) found[spec.id] = t("guide.notNumber");
      else if ((spec.min !== undefined && value < spec.min) || (spec.max !== undefined && value > spec.max)) {
        found[spec.id] = spec.max === undefined ? t("guide.atLeast", { min: formatNumber(spec.min!) })
          : t("guide.range", { min: formatNumber(spec.min!), max: formatNumber(spec.max) });
      }
    };
    if (preset.requiresCrop && !form.crop) found.crop = t("guide.crop.need");
    if (goal === "monitor_existing_crop" && !form.stage) found.stage = t("guide.stage.pick");
    if (preset.requiresSoil) {
      SOIL.forEach(number);
      MORE.forEach(number);
      if (SOIL.every((spec) => !(form.values[spec.id] ?? "").trim())
        && MORE.every((spec) => !(form.values[spec.id] ?? "").trim())) found.ph = t("guide.soil.need");
    }
    if (preset.environment === "open_field") number(OUTDOOR);
    if (preset.requiresGreenhouse) {
      AIR.forEach(number);
      if (preset.requiresObservations && !airTyped) found.air_temperature = t("guide.air.need");
      if (goal !== "monitor_existing_crop" && airTyped) {
        if (!form.stage) found.stage = t("guide.stage.pick");
      }
      for (const entry of GH_NUMBERS) {
        const value = form.house[entry.key];
        if (typeof value === "string" && Number.isNaN(readNumber(value))) found[`gh-${entry.key}`] = t("guide.notNumber");
      }
      if (!Object.values(form.house).some((value) => value !== "" && value !== undefined && value !== null)) {
        found["gh-ventilation_type"] = t("guide.gh.need");
      }
    }
    return found;
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!preset || busy) return;
    const found = check();
    setErrors(found);
    const order = ["crop", "stage", ...SOIL.map((entry) => entry.id), ...MORE.map((entry) => entry.id), "outdoor",
                   ...AIR.map((entry) => entry.id), "gh-ventilation_type", ...GH_NUMBERS.map((entry) => `gh-${entry.key}`)];
    const wrong = order.find((id) => found[id]);
    if (wrong) {
      window.setTimeout(() => {
        const field = document.getElementById(`g-${wrong}`);
        field?.closest("details")?.setAttribute("open", "");
        field?.focus();
      }, 0);
      return;
    }
    const read = (specs: NumberSpec[]) =>
      Object.fromEntries(specs.map((spec) => [spec.id, readNumber(form.values[spec.id] ?? "")]));
    const id = (ask.current += 1);
    setBusy(true);
    setFailure(null);
    setAnswer(null);
    const present = <T,>(entries: [string, T | null | undefined][]) =>
      Object.fromEntries(entries.filter(([, value]) => value !== null && value !== undefined && (value as unknown) !== "")) as Record<string, T>;
    const numbers = present(Object.entries({
      ...(preset.requiresSoil ? read([...SOIL, ...MORE]) : {}),
      ...(preset.environment === "open_field" ? read([OUTDOOR]) : {}),
      ...(preset.requiresGreenhouse ? read(planting ? AIR : AIR.slice(0, 2)) : {})
    }));
    // The question as it was sent, kept with its answer for the report.
    const asked: AskedJourney = {
      crop: preset.requiresCrop ? form.crop : null, stage: form.stage || null, period: form.period || null,
      month: preset.requiresSoil && form.month ? Number(form.month) : null, numbers,
      how: Object.fromEntries(Object.entries(form.how).filter(([key, value]) => value && key in numbers)),
      house: preset.requiresGreenhouse ? present(Object.entries(form.house)) : {}
    };
    const body = buildJourneyRequest({
      journey: preset.id,
      crop: preset.requiresCrop ? form.crop : null,
      stage: form.stage || null,
      period: form.period || null,
      soil: preset.requiresSoil ? read([...SOIL, ...MORE]) : null,
      measurementMethods: form.how,
      month: form.month ? Number(form.month) : null,
      airTemperatureC: preset.environment === "open_field" ? readNumber(form.values.outdoor ?? "") : null,
      greenhouse: preset.requiresGreenhouse
        ? Object.fromEntries(Object.entries(form.house).map(([key, value]) =>
          [key, GH_NUMBERS.some((entry) => entry.key === key) && typeof value === "string" ? readNumber(value) : value]))
        : null,
      observations: preset.requiresGreenhouse ? read(planting ? AIR : AIR.slice(0, 2)) : null,
      runClimateCycle: preset.requiresObservations && form.climate
    }, { farm, plot });
    const result = await api.evaluateJourney(body);
    // The reader changed something, went elsewhere or signed out while the farm was working.
    if (ask.current !== id) return;
    setBusy(false);
    if (result.state === "invalid" && / is not enabled for (open_field|greenhouse)/.test(result.detail ?? "")) {
      // The farm has no check for this crop in this kind of place: said beside the crop, in the reader's words.
      setErrors({ crop: t(inside ? "guide.crop.noneInside" : "guide.crop.noneOutside", { crop: nameOf(form.crop) }) });
      window.setTimeout(() => document.getElementById("g-crop")?.focus(), 0);
      return;
    }
    if (result.state !== "ok") { setFailure(result); return; }
    setAnswer({ data: result.data, example: form.example });
    // The report is a document about an answer that already happened, so the entry says which
    // user, which plot, which question and which moment, and the report prints it only for them.
    rememberJourney(result.data, {
      actorId: actor, farm, plot, scenario: preset.scenario, savedAt: new Date().toISOString(),
      ...(form.example ? { example: true } : {}), asked
    });
    setStep("answer");
  };

  if (!loaded) return <><h1>{t("guide.title")}</h1><StatePanel kind="loading" /></>;

  if (step === "choose") {
    const showTypes = changing || !known;
    return (
      <section className="first guide-first">
        <div>
          <p className="step">{t("guide.step", { step: formatNumber(1) })}</p>
          <h1 ref={heading} tabIndex={-1}>{t("guide.title")}</h1>
          <p className="welcome-lede">{t("guide.lede")}</p>

          <h2 id="where">{t("guide.where")}</h2>
          {showTypes ? (
            <>
              {!known ? <p>{t("guide.unknown", { place })}</p> : null}
              <div className="types" role="group" aria-labelledby="where">
                {(["open_field", "greenhouse"] as const).map((entry) => {
                  const IconComponent = entry === "greenhouse" ? Icons.house : Icons.field;
                  return (
                    <button key={entry} type="button" aria-pressed={environment === entry} onClick={() => pickEnvironment(entry)}>
                      <IconComponent size={24} />{t(`today.env.${entry}` as const)}
                    </button>
                  );
                })}
              </div>
              {known && environment !== known ? <p className="small">{t("guide.differs")}</p> : null}
            </>
          ) : (
            <p className="known">
              {environment === "greenhouse" ? <Icons.house size={24} /> : <Icons.field size={24} />}
              <span>{t("guide.known", { place, type: t(`today.env.${known}` as MessageKey) })}</span>
              <button type="button" className="link" onClick={() => setChanging(true)}>{t("guide.change")}</button>
            </p>
          )}

          <h2 id="what">{t("guide.what")}</h2>
          {environment ? (
            <ul className="places" aria-labelledby="what">
              {GOALS.map((entry) => {
                const IconComponent = Icons[entry.icon];
                return (
                  <li key={entry.id}>
                    <button type="button" onClick={() => open(entry.id)}>
                      <IconComponent size={28} />
                      <span><strong>{t(`guide.${entry.key}` as const)}</strong>
                        <span>{t(`guide.${entry.key}.body` as const)}</span></span>
                      <span className="flip"><Icons.arrow size={20} /></span>
                    </button>
                  </li>
                );
              })}
            </ul>
          ) : <p>{t("guide.what.first")}</p>}
          {unread ? <FailurePanel failure={unread} onRetry={() => setRound((value) => value + 1)} /> : null}
        </div>
        <SceneStage view={environment === "greenhouse" ? "house" : environment === "open_field" ? "field" : "hero"}
                    label={t(environment === "greenhouse" ? "scene.label.house" : environment === "open_field" ? "scene.label.field" : "scene.label.farm")} className="first-scene" />
      </section>
    );
  }

  const top = (title: string, back: ReactNode) => (
    <header className="guide-head">
      {back}
      <p className="step">{t("guide.step", { step: formatNumber(step === "answer" ? 3 : 2) })}</p>
      <h1 ref={heading} tabIndex={-1}>{title}</h1>
      <p className="small">{t("guide.for", { place, type: t(`today.env.${environment!}` as const) })}</p>
    </header>
  );
  const backTo = (label: string, to: Step) => (
    <button type="button" className="link back" onClick={() => setStep(to)}>
      <Icons.chevronStart size={18} />{label}
    </button>
  );

  if (step === "answer" && answer) {
    return (
      <div className="guide">
        <Answer answer={answer.data} goal={goal} crop={form.crop} nameOf={nameOf}
                undeclared={SOIL.some((spec) => (form.values[spec.id] ?? "").trim() && !form.how[spec.id])}
                head={(title) => top(title, backTo(t("answer.back"), "details"))}
                example={answer.example}
                onCheck={(id) => { setGoal("plant_selected_crop"); change({ crop: id }); setStep("details"); }}
                onEdit={() => setStep("details")}
                onFind={() => { setGoal("recommend_crop"); change({}); setStep("details"); }} />
        {note.trim() ? <section className="block"><h2>{t("journeys.note.kept")}</h2><p>{note.trim()}</p></section> : null}
        <div className="guide-end">
          <Button onClick={() => { change({}); setStep("choose"); }}>{t("answer.new")}</Button>
          <Button onClick={() => navigate("/reports")}>{t("answer.report")}</Button>
          <p className="small">{t("answer.reportNote")}</p>
        </div>
      </div>
    );
  }

  const numberField = (spec: NumberSpec, extra?: ReactNode) => {
    const id = `g-${spec.id}`;
    const error = errors[spec.id];
    return (
      <div className="ask" key={spec.id}>
        <label htmlFor={id}>{t(spec.label)}</label>
        <span className="with-unit">
          <input id={id} className="input" inputMode="decimal" autoComplete="off" value={form.values[spec.id] ?? ""}
                 aria-invalid={error ? true : undefined}
                 aria-describedby={[`${id}-unit`, spec.hint ? `${id}-hint` : "", error ? `${id}-error` : ""].filter(Boolean).join(" ")}
                 onChange={(event) => setValue(spec.id, event.target.value)}
                 onBlur={() => { const now = check()[spec.id]; if (now && (form.values[spec.id] ?? "").trim()) setErrors((old) => ({ ...old, [spec.id]: now })); }} />
          <span id={`${id}-unit`} className="unit"><bdi>{spec.unit}</bdi></span>
        </span>
        {spec.hint ? <span id={`${id}-hint`} className="hint">{t(spec.hint)}</span> : null}
        {error ? <span id={`${id}-error`} className="field-error">{error}</span> : null}
        {extra}
      </div>
    );
  };
  const choice = (id: string, label: string, value: string, onChange: (value: string) => void,
                  options: [string, string][], empty: string | null) => (
    <div className="ask" key={id}>
      <label htmlFor={`g-${id}`}>{label}</label>
      <select id={`g-${id}`} className="input" value={value} aria-invalid={errors[id] ? true : undefined}
              aria-describedby={errors[id] ? `g-${id}-error` : undefined}
              onChange={(event) => onChange(event.target.value)}>
        {empty !== null ? <option value="">{empty}</option> : null}
        {options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}
      </select>
      {errors[id] ? <span id={`g-${id}-error`} className="field-error">{errors[id]}</span> : null}
    </div>
  );
  const inside = environment === "greenhouse";
  const months = Array.from({ length: 12 }, (_, index) => [String(index + 1),
    new Intl.DateTimeFormat(INTL_LOCALE[locale], { month: "long", timeZone: "UTC" }).format(Date.UTC(2024, index, 15))] as [string, string]);
  const stages = (list: readonly (typeof STAGES)[number][]) =>
    list.map((entry) => [entry, t(`journeys.stage.${entry}` as const)] as [string, string]);

  const airFields = (
    <fieldset>
      <legend>{t("guide.air")}</legend>
      <p className="small">{t(planting ? "guide.air.body" : "guide.air.monitor")}</p>
      {!planting ? (
        <p className="inline">
          <Button size="sm" onClick={() => void fillAir()}>{t("guide.air.fill")}</Button>
          <span className="small" role="status">{filled === "" ? t("guide.air.noSensor")
            : filled ? t("guide.air.filled", { when: filled }) : null}</span>
        </p>
      ) : null}
      <div className="asks">
        {(planting ? AIR : AIR.slice(0, 2)).map((spec) => numberField(spec))}
        {planting ? (
          <>
            {choice("stage", t("guide.stage.gh"), form.stage, (value) => change({ stage: value }, "stage"),
                    stages(AIR_STAGES), t("guide.stage.pick"))}
            {choice("period", t("guide.period"), form.period, (value) => change({ period: value }),
                    [["day", t("guide.period.day")], ["night", t("guide.period.night")]], t("guide.how.unknown"))}
          </>
        ) : null}
      </div>
    </fieldset>
  );

  return (
    <form className="guide" onSubmit={submit} noValidate>
      {top(t(`guide.details.${goalKey}` as const), backTo(t("guide.back"), "choose"))}

      {preset?.requiresSoil ? (form.example ? (
        <p className="notice notice--info" role="status">
          <Icons.flask size={18} />
          <span>{t("guide.example.on")}{" "}
            <button type="button" className="link" onClick={clearAll}>{t("guide.example.clear")}</button></span>
        </p>
      ) : (
        <p><Button size="sm" onClick={fillExample}><Icons.flask size={18} />{t("guide.example")}</Button></p>
      )) : null}

      {preset?.requiresCrop ? (
        <fieldset>
          <legend>{t("guide.crop")}</legend>
          <div className="asks">
            {choice("crop", t("guide.crop.pick"), form.crop, (value) => change({ crop: value }, "crop"),
                    crops.filter((entry) => entry.enabled).map((entry) => [entry.id, nameOf(entry.id)] as [string, string])
                      .sort((a, b) => a[1].localeCompare(b[1], locale)), t("guide.crop.pick"))}
            {!planting ? choice("stage", t("guide.stage"), form.stage, (value) => change({ stage: value }, "stage"),
                                stages(STAGES), t("guide.stage.pick")) : null}
          </div>
          {growing && !planting ? <p className="small">{t("guide.crop.recorded", { crop: nameOf(growing) })}</p> : null}
        </fieldset>
      ) : null}

      {preset?.requiresSoil ? (
        <>
          <fieldset>
            <legend>{t("guide.soil")}</legend>
            <p className="small">{t("guide.soil.body")}</p>
            <div className="asks asks--soil">
              {SOIL.map((spec) => numberField(spec, (
                <span className="how">
                  <label htmlFor={`g-how-${spec.id}`}>{t("guide.how")}</label>
                  <select id={`g-how-${spec.id}`} className="input" value={form.how[spec.id] ?? ""}
                          aria-label={t("guide.how.for", { reading: t(spec.label) })}
                          onChange={(event) => change({ how: { ...form.how, [spec.id]: event.target.value } })}>
                    <option value="">{t("guide.how.unknown")}</option>
                    {spec.how.map(([value, label]) => <option key={value} value={value}>{t(label)}</option>)}
                  </select>
                </span>
              )))}
            </div>
            <details className="explain">
              <summary>{t("guide.more")}</summary>
              <p className="small">{t("guide.more.body")}</p>
              <div className="asks">{MORE.map((spec) => numberField(spec))}</div>
            </details>
          </fieldset>
          <fieldset>
            <legend>{t("guide.weather")}</legend>
            <p className="small">{t("guide.weather.body")}</p>
            <div className="asks">
              {choice("month", t("guide.month"), form.month, (value) => change({ month: value }), months, t("guide.month.none"))}
              {!inside ? numberField(OUTDOOR) : null}
            </div>
          </fieldset>
        </>
      ) : null}

      {!planting && !inside ? <fieldset><legend>{t("guide.weather")}</legend>
        <div className="asks">{numberField(OUTDOOR)}</div></fieldset> : null}

      {inside ? airFields : null}

      {preset?.requiresObservations ? (
        <label className="check check--big">
          <input type="checkbox" checked={form.climate} onChange={(event) => change({ climate: event.target.checked })} />
          <span><strong>{t("guide.climate")}</strong><span>{t("guide.climate.body")}</span></span>
        </label>
      ) : null}

      {inside ? (
        <details className="explain" open={!recordHasHouse || undefined}>
          <summary>{t("guide.gh")}</summary>
          <p className="small">{t(recordHasHouse ? "guide.gh.record" : "guide.gh.none")}</p>
          <div className="asks">
            <div className="ask">
              <label htmlFor="g-gh-ventilation_type">{t("journeys.gh.ventilationType")}</label>
              <input id="g-gh-ventilation_type" className="input" value={String(form.house.ventilation_type ?? "")}
                     aria-invalid={errors["gh-ventilation_type"] ? true : undefined}
                     onChange={(event) => change({ house: { ...form.house, ventilation_type: event.target.value } }, "gh-ventilation_type")} />
              {errors["gh-ventilation_type"] ? <span className="field-error">{errors["gh-ventilation_type"]}</span> : null}
            </div>
            {GH_NUMBERS.map((entry) => (
              <div className="ask" key={entry.key}>
                <label htmlFor={`g-gh-${entry.key}`}>{t(entry.label)}</label>
                <input id={`g-gh-${entry.key}`} className="input" inputMode="decimal" value={String(form.house[entry.key] ?? "")}
                       aria-invalid={errors[`gh-${entry.key}`] ? true : undefined}
                       onChange={(event) => change({ house: { ...form.house, [entry.key]: event.target.value } }, `gh-${entry.key}`)} />
                {errors[`gh-${entry.key}`] ? <span className="field-error">{errors[`gh-${entry.key}`]}</span> : null}
              </div>
            ))}
          </div>
          <div className="checks">
            {GH_FLAGS.map((entry) => (
              <label key={entry.key} className="check">
                <input type="checkbox" checked={form.house[entry.key] === true}
                       onChange={(event) => change({ house: { ...form.house, [entry.key]: event.target.checked } })} />
                {t(entry.label)}
              </label>
            ))}
          </div>
          {!recordHasHouse ? <Button size="sm" onClick={() => navigate("/setup")}>{t("guide.gh.setup")}</Button> : null}
        </details>
      ) : null}

      <details className="explain">
        <summary>{t("guide.note")}</summary>
        <div className="ask">
          <label htmlFor="g-note">{t("guide.note.hint")}</label>
          <textarea id="g-note" className="input" rows={3} value={note} onChange={(event) => setNote(event.target.value)} />
        </div>
      </details>

      {failure ? <FailurePanel failure={failure} /> : null}
      <div className="guide-ask">
        <Button variant="primary" size="lg" type="submit" disabled={busy}>
          {busy ? <span className="spinner" aria-hidden="true" /> : null}
          {busy ? t("guide.asking") : t(`guide.ask.${goalKey}` as const)}
        </Button>
        <p className="small" role="status">
          {Object.keys(errors).length ? <strong className="field-error">{t("guide.fix")}</strong>
            : busy && form.climate ? t("guide.asking.climate") : t("guide.safe")}
        </p>
      </div>
    </form>
  );
}

/** The farm's answer: what it says, why, and one thing to do next. */
function Answer({ answer, goal, crop, undeclared, example, nameOf, head, onCheck, onEdit, onFind }: {
  answer: JourneyAnswer; goal: Goal; crop: string; undeclared: boolean; example: boolean; nameOf: (id: string) => string;
  head: (title: string) => ReactNode; onCheck: (crop: string) => void; onEdit: () => void; onFind: () => void;
}) {
  const { t, locale, formatNumber } = useI18n();
  const list = answer.recommendations ?? [];
  const only = list[0] ?? null;
  const status = goal === "monitor_existing_crop" ? answer.decision : only?.status ?? answer.decision;
  const good = list.filter((entry) => entry.status === "suitable_per_available");
  const climate = answer.climate?.requested ? answer.climate : null;
  const waitsForPhoto = (answer.missing?.blocked ?? []).some((entry) => entry.status === "awaiting_leaf_image")
    || answer.decision === "monitoring_partial_without_image";

  type Tone = "good" | "care" | "stop";
  let title: string;
  let tone: Tone = "care";
  let next: string;
  let action: ReactNode;
  const button = (label: string, onClick: () => void) => (
    <Button variant="primary" size="lg" onClick={onClick}>{label}
      <span className="flip" aria-hidden="true"><Icons.arrow size={20} /></span></Button>
  );
  const edit = button(t("answer.back"), onEdit);
  const name = nameOf(crop);

  if (answer.refusals.length) {
    title = t("answer.refused"); tone = "stop"; next = t("answer.next.other"); action = edit;
  } else if (goal === "monitor_existing_crop") {
    title = t(waitsForPhoto ? "answer.monitor.photo" : /partial/.test(answer.decision) ? "answer.monitor.part" : "answer.monitor.done");
    next = waitsForPhoto ? t("answer.next.photo") : t("answer.next.other");
    action = waitsForPhoto ? button(t("answer.photo"), () => navigate("/camera")) : edit;
  } else if (goal === "recommend_crop") {
    if (good.length) {
      title = t("answer.recommend.good"); tone = "good"; next = t("answer.next.good");
      action = button(t("answer.checkCrop", { crop: nameOf(good[0]!.crop) }), () => onCheck(good[0]!.crop));
    } else {
      const partial = list.some((entry) => entry.score !== null);
      title = t(answer.decision === "insufficient_data" ? "answer.recommend.data"
        : answer.decision === "partial_assessment" && partial ? "answer.recommend.part" : "answer.recommend.none");
      next = t(undeclared ? "answer.next.methods" : answer.decision === "evaluated" ? "answer.next.adjust" : "answer.next.missing");
      action = edit;
    }
  } else {
    const verdict: Record<string, [MessageKey, Tone, MessageKey]> = {
      suitable_per_available: ["answer.plant.good", "good", "answer.next.plant"],
      needs_adjustment: ["answer.plant.adjust", "care", "answer.next.adjust"],
      critical_stress_advisory: ["answer.plant.stress", "stop", "answer.next.stress"],
      weather_exposure_risk_advisory: ["answer.plant.weather", "stop", "answer.next.adjust"],
      partial_assessment: ["answer.plant.part", "care", undeclared ? "answer.next.methods" : "answer.next.missing"]
    };
    const [titleKey, verdictTone, nextKey] = verdict[status ?? ""]
      ?? ["answer.plant.data", "care", undeclared ? "answer.next.methods" : "answer.next.missing"];
    title = t(titleKey, { crop: name }); tone = verdictTone; next = t(nextKey);
    action = status === "suitable_per_available" ? button(t("answer.setup"), () => navigate("/setup"))
      : status === "critical_stress_advisory" ? <>{edit}<Button size="lg" onClick={onFind}>{t("answer.other")}</Button></> : edit;
  }

  const reasons = answer.refusals.length ? farmSaysAll(t, locale, answer.refusals.map((entry) => entry.message))
    : goal === "plant_selected_crop" ? farmSaysAll(t, locale, only?.reasons ?? [])
      : goal === "monitor_existing_crop"
        ? farmSaysAll(t, locale, [...(answer.rules ?? []).filter((rule) => rule.evaluated !== false).flatMap((rule) => rule.reasons),
          climate?.reason, ...(answer.models ?? []).map((model) => model.note)])
        : [];
  const scores = list.map((entry) => entry.score).filter((score): score is number => score !== null);
  const tied = scores.length > 1 && scores.every((score) => score === scores[0]);
  const TitleIcon = tone === "good" ? Icons.check : tone === "stop" ? Icons.alert : Icons.info;
  const parts = (ids: string[]) => [...new Set(ids.map((id) => partName(t, id)))].join(locale === "ar" ? "، " : ", ");
  const used = (answer.rules ?? []).filter((rule) => ["evaluated", "partial_assessment", "ok", "complete"].includes(rule.status)
    || rule.evaluated === true).map((rule) => rule.rule);
  const skipped = (answer.skipped ?? []).filter((id) => partName(t, id) !== t("part.other"));
  const said = (entry: { text: string; own: boolean }) =>
    <li key={entry.text}>{entry.own ? <q lang="en" dir="ltr">{entry.text}</q> : entry.text}</li>;

  return (
    <>
      <div className="verdict" data-tone={tone}>
        <span className="verdict-icon" aria-hidden="true"><TitleIcon size={30} /></span>
        {head(title)}
        {goal === "plant_selected_crop" && only ? (
          <Score score={only.score} label={name} />
        ) : null}
      </div>

      {example ? <p className="notice notice--info"><Icons.flask size={18} />{t("guide.example.answer")}</p> : null}

      {goal === "recommend_crop" && list.length ? (
        <section className="block" aria-label={title}>
          <ol className="crops">
            {list.map((entry) => {
              const [lead, ...rest] = farmSaysAll(t, locale, entry.reasons);
              return (
                <li key={entry.crop}>
                  <div className="crop-name"><h2>{cropName(locale, entry.crop, entry.name)}</h2>
                    <span><StatusWord status={entry.status} /></span></div>
                  <Score score={entry.score} label={cropName(locale, entry.crop, entry.name)} />
                  <ul className="crop-why">{[lead, ...rest].filter((item) => item !== undefined).map(said)}</ul>
                  <Button size="sm" onClick={() => onCheck(entry.crop)}>
                    {t("answer.checkCrop", { crop: cropName(locale, entry.crop, entry.name) })}</Button>
                </li>
              );
            })}
          </ol>
          <p className="small">{tied ? `${t("answer.tie")} ` : ""}{t("answer.scoreNote")}</p>
        </section>
      ) : null}

      {reasons.length ? (
        <section className="block">
          <h2>{t("answer.why")}</h2>
          <ul className="why">{reasons.map(said)}</ul>
          {goal === "plant_selected_crop" ? <p className="small">{t("answer.scoreNote")}</p> : null}
        </section>
      ) : null}

      {climate ? (
        <section className="block">
          <h2>{t("answer.air")}</h2>
          {climate.predictionPerformed ? <ClimateReading climate={climate} />
            : climate.awaiting ? (
              <p>{t("journeys.climate.awaiting", { received: formatNumber(climate.receivedReadings ?? 0),
                                                   required: formatNumber(climate.requiredReadings ?? 0) })}</p>
            ) : <p><StatusWord status={climate.status} /></p>}
        </section>
      ) : null}

      <section className="next next--flat">
        <div className="next-text"><h2>{t("answer.next")}</h2><p>{next}</p>
          {climate?.awaiting ? <p>{t("answer.next.readings")}</p> : null}
        </div>
        <div className="next-actions">{action}</div>
      </section>

      <details className="explain">
        <summary>{t("answer.working")}</summary>
        {used.length ? <p>{t("answer.used", { list: parts(used) })}</p> : null}
        {skipped.length ? <p>{t("answer.skippedNote", { list: parts(skipped) })}</p> : null}
        <JourneyReading answer={answer} />
        {climate && !climate.predictionPerformed ? <ClimateReading climate={{ ...climate, awaiting: false }} /> : null}
      </details>
    </>
  );
}

function Score({ score, label }: { score: number | null; label: string }) {
  const { t, formatNumber } = useI18n();
  if (score === null) return <p className="score">{t("answer.noScore")}</p>;
  const said = t("answer.score", { score: formatNumber(score, { maximumFractionDigits: 1 }) });
  return (
    <div className="score">
      <span>{said}</span>
      <span className="score-bar" role="img" aria-label={`${label}: ${said}`}><i style={{ inlineSize: `${Math.max(0, Math.min(100, score))}%` }} /></span>
    </div>
  );
}
