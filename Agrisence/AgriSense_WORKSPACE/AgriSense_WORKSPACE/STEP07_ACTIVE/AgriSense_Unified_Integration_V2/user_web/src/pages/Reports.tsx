import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { api } from "../api/client";
import type { Failure, Result } from "../api/client";
import type {
  AlertView, CaptureHistoryView, CropSessionView, FarmRecordView, IrrigationStatusView,
  ObservationHistoryView, VentilationStatusView
} from "../api/contract";
import { JOURNEY_PRESETS } from "../api/contract";
import { useI18n } from "../i18n/I18nProvider";
import { INTL_LOCALE, alertFactKey } from "../i18n/catalogue";
import type { MessageKey } from "../i18n/catalogue";
import { cropName, leafName } from "../i18n/crops";
import { statusLabel } from "../i18n/status";
import { useSession } from "../state/Session";
import { readJourneyFor } from "../state/lastJourney";
import type { AskedJourney } from "../state/lastJourney";
import { windowPosition } from "../state/windowPosition";
import { usableZone } from "../components/Chart";
import { JourneyReading, StatusWord } from "../components/JourneyReading";
import { Button, Icons, PageHead, StatePanel } from "../components/ui";
import { AIR, GH_FLAGS, GH_NUMBERS, MORE, OUTDOOR, SOIL } from "./Journeys";
import { ChoosePlace } from "./Overview";

/**
 * The plot report: one document about one account, one plot and one reading of the farm.
 *
 * It composes only what the farm answered. Everything in it was asked for the same plot in the
 * same round; a reply to an older question is dropped, and nothing can be printed until the round
 * is complete. A part that was refused or could not be read says so: that is not "nothing there",
 * and neither of them is a zero. The farm's records and the reader's last crop answer carry their
 * own dates, because an answer from last month is not a reading of today.
 *
 * The browser's own print engine makes the PDF, so Arabic is shaped and ordered by it.
 */

const HOURS = 24;
/** One more than is shown, so the document knows whether the list goes on. */
const PHOTOS = 6;

type Read = {
  at: string;
  farm: Result<FarmRecordView | null>;
  seasons: Result<{ cropSessions: CropSessionView[] }>;
  water: Result<IrrigationStatusView>;
  windows: Record<"a" | "b", Result<VentilationStatusView>>;
  photos: Result<CaptureHistoryView>;
  readings: Result<ObservationHistoryView>;
  alerts: Result<{ alerts: AlertView[] }>;
};

/**
 * The farm's timestamps, in whatever unit it recorded them: G01 stores epoch seconds, G03 and G04
 * record ISO instants. Anything below 1e11 is seconds.
 */
