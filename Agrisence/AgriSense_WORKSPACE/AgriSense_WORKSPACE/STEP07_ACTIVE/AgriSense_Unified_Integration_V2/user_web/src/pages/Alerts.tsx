/**
 * Alerts: problems the farm has recorded for one place.
 *
 *  - An alert is the farm's own record. This page can ask the farm to read its records again, say
 *    that somebody has seen an alert, and ask the farm to close one. It can add none itself.
 *  - Having seen an alert does not end the problem. The farm closes one only on its own record that
 *    the problem ended, so a refusal to close is an answer and not a fault.
 *  - A record, a planned message and a delivered message are three things. Nothing here says that
 *    anybody was told.
 */
import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import type { AccountView, AlertSummaryView, AlertView, FarmRecordView } from "../api/contract";
import { navigate } from "../app/router";
import { Button, Card, FailurePanel, Icons, PageHead, Pill, StatePanel } from "../components/ui";
import type { PillTone } from "../components/ui";
import { alertFactKey, alertStateKey } from "../i18n/catalogue";
import type { MessageKey } from "../i18n/catalogue";
import { useI18n } from "../i18n/I18nProvider";
import { statusLabel } from "../i18n/status";
import { useReads } from "../state/live";
import { useFarmZone } from "../state/farmZone";
import { mayDo } from "../state/places";
import { useSession } from "../state/Session";
import { ChoosePlace } from "./Overview";

const TONE: Record<string, PillTone> = { ACTIVE: "danger", ACKNOWLEDGED: "warn", RESOLVED: "ok" };
const SEVERITY: Record<string, PillTone> = { S1: "danger", S2: "warn", INFO: "info" };
const RANK: Record<string, number> = { S1: 0, S2: 1, INFO: 2 };
const STATES = ["ACTIVE", "ACKNOWLEDGED", "RESOLVED"] as const;
const PHOTO = new Set(["capture_failed", "upload_failed", "inference_degraded"]);
const HINTED = new Set(["tank_low", "no_flow", "reading_invalid", "reading_stale", "device_offline", "window_unknown", "capture_failed",
  "upload_failed", "inference_degraded", "g02_terminal_failure", "g02_blocked_dependency", "g02_outcome_uncertain"]);
/** The farm looked for its own record that the problem ended, and has none it can use. */
const NOT_OVER = /^(NO_RECOVERY_EVENT|RECOVERY_|RESOLUTION_EVIDENCE_REQUIRED|EVIDENCE_NOT_DURABLE)/;

/** What an act that did not succeed means for the person who asked. */
function why(failure: Failure): MessageKey {
  const code = "code" in failure ? failure.code ?? "" : "";
  if (NOT_OVER.test(code)) return "alerts.said.notOver";
  if (failure.state === "conflict") return "alerts.said.changed";
  if (failure.state === "denied" || failure.state === "unauthenticated") return "alerts.said.denied";
  if (failure.state === "invalid" || failure.state === "notFound") return "alerts.said.refused";
  return "alerts.said.lost";
}

type Reads = { farms: { farms: FarmRecordView[] }; account: AccountView; list: { alerts: AlertView[] }; summary: AlertSummaryView };

export function AlertsPage() {
  const { session, scope } = useSession();
  if (!scope || scope.farm === "*") return <ChoosePlace farm={null} />;
  const plot = scope.plot === "*" ? null : scope.plot;
  const key = `${session?.actor.id}::${scope.farm}::${plot}`;
  // Another account or place is another page: no row, act or answer carries over.
  return <PlaceAlerts key={key} id={key} farm={scope.farm} plot={plot} />;
}

