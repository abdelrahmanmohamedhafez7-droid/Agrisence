/**
 * UX-CP05-E: the report.
 *
 * A printable document, not a screen with a print button. It composes only what the farm told
 * this browser: the plot's crop, the pump lane's accounting and operation history, each
 * window's own state, the most recent captures, and the last journey answer this device ran.
 *
 * The PDF is produced by the browser's own print engine — the platform's Arabic shaping and
 * bidi are better than anything this repository could hand-roll, and no font is redistributed.
 * What this file owes in return is a document that *prints* correctly: explicit page breaks,
 * `@page` margins, a repeated header, charts drawn as inline SVG (which carries across the
 * print boundary and does not depend on a canvas being rasterised at the right scale), and a
 * declared reading direction per language.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import type {
  CaptureHistoryRow, CropSessionView, FarmRecordView, IrrigationStatusView,
  JourneyAnswer, VentilationStatusView
} from "../api/contract";
import { useI18n } from "../i18n/I18nProvider";
import { useSession } from "../state/Session";
import { readLastJourney } from "../state/lastJourney";
import { JourneyReading } from "./Journeys";
import { Button, Card, FailurePanel, PageHead, Pill, StatePanel } from "../components/ui";

type Loaded = {
  farms: FarmRecordView[];
  seasons: CropSessionView[];
  status: IrrigationStatusView | null;
  windowA: VentilationStatusView | null;
  windowB: VentilationStatusView | null;
  captures: CaptureHistoryRow[];
  failures: Failure[];
};

const EMPTY: Loaded = { farms: [], seasons: [], status: null, windowA: null, windowB: null,
  captures: [], failures: [] };

/**
 * Three honest water numbers: delivered, uncertain, reserved.
 *
 * Where the farm keeps a day's accounting that is the source. Where it does not, the same three
 * figures are summed from the operations this plot actually recorded — and the caption says
 * which of the two the reader is looking at, because they are not the same quantity.
 */
/** The tail of an operation's reference — enough to correlate, not a machine identifier. */
function reference(operationId: string | null | undefined): string {
  if (!operationId) return "—";
  return `…${operationId.slice(-8)}`;
}

function WaterBars({ status }: { status: IrrigationStatusView }) {
  const { t, formatNumber } = useI18n();
  const accounting = status.accounting;
  const history = status.history ?? [];
  const summed = history.reduce((total, row) => ({
    delivered: total.delivered + (row.deliveredMl ?? 0),
    uncertain: total.uncertain + (row.uncertainMl ?? 0),
    reserved: total.reserved + (row.reservedMl ?? 0)
  }), { delivered: 0, uncertain: 0, reserved: 0 });
  const figures = accounting
    ? { delivered: accounting.deliveredTodayMl, uncertain: accounting.uncertainTodayMl,
        reserved: accounting.reservedTodayMl }
    : summed;
  if (!accounting && history.length === 0) return null;
  const source = accounting ? t("reports.chart.today") : t("reports.chart.recorded");
  const rows = [
    { key: "delivered", label: t("reports.chart.delivered"),
      value: figures.delivered, tone: "var(--ok, #2f7d32)" },
    { key: "uncertain", label: t("reports.chart.uncertain"),
      value: figures.uncertain, tone: "var(--warn, #b26a00)" },
    { key: "reserved", label: t("reports.chart.reserved"),
      value: figures.reserved, tone: "var(--info, #2b6cb0)" }
  ];
  const max = Math.max(1, ...rows.map((row) => row.value ?? 0));
  const caption = `${t("reports.chart.caption", { source })}`;
  const width = 520;
  const height = 132;
  const barHeight = 26;
  return (
    <>
    <svg className="report-chart" viewBox={`0 0 ${width} ${height}`} role="img"
         aria-label={t("reports.chart.aria")}>
      {rows.map((row, index) => {
        const y = 6 + index * (barHeight + 12);
        const value = row.value ?? 0;
        const barWidth = Math.max(1, Math.round((value / max) * (width - 210)));
        return (
          <g key={row.key}>
            <text x="0" y={y + 17} className="chart-label">{row.label}</text>
            <rect x="150" y={y} width={width - 210} height={barHeight} rx="3"
                  className="chart-track" />
            <rect x="150" y={y} width={barWidth} height={barHeight} rx="3" fill={row.tone} />
            <text x={width - 54} y={y + 17} className="chart-value">
              {`${formatNumber(value)} ml`}
            </text>
          </g>
        );
      })}
    </svg>
    <p className="hint">{caption}</p>
    </>
  );
}