function asInstant(value: string | number | null | undefined): string | null {
  if (value === null || value === undefined || value === "") return null;
  if (typeof value === "string" && /[T:-]/.test(value)) {
    const parsed = new Date(value);
    return Number.isNaN(parsed.getTime()) ? null : parsed.toISOString();
  }
  const number = Number(value);
  if (!Number.isFinite(number) || number <= 0) return null;
  return new Date(number < 1e11 ? number * 1000 : number).toISOString();
}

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
  const { t, locale, dir, formatNumber } = useI18n();
  const { refresh } = useSession();
  const [read, setRead] = useState<Read | null>(null);
  const [round, setRound] = useState(0);

  useEffect(() => {
    let gone = false;
    setRead(null);
    const place = { farm, plot };
    void Promise.all([
      api.farms(), api.cropSessions(place), api.irrigationStatus(place), api.ventilationStatus(place, "a"),
      api.ventilationStatus(place, "b"), api.captureHistory(place, PHOTOS + 1), api.observations(place, HOURS), api.alerts(place)
    ]).then(([farms, seasons, water, a, b, photos, readings, alerts]) => {
      if (gone) return;
      // The session ended while this was being read: there is no reader to write it for.
      if ([farms, seasons, water, a, b, photos, readings, alerts].some((entry) => entry.state === "unauthenticated")) {
        void refresh();
        return;
      }
      setRead({ at: new Date().toISOString(),
        farm: farms.state === "ok" ? { state: "ok", data: (farms.data.farms ?? []).find((entry) => entry.farm === farm) ?? null } : farms,
        seasons, water, windows: { a, b }, photos, readings, alerts });
    });
    return () => { gone = true; };
  }, [farm, plot, round, refresh]);

  const kept = useMemo(() => readJourneyFor({ actorId: actor, farm, plot }), [actor, farm, plot, round]);

  const head = (
    <PageHead title={t("reports.title")} lede={t("reports.lede")} actions={
      <div className="inline">
        <Button variant="primary" onClick={() => window.print()} disabled={!read}>{t("reports.print")}</Button>
        <Button onClick={() => setRound((value) => value + 1)} disabled={!read}>{t("common.refresh")}</Button>
      </div>} />
  );
  if (!read) {
    return <><div className="no-print">{head}</div><StatePanel kind="loading" title={t("reports.reading")} /></>;
  }

  const record = read.farm.state === "ok" ? read.farm.data : null;
  const plotRecord = record?.plots?.find((entry) => entry.plot === plot) ?? null;
  const place = [...new Set([plotRecord?.label ?? plot, record?.label ?? farm])].join(" · ");
  const zone = usableZone(record?.timezone);
  const when = (value: string | number | null | undefined, time = true): string => {
    const at = asInstant(value);
    return at ? new Intl.DateTimeFormat(INTL_LOCALE[locale],
      { dateStyle: "medium", ...(time ? { timeStyle: "short" as const } : {}), timeZone: zone }).format(new Date(at)) : "—";
  };
  // The farm counts practice water by the UTC day, which can differ from the day at the farm.
  const day = (value: string | null) => (value && !Number.isNaN(Date.parse(value))
    ? new Intl.DateTimeFormat(INTL_LOCALE[locale], { dateStyle: "medium", timeZone: "UTC" }).format(new Date(value)) : "—");
  const ml = (value: number | null | undefined) => (typeof value === "number"
    ? <bdi>{t("sim.fact.ml", { value: formatNumber(value, { maximumFractionDigits: 1 }) })}</bdi> : t("dash.notReported"));

  const seasons = read.seasons.state === "ok"
    ? (read.seasons.data.cropSessions ?? []).filter((entry) => entry.farm === farm && entry.plot === plot) : [];
  const active = seasons.filter((entry) => entry.status === "ACTIVE");
  const season = active[active.length - 1] ?? null;
  const last = seasons.filter((entry) => entry.status !== "ACTIVE" && entry.endedAt !== null)
    .sort((one, two) => (one.endedAt ?? 0) - (two.endedAt ?? 0)).pop() ?? null;
  const incomplete = [read.farm, read.seasons, read.water, read.photos, read.readings, read.alerts,
    ...(plotRecord?.environment === "open_field" ? [] : [read.windows.a, read.windows.b])].some((entry) => entry.state !== "ok");

  /** A part shows its content only when the farm answered. A refusal and a fault are not "empty". */
  function part<T>(result: Result<T>, show: (data: T) => ReactNode): ReactNode {
    return result.state === "ok" ? show(result.data) : <Unread failure={result} />;
  }

  return (
    <>
      <div className="no-print">
        {head}
        <p className="small">{t("reports.print.hint")}</p>
        {incomplete ? <p className="notice notice--warn" role="status"><Icons.alert size={18} />{t("reports.partial")}</p> : null}
      </div>

      <article className="report" dir={dir} lang={locale}>
        <header className="report-head">
          <div>
            <h1>{t("reports.doc.title")}</h1>
            <p className="report-place"><bdi>{place}</bdi></p>
            <p className="report-meta">{t("reports.doc.generated", { at: when(read.at) })}</p>
            {zone ? <p className="report-meta">{t("reports.doc.zone", { zone })}</p> : null}
          </div>
          <p className="report-stamp">{t("reports.doc.prototype")}<br />{t("reports.doc.noActuation")}</p>
        </header>

        <section className="report-section">
          <h2>{t("reports.doc.crop")}</h2>
          <dl className="report-facts">
            <div><dt>{t("reports.field.shelter")}</dt>
              <dd>{part(read.farm, () => (plotRecord?.environment ? t(`today.env.${plotRecord.environment}` as MessageKey) : t("reports.field.undeclared")))}</dd></div>
            <div><dt>{t("reports.field.crop")}</dt>
              <dd>{part(read.seasons, () => (season ? active.map((entry) => cropName(locale, entry.crop)).join(locale === "ar" ? "، " : ", ")
                : t("reports.field.noSeason")))}</dd></div>
            {season ? <div><dt>{t("reports.field.started")}</dt><dd>{when(season.startedAt, false)}</dd></div> : null}
            {!season && last ? <div><dt>{t("reports.field.last")}</dt>
              <dd>{t("reports.field.lastValue", { crop: cropName(locale, last.crop), at: when(last.endedAt, false) })}</dd></div> : null}
          </dl>
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.sensors")}</h2>
          {part(read.readings, (data) => (data.points?.length ? <Readings history={data} when={when} />
            : <p>{t("reports.sensors.empty")}</p>))}
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.water")}</h2>
          {part(read.water, (data) => (
            <>
              <p>{t("reports.water.about")}</p>
              {data.accounting ? (
                <>
                  <h3>{t("reports.water.today", { day: day(data.accounting.today) })}</h3>
                  <WaterBars accounting={data.accounting} ml={ml} />
                  <dl className="report-facts">
                    <div><dt>{t("reports.water.lifetime")}</dt><dd>{ml(data.accounting.deliveredLifetimeMl)}</dd></div>
                  </dl>
                </>
              ) : <p>{t("reports.water.noTotals")}</p>}
              {data.history?.length ? (
                <>
                  {data.operationCount !== null && data.operationCount > data.history.length ? (
                    <p>{t("reports.water.shown", { shown: formatNumber(data.history.length), total: formatNumber(data.operationCount) })}</p>
                  ) : null}
                  <table className="report-table">
                    <thead><tr><th>{t("reports.table.recorded")}</th><th>{t("reports.table.status")}</th><th>{t("sim.fact.asked")}</th>
                      <th>{t("sim.fact.reserved")}</th><th>{t("reports.chart.delivered")}</th><th>{t("reports.chart.uncertain")}</th>
                      <th>{t("reports.table.operation")}</th></tr></thead>
                    <tbody>
                      {data.history.map((row) => (
                        <tr key={row.operationId ?? row.createdAtUtc}>
                          <td>{when(row.createdAtUtc)}</td>
                          <td>{statusLabel(t, row.status)}</td>
                          <td>{ml(row.requestedMl)}</td>
                          <td>{ml(row.doseMl)}</td>
                          <td>{ml(row.deliveredMl)}</td>
                          <td>{ml(row.uncertainMl)}</td>
                          <td className="mono"><bdi>{row.operationId ? `…${row.operationId.slice(-8)}` : "—"}</bdi></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <p className="small">{t("reports.water.note")}</p>
                </>
              ) : <p>{t(data.operationsRead === false ? "reports.water.unlisted" : "reports.table.empty")}</p>}
            </>
          ))}
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.air")}</h2>
          {plotRecord?.environment === "open_field" ? <p>{t("reports.air.open")}</p> : (
            <>
              <table className="report-table">
                <thead><tr><th>{t("reports.table.window")}</th><th>{t("reports.table.state")}</th>
                  <th>{t("reports.table.trusted")}</th><th>{t("reports.table.feedback")}</th></tr></thead>
                <tbody>
                  {(["a", "b"] as const).map((id) => {
                    const result = read.windows[id];
                    const name = <th scope="row">{t(id === "a" ? "today.vents.a" : "today.vents.b")}</th>;
                    if (result.state !== "ok") return <tr key={id}>{name}<td colSpan={3}><Unread failure={result} /></td></tr>;
                    const { state, fault } = result.data;
                    return (
                      <tr key={id}>{name}
                        <td>{state ? statusLabel(t, windowPosition(state)) : t("dash.notReported")}</td>
                        <td>{state ? t(state.positionTrusted ? "common.yes" : "common.no") : t("dash.notReported")}</td>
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
          {kept ? <Guide kept={kept} place={place} when={when} season={season} /> : <p>{t("reports.journey.none")}</p>}
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.captures")}</h2>
          {part(read.photos, ({ captures }) => (captures?.length ? (
            <>
              {captures.length > PHOTOS ? <p>{t("reports.captures.shown", { shown: formatNumber(PHOTOS) })}</p> : null}
              <table className="report-table">
                <thead><tr><th>{t("reports.table.recorded")}</th><th>{t("reports.table.crop")}</th>
                  <th>{t("reports.table.label")}</th><th>{t("reports.table.operation")}</th></tr></thead>
                <tbody>
                  {captures.slice(0, PHOTOS).map((row) => (
                    <tr key={row.captureId}>
                      <td>{when(row.admittedAtUtc)}</td>
                      <td>{row.crop ? cropName(locale, row.crop) : t("dash.notReported")}</td>
                      <td>{row.label ? leafName(locale, row.label) : t("reports.captures.none")}</td>
                      <td className="mono"><bdi>{row.captureId ? `…${row.captureId.slice(-8)}` : "—"}</bdi></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          ) : <p>{t("reports.captures.empty")}</p>))}
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.alerts")}</h2>
          {part(read.alerts, ({ alerts }) => (alerts?.length ? (
            <table className="report-table">
              <thead><tr><th>{t("reports.table.kind")}</th><th>{t("reports.table.severity")}</th>
                <th>{t("reports.table.alertState")}</th><th>{t("reports.table.raised")}</th></tr></thead>
              <tbody>
                {alerts.map((alert) => (
                  <tr key={alert.alertId}>
                    <td>{t(alertFactKey(alert.factKind))}</td>
                    <td>{statusLabel(t, alert.severity)}</td>
                    <td>{statusLabel(t, alert.state)}</td>
                    <td>{when(alert.firstSeenUtc)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <p>{t("reports.alerts.empty")}</p>))}
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.limits")}</h2>
          <ul className="report-limits">
            {(["noActuation", "provisional", "unverifiedSoil", "notPermit", "noForecast"] as const)
              .map((key) => <li key={key}>{t(`reports.limit.${key}`)}</li>)}
          </ul>
        </section>

        <footer className="report-foot">{t("reports.doc.footer", { at: when(read.at) })} <bdi>{place}</bdi></footer>
      </article>
    </>
  );
}

function Unread({ failure }: { failure: Failure }) {
  const { t } = useI18n();
  return <span className="report-unread">{t(failure.state === "denied" ? "reports.denied" : "reports.unread")}</span>;
}

/** The reader's last answer: the question first, then what the farm said, with its own date. */
function Guide({ kept, place, when, season }: {
  kept: NonNullable<ReturnType<typeof readJourneyFor>>; place: string;
  when: (value: string | number | null | undefined, time?: boolean) => string; season: CropSessionView | null;
}) {
  const { t, locale, formatNumber } = useI18n();
  const { answer, binding } = kept;
  const preset = JOURNEY_PRESETS.find((row) => row.environment === answer.environment && row.scenario === answer.scenario);
  const asked = binding.asked ?? null;
  const started = asInstant(season?.startedAt);
  return (
    <>
      <p><strong>{preset ? t(preset.labelKey as MessageKey) : null}</strong></p>
      <p>{t("reports.journey.asked", { at: when(binding.savedAt), place })}</p>
      {binding.example ? <p><strong>{t("guide.example.answer")}</strong></p> : null}
      {asked?.crop && season?.crop && asked.crop !== season.crop ? (
        <p><strong>{t("reports.journey.notSeason", { crop: cropName(locale, asked.crop), season: cropName(locale, season.crop) })}</strong></p>
      ) : null}
      {started && Date.parse(binding.savedAt) < Date.parse(started) ? <p><strong>{t("reports.journey.before")}</strong></p> : null}
      {asked ? <Question asked={asked} /> : <p>{t("reports.journey.noInputs")}</p>}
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
                    : t("answer.score", { score: formatNumber(entry.score, { maximumFractionDigits: 1 }) })}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="small">{t("answer.scoreNote")}</p>
        </>
      ) : null}
      <JourneyReading answer={answer} />
    </>
  );
}

function Question({ asked }: { asked: AskedJourney }) {
  const { t, locale, formatNumber } = useI18n();
  const rows: [string, string, string | null][] = [];
  const add = (label: string, value: string, note: string | null = null) => rows.push([label, value, note]);
  if (asked.crop) add(t("guide.crop"), cropName(locale, asked.crop));
  if (asked.stage) add(t("guide.stage"), t(`journeys.stage.${asked.stage}` as MessageKey));
  if (asked.period) add(t("guide.period"), t(asked.period === "night" ? "guide.period.night" : "guide.period.day"));
  if (asked.month) {
    add(t("guide.month"), new Intl.DateTimeFormat(INTL_LOCALE[locale], { month: "long", timeZone: "UTC" })
      .format(Date.UTC(2024, asked.month - 1, 15)));
  }
  for (const spec of [...SOIL, ...MORE, OUTDOOR, ...AIR]) {
    const value = asked.numbers[spec.id];
    if (typeof value !== "number") continue;
    const ways = "how" in spec ? (spec as (typeof SOIL)[number]).how : [];
    const how = ways.find(([id]) => id === asked.how[spec.id]);
    add(t(spec.label), spec.unit === "pH" ? formatNumber(value) : `\u2066${formatNumber(value)} ${spec.unit}\u2069`, how ? t(how[1]) : null);
  }
  for (const [key, value] of Object.entries(asked.house)) {
    const spec = [...GH_NUMBERS, ...GH_FLAGS].find((entry) => entry.key === key);
    if (typeof value === "boolean") { if (value && spec) add(t(spec.label), t("common.yes")); continue; }
    if (key === "ventilation_type") add(t("journeys.gh.ventilationType"), ventilationType(t, String(value)));
    else if (spec) add(t(spec.label), Number.isFinite(Number(value)) ? formatNumber(Number(value)) : String(value));
  }
  return (
    <>
      <h3>{t("reports.journey.question")}</h3>
      <dl className="report-facts">
        {rows.map(([label, value, note]) => (
          <div key={label}><dt>{label}</dt><dd>{value}{note ? <span className="report-note">{note}</span> : null}</dd></div>
        ))}
      </dl>
    </>
  );
}

const VENTILATION = ["ridge", "side", "roof", "fan", "none"];
function ventilationType(t: ReturnType<typeof useI18n>["t"], value: string): string {
  return VENTILATION.includes(value) ? t(`setup.ventilation.${value}` as MessageKey) : value;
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

const LINES = [
  { feature: "Tair", label: "reports.sensors.temperature", unit: "°C", kind: "air" },
  { feature: "Rhair", label: "reports.sensors.humidity", unit: "%RH", kind: "humidity" }
] as const;

/**
 * Air temperature and humidity against the clock. The line is broken where the farm sent nothing,
 * and never drawn across a silence.
 */
function Readings({ history, when }: { history: ObservationHistoryView; when: (value: string) => string }) {
  const { t, formatNumber } = useI18n();
  const points = history.points;
  const times = points.map((point) => Date.parse(point.observedAtUtc));
  const start = history.window ? Date.parse(history.window.startUtc) : times[0]!;
  const end = history.window ? Date.parse(history.window.endUtc) : times[times.length - 1]!;
  const gap = (history.cadence ? history.cadence.intervalMinutes * 60 + history.cadence.toleranceSeconds : 600) * 1500;
  const width = 640, height = 120, pad = 8;
  const x = (at: number) => pad + ((at - start) / Math.max(1, end - start)) * (width - pad * 2);
  const drawn = LINES.map((line) => {
    const values = points.map((point) => { const value = point.values?.[line.feature]; return typeof value === "number" ? value : null; });
    const known = values.filter((value): value is number => value !== null);
    const low = Math.min(...known), high = Math.max(...known);
    const y = (value: number) => (high === low ? height / 2 : height - pad - ((value - low) / (high - low)) * (height - pad * 2));
    let path = "";
    let before: number | null = null;
    values.forEach((value, index) => {
      if (value === null) return;
      const at = times[index]!;
      const joined = before !== null && at - before <= gap;
      // A lone reading is a dot: a zero-length line with round ends.
      path += joined ? `L${x(at).toFixed(1)},${y(value).toFixed(1)} ` : `M${x(at).toFixed(1)},${y(value).toFixed(1)} h0.01 `;
      before = at;
    });
    return { ...line, known: known.length > 0, low, high, path };
  });
  return (
    <>
      {points.some((point) => point.origin === "synthetic_demo") ? <p><strong>{t("reports.sensors.synthetic")}</strong></p> : null}
      <dl className="report-facts">
        {drawn.map((line) => (
          <div key={line.feature} data-line={line.kind}><dt>{t(line.label)}</dt>
            <dd>{line.known ? t("reports.sensors.range", { low: formatNumber(line.low, { maximumFractionDigits: 1 }),
              high: formatNumber(line.high, { maximumFractionDigits: 1 }), unit: `\u2066${line.unit}\u2069` }) : t("reports.sensors.none")}</dd></div>
        ))}
      </dl>
      {drawn.some((line) => line.known) ? (
        <svg className="report-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={t("reports.sensors.aria")}>
          {drawn.map((line) => (line.known ? <path key={line.feature} data-line={line.kind} d={line.path} fill="none" /> : null))}
        </svg>
      ) : null}
      <p className="small">{t("reports.sensors.caption", { count: formatNumber(points.length),
        from: when(points[0]!.observedAtUtc), to: when(points[points.length - 1]!.observedAtUtc) })}</p>
    </>
  );
}