function PlaceAlerts({ id, farm, plot }: { id: string; farm: string; plot: string | null }) {
  const { t, formatNumber } = useI18n();
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  const place = { farm, plot };
  const reads = useReads<Reads>(id, {
    farms: { id: "farms", every: 300_000, within: 15_000, read: () => api.farms() },
    account: { id: "account", every: 300_000, within: 15_000, read: () => api.account() },
    list: { id: "list", every: 60_000, within: 15_000, read: () => api.alerts(place) },
    summary: { id: "summary", every: 60_000, within: 15_000, read: (signal) => api.alertSummary(place, signal) }
  });
  const { farms, account, list, summary } = reads.slots;
  const [busy, setBusy] = useState<string | null>(null);
  const [said, setSaid] = useState<Record<string, { key: MessageKey; good: boolean }>>({});
  /** What the farm answered to an act, until the list has caught up with it. */
  const [newer, setNewer] = useState<Record<string, AlertView>>({});
  const [looked, setLooked] = useState<{ lines: string[]; care: boolean } | null>(null);

  const record = farms?.data?.farms?.find((entry) => entry.farm === farm);
  const { when, bare, name: zone } = useFarmZone(farms ? record?.timezone ?? null : undefined);
  const nameOf = (code: string | null) => (code ? record?.plots?.find((entry) => entry.plot === code)?.label ?? code : t("alerts.whole"));
  const readOnly = account?.data?.scopes ? !mayDo(account.data, "alerts:act", farm, plot) : false;

  const alerts = list?.data ? list.data.alerts.map((row) => {
    const own = newer[row.alertId];
    return own && (own.version ?? 0) > (row.version ?? 0) ? own : row;
  }) : null;
  const counted = (state: string) => (alerts ?? []).filter((row) => row.state === state).length;
  const latest = (a: AlertView, b: AlertView) => String(b.lastSeenUtc ?? b.firstSeenUtc ?? "").localeCompare(String(a.lastSeenUtc ?? a.firstSeenUtc ?? ""));
  const open = (alerts ?? []).filter((row) => row.state !== "RESOLVED").sort((a, b) =>
    Number(a.state === "ACKNOWLEDGED") - Number(b.state === "ACKNOWLEDGED") || (RANK[a.severity ?? ""] ?? 3) - (RANK[b.severity ?? ""] ?? 3) || latest(a, b));
  const ended = (alerts ?? []).filter((row) => row.state === "RESOLVED").sort(latest);
  const delivery = summary?.data?.delivery;

  const look = async () => {
    setBusy("look"); setLooked(null);
    const result = await api.syncAlerts(place);
    if (!alive.current) return;
    setBusy(null);
    if (result.state !== "ok") {
      setLooked({ lines: [t(result.state === "denied" ? "alerts.said.denied" : "alerts.look.failed")], care: true });
    } else {
      const unread = result.data.unreadCount ?? 0;
      setLooked({ care: unread > 0, lines: [
        result.data.admittedCount ? t("alerts.found.new", { count: formatNumber(result.data.admittedCount) }) : t("alerts.found.none"),
        ...(result.data.oldCount ? [t("alerts.found.old", { count: formatNumber(result.data.oldCount) })] : []),
        ...(unread ? [t("alerts.found.unread", { count: formatNumber(unread) })] : [])] });
    }
    reads.check();
  };
  const act = async (alert: AlertView, what: "ack" | "resolve") => {
    setBusy(alert.alertId);
    setSaid(({ [alert.alertId]: _, ...rest }) => rest);
    // The act names the version this page saw, so it cannot overwrite somebody else's.
    const result = await (what === "ack" ? api.acknowledge(alert.alertId, alert.version) : api.resolve(alert.alertId, alert.version));
    if (!alive.current) return;
    setBusy(null);
    if (result.state === "ok" && result.data?.alertId === alert.alertId) setNewer((now) => ({ ...now, [alert.alertId]: result.data }));
    setSaid((now) => ({ ...now, [alert.alertId]: result.state === "ok"
      ? { key: what === "ack" ? "alerts.said.ack" : "alerts.said.resolve", good: true } : { key: why(result), good: false } }));
    reads.check();
  };

  const card = (alert: AlertView) => {
    const kind = alert.factKind ?? "";
    const known = STATES.find((state) => state === alert.state);
    const reached = known ? STATES.indexOf(known) : 0;
    const steps: [MessageKey, string | null][] = [["alerts.step.recorded", alert.firstSeenUtc], ["alerts.step.seen", alert.ackedUtc], ["alerts.step.ended", alert.resolvedUtc]];
    return (
      <li key={alert.alertId} className="alert" data-state={alert.state ?? undefined} data-severity={alert.severity ?? undefined}>
        <div className="alert-head">
          <h3>{t(alertFactKey(alert.factKind))}</h3>
          <span className="inline">
            {alert.severity ? <Pill tone={SEVERITY[alert.severity] ?? "muted"}>{statusLabel(t, alert.severity)}</Pill> : null}
            <Pill tone={TONE[alert.state ?? ""] ?? "muted"}>{t(alertStateKey(alert.state ?? ""))}</Pill>
          </span>
        </div>
        <p className="small">
          {[plot ? null : nameOf(alert.scope.plot), t("alerts.last", { when: when(alert.lastSeenUtc ?? alert.firstSeenUtc) }),
            alert.occurrences && alert.occurrences > 1 ? t("alerts.times", { count: formatNumber(alert.occurrences) }) : null].filter(Boolean).join(" · ")}
        </p>
        {HINTED.has(kind) && known !== "RESOLVED" ? <p>{t(`alerts.do.${kind}` as MessageKey)}</p> : null}
        <ol className="track" aria-label={t("alerts.step")}>
          {steps.map(([key, at], index) => (
            // An alert can end without anybody having said that they saw it.
            <li key={key} data-state={index === 0 || at ? "done" : index === reached + 1 ? "wait" : "next"}
                aria-current={index === reached ? "step" : undefined}>
              <span className="track-dot" aria-hidden="true">{index === 0 || at ? <Icons.check size={16} /> : null}</span>
              {t(key)}{at ? <small>{bare(at)}</small> : null}
            </li>
          ))}
        </ol>
        {known ? <p className="small">{t(`alerts.meaning.${known}` as MessageKey)}</p> : null}
        <div className="leaf-acts">
          {!readOnly && known === "ACTIVE" ? (
            <Button variant="primary" disabled={busy !== null} onClick={() => { void act(alert, "ack"); }}>
              {t(busy === alert.alertId ? "alerts.acting" : "alerts.act.ack")}</Button>
          ) : null}
          {!readOnly && known === "ACKNOWLEDGED" ? (
            <Button disabled={busy !== null} onClick={() => { void act(alert, "resolve"); }}>
              {t(busy === alert.alertId ? "alerts.acting" : "alerts.act.resolve")}</Button>
          ) : null}
          {PHOTO.has(kind) && known !== "RESOLVED" ? <Button onClick={() => navigate("/camera")}>{t("alerts.do.photo")}</Button> : null}
        </div>
        {!readOnly && known === "ACKNOWLEDGED" && !said[alert.alertId] ? <p className="small">{t("alerts.act.resolve.hint")}</p> : null}
        <p className={said[alert.alertId]?.good === false ? "alert-said alert-said--care" : "alert-said"} role="status">
          {said[alert.alertId] ? t(said[alert.alertId]!.key) : ""}</p>
      </li>
    );
  };

  return (
    <>
      <PageHead title={t("alerts.title")} lede={t("alerts.lede")} eyebrow={t("nav.group.work")} />
      <dl className="facts place-facts">
        <div><dt>{t("control.plot")}</dt><dd>{[nameOf(plot), record?.label ?? farm].join(" · ")}</dd></div>
        <div><dt>{t("time.label")}</dt><dd>{zone}</dd></div>
      </dl>

      {alerts ? (
        <dl className="alert-counts">
          {STATES.map((state) => (
            <div key={state} data-state={state} data-any={counted(state) > 0}>
              <dt>{t(alertStateKey(state))}</dt>
              <dd><strong>{formatNumber(counted(state))}</strong><span>{t(`alerts.meaning.${state}` as MessageKey)}</span></dd>
            </div>
          ))}
        </dl>
      ) : null}

      {!list ? <StatePanel kind="loading" /> : null}
      {list?.failure && !alerts ? <FailurePanel failure={list.failure} onRetry={reads.check} /> : null}
      {list?.failure && alerts && list.readAt ? (
        <p className="notice notice--warn" role="status"><Icons.info size={18} />
          <span>{t("alerts.stale", { when: when(list.readAt) })}</span></p>
      ) : null}
      {readOnly ? <p className="notice notice--info"><Icons.lock size={18} /><span>{t("alerts.readOnly")}</span></p> : null}

      {alerts?.length === 0 ? <StatePanel kind="custom" title={t("alerts.empty")} body={t("alerts.empty.body")} /> : null}
      {alerts?.length ? (
        <section className="block" aria-labelledby="alerts-open">
          <h2 id="alerts-open">{t("alerts.open.title")}</h2>
          {open.length ? <ul className="alert-list">{open.map(card)}</ul> : <p className="absent">{t("alerts.open.none")}</p>}
          {ended.length ? (
            <details className="explain"><summary>{t("alerts.ended.title", { count: formatNumber(ended.length) })}</summary>
              <ul className="alert-list">{ended.map(card)}</ul></details>
          ) : null}
        </section>
      ) : null}

      {readOnly ? null : (
        <Card className="block">
          <Button data-action="sync-alerts" disabled={busy !== null} onClick={() => { void look(); }}>
            {busy === "look" ? <span className="spinner" aria-hidden="true" /> : null}{t(busy === "look" ? "alerts.looking" : "alerts.look")}</Button>
          <p className="small">{t("alerts.look.body")}</p>
          <div role="status">
            {looked ? <p className={`notice notice--${looked.care ? "warn" : "info"}`}><Icons.info size={18} /><span>{looked.lines.join(" ")}</span></p> : null}
          </div>
        </Card>
      )}
      {summary ? (
        <p className="notice notice--info"><Icons.bell size={18} /><span><strong>{t(delivery === "disabled" ? "alerts.messages.off" : "alerts.messages.unknown")}</strong>{" — "}
          {t(delivery === "disabled" ? "alerts.messages.off.body" : "alerts.messages.unknown.body")}</span></p>
      ) : null}
    </>
  );
}
