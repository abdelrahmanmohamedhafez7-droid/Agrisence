import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import type { AlertView } from "../api/contract";
import { useI18n } from "../i18n/I18nProvider";
import { alertFactKey, alertStateKey } from "../i18n/catalogue";
import { useSession } from "../state/Session";
import { Button, Card, FailurePanel, PageHead, Pill, StatePanel } from "../components/ui";

const TONE: Record<string, "ok" | "warn" | "danger" | "info" | "muted"> = {
  ACTIVE: "danger", ACKNOWLEDGED: "warn", RESOLVED: "ok", MUTED: "muted"
};

export function AlertsPage() {
  const { t, formatDateTime, formatNumber } = useI18n();
  const { scope } = useSession();
  const [alerts, setAlerts] = useState<AlertView[] | null>(null);
  const [counts, setCounts] = useState<Record<string, number> | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [actionFailure, setActionFailure] = useState<Failure | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!scope) return;
    const [list, summary] = await Promise.all([api.alerts(scope), api.alertSummary(scope)]);
    if (list.state === "ok") setAlerts(list.data.alerts); else setFailure(list);
    if (summary.state === "ok") setCounts(summary.data.counts);
  }, [scope]);

  useEffect(() => { void load(); }, [load]);

  const act = async (alert: AlertView, action: "ack" | "resolve") => {
    setBusyId(alert.alertId);
    setActionFailure(null);
    // The fence is the version this page actually saw. If the farm reported none, the act
    // names none: inventing a 0 would be a fence against a version nobody observed.
    const result = action === "ack"
      ? await api.acknowledge(alert.alertId, alert.version)
      : await api.resolve(alert.alertId, alert.version);
    setBusyId(null);
    if (result.state === "ok") {
      setAlerts((current) => (current ?? []).map(
        (entry) => (entry.alertId === alert.alertId ? result.data : entry)));
      void load();
    } else setActionFailure(result);
  };

  return (
    <>
      <PageHead title={t("alerts.title")} lede={t("alerts.lede")} eyebrow={t("nav.group.work")} />

      <Card>
        <div className="card-head">
          <h2>{t("alerts.summary")}</h2>
          <Button size="sm" onClick={() => { void load(); }}>{t("common.reload")}</Button>
        </div>
        <div className="grid three">
          {["ACTIVE", "ACKNOWLEDGED", "RESOLVED", "MUTED"].map((state) => (
            <div className="stat" key={state}>
              <span className="stat-value">{counts ? formatNumber(counts[state] ?? 0) : "—"}</span>
              <span className="stat-label">{t(alertStateKey(state))}</span>
            </div>
          ))}
        </div>
      </Card>

      {failure ? <FailurePanel failure={failure} onRetry={() => { void load(); }} scopeHint /> : null}
      {actionFailure ? <FailurePanel failure={actionFailure} onRetry={() => { void load(); }} /> : null}

      <Card>
        {alerts && alerts.length === 0 ? <StatePanel kind="custom" title={t("alerts.empty")} body="" /> : null}
        {alerts && alerts.length > 0 ? (
          <ul className="list">
            {alerts.map((alert) => (
              <li key={alert.alertId} className="row-item">
                <span className="row-main">
                  <span className="row-title">{t(alertFactKey(alert.factKind))}</span>
                  <span className="row-meta">
                    {t("alerts.firstSeen")} {formatDateTime(alert.firstSeenUtc)}
                    {alert.occurrences && alert.occurrences > 1
                      ? ` · ${t("alerts.occurrences", { count: formatNumber(alert.occurrences) })}`
                      : ""}
                    {alert.version !== null
                      ? ` · ${t("alerts.version", { version: formatNumber(alert.version) })}`
                      : ""}
                  </span>
                  {alert.factKind === "inference_degraded" ? (
                    <span className="row-meta">{t("alerts.inferenceUnavailable")}</span>
                  ) : null}
                </span>
                <span className="inline">
                  <Pill tone={TONE[alert.state ?? ""] ?? "muted"}>
                    {t(alertStateKey(alert.state ?? ""))}
                  </Pill>
                  {alert.state === "ACTIVE" ? (
                    <Button size="sm" disabled={busyId === alert.alertId}
                            onClick={() => { void act(alert, "ack"); }}>
                      {t("alerts.acknowledge")}
                    </Button>
                  ) : null}
                  {alert.state === "ACKNOWLEDGED" ? (
                    <Button size="sm" variant="primary" disabled={busyId === alert.alertId}
                            onClick={() => { void act(alert, "resolve"); }}
                            title={t("alerts.resolve.hint")}>
                      {t("alerts.resolve")}
                    </Button>
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
        ) : null}
      </Card>
    </>
  );
}
