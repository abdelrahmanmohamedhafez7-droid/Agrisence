/**
 * The farm's own sentences, in plain words and in the reader's language.
 *
 * The rules answer with English sentences written for an engineer. Each one this file knows is
 * restated; the restatement may drop detail (which stays under "How the farm worked this out")
 * but may not add confidence. A sentence it does not know comes back as `own: true` and is
 * shown exactly as the farm said it.
 */
import type { Locale, MessageKey } from "./catalogue";
import { INTL_LOCALE } from "./catalogue";
import { exactly } from "./number";

type Translate = (key: MessageKey, vars?: Record<string, string | number>) => string;
export type Said = { text: string; own: boolean };

const FIELDS: Record<string, MessageKey> = {
  ph: "field.ph", ec: "field.ec", soil_moisture: "field.soil_moisture",
  soil_temperature: "field.soil_temperature", nitrogen: "field.nitrogen",
  phosphorus: "field.phosphorus", potassium: "field.potassium", salinity: "field.salinity",
  tds: "field.tds", air_temperature: "field.air_temperature", air_humidity: "field.air_humidity",
  co2: "field.co2_ppm", co2_ppm: "field.co2_ppm", dli_mol: "field.dli_mol", light: "field.light",
  organic_matter: "field.organic_matter", weather_temperature: "field.weather",
  Tair: "field.air_temperature", Rhair: "field.air_humidity", outdoor: "field.weather", month: "field.month",
  weather: "field.weather", weather_temperature_c: "field.weather"
};

/** A reading's name. An unknown one is quoted rather than guessed. */
export function fieldName(t: Translate, id: string): string {
  const key = FIELDS[id];
  return key ? t(key) : `“${id.replace(/_/g, " ")}”`;
}

/** A value and its unit as one piece. The grower types EC in µS/cm; the farm answers in mS/cm. */
export function withUnit(locale: Locale, field: string, value: number | [number, number], unit: string | null): string {
  const scale = field === "ec" && unit === "mS/cm" ? 1000 : 1;
  const say = (one: number) => {
    const scaled = Number((one * scale).toPrecision(12));
    return new Intl.NumberFormat(INTL_LOCALE[locale], exactly(scaled)).format(scaled);
  };
  const number = Array.isArray(value) ? value.map(say).join("–") : say(value);
  const text = `${number}${field === "ph" || !unit ? "" : ` ${scale === 1000 ? "µS/cm" : unit}`}`;
  // In an Arabic sentence a number and its unit are one left-to-right piece.
  return locale === "ar" ? `\u2066${text}\u2069` : text;
}

/** The part of the farm behind a component id: its name, never the id. */
export function partName(t: Translate, id: string): string {
  if (/disease_model/.test(id)) return t("part.disease");
  if (/climate/.test(id)) return t("part.climate");
  const rule = /rule([1-5])/.exec(id);
  return rule ? t(`part.rule${rule[1]}` as MessageKey) : t("part.other");
}

function monthNames(locale: Locale, list: number[]): string {
  const name = new Intl.DateTimeFormat(INTL_LOCALE[locale], { month: "long", timeZone: "UTC" });
  const say = (month: number) => name.format(Date.UTC(2024, month - 1, 15));
  const runs: [number, number][] = [];
  for (const month of [...new Set(list)].sort((a, b) => a - b)) {
    const last = runs[runs.length - 1];
    if (last && month === last[1] + 1) last[1] = month;
    else runs.push([month, month]);
  }
  return runs.map(([from, to]) => (from === to ? say(from) : `${say(from)}–${say(to)}`))
    .join(locale === "ar" ? "، " : ", ");
}

