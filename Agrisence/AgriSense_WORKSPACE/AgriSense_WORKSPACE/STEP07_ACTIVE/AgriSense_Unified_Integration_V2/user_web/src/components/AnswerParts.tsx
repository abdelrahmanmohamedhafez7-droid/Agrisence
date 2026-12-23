import type { CropCheck, CropRecommendation, JourneyAnswer } from "../api/contract";
import type { MessageKey } from "../i18n/catalogue";
import { cropName } from "../i18n/crops";
import { farmSays, fieldName, withUnit } from "../i18n/farmWords";
import { exactly } from "../i18n/number";
import { useI18n } from "../i18n/I18nProvider";
import { StatusWord } from "./JourneyReading";

/** Parts of a farm answer that the crop guide and the printed report both show. */

const REASON: Record<string, MessageKey> = {
  measurement_missing: "check.notGiven", environmental_observations_missing: "check.notGiven", weather_temperature_missing: "check.notGiven",
  measurement_invalid: "check.unusable", weather_temperature_invalid: "check.unusable",
  measurement_method_not_applicable: "check.method", measurement_method_not_comparable: "check.method",
  profile_requirement_missing: "check.noRange", profile_threshold_missing: "check.noRange",
  stage_period_requirement_missing: "check.period", unknown_period: "check.period", unknown_stage: "check.period"
};