/**
 * Which plot this document is about.
 *
 * An owner's scope is "every farm", which is a role, not a plot. The document does not guess a
 * *farm*: it takes the explicitly selected plot when there is one, else the first plot the farm
 * itself lists, and says on the page that it did so.
 */
function resolveTarget(scope: { farm: string; plot?: string | null } | null,
                       farms: FarmRecordView[]): { farm: string; plot: string; derived: boolean } | null {
  if (scope && scope.farm !== "*" && scope.plot) {
    return { farm: scope.farm, plot: scope.plot, derived: false };
  }
  const named = scope && scope.farm !== "*" ? scope.farm : null;
  const order = named ? [named, ...farms.map((farm) => farm.farm)] : farms.map((farm) => farm.farm);
  for (const farm of order) {
    const record = farms.find((row) => row.farm === farm);
    const plot = (record?.plots ?? []).find((row) => row.plot);
    if (record && plot) return { farm: record.farm, plot: plot.plot, derived: true };
  }
  return null;
}

export function ReportsPage() {
  const { t, locale, formatDateTime, formatNumber, dir } = useI18n();
  const { scope } = useSession();
  const [loaded, setLoaded] = useState<Loaded>(EMPTY);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [busy, setBusy] = useState(true);
  const [answer, setAnswer] = useState<JourneyAnswer | null>(null);

  const [target, setTarget] = useState<{ farm: string; plot: string; derived: boolean } | null>(null);

  const load = useCallback(async () => {
    setBusy(true);
    const failures: Failure[] = [];
    const farmsResult = await api.farms();
    if (farmsResult.state !== "ok") failures.push(farmsResult);
    const seasonsResult = await api.cropSessions();
    if (seasonsResult.state !== "ok") failures.push(seasonsResult);
    const resolved = resolveTarget(scope, farmsResult.state === "ok" ? farmsResult.data.farms : []);
    setTarget(resolved);

    let status: IrrigationStatusView | null = null;
    let windowA: VentilationStatusView | null = null;
    let windowB: VentilationStatusView | null = null;
    let captures: CaptureHistoryRow[] = [];

    if (resolved) {
      const [statusResult, aResult, bResult, captureResult] = await Promise.all([
        api.irrigationStatus(resolved),
        api.ventilationStatus(resolved, "a"),
        api.ventilationStatus(resolved, "b"),
        api.captureHistory(resolved, 6)
      ]);
      if (statusResult.state === "ok") status = statusResult.data; else failures.push(statusResult);
      if (aResult.state === "ok") windowA = aResult.data; else failures.push(aResult);
      if (bResult.state === "ok") windowB = bResult.data; else failures.push(bResult);
      if (captureResult.state === "ok") captures = captureResult.data.captures; else failures.push(captureResult);
    }

    setLoaded({
      farms: farmsResult.state === "ok" ? farmsResult.data.farms : [],
      seasons: seasonsResult.state === "ok" ? seasonsResult.data.cropSessions : [],
      status, windowA, windowB, captures, failures
    });
    setFailure(failures[0] ?? null);
    setBusy(false);
  }, [scope?.farm, scope?.plot]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => { setAnswer(readLastJourney()); }, [loaded]);

  const plotRecord = useMemo(() => {
    if (!target) return null;
    for (const farm of loaded.farms) {
      if (farm.farm !== target.farm) continue;
      const plot = (farm.plots ?? []).find((row) => row.plot === target.plot);
      if (plot) return { farm, plot };
    }
    return null;
  }, [loaded.farms, target?.farm, target?.plot]);

  const season = useMemo(() => {
    if (!target) return null;
    return loaded.seasons.find((row) => row.farm === target.farm && row.plot === target.plot
      && row.status === "ACTIVE") ?? null;
  }, [loaded.seasons, target?.farm, target?.plot]);

  const generatedAt = formatDateTime(new Date().toISOString());

  return (
    <>
      <div className="no-print">
        <PageHead title={t("reports.title")} lede={t("reports.lede")} eyebrow={t("nav.group.account")}
                  actions={
                    <div className="inline">
                      <Button variant="primary" onClick={() => window.print()} disabled={busy}>
                        {t("reports.print")}
                      </Button>
                      <Button onClick={() => void load()} disabled={busy}>
                        {t("common.refresh")}
                      </Button>
                    </div>
                  } />
        <Card>
          <p className="hint">{t("reports.print.hint")}</p>
          <p className="hint">{t("reports.print.scope")}</p>
          {failure ? <FailurePanel failure={failure} /> : null}
          {!target ? <StatePanel kind="custom" title={t("reports.noScope.title")}
                                 body={t("reports.noScope.body")} /> : null}
        </Card>
      </div>

      <article className="report" dir={dir} lang={locale}>
        <header className="report-head">
          <div>
            <p className="eyebrow">{t("reports.doc.eyebrow")}</p>
            <h1>{t("reports.doc.title")}</h1>
            <p className="report-meta">
              {target ? `${target.farm} · ${target.plot}` : t("reports.noScope.title")}
            </p>
            <p className="report-meta">{t("reports.doc.generated", { at: generatedAt })}</p>
            {target?.derived ? <p className="report-meta">{t("reports.scope.derived")}</p> : null}
          </div>
          <div className="report-stamp">
            <Pill tone="muted">{t("reports.doc.prototype")}</Pill>
            <p className="hint">{t("reports.doc.noActuation")}</p>
          </div>
        </header>

        <section className="report-section">
          <h2>{t("reports.doc.crop")}</h2>
          <dl className="facts">
            <div>
              <dt>{t("reports.field.shelter")}</dt>
              <dd>{plotRecord?.plot.environment
                ? t(`journeys.env.${plotRecord.plot.environment}` as never)
                : t("reports.field.undeclared")}</dd>
            </div>
            <div>
              <dt>{t("reports.field.crop")}</dt>
              <dd>{season?.crop ?? t("reports.field.noSeason")}</dd>
            </div>
            <div>
              <dt>{t("reports.field.started")}</dt>
              <dd>{season && season.startedAt !== null
                ? formatDateTime(new Date(season.startedAt).toISOString())
                : t("common.unknown")}</dd>
            </div>
            <div>
              <dt>{t("reports.field.reporting")}</dt>
              <dd>{t("reports.field.reportingValue", {
                requests: String(loaded.captures.length),
                operations: String(loaded.status?.operationCount ?? 0)
              })}</dd>
            </div>
          </dl>
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.water")}</h2>
          {loaded.status ? (
            <>
              <WaterBars status={loaded.status} />
              <dl className="facts">
                <div>
                  <dt>{t("irrigation.deliveredToday")}</dt>
                  <dd>{`${formatNumber(loaded.status.accounting?.deliveredTodayMl ?? 0)} ml`}</dd>
                </div>
                <div>
                  <dt>{t("irrigation.uncertainToday")}</dt>
                  <dd>{`${formatNumber(loaded.status.accounting?.uncertainTodayMl ?? 0)} ml`}</dd>
                </div>
                <div>
                  <dt>{t("irrigation.deliveredLifetime")}</dt>
                  <dd>{`${formatNumber(loaded.status.accounting?.deliveredLifetimeMl ?? 0)} ml`}</dd>
                </div>
              </dl>
              {loaded.status.history.length ? (
                <table className="report-table">
                  <thead>
                    <tr>
                      <th>{t("reports.table.operation")}</th>
                      <th>{t("reports.table.status")}</th>
                      <th>{t("reports.table.dose")}</th>
                      <th>{t("reports.table.delivered")}</th>
                      <th>{t("reports.table.recorded")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {loaded.status.history.map((row) => (
                      <tr key={row.operationId ?? row.createdAtUtc}>
                        {/* A trace reference, not an identifier dump: enough to find the
                            record beside the farm's own ledger, no more. */}
                        <td className="mono">{reference(row.operationId)}</td>
                        <td>{row.status ?? "—"}</td>
                        <td>{`${formatNumber(row.doseMl ?? 0)} ml`}</td>
                        <td>{`${formatNumber(row.deliveredMl ?? 0)} ml`}</td>
                        <td>
                          {row.createdAtUtc === null ? "—"
                            : formatDateTime(new Date(row.createdAtUtc).toISOString())}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p className="hint">{t("reports.table.empty")}</p>
              )}
              <p className="hint">
                {loaded.status.accounting?.note ?? t("irrigation.record.note")}
              </p>
            </>
          ) : <p className="hint">{t("reports.water.unavailable")}</p>}
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.air")}</h2>
          <table className="report-table">
            <thead>
              <tr>
                <th>{t("reports.table.window")}</th>
                <th>{t("reports.table.state")}</th>
                <th>{t("reports.table.trusted")}</th>
                <th>{t("reports.table.feedback")}</th>
              </tr>
            </thead>
            <tbody>
              {([["a", loaded.windowA], ["b", loaded.windowB]] as const).map(([name, view]) => (
                <tr key={name}>
                  <td>{t("reports.window", { name })}</td>
                  <td>{view?.state?.state ?? t("common.unknown")}</td>
                  <td>{view?.state
                    ? (view.state.positionTrusted ? t("common.yes") : t("common.no"))
                    : t("common.unknown")}</td>
                  <td>{view?.fault?.feedbackStatus ?? t("common.unknown")}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="hint">{t("reports.air.note")}</p>
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.journey")}</h2>
          {answer ? (
            <>
              <p className="report-meta">
                {t("reports.journey.about", {
                  environment: answer.environment, scenario: answer.scenario
                })}
              </p>
              <JourneyReading answer={answer} />
            </>
          ) : <p className="hint">{t("reports.journey.none")}</p>}
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.captures")}</h2>
          {loaded.captures.length ? (
            <table className="report-table">
              <thead>
                <tr>
                  <th>{t("reports.table.capture")}</th>
                  <th>{t("reports.table.crop")}</th>
                  <th>{t("reports.table.receipt")}</th>
                  <th>{t("reports.table.recorded")}</th>
                </tr>
              </thead>
              <tbody>
                {loaded.captures.map((row) => (
                  <tr key={row.captureId}>
                    <td className="mono">{row.captureId.slice(0, 18)}</td>
                    <td>{row.crop ?? t("common.unknown")}</td>
                    <td>{row.receiptId ? t("common.yes") : t("common.no")}</td>
                    <td>{row.admittedAtUtc ? formatDateTime(row.admittedAtUtc) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <p className="hint">{t("reports.captures.empty")}</p>}
        </section>

        <section className="report-section">
          <h2>{t("reports.doc.limits")}</h2>
          <ul className="list">
            {[
              "reports.limit.noActuation",
              "reports.limit.provisional",
              "reports.limit.unverifiedSoil",
              "reports.limit.notPermit",
              "reports.limit.uncertainWater",
              "reports.limit.noForecast"
            ].map((key) => (
              <li key={key} className="row-item">
                <span className="row-main"><span className="row-title">{t(key as never)}</span></span>
              </li>
            ))}
          </ul>
        </section>

        <footer className="report-foot">
          <p>{t("reports.doc.footer", { at: generatedAt })}</p>
        </footer>
      </article>
    </>
  );
}
