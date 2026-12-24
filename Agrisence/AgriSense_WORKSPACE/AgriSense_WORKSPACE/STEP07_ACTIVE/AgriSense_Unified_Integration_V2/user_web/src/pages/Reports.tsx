import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import type { Failure, Result } from "../api/client";
import type { IrrigationStatusView, ObservationHistoryView } from "../api/contract";
import { JOURNEY_PRESETS } from "../api/contract";
import { useI18n } from "../i18n/I18nProvider";
import { INTL_LOCALE, alertFactKey } from "../i18n/catalogue";
import type { MessageKey } from "../i18n/catalogue";
import { cropName, leafName } from "../i18n/crops";
import { statusLabel } from "../i18n/status";
import { useSession } from "../state/Session";
import { readJourneysFor } from "../state/lastJourney";
import type { AskedJourney, KeptJourney } from "../state/lastJourney";
import { windowPosition } from "../state/windowPosition";
import { isPractice } from "../state/places";
import { dayOf, keepPeriod, periodIn, within } from "../state/period";
import { MOST_PHOTOS, alertsIn, answersIn, asInstant, gapsOf, photosCut, photosIn, plotOf, readingsIn, scopeOf, seasonsIn, seasonsOf, useRecords, wateringsCut, wateringsIn } from "../state/records";
import type { Gap, Records, Season } from "../state/records";
import { movementStage } from "../state/timeline";
import { useDuration } from "../components/Chart";
import { SeriesTable, seriesOf } from "../components/Series";
import { PeriodForm } from "../components/PeriodForm";
import { ClimateReading, JourneyReading, StatusWord } from "../components/JourneyReading";
import { Button, Icons, PageHead, StatePanel } from "../components/ui";
import { askedRows } from "../components/GuideFields";
import { CropChecks, LeftOutCrops, SoilResults, OtherCrops, hasOthers, isTied } from "../components/AnswerParts";
import { exactly } from "../i18n/number";
import { share, useScore } from "./Camera";
import { ChoosePlace } from "./Overview";

/**
 * The plot report: one document about one account, one plot, one period, one crop season at most
 * and one reading of the farm.
 *
 * It composes only what the farm answered. Everything in it was asked for the same plot in the
 * same round; a reply to an older question is dropped, and nothing can be printed until the round
 * is complete. A part that was refused or could not be read says so in the document itself, and is
 * named at its top: that is not "nothing there", and neither of them is a zero.
 *
 * The browser's own print engine makes the PDF, so Arabic is shaped and ordered by it.
 */

export const GAP_NAME: Record<Gap["part"], MessageKey> = {
  place: "reports.gap.place", seasons: "reports.gap.seasons", readings: "reports.doc.sensors", water: "reports.doc.water",
  windowA: "today.vents.a", windowB: "today.vents.b", photos: "reports.doc.captures", alerts: "reports.doc.alerts"
};
/** How long the farm may take to answer everything and the answer still be about "now". */
const NOW_MS = 120_000;

export function ReportsPage() {
  const { scope, session } = useSession();
  // No plot is guessed: an account that holds every farm says which plot the report is about.
  if (!scope?.farm || scope.farm === "*" || !scope.plot) {
    return <ChoosePlace farm={scope?.farm && scope.farm !== "*" ? scope.farm : null} />;
  }
  const actor = session?.actor.id ?? null;
  // Another account or plot is another document, and starts with nothing of this one.
  return <Report key={JSON.stringify([actor, scope.farm, scope.plot])} actor={actor} farm={scope.farm} plot={scope.plot} />;
}