const STARTS: [string, MessageKey][] = [
  ["ventilation demand persists", "say.ventStillNeeded"],
  ["inside hysteresis band", "say.ventNearOpen"],
  ["inside closed hysteresis band", "say.ventNearClosed"],
  ["inside humidity band", "say.ventNearClosed"],
  ["vent already closed", "say.ventWarmClosed"],
  ["do not ventilate for cooling: indoor", "say.ventNotCooler"],
  ["do not ventilate for cooling: outside temperature unavailable", "say.ventOutsideNeeded"],
  ["outside evidence is missing or invalid", "say.ventOutsideNeeded"],
  ["weather safety is not eligible: weather hazard state is 'adverse'", "say.ventBadWeather"],
  ["weather safety is not eligible: weather hazard state is 'unknown'", "say.ventWeatherUnknown"],
  ["weather safety is not eligible: weather safety evidence is stale", "say.ventWeatherOld"],
  ["weather safety is not eligible", "say.ventWeatherUnusable"],
  ["current position is not trusted", "say.ventPosition"],
  ["active simulated operation is past its deadline", "say.ventUnsettled"],
  ["same-scope legacy reconciliation pending", "say.ventUnsettled"],
  ["indoor temperature evidence invalid", "say.ventNoInside"],
  ["indoor humidity evidence invalid", "say.ventNoInside"],
  ["missing or invalid indoor temperature/humidity evidence", "say.ventNoInside"],
  ["required climate evidence was rejected", "say.ventNoInside"],
  ["active simulated operation in progress", "say.ventActive"],
  ["climate demand exists", "say.ventDemand"],
  ["temperature_high_with_cooler_outdoor", "say.ventCooler"],
  ["temperature_low_heat_loss", "say.ventKeepWarm"],
  ["temperature/humidity demands cleared", "say.ventCleared"],
  ["humidity demand present but", "say.ventNoDrier"],
  ["humidity_ratio_outside_lower", "say.ventDrier"],
  ["outdoor temperature evidence invalid", "say.ventNoOutside"],
  ["outdoor humidity evidence invalid", "say.ventNoOutside"],
  ["transition history missing", "say.ventNoHistory"],
  ["an active simulated operation is in progress", "say.ventActive"],
  ["reported state is", "say.ventPosition"],
  ["Crop greenhouse thresholds are provisional", "say.ventRanges"],
  ["PPFD time series is missing", "say.ventNoLight"],
  ["CO2: reading is missing", "say.ventNoCo2"],
  ["All applicable criteria are within target ranges", "say.allWithin"],
  ["Criteria outside target range", "say.outside"],
  ["No usable criteria", "say.noCriteria"],
  ["Month not declared", "say.seasonNone"],
  ["High humidity advisory", "say.humid"],
  ["Moderate weather exposure risk", "say.weatherModerate"],
  ["Critical weather exposure risk", "say.weatherCritical"],
  ["Region: farm region", "say.region"],
  ["Farm region", "say.region"],
  ["Advisory decision support; not a planting permit", "say.notPermit"],
  ["Thresholds are research-backed estimates", "say.thresholds"],
  ["Ventilation is not evaluated during pre-planting", "say.noVentBefore"],
  ["Greenhouse ventilation is not applicable to open-field", "say.noVentOpen"],
  ["The climate cycle requires six cadenced readings", "say.climateSix"],
  ["The climate cycle was not requested", "say.climateNot"],
  ["Weather screening is qualitative and not a certified", "say.weatherScreen"],
  ["Full multi-day weather suitability is NOT evaluated", "say.weatherDays"],
  ["Rule 2 advisory ranking (soil + weather", "say.basis"],
  ["Only greenhouse observations with explicit crop profile", "say.observationPolicy"],
  ["Season/region are contextual, advisory", "say.seasonRegion"],
  ["Open-field weather temperature was evaluated", "say.weatherScored"],
  ["no weather supplied", "say.noWeather"],
  ["Outdoor weather and greenhouse-capability context are advisory", "say.indoorFirst"],
  ["Submit six 5-minute readings through", "say.obsNotUsed"],
  ["Submit 6 valid five-minute readings using", "say.sixFirst"],
  ["Monitoring does not re-score crop suitability", "say.monitorWeather"],
  ["No independent irrigation block was supplied", "say.noIrrigation"],
  ["Climate cycle did not complete", "say.climateFailed"]
];

