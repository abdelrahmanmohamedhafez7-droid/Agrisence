import type { AskedJourney, AskedSource } from "../state/lastJourney";
import type { MessageKey } from "../i18n/catalogue";
import { INTL_LOCALE } from "../i18n/catalogue";
import { cropName } from "../i18n/crops";
import { exactly } from "../i18n/number";
import type { useI18n } from "../i18n/I18nProvider";

/**
 * What the crop guide asks, and how a question that was asked is written down again. The form,
 * the check before sending and the printed report all use these, so one entry reads one way.
 */

export type NumberSpec = { id: string; label: MessageKey; hint?: MessageKey; unit: string; min?: number; max?: number };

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
// The farm drops an outside temperature beyond these without scoring it, so it is said here first.
export const OUTDOOR: NumberSpec = { id: "outdoor", label: "guide.outdoor", unit: "°C", min: -50, max: 65 };
export const AIR: NumberSpec[] = [
  { id: "air_temperature", label: "guide.air.temperature", unit: "°C", min: -10, max: 60 },
  { id: "air_humidity", label: "guide.air.humidity", unit: "%RH", min: 0, max: 100 },
  { id: "co2_ppm", label: "guide.air.co2", unit: "ppm", min: 0, max: 10000 },
  { id: "dli_mol", label: "guide.air.light", hint: "guide.air.light.hint", unit: "mol/m²", min: 0 }
];


/** The numbers of an optional watering question. Their labels already carry the unit. */
export const WATER: NumberSpec[] = [
  { id: "w-moisturePct", label: "irrigation.moisture", hint: "irrigation.moisture.hint", unit: "", min: 0, max: 100 },
  { id: "w-tankLevelPct", label: "irrigation.tank", unit: "", min: 0, max: 100 },
  { id: "w-doseMl", label: "irrigation.dose", unit: "", min: 1, max: 100_000 }
];
export const WATER_LIMITS: NumberSpec[] = [
  { id: "w-maxDailyMl", label: "irrigation.maxDaily", unit: "", min: 1, max: 1_000_000 },
  { id: "w-maxCycleMl", label: "irrigation.maxCycle", unit: "", min: 1, max: 1_000_000 },
  { id: "w-maxRunS", label: "irrigation.maxRun", unit: "", min: 1, max: 86_400 },
  { id: "w-flowMlPerMin", label: "irrigation.flow", unit: "", min: 1, max: 100_000 }
];

/** The twelve soil texture classes the farm knows. */
export const SOIL_TYPES = ["sand", "loamy_sand", "sandy_loam", "loam", "silt_loam", "silt", "sandy_clay_loam", "clay_loam",
  "silty_clay_loam", "sandy_clay", "silty_clay", "clay"] as const;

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


const VENTILATION = ["ridge", "side", "roof", "fan", "none"];
type I18n = ReturnType<typeof useI18n>;

export function monthName(locale: I18n["locale"], month: number): string {
  return new Intl.DateTimeFormat(INTL_LOCALE[locale], { month: "long", timeZone: "UTC" }).format(Date.UTC(2024, month - 1, 15));
}

/** Where a value came from, when it was not typed: said beside it at the field, the check and the report. */
export function sourceText({ t }: Pick<I18n, "t">, id: string, source: AskedSource | undefined, when: (value: string) => string): string | null {
  if (!source) return null;
  if (source.kind === "example") return t([...SOIL, ...MORE].some((spec) => spec.id === id) || id === "soilType" ? "guide.source.example" : "guide.source.exampleOther");
  const age = (source.freshness ?? "UNKNOWN").toLowerCase();
  return t("guide.source.sensor", { when: when(source.at),
    age: t((["fresh", "late", "stale", "missing"].includes(age) ? `dash.state.${age}` : "dash.state.unknown") as MessageKey),
    origin: t((["field_sensor", "synthetic_demo"].includes(source.origin) ? `guide.origin.${source.origin}` : "guide.origin.unspecified") as MessageKey) });
}

export type AskedRow = { id: string; part: "main" | "rest"; label: string; value: string; notes: string[] };

/** The question, line by line, with how each number was measured and where it came from. */
export function askedRows(i18n: I18n, asked: AskedJourney, when: (value: string) => string): AskedRow[] {
  const { t, locale, formatNumber } = i18n;
  const rows: AskedRow[] = [];
  const add = (part: AskedRow["part"], id: string, label: string, value: string, note: string | null = null) =>
    rows.push({ id, part, label, value, notes: [note, sourceText(i18n, id, asked.sources?.[id], when)].filter((entry): entry is string => Boolean(entry)) });
  const planting = Object.keys(asked.numbers).some((id) => [...SOIL, ...MORE].some((spec) => spec.id === id));
  if (asked.crop) add("main", "crop", t("guide.crop"), cropName(locale, asked.crop));
  if (asked.stage) add(planting ? "rest" : "main", "stage", t(planting ? "guide.stage.gh" : "guide.stage"), t(`journeys.stage.${asked.stage}` as MessageKey));
  const number = (part: AskedRow["part"], spec: NumberSpec, value: number | undefined) => {
    if (typeof value !== "number") return;
    const how = ("how" in spec ? (spec as (typeof SOIL)[number]).how : []).find(([id]) => id === asked.how[spec.id]);
    const shown = formatNumber(value, exactly(value));
    add(part, spec.id, t(spec.label), spec.unit === "pH" || !spec.unit ? shown : `\u2066${shown} ${spec.unit}\u2069`,
      how ? t(how[1]) : "how" in spec ? t("guide.how.unknownNote") : null);
  };
  for (const spec of [...SOIL, ...MORE]) number("main", spec, asked.numbers[spec.id]);
  if (asked.soilType) add("main", "soilType", t("guide.soilType"), t(`texture.${asked.soilType}` as MessageKey));
  if (asked.month) add("rest", "month", t("guide.month"), monthName(locale, asked.month));
  for (const spec of [OUTDOOR, ...AIR]) number("rest", spec, asked.numbers[spec.id]);
  if (asked.period) add("rest", "period", t("guide.period"), t(asked.period === "night" ? "guide.period.night" : "guide.period.day"));
  for (const [key, value] of Object.entries(asked.house)) {
    const spec = [...GH_NUMBERS, ...GH_FLAGS].find((entry) => entry.key === key);
    if (typeof value === "boolean") { if (value && spec) add("rest", key, t(spec.label), t("common.yes")); continue; }
    if (key === "ventilation_type") {
      add("rest", key, t("journeys.gh.ventilationType"), VENTILATION.includes(String(value)) ? t(`setup.ventilation.${value}` as MessageKey) : String(value));
    } else if (spec) add("rest", key, t(spec.label), Number.isFinite(Number(value)) ? formatNumber(Number(value), exactly(Number(value))) : String(value));
  }
  if (asked.climate) add("rest", "climate", t("guide.review.air"), t("common.yes"));
  if (asked.watering) {
    add("rest", "medium", t("irrigation.medium"), mediumName(t, asked.watering.medium));
    for (const spec of [...WATER, ...WATER_LIMITS]) number("rest", spec, asked.watering.numbers[spec.id]);
  }
  return rows;
}

export function mediumName(t: I18n["t"], medium: string): string {
  return medium === "mineral_soil" || medium === "peat_perlite" ? t(`irrigation.medium.${medium}`) : medium.replace(/_/g, " ");
}
