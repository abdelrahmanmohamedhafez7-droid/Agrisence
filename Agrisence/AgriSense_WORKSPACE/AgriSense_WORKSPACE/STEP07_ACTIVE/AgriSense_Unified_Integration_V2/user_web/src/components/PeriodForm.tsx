import { useId, useState } from "react";
import type { FormEvent } from "react";
import type { MessageKey } from "../i18n/catalogue";
import { useI18n } from "../i18n/I18nProvider";
import { INTL_LOCALE } from "../i18n/catalogue";
import { cropName } from "../i18n/crops";
import { PRESETS, dayOf, wrongDates } from "../state/period";
import type { Period } from "../state/period";
import type { Season } from "../state/records";
import { Button } from "./ui";

const DAY = 86_400_000;

/**
 * Which days a report or a history covers: a preset, or two days at the farm. Dates are asked for
 * only when both are there and make a range the farm answers, so typing never starts a reading.
 */
export function PeriodForm({ period, zone, onChange, seasons, season, onSeason }: {
  period: Period; zone: string | undefined; onChange: (period: Period) => void;
  seasons?: Season[]; season?: string | null; onSeason?: (id: string | null) => void;
}) {
  const { t, locale } = useI18n();
  const id = useId();
  const today = dayOf(Date.now(), zone);
  const [open, setOpen] = useState(period.kind === "dates");
  const [from, setFrom] = useState(period.kind === "dates" ? period.from : dayOf(Date.now() - 6 * DAY, zone));
  const [to, setTo] = useState(period.kind === "dates" ? period.to : today);
  const [wrong, setWrong] = useState<ReturnType<typeof wrongDates>>(null);

  function show(event: FormEvent) {
    event.preventDefault();
    const why = wrongDates(from, to, today);
    setWrong(why);
    if (!why) onChange({ kind: "dates", from, to });
  }
  const day = (at: string) => new Intl.DateTimeFormat(INTL_LOCALE[locale], { dateStyle: "medium", timeZone: zone }).format(new Date(at));

  return (
    <div className="period no-print">
      <div className="seg" role="group" aria-label={t("period.label")}>
        {PRESETS.map((kind) => (
          <button key={kind} type="button" aria-pressed={!open && period.kind === kind}
                  onClick={() => { setOpen(false); setWrong(null); onChange({ kind }); }}>{t(`period.${kind}` as MessageKey)}</button>
        ))}
        <button type="button" aria-pressed={open} aria-expanded={open} aria-controls={`${id}-dates`} onClick={() => setOpen(true)}>{t("period.dates")}</button>
      </div>
      <form id={`${id}-dates`} className="period-dates" hidden={!open} onSubmit={show} noValidate>
        {([["from", from, setFrom], ["to", to, setTo]] as const).map(([name, value, set]) => (
          <div className="field" key={name}>
            <label htmlFor={`${id}-${name}`}>{t(`period.${name}` as MessageKey)}</label>
            <input id={`${id}-${name}`} className="input" type="date" max={today} value={value} aria-invalid={wrong ? "true" : undefined}
                   aria-describedby={wrong ? `${id}-wrong` : undefined} onChange={(event) => { set(event.target.value); setWrong(null); }} />
          </div>
        ))}
        <Button type="submit">{t("period.show")}</Button>
        {wrong ? <p id={`${id}-wrong`} className="field-error" role="alert">{t(`period.wrong.${wrong}` as MessageKey)}</p> : null}
      </form>
      {onSeason && seasons?.length ? (
        <div className="field period-season">
          <label htmlFor={`${id}-season`}>{t("period.season")}</label>
          <select id={`${id}-season`} className="input" value={season ?? ""} onChange={(event) => onSeason(event.target.value || null)}>
            {seasons.length < 2 ? <option value="">{t("period.season.all")}</option> : null}
            {seasons.map((entry) => (
              <option key={entry.id} value={entry.id}>{entry.to
                ? t("period.season.ended", { crop: cropName(locale, entry.crop), from: day(entry.from), to: day(entry.to) })
                : t("period.season.open", { crop: cropName(locale, entry.crop), from: day(entry.from) })}</option>
            ))}
          </select>
        </div>
      ) : null}
    </div>
  );
}
