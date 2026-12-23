import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api } from "../api/client";
import type { Result } from "../api/client";
import type {
  AlertSummaryView, CaptureHistoryView, CaptureRequestView, CropOption, CropSessionView, FarmRecordView, FreshnessState,
  IrrigationStatusView, ObservationHistoryView, ObservationPoint, VentilationStatusView
} from "../api/contract";
import { useI18n } from "../i18n/I18nProvider";
import { cropName } from "../i18n/crops";
import { INTL_LOCALE } from "../i18n/catalogue";
import type { MessageKey } from "../i18n/catalogue";
import { statusLabel } from "../i18n/status";
import { changeOf, orderReadings, readingsOf, sourceOf } from "../state/history";
import type { Source } from "../state/history";
import { useReads } from "../state/live";
import type { Slot } from "../state/live";
import { pumpFact, pumpOpen, windowFact, windowMoving } from "../state/plotFacts";
import type { PumpFact, WindowFact } from "../state/plotFacts";
import { useSession } from "../state/Session";
import { openRequests } from "../state/photos";
import { isPractice } from "../state/places";
import { Button, FailurePanel, Icons, Pill, StatePanel } from "../components/ui";
import type { PillTone } from "../components/ui";
import { Chart, usableZone, useDuration } from "../components/Chart";
import { SceneStage } from "../scene/SceneStage";
import type { SceneStageProps } from "../scene/SceneStage";
import { navigate } from "../app/router";

/**
 * My farm today.
 *
 * Every number on this page is a row the farm's own ingestion path accepted, read back
 * through the BFF. The page leads with the place, the crop, how old the record is and one
 * thing to do next; then the numbers, one chart, and the water, windows and alerts of the same
 * place. Nothing is interpolated, a missing value is said to be missing, and a block that
 * could not be read says that instead of looking quiet.
 *
 * Everything shown belongs to one account, farm and plot. The page keeps itself current by reading
 * (see `state/live`), and it keeps three times apart: when the farm measured something, when this
 * page last managed to read it, and what the pump and the windows are doing at this moment.
 */

type WindowHours = 6 | 24 | 72 | 168;

const WINDOWS: { hours: WindowHours; key: MessageKey }[] = [
  { hours: 6, key: "dash.window.h6" },
  { hours: 24, key: "dash.window.h24" },
  { hours: 72, key: "dash.window.h72" },
  { hours: 168, key: "dash.window.h168" }
];

const FRESHNESS_TONE: Record<FreshnessState, PillTone> = {
  FRESH: "ok", LATE: "warn", STALE: "danger", MISSING: "muted", UNKNOWN: "muted"
};

const FRESHNESS_LABEL: Record<FreshnessState, MessageKey> = {
  FRESH: "dash.state.fresh", LATE: "dash.state.late", STALE: "dash.state.stale",
  MISSING: "dash.state.missing", UNKNOWN: "dash.state.unknown"
};

type Metric = { feature: string; label: MessageKey; short: MessageKey; unit: string;
                tone: "air" | "humidity" | "light" | "co2"; icon: keyof typeof Icons };

const INDOOR: Metric[] = [
  { feature: "Tair", label: "dash.metric.air", short: "today.metric.temp", unit: "°C", tone: "air", icon: "thermo" },
  { feature: "Rhair", label: "dash.metric.humidity", short: "today.metric.humidity", unit: "%RH", tone: "humidity", icon: "droplet" },
  { feature: "Iglob", label: "dash.metric.light", short: "today.metric.light", unit: "W/m²", tone: "light", icon: "sun" },
  { feature: "CO2air", label: "dash.metric.co2", short: "today.metric.co2", unit: "ppm", tone: "co2", icon: "wind" }
];

const OUTDOOR: { feature: string; label: MessageKey; unit: string }[] = [
  { feature: "Tout", label: "dash.metric.outdoorTemp", unit: "°C" },
  { feature: "Rhout", label: "dash.metric.outdoorHumidity", unit: "%RH" },
  { feature: "Windsp", label: "dash.metric.wind", unit: "m/s" },
  { feature: "Rain", label: "dash.metric.rain", unit: "mm" }
];

const SOURCE_LABEL: Record<Source, MessageKey> = {
  field: "dash.source.field", synthetic: "dash.source.synthetic",
  external: "dash.source.external", unspecified: "dash.source.unspecified"
};