function Report({ actor, farm, plot }: { actor: string | null; farm: string; plot: string }) {
  const { t } = useI18n();
  const { refresh } = useSession();
  const [period, setPeriod] = useState(() => periodIn(window.location.search));
  const [season, setSeason] = useState<string | null>(() => new URLSearchParams(window.location.search).get("season"));
  const { records, reading, again } = useRecords(JSON.stringify([actor, farm, plot, period]), farm, plot, period, () => { void refresh(); });
  useEffect(() => { keepPeriod(period, season); }, [period, season]);
  const scope = records ? scopeOf(records, season) : null;
  const [zone, setZone] = useState<string>();
  useEffect(() => { if (records) setZone(records.zone); }, [records]);

  return (
    <>
      <div className="no-print">
        <PageHead title={t("reports.title")} lede={t("reports.lede")} actions={
          <div className="inline">
            {/* The browser's print window is the only way onto paper or into a file: one control, named for both. */}
            <Button variant="primary" onClick={() => window.print()} disabled={!records || reading}>{t("reports.print")}</Button>
            <Button onClick={again} disabled={!records || reading}>{t("common.refresh")}</Button>
          </div>} />
        <p className="small">{t("reports.print.hint")}</p>
        <PeriodForm period={period} zone={zone} onChange={setPeriod}
          seasons={scope?.choices} season={scope && scope.choices.length > 1 ? scope.season?.id : season && scope?.choices.some((entry) => entry.id === season) ? season : null}
          onSeason={setSeason} />
      </div>
      {records && scope ? <Document records={records} scope={scope} actor={actor} />
        : <StatePanel kind="loading" title={t("reports.reading")} />}
    </>
  );
}

