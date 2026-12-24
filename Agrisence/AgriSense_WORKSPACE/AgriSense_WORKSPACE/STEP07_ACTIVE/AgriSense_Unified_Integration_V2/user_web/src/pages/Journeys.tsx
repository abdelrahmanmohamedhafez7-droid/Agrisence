import { useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import { useFarmZone } from "../state/farmZone";
import type { CropOption, CropSessionView, JourneyAnswer, JourneyId, PlotRecordView } from "../api/contract";
import type { MessageKey } from "../i18n/catalogue";
import { cropName } from "../i18n/crops";
import { farmSaysAll, fieldName, partName } from "../i18n/farmWords";
import { exactly, isAmbiguous, readNumber } from "../i18n/number";
import { buildJourneyRequest, presetFor, usableHouseNumber } from "../api/journeys";
import type { WateringQuestion } from "../api/journeys";
import { useI18n } from "../i18n/I18nProvider";
import { useSession } from "../state/Session";
import { rememberJourney } from "../state/lastJourney";
import type { AskedJourney, AskedSource } from "../state/lastJourney";
import { navigate } from "../app/router";
import { Button, FailurePanel, Icons, StatePanel } from "../components/ui";
import { ClimateReading, JourneyReading, STATUS_LABEL, StatusWord } from "../components/JourneyReading";
import { CropChecks, LeftOutCrops, SoilResults, plainReasons, OtherCrops, hasOthers, isTied } from "../components/AnswerParts";
import { answerOf } from "../components/Watering";
import { AIR, GH_FLAGS, GH_NUMBERS, MORE, OUTDOOR, SOIL, SOIL_TYPES, WATER, WATER_LIMITS, askedRows, mediumName, monthName, sourceText } from "../components/GuideFields";
import type { NumberSpec } from "../components/GuideFields";
import { SceneStage } from "../scene/SceneStage";
import { ChoosePlace } from "./Overview";

export { JourneyReading, STATUS_LABEL };

/**
 * The crop guide: the six canonical journeys, asked as two plain choices.
 *
 * Where (open field or greenhouse, from the place's record) and what (find crops, check one crop,
 * check a growing crop) name exactly one journey. Only what that journey reads is asked, in two
 * short steps, and everything that will be sent is shown before it is sent. Every input is the
 * grower's, the plot record's or a named sensor reading; an empty one is left out and never
 * guessed. The answer is the farm's: this page puts it in plain words, says why, and offers one
 * next step. An answer belongs to the inputs it was given for, so changing any removes it.
 */

type Environment = "open_field" | "greenhouse";
type Goal = "recommend_crop" | "plant_selected_crop" | "monitor_existing_crop";
type Step = "choose" | "details" | "more" | "review" | "answer";
const STEPS: Step[] = ["choose", "details", "more", "review", "answer"];

const GOALS: { id: Goal; key: "recommend" | "plant" | "monitor"; icon: keyof typeof Icons }[] = [
  { id: "recommend_crop", key: "recommend", icon: "soil" },
  { id: "plant_selected_crop", key: "plant", icon: "sprout" },
  { id: "monitor_existing_crop", key: "monitor", icon: "eye" }
];

const STAGES = ["seedling", "vegetative", "flowering", "fruiting", "harvest"] as const;
/** The stages the farm holds greenhouse air ranges for. Another one is refused with a 422. */
const AIR_STAGES = ["vegetative", "fruiting"] as const;

// A complete, valid question for a reader who has no readings at hand. It fills only what is empty,
// and every value it filled keeps saying that it is an example until the reader replaces it.
const EXAMPLE: Record<string, string> = { ph: "6.5", ec: "1500", soil_moisture: "35", soil_temperature: "24" };
const EXAMPLE_INSIDE: Record<string, string> = { air_temperature: "24", air_humidity: "65", co2_ppm: "700", dli_mol: "20" };
const EXAMPLE_HOW: Record<string, string> = {
  ph: "soil_water_1:2", ec: "saturated_paste", soil_moisture: "capacitance_calibrated", soil_temperature: "thermistor"
};
// The practice limits the watering page starts from. They are shown, and can be changed.
const PUMP: Record<string, string> = { "w-maxDailyMl": "400", "w-maxCycleMl": "300", "w-maxRunS": "300", "w-flowMlPerMin": "105" };

type Form = {
  values: Record<string, string>; how: Record<string, string>; sources: Record<string, AskedSource>;
  crop: string; stage: string; period: string; month: string; soilType: string; medium: string;
  house: Record<string, string | number | boolean>; climate: boolean; water: boolean;
};
const BLANK: Form = { values: {}, how: {}, sources: {}, crop: "", stage: "", period: "", month: "", soilType: "", medium: "",
                      house: {}, climate: false, water: false };

const without = <T,>(record: Record<string, T>, ids: string[]) =>
  Object.fromEntries(Object.entries(record).filter(([id]) => !ids.includes(id))) as Record<string, T>;

export function JourneysPage() {
  const { t } = useI18n();
  const { scope, session } = useSession();
  const [picking, setPicking] = useState(false);
  if (!scope?.farm || scope.farm === "*" || !scope.plot) {
    return <ChoosePlace farm={scope?.farm && scope.farm !== "*" ? scope.farm : null} />;
  }
  if (picking) {
    return (
      <>
        <button type="button" className="link back" onClick={() => setPicking(false)}><Icons.chevronStart size={18} />{t("guide.backToGuide")}</button>
        <ChoosePlace farm={null} onPick={() => setPicking(false)} />
      </>
    );
  }
  const actor = session?.actor.id ?? null;
  // Another account, role or plot is another question: its form and answer start empty, and a
  // reply still on its way to the old one has nowhere left to land.
  return <Guide key={JSON.stringify([actor, session?.actor.role ?? null, scope.farm, scope.plot])} actor={actor} farm={scope.farm} plot={scope.plot}
                onPlace={() => setPicking(true)} />;
}

function Guide({ actor, farm, plot, onPlace }: { actor: string | null; farm: string; plot: string; onPlace: () => void }) {
  const i18n = useI18n();
  const { t, locale, formatNumber } = i18n;
  /** The zone on the farm's record; undefined until that was read. */
  const [zone, setZone] = useState<string | null>();
  const { when } = useFarmZone(zone);
  const [step, setStep] = useState<Step>("choose");
  const [environment, setEnvironment] = useState<Environment | null>(null);
  const [goal, setGoal] = useState<Goal>("recommend_crop");
  const [form, setForm] = useState<Form>(BLANK);
  const [note, setNote] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState<{ data: JourneyAnswer; asked: AskedJourney } | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [record, setRecord] = useState<PlotRecordView | null>(null);
  const [zeros, setZeros] = useState<string[]>([]);
  const [crops, setCrops] = useState<CropOption[]>([]);
  // What the farm has in season here. `null` means it could not be read, which is not "nothing".
  const [season, setSeason] = useState<CropSessionView[] | null>(null);
  const [moved, setMoved] = useState(false);
  const [noSensor, setNoSensor] = useState(false);
  const [media, setMedia] = useState<{ medium: string; method: string }[] | "unread" | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [unread, setUnread] = useState<Failure | null>(null);
  const [round, setRound] = useState(0);
  // Counts questions. Only the reply to the newest one may be shown, and one is sent at a time.
  const ask = useRef(0);
  const sending = useRef(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const first = useRef(true);

  const activeHere = (rows: CropSessionView[]) => rows.filter((entry) =>
    entry.status === "ACTIVE" && entry.farm === farm && entry.plot === plot && entry.crop);

  useEffect(() => {
    let gone = false;
    void (async () => {
      const [farms, sessions] = await Promise.all([api.farms(), api.cropSessions({ farm, plot })]);
      if (gone) return;
      const held = farms.state === "ok" ? (farms.data.farms ?? []).find((entry) => entry.farm === farm) : undefined;
      const found = held?.plots?.find((entry) => entry.plot === plot) ?? null;
      setZone(held?.timezone ?? null);
      const kind = found?.environment === "greenhouse" || found?.environment === "open_field" ? found.environment : null;
      const options = kind ? await api.crops(kind) : null;
      if (gone) return;
      setRecord(found);
      if (kind) setEnvironment(kind);
      const house = Object.entries(found?.characteristics ?? {});
      const useless = house.filter(([key, value]) => typeof value === "number" && !usableHouseNumber(key, value)).map(([key]) => key);
      setZeros(useless);
      setForm((now) => ({ ...now, house: { ...Object.fromEntries(house.filter(([key]) => !useless.includes(key))), ...now.house } }));
      if (options?.state === "ok") setCrops(options.data.crops ?? []);
      setSeason(sessions.state === "ok" && Array.isArray(sessions.data.cropSessions) ? activeHere(sessions.data.cropSessions) : null);
      setUnread(farms.state !== "ok" ? farms : options && options.state !== "ok" ? options : null);
      setLoaded(true);
    })();
    return () => { gone = true; ask.current += 1; sending.current = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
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
  const inside = environment === "greenhouse";
  const goalKey = GOALS.find((entry) => entry.id === goal)!.key;
  const known = record?.environment === "greenhouse" || record?.environment === "open_field" ? record.environment : null;
  const recordHasHouse = Object.keys(record?.characteristics ?? {}).length > 0;
  const optionOf = (id: string) => crops.find((entry) => entry.id === id) ?? null;
  const nameOf = (id: string) => cropName(locale, id, optionOf(id)?.label);
  const list = (names: string[]) => names.join(locale === "ar" ? "، " : ", ");

  // A growing crop is the farm's to name. With one in season there is nothing to choose.
  const growing = [...new Set((season ?? []).map((entry) => entry.crop!))];
  const crop = goal === "recommend_crop" ? "" : planting ? form.crop
    : growing.length === 1 ? growing[0]! : growing.includes(form.crop) ? form.crop : "";
  const unsupported = (id: string) => optionOf(id)?.supported === false || optionOf(id)?.enabled === false;
  const nothingGrowing = !planting && (growing.length === 0 || (growing.length === 1 && unsupported(growing[0]!)));
  /** The stages the farm holds inside air ranges for, for this crop when one is named. */
  const airStages = (id: string): (typeof STAGES)[number][] => {
    const own = id ? optionOf(id)?.stages : null;
    return own?.length ? STAGES.filter((entry) => own.includes(entry)) : [...AIR_STAGES];
  };

  useEffect(() => {
    if (!form.water || planting || !crop || !environment) return;
    let gone = false;
    setMedia(null);
    void Promise.all([api.irrigationProfiles(), api.cropProfile(crop, environment)]).then(([pairs, profile]) => {
      if (gone) return;
      if (pairs.state !== "ok" || profile.state !== "ok") { setMedia("unread"); return; }
      setMedia((pairs.data.profiles ?? []).flatMap((row) => (row.media && row.method && row.unit === "%VWC" && profile.data.media.includes(row.media)
        ? [{ medium: row.media, method: row.method }] : [])));
    });
    return () => { gone = true; };
  }, [form.water, planting, crop, environment, round]);

  /** Leaves whatever was asked behind: its reply belongs to a question no longer on screen. */
  const drop = () => { ask.current += 1; sending.current = false; setBusy(false); };
  /** Any change makes the old answer an answer to another question. */
  const change = (patch: Partial<Form>, touched?: string) => {
    drop();
    setAnswer(null);
    setFailure(null);
    setForm((now) => ({ ...now, ...patch }));
    setErrors((now) => (touched && now[touched] ? without(now, [touched]) : now));
  };
  const go = (to: Step) => { drop(); setErrors({}); setFailure(null); setStep(to); };

  /** A typed value is the reader's own. How an example was measured says nothing about it. */
  const setValue = (id: string, value: string) => change({
    values: { ...form.values, [id]: value },
    ...(form.sources[id] ? { sources: without(form.sources, [id]),
                             how: form.sources[id]!.kind === "example" ? without(form.how, [id]) : form.how } : {}) }, id);
  const setOwn = (id: "month" | "stage" | "period" | "soilType", value: string) =>
    change({ [id]: value, sources: without(form.sources, [id]) }, id);
  const withCrop = (id: string): Partial<Form> => ({ crop: id,
    ...(form.stage && id && !(airStages(id) as string[]).includes(form.stage) ? { stage: "", sources: without(form.sources, ["stage"]) } : {}) });

  const open = (next: Goal) => {
    // Before planting a stage describes the air readings; for a growing crop it describes the crop.
    const otherKind = (next === "monitor_existing_crop") !== !planting;
    change(otherKind || (next === "monitor_existing_crop" && step === "choose")
      ? { crop: "", stage: "", period: "", climate: false, water: false, sources: without(form.sources, ["stage", "period"]) } : {});
    setGoal(next);
    setMoved(false);
    setErrors({});
    setStep("details");
  };

  const pickEnvironment = async (next: Environment) => {
    setEnvironment(next);
    setCrops([]);
    // The soil stays the same soil. A growth stage or an inside reading does not carry over.
    const gone = [...AIR.map((entry) => entry.id), "outdoor", "stage", "period"];
    change({ crop: "", stage: "", period: "", climate: false, water: false, values: without(form.values, gone), sources: without(form.sources, gone) });
    const id = ask.current;
    const result = await api.crops(next);
    if (ask.current !== id) return;
    if (result.state === "ok") { setCrops(result.data.crops ?? []); setUnread(null); } else setUnread(result);
  };

  const fillExample = () => {
    const filled = Object.entries({ ...EXAMPLE, ...(inside ? EXAMPLE_INSIDE : { outdoor: "24" }) })
      .filter(([id]) => !(form.values[id] ?? "").trim());
    const stage = inside && !form.stage ? { stage: "vegetative" } : {};
    const month = form.month ? {} : { month: "4" };
    const period = inside && !form.period ? { period: "day" } : {};
    const ids = [...filled.map(([id]) => id), ...Object.keys({ ...stage, ...month, ...period })];
    change({
      values: { ...form.values, ...Object.fromEntries(filled) },
      how: { ...form.how, ...Object.fromEntries(filled.flatMap(([id]) => (EXAMPLE_HOW[id] ? [[id, EXAMPLE_HOW[id]]] : []))) },
      ...stage, ...month, ...period,
      sources: { ...form.sources, ...Object.fromEntries(ids.map((id) => [id, { kind: "example" } as AskedSource])) }
    });
    setErrors({});
  };
  const examples = Object.entries(form.sources).filter(([, source]) => source.kind === "example").map(([id]) => id);
  const clearExample = () => {
    change({ values: without(form.values, examples), how: without(form.how, examples), sources: without(form.sources, examples),
             ...Object.fromEntries((["stage", "period", "month"] as const).filter((id) => examples.includes(id)).map((id) => [id, ""])) });
    setErrors({});
  };

  const fillAir = async () => {
    const id = ask.current;
    const result = await api.observations({ farm, plot }, 24);
    if (ask.current !== id) return;
    const last = result.state === "ok" ? result.data.points[result.data.points.length - 1] : null;
    const found = ([["air_temperature", last?.values.Tair], ["air_humidity", last?.values.Rhair]] as const)
      .filter((entry): entry is readonly ["air_temperature" | "air_humidity", number] => typeof entry[1] === "number");
    setNoSensor(!found.length);
    if (!last || !found.length || result.state !== "ok") return;
    const source: AskedSource = { kind: "sensor", at: last.observedAtUtc, origin: last.origin, freshness: result.data.freshness?.state ?? null };
    change({ values: { ...form.values, ...Object.fromEntries(found.map(([key, value]) => [key, String(value)])) },
             sources: { ...form.sources, ...Object.fromEntries(found.map(([key]) => [key, source])) } }, "air_temperature");
  };

  const airTyped = AIR.some((entry) => (form.values[entry.id] ?? "").trim() !== "");

  const wrongNumber = (spec: NumberSpec, required = false): string | null => {
    const text = form.values[spec.id] ?? "";
    const value = readNumber(text);
    if (value === null) return required ? t("guide.notNumber") : null;
    if (Number.isNaN(value) && isAmbiguous(text)) {
      const whole = readNumber(text.replace(/[,،]/, ""))!;
      const say = (number: number) => formatNumber(number, { useGrouping: false, maximumFractionDigits: 3 });
      return t("guide.ambiguous", { small: say(whole / 1000), large: say(whole) });
    }
    if (Number.isNaN(value)) return t("guide.notNumber");
    if ((spec.min !== undefined && value < spec.min) || (spec.max !== undefined && value > spec.max)) {
      return spec.max === undefined ? t("guide.atLeast", { min: formatNumber(spec.min!) })
        : t("guide.range", { min: formatNumber(spec.min!), max: formatNumber(spec.max) });
    }
    return null;
  };

  /** Checks one step, in the order it is on screen. */
  const check = (which: Step): Record<string, string> => {
    const found: Record<string, string> = {};
    const number = (required = false) => (spec: NumberSpec) => { const wrong = wrongNumber(spec, required); if (wrong) found[spec.id] = wrong; };
    if (which === "details") {
      if (goal !== "recommend_crop") {
        if (!crop) found.crop = t("guide.crop.need");
        else if (unsupported(crop)) found.crop = t(inside ? "guide.crop.noneInside" : "guide.crop.noneOutside", { crop: nameOf(crop) });
      }
      if (!planting && !form.stage) found.stage = t("guide.stage.pick");
      if (planting) {
        SOIL.forEach(number()); MORE.forEach(number());
        if ([...SOIL, ...MORE].every((spec) => !(form.values[spec.id] ?? "").trim())) found.ph = t("guide.soil.need");
      }
    }
    if (which === "more" && planting) {
      if (!inside) number()(OUTDOOR);
      else {
        AIR.forEach(number());
        if (airTyped && !form.stage) found.stage = t("guide.stage.pick");
      }
    }
    if (which === "more" && inside) {
      for (const { key } of GH_NUMBERS) {
        const text = form.house[key];
        const value = typeof text === "string" ? readNumber(text) : null;
        if (value === null) continue;
        if (Number.isNaN(value)) found[`gh-${key}`] = t("guide.notNumber");
        else if (!usableHouseNumber(key, value)) {
          found[`gh-${key}`] = key === "roof_coverage_percent" ? t("guide.range", { min: formatNumber(0), max: formatNumber(100) }) : t("guide.above");
        }
      }
    }
    if (which === "more" && !planting) {
      const own = optionOf(crop)?.stages ?? [];
      if (inside && form.climate && own.length && !own.includes(form.stage)) {
        found.climate = t("guide.climate.stage", { crop: nameOf(crop), list: list(airStages(crop).map((entry) => t(`journeys.stage.${entry}` as const))) });
      }
      if (form.water) {
        if (!form.medium || !Array.isArray(media) || !media.some((entry) => entry.medium === form.medium)) {
          found.medium = t(media === "unread" ? "guide.water.unread" : "guide.water.pick");
        }
        [...WATER, ...WATER_LIMITS].forEach(number(true));
      }
    }
    return found;
  };

  const ORDER = ["crop", "stage", ...[...SOIL, ...MORE].map((entry) => entry.id), "outdoor", ...AIR.map((entry) => entry.id), "climate", "water", "medium",
                 ...[...WATER, ...WATER_LIMITS].map((entry) => entry.id), ...GH_NUMBERS.map((entry) => `gh-${entry.key}`)];
  const show = (found: Record<string, string>) => {
    setErrors(found);
    const wrong = ORDER.find((id) => found[id]);
    if (!wrong) return;
    window.setTimeout(() => {
      const field = document.getElementById(`g-${wrong}`);
      field?.closest("details")?.setAttribute("open", "");
      field?.focus();
    }, 0);
  };

  /** The question exactly as it will be sent. The check before sending and the report both read it. */
  const askedNow = (): AskedJourney => {
    const read = (specs: NumberSpec[]) => Object.fromEntries(specs.flatMap((spec) => {
      const value = readNumber(form.values[spec.id] ?? "");
      return value === null || Number.isNaN(value) ? [] : [[spec.id, value]];
    })) as Record<string, number>;
    const numbers = planting ? { ...read([...SOIL, ...MORE]), ...read(inside ? AIR : [OUTDOOR]) } : {};
    const stage = planting && !(inside && airTyped) ? null : form.stage || null;
    const period = planting && inside && airTyped ? form.period || null : null;
    const month = planting && form.month ? Number(form.month) : null;
    const soilType = planting ? form.soilType || null : null;
    const kept = new Set([...Object.keys(numbers), ...(stage ? ["stage"] : []), ...(period ? ["period"] : []), ...(month ? ["month"] : [])]);
    const house = !inside ? {} : Object.fromEntries(Object.entries(form.house).flatMap(([key, value]) => {
      if (value === "" || value === null || value === undefined) return [];
      if (!GH_NUMBERS.some((entry) => entry.key === key)) return [[key, value]];
      const number = typeof value === "string" ? readNumber(value) : Number(value);
      return number === null || Number.isNaN(number) ? [] : [[key, number]];
    }));
    return {
      crop: crop || null, stage, period, month, numbers, soilType, house,
      how: Object.fromEntries(Object.entries(form.how).filter(([key, value]) => value && key in numbers)),
      sources: Object.fromEntries(Object.entries(form.sources).filter(([id]) => kept.has(id))),
      climate: !planting && inside && form.climate,
      watering: !planting && form.water ? { medium: form.medium, numbers: read([...WATER, ...WATER_LIMITS]) } : null
    };
  };

  const submit = async () => {
    if (!preset || sending.current) return;
    for (const which of ["details", "more"] as const) {
      const found = check(which);
      if (Object.keys(found).length) { setStep(which); show(found); return; }
    }
    const asked = askedNow();
    const example = Object.values(asked.sources ?? {}).some((source) => source.kind === "example");
    const id = (ask.current += 1);
    sending.current = true;
    setBusy(true);
    setFailure(null);
    setAnswer(null);
    if (!planting) {
      // The season may have been changed on another screen since this page was opened.
      const now = await api.cropSessions({ farm, plot });
      if (ask.current !== id) return;
      if (now.state !== "ok") { sending.current = false; setBusy(false); setFailure(now); return; }
      const rows = activeHere(now.data.cropSessions ?? []);
      const same = (season ?? []).filter((entry) => entry.crop === crop)
        .some((entry) => rows.some((row) => row.cropSessionId === entry.cropSessionId && row.crop === crop));
      if (!same) {
        drop();
        setSeason(rows);
        setForm((form) => ({ ...form, crop: "", stage: "", climate: false, water: false, medium: "" }));
        setMoved(true);
        setStep("details");
        return;
      }
    }
    const water = asked.watering?.numbers;
    const method = Array.isArray(media) ? media.find((entry) => entry.medium === form.medium)?.method : null;
    const body = buildJourneyRequest({
      journey: preset.id, crop: asked.crop, stage: asked.stage, period: asked.period, month: asked.month,
      soil: planting ? Object.fromEntries([...SOIL, ...MORE].map((spec) => [spec.id, asked.numbers[spec.id] ?? null])) : null,
      measurementMethods: asked.how, soilType: asked.soilType, example,
      airTemperatureC: asked.numbers.outdoor ?? null,
      greenhouse: inside ? asked.house : null,
      observations: Object.fromEntries(AIR.map((spec) => [spec.id, asked.numbers[spec.id]])),
      observedAt: Object.fromEntries(Object.entries(asked.sources ?? {}).flatMap(([key, source]) => (source.kind === "sensor" ? [[key, source.at]] : []))),
      runClimateCycle: asked.climate,
      watering: water && method ? { medium: form.medium, moistureMethod: method,
        ...Object.fromEntries(Object.entries(water).map(([key, value]) => [key.slice(2), value])) } as WateringQuestion : null
    }, { farm, plot });
    const result = await api.evaluateJourney(body);
    // The reader changed something, went elsewhere or signed out while the farm was working.
    if (ask.current !== id) return;
    sending.current = false;
    setBusy(false);
    if (result.state === "invalid" && / is not enabled for (open_field|greenhouse)/.test(result.detail ?? "")) {
      // The farm has no check for this crop in this kind of place: said beside the crop, in the reader's words.
      setStep("details");
      show({ crop: t(inside ? "guide.crop.noneInside" : "guide.crop.noneOutside", { crop: nameOf(crop) }) });
      return;
    }
    if (result.state !== "ok") { setFailure(result); return; }
    setAnswer({ data: result.data, asked });
    // The report is a document about an answer that already happened, so the entry says which
    // user, which plot, which question and which moment, and the report prints it only for them.
    rememberJourney(result.data, {
      actorId: actor, farm, plot, scenario: preset.scenario, savedAt: new Date().toISOString(),
      ...(example ? { example: true } : {}), asked
    });
    setStep("answer");
  };
  const forward = (event: FormEvent) => {
    event.preventDefault();
    if (step === "review") { void submit(); return; }
    const found = check(step);
    if (Object.keys(found).length) { show(found); return; }
    go(step === "details" ? "more" : "review");
  };

  if (!loaded) return <><h1>{t("guide.title")}</h1><StatePanel kind="loading" /></>;

  if (step === "choose") {
    return (
      <section className="first guide-first">
        <div>
          <p className="step">{t("guide.step", { step: formatNumber(1) })}</p>
          <h1 ref={heading} tabIndex={-1}>{t("guide.title")}</h1>
          <p className="welcome-lede">{t("guide.lede")}</p>

          <h2 id="where">{t("guide.where")}</h2>
          <p className="known">
            {environment === "greenhouse" ? <Icons.house size={24} /> : <Icons.field size={24} />}
            <span>{known ? t("guide.known", { place, type: t(`today.env.${known}` as MessageKey) }) : t("guide.unknown", { place })}</span>
            <button type="button" className="link" onClick={onPlace}>{t("guide.changePlace")}</button>
          </p>
          {!known ? (
            <div className="types" role="group" aria-labelledby="where">
              {(["open_field", "greenhouse"] as const).map((entry) => {
                const IconComponent = entry === "greenhouse" ? Icons.house : Icons.field;
                return (
                  <button key={entry} type="button" aria-pressed={environment === entry} onClick={() => void pickEnvironment(entry)}>
                    <IconComponent size={24} />{t(`today.env.${entry}` as const)}
                  </button>
                );
              })}
            </div>
          ) : null}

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
      <p className="step">{t("guide.step", { step: formatNumber(STEPS.indexOf(step) + 1) })}</p>
      <h1 ref={heading} tabIndex={-1}>{title}</h1>
      <p className="small">{t("guide.for", { place, type: t(`today.env.${environment!}` as const) })}</p>
    </header>
  );
  const backTo = (label: string, to: Step) => (
    <button type="button" className="link back" onClick={() => go(to)}>
      <Icons.chevronStart size={18} />{label}
    </button>
  );

  if (step === "answer" && answer) {
    return (
      <div className="guide">
        <Answer answer={answer.data} asked={answer.asked} goal={goal} crop={crop} nameOf={nameOf}
                leafCheck={optionOf(crop)?.leafCheck ?? null}
                undeclared={SOIL.some((spec) => spec.id in answer.asked.numbers && !answer.asked.how[spec.id])}
                head={(title) => top(title, backTo(t("answer.back"), "details"))}
                onCheck={(id) => { setGoal("plant_selected_crop"); change(withCrop(id)); setStep("details"); }}
                onEdit={() => go("details")}
                onFind={() => { setGoal("recommend_crop"); change({}); setStep("details"); }} />
        {note.trim() ? <section className="block"><h2>{t("journeys.note.kept")}</h2><p>{note.trim()}</p></section> : null}
        <div className="guide-end">
          <Button onClick={() => { change({}); setStep("choose"); }}>{t("answer.new")}</Button>
          <Button onClick={() => navigate("/reports")}>{t("answer.report")}</Button>
          {!planting && !answer.asked.watering ? <Button onClick={() => navigate("/irrigation")}>{t("answer.water.ask")}</Button> : null}
          <p className="small">{t("answer.reportNote")}</p>
        </div>
      </div>
    );
  }

  const sourceNote = (id: string) => {
    const text = sourceText(i18n, id, form.sources[id], (value) => when(value));
    return text ? <span id={`g-${id}-source`} className="source-note">{text}</span> : null;
  };
  const numberField = (spec: NumberSpec, extra?: ReactNode) => {
    const id = `g-${spec.id}`;
    const error = errors[spec.id];
    return (
      <div className="ask" key={spec.id}>
        <label htmlFor={id}>{t(spec.label)}</label>
        <span className={spec.unit ? "with-unit" : undefined}>
          <input id={id} className="input" inputMode="decimal" autoComplete="off" value={form.values[spec.id] ?? ""}
                 aria-invalid={error ? true : undefined}
                 aria-describedby={[spec.unit ? `${id}-unit` : "", spec.hint ? `${id}-hint` : "", form.sources[spec.id] ? `${id}-source` : "",
                                    error ? `${id}-error` : ""].filter(Boolean).join(" ") || undefined}
                 onChange={(event) => setValue(spec.id, event.target.value)}
                 onBlur={() => { const now = wrongNumber(spec); if (now) setErrors((old) => ({ ...old, [spec.id]: now })); }} />
          {spec.unit ? <span id={`${id}-unit`} className="unit"><bdi>{spec.unit}</bdi></span> : null}
        </span>
        {spec.hint ? <span id={`${id}-hint`} className="hint">{t(spec.hint)}</span> : null}
        {sourceNote(spec.id)}
        {error ? <span id={`${id}-error`} className="field-error">{error}</span> : null}
        {extra}
      </div>
    );
  };
  const choice = (id: string, label: string, value: string, onChange: (value: string) => void,
                  options: [string, string][], empty: string, hint?: string) => (
    <div className="ask" key={id}>
      <label htmlFor={`g-${id}`}>{label}</label>
      <select id={`g-${id}`} className="input" value={value} aria-invalid={errors[id] ? true : undefined}
              aria-describedby={[hint ? `g-${id}-hint` : "", errors[id] ? `g-${id}-error` : ""].filter(Boolean).join(" ") || undefined}
              onChange={(event) => onChange(event.target.value)}>
        <option value="">{empty}</option>
        {options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}
      </select>
      {hint ? <span id={`g-${id}-hint`} className="hint">{hint}</span> : null}
      {sourceNote(id)}
      {errors[id] ? <span id={`g-${id}-error`} className="field-error">{errors[id]}</span> : null}
    </div>
  );
  const tick = (id: string, on: boolean, title: MessageKey, body: MessageKey, onChange: (value: boolean) => void) => (
    <div>
      <label className="check check--big">
        <input id={`g-${id}`} type="checkbox" checked={on} aria-describedby={errors[id] ? `g-${id}-error` : undefined}
               onChange={(event) => onChange(event.target.checked)} />
        <span><strong>{t(title)}</strong><span>{t(body)}</span></span>
      </label>
      {errors[id] ? <span id={`g-${id}-error`} className="field-error">{errors[id]}</span> : null}
    </div>
  );
  const months = Array.from({ length: 12 }, (_, index) => [String(index + 1), monthName(locale, index + 1)] as [string, string]);
  const stages = (names: readonly (typeof STAGES)[number][]) =>
    names.map((entry) => [entry, t(`journeys.stage.${entry}` as const)] as [string, string]);
  const byName = (ids: string[]) => ids.map((id) => [id, nameOf(id)] as [string, string]).sort((a, b) => a[1].localeCompare(b[1], locale));
  const enabled = crops.filter((entry) => entry.enabled);
  const cannot = byName(enabled.filter((entry) => entry.supported === false).map((entry) => entry.id)).map(([, name]) => name);

  const cropField = goal === "recommend_crop" ? null : planting ? (
    <fieldset>
      <legend>{t("guide.crop")}</legend>
      <div className="asks">
        {choice("crop", t("guide.crop.pick"), form.crop, (value) => change(withCrop(value), "crop"),
                byName(enabled.filter((entry) => entry.supported !== false).map((entry) => entry.id)), t("guide.crop.pick"))}
      </div>
      {!crops.length ? <p className="notice notice--warn" role="status">{t("guide.crop.unread")}</p> : null}
      {cannot.length ? <p className="small">{t(inside ? "guide.crop.unsupportedInside" : "guide.crop.unsupportedOutside", { list: list(cannot) })}</p> : null}
    </fieldset>
  ) : (
    <fieldset>
      <legend>{t("guide.crop")}</legend>
      {moved ? <p className="notice notice--warn" role="alert"><Icons.alert size={18} />{t("guide.season.changed")}</p> : null}
      {season === null ? (
        <>
          <p>{t("guide.season.unread")}</p>
          <p><Button onClick={() => setRound((value) => value + 1)}>{t("common.retry")}</Button></p>
        </>
      ) : nothingGrowing ? (
        <>
          <p>{growing.length ? t(inside ? "guide.season.noneInside" : "guide.season.noneOutside", { crop: nameOf(growing[0]!) }) : t("guide.season.none")}</p>
          <p><Button variant="primary" onClick={() => navigate("/setup")}>{t("guide.gh.setup")}</Button></p>
        </>
      ) : (
        <>
          <p>{growing.length === 1 ? t("guide.season.one", { crop: nameOf(crop) }) : t("guide.season.many")}</p>
          <div className="asks">
            {growing.length > 1 ? choice("crop", t("guide.crop.pick"), crop, (value) => change({ crop: value, medium: "" }, "crop"), byName(growing), t("guide.crop.pick")) : null}
            {choice("stage", t("guide.stage"), form.stage, (value) => setOwn("stage", value), stages(STAGES), t("guide.stage.pick"))}
          </div>
        </>
      )}
    </fieldset>
  );

  const details = (
    <>
      {planting ? (examples.length ? (
        <p className="notice notice--info" role="status">
          <Icons.flask size={18} />
          <span>{t("guide.example.on")}{" "}
            <button type="button" className="link" onClick={clearExample}>{t("guide.example.clear")}</button></span>
        </p>
      ) : (
        <p><Button size="sm" onClick={fillExample}><Icons.flask size={18} />{t("guide.example")}</Button></p>
      )) : null}
      {cropField}
      {planting ? (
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
            <div className="asks">
              {choice("soilType", t("guide.soilType"), form.soilType, (value) => setOwn("soilType", value),
                      SOIL_TYPES.map((entry) => [entry, t(`texture.${entry}` as const)]), t("guide.soilType.none"), t("guide.soilType.hint"))}
              {MORE.map((spec) => numberField(spec))}
            </div>
          </details>
        </fieldset>
      ) : null}
    </>
  );

  const sensorAir = AIR.map((spec) => form.sources[spec.id]).find((source) => source?.kind === "sensor");
  const more = (
    <>
      {planting ? (
        <fieldset>
          <legend>{t("guide.weather")}</legend>
          <p className="small">{t("guide.weather.body")}</p>
          <div className="asks">
            {choice("month", t("guide.month"), form.month, (value) => setOwn("month", value), months, t("guide.month.none"))}
            {!inside ? numberField(OUTDOOR) : null}
          </div>
        </fieldset>
      ) : null}

      {planting && inside ? (
        <fieldset>
          <legend>{t("guide.air")}</legend>
          <p className="small">{t("guide.air.body")}</p>
          <p className="inline">
            <Button size="sm" onClick={() => void fillAir()}>{t("guide.air.fill")}</Button>
            <span className="small" role="status">{noSensor ? t("guide.air.noSensor") : sensorAir ? t("guide.air.old") : null}</span>
          </p>
          <div className="asks">
            {AIR.map((spec) => numberField(spec))}
            {choice("stage", t("guide.stage.gh"), form.stage, (value) => setOwn("stage", value), stages(airStages(crop)), t("guide.stage.pick"))}
            {choice("period", t("guide.period"), form.period, (value) => setOwn("period", value),
                    [["day", t("guide.period.day")], ["night", t("guide.period.night")]], t("guide.how.unknown"))}
          </div>
        </fieldset>
      ) : null}

      {!planting && inside ? tick("climate", form.climate, "guide.climate", "guide.climate.body", (climate) => change({ climate }, "climate")) : null}
      {!planting ? tick("water", form.water, "guide.water", "guide.water.body",
                        (water) => change({ water, values: water ? { ...PUMP, ...form.values } : form.values }, "water")) : null}
      {!planting && form.water ? (
        <fieldset>
          <legend>{t("answer.water")}</legend>
          {media === "unread" ? <p className="notice notice--warn" role="status">{t("guide.water.unread")}</p>
            : media?.length === 0 ? <p className="notice notice--warn" role="status">{t("irrigation.medium.none")}</p> : null}
          <div className="asks">
            {choice("medium", t("irrigation.medium"), form.medium, (medium) => change({ medium }, "medium"),
                    Array.isArray(media) ? media.map((entry) => [entry.medium, mediumName(t, entry.medium)]) : [], t("control.choose"))}
            {WATER.map((spec) => numberField(spec))}
          </div>
          <details className="explain">
            <summary>{t("guide.water.limits")}</summary>
            <p className="small">{t("guide.water.limits.body")}</p>
            <div className="asks">{WATER_LIMITS.map((spec) => numberField(spec))}</div>
          </details>
        </fieldset>
      ) : null}

      {inside && planting ? (
        <details className="explain">
          <summary>{t("guide.gh")}</summary>
          <p className="small">{t(recordHasHouse ? "guide.gh.record" : "guide.gh.none")}</p>
          <div className="asks">
            <div className="ask">
              <label htmlFor="g-gh-ventilation_type">{t("journeys.gh.ventilationType")}</label>
              <input id="g-gh-ventilation_type" className="input" value={String(form.house.ventilation_type ?? "")}
                     onChange={(event) => change({ house: { ...form.house, ventilation_type: event.target.value } })} />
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
      {inside && zeros.length ? (
        <p className="small">{t("guide.gh.zero", { list: list(zeros.map((key) => GH_NUMBERS.find((entry) => entry.key === key)).flatMap((entry) => (entry ? [t(entry.label)] : []))) })}</p>
      ) : null}
    </>
  );

  const review = () => {
    const asked = askedNow();
    const rows = askedRows(i18n, asked, (value) => when(value));
    const left = !planting ? [] : [...SOIL.map((spec) => spec.id), "month", ...(inside ? AIR.map((spec) => spec.id) : ["outdoor"])]
      .filter((id) => (id === "month" ? !asked.month : !(id in asked.numbers)));
    const mainTitle = t(planting ? "guide.review.soil" : "guide.review.crop");
    const restTitle = t(planting ? "guide.review.rest.plant" : "guide.review.rest.monitor");
    const part = (which: "main" | "rest", title: string, to: Step) => {
      const mine = rows.filter((row) => row.part === which);
      return (
        <div className="review-part">
          <h3>{title}</h3>
          <Button size="sm" onClick={() => go(to)}>{t("guide.review.change", { part: title })}</Button>
          {mine.length ? (
            <dl className="report-facts">
              {mine.map((row) => <div key={row.id}><dt>{row.label}</dt><dd>{row.value}{row.notes.map((text) => <span key={text} className="report-note">{text}</span>)}</dd></div>)}
            </dl>
          ) : <p className="small">{t("guide.review.nothing")}</p>}
        </div>
      );
    };
    return (
      <section aria-label={t("guide.review")}>
        <p>{t("guide.review.body")}</p>
        {Object.values(asked.sources ?? {}).some((source) => source.kind === "example")
          ? <p className="notice notice--info"><Icons.flask size={18} />{t("guide.review.example")}</p> : null}
        {part("main", mainTitle, "details")}
        {part("rest", restTitle, "more")}
        {left.length ? <p className="small">{t("guide.review.left", { list: list(left.map((id) => fieldName(t, id))) })}</p> : null}
        <details className="explain">
          <summary>{t("guide.note")}</summary>
          <div className="ask">
            <label htmlFor="g-note">{t("guide.note.hint")}</label>
            <textarea id="g-note" className="input" rows={3} value={note} onChange={(event) => setNote(event.target.value)} />
          </div>
        </details>
      </section>
    );
  };

  const title = step === "details" ? t(`guide.details.${goalKey}` as const)
    : step === "more" ? t(planting ? "guide.more.title.plant" : "guide.more.title.monitor") : t("guide.review");
  const blocked = step === "details" && nothingGrowing;
  return (
    <form className="guide" onSubmit={forward} noValidate>
      {top(title, backTo(t("guide.back"), STEPS[STEPS.indexOf(step) - 1]!))}
      {step === "details" ? details : step === "more" ? more : review()}
      {failure ? <FailurePanel failure={failure} /> : null}
      {blocked ? null : (
        <div className="guide-ask">
          <Button variant="primary" size="lg" type="submit" disabled={busy}>
            {busy ? <span className="spinner" aria-hidden="true" /> : null}
            {busy ? t("guide.asking") : step === "review" ? t(`guide.ask.${goalKey}` as const) : t("guide.next")}
          </Button>
          <p className="small" role="status">
            {Object.keys(errors).length ? <strong className="field-error">{t("guide.fix")}</strong>
              : busy && form.climate ? t("guide.asking.climate") : step === "more" && !planting ? t("guide.more.none") : t("guide.safe")}
          </p>
        </div>
      )}
    </form>
  );
}

/** The farm's answer: what it says, why, and one thing to do next. */
function Answer({ answer, asked, goal, crop, leafCheck, undeclared, nameOf, head, onCheck, onEdit, onFind }: {
  answer: JourneyAnswer; asked: AskedJourney; goal: Goal; crop: string; leafCheck: boolean | null; undeclared: boolean; nameOf: (id: string) => string;
  head: (title: string) => ReactNode; onCheck: (crop: string) => void; onEdit: () => void; onFind: () => void;
}) {
  const { t, locale, formatNumber } = useI18n();
  const list = answer.recommendations ?? [];
  const only = list[0] ?? null;
  const status = goal === "monitor_existing_crop" ? answer.decision : only?.status ?? answer.decision;
  const good = list.filter((entry) => entry.status === "suitable_per_available");
  const climate = answer.climate?.requested ? answer.climate : null;
  const example = Object.values(asked.sources ?? {}).some((source) => source.kind === "example");
  const watering = asked.watering && answer.irrigation ? answer.irrigation : null;
  const verdict4 = watering?.evaluated ? answerOf({ rule4: { decision: watering.decision ?? watering.status, reasons: watering.reasons } }) : null;
  const noPhotoCheck = goal === "monitor_existing_crop" && leafCheck === false;
  const waitsForPhoto = !noPhotoCheck && ((answer.missing?.blocked ?? []).some((entry) => entry.status === "awaiting_leaf_image")
    || answer.decision === "monitoring_partial_without_image");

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
    next = noPhotoCheck ? t("answer.next.noPhoto", { crop: name }) : waitsForPhoto ? t("answer.next.photo") : t("answer.next.other");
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
        ? farmSaysAll(t, locale, [...(answer.rules ?? []).filter((rule) => rule.evaluated !== false && !(watering && /rule4/.test(rule.rule))).flatMap((rule) => rule.reasons),
          climate?.awaiting || climate?.predictionPerformed ? null : climate?.reason, ...(answer.models ?? []).map((model) => model.note)])
        : [];
  const tied = isTied(answer);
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
                  <ul className="crop-why">{[lead, ...rest].filter((item) => item !== undefined).map(said)}
                    {entry.checks?.length ? <li><details className="explain"><summary>{t("answer.working")}</summary><CropChecks entry={entry} /></details></li> : null}</ul>
                  <Button size="sm" onClick={() => onCheck(entry.crop)}>
                    {t("answer.checkCrop", { crop: cropName(locale, entry.crop, entry.name) })}</Button>
                </li>
              );
            })}
          </ol>
          <p className="small">{answer.ranked && answer.ranked > list.length
            ? `${t("answer.ranked", { shown: formatNumber(list.length), all: formatNumber(answer.ranked) })} ` : ""}{tied ? `${t("answer.tie")} ` : ""}{t("answer.scoreNote")}</p>
        </section>
      ) : null}
      {goal === "recommend_crop" && hasOthers(answer)
        ? <details className="explain"><summary>{t("answer.others")}</summary><OtherCrops answer={answer} /></details> : null}
      {goal === "recommend_crop" && answer.excluded?.length
        ? <details className="explain"><summary>{t("answer.excluded")}</summary><LeftOutCrops answer={answer} /></details> : null}

      {reasons.length ? (
        <section className="block">
          <h2>{t("answer.why")}</h2>
          <ul className="why">{reasons.map(said)}</ul>
          {goal === "plant_selected_crop" ? <p className="small">{t("answer.scoreNote")}</p> : null}
        </section>
      ) : null}
      {goal === "plant_selected_crop" && only?.checks?.length ? <section className="block"><CropChecks entry={only} /></section> : null}
      <SoilResults answer={answer} />

      {watering ? (
        <section className="block">
          <h2>{t("answer.water")}</h2>
          <p><strong>{verdict4 ? t(verdict4.key) : t("answer.water.not")}</strong></p>
          <ul className="why">{plainReasons(t, locale, [...watering.reasons, ...(watering.reason ? [watering.reason] : [])]).map(said)}</ul>
          {watering.missing.length ? <p>{t("control.missing", { list: watering.missing.map((id) => fieldName(t, id)).join(" · ") })}</p> : null}
          {watering.doseMl !== null && watering.decision === "irrigate_recommended" ? <p>{t("sim.dose", { ml: formatNumber(watering.doseMl, exactly(watering.doseMl)) })}</p> : null}
          <p>{t("answer.water.none")}</p>
          <p className="small">{t("sim.provisional")}</p>
          <p><Button size="sm" onClick={() => navigate("/irrigation")}>{t("answer.water.open")}</Button></p>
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
  const said = t("answer.score", { score: formatNumber(score, exactly(score)) });
  return (
    <div className="score">
      <span>{said}</span>
      <span className="score-bar" role="img" aria-label={`${label}: ${said}`}><i style={{ inlineSize: `${Math.max(0, Math.min(100, score))}%` }} /></span>
    </div>
  );
}