const PUMP_TEXT: Record<PumpFact, MessageKey> = {
  none: "today.updating", unread: "today.unread", asked: "today.water.asked", running: "today.water.running",
  overdue: "today.water.overdue", lost: "today.water.lost", stopped: "today.water.stopped",
  unfinished: "today.water.unfinished", idle: "today.water.idle"
};
const WINDOW_WHY: Record<Exclude<WindowFact["why"], "unread" | null>, MessageKey> = {
  loading: "today.updating", none: "today.vents.none", moving: "today.vents.moving", unconfirmed: "today.vents.unconfirmed"
};

type Day = {
  observations: ObservationHistoryView;
  irrigation: IrrigationStatusView;
  ventA: VentilationStatusView;
  ventB: VentilationStatusView;
  requests: { requests: CaptureRequestView[] };
  photos: CaptureHistoryView;
  summary: AlertSummaryView;
  farms: { farms: FarmRecordView[] };
  crops: { cropSessions: CropSessionView[] };
  names: { crops: CropOption[] };
};

/** How often each part is read while somebody is looking. Something open on the plot is followed closely. */
const PACE = { active: 5_000, idle: 15_000, readings: 60_000, longRange: 180_000, names: 3_600_000 };
/** How long an answer is waited for before the page says it could not check. */
const WAIT = { short: 8_000, long: 20_000 };

/** A window report worth a word. "No sensor" is said once for both windows, not beside each. */
const REPORT_TROUBLE = new Set(["mismatch", "missing_confirmation", "invalid", "stale_or_out_of_sequence"]);

/** The newest row that carries this value — with its own time and source, not the last row's. */
function latestOf(points: ObservationPoint[], feature: string):
  { value: number; point: ObservationPoint } | null {
  for (let index = points.length - 1; index >= 0; index -= 1) {
    const point = points[index]!;
    const value = point.values[feature];
    if (typeof value === "number" && Number.isFinite(value)) return { value, point };
  }
  return null;
}