export function farmSays(t: Translate, locale: Locale, sentence: string): Said {
  const format = (value: number) =>
    new Intl.NumberFormat(INTL_LOCALE[locale], exactly(value)).format(value);
  // In an Arabic sentence a number and its unit are one left-to-right piece.
  const piece = (text: string) => (locale === "ar" ? `\u2066${text}\u2069` : text);
  const known = (text: string): Said => ({ text, own: false });

  const outside = /^(\w+) outside target: (below|above)\S* \((-?[\d.]+) (\S+), target (.+)\)$/.exec(sentence);
  if (outside) {
    const [, field, direction, value, unit, target] = outside as unknown as string[];
    // The grower typed EC in µS/cm; the rule answers in mS/cm. Same number, one unit on screen.
    const scale = field === "ec" && unit === "mS/cm" ? 1000 : 1;
    const shown = field === "ph" ? "" : ` ${scale === 1000 ? "µS/cm" : unit}`;
    const bounds = (target!.match(/-?[\d.]+/g) ?? []).map((entry) => format(Number((Number(entry) * scale).toPrecision(12))));
    if (bounds.length) {
      const name = fieldName(t, field!);
      return known(t(bounds.length > 1 ? (direction === "below" ? "say.below" : "say.above")
        : direction === "below" ? "say.below" : "say.aboveMax", {
        field: locale === "en" ? name.charAt(0).toUpperCase() + name.slice(1) : name,
        value: piece(`${format(Number((Number(value) * scale).toPrecision(12)))}${shown}`),
        target: piece(`${bounds.join("–")}${shown}`)
      }));
    }
  }

  // Rule 3 on the air inside: "temp is high (33; target 16–22 °C)".
  const air = /^(temp|rh) is (?:critical[ _])?(low|high) \((-?[\d.]+); target (-?[\d.]+)[–-](-?[\d.]+) (\S+)\)$/i.exec(sentence);
  if (air) {
    const [, field, direction, value, low, high, unit] = air as unknown as string[];
    const name = t(field!.toLowerCase() === "temp" ? "field.air_temperature" : "field.air_humidity");
    return known(t(direction === "low" ? "say.below" : "say.above", {
      field: locale === "en" ? name.charAt(0).toUpperCase() + name.slice(1) : name,
      value: piece(`${format(Number(value))} ${unit}`), target: piece(`${format(Number(low))}–${format(Number(high))} ${unit}`) }));
  }

  const coverage = /^(\d+)\/(\d+) applicable criteria evaluated/.exec(sentence);
  if (coverage) return known(t("say.coverage", { done: format(Number(coverage[1])), all: format(Number(coverage[2])) }));

  const critical = /^Critical stress constraint violated: ([\w, ]+);/.exec(sentence);
  if (critical) {
    return known(t("say.critical", { fields: critical[1]!.split(", ").map((id) => fieldName(t, id))
      .join(locale === "ar" ? "، " : ", ") }));
  }

  const months = /preferred months for this [\w ]*crop \(\[([\d, ]+)\]\)/.exec(sentence);
  if (months) {
    const list = months[1]!.split(",").map(Number);
    if (/^Season is within/.test(sentence)) {
      return known(new Set(list).size === 12 ? t("say.seasonAll")
        : t("say.seasonIn", { months: monthNames(locale, list) }));
    }
    if (/outside the declared preferred months/.test(sentence)) {
      return known(t("say.seasonOut", { months: monthNames(locale, list) }));
    }
  }

  // Rule 4 on soil water: the numbers are the farm's, the order of the sentence is ours.
  const water = sentence.startsWith("Moisture") ? (sentence.match(/[\d.]+(?=% ?(?:VWC)?)/g) ?? []) : [];
  const share = (text: string) => piece(`${format(Number(text))}%`);
  const two = (key: MessageKey) => known(t(key, { value: share(water[0]!), limit: share(water[1]!) }));
  if (water.length >= 2 && /is below start threshold/.test(sentence)) {
    // An older record can say "below" beside a number that is not. Only the two numbers are said
    // then: whether a watering was already open is the farm's to say, never read from a number.
    return two(Number(water[0]) < Number(water[1]) ? "say.waterBelow" : "say.waterPlain");
  }
  if (water.length >= 2 && /is below the target [\d.]+%, and an irrigation cycle is already open/.test(sentence)) return two("say.waterContinue");
  if (water.length >= 2 && /at or above the start threshold/.test(sentence)) return two("say.waterIdle");
  if (water.length >= 2 && /at or above the target/.test(sentence)) return two("say.waterEnough");
  if (water.length >= 2 && /at\/above stop threshold/.test(sentence)) return two("say.waterStop");
  if (water.length === 1 && /^Moisture reached target/.test(sentence)) {
    return known(t("say.waterTarget", { limit: share(water[0]!) }));
  }
  if (water.length === 1 && /^Moisture is above the start threshold/.test(sentence)) {
    return known(t("say.waterAbove", { limit: share(water[0]!) }));
  }
  if (sentence.startsWith("Software-only simulation: provisional thresholds")) return known(t("say.waterPractice"));

  const dwell = [...sentence.matchAll(/^(?:(?:minimum )?[a-z -]+ not met \(elapsed [\d.]+s < \d+s\)(?:; )?)+$/g)].length
    ? [...sentence.matchAll(/elapsed ([\d.]+)s < (\d+)s/g)].sort((a, b) => Number(b[2]) - Number(a[2]))[0] : undefined;
  if (dwell) {
    return known(t("say.windowDwell", { passed: format(Math.floor(Number(dwell[1]))), limit: format(Number(dwell[2])) }));
  }
  if (/^Daily water limit or cycle limit has been reached/.test(sentence)) return known(t("say.waterLimit"));
  if (sentence.startsWith("Moisture did not increase plausibly")) return known(t("say.waterNoRise"));
  if (sentence.startsWith("Allow the previous dose to distribute")) return known(t("say.waterWait"));
  if (sentence.startsWith("Soil moisture reading must be newer than the previous")) return known(t("say.waterNewer"));

  const start = STARTS.find(([prefix]) => sentence.startsWith(prefix));
  return start ? known(t(start[1])) : { text: sentence, own: true };
}

/** Several sentences, each said once. */
export function farmSaysAll(t: Translate, locale: Locale, sentences: (string | null | undefined)[]): Said[] {
  const said: Said[] = [];
  for (const sentence of sentences) {
    if (!sentence) continue;
    const next = farmSays(t, locale, sentence);
    if (!said.some((entry) => entry.text === next.text)) said.push(next);
  }
  return said;
}
