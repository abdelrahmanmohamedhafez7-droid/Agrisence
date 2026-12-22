import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api } from "../api/client";
import type { Result } from "../api/client";
import type {
  AlertSummaryView, CaptureRequestView, CropOption, CropSessionView, FarmRecordView, FreshnessState,
  IrrigationStatusView, ObservationHistoryView, ObservationOrigin, ObservationPoint, VentilationStatusView
} from "../api/contract";
import { useI18n } from "../i18n/I18nProvider";
import { cropName } from "../i18n/crops";
import { INTL_LOCALE } from "../i18n/catalogue";
import type { MessageKey } from "../i18n/catalogue";
import { statusLabel } from "../i18n/status";
import { windowPosition } from "../state/windowPosition";
import { useSession } from "../state/Session";
import { isPractice } from "../state/places";
import { Button, FailurePanel, Icons, Pill, StatePanel } from "../components/ui";
import type { PillTone } from "../components/ui";
import { Chart, usableZone, useDuration } from "../components/Chart";
import { SceneStage } from "../scene/SceneStage";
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
 * Everything shown belongs to one account, farm and plot. An answer that arrives after the
 * reader moved on is dropped, and answers are only drawn under the place they were asked for.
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

const ORIGIN_LABEL: Record<ObservationOrigin, MessageKey> = {
  field_sensor: "dash.source.field", synthetic_demo: "dash.source.synthetic",
  unspecified: "dash.source.unspecified"
};

type WindowId = "a" | "b";

/** Everything asked for one account and place, with the place it was asked for. */
type Day = {
  key: string;
  irrigation: Result<IrrigationStatusView>;
  vents: Record<WindowId, Result<VentilationStatusView>>;
  requests: Result<{ requests: CaptureRequestView[] }>;
  summary: Result<AlertSummaryView>;
  farms: FarmRecordView[];
  crops: Result<{ cropSessions: CropSessionView[] }>;
  names: CropOption[];
};
type Readings = { key: string; hours: WindowHours; result: Result<ObservationHistoryView>; readAt: number };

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

function sourceKey(point: ObservationPoint, feature: string): MessageKey {
  // A sample declared synthetic stays labelled synthetic however it reached the payload:
  // saying "field sensor" beside a demonstration value would be the strongest kind of lie.
  if (point.origin === "synthetic_demo") return "dash.source.synthetic";
  const source = point.provenance[feature];
  if (source === "field_sensor") return "dash.source.field";
  if (source === "external_provider") return "dash.source.external";
  return ORIGIN_LABEL.unspecified;
}

