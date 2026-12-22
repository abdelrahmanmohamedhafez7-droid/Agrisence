import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import type { AlertView } from "../api/contract";
import { useI18n } from "../i18n/I18nProvider";
import { statusLabel } from "../i18n/status";
import { alertFactKey, alertStateKey } from "../i18n/catalogue";
import { useSession } from "../state/Session";
import { Button, Card, FailurePanel, PageHead, Pill, StatePanel } from "../components/ui";

const TONE: Record<string, "ok" | "warn" | "danger" | "info" | "muted"> = {
  ACTIVE: "danger", ACKNOWLEDGED: "warn", RESOLVED: "ok", MUTED: "muted"
};

const SEVERITY_TONE: Record<string, "danger" | "warn" | "info" | "muted"> = {
  S1: "danger", S2: "danger", S3: "warn", S4: "info"
};

/** The producer family, in the interface's words — never the raw `g03.capture` string. */
function sourceKey(sourceFamily: string | null): "alerts.source.capture"
  | "alerts.source.scheduler" | "alerts.source.other" {
  if (sourceFamily === "g03.capture") return "alerts.source.capture";
  if (sourceFamily === "g02.ventilation" || sourceFamily === "g02.irrigation"
      || sourceFamily === "g02.scheduler") return "alerts.source.scheduler";
  return "alerts.source.other";
}

type Operation = { atUtc: string; text: string; tone: "ok" | "warn" | "info" };

/**
 * Alerts.
 *
 * An alert is G04's own durable row, admitted from a producer's own durable record. The page
 * can ask for a sweep of exactly one scope, acknowledge one alert, and ask to resolve one —
 * and resolution is only possible when the producer recorded the recovery, so a refusal here
 * is the honest answer rather than a gap to work around. A notification is an *intent*: this
 * page never says one was delivered.
 */
