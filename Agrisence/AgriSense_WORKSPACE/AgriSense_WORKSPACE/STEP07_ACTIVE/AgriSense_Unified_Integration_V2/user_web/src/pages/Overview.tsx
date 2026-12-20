import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import type {
  AlertSummaryView,
  CaptureRequestView,
  CropSessionView,
  FarmRecordView,
  FreshnessState,
  IrrigationStatusView,
  ObservationHistoryView,
  ObservationPoint,
  ObservationOrigin,
  VentilationStatusView
} from "../api/contract";
import { useI18n } from "../i18n/I18nProvider";
import { alertStateKey } from "../i18n/catalogue";
import type { MessageKey } from "../i18n/catalogue";
import { useSession } from "../state/Session";
import { Card, FailurePanel, Icons, PageHead, Pill, StatePanel } from "../components/ui";
import type { PillTone } from "../components/ui";
import { Chart } from "../components/Chart";
import { navigate } from "../app/router";

/**
 * The field dashboard.
 *
 * Every number on this page is a row the farm's own ingestion path accepted, read back
 * through the BFF. The page's job is to make the *state* of that record legible: how old it
 * is, where each value came from, whether the farm went quiet, and what the farm did not
 * report at all. Nothing is interpolated, and a missing value is a dash with a reason, never
 * a zero.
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

const FRESHNESS_BODY: Record<FreshnessState, MessageKey> = {
  FRESH: "dash.state.freshBody", LATE: "dash.state.lateBody", STALE: "dash.state.staleBody",
  MISSING: "dash.state.missingBody", UNKNOWN: "dash.state.missingBody"
};

const ORIGIN_LABEL: Record<ObservationOrigin, MessageKey> = {
  field_sensor: "dash.source.field", synthetic_demo: "dash.source.synthetic",
  unspecified: "dash.source.unspecified"
};

/** The features this screen knows how to name. A feature it does not know is not shown. */
const METRICS: { feature: string; label: MessageKey; unitFallback: string;
                  tone: "air" | "humidity" | "light" | "co2" | "outdoor" }[] = [
  { feature: "Tair", label: "dash.metric.air", unitFallback: "°C", tone: "air" },
  { feature: "Rhair", label: "dash.metric.humidity", unitFallback: "%RH", tone: "humidity" },
  { feature: "CO2air", label: "dash.metric.co2", unitFallback: "ppm", tone: "co2" },
  { feature: "Iglob", label: "dash.metric.light", unitFallback: "W/m²", tone: "light" },
  { feature: "Tout", label: "dash.metric.outdoorTemp", unitFallback: "°C", tone: "outdoor" },
  { feature: "Rhout", label: "dash.metric.outdoorHumidity", unitFallback: "%RH", tone: "outdoor" },
  { feature: "Windsp", label: "dash.metric.wind", unitFallback: "m/s", tone: "outdoor" },
  { feature: "Rain", label: "dash.metric.rain", unitFallback: "mm", tone: "outdoor" },
  { feature: "VentLee", label: "dash.metric.ventLee", unitFallback: "", tone: "air" },
  { feature: "VentWind", label: "dash.metric.ventWind", unitFallback: "", tone: "air" }
];

function seriesOf(history: ObservationHistoryView | null,
                  feature: string): { t: number; v: number | null }[] {
  if (!history) return [];
  return history.points.map((point) => {
    const value = point.values[feature];
    return { t: Date.parse(point.observedAtUtc),
             v: typeof value === "number" && Number.isFinite(value) ? value : null };
  });
}

function latestValue(points: ObservationPoint[], feature: string): number | null {
  for (let index = points.length - 1; index >= 0; index -= 1) {
    const row: ObservationPoint | undefined = points[index];
    const value = row?.values[feature];
    if (typeof value === "number" && Number.isFinite(value)) return value;
  }
  return null;
}

function ageText(ageSeconds: number | null, t: (key: MessageKey, vars?: Record<string, string | number>) => string,
                 formatNumber: (value: number) => string): string {
  if (ageSeconds === null) return "—";
  if (ageSeconds < 120) return t("dash.age.seconds", { count: formatNumber(Math.round(ageSeconds)) });
  if (ageSeconds < 7200) {
    return t("dash.age.minutes", { count: formatNumber(Math.round(ageSeconds / 60)) });
  }
  if (ageSeconds < 172800) {
    return t("dash.age.hours", { count: formatNumber(Math.round(ageSeconds / 3600)) });
  }
  return t("dash.age.days", { count: formatNumber(Math.round(ageSeconds / 86400)) });
}