export function OverviewPage() {
  const { t, locale, formatNumber, formatDateTime } = useI18n();
  const duration = useDuration();
  const { scope, session, refresh } = useSession();
  const [hours, setHours] = useState<WindowHours>(24);
  const [metric, setMetric] = useState<string>("Tair");
  const [day, setDay] = useState<Day | null>(null);
  const [readings, setReadings] = useState<Readings | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [round, setRound] = useState(0);

  const actor = session?.actor.id ?? null;
  const farmName = scope?.farm ?? null;
  const plotName = scope?.plot ?? null;
  const place = useMemo(
    () => (farmName && farmName !== "*" && plotName ? { farm: farmName, plot: plotName } : null),
    [farmName, plotName]
  );
  const key = place ? JSON.stringify([actor, place.farm, place.plot]) : "";
  const current = useRef({ key, hours });
  current.current = { key, hours };

  useEffect(() => {
    if (!place || !actor) return;
    const asked = key;
    void (async () => {
      const [irrigation, a, b, requests, summary, farms, crops, names] = await Promise.all([
        api.irrigationStatus(place), api.ventilationStatus(place, "a"), api.ventilationStatus(place, "b"),
        api.captureRequests(place), api.alertSummary(place), api.farms(), api.cropSessions(place), api.crops()
      ]);
      // The reader may have moved to another place, or another account, while this was away.
      if (current.current.key !== asked) return;
      setDay({ key: asked, irrigation, vents: { a, b }, requests, summary, crops,
               farms: farms.state === "ok" ? farms.data.farms ?? [] : [],
               names: names.state === "ok" ? names.data.crops ?? [] : [] });
    })();
  }, [place, actor, key, round]);

  useEffect(() => {
    if (!place || !actor) return;
    const asked = key;
    void (async () => {
      const result = await api.observations(place, hours);
      if (current.current.key !== asked || current.current.hours !== hours) return;
      if (result.state === "unauthenticated") { void refresh(); return; }
      setReadings({ key: asked, hours, result, readAt: Date.now() });
      setNow(Date.now());
    })();
  }, [place, actor, key, hours, round, refresh]);

  // The age on screen keeps counting, and a page that was left in the background reads again
  // when it is looked at. Nothing is ever started by this: it only reads.
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 30_000);
    const onReturn = () => { if (!document.hidden) setRound((value) => value + 1); };
    document.addEventListener("visibilitychange", onReturn);
    return () => { window.clearInterval(timer); document.removeEventListener("visibilitychange", onReturn); };
  }, []);

  if (!place) return <ChoosePlace farm={farmName && farmName !== "*" ? farmName : null} />;

  const view = day?.key === key ? day : null;
  const answer = readings?.key === key ? readings : null;
  const history = answer?.result.state === "ok" ? answer.result.data : null;
  const failure = answer && answer.result.state !== "ok" ? answer.result : null;
  const updating = !answer || answer.hours !== hours;
  const points = history?.points ?? [];

  const farm = view?.farms.find((entry) => entry.farm === place.farm) ?? null;
  const plot = farm?.plots?.find((entry) => entry.plot === place.plot) ?? null;
  const running = view?.crops.state === "ok"
    ? (view.crops.data.cropSessions ?? []).filter((entry) => entry.status === "ACTIVE"
      && entry.farm === place.farm && entry.plot === place.plot) : [];
  const cropId = running[running.length - 1]?.crop ?? null;
  const crop = cropId ? cropName(locale, cropId, view?.names.find((entry) => entry.id === cropId)?.label) : null;

  // The farm's own age, plus the time this answer has been on screen. The farm's word for it is
  // re-derived from the farm's own interval, so an old page cannot keep calling itself fresh.
  const elapsed = answer ? Math.max(0, (now - answer.readAt) / 1000) : 0;
  const reported = history?.freshness.ageSeconds ?? null;
  const age = reported === null ? null : reported + elapsed;
  const interval = history?.freshness.expectedIntervalSeconds ?? null;
  const freshness: FreshnessState = !history ? "UNKNOWN"
    : age !== null && interval && elapsed > 1 && history.freshness.state !== "STALE"
      ? (age <= interval ? "FRESH" : age <= interval * 2 ? "LATE" : "STALE")
      : history.freshness.state;
  const ageWords = age === null ? null
    : age < 120 ? t("dash.age.seconds", { count: formatNumber(Math.round(age)) })
      : age < 7200 ? t("dash.age.minutes", { count: formatNumber(Math.round(age / 60)) })
        : age < 172_800 ? t("dash.age.hours", { count: formatNumber(Math.round(age / 3600)) })
          : t("dash.age.days", { count: formatNumber(Math.round(age / 86_400)) });
  const old = freshness === "STALE" || freshness === "LATE";

  const zone = usableZone(farm?.timezone);
  const clock = new Intl.DateTimeFormat(INTL_LOCALE[locale], { hour: "2-digit", minute: "2-digit", timeZone: zone });
  const synthetic = points.some((point) => point.origin === "synthetic_demo");

  const counts = view?.summary.state === "ok" ? view.summary.data.counts ?? {} : null;
  const openAlerts = counts?.ACTIVE ?? 0;
  const seenAlerts = counts?.ACKNOWLEDGED ?? 0;
  const requests = view?.requests.state === "ok" ? view.requests.data.requests ?? [] : null;
  const pump = view?.irrigation.state === "ok" ? view.irrigation.data : null;
  const ventOf = (id: WindowId) => {
    const result = view?.vents[id];
    return result?.state === "ok" ? result.data : null;
  };
  // The drawing may only open a window whose position the farm itself trusts.
  const isOpen = (id: WindowId) => {
    const state = ventOf(id)?.state;
    return state?.positionTrusted === true && windowPosition(state) === "open";
  };
  const flowing = pump?.lastOperation?.running === true;

  const next = nextStep();

  function nextStep(): { icon: keyof typeof Icons; title: string; body: string; action: ReactNode } | null {
    const go = (label: string, to: string, primary = true) => (
      <Button variant={primary ? "primary" : "default"} size="lg" onClick={() => navigate(to)}>
        {label}{primary ? <span className="flip" aria-hidden="true"><Icons.arrow size={20} /></span> : null}
      </Button>
    );
    if (!history || !view) return null;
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
    if (old) {
      return { icon: "alert", title: t("today.next.old.title"),
               body: t("today.next.old.body", { age: ageWords ?? "—" }),
               action: <>
                 <Button variant="primary" size="lg" onClick={() => setRound((value) => value + 1)}>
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
      return view.crops.state === "ok"
        ? { icon: "sprout", title: t("today.next.crop.title"), body: t("today.next.crop.body"),
            action: go(t("today.next.crop.action"), "/journeys") } : null;
    }
    return { icon: "sprout", title: t("today.next.monitor.title", { crop }), body: t("today.next.monitor.body"),
             action: go(t("today.next.monitor.action"), "/journeys") };
  }

  const NextIcon = next ? Icons[next.icon] : null;
  const chosen = INDOOR.find((entry) => entry.feature === metric) ?? INDOOR[0]!;
  const unitOf = (feature: string, fallback: string) =>
    latestOf(points, feature)?.point.units[feature] ?? fallback;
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

  return (
    <>
      <section className="today" aria-labelledby="today-title">
        <div className="today-copy">
          <h1 id="today-title">{isPractice(place.farm) ? t("practice.name") : plot?.label ?? (view ? place.plot : t("nav.overview"))}</h1>
          <p className="today-where">
            {[isPractice(place.farm) ? null : farm?.label ?? (view ? place.farm : null),
              plot?.environment ? t(`today.env.${plot.environment}` as const) : null].filter(Boolean).join(" · ")}
            {view?.crops.state === "ok"
              ? <><br />{crop ? t("today.growing", { crop }) : t("today.noCrop")}</> : null}
          </p>
          <div className="today-state">
            {history || failure ? <Pill tone={FRESHNESS_TONE[freshness]}>{t(FRESHNESS_LABEL[freshness])}</Pill> : null}
            <span>{ageWords ? t("today.lastReading", { age: ageWords }) : history ? t("today.noReading") : null}</span>
          </div>
          {pump?.simulated ? <p className="today-sim"><Icons.flask size={18} />{t("today.simWater")}</p> : null}
        </div>

        <SceneStage view={plot?.environment === "greenhouse" ? "house" : plot?.environment === "open_field" ? "field" : "hero"}
                    label={t(plot?.environment === "greenhouse" ? "scene.label.house" : plot?.environment === "open_field" ? "scene.label.field" : "scene.label.farm")} className="today-scene"
                    vents={{ a: isOpen("a"), b: isOpen("b") }} water={flowing} />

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

      {view && view.summary.state !== "ok" ? (
        <p className="notice notice--warn" role="status"><Icons.alert size={18} />{t("today.alertsUnread")}</p>
      ) : null}
      {failure ? <FailurePanel failure={failure} onRetry={() => setRound((value) => value + 1)} /> : null}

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
              <div className="seg" role="group" aria-label={t("dash.window")}>
                {WINDOWS.map((option) => (
                  <button key={option.hours} type="button" aria-pressed={hours === option.hours}
                          onClick={() => setHours(option.hours)}>{t(option.key)}</button>
                ))}
              </div>
            </section>
          ) : (
          <section className="block" aria-labelledby="now-title" aria-busy={updating}>
            <div className="block-head">
              <h2 id="now-title">{t(old ? "today.now.old" : "today.now")}</h2>
              <Button size="sm" onClick={() => setRound((value) => value + 1)}>{t("dash.refresh")}</Button>
            </div>
            <ul className="numbers">
              {INDOOR.map((entry) => {
                const latest = latestOf(points, entry.feature);
                const IconComponent = Icons[entry.icon];
                return (
                  <li key={entry.feature} data-tone={entry.tone}>
                    <button type="button" aria-pressed={metric === entry.feature} onClick={() => setMetric(entry.feature)}>
                      <span className="number-name"><IconComponent size={20} />{t(entry.label)}</span>
                      {latest ? (
                        <span className="number"><bdi>{formatNumber(latest.value, { maximumFractionDigits: 1 })}
                          <small>{latest.point.units[entry.feature] ?? entry.unit}</small></bdi></span>
                      ) : <span className="number absent">{t("dash.notReported")}</span>}
                      <span className="number-from">
                        {latest ? <>{t("today.at", { time: clock.format(new Date(latest.point.observedAtUtc)) })}
                          <br />{t(sourceKey(latest.point, entry.feature))}</> : null}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>

            <div className="chart-head">
              <h3>{t("today.chart.title")}: {t(chosen.short)}</h3>
              <div className="seg" role="group" aria-label={t("dash.window")}>
                {WINDOWS.map((option) => (
                  <button key={option.hours} type="button" aria-pressed={hours === option.hours}
                          onClick={() => setHours(option.hours)}>{t(option.key)}</button>
                ))}
              </div>
            </div>
            {history.irregular && history.largestGapSeconds ? (
              <p className="notice notice--warn" role="status">
                <Icons.alert size={18} />
                <span><strong>{t("dash.irregular.title")}</strong>{" "}
                  <span>{t("dash.irregular", { duration: duration(history.largestGapSeconds) })}</span></span>
              </p>
            ) : null}
            <Chart points={points.map((point) => ({ t: Date.parse(point.observedAtUtc),
                                                    v: point.values[chosen.feature] ?? null }))}
                   start={history.window ? Date.parse(history.window.startUtc) : now - hours * 3_600_000}
                   end={history.window ? Date.parse(history.window.endUtc) : now}
                   unit={unitOf(chosen.feature, chosen.unit)} label={t(chosen.label)} timeZone={farm?.timezone}
                   cadenceMs={history.cadence ? history.cadence.intervalMinutes * 60_000 : null}
                   tone={chosen.tone} emptyText={t("dash.chart.empty")} />
          </section>
          )}
        </>
      ) : null}

      {view ? (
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
                <p>{t(flowing ? "today.water.running" : "today.water.idle")}</p>
                <p className="small">{t("today.water.body")}{" "}
                  {pump.accounting?.today ? t("today.water.day", { day: pump.accounting.today }) : null}</p>
              </>
            ) : <p>{t("today.unread")}</p>}
            <Button size="sm" onClick={() => navigate("/irrigation")}>{t("dash.irrigation.open")}</Button>
          </section>

          {/* An open field has no roof, so it has no roof windows to report. */}
          {plot?.environment === "open_field" ? null : (
          <section className="block" aria-labelledby="vents-title">
            <div className="block-head">
              <h2 id="vents-title"><Icons.wind size={22} />{t("today.vents.title")}</h2>
              <Pill tone="info">{t("nav.simulation")}</Pill>
            </div>
            <dl className="amounts">
              {(["a", "b"] as const).map((id) => {
                const vent = ventOf(id);
                return (
                  <div key={id}>
                    <dt>{t(id === "a" ? "today.vents.a" : "today.vents.b")}</dt>
                    <dd>
                      {vent ? (
                        <>
                          <strong>{vent.state ? statusLabel(t, windowPosition(vent.state)) : t("dash.notReported")}</strong>
                          <span>{t(vent.state?.positionTrusted ? "today.vents.trusted" : "today.vents.untrusted")}</span>
                          <span>{t("today.vents.feedback", { status: statusLabel(t, vent.fault?.feedbackStatus) })}</span>
                        </>
                      ) : t("today.unread")}
                    </dd>
                  </div>
                );
              })}
            </dl>
            <p className="small">{t("today.vents.body")}</p>
            <Button size="sm" onClick={() => navigate("/ventilation")}>{t("dash.ventilation.open")}</Button>
          </section>
          )}

          <section className="block" aria-labelledby="alerts-title">
            <div className="block-head"><h2 id="alerts-title"><Icons.bell size={22} />{t("today.alerts.title")}</h2></div>
            <p>{counts === null ? t("today.alertsUnread")
              : openAlerts + seenAlerts === 0 ? t("today.alerts.none")
                : t("today.alerts.count", { open: formatNumber(openAlerts), seen: formatNumber(seenAlerts) })}</p>
            <Button size="sm" onClick={() => navigate("/alerts")}>{t("today.next.alerts.action")}</Button>
          </section>

          <section className="block" aria-labelledby="photos-title">
            <div className="block-head"><h2 id="photos-title"><Icons.camera size={22} />{t("today.photos.title")}</h2></div>
            <p>{requests === null ? t("today.photos.unread")
              : requests.length === 0 ? t("today.photos.none")
                : t("today.photos.some", { count: formatNumber(requests.length),
                                           when: formatDateTime(requests[0]?.requestedAtUtc) })}</p>
            <Button size="sm" onClick={() => navigate("/camera")}>{t("dash.camera.open")}</Button>
          </section>
        </div>
      ) : null}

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
          {answer ? <p>{t("dash.updated", { when: formatDateTime(new Date(answer.readAt).toISOString()) })}</p> : null}
        </details>
      ) : null}
    </>
  );
}

/**
 * No concrete place yet. The farms the farm itself lists are offered; one is never guessed,
 * and the wildcard an owner holds is never presented as if it were a farm.
 */
export function ChoosePlace({ farm }: { farm: string | null }) {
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
                <button type="button" onClick={() => selectScope({ farm: entry.farm, plot: entry.plot })}>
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
