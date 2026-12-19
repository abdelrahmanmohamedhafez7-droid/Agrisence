import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { AlertSummaryView, CaptureRequestView } from "../api/contract";
import type { Failure } from "../api/client";
import { useI18n } from "../i18n/I18nProvider";
import { alertStateKey } from "../i18n/catalogue";
import { useSession } from "../state/Session";
import { Card, FailurePanel, Icons, PageHead, Pill, Stat, StatePanel } from "../components/ui";
import { navigate } from "../app/router";

export function OverviewPage() {
  const { t, formatNumber, formatDateTime } = useI18n();
  const { scope, session } = useSession();
  const [requests, setRequests] = useState<CaptureRequestView[] | null>(null);
  const [summary, setSummary] = useState<AlertSummaryView | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    if (!scope) { setLoading(false); return; }
    setLoading(true);
    const [requestResult, summaryResult] = await Promise.all([
      api.captureRequests(scope),
      api.alertSummary(scope)
    ]);
    if (requestResult.state === "ok") setRequests(requestResult.data.requests);
    else setFailure(requestResult);
    if (summaryResult.state === "ok") setSummary(summaryResult.data);
    setLoading(false);
  }, [scope]);

  useEffect(() => { void load(); }, [load]);

  const openAlerts = summary ? ["ACTIVE", "ACKNOWLEDGED"]
    .reduce((total, key) => total + (summary.counts[key] ?? 0), 0) : 0;

  return (
    <>
      <PageHead title={t("overview.title")} lede={t("overview.lede")} eyebrow={t("brand.product")} />

      <Card>
        <div className="card-head">
          <h2>{t("overview.scope.title")}</h2>
          <Pill tone={scope ? "ok" : "warn"}>
            {scope ? (scope.plot ? `${scope.farm} · ${scope.plot}` : scope.farm)
              : t("state.unavailable.noFarm.title")}
          </Pill>
        </div>
        <p className="card-sub">{t("overview.scope.body")}</p>
        {session ? (
          <p className="row-meta" style={{ marginBlockStart: "var(--space-3)" }}>
            {t("settings.session.expires", { when: formatDateTime(session.expiresAtUtc) })}
          </p>
        ) : null}
      </Card>

      {loading ? <StatePanel kind="loading" /> : null}
      {failure ? <FailurePanel failure={failure} onRetry={() => { void load(); }} scopeHint /> : null}

      {!loading && !failure ? (
        <div className="grid three">
          <Card>
            <Stat value={requests ? formatNumber(requests.length) : "—"}
                  label={t("overview.requests.title")} />
            <p className="card-sub" style={{ marginBlockStart: "var(--space-3)" }}>
              {t("overview.requests.body")}
            </p>
          </Card>
          <Card>
            <Stat value={summary ? formatNumber(openAlerts) : "—"}
                  label={t("overview.alerts.title")} />
            <p className="card-sub" style={{ marginBlockStart: "var(--space-3)" }}>
              {t("overview.alerts.body")}
            </p>
          </Card>
          <Card>
            <Stat value="—" label={t("overview.readings.title")} />
            <p className="card-sub" style={{ marginBlockStart: "var(--space-3)" }}>
              {t("overview.readings.body")}
            </p>
          </Card>
        </div>
      ) : null}

      <div className="grid two">
        <Card>
          <div className="card-head">
            <h2>{t("overview.requests.title")}</h2>
            <Pill tone="info">{t("nav.camera")}</Pill>
          </div>
          {requests && requests.length === 0 ? (
            <StatePanel kind="custom" title={t("camera.requests.empty")} body="" />
          ) : null}
          {requests && requests.length > 0 ? (
            <ul className="list">
              {requests.slice(0, 4).map((request) => (
                <li key={request.requestId} className="row-item">
                  <span className="row-main">
                    <span className="row-title mono">{request.requestId}</span>
                    <span className="row-meta">{formatDateTime(request.requestedAtUtc)}</span>
                  </span>
                  <Pill tone="muted">{request.state}</Pill>
                </li>
              ))}
            </ul>
          ) : null}
          <div className="panel-actions">
            <button type="button" className="btn btn--sm" onClick={() => navigate("/camera")}>
              <Icons.camera size={15} /> {t("nav.camera")}
            </button>
            <button type="button" className="btn btn--sm" onClick={() => navigate("/alerts")}>
              <Icons.bell size={15} /> {t("nav.alerts")}
            </button>
          </div>
        </Card>

        <Card>
          <div className="card-head"><h2>{t("alerts.summary")}</h2></div>
          {summary ? (
            <ul className="list">
              {["ACTIVE", "ACKNOWLEDGED", "RESOLVED", "MUTED"].map((state) => (
                <li key={state} className="row-item">
                  <span className="row-title">{t(alertStateKey(state))}</span>
                  <span className="mono">{formatNumber(summary.counts[state] ?? 0)}</span>
                </li>
              ))}
            </ul>
          ) : <StatePanel kind="empty" />}
        </Card>
      </div>
    </>
  );
}