function durationText(seconds: number | null, formatNumber: (value: number) => string): string {
  if (seconds === null) return "—";
  if (seconds < 120) return `${formatNumber(Math.round(seconds))} s`;
  if (seconds < 7200) return `${formatNumber(Math.round(seconds / 60))} min`;
  if (seconds < 172800) return `${formatNumber(Math.round(seconds / 3600))} h`;
  return `${formatNumber(Math.round(seconds / 86400))} d`;
}

export function OverviewPage() {
  const { t, formatNumber, formatDateTime } = useI18n();
  const { scope, session, memberships, selectScope } = useSession();
  const [hours, setHours] = useState<WindowHours>(6);
  const [history, setHistory] = useState<ObservationHistoryView | null>(null);
  const [irrigation, setIrrigation] = useState<IrrigationStatusView | null>(null);
  const [ventilation, setVentilation] = useState<VentilationStatusView | null>(null);
  const [farms, setFarms] = useState<FarmRecordView[]>([]);
  const [crops, setCrops] = useState<CropSessionView[]>([]);
  const [requests, setRequests] = useState<CaptureRequestView[] | null>(null);
  const [summary, setSummary] = useState<AlertSummaryView | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [loading, setLoading] = useState(true);
  const [readAtUtc, setReadAtUtc] = useState<string | null>(null);

  // Memoised on the two names, not on the session object: a fresh object per render would
  // re-run the load effect on every render, and the page would never leave "loading".
  const farmName = scope?.farm ?? null;
  const plotName = scope?.plot ?? null;
  const concrete = useMemo(
    () => (farmName && farmName !== "*" && plotName ? { farm: farmName, plot: plotName } : null),
    [farmName, plotName]
  );

  const load = useCallback(async () => {
    if (!concrete) { setLoading(false); return; }
    setLoading(true);
    const [historyResult, irrigationResult, ventilationResult, requestResult, summaryResult,
           farmsResult, cropsResult] = await Promise.all([
      api.observations(concrete, hours),
      api.irrigationStatus(concrete),
      api.ventilationStatus(concrete),
      api.captureRequests(concrete),
      api.alertSummary(concrete),
      api.farms(),
      api.cropSessions(concrete)
    ]);

    if (historyResult.state === "ok") { setHistory(historyResult.data); setFailure(null); }
    else { setHistory(null); setFailure(historyResult); }
    setIrrigation(irrigationResult.state === "ok" ? irrigationResult.data : null);
    setVentilation(ventilationResult.state === "ok" ? ventilationResult.data : null);
    setRequests(requestResult.state === "ok" ? requestResult.data.requests : null);
    setSummary(summaryResult.state === "ok" ? summaryResult.data : null);
    setFarms(farmsResult.state === "ok" ? farmsResult.data.farms : []);
    setCrops(cropsResult.state === "ok" ? cropsResult.data.cropSessions : []);
    setReadAtUtc(new Date().toISOString());
    setLoading(false);
  }, [concrete, hours]);

  useEffect(() => { void load(); }, [load]);

  // With no concrete selection yet (a global principal starts at `*`, which is not a place),
  // the page offers the farms the farm itself lists. It never guesses one, and it never
  // presents the wildcard as if it were a farm.
  useEffect(() => {
    if (concrete) return;
    let cancelled = false;
    void (async () => {
      const result = await api.farms();
      if (cancelled) return;
      setFarms(result.state === "ok" ? result.data.farms : []);
      setLoading(false);
    })();
    return () => { cancelled = true; };
  }, [concrete]);

  const plots = useMemo(() => {
    if (!concrete) return [];
    const record = farms.find((farm) => farm.farm === concrete.farm);
    return record?.plots ?? [];
  }, [farms, concrete]);

  const activeCrop = useMemo(() => {
    if (!concrete) return null;
    const running = crops.filter((crop) => crop.status === "ACTIVE"
      && crop.farm === concrete.farm && crop.plot === concrete.plot);
    return running.length ? running[running.length - 1] : null;
  }, [crops, concrete]);

  const freshness = history?.freshness.state ?? "MISSING";
  const cadenceMs = history?.cadence ? history.cadence.intervalMinutes * 60_000 : null;
  const points = history?.points ?? [];
  const startMs = history?.window ? Date.parse(history.window.startUtc) : Date.now() - hours * 3_600_000;
  const endMs = history?.window ? Date.parse(history.window.endUtc) : Date.now();
  const synthetic = points.length > 0 && points.every((point) => point.origin === "synthetic_demo");
  const anySynthetic = points.some((point) => point.origin === "synthetic_demo");
  const openAlerts = summary ? ["ACTIVE", "ACKNOWLEDGED"]
    .reduce((total, key) => total + (summary.counts[key] ?? 0), 0) : 0;

  const chartMessages = {
    empty: t("dash.chart.empty"),
    summary: t("dash.chart.summary"),
    gap: t("dash.chart.gap"),
    tableCaption: t("dash.chart.table"),
    time: t("dash.chart.time"),
    value: t("dash.chart.value")
  };

  const unitFor = (feature: string, fallback: string) => {
    const last = points.length ? points[points.length - 1] : undefined;
    const reported = last?.units[feature];
    return reported ?? fallback;
  };

  const provenanceFor = (feature: string): MessageKey => {
    const last = points.length ? points[points.length - 1] : undefined;
    // A sample declared synthetic stays labelled synthetic however it reached the payload:
    // saying "field sensor" beside a demonstration value would be the strongest kind of lie.
    if (last?.origin === "synthetic_demo") return "dash.source.synthetic";
    const source = last?.provenance[feature];
    if (source === "field_sensor") return "dash.source.field";
    if (source === "external_provider") return "dash.source.external";
    return "dash.source.unspecified";
  };

  const metricTile = (metric: typeof METRICS[number]) => {
    const value = latestValue(points, metric.feature);
    const unit = unitFor(metric.feature, metric.unitFallback);
    return (
      <div className="metric" key={metric.feature}>
        <span className="metric-label">{t(metric.label)}</span>
        <span className="metric-value" data-missing={value === null ? "true" : undefined}>
          {value === null
            ? <span className="metric-none">{t("dash.notReported")}</span>
            : <>{formatNumber(value, { maximumFractionDigits: 1 })}<span className="metric-unit">{unit}</span></>}
        </span>
        <span className="metric-source">{t(provenanceFor(metric.feature))}</span>
      </div>
    );
  };

  if (!concrete) {
    const places = farms.flatMap((farm) => (farm.plots.length
      ? farm.plots.map((plot) => ({ farm: farm.farm, plot: plot.plot,
                                    label: `${farm.label ?? farm.farm} · ${plot.label ?? plot.plot}` }))
      : [{ farm: farm.farm, plot: null as string | null, label: farm.label ?? farm.farm }]));
    return (
      <>
        <PageHead title={t("overview.title")} lede={t("overview.lede")} eyebrow={t("brand.product")} />
        <StatePanel kind="custom"
                    title={places.length ? t("dash.select.farm") : t("state.unavailable.noFarm.title")}
                    body={places.length ? t("dash.select.hint") : t("state.unavailable.noFarm.body")} />
        {places.length ? (
          <Card>
            <div className="card-head"><h2>{t("dash.select.farm")}</h2></div>
            <div className="chip-row">
              {places.map((place) => (
                <button key={`${place.farm}-${place.plot ?? ""}`} type="button" className="chip"
                        onClick={() => selectScope({ farm: place.farm, plot: place.plot })}>
                  {place.label}
                </button>
              ))}
            </div>
          </Card>
        ) : memberships.filter((membership) => membership.farm !== "*").length ? (
          <Card>
            <div className="card-head"><h2>{t("dash.select.farm")}</h2></div>
            <div className="chip-row">
              {memberships.filter((membership) => membership.farm !== "*").map((membership) => (
                <button key={`${membership.farm}-${membership.plot ?? ""}`} type="button"
                        className="chip"
                        onClick={() => selectScope({ farm: membership.farm, plot: membership.plot })}>
                  {membership.plot ? `${membership.farm} · ${membership.plot}` : membership.farm}
                </button>
              ))}
            </div>
          </Card>
        ) : null}
      </>
    );
  }

  return (
    <>
      <PageHead title={t("overview.title")} lede={t("overview.lede")} eyebrow={t("brand.product")}
                actions={
                  <button type="button" className="btn btn--sm" onClick={() => { void load(); }}>
                    {t("dash.refresh")}
                  </button>
                } />

      {/* ---- selection: the dashboard's scope is named, never guessed ---- */}
      <section className="dash-controls" aria-label={t("dash.select.hint")}>
        <div className="dash-selects">
          <label className="dash-select">
            <span>{t("dash.select.farm")}</span>
            <select value={concrete.farm} aria-label={t("dash.select.farm")}
                    onChange={(event) => {
                      const farm = event.target.value;
                      const record = farms.find((entry) => entry.farm === farm);
                      const plot = record?.plots[0]?.plot ?? null;
                      selectScope({ farm, plot });
                    }}>
              {farms.length === 0
                ? <option value={concrete.farm}>{concrete.farm}</option>
                : farms.map((farm) => (
                  <option key={farm.farm} value={farm.farm}>{farm.label ?? farm.farm}</option>
                ))}
            </select>
          </label>

          <label className="dash-select">
            <span>{t("dash.select.plot")}</span>
            <select value={concrete.plot} aria-label={t("dash.select.plot")}
                    onChange={(event) => selectScope({ farm: concrete.farm, plot: event.target.value })}>
              {plots.length === 0
                ? <option value={concrete.plot}>{concrete.plot}</option>
                : plots.map((plot) => (
                  <option key={plot.plot} value={plot.plot}>{plot.label ?? plot.plot}</option>
                ))}
            </select>
          </label>

          <div className="dash-select dash-select--static">
            <span>{t("dash.select.crop")}</span>
            <strong>{activeCrop?.crop ? t(`setup.crop.active`, { crop: activeCrop.crop })
              : t("dash.select.cropNone")}</strong>
          </div>

          <div className="dash-select dash-select--static">
            <span>{t("dash.window")}</span>
            <div className="chip-row" role="group" aria-label={t("dash.window")}>
              {WINDOWS.map((option) => (
                <button key={option.hours} type="button"
                        className={`chip chip--sm${hours === option.hours ? " chip--on" : ""}`}
                        aria-pressed={hours === option.hours}
                        onClick={() => setHours(option.hours)}>
                  {t(option.key)}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="dash-status">
          <Pill tone={FRESHNESS_TONE[freshness]}>
            {t(FRESHNESS_LABEL[freshness])}
          </Pill>
          <span className="dash-age">
            {t(FRESHNESS_BODY[freshness])}{" "}
            {history ? ageText(history.freshness.ageSeconds, t, formatNumber) : null}
          </span>
          {readAtUtc ? (
            <span className="row-meta">{t("dash.updated", { when: formatDateTime(readAtUtc) })}</span>
          ) : null}
        </div>
      </section>

      {loading ? <StatePanel kind="loading" /> : null}
      {failure ? <FailurePanel failure={failure} onRetry={() => { void load(); }} scopeHint /> : null}

      {!loading && history ? (
        <>
          {anySynthetic ? (
            <div className="notice notice--info" role="status">
              <strong>{t("dash.source.synthetic")}</strong>
              <span>{t("dash.source.syntheticBody")}</span>
            </div>
          ) : null}

          {history.state === "EMPTY" ? (
            <StatePanel kind="custom" title={t("dash.empty.title")} body={t("dash.empty.body")} />
          ) : null}

          {history.irregular && history.largestGapSeconds ? (
            <div className="notice notice--warn" role="status">
              <strong>{t("dash.irregular.title")}</strong>
              <span>{t("dash.irregular", {
                duration: durationText(history.largestGapSeconds, formatNumber)
              })}</span>
            </div>
          ) : null}

          {/* ---- climate: inside the plot, against outside weather ---- */}
          <Card>
            <div className="card-head">
              <h2>{t("dash.blocks.climate")}</h2>
              <Pill tone={synthetic ? "info" : "ok"}>
                {synthetic ? t("dash.source.synthetic") : t("dash.source.field")}
              </Pill>
            </div>
            <p className="card-sub">{t("dash.blocks.climateBody")}</p>
            <div className="metric-grid">
              {METRICS.filter((metric) => ["Tair", "Rhair"].includes(metric.feature)).map(metricTile)}
            </div>
            <div className="chart-stack">
              <Chart points={seriesOf(history, "Tair")} start={startMs} end={endMs}
                     unit={unitFor("Tair", "°C")} label={t("dash.metric.air")}
                     cadenceMs={cadenceMs} tone="air" messages={chartMessages} />
              <Chart points={seriesOf(history, "Rhair")} start={startMs} end={endMs}
                     unit={unitFor("Rhair", "%RH")} label={t("dash.metric.humidity")}
                     cadenceMs={cadenceMs} tone="humidity" messages={chartMessages} />
            </div>
          </Card>

          <div className="grid two">
            <Card>
              <div className="card-head"><h2>{t("dash.blocks.light")}</h2></div>
              <p className="card-sub">{t("dash.blocks.lightBody")}</p>
              <div className="metric-grid metric-grid--single">
                {METRICS.filter((metric) => metric.feature === "Iglob").map(metricTile)}
              </div>
              <Chart points={seriesOf(history, "Iglob")} start={startMs} end={endMs}
                     unit={unitFor("Iglob", "W/m²")} label={t("dash.metric.light")}
                     cadenceMs={cadenceMs} tone="light" messages={chartMessages} />
            </Card>

            <Card>
              <div className="card-head"><h2>{t("dash.blocks.co2")}</h2></div>
              <p className="card-sub">{t("dash.blocks.co2Body")}</p>
              <div className="metric-grid metric-grid--single">
                {METRICS.filter((metric) => metric.feature === "CO2air").map(metricTile)}
              </div>
              <Chart points={seriesOf(history, "CO2air")} start={startMs} end={endMs}
                     unit={unitFor("CO2air", "ppm")} label={t("dash.metric.co2")}
                     cadenceMs={cadenceMs} tone="co2" messages={chartMessages} />
            </Card>
          </div>

          {/* ---- soil: absent, and said so ---- */}
          <Card>
            <div className="card-head">
              <h2>{t("dash.blocks.soil")}</h2>
              <Pill tone="muted">{t("dash.notReported")}</Pill>
            </div>
            <p className="card-sub">{t("dash.blocks.soilBody")}</p>
          </Card>

          <Card>
            <div className="card-head">
              <h2>{t("dash.blocks.outdoor")}</h2>
              <Pill tone="muted">{t("dash.source.external")}</Pill>
            </div>
            <p className="card-sub">{t("dash.blocks.outdoorBody")}</p>
            <div className="metric-grid">
              {METRICS.filter((metric) => ["Tout", "Rhout", "Windsp", "Rain"].includes(metric.feature))
                .map(metricTile)}
            </div>
          </Card>

          {/* ---- the two control loops ---- */}
          <div className="grid two">
            <Card>
              <div className="card-head">
                <h2>{t("dash.irrigation.title")}</h2>
                {irrigation?.simulated ? <Pill tone="muted">{t("dash.irrigation.simulated")}</Pill> : null}
              </div>
              {irrigation?.accounting ? (
                <div className="metric-grid">
                  <div className="metric">
                    <span className="metric-label">{t("dash.irrigation.deliveredToday")}</span>
                    <span className="metric-value">
                      {formatNumber((irrigation.accounting.deliveredTodayMl ?? 0) / 1000,
                                    { maximumFractionDigits: 1 })}
                      <span className="metric-unit">L</span>
                    </span>
                    <span className="metric-source">{irrigation.accounting.today ?? "—"}</span>
                  </div>
                  <div className="metric">
                    <span className="metric-label">{t("dash.irrigation.reservedToday")}</span>
                    <span className="metric-value">
                      {formatNumber((irrigation.accounting.reservedTodayMl ?? 0) / 1000,
                                    { maximumFractionDigits: 1 })}
                      <span className="metric-unit">L</span>
                    </span>
                  </div>
                  <div className="metric">
                    <span className="metric-label">{t("dash.irrigation.uncertainToday")}</span>
                    <span className="metric-value">
                      {formatNumber((irrigation.accounting.uncertainTodayMl ?? 0) / 1000,
                                    { maximumFractionDigits: 1 })}
                      <span className="metric-unit">L</span>
                    </span>
                  </div>
                </div>
              ) : <StatePanel kind="empty" />}
              <p className="row-meta">
                {irrigation?.accounting?.currentCycleStatus ?? t("dash.irrigation.noCycle")}
                {" · "}
                {t("dash.irrigation.operations")}: {formatNumber(irrigation?.operationCount ?? 0)}
              </p>
              <div className="panel-actions">
                <button type="button" className="btn btn--sm" onClick={() => navigate("/irrigation")}>
                  <Icons.droplet size={15} /> {t("dash.irrigation.open")}
                </button>
              </div>
            </Card>

            <Card>
              <div className="card-head">
                <h2>{t("dash.ventilation.title")}</h2>
                <Pill tone="muted">{ventilation?.state?.state ?? t("dash.state.unknown")}</Pill>
              </div>
              <dl className="facts">
                <div>
                  <dt>{t("dash.ventilation.state")}</dt>
                  <dd>{ventilation?.state?.state ?? "—"}</dd>
                </div>
                <div>
                  <dt>{t("dash.ventilation.reported")}</dt>
                  <dd>{ventilation?.state?.reportedState ?? "—"}</dd>
                </div>
                <div>
                  <dt>{t("dash.ventilation.feedback")}</dt>
                  <dd>{ventilation?.fault?.feedbackStatus ?? "—"}</dd>
                </div>
              </dl>
              <p className="row-meta">{t("dash.ventilation.windows")}</p>
              <div className="panel-actions">
                <button type="button" className="btn btn--sm" onClick={() => navigate("/ventilation")}>
                  <Icons.wind size={15} /> {t("dash.ventilation.open")}
                </button>
              </div>
            </Card>
          </div>

          {/* ---- alerts and capture requests ---- */}
          <div className="grid two">
            <Card>
              <div className="card-head">
                <h2>{t("dash.alerts.title")}</h2>
                <Pill tone={openAlerts > 0 ? "warn" : "muted"}>
                  {t("dash.alerts.open")}: {formatNumber(openAlerts)}
                </Pill>
              </div>
              {summary ? (
                <ul className="list">
                  {["ACTIVE", "ACKNOWLEDGED"].map((state) => (
                    <li key={state} className="row-item">
                      <span className="row-title">{t(alertStateKey(state))}</span>
                      <span className="mono">{formatNumber(summary.counts[state] ?? 0)}</span>
                    </li>
                  ))}
                </ul>
              ) : <StatePanel kind="empty" />}
              {summary && openAlerts === 0 ? <p className="row-meta">{t("dash.alerts.empty")}</p> : null}
              <div className="panel-actions">
                <button type="button" className="btn btn--sm" onClick={() => navigate("/alerts")}>
                  <Icons.bell size={15} /> {t("nav.alerts")}
                </button>
              </div>
            </Card>

            <Card>
              <div className="card-head">
                <h2>{t("dash.requests.title")}</h2>
                <Pill tone="info">{t("nav.camera")}</Pill>
              </div>
              {requests && requests.length === 0 ? (
                <p className="row-meta">{t("dash.requests.empty")}</p>
              ) : null}
              {requests && requests.length > 0 ? (
                <ul className="list">
                  {requests.slice(0, 4).map((request) => (
                    <li key={request.requestId} className="row-item">
                      <span className="row-main">
                        <span className="row-title mono">{request.requestId}</span>
                        <span className="row-meta">{formatDateTime(request.requestedAtUtc)}</span>
                      </span>
                      <Pill tone="muted">{request.state ?? "—"}</Pill>
                    </li>
                  ))}
                </ul>
              ) : null}
              <div className="panel-actions">
                <button type="button" className="btn btn--sm" onClick={() => navigate("/camera")}>
                  <Icons.camera size={15} /> {t("dash.camera.open")}
                </button>
              </div>
            </Card>
          </div>

          <p className="dash-source">{t("dash.source.body")}</p>
          {session ? (
            <p className="row-meta">{t("settings.session.expires", { when: formatDateTime(session.expiresAtUtc) })}</p>
          ) : null}
        </>
      ) : null}
    </>
  );
}