export function OverviewPage() {
  const { t, locale, formatNumber, formatDateTime } = useI18n();
  const duration = useDuration();
  const { scope, session, refresh } = useSession();
  const [hours, setHours] = useState<WindowHours>(24);
  const [metric, setMetric] = useState<string>("Tair");
  const [now, setNow] = useState(() => Date.now());

  const actor = session?.actor.id ?? null;
  const farmName = scope?.farm ?? null;
  const plotName = scope?.plot ?? null;
  const place = useMemo(
    () => (farmName && farmName !== "*" && plotName ? { farm: farmName, plot: plotName } : null),
    [farmName, plotName]
  );
  const key = place && actor ? JSON.stringify([actor, place.farm, place.plot]) : "";

  // What the answers so far say about how closely to follow this plot. Bound to it, like they are.
  const [pace, setPace] = useState({ key: "", active: false, roof: true });
  const active = pace.key === key && pace.active;
  const roof = pace.key !== key || pace.roof;
  const at = place ?? { farm: "", plot: "" };
  const soon = active ? PACE.active : PACE.idle;
  const { slots, check, checking, checked } = useReads<Day>(key, {
    observations: { id: String(hours), every: hours <= 24 ? PACE.readings : PACE.longRange, within: WAIT.long,
                    read: (signal) => api.observations(at, hours, signal) },
    irrigation: { id: "", every: soon, within: WAIT.short, read: (signal) => api.irrigationStatus(at, signal) },
    // An open field has no roof, so nothing is asked about its windows once that is known.
    ventA: roof ? { id: "", every: soon, within: WAIT.short, read: (signal) => api.ventilationStatus(at, "a", signal) } : null,
    ventB: roof ? { id: "", every: soon, within: WAIT.short, read: (signal) => api.ventilationStatus(at, "b", signal) } : null,
    requests: { id: "", every: PACE.readings, within: WAIT.short, read: (signal) => api.captureRequests(at, signal) },
    photos: { id: "", every: PACE.readings, within: WAIT.short, read: () => api.captureHistory(at, 50) },
    summary: { id: "", every: PACE.readings, within: WAIT.short, read: (signal) => api.alertSummary(at, signal) },
    farms: { id: "", every: PACE.readings, within: WAIT.short, read: (signal) => api.farms(signal) },
    crops: { id: "", every: PACE.readings, within: WAIT.short, read: (signal) => api.cropSessions(at, signal) },
    names: { id: "", every: PACE.names, within: WAIT.short, read: () => api.crops() }
  });

  const farm = slots.farms?.data?.farms?.find((entry) => entry.farm === place?.farm) ?? null;
  const plot = farm?.plots?.find((entry) => entry.plot === place?.plot) ?? null;
  const field = plot?.environment === "open_field";
  const busy = pumpOpen(slots.irrigation?.data) || windowMoving(slots.ventA?.data) || windowMoving(slots.ventB?.data);
  useEffect(() => { setPace({ key, active: busy, roof: !field }); }, [key, busy, field]);

  // Ages keep counting between two reads. While something runs, its time limit is watched closely.
  useEffect(() => {
    const timer = window.setInterval(() => { if (!document.hidden) setNow(Date.now()); }, busy ? 1_000 : 15_000);
    return () => window.clearInterval(timer);
  }, [busy]);

  // A place that was readable and is now refused: what this account may see has changed. Its own
  // record is asked once, and the page follows the answer.
  const refused = Object.values(slots).some((slot) => (slot as Slot<unknown> | undefined)?.failure?.state === "denied");
  const wasRead = useRef("");
  const answered = Boolean(slots.observations?.data);
  useEffect(() => {
    if (answered && !refused) wasRead.current = key;
    if (refused && wasRead.current === key && key) { wasRead.current = ""; void refresh(); }
  }, [answered, refused, key, refresh]);

  const history = slots.observations?.data ?? null;
  const points = useMemo(() => orderReadings(history?.points ?? []), [history]);

  if (!place) return <ChoosePlace farm={farmName && farmName !== "*" ? farmName : null} />;

  const readings = slots.observations;
  const failure = readings?.failure && !history ? readings.failure : null;
  const updating = !readings || readings.id !== String(hours);
  const newestAnswer = Math.max(0, ...Object.values(slots).map((slot) => (slot as Slot<unknown> | undefined)?.readAt ?? 0));
  const time = Math.max(now, newestAnswer);

  const sessions = slots.crops?.data?.cropSessions ?? null;
  const running = (sessions ?? []).filter((entry) => entry.status === "ACTIVE"
    && entry.farm === place.farm && entry.plot === place.plot);
  const cropId = running[running.length - 1]?.crop ?? null;
  const crop = cropId ? cropName(locale, cropId, slots.names?.data?.crops?.find((entry) => entry.id === cropId)?.label) : null;

  // The farm's own age, plus the time this answer has been on screen. The farm's word for it is
  // re-derived from the farm's own interval, so an old page cannot keep calling itself fresh.
  // When the range held more rows than are read, the newest one is not here and no age is given.
  const elapsed = readings?.readAt ? Math.max(0, (time - readings.readAt) / 1000) : 0;
  const reported = history && !history.readTo ? history.freshness.ageSeconds : null;
  const age = reported === null ? null : reported + elapsed;
  const interval = history?.freshness.expectedIntervalSeconds ?? null;
  const freshness: FreshnessState = !history || history.readTo ? "UNKNOWN"
    : age !== null && interval && elapsed > 1 && history.freshness.state !== "STALE"
      ? (age <= interval + (history.cadence?.toleranceSeconds ?? 0) ? "FRESH" : age <= interval * 2 ? "LATE" : "STALE")
      : history.freshness.state;
  const ageWords = age === null ? null
    : age < 120 ? t("dash.age.seconds", { count: formatNumber(Math.round(age)) })
      : age < 7200 ? t("dash.age.minutes", { count: formatNumber(Math.round(age / 60)) })
        : age < 172_800 ? t("dash.age.hours", { count: formatNumber(Math.round(age / 3600)) })
          : t("dash.age.days", { count: formatNumber(Math.round(age / 86_400)) });
  const old = freshness === "STALE" || freshness === "LATE";

  const zone = usableZone(farm?.timezone);
  const clock = new Intl.DateTimeFormat(INTL_LOCALE[locale], { hour: "2-digit", minute: "2-digit", timeZone: zone });
  const dated = new Intl.DateTimeFormat(INTL_LOCALE[locale], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: zone });
  const dayOf = new Intl.DateTimeFormat("en-CA", { timeZone: zone });
  /** An hour alone would read as today's, so another day is always named. */
  const when = (moment: number) => (dayOf.format(moment) === dayOf.format(time) ? clock : dated).format(moment);
  const synthetic = points.some((point) => point.origin === "synthetic_demo");

  const summary = slots.summary;
  const counts = summary?.data ? summary.data.counts ?? {} : null;
  const openAlerts = counts?.ACTIVE ?? 0;
  const seenAlerts = counts?.ACKNOWLEDGED ?? 0;
  const requests = slots.requests?.data ? openRequests(slots.requests.data.requests ?? [], slots.photos?.data?.captures ?? []) : null;
  const pump = slots.irrigation?.data ?? null;
  const pumping = pumpFact(slots.irrigation, time);
  const flowing = pumping === "running";
  const vents = { a: windowFact(slots.ventA, time), b: windowFact(slots.ventB, time) };
  const unread = (slot: Slot<unknown> | undefined) => (!slot ? t("today.updating")
    : t(slot.failure?.state === "denied" ? "today.denied" : "today.unread"));
  const windowWord = (fact: WindowFact) => (fact.seen === "unknown" ? t("today.vents.unknown") : statusLabel(t, fact.seen));
  const facts: SceneStageProps["facts"] = [
    ...(plot?.environment === "greenhouse" ? (["a", "b"] as const).map((id) => ({
      id, icon: "wind" as const, tone: vents[id].seen === "unknown" ? "unknown" as const : vents[id].seen === "open" ? "on" as const : undefined,
      text: `${t(id === "a" ? "today.vents.a" : "today.vents.b")}: ${windowWord(vents[id])}` })) : []),
    ...(flowing ? [{ id: "water", icon: "droplet" as const, tone: "on" as const, text: t("today.scene.water") }]
      : pumping === "lost" || pumping === "overdue" ? [{ id: "water", icon: "droplet" as const, tone: "unknown" as const, text: t("today.scene.waterLost") }] : [])
  ];

  const next = nextStep();

  function nextStep(): { icon: keyof typeof Icons; title: string; body: string; action: ReactNode } | null {
    const go = (label: string, to: string, primary = true) => (
      <Button variant={primary ? "primary" : "default"} size="lg" onClick={() => navigate(to)}>
        {label}{primary ? <span className="flip" aria-hidden="true"><Icons.arrow size={20} /></span> : null}
      </Button>
    );
    // Alerts and the crop come first, so they are waited for. A part that failed is said elsewhere.
    if (!history || !slots.summary || !slots.crops) return null;
    if (openAlerts > 0) {
      return { icon: "bell", title: t("today.next.alerts.title", { count: formatNumber(openAlerts) }),
               body: t("today.next.alerts.body"), action: go(t("today.next.alerts.action"), "/alerts") };
    }
    // The ledger's newest time belongs to every farm it serves, so it is never quoted as this
    // plot's. With no row in the window, all this page knows is that the window is empty.
    if (!points.length) {
      const later = hours !== 168 ? <Button size="lg" onClick={() => setHours(168)}>{t("today.next.old.second")}</Button>
        : go(t("today.next.connect.setup"), "/setup", false);
      return { icon: "sprout", title: t("today.next.connect.title"), body: t("today.next.connect.body"),
               action: <>{go(crop ? t("today.next.monitor.action") : t("today.next.connect.find"), "/journeys")}{later}</> };
    }
    // One late reading is said beside its age. Only a farm that has really gone quiet comes first.
    if (freshness === "STALE") {
      return { icon: "alert", title: t("today.next.old.title"),
               body: t("today.next.old.body", { age: ageWords ?? "—" }),
               action: <>
                 <Button variant="primary" size="lg" onClick={check}>
                   {t("today.next.old.action")}
                 </Button>
                 {hours !== 168 ? <Button size="lg" onClick={() => setHours(168)}>{t("today.next.old.second")}</Button> : null}
               </> };
    }
    if (requests?.length) {
      return { icon: "camera", title: t("today.next.photo.title"),
               body: t("today.next.photo.body", { count: formatNumber(requests.length) }),
               action: go(t("today.next.photo.action"), "/camera") };
    }
    if (!crop) {
      return sessions
        ? { icon: "sprout", title: t("today.next.crop.title"), body: t("today.next.crop.body"),
            action: go(t("today.next.crop.action"), "/journeys") } : null;
    }
    return { icon: "sprout", title: t("today.next.monitor.title", { crop }), body: t("today.next.monitor.body"),
             action: go(t("today.next.monitor.action"), "/journeys") };
  }

  const NextIcon = next ? Icons[next.icon] : null;
  const chosen = INDOOR.find((entry) => entry.feature === metric) ?? INDOOR[0]!;
  const readingsNow = readingsOf(points, chosen.feature, chosen.unit);
  const unitNow = readingsNow[readingsNow.length - 1]?.unit ?? chosen.unit;
  const change = (entry: Metric) => {
    const found = changeOf(readingsOf(points, entry.feature, entry.unit));
    if (!found) return null;
    const digits = entry.feature === "Tair" ? 1 : 0;
    const size = Number(Math.abs(found.by).toFixed(digits));
    if (size === 0) return t("today.change.same", { time: when(found.since) });
    const unit = latestOf(points, entry.feature)?.point.units[entry.feature] ?? entry.unit;
    const value = `${formatNumber(size, { maximumFractionDigits: digits })} ${unit}`;
    return t(found.by > 0 ? "today.change.up" : "today.change.down",
             { value: locale === "ar" ? `\u2066${value}\u2069` : value, time: when(found.since) });
  };
  /** The farm counts practice water by the UTC date it names; the hour that day began here is said too. */
  const accountingDay = (day: string) => new Intl.DateTimeFormat(INTL_LOCALE[locale], { day: "numeric", month: "long", timeZone: "UTC" })
    .format(Date.parse(`${day}T00:00:00Z`));
  const millilitres = (value: number | null | undefined) => (typeof value === "number"
    ? <><strong>{formatNumber(value / 1000, { maximumFractionDigits: 2 })}</strong> L</>
    : <strong className="absent">{t("dash.notReported")}</strong>);
  const outdoorTile = (entry: typeof OUTDOOR[number]) => {
    const latest = latestOf(points, entry.feature);
    return (
      <div key={entry.feature}>
        <dt>{t(entry.label)}</dt>
        <dd>{latest ? <bdi>{formatNumber(latest.value, { maximumFractionDigits: 1 })} {latest.point.units[entry.feature] ?? entry.unit}</bdi>
          : t("dash.notReported")}</dd>
      </div>
    );
  };

  const ranges = (
    <div className="seg" role="group" aria-label={t("dash.window")}>
      {WINDOWS.map((option) => (
        <button key={option.hours} type="button" aria-pressed={hours === option.hours}
                onClick={() => setHours(option.hours)}>{t(option.key)}</button>
      ))}
    </div>
  );
  const checkedAt = readings?.readAt ? when(readings.readAt) : null;
  const missed = Boolean(readings?.failure && history);

  return (
    <>
      <section className="today" aria-labelledby="today-title">
        <div className="today-copy">
          <h1 id="today-title">{isPractice(place.farm) ? t("practice.name") : plot?.label ?? (slots.farms ? place.plot : t("nav.overview"))}</h1>
          <p className="today-where">
            {[isPractice(place.farm) ? null : farm?.label ?? (slots.farms ? place.farm : null),
              plot?.environment ? t(`today.env.${plot.environment}` as const) : null].filter(Boolean).join(" · ")}
            {sessions
              ? <><br />{crop ? t("today.growing", { crop }) : t("today.noCrop")}</> : null}
          </p>
          <div className="today-state">
            {history || failure ? <Pill tone={FRESHNESS_TONE[freshness]}>{t(FRESHNESS_LABEL[freshness])}</Pill> : null}
            <span>{ageWords ? t("today.lastReading", { age: ageWords }) : history && !points.length ? t("today.noReading") : null}</span>
          </div>
          <div className="today-check">
            <Button size="sm" onClick={check} aria-busy={checking}>{t("today.check")}</Button>
            <span data-missed={missed ? "true" : undefined}>
              {checking ? t("today.checking")
                : missed ? t("today.check.failed", { time: checkedAt ?? "—" })
                  : checkedAt ? t("today.checked", { time: checkedAt }) : null}
            </span>
            {/* The page checks quietly by itself. Only a check somebody asked for is announced. */}
            <span className="sr-only" role="status">{checked && !checking
              ? `${missed || failure ? t("today.check.failed", { time: checkedAt ?? "—" }) : t("today.checked", { time: checkedAt ?? "—" })} ${ageWords ? t("today.lastReading", { age: ageWords }) : ""}` : ""}</span>
          </div>
          {pump?.simulated ? <p className="today-sim"><Icons.flask size={18} />{t(field ? "today.simField" : "today.simWater")}</p> : null}
        </div>

        <SceneStage view={plot?.environment === "greenhouse" ? "house" : plot?.environment === "open_field" ? "field" : "hero"}
                    label={t(plot?.environment === "greenhouse" ? "scene.label.house" : plot?.environment === "open_field" ? "scene.label.field" : "scene.label.farm")} className="today-scene"
                    vents={field ? undefined : { a: vents.a.seen, b: vents.b.seen }} water={flowing} facts={facts} wait={!next && !failure} />

        {/* The failure panel below already carries the one thing to do. */}
        <div className="next" aria-live="polite" hidden={Boolean(failure) && !next}>
          {next && NextIcon ? (
            <>
              <span className="next-icon" aria-hidden="true"><NextIcon size={26} /></span>
              <div className="next-text">
                <h2>{next.title}</h2>
                <p>{next.body}</p>
              </div>
              <div className="next-actions">{next.action}</div>
            </>
          ) : !failure ? <p className="next-wait"><span className="spinner" aria-hidden="true" /> {t("today.updating")}</p> : null}
        </div>
      </section>

      {summary?.failure && !failure ? (
        <p className="notice notice--warn" role="status"><Icons.alert size={18} />{t("today.alertsUnread")}</p>
      ) : null}
      {failure ? <><FailurePanel failure={failure} onRetry={check} />{failure.state === "denied" ? null : ranges}</> : null}

      {history ? (
        <>
          {synthetic ? (
            <div className="notice notice--info" role="status">
              <Icons.flask size={18} />
              <span><strong>{t("dash.source.synthetic")}</strong> {t("dash.source.syntheticBody")}</span>
            </div>
          ) : null}

          {/* With nothing to show, the page says so once instead of drawing four empty tiles. */}
          {history.state === "EMPTY" ? (
            <section className="block" aria-busy={updating}>
              <StatePanel kind="custom" title={t("dash.empty.title")} body={t("dash.empty.body")} />
              {ranges}
            </section>
          ) : (
          <section className="block" aria-labelledby="now-title" aria-busy={updating}>
            <div className="block-head">
              <h2 id="now-title">{t(old ? "today.now.old" : "today.now")}</h2>
            </div>
            {history.readTo ? (
              <p className="notice notice--warn" role="status"><Icons.alert size={18} />
                {t("today.readTo", { time: when(Date.parse(history.readTo)) })}</p>
            ) : null}
            <ul className="numbers">
              {INDOOR.map((entry) => {
                const latest = latestOf(points, entry.feature);
                const IconComponent = Icons[entry.icon];
                const moved = change(entry);
                return (
                  <li key={entry.feature} data-tone={entry.tone}>
                    <button type="button" aria-pressed={metric === entry.feature} onClick={() => setMetric(entry.feature)}>
                      <span className="number-name"><IconComponent size={20} />{t(entry.label)}</span>
                      {latest ? (
                        <span className="number"><bdi>{formatNumber(latest.value, { maximumFractionDigits: 1 })}
                          <small>{latest.point.units[entry.feature] ?? entry.unit}</small></bdi></span>
                      ) : <span className="number absent">{t("dash.notReported")}</span>}
                      {moved ? <span className="number-change">{moved}</span> : null}
                      <span className="number-from">
                        {latest ? <>{t("today.at", { time: when(Date.parse(latest.point.observedAtUtc)) })}
                          <br />{t(SOURCE_LABEL[sourceOf(latest.point, entry.feature)])}</> : null}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>

            <div className="chart-head">
              <h3>{t("today.chart.title")}: {t(chosen.short)}</h3>
              {ranges}
            </div>
            {history.irregular && history.largestGapSeconds ? (
              <p className="notice notice--warn" role="status">
                <Icons.alert size={18} />
                <span><strong>{t("dash.irregular.title")}</strong>{" "}
                  <span>{t("dash.irregular", { duration: duration(history.largestGapSeconds) })}</span></span>
              </p>
            ) : null}
            <Chart points={readingsNow}
                   start={history.window ? Date.parse(history.window.startUtc) : time - hours * 3_600_000}
                   end={history.window ? Date.parse(history.window.endUtc) : time}
                   unit={unitNow} label={t(chosen.label)} timeZone={farm?.timezone}
                   cadenceMs={history.cadence ? history.cadence.intervalMinutes * 60_000 : null}
                   tone={chosen.tone} emptyText={t("dash.chart.empty")} />
          </section>
          )}
        </>
      ) : null}

      {failure?.state === "denied" || !Object.keys(slots).length ? null : (
        <div className="pairs">
          <section className="block" aria-labelledby="water-title">
            <div className="block-head">
              <h2 id="water-title"><Icons.droplet size={22} />{t("today.water.title")}</h2>
              <Pill tone="info">{t("nav.simulation")}</Pill>
            </div>
            {pump ? (
              <>
                <dl className="amounts">
                  <div><dt>{t("today.water.delivered")}</dt><dd>{millilitres(pump.accounting?.deliveredTodayMl)}</dd></div>
                  <div><dt>{t("today.water.reserved")}</dt><dd>{millilitres(pump.accounting?.reservedTodayMl)}</dd></div>
                  <div><dt>{t("today.water.uncertain")}</dt><dd>{millilitres(pump.accounting?.uncertainTodayMl)}</dd></div>
                </dl>
                <p data-fact={pumping}>{t(PUMP_TEXT[pumping], { time: slots.irrigation?.readAt ? when(slots.irrigation.readAt) : "—" })}</p>
                {slots.irrigation?.failure && pumping !== "lost" ? (
                  <p className="small">{t("today.check.failed", { time: slots.irrigation.readAt ? when(slots.irrigation.readAt) : "—" })}</p>
                ) : null}
                <p className="small">{t("today.water.body")}{" "}
                  {pump.accounting?.today ? t("today.water.day", { day: accountingDay(pump.accounting.today),
                                                                    time: clock.format(Date.parse(`${pump.accounting.today}T00:00:00Z`)) }) : null}</p>
              </>
            ) : <p>{unread(slots.irrigation)}</p>}
            <Button size="sm" onClick={() => navigate("/irrigation")}>{t("dash.irrigation.open")}</Button>
          </section>

          {/* An open field has no roof, so it has no roof windows to report. */}
          {field ? null : (
          <section className="block" aria-labelledby="vents-title">
            <div className="block-head">
              <h2 id="vents-title"><Icons.wind size={22} />{t("today.vents.title")}</h2>
              <Pill tone="info">{t("nav.simulation")}</Pill>
            </div>
            <dl className="amounts">
              {(["a", "b"] as const).map((id) => {
                const fact = vents[id];
                const slot = id === "a" ? slots.ventA : slots.ventB;
                const report = slot?.data?.fault?.feedbackStatus ?? "";
                return (
                  <div key={id} data-window={id} data-seen={fact.seen}>
                    <dt>{t(id === "a" ? "today.vents.a" : "today.vents.b")}</dt>
                    <dd>
                      <strong className={fact.seen === "unknown" ? "absent" : undefined}>{windowWord(fact)}</strong>
                      {fact.why ? <span>{fact.why === "unread" ? unread(slot) : t(WINDOW_WHY[fact.why])}</span> : null}
                      {fact.last ? <span>{t("today.vents.last", { state: statusLabel(t, fact.last) })}</span> : null}
                      {fact.asked && fact.why !== "moving" ? <span>{t(fact.asked === "open" ? "today.vents.asked.open" : "today.vents.asked.closed")}</span> : null}
                      {fact.since ? <span>{t("today.vents.since", { time: when(Date.parse(fact.since)) })}</span> : null}
                      {fact.byHand ? <span>{t("today.vents.byHand")}</span> : null}
                      {REPORT_TROUBLE.has(report) ? <span>{statusLabel(t, report)}</span> : null}
                    </dd>
                  </div>
                );
              })}
            </dl>
            {slots.ventA?.data?.fault?.feedbackStatus === "ok" || slots.ventB?.data?.fault?.feedbackStatus === "ok" ? null
              : <p className="small">{t("today.vents.body")}</p>}
            <Button size="sm" onClick={() => navigate("/ventilation")}>{t("dash.ventilation.open")}</Button>
          </section>
          )}

          <section className="block" aria-labelledby="alerts-title">
            <div className="block-head"><h2 id="alerts-title"><Icons.bell size={22} />{t("today.alerts.title")}</h2></div>
            <p>{counts === null ? (summary?.failure ? t("today.alertsUnread") : t("today.updating"))
              : openAlerts + seenAlerts === 0 ? t("today.alerts.none")
                : t("today.alerts.count", { open: formatNumber(openAlerts), seen: formatNumber(seenAlerts) })}</p>
            <Button size="sm" onClick={() => navigate("/alerts")}>{t("today.next.alerts.action")}</Button>
          </section>

          <section className="block" aria-labelledby="photos-title">
            <div className="block-head"><h2 id="photos-title"><Icons.camera size={22} />{t("today.photos.title")}</h2></div>
            <p>{requests === null ? t(slots.requests?.failure ? "today.photos.unread" : "today.updating")
              : requests.length === 0 ? t("today.photos.none")
                : t("today.photos.some", { count: formatNumber(requests.length),
                                           when: formatDateTime(requests[0]?.requestedAtUtc) })}</p>
            <Button size="sm" onClick={() => navigate("/camera")}>{t("dash.camera.open")}</Button>
          </section>
        </div>
      )}

      {history ? (
        <details className="explain">
          <summary>{t("today.more")}</summary>
          <h3>{t("dash.blocks.outdoor")}</h3>
          <p>{t("dash.blocks.outdoorBody")}</p>
          <dl className="amounts">{OUTDOOR.map(outdoorTile)}</dl>
          <h3>{t("dash.blocks.soil")}</h3>
          <p>{t("dash.blocks.soilBody")}</p>
          <h3>{t("dash.source.title")}</h3>
          <p>{t("dash.source.body")}</p>
          <p>{t("today.scene")}</p>
        </details>
      ) : null}
    </>
  );
}

/**
 * No concrete place yet. The farms the farm itself lists are offered; one is never guessed,
 * and the wildcard an owner holds is never presented as if it were a farm.
 */
export function ChoosePlace({ farm, onPick }: { farm: string | null; onPick?: () => void }) {
  const { t } = useI18n();
  const { memberships, selectScope, session } = useSession();
  const [farms, setFarms] = useState<Result<{ farms: FarmRecordView[] }> | null>(null);
  const [round, setRound] = useState(0);
  const load = useCallback(() => setRound((value) => value + 1), []);

  useEffect(() => {
    let gone = false;
    void api.farms().then((result) => { if (!gone) setFarms(result); });
    return () => { gone = true; };
  }, [round]);

  if (!farms) return <StatePanel kind="loading" />;
  const listed = farms.state === "ok" ? farms.data.farms ?? [] : [];
  const places = listed.filter((entry) => (!farm || entry.farm === farm) && !isPractice(entry.farm))
    .flatMap((entry) => (entry.plots ?? []).map((plot) => ({
      farm: entry.farm, plot: plot.plot, title: plot.label ?? plot.plot, sub: entry.label ?? entry.farm,
      environment: plot.environment })));
  const known = new Set(places.map((entry) => `${entry.farm}::${entry.plot}`));
  for (const member of memberships) {
    if (member.farm === "*" || isPractice(member.farm) || !member.plot || (farm && member.farm !== farm)
      || known.has(`${member.farm}::${member.plot}`)) continue;
    places.push({ farm: member.farm, plot: member.plot, title: member.plot, sub: member.farm, environment: null });
  }

  if (!places.length) {
    const may = session?.scope.global === true;
    return farms.state === "ok" ? (
      <section className="first">
        <div>
          <h1>{t(may ? "today.noFarm.title" : "setup.waiting.title")}</h1>
          <p className="welcome-lede">{t(may ? "today.noFarm.body" : "setup.waiting.body")}</p>
          {may ? (
            <Button variant="primary" size="lg" onClick={() => navigate("/setup")}>
              {t("today.noFarm.action")}<span className="flip" aria-hidden="true"><Icons.arrow size={20} /></span>
            </Button>
          ) : <Button onClick={load}>{t("common.reload")}</Button>}
        </div>
        <SceneStage view="hero" label={t("scene.label.farm")} className="first-scene" />
      </section>
    ) : (
      <>
        <h1>{t("nav.overview")}</h1>
        <p>{t("today.farmsUnread")}</p>
        <FailurePanel failure={farms} onRetry={load} />
      </>
    );
  }

  return (
    <section className="first">
      <div>
        <h1>{t(farm ? "today.needPlot.title" : "today.choose.title")}</h1>
        <p className="welcome-lede">{t("today.choose.body")}</p>
        <ul className="places">
          {places.map((entry) => {
            const IconComponent = entry.environment === "greenhouse" ? Icons.house
              : entry.environment === "open_field" ? Icons.sprout : Icons.field;
            return (
              <li key={`${entry.farm}::${entry.plot}`}>
                <button type="button" onClick={() => { selectScope({ farm: entry.farm, plot: entry.plot }); onPick?.(); }}>
                  <IconComponent size={28} />
                  <span><strong>{entry.title}</strong>
                    <span>{[entry.sub, entry.environment ? t(`today.env.${entry.environment}` as const) : null]
                      .filter(Boolean).join(" · ")}</span></span>
                  <span className="flip"><Icons.arrow size={20} /></span>
                </button>
              </li>
            );
          })}
        </ul>
      </div>
      <SceneStage view="field" label={t("scene.label.field")} className="first-scene" />
    </section>
  );
}