export function AlertsPage() {
  const { t, formatDateTime, formatNumber } = useI18n();
  const { scope } = useSession();
  const [alerts, setAlerts] = useState<AlertView[] | null>(null);
  const [counts, setCounts] = useState<Record<string, number> | null>(null);
  const [delivery, setDelivery] = useState<string | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [actionFailure, setActionFailure] = useState<Failure | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [operations, setOperations] = useState<Operation[]>([]);

  const concrete = scope !== null && scope.farm !== "*";

  const load = useCallback(async () => {
    if (!scope || !concrete) return;
    const [list, summary] = await Promise.all([api.alerts(scope), api.alertSummary(scope)]);
    if (list.state === "ok") setAlerts(list.data.alerts); else setFailure(list);
    if (summary.state === "ok") {
      setCounts(summary.data.counts);
      setDelivery(summary.data.delivery);
    }
  }, [scope, concrete]);

  useEffect(() => { void load(); }, [load]);

  const note = useCallback((text: string, tone: Operation["tone"] = "info") => {
    setOperations((current) => [
      { atUtc: new Date().toISOString(), text, tone }, ...current
    ].slice(0, 8));
  }, []);

  const sync = async () => {
    if (!scope || !concrete) return;
    setSyncing(true);
    setActionFailure(null);
    const result = await api.syncAlerts(scope);
    setSyncing(false);
    if (result.state !== "ok") { setActionFailure(result); return; }
    note(t("alerts.operation.sync", {
      admitted: formatNumber(result.data.admittedCount),
      considered: result.data.capturesConsidered === null
        ? t("common.unknown") : formatNumber(result.data.capturesConsidered)
    }), result.data.admittedCount ? "warn" : "ok");
    if (result.data.delivery) setDelivery(result.data.delivery);
    void load();
  };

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
      note(t(action === "ack" ? "alerts.operation.ack" : "alerts.operation.resolve", {
        kind: t(alertFactKey(alert.factKind))
      }), action === "ack" ? "info" : "ok");
      void load();
    } else setActionFailure(result);
  };

  if (!concrete) {
    return (
      <>
        <PageHead title={t("alerts.title")} lede={t("alerts.lede")} eyebrow={t("nav.group.work")} />
        <StatePanel kind="custom" title={t("camera.needScope.title")}
                    body={t("alerts.needScope")} />
      </>
    );
  }

  return (
    <>
      <PageHead title={t("alerts.title")} lede={t("alerts.lede")} eyebrow={t("nav.group.work")} />

      <Card>
        <div className="card-head">
          <h2>{t("alerts.summary")}</h2>
          <div className="inline">
            <Button size="sm" disabled={syncing} data-action="sync-alerts"
              onClick={() => { void sync(); }}>
              {syncing ? t("common.sending") : t("alerts.sync")}
            </Button>
            <Button size="sm" onClick={() => { void load(); }}>{t("common.reload")}</Button>
          </div>
        </div>
        <div className="grid three">
          {["ACTIVE", "ACKNOWLEDGED", "RESOLVED", "MUTED"].map((state) => (
            <div className="stat" key={state}>
              <span className="stat-value">{counts ? formatNumber(counts[state] ?? 0) : "—"}</span>
              <span className="stat-label">{t(alertStateKey(state))}</span>
            </div>
          ))}
        </div>
        <p className="row-meta">{t("alerts.sync.body")}</p>
        <p className="row-meta">
          {delivery === "disabled" ? t("alerts.delivery.disabled") : t("alerts.delivery.unknown")}
        </p>
      </Card>

      {failure ? <FailurePanel failure={failure} onRetry={() => { void load(); }} scopeHint /> : null}
      {actionFailure ? <FailurePanel failure={actionFailure} onRetry={() => { void load(); }} /> : null}
      {actionFailure?.state === "conflict" ? (
        <p className="row-meta">{t("alerts.resolve.needsEvidence")}</p>
      ) : null}

      <Card>
        {alerts === null ? <p className="muted">{t("common.loading")}</p> : null}
        {alerts && alerts.length === 0 ? (
          <StatePanel kind="custom" title={t("alerts.empty")} body={t("alerts.empty.body")} />
        ) : null}
        {alerts && alerts.length > 0 ? (
          <ul className="list">
            {alerts.map((alert) => (
              <li key={alert.alertId} className="row-item">
                <span className="row-main">
                  <span className="row-title">{t(alertFactKey(alert.factKind))}</span>
                  <span className="row-meta">
                    {t(sourceKey(alert.sourceFamily))}
                    {` · ${t("alerts.firstSeen")} ${formatDateTime(alert.firstSeenUtc)}`}
                    {alert.occurrences && alert.occurrences > 1
                      ? ` · ${t("alerts.occurrences", { count: formatNumber(alert.occurrences) })}`
                      : ""}
                  </span>
                  {alert.factKind === "inference_degraded" ? (
                    <span className="row-meta">{t("alerts.inferenceUnavailable")}</span>
                  ) : null}
                  {alert.state === "RESOLVED" && alert.resolvedUtc ? (
                    <span className="row-meta">
                      {t("alerts.resolvedOn")} {formatDateTime(alert.resolvedUtc)}
                    </span>
                  ) : null}
                  {alert.state === "ACKNOWLEDGED" && alert.ackedUtc ? (
                    <span className="row-meta">
                      {t("alerts.ackedOn")} {formatDateTime(alert.ackedUtc)}
                    </span>
                  ) : null}
                </span>
                <span className="inline">
                  {alert.severity ? (
                    <Pill tone={SEVERITY_TONE[alert.severity] ?? "muted"}>
                      {statusLabel(t, alert.severity)}
                    </Pill>
                  ) : null}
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

      {operations.length ? (
        <Card>
          <div className="card-head">
            <h2>{t("alerts.operations.title")}</h2>
          </div>
          <ul className="list">
            {operations.map((operation, index) => (
              <li key={`${operation.atUtc}-${index}`} className="row-item">
                <span className="row-main">
                  <span className="row-title">{operation.text}</span>
                  <span className="row-meta">{formatDateTime(operation.atUtc)}</span>
                </span>
                <Pill tone={operation.tone}>{t("alerts.operations.thisSession")}</Pill>
              </li>
            ))}
          </ul>
          <p className="row-meta">{t("alerts.operations.body")}</p>
        </Card>
      ) : null}
    </>
  );
}