/** The comparisons behind one crop's score: the reader's number, the range, and what came of it. */
export function CropChecks({ entry }: { entry: CropRecommendation }) {
  const { t, locale } = useI18n();
  const checks = entry.checks ?? [];
  if (!checks.length) return null;
  const range = ({ field, low, high, unit }: CropCheck) => (low !== null && high !== null ? withUnit(locale, field, [low, high], unit)
    : high !== null ? t("check.upTo", { value: withUnit(locale, field, high, unit) })
      : low !== null ? t("check.from", { value: withUnit(locale, field, low, unit) }) : "—");
  return (
    <table className="report-table checks-table">
      <caption>{t("check.title", { crop: cropName(locale, entry.crop, entry.name) })}</caption>
      <thead><tr><th scope="col">{t("check.what")}</th><th scope="col">{t("check.yours")}</th><th scope="col">{t("check.range")}</th>
        <th scope="col">{t("check.result")}</th></tr></thead>
      <tbody>
        {checks.map((check) => (
          <tr key={check.field}>
            <th scope="row">{fieldName(t, check.field)}</th>
            <td>{check.value === null ? "—" : withUnit(locale, check.field, check.value, check.unit)}</td>
            <td>{range(check)}</td>
            <td>{check.reason ? (REASON[check.reason] ? t(REASON[check.reason]!) : <q lang="en" dir="ltr">{check.reason.replace(/_/g, " ")}</q>)
              : check.direction ? t(check.direction.startsWith("above") ? "check.above" : "check.below") : <StatusWord status={check.status} />}
              {check.critical && check.direction ? ` (${t("check.critical")})` : ""}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const token = (text: string) => text.toLowerCase().replace(/[ -]/g, "_");
const TEXTURE = /^(sand|loamy_sand|sandy_loam|loam|silt_loam|silt|sandy_clay_loam|clay_loam|silty_clay_loam|sandy_clay|silty_clay|clay)$/;
const DRAINAGE = /^(very_rapid|rapid|moderate_fast|moderate|moderate_slow|slow|very_slow)$/;
const RETENTION = /^(very_low|low|low_moderate|moderate|moderate_high|high|very_high)$/;

/** What the farm did with nutrients and the kind of soil. Neither is scored, and no amount is advised. */
export function SoilResults({ answer }: { answer: JourneyAnswer }) {
  const { t, locale } = useI18n();
  const { nutrition, texture } = answer;
  const names = (ids: string[]) => {
    const text = ids.map((id) => fieldName(t, id)).join(locale === "ar" ? "، " : ", ");
    return text.charAt(0).toUpperCase() + text.slice(1);
  };
  const noted = nutrition?.ineligible.map((entry) => entry.nutrient) ?? [];
  const read = nutrition?.eligible ?? [];
  const kind = texture ? token(texture.measured ?? texture.label ?? "") : "";
  const drainage = token(texture?.drainage ?? ""), retention = token(texture?.waterRetention ?? "");
  if (!noted.length && !read.length && !TEXTURE.test(kind)) return null;
  return (
    <>
      {noted.length ? <p>{t("soil.nutrients", { list: names(noted) })}</p> : null}
      {read.length ? <p>{t("soil.nutrients.used", { list: names(read) })}</p> : null}
      {TEXTURE.test(kind) ? (
        <>
          <p>{texture!.applies === "not_applicable" ? t("soil.type.na")
            : DRAINAGE.test(drainage) && RETENTION.test(retention)
              ? t("soil.type", { type: t(`texture.${kind}` as MessageKey), drainage: t(`drain.${drainage}` as MessageKey), retention: t(`hold.${retention}` as MessageKey) })
              : t("soil.type.only", { type: t(`texture.${kind}` as MessageKey) })}</p>
          <p className="small">{t("soil.type.note")}</p>
        </>
      ) : null}
    </>
  );
}

const EXCLUDED = ["crop_disabled", "unsupported_environment", "growing_medium_not_applicable"];

/** The crops the farm did not compare, and its reason for each. */
export function LeftOutCrops({ answer }: { answer: JourneyAnswer }) {
  const { t, locale } = useI18n();
  const groups = new Map<string, string[]>();
  for (const entry of answer.excluded ?? []) {
    groups.set(entry.reason, [...(groups.get(entry.reason) ?? []), cropName(locale, entry.crop, entry.name)]);
  }
  return groups.size ? (
    <ul className="why">
      {[...groups].map(([reason, crops]) => (
        <li key={reason}>{crops.join(locale === "ar" ? "، " : ", ")}: {EXCLUDED.includes(reason)
          ? t(`answer.excluded.${reason}` as MessageKey) : <q lang="en" dir="ltr">{reason.replace(/_/g, " ")}</q>}</li>
      ))}
    </ul>
  ) : null;
}

/** The crops the farm compared but did not put in its short list, with the scores it gave them. */
export function OtherCrops({ answer }: { answer: JourneyAnswer }) {
  const { t, locale, formatNumber } = useI18n();
  return answer.others?.length ? (
    <ul className="why">
      {answer.others.map((entry) => (
        <li key={entry.crop}>{cropName(locale, entry.crop, entry.name)}: {entry.score === null ? t("answer.noScore")
          : t("answer.score", { score: formatNumber(entry.score, exactly(entry.score)) })} · <StatusWord status={entry.status} /></li>
      ))}
    </ul>
  ) : null;
}

/** With nothing compared for any crop there is no list to show: the answer already says what is missing. */
export const hasOthers = (answer: JourneyAnswer) => (answer.others ?? []).some((entry) => entry.score !== null);

/** Whether another crop scored exactly what the first one did. The farm puts equal crops in name order. */
export function isTied(answer: JourneyAnswer): boolean {
  const first = answer.recommendations?.[0]?.score ?? null;
  return first !== null && [...answer.recommendations.slice(1), ...(answer.others ?? [])].some((entry) => entry.score === first);
}

/** The moisture Rule 4 compared. Its own sentence has the exact number; its summary rounds it. */
export function exactMoisture(answer: JourneyAnswer): number | null {
  for (const reason of answer.irrigation?.reasons ?? []) {
    const said = /^Moisture ([\d.]+)%/.exec(reason);
    if (said && Number.isFinite(Number(said[1]))) return Number(said[1]);
  }
  return answer.irrigation?.moisturePct ?? null;
}

export function plainReasons(t: ReturnType<typeof useI18n>["t"], locale: ReturnType<typeof useI18n>["locale"], reasons: string[]) {
  return reasons.filter((reason) => !reason.startsWith("Software-only simulation")).map((reason) => farmSays(t, locale, reason));
}