function Document({ records, scope, actor }: { records: Records; scope: ReturnType<typeof scopeOf>; actor: string | null }) {
  const { t, locale, dir, formatNumber } = useI18n();
  const score = useScore();
  const { farm, plot, zone } = records;
  const { span, season } = scope;
  const kept = useMemo(() => readJourneysFor({ actorId: actor, farm, plot }), [actor, farm, plot, records]);
  const answers = answersIn(kept, span);

  const record = records.record.state === "ok" ? records.record.data : null;
  const plotRecord = plotOf(records);
  const place = [...new Set([plotRecord?.label ?? plot, record?.label ?? farm])].join(" · ");
  const when = (value: string | number | null | undefined, time = true): string => {
    const at = asInstant(value);
    return at ? new Intl.DateTimeFormat(INTL_LOCALE[locale],
      { dateStyle: "medium", ...(time ? { timeStyle: "short" as const } : {}), timeZone: zone }).format(new Date(at)) : "—";
  };
  // The farm counts practice water by the UTC day, which can differ from the day at the farm.
  const day = (value: string | null) => (value && !Number.isNaN(Date.parse(value))
    ? new Intl.DateTimeFormat(INTL_LOCALE[locale], { dateStyle: "medium", timeZone: "UTC" }).format(new Date(value)) : "—");
  const amount = (value: number) => formatNumber(value, { maximumFractionDigits: 1 });
  const ml = (value: number | null | undefined) => (typeof value === "number"
    ? <bdi>{t("sim.fact.ml", { value: amount(value) })}</bdi> : t("dash.notReported"));

  const seasons = seasonsOf(records);
  // What stands now belongs in the document only when its period reaches the moment of reading.
  const upToNow = Date.parse(span.to) >= Date.parse(records.at) - NOW_MS;
  const last = seasons.filter((entry) => entry.to !== null).sort((one, two) => Date.parse(one.to!) - Date.parse(two.to!)).pop() ?? null;
  const alsoOpen = season ? seasonsIn(seasons, span).filter((entry) => entry.id !== season.id
    && Date.parse(entry.from) < Date.parse(span.to) && (entry.to === null || Date.parse(entry.to) > Date.parse(span.from))) : [];
  const gaps = gapsOf(records, span);
  const readTo = records.readings.state === "ok" ? records.readings.data.readTo : undefined;

  // The browser names the file, and the PDF's title, after the page. Its days are written so that every system keeps them.
  const file = t("reports.doc.file", { place, from: dayOf(Date.parse(span.from), zone), to: dayOf(Date.parse(span.to), zone) });
  useEffect(() => {
    let before: string | null = null;
    const name = () => { before ??= document.title; document.title = file; };
    const back = () => { if (before !== null) document.title = before; before = null; };
    window.addEventListener("beforeprint", name);
    window.addEventListener("afterprint", back);
    return () => { back(); window.removeEventListener("beforeprint", name); window.removeEventListener("afterprint", back); };
  }, [file]);

  /** A part shows its content only when the farm answered. A refusal and a fault are not "empty". */
  function part<T>(result: Result<T>, show: (data: T) => ReactNode): ReactNode {
    return result.state === "ok" ? show(result.data) : <Unread failure={result} />;
  }

  return (
    <>
      <p className="small no-print report-preview">{t("reports.preview")}</p>
      <article className="report" dir={dir} lang={locale}>
        <header className="report-head">
          <div>
            <h1>{t("reports.doc.title")}</h1>
            <p className="report-place"><bdi>{place}</bdi></p>
            <p><strong>{t("reports.doc.period", { from: when(span.from), to: when(span.to) })}</strong></p>
            <p><strong>{records.seasons.state !== "ok" ? <Unread failure={records.seasons} />
              : season ? t("reports.doc.season", { crop: cropName(locale, season.crop) }) : t("reports.doc.noSeason")}</strong></p>
            <p className="report-meta">{t("reports.doc.generated", { at: when(records.at) })}</p>
            <p className="report-meta">{t(records.zoneKnown ? "reports.doc.zone" : "reports.doc.deviceZone", { zone })}</p>
          </div>
          <p className="report-stamp">{t("reports.doc.prototype")}<br />{t("reports.doc.noActuation")}</p>
        </header>

        {isPractice(farm) ? <p className="report-notice"><strong>{t("reports.doc.practice")}</strong></p> : null}
        {scope.choices.length > 1 && scope.narrowed ? <p className="report-notice">{t("reports.doc.narrowed")}</p>
          : scope.narrowed ? <p className="report-notice">{t("reports.doc.narrowedOwn")}</p> : null}
        {season && !scope.narrowed && within(season.from, span) ? <p className="report-notice">{t("reports.doc.beganInside", { at: when(season.from) })}</p> : null}
        {alsoOpen.length ? <p className="report-notice">{t("reports.doc.alsoOpen", { crop: alsoOpen.map((entry) => cropName(locale, entry.crop)).join(locale === "ar" ? "، " : ", ") })}</p> : null}
        {gaps.length ? (
          <div className="report-notice report-gaps" role="status">
            <strong><Icons.alert size={16} /> {t("reports.partial")}</strong>
            <ul>{gaps.map((gap) => (
              <li key={`${gap.part}:${gap.why}`}>{gap.part === "readings" && gap.why === "cut" ? t("reports.gap.cutReadings", { part: t(GAP_NAME.readings), at: when(readTo) })
                : t(`reports.gap.${gap.why}`, { part: t(GAP_NAME[gap.part]) })}</li>
            ))}</ul>
          </div>
        ) : <p className="report-meta report-whole">{t("reports.whole")}</p>}

        <section className="report-section">
          <h2>{t("reports.doc.crop")}</h2>
          <dl className="report-facts">
            <div><dt>{t("reports.field.shelter")}</dt>
              <dd>{part(records.record, () => (plotRecord?.environment ? t(`today.env.${plotRecord.environment}` as MessageKey) : t("reports.field.undeclared")))}</dd></div>
            <div><dt>{t("reports.table.crop")}</dt>
              <dd>{part(records.seasons, () => (season ? cropName(locale, season.crop) : t(upToNow ? "reports.field.noSeason" : "reports.doc.noSeason")))}</dd></div>
            {season ? <div><dt>{t("reports.field.started")}</dt><dd>{when(season.from, false)}</dd></div> : null}
            {season?.to ? <div><dt>{t("reports.field.ended")}</dt><dd>{when(season.to, false)}</dd></div> : null}
            {!season && upToNow && last ? <div><dt>{t("reports.field.last")}</dt>
              <dd>{t("reports.field.lastValue", { crop: cropName(locale, last.crop), at: when(last.to, false) })}</dd></div> : null}
          </dl>
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.sensors")}</h2>
          {part(records.readings, (data) => <Readings history={readingsIn(data, span)} span={span} when={when} />)}
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.water")}</h2>
          {part(records.water, (data) => {
            const rows = wateringsIn(data, span);
            const cut = wateringsCut(data, span);
            const all = rows.length > 0 && !cut && rows.every((row) => typeof row.deliveredMl === "number" && typeof row.uncertainMl === "number");
            const sum = (key: "deliveredMl" | "uncertainMl") => amount(rows.reduce((total, row) => total + (row[key] ?? 0), 0));
            return (
              <>
                <p>{t("reports.water.about")}</p>
                {!upToNow ? null : data.accounting ? (
                  <>
                    <h3>{t("reports.water.today", { day: day(data.accounting.today) })}</h3>
                    <WaterBars accounting={data.accounting} ml={ml} />
                    <dl className="report-facts">
                      <div><dt>{t("reports.water.lifetime")}</dt><dd>{ml(data.accounting.deliveredLifetimeMl)}</dd></div>
                    </dl>
                  </>
                ) : <p>{t("reports.water.noTotals")}</p>}
                {data.operationsRead === false ? <p>{t("reports.water.unlisted")}</p> : rows.length ? (
                  <>
                    {cut ? <p>{t("reports.water.shown", { shown: formatNumber(rows.length), total: formatNumber(data.operationCount ?? rows.length) })}</p> : null}
                    {all ? <p>{t("reports.water.period", { recorded: sum("deliveredMl"), uncertain: sum("uncertainMl") })}</p> : null}
                    <table className="report-table">
                      <thead><tr><th>{t("reports.table.recorded")}</th><th>{t("reports.table.status")}</th><th>{t("sim.fact.asked")}</th>
                        <th>{t("sim.fact.reserved")}</th><th>{t("reports.chart.reserved")}</th><th>{t("reports.chart.delivered")}</th><th>{t("reports.chart.uncertain")}</th>
                        <th>{t("reports.table.operation")}</th></tr></thead>
                      <tbody>
                        {rows.map((row) => (
                          <tr key={row.operationId ?? row.createdAtUtc}>
                            <td>{when(row.createdAtUtc)}</td>
                            <td>{statusLabel(t, row.status)}</td>
                            <td>{ml(row.requestedMl)}</td>
                            <td>{ml(row.doseMl)}</td>
                            <td>{ml(row.reservedMl)}</td>
                            <td>{ml(row.deliveredMl)}</td>
                            <td>{ml(row.uncertainMl)}</td>
                            <td className="mono"><bdi>{row.operationId ? `…${row.operationId.slice(-8)}` : "—"}</bdi></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <p className="small">{t("reports.water.lab")} {t("reports.water.note")}</p>
                  </>
                ) : <p>{t(cut ? "history.cut.body" : "reports.table.empty")}</p>}
              </>
            );
          })}
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.air")}</h2>
          {plotRecord?.environment === "open_field" ? <p>{t("reports.air.open")}</p> : !upToNow ? <p>{t("reports.absent.windows")}</p> : (
            <>
              <p>{t("reports.air.now", { at: when(records.at) })}</p>
              <table className="report-table">
                <thead><tr><th>{t("reports.table.window")}</th><th>{t("reports.table.state")}</th>
                  <th>{t("reports.table.trusted")}</th><th>{t("reports.table.since")}</th><th>{t("reports.table.movement")}</th><th>{t("reports.table.feedback")}</th></tr></thead>
                <tbody>
                  {(["a", "b"] as const).map((id) => {
                    const result = records.windows[id];
                    const name = <th scope="row">{t(id === "a" ? "today.vents.a" : "today.vents.b")}</th>;
                    if (result.state !== "ok") return <tr key={id}>{name}<td colSpan={5}><Unread failure={result} /></td></tr>;
                    const { state, fault, activeOperation: open } = result.data;
                    return (
                      <tr key={id}>{name}
                        <td>{state ? statusLabel(t, windowPosition(state)) : t("dash.notReported")}</td>
                        <td>{state ? t(state.positionTrusted ? "common.yes" : "common.no") : t("dash.notReported")}</td>
                        <td>{when(state?.lastConfirmedAtUtc ?? state?.initializationTimestamp)}</td>
                        <td>{open ? t(`history.stage.${movementStage(open.status)}`) : t("reports.air.none")}</td>
                        <td>{fault ? statusLabel(t, fault.feedbackStatus) : t("dash.notReported")}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <p className="small">{t("reports.air.note")}</p>
            </>
          )}
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.journey")}</h2>
          {answers.length ? (
            <>
              <p>{t("reports.journey.tab")}{answers.length > 1 ? ` ${t("journeys.kept.many")}` : ""}</p>
              {answers.map((entry) => <Guide key={`${entry.answer.environment}:${entry.binding.scenario}`} kept={entry} place={place} when={when} season={season} />)}
            </>
          ) : <p>{t("reports.journey.none")}</p>}
          {kept.length > answers.length ? <p className="small">{t("reports.journey.older", { count: formatNumber(kept.length - answers.length) })}</p> : null}
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.captures")}</h2>
          {part(records.photos, (data) => {
            const rows = photosIn(data, span);
            return rows.length ? (
              <>
                <table className="report-table">
                  <thead><tr><th>{t("reports.table.recorded")}</th><th>{t("reports.table.crop")}</th><th>{t("reports.captures.check")}</th>
                    <th>{t("reports.table.label")}</th><th>{t("reports.table.operation")}</th></tr></thead>
                  <tbody>
                    {rows.map((row) => {
                      const value = share(row.confidence, row.confidenceUnit);
                      const job = `leaf.job.${row.jobState ?? "unknown"}` as MessageKey;
                      return (
                        <tr key={row.captureId}>
                          <td>{when(row.admittedAtUtc)}</td>
                          <td>{row.crop ? cropName(locale, row.crop) : t("dash.notReported")}</td>
                          <td>{t(JOBS.has(row.jobState ?? "") ? job : "leaf.job.unknown")}</td>
                          <td>{!row.label ? t("reports.captures.none") : value === null ? leafName(locale, row.label)
                            : t("reports.captures.score", { label: leafName(locale, row.label), score: score(value) })}</td>
                          <td className="mono"><bdi>{row.captureId ? `…${row.captureId.slice(-8)}` : "—"}</bdi></td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
                {rows.some((row) => row.label) ? <p className="small">{t("leaf.result.scoreMeans")}</p> : null}
              </>
            ) : <p>{t(photosCut(data, span) ? "history.cut.body" : "reports.captures.empty")}</p>;
          })}
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.alerts")}</h2>
          {part(records.alerts, (data) => {
            const rows = alertsIn(data.alerts, span);
            return rows.length ? (
              <table className="report-table">
                <thead><tr><th>{t("reports.table.kind")}</th><th>{t("reports.table.severity")}</th>
                  <th>{t("reports.table.alertState")}</th><th>{t("reports.table.raised")}</th><th>{t("reports.table.lastSeen")}</th>
                  <th>{t("reports.table.acked")}</th><th>{t("reports.table.solved")}</th></tr></thead>
                <tbody>
                  {rows.map((alert) => (
                    <tr key={alert.alertId}>
                      <td>{t(alertFactKey(alert.factKind))}</td>
                      <td>{statusLabel(t, alert.severity)}</td>
                      <td>{statusLabel(t, alert.state)}</td>
                      <td>{when(alert.firstSeenUtc)}</td>
                      <td>{when(alert.lastSeenUtc)}</td>
                      <td>{when(alert.ackedUtc)}</td>
                      <td>{when(alert.resolvedUtc)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : <p>{t("reports.alerts.empty")}</p>;
          })}
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.absent")}</h2>
          <ul className="report-limits">
            {plotRecord?.environment === "open_field" ? null : <li>{t("reports.absent.windows")}</li>}
            <li>{t("history.absent.photos", { count: formatNumber(MOST_PHOTOS) })}</li>
            <li>{t("reports.absent.answers")}</li>
          </ul>
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.limits")}</h2>
          <ul className="report-limits">
            {(["noActuation", "provisional", "unverifiedSoil", "notPermit", "noForecast"] as const)
              .map((key) => <li key={key}>{t(`reports.limit.${key}`)}</li>)}
          </ul>
        </section>

        <footer className="report-foot">{t("reports.doc.footer", { at: when(records.at) })} <bdi>{place}</bdi></footer>
      </article>
    </>
  );
}

export const JOBS = new Set(["PENDING", "CLAIMED_OR_RUNNING", "RETRY_PENDING", "SUCCEEDED", "INCONCLUSIVE", "UNAVAILABLE_OR_DEGRADED", "TERMINAL_FAILURE"]);

function Unread({ failure }: { failure: Failure }) {
  const { t } = useI18n();
  return <span className="report-unread">{t(failure.state === "denied" ? "reports.denied" : "reports.unread")}</span>;
}

/** The reader's last answer: the question first, then what the farm said, with its own date. */
function Guide({ kept, place, when, season }: {
  kept: KeptJourney; place: string;
  when: (value: string | number | null | undefined, time?: boolean) => string; season: Season | null;
}) {
  const { t, locale, formatNumber } = useI18n();
  const { answer, binding } = kept;
  const preset = JOURNEY_PRESETS.find((row) => row.environment === answer.environment && row.scenario === answer.scenario);
  const asked = binding.asked ?? null;
  const started = season && season.to === null ? season.from : null;
  return (
    <>
      <h3>{preset ? t(preset.labelKey as MessageKey) : null}</h3>
      <p>{t("reports.journey.asked", { at: when(binding.savedAt), place })} {t("journeys.kept.now")}</p>
      {binding.example ? <p><strong>{t("guide.example.answer")}</strong></p> : null}
      {asked?.crop && season?.crop && asked.crop !== season.crop ? (
        <p><strong>{t("reports.journey.notSeason", { crop: cropName(locale, asked.crop), season: cropName(locale, season.crop) })}</strong></p>
      ) : null}
      {started && Date.parse(binding.savedAt) < Date.parse(started) ? <p><strong>{t("reports.journey.before")}</strong></p> : null}
      {asked ? <Question asked={asked} when={when} /> : <p>{t("reports.journey.noInputs")}</p>}
      {answer.recommendations?.length ? (
        <>
          <table className="report-table report-answer">
            <thead><tr><th>{t("reports.table.crop")}</th><th>{t("reports.answer.result")}</th>
              <th>{t("reports.answer.score")}</th></tr></thead>
            <tbody>
              {answer.recommendations.map((entry) => (
                <tr key={entry.crop}>
                  <td>{cropName(locale, entry.crop, entry.name)}</td>
                  <td><StatusWord status={entry.status} /></td>
                  <td>{entry.score === null ? t("answer.noScore")
                    : t("answer.score", { score: formatNumber(entry.score, exactly(entry.score)) })}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="small">{answer.ranked && answer.ranked > answer.recommendations.length
            ? `${t("answer.ranked", { shown: formatNumber(answer.recommendations.length), all: formatNumber(answer.ranked) })} ` : ""}{isTied(answer) ? `${t("answer.tie")} ` : ""}{t("answer.scoreNote")}</p>
          {hasOthers(answer) ? <><h3>{t("answer.others")}</h3><OtherCrops answer={answer} /></> : null}
          {answer.recommendations.map((entry) => <CropChecks key={entry.crop} entry={entry} />)}
        </>
      ) : null}
      <SoilResults answer={answer} />
      {answer.excluded?.length ? <><h3>{t("answer.excluded")}</h3><LeftOutCrops answer={answer} /></> : null}
      {asked?.watering && answer.irrigation ? <p>{t("answer.water.none")}</p> : null}
      {answer.climate?.requested ? <ClimateReading climate={answer.climate} /> : null}
      <JourneyReading answer={answer} />
    </>
  );
}

function Question({ asked, when }: { asked: AskedJourney; when: (value: string) => string }) {
  const i18n = useI18n();
  return (
    <>
      <h4>{i18n.t("reports.journey.question")}</h4>
      <dl className="report-facts">
        {askedRows(i18n, asked, when).map((row) => (
          <div key={row.id}><dt>{row.label}</dt><dd>{row.value}{row.notes.map((note) => <span key={note} className="report-note">{note}</span>)}</dd></div>
        ))}
      </dl>
    </>
  );
}

/** The day's practice water. Three separate quantities, on one scale; an absent one has no bar. */
function WaterBars({ accounting, ml }: {
  accounting: NonNullable<IrrigationStatusView["accounting"]>; ml: (value: number | null | undefined) => ReactNode;
}) {
  const { t } = useI18n();
  const rows = [
    { key: "delivered", label: t("reports.chart.delivered"), value: accounting.deliveredTodayMl },
    { key: "uncertain", label: t("reports.chart.uncertain"), value: accounting.uncertainTodayMl },
    { key: "reserved", label: t("reports.chart.reserved"), value: accounting.reservedTodayMl }
  ];
  const max = Math.max(1, ...rows.map((row) => row.value ?? 0));
  return (
    <dl className="report-bars" aria-label={t("reports.chart.aria")}>
      {rows.map((row) => (
        <div key={row.key} data-kind={row.key}>
          <dt>{row.label}</dt>
          <dd><span className="report-bar" aria-hidden="true">
            {typeof row.value === "number" && row.value > 0 ? <svg width="100%" height="14"><rect width={`${(row.value / max) * 100}%`} height="14" rx="3" /></svg> : null}
          </span>{ml(row.value)}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Every measured value the farm accepted in the period, and how long it went without one. */
function Readings({ history, span, when }: { history: ObservationHistoryView; span: { from: string; to: string }; when: (value: string) => string }) {
  const { t, formatNumber } = useI18n();
  const duration = useDuration();
  const points = history.points;
  if (!points.length) return <p>{t("reports.sensors.empty")}</p>;
  const usual = (history.cadence ? history.cadence.intervalMinutes * 60 + history.cadence.toleranceSeconds : 600) * 1500;
  const times = points.map((point) => Date.parse(point.observedAtUtc));
  const longest = times.reduce((most, at, index) => (index ? Math.max(most, at - times[index - 1]!) : most), 0);
  return (
    <>
      {points.some((point) => point.origin === "synthetic_demo") ? <p><strong>{t("reports.sensors.synthetic")}</strong></p> : null}
      <SeriesTable series={seriesOf(points)} span={span} usual={usual} when={when} />
      <p className="small">{t("reports.sensors.caption", { count: formatNumber(points.length),
        from: when(points[0]!.observedAtUtc), to: when(points[points.length - 1]!.observedAtUtc) })} {longest > usual
        ? `${t("reports.sensors.gap", { duration: duration(longest / 1000) })} ` : ""}{t("reports.sensors.quality")}</p>
    </>
  );
}
