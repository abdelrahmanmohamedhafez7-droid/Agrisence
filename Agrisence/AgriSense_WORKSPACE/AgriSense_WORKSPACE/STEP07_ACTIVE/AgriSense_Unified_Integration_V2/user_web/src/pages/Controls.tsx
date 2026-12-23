/**
 * Irrigation and ventilation: advice from the farm, and practice of what it advised.
 *
 * 1. Both pages act on the one plot the whole notebook is on. The wildcard is not a plot, and a
 *    plot that is not listed is never replaced by another one.
 * 2. An answer belongs to the exact numbers that were sent. Change one and the answer is gone, and
 *    with it the button that acts on it.
 * 3. A watering or a movement is what the farm holds. Only the step its state allows is offered,
 *    and a step that gets no answer is read back, never sent again.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import type {
  AccountView, CropProfileView, IrrigationAdviceView, IrrigationStatusView, PlotRecordView, PumpOperationView,
  SimulationProfileView, VentEvaluateView, VentOperationView, VentilationStatusView
} from "../api/contract";
import { navigate } from "../app/router";
import { Says } from "../components/JourneyReading";
import { PlotScene } from "../components/PlotScene";
import { Button, Card, FailurePanel, Field, Icons, PageHead, Pill, StatePanel, Steps } from "../components/ui";
import { answerOf, Watering } from "../components/Watering";
import type { Shown } from "../components/Watering";
import { useI18n } from "../i18n/I18nProvider";
import { INTL_LOCALE } from "../i18n/catalogue";
import type { MessageKey } from "../i18n/catalogue";
import { cropName } from "../i18n/crops";
import { fieldName } from "../i18n/farmWords";
import { readNumber } from "../i18n/number";
import { statusLabel } from "../i18n/status";
import { usableZone } from "../components/Chart";
import { isOpen, movePump, openPump, unsure } from "../state/bench";
import type { CycleEnd, Plot, PumpStep } from "../state/bench";
import { mayDo } from "../state/places";
import { usePlotRecord } from "../state/plotRecord";
import type { PlotRecord, WindowId } from "../state/plotRecord";
import { useSession } from "../state/Session";
import { ChoosePlace } from "./Overview";

type Here = Plot & {
  title: string; farmTitle: string; zone: string | undefined;
  environment: "open_field" | "greenhouse" | null;
  /** The one crop in season; null when there is none or more than one; undefined when unread. */
  crop: string | null | undefined;
};

/** The place the notebook is on, with what its own record says. Nothing stands in for it. */
function usePlace() {
  const { scope } = useSession();
  const farm = scope?.farm ?? "*";
  const plot = scope?.plot ?? null;
  const concrete = farm !== "*" && plot !== null && plot !== "*";
  const [round, setRound] = useState(0);
  const [read, setRead] = useState<{ places: Here[]; account: AccountView | null; failure: Failure | null } | null>(null);
  useEffect(() => {
    let gone = false;
    void Promise.all([api.farms(), api.cropSessions(), api.account()]).then(([farms, seasons, own]) => {
      if (gone) return;
      if (farms.state !== "ok") { setRead({ places: [], account: null, failure: farms }); return; }
      const cropOf = (row: PlotRecordView, id: string) => {
        if (seasons.state !== "ok") return undefined;
        const live = new Set(seasons.data.cropSessions.filter((entry) => entry.farm === id && entry.plot === row.plot
          && entry.status === "ACTIVE").map((entry) => entry.crop).filter(Boolean));
        return live.size === 1 ? [...live][0]! : null;
      };
      setRead({ failure: null, account: own.state === "ok" && own.data.scopes ? own.data : null, places: farms.data.farms.flatMap((record) => (record.plots ?? []).map((row) => ({
        farm: record.farm, plot: row.plot, title: row.label ?? row.plot, farmTitle: record.label ?? record.farm,
        zone: usableZone(record.timezone),
        environment: row.environment === "greenhouse" || row.environment === "open_field" ? row.environment : null,
        crop: cropOf(row, record.farm) }))) });
    });
    return () => { gone = true; };
  }, [round]);
  const here = concrete ? read?.places.find((entry) => entry.farm === farm && entry.plot === plot) ?? null : null;
  return { concrete, read, here, reload: useCallback(() => setRound((value) => value + 1), []) };
}

/** `readOnly`: this account may read the plot and not act on it. `record`: the one reading the whole page shows. */
type Shared = { here: Here & { environment: "open_field" | "greenhouse"; crop: string }; readOnly: boolean; record: PlotRecord };

/** The frame both pages share: the place, what its record says, and what stops the page here. */
function ControlPage({ title, lede, needs, denied, children }: {
  title: MessageKey; lede: MessageKey; needs: string; denied: MessageKey; children: (shared: Shared) => ReactNode;
}) {
  const { t, locale } = useI18n();
  const { session } = useSession();
  const { concrete, read, here, reload } = usePlace();
  const head = <PageHead title={t(title)} lede={t(lede)} eyebrow={t("nav.group.farm")} />;
  if (!concrete) return <ChoosePlace farm={null} />;
  if (!read) return <>{head}<StatePanel kind="loading" /></>;
  if (read.failure) return <>{head}<FailurePanel failure={read.failure} onRetry={reload} /></>;
  if (!here) return <ChoosePlace farm={null} />;
  // Rights that could not be read hide nothing: the farm answers for itself on every request.
  const readOnly = read.account !== null && !mayDo(read.account, needs, here.farm, here.plot);
  const setup = (body: MessageKey) => (
    <StatePanel kind="custom" title={here.title} body={t(body)}
                actions={<Button variant="primary" onClick={() => navigate("/setup")}>{t("control.setup")}</Button>} />
  );
  return (
    <>
      {head}
      <dl className="facts place-facts">
        <div><dt>{t("control.plot")}</dt><dd>{`${here.title} · ${here.farmTitle}`}</dd></div>
        <div><dt>{t("control.type")}</dt><dd>{here.environment ? t(`setup.environment.${here.environment}`) : "—"}</dd></div>
        <div><dt>{t("control.crop")}</dt><dd>{here.crop ? cropName(locale, here.crop) : "—"}</dd></div>
      </dl>
      {here.environment === null ? setup("control.shelterUnknown")
        : title === "ventilation.title" && here.environment === "open_field"
          ? <StatePanel kind="custom" title={here.title} body={t("ventilation.openField")} />
          : here.crop === undefined
            ? <StatePanel kind="custom" tone="unavailable" title={here.title} body={t("control.cropUnread")}
                          actions={<Button onClick={reload}>{t("common.retry")}</Button>} />
            : here.crop === null ? setup("control.noCrop")
              // Another account, plot or crop is another page: nothing typed or answered carries over.
              : <LivePlot key={`${session?.actor.id}::${here.farm}::${here.plot}::${here.crop}`} id={`${session?.actor.id}::${here.farm}::${here.plot}`}
                          here={{ ...here, environment: here.environment, crop: here.crop }} readOnly={readOnly} denied={denied}>{children}</LivePlot>}
    </>
  );
}

/** The picture, when it was read, and the page's own part, all from one reading of the plot. */
function LivePlot({ id, here, readOnly, denied, children }: {
  id: string; here: Shared["here"]; readOnly: boolean; denied: MessageKey; children: (shared: Shared) => ReactNode;
}) {
  const { t, locale } = useI18n();
  const record = usePlotRecord(id, here.farm, here.plot, here.environment === "greenhouse");
  const { readAt, missed, checking, checked, check } = record;
  const at = readAt === null ? "—" : new Intl.DateTimeFormat(INTL_LOCALE[locale], { timeStyle: "medium", timeZone: here.zone }).format(readAt);
  const said = missed ? readAt === null ? t("today.unread") : t("today.check.failed", { time: at }) : readAt === null ? t("today.updating") : t("today.checked", { time: at });
  return (
    <div className="control-body">
      <PlotScene record={record} environment={here.environment} />
      <div className="today-check control-check">
        <Button size="sm" onClick={check} aria-busy={checking} data-action="check-plot">{t("today.check")}</Button>
        <span data-missed={missed ? "true" : undefined} data-read-at={readAt ?? undefined}>{checking ? t("today.checking") : said}</span>
        {/* The page checks quietly by itself. Only a check somebody asked for is announced. */}
        <span className="sr-only" role="status">{checked && !checking ? said : ""}</span>
      </div>
      {readOnly ? <p className="notice notice--info"><Icons.lock size={18} /><span>{t(denied)}</span></p> : null}
      {children({ here, readOnly, record })}
    </div>
  );
}

/** False once the page or its plot is gone, so a late reply has nowhere to land. */
function useAlive() {
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  return alive;
}

type Bounds = { min: number; max: number };
/** The typed number when it is inside its bounds, or null. */
export const inside = (text: string, { min, max }: Bounds): number | null => {
  const value = readNumber(text);
  return value !== null && value >= min && value <= max ? value : null;
};

export function NumberInput({ id, label, value, bounds, onChange, hint }: {
  id: string; label: string; value: string; bounds: Bounds; onChange: (value: string) => void; hint?: string;
}) {
  const { t, formatNumber } = useI18n();
  const wrong = value.trim() !== "" && inside(value, bounds) === null;
  return (
    <Field id={id} label={label} hint={hint}
           error={wrong ? t("control.number", { min: formatNumber(bounds.min), max: formatNumber(bounds.max) }) : undefined}>
      <input id={id} className="input" inputMode="decimal" autoComplete="off" value={value} aria-invalid={wrong}
             onChange={(event) => onChange(event.target.value)} />
    </Field>
  );
}

function StageSelect({ id, stages, value, onChange }: {
  id: string; stages: string[] | null; value: string; onChange: (value: string) => void;
}) {
  const { t } = useI18n();
  return (
    <>
      <Field id={id} label={t("control.stage")}>
        <select id={id} className="input" value={value} onChange={(event) => onChange(event.target.value)}>
          <option value="">{t("control.choose")}</option>
          {(stages ?? []).map((stage) => <option key={stage} value={stage}>{t(`journeys.stage.${stage}` as MessageKey)}</option>)}
        </select>
      </Field>
    </>
  );
}

/** Advice needs a growth stage. Where the farm lists none for this crop, no form is shown that could never be sent. */
function NoStages() {
  const { t } = useI18n();
  return <StatePanel kind="custom" tone="unavailable" title={t("control.stages.none.title")} body={t("control.stages.none")} />;
}

function useCropProfile(here: { crop: string; environment: "open_field" | "greenhouse" }) {
  const [profile, setProfile] = useState<CropProfileView | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const { crop, environment } = here;
  useEffect(() => {
    let gone = false;
    void api.cropProfile(crop, environment).then((result) => {
      if (gone) return;
      if (result.state === "ok") setProfile(result.data); else setFailure(result);
    });
    return () => { gone = true; };
  }, [crop, environment]);
  // "Not covered" is the farm's answer about this crop, not a fault to try again.
  const uncovered = failure?.state === "notFound";
  return { profile, failure: uncovered ? null : failure, stages: uncovered ? [] : profile?.stages ?? null };
}

/** An absent record value is a dash, never a zero. */
function useWater() {
  const { t, formatNumber } = useI18n();
  return useCallback((value: number | null | undefined): string => (typeof value === "number" && Number.isFinite(value)
    ? t("sim.fact.ml", { value: formatNumber(value) }) : "—"), [t, formatNumber]);
}

/* --------------------------------------------------------------------- irrigation */

export const PERCENT: Bounds = { min: 0, max: 100 };
const WATER_FIELDS = {
  doseMl: { min: 1, max: 100_000 }, maxDaily: { min: 1, max: 1_000_000 }, maxCycle: { min: 1, max: 1_000_000 },
  maxRun: { min: 1, max: 86_400 }, flow: { min: 1, max: 100_000 }
} as const;

export function IrrigationPage() {
  return <ControlPage title="irrigation.title" lede="irrigation.lede" needs="pump:simulate" denied="irrigation.readOnly">
    {(shared) => <Irrigation {...shared} />}</ControlPage>;
}

function Irrigation({ here, readOnly, record }: Shared) {
  const { t, locale, formatNumber } = useI18n();
  const water = useWater();
  const alive = useAlive();
  const place = useMemo<Plot>(() => ({ farm: here.farm, plot: here.plot }), [here.farm, here.plot]);
  const { profile, failure: profileFailure, stages } = useCropProfile(here);
  const [pairs, setPairs] = useState<SimulationProfileView[] | null>(null);
  const [form, setForm] = useState({ stage: "", medium: "", moisture: "", tank: "", doseMl: "150",
                                     maxDaily: "400", maxCycle: "300", maxRun: "300", flow: "105" });
  const [advice, setAdvice] = useState<{ asked: string; view: IrrigationAdviceView } | null>(null);
  const status = record.water?.data ?? null;
  const [end, setEnd] = useState<Shown | null>(null);
  const [delivered, setDelivered] = useState("");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const answer = useRef<HTMLHeadingElement | null>(null);

  useEffect(() => {
    if (readOnly) return;
    void api.irrigationProfiles().then((result) => {
      if (!alive.current) return;
      if (result.state === "ok") setPairs(result.data.profiles); else setFailure(result);
    });
  }, [alive, readOnly]);

  // Every reading of the plot: a watering the farm holds open is on screen, whoever opened it and
  // whenever, and one it could not tell about is unknown. A step on its way is not overtaken.
  const seen = useRef<string | undefined>(undefined);
  const slot = record.water;
  useEffect(() => {
    if (busy || !slot) return;
    if (slot.failure || slot.data?.operationsRead === false) {
      const why = slot.failure ?? null;
      setEnd((now) => (now?.kind === "unknown" || now?.kind === "open" ? { kind: "unknown", failure: why } : now));
      return;
    }
    const last = slot.data?.lastOperation ?? null;
    const key = `${last?.operationId}:${last?.status}`;
    // Advice given before a watering changed no longer describes the plot.
    if (seen.current !== undefined && seen.current !== key) setAdvice(null);
    seen.current = key;
    setEnd((now) => (last && isOpen(last) ? { kind: "open", operation: last, failure: null }
      : now === null || now.kind === "refused" ? now : last ? { kind: "ended", operation: last, failure: null } : null));
  }, [slot, busy]);
  const again = () => { setFailure(null); record.check(); };

  // Only a medium this crop may grow in, with thresholds in the unit this page asks for.
  const media = useMemo(() => {
    const allowed = new Set(profile?.media ?? []);
    return (pairs ?? []).filter((row) => row.media !== null && allowed.has(row.media) && row.unit === "%VWC");
  }, [pairs, profile]);

  const change = (part: Partial<typeof form>) => { setForm((now) => ({ ...now, ...part })); };
  const values = {
    moisturePct: inside(form.moisture, PERCENT), tankLevelPct: inside(form.tank, PERCENT),
    doseMl: inside(form.doseMl, WATER_FIELDS.doseMl), maxDailyMl: inside(form.maxDaily, WATER_FIELDS.maxDaily),
    maxCycleMl: inside(form.maxCycle, WATER_FIELDS.maxCycle), maxRunS: inside(form.maxRun, WATER_FIELDS.maxRun),
    flowMlPerMin: inside(form.flow, WATER_FIELDS.flow)
  };
  const method = media.find((row) => row.media === form.medium)?.method ?? null;
  const complete = form.stage !== "" && method !== null && Object.values(values).every((value) => value !== null);
  const body = { ...place, stage: form.stage, medium: form.medium, moistureMethod: method, ...values };
  const asked = JSON.stringify(body);
  const shown = advice?.asked === asked ? advice.view : null;
  const operation = end?.kind === "open" ? end.operation : null;
  const may = shown?.rule4.decision === "irrigate_recommended" && !operation && end?.kind !== "unknown";
  useEffect(() => { if (shown) answer.current?.focus({ preventScroll: true }); }, [shown]);

  const ask = async () => {
    setBusy(true); setFailure(null);
    const result = await api.irrigationAdvice(body);
    if (!alive.current) return;
    setBusy(false);
    if (result.state === "ok") {
      setAdvice({ asked, view: result.data });
      setEnd((now) => (now?.kind === "open" || now?.kind === "unknown" ? now : null));
    } else { setAdvice(null); setFailure(result); }
  };
  const settle = async (move: Promise<CycleEnd>) => {
    setBusy(true); setFailure(null);
    const now = await move;
    if (!alive.current) return;
    setBusy(false);
    if (now.kind === "left") return;
    setEnd(now);
    // A refusal changed nothing on the plot; an answer that never came may have.
    if (now.kind === "refused") record.check(); else record.tellPump(now.kind === "unknown" ? null : now.operation);
    setAdvice(null);
    if (now.kind !== "unknown" && now.failure) setFailure(now.failure);
    if (now.kind === "ended") setDelivered("");
  };
  const step = (eventType: PumpStep) => {
    if (!operation) return;
    const most = operation.reservedMl ?? 0;
    const amount = inside(delivered, { min: 0, max: most });
    void settle(movePump(place, operation, eventType, {
      ...(eventType === "start" || eventType === "stop" ? { tankLevelPct: values.tankLevelPct ?? undefined } : {}),
      ...(eventType === "confirm" && amount !== null ? { deliveredMl: amount } : {}) }, record.losePump));
  };

  /** The one step the farm's state allows. The amount and the tank level are always a person's. */
  const steps = (now: PumpOperationView) => {
    if (now.status === "command_created") {
      return <div className="next-actions"><Button variant="primary" disabled={busy} data-action="pump-acknowledge"
        onClick={() => step("acknowledge")}>{t("irrigation.step.acknowledge")}</Button></div>;
    }
    if (now.status === "command_acknowledged" || now.status === "simulated_running") {
      const starting = now.status === "command_acknowledged";
      const ready = values.tankLevelPct !== null;
      return (
        <>
          {ready ? null : <p>{t("irrigation.step.tank")}</p>}
          <div className="next-actions"><Button variant="primary" disabled={busy || !ready} data-action={starting ? "pump-start" : "pump-stop"}
            onClick={() => step(starting ? "start" : "stop")}>{t(starting ? "irrigation.step.start" : "sim.open.stop")}</Button></div>
        </>
      );
    }
    const most = { min: 0, max: now.reservedMl ?? 0 };
    return (
      <>
        <NumberInput id="pump-delivered" label={t("irrigation.step.delivered")} value={delivered} bounds={most} onChange={setDelivered}
                     hint={t("irrigation.step.delivered.hint", { max: formatNumber(most.max) })} />
        <div className="next-actions"><Button variant="primary" disabled={busy || inside(delivered, most) === null} data-action="pump-confirm"
          onClick={() => step("confirm")}>{t("irrigation.step.confirm")}</Button></div>
      </>
    );
  };

  const totals = status?.accounting ?? null;
  const day = (value: string | null | undefined) => (value && !Number.isNaN(Date.parse(value))
    ? new Intl.DateTimeFormat(INTL_LOCALE[locale], { dateStyle: "medium", timeZone: "UTC" }).format(new Date(value)) : "—");
  const time = (value: string | number | null) => (value !== null && !Number.isNaN(new Date(value).getTime())
    ? new Intl.DateTimeFormat(INTL_LOCALE[locale], { dateStyle: "medium", timeStyle: "short", timeZone: here.zone }).format(new Date(value)) : "—");
  const verdict = shown ? answerOf(shown) : null;
  const late = record.pumping === "overdue" ? t("today.water.overdue") : record.pumping === "lost" ? t("today.water.lost", { time: slot?.readAt ? time(slot.readAt) : "—" }) : null;
  // A watering that is already open still needs the tank level, so its form stays.
  const noStages = !readOnly && stages?.length === 0 && !operation;
  const policy = shown?.rule4.policy ?? {};
  const reasons = shown?.rule4.reasons.filter((reason) => !reason.startsWith("Software-only simulation")) ?? [];

  return (
    <>
      {profileFailure && !readOnly ? <FailurePanel failure={profileFailure} /> : null}
      {failure ?? (status === null ? slot?.failure : null) ? <FailurePanel failure={(failure ?? slot?.failure)!} onRetry={again} /> : null}
      {end ? <Watering end={end} record={null} busy={busy} readOnly={readOnly} steps={steps} onMove={step} onCheck={again} late={late} /> : null}

      {shown && verdict ? (
        <section className="verdict" data-tone={verdict.tone}>
          <span className="verdict-icon" aria-hidden="true">{verdict.tone === "good" ? <Icons.check size={32} /> : <Icons.droplet size={32} />}</span>
          <div className="guide-head">
            <h2 ref={answer} tabIndex={-1}>{t(verdict.key)}</h2>
            {reasons.map((reason) => <p key={reason}><Says text={reason} /></p>)}
            {shown.rule4.missing.length ? <p>{t("control.missing", { list: shown.rule4.missing.map((id) => fieldName(t, id)).join(" · ") })}</p> : null}
            {shown.rule4.recommendation.doseMl !== null && values.doseMl !== null && shown.rule4.recommendation.doseMl < values.doseMl ? (
              <p><b>{t("irrigation.smaller", { asked: formatNumber(values.doseMl), allowed: formatNumber(shown.rule4.recommendation.doseMl) })}</b></p>
            ) : shown.rule4.recommendation.doseMl !== null ? <p><b>{t("sim.dose", { ml: formatNumber(shown.rule4.recommendation.doseMl) })}</b></p> : null}
            {may ? (
              <>
                <div className="next-actions">
                  <Button variant="primary" disabled={busy} data-action="irrigation-run"
                          onClick={() => void settle(openPump(place, body, () => alive.current, record.losePump))}>{t("irrigation.run")}</Button>
                </div>
                <p className="small">{t("irrigation.run.body")}</p>
              </>
            ) : operation && shown.rule4.decision === "irrigate_recommended" ? <p>{t("irrigation.finishFirst")}</p> : null}
            {typeof policy.max_daily_ml === "number" ? (
              <p className="small">{t("irrigation.limits.used", {
                daily: formatNumber(policy.max_daily_ml), cycle: formatNumber(policy.max_cycle_ml ?? 0),
                run: formatNumber(policy.max_run_s ?? 0), flow: formatNumber(policy.nominal_flow_ml_per_min ?? 0) })}</p>
            ) : null}
            <p className="small">{t("sim.provisional")}</p>
          </div>
        </section>
      ) : null}

      {noStages ? <NoStages /> : null}
      <div className={readOnly || noStages ? undefined : "grid two"}>
        {readOnly || noStages ? null : <Card>
          <div className="card-head"><h2>{t("irrigation.inputs")}</h2></div>
          <StageSelect id="irr-stage" stages={stages} value={form.stage} onChange={(stage) => change({ stage })} />
          <Field id="irr-medium" label={t("irrigation.medium")}>
            <select id="irr-medium" className="input" value={form.medium} onChange={(event) => change({ medium: event.target.value })}>
              <option value="">{t("control.choose")}</option>
              {media.map((row) => (
                <option key={row.media} value={row.media ?? ""}>
                  {row.media === "mineral_soil" || row.media === "peat_perlite" ? t(`irrigation.medium.${row.media}`) : fieldName(t, row.media ?? "")}
                </option>
              ))}
            </select>
          </Field>
          {profile && pairs && !media.length ? <p className="hint" role="status">{t("irrigation.medium.none")}</p> : null}
          <NumberInput id="irr-moisture" label={t("irrigation.moisture")} hint={t("irrigation.moisture.hint")} bounds={PERCENT}
                       value={form.moisture} onChange={(moisture) => change({ moisture })} />
          <NumberInput id="irr-tank" label={t("irrigation.tank")} bounds={PERCENT} value={form.tank} onChange={(tank) => change({ tank })} />
          <NumberInput id="irr-dose" label={t("irrigation.dose")} bounds={WATER_FIELDS.doseMl} value={form.doseMl} onChange={(doseMl) => change({ doseMl })} />
          <details>
            <summary>{t("irrigation.limits")}</summary>
            <p className="hint">{t("irrigation.limits.hint")}</p>
            <NumberInput id="irr-max-daily" label={t("irrigation.maxDaily")} bounds={WATER_FIELDS.maxDaily} value={form.maxDaily} onChange={(maxDaily) => change({ maxDaily })} />
            <NumberInput id="irr-max-cycle" label={t("irrigation.maxCycle")} bounds={WATER_FIELDS.maxCycle} value={form.maxCycle} onChange={(maxCycle) => change({ maxCycle })} />
            <NumberInput id="irr-max-run" label={t("irrigation.maxRun")} bounds={WATER_FIELDS.maxRun} value={form.maxRun} onChange={(maxRun) => change({ maxRun })} />
            <NumberInput id="irr-flow" label={t("irrigation.flow")} bounds={WATER_FIELDS.flow} value={form.flow} onChange={(flow) => change({ flow })} />
          </details>
          <div className="panel-actions">
            <Button variant="primary" disabled={busy || !complete} data-action="irrigation-advice" onClick={() => void ask()}>
              {t(busy && !end ? "irrigation.asking" : "irrigation.ask")}
            </Button>
          </div>
          {complete ? null : <p className="hint">{t("control.complete")}</p>}
          <p className="hint">{t("control.simulation")}</p>
        </Card>}

        <Card>
          <div className="card-head">
            <h2>{t("irrigation.record")}</h2>
          </div>
          {status === null ? <p className="muted">{slot?.failure ? t("irrigation.record.unread") : t("common.loading")}</p>
            : totals === null ? <p className="muted">{t("irrigation.record.empty")}</p> : (
              <dl className="facts">
                <div><dt>{t("irrigation.day")}</dt><dd>{day(totals.today)}</dd></div>
                <div><dt>{t("irrigation.delivered")}</dt><dd>{water(totals.deliveredTodayMl)}</dd></div>
                <div><dt>{t("irrigation.reserved")}</dt><dd>{water(totals.reservedTodayMl)}</dd></div>
                <div><dt>{t("irrigation.uncertain")}</dt><dd>{water(totals.uncertainTodayMl)}</dd></div>
                <div><dt>{t("irrigation.lifetime")}</dt><dd>{water(totals.deliveredLifetimeMl)}</dd></div>
              </dl>
            )}
          {status?.operationsRead === false ? <p className="muted">{t("irrigation.record.unread")}</p> : status?.history?.length ? (
            <>
              <h3 className="subhead">{t("irrigation.history")}</h3>
              <ul className="list">
                {status.history.map((row) => (
                  <li key={row.operationId ?? String(row.createdAtUtc)} className="row-item">
                    <span className="row-main">
                      <span className="row-title">{time(row.createdAtUtc)}</span>
                      <span className="row-meta">{t("irrigation.allowed", { value: row.reservedMl === null ? "—" : formatNumber(row.reservedMl) })}
                        {row.status === "confirmed" && row.deliveredMl !== null ? ` · ${t("irrigation.got", { value: formatNumber(row.deliveredMl) })}` : null}</span>
                    </span>
                    <Pill tone={row.status === "confirmed" ? "ok" : "muted"}>{statusLabel(t, row.status)}</Pill>
                  </li>
                ))}
              </ul>
              {(status.operationCount ?? 0) > status.history.length
                ? <p className="small">{t("irrigation.history.more", { shown: formatNumber(status.history.length), count: formatNumber(status.operationCount ?? 0) })}</p> : null}
            </>
          ) : null}
        </Card>
      </div>
    </>
  );
}

/* -------------------------------------------------------------------- ventilation */

export const AIR = { airT: { min: -40, max: 80 }, airRh: PERCENT, outsideT: { min: -40, max: 80 }, outsideRh: PERCENT } as const;
const VENT_WORDS = ["awaiting_ack", "acknowledged", "moving", "result_pending", "confirmed", "failed", "cancelled", "expired"] as const;
/** The states a movement goes through. One that failed, expired or was cancelled is on none of them. */
const VENT_COURSE = ["awaiting_ack", "acknowledged", "moving", "result_pending", "confirmed"] as const;
const VENT_OPEN: readonly string[] = ["awaiting_ack", "acknowledged", "moving", "result_pending"];

export function VentilationPage() {
  return <ControlPage title="ventilation.title" lede="ventilation.lede" needs="vent:simulate" denied="ventilation.readOnly">
    {(shared) => <Ventilation {...shared} />}</ControlPage>;
}

function Ventilation({ here, readOnly, record }: Shared) {
  const { t } = useI18n();
  const { failure, stages } = useCropProfile(here);
  const [windowId, setWindowId] = useState<WindowId>("a");
  // A movement left open on the second window is what the reader came back for.
  const picked = useRef(false);
  const second = record.windows.b;
  useEffect(() => {
    if (!second?.data || picked.current) return;
    picked.current = true;
    if (second.data.activeOperation) setWindowId("b");
  }, [second]);
  const [form, setForm] = useState({ stage: "", airT: "", airRh: "", outsideT: "", outsideRh: "", hazard: "" });
  return (
    <>
      {failure && !readOnly ? <FailurePanel failure={failure} /> : null}
      <div className="seg" role="group" aria-label={t("ventilation.window")}>
        {(["a", "b"] as WindowId[]).map((id) => (
          <button key={id} type="button" aria-pressed={windowId === id} data-window={id} onClick={() => { picked.current = true; setWindowId(id); }}>
            {t("ventilation.windowValue", { window: t(id === "a" ? "ventilation.name.a" : "ventilation.name.b") })}
          </button>
        ))}
      </div>
      {/* Each window has its own record, advice and movement. The typed air is the same air. */}
      <RoofWindow key={windowId} here={here} readOnly={readOnly} record={record} windowId={windowId} stages={stages}
                  form={form} change={(part) => setForm((now) => ({ ...now, ...part }))} />
    </>
  );
}

type AirForm = { stage: string; airT: string; airRh: string; outsideT: string; outsideRh: string; hazard: string };

function RoofWindow({ here, readOnly, record, windowId, stages, form, change }: {
  here: Here; readOnly: boolean; record: PlotRecord; windowId: WindowId; stages: string[] | null; form: AirForm; change: (part: Partial<AirForm>) => void;
}) {
  const { t, locale, formatNumber } = useI18n();
  const alive = useAlive();
  const slot = record.windows[windowId];
  const status = slot?.data ?? null;
  const fact = record.vents?.[windowId] ?? null;
  const [advice, setAdvice] = useState<{ asked: string; view: VentEvaluateView } | null>(null);
  const [movement, setMovement] = useState<VentOperationView | "unknown" | null>(null);
  const [reported, setReported] = useState<"" | "open" | "closed">("");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const answer = useRef<HTMLHeadingElement | null>(null);
  const name = t(windowId === "a" ? "ventilation.name.a" : "ventilation.name.b");
  const place = useMemo(() => ({ farm: here.farm, plot: here.plot }), [here.farm, here.plot]);

  // Every reading of the window: a movement the farm holds open is on screen, and one it could not
  // tell about is unknown. A step on its way is not overtaken.
  const seen = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (busy || !slot) return;
    const open = (now: VentOperationView | "unknown" | null) => now === "unknown" || (now !== null && VENT_OPEN.includes(now.status ?? ""));
    if (slot.failure) { setMovement((now) => (open(now) ? "unknown" : now)); return; }
    const active = slot.data?.activeOperation ?? null;
    // Advice given before the window moved no longer describes it.
    const key = `${active?.operationId}:${slot.data?.state?.reportedState}`;
    if (seen.current !== undefined && seen.current !== key) setAdvice(null);
    seen.current = key;
    setMovement((now) => active ?? (open(now) ? null : now));
  }, [slot, busy]);
  const again = () => { setFailure(null); record.check(); };

  const values = { airT: inside(form.airT, AIR.airT), airRh: inside(form.airRh, AIR.airRh),
                   outsideT: inside(form.outsideT, AIR.outsideT), outsideRh: inside(form.outsideRh, AIR.outsideRh) };
  const complete = form.stage !== "" && form.hazard !== "" && Object.values(values).every((value) => value !== null);
  const body = { ...place, window: windowId, stage: form.stage, ...values, hazard: form.hazard };
  const asked = JSON.stringify(body);
  const shown = advice?.asked === asked ? advice.view : null;
  const decision = shown?.decision ?? null;
  const operation = movement === "unknown" ? null : movement;
  const moving = operation !== null && (VENT_OPEN.includes(operation.status ?? "") || (operation.status === "expired" && status?.activeOperation?.operationId === operation.operationId));
  useEffect(() => { if (shown) answer.current?.focus({ preventScroll: true }); }, [shown]);

  const run = async <T,>(send: () => Promise<{ state: "ok"; data: T } | Failure>, done: (data: T) => void, opened = false) => {
    setBusy(true); setFailure(null);
    const result = await send();
    if (!alive.current) return;
    setBusy(false);
    if (result.state === "ok") { done(result.data); return; }
    setFailure(result);
    // The request may have been carried out. The record decides; nothing is sent again.
    if (opened) setMovement((now) => now ?? "unknown");
    if (unsure(result)) record.tellWindow(windowId, null);
    else if (result.state !== "unauthenticated") record.check();
  };
  const establish = (state: "open" | "closed") => run(() => api.ventilationInitialize({ ...place, window: windowId, state }), () => { setAdvice(null); record.tellWindow(windowId, null); });
  const ask = async () => {
    setBusy(true); setFailure(null);
    const result = await api.ventilationEvaluate(body);
    if (!alive.current) return;
    setBusy(false);
    if (result.state === "ok") setAdvice({ asked, view: result.data }); else { setAdvice(null); setFailure(result); }
  };
  const open = () => run(() => api.ventilationSimulate({ ...body, desiredState: decision?.desiredState ?? undefined }),
    (data) => { setAdvice(null); setMovement(data.operation ?? "unknown"); record.tellWindow(windowId, data.operation ?? null); }, true);
  const step = (eventType: string) => run(() => api.ventilationStep({
    ...place, window: windowId, operationId: operation?.operationId, eventType,
    ...(eventType === "movement_start" ? { ...values, hazard: form.hazard } : {}),
    ...(eventType === "confirm" ? { reportedState: reported } : {})
  }), (data) => { setAdvice(null); if (data.operation) setMovement(data.operation); if (eventType === "confirm") setReported(""); record.tellWindow(windowId, data.operation ?? null); });

  const state = status?.state ?? null;
  const settled = state?.reportedState === "open" || state?.reportedState === "closed";
  // The day of the position that is shown: a later movement replaces the first record.
  const recorded = state?.lastConfirmedAtUtc ?? state?.initializationTimestamp;
  const since = recorded && !Number.isNaN(Date.parse(recorded))
    ? new Intl.DateTimeFormat(INTL_LOCALE[locale], { dateStyle: "medium", timeStyle: "short", timeZone: here.zone }).format(new Date(recorded)) : "—";
  const goal = decision?.desiredState ?? decision?.advisory?.to ?? null;
  const verdict: { key: MessageKey; tone: "good" | "act" | "stop" } | null = !decision ? null
    : decision.status === "blocked" ? { key: "ventilation.say.blocked", tone: "stop" }
      : goal === "open" ? { key: "ventilation.say.open", tone: "act" }
        : goal === "closed" ? { key: "ventilation.say.close", tone: "act" } : { key: "ventilation.say.hold", tone: "good" };
  const range = (pair: number[] | null, unit: string) => (pair?.length === 2
    ? `\u2066${formatNumber(pair[0]!)}–${formatNumber(pair[1]!)} ${unit}\u2069` : "—");
  const said = decision ? [...new Set([decision.blocked, decision.advisory?.reason ?? null, ...decision.reasons, ...decision.rule3.reasons]
    .filter((entry): entry is string => Boolean(entry)))] : [];
  const noStages = !readOnly && stages?.length === 0 && !moving;
  const word = VENT_WORDS.find((entry) => entry === operation?.status);

  return (
    <>
      {failure ?? (status === null ? slot?.failure : null) ? <FailurePanel failure={(failure ?? slot?.failure)!} onRetry={again} /> : null}

      {movement === "unknown" ? (
        <section className="verdict" data-tone="stop" role="status">
          <span className="verdict-icon" aria-hidden="true"><Icons.alert size={32} /></span>
          <div className="guide-head"><h2>{t("ventilation.windowValue", { window: name })}</h2><p>{t("ventilation.op.unknown")}</p>
            <div className="next-actions"><Button disabled={busy} onClick={again}>{t("sim.open.check")}</Button></div></div>
        </section>
      ) : operation ? (
        <section className="verdict" data-tone={operation.status === "confirmed" ? "good" : "act"} role="status">
          <span className="verdict-icon" aria-hidden="true"><Icons.wind size={32} /></span>
          <div className="guide-head">
            <h2>{t(operation.desiredState === "closed" ? "ventilation.op.title.closed" : "ventilation.op.title.open", { window: name })}</h2>
            <p>{word ? t(`ventilation.op.${word}`) : statusLabel(t, operation.status)}</p>
            {VENT_COURSE.some((entry) => entry === operation.status) ? (
              <Steps label={t("ventilation.course")} names={VENT_COURSE.map((entry) => t(`ventilation.course.${entry}`))}
                     at={VENT_COURSE.findIndex((entry) => entry === operation.status)} />
            ) : null}
            {!readOnly && operation.status === "result_pending" ? (
              <Field id="vent-reported" label={t("ventilation.step.reported")}>
                <select id="vent-reported" className="input" value={reported} onChange={(event) => setReported(event.target.value as "" | "open" | "closed")}>
                  <option value="">{t("control.choose")}</option>
                  <option value="open">{t("ventilation.set.open")}</option>
                  <option value="closed">{t("ventilation.set.closed")}</option>
                </select>
              </Field>
            ) : null}
            {!readOnly && operation.status === "acknowledged" && !complete ? <p>{t("ventilation.step.evidence")}</p> : null}
            {moving && !readOnly ? (
              <div className="next-actions">
                {operation.status === "awaiting_ack" ? <Button variant="primary" disabled={busy} data-action="vent-acknowledge" onClick={() => void step("acknowledge")}>{t("ventilation.step.acknowledge")}</Button> : null}
                {operation.status === "acknowledged" ? <Button variant="primary" disabled={busy || !complete} data-action="vent-start" onClick={() => void step("movement_start")}>{t("ventilation.step.start")}</Button> : null}
                {operation.status === "moving" ? <Button variant="primary" disabled={busy} data-action="vent-pending" onClick={() => void step("result_pending")}>{t("ventilation.step.pending")}</Button> : null}
                {operation.status === "result_pending" ? <Button variant="primary" disabled={busy || !reported} data-action="vent-confirm" onClick={() => void step("confirm")}>{t("ventilation.step.confirm")}</Button> : null}
                {operation.status === "awaiting_ack" || operation.status === "acknowledged"
                  ? <Button disabled={busy} data-action="vent-cancel" onClick={() => void step("cancel")}>{t("ventilation.step.cancel")}</Button> : null}
                <Button disabled={busy} onClick={again}>{t("sim.open.check")}</Button>
              </div>
            ) : null}
            <p className="small">{t("control.simulation")}</p>
          </div>
        </section>
      ) : null}

      {decision && verdict ? (
        <section className="verdict" data-tone={verdict.tone}>
          <span className="verdict-icon" aria-hidden="true">{verdict.tone === "stop" ? <Icons.alert size={32} /> : <Icons.wind size={32} />}</span>
          <div className="guide-head">
            <h2 ref={answer} tabIndex={-1}>{t(verdict.key, { window: name })}</h2>
            {said.map((reason) => <p key={reason}><Says text={reason} /></p>)}
            <dl className="facts">
              <div><dt>{t("ventilation.range.t")}</dt><dd>{range(decision.rule3.targets.t, "°C")}</dd></div>
              <div><dt>{t("ventilation.range.rh")}</dt><dd>{range(decision.rule3.targets.rh, "%RH")}</dd></div>
            </dl>
            {decision.desiredState !== null && !moving && movement !== "unknown" ? (
              <>
                <div className="next-actions"><Button variant="primary" disabled={busy} data-action="vent-open" onClick={() => void open()}>{t("ventilation.run")}</Button></div>
                <p className="small">{t("ventilation.run.body")}</p>
              </>
            ) : null}
          </div>
        </section>
      ) : null}

      {noStages ? <NoStages /> : null}
      <div className={readOnly || noStages ? undefined : "grid two"}>
        {readOnly || noStages ? null : <Card>
          <div className="card-head"><h2>{t("ventilation.evidence")}</h2></div>
          <p className="card-sub">{t("ventilation.evidence.hint")}</p>
          <StageSelect id="vent-stage" stages={stages} value={form.stage} onChange={(stage) => change({ stage })} />
          <div className="grid two">
            <NumberInput id="vent-air-t" label={t("ventilation.airT")} bounds={AIR.airT} value={form.airT} onChange={(airT) => change({ airT })} />
            <NumberInput id="vent-air-rh" label={t("ventilation.airRh")} bounds={AIR.airRh} value={form.airRh} onChange={(airRh) => change({ airRh })} />
            <NumberInput id="vent-out-t" label={t("ventilation.outsideT")} bounds={AIR.outsideT} value={form.outsideT} onChange={(outsideT) => change({ outsideT })} />
            <NumberInput id="vent-out-rh" label={t("ventilation.outsideRh")} bounds={AIR.outsideRh} value={form.outsideRh} onChange={(outsideRh) => change({ outsideRh })} />
          </div>
          <Field id="vent-hazard" label={t("ventilation.weather")}>
            <select id="vent-hazard" className="input" value={form.hazard} onChange={(event) => change({ hazard: event.target.value })}>
              <option value="">{t("control.choose")}</option>
              <option value="clear">{t("ventilation.weather.clear")}</option>
              <option value="adverse">{t("ventilation.weather.adverse")}</option>
              <option value="unknown">{t("ventilation.weather.unknown")}</option>
            </select>
          </Field>
          <div className="panel-actions">
            <Button variant="primary" disabled={busy || !complete} data-action="vent-evaluate" onClick={() => void ask()}>{t("ventilation.evaluate", { window: name })}</Button>
          </div>
          {complete ? null : <p className="hint">{t("control.complete")}</p>}
        </Card>}

        <Card>
          <div className="card-head"><h2>{t("ventilation.state", { window: name })}</h2></div>
          {status === null ? <p className="muted">{slot?.failure ? t("state.unavailable.body") : t("common.loading")}</p> : (
            <>
              <dl className="facts">
                <div><dt>{t("ventilation.position")}</dt><dd>{!settled ? t("status.window.uninitialized") : fact && fact.seen !== "unknown" ? statusLabel(t, fact.seen)
                  : <>{t("today.vents.unknown")}<span className="small">{t("today.vents.last", { state: statusLabel(t, fact?.last ?? state?.reportedState) })}</span></>}</dd></div>
                <div><dt>{t("ventilation.trusted")}</dt><dd>{fact && fact.seen !== "unknown" && !moving && movement !== "unknown" ? t("ventilation.trusted.yes") : t("ventilation.trusted.no")}</dd></div>
                <div><dt>{t("ventilation.feedback")}</dt><dd>{statusLabel(t, status.fault?.feedbackStatus)}</dd></div>
                <div><dt>{t("ventilation.since")}</dt><dd>{since}</dd></div>
              </dl>
              {settled ? null : <p className="hint">{t("ventilation.none")}</p>}
              {moving || readOnly ? null : (
                <>
                  <h3 className="subhead">{t("ventilation.set")}</h3>
                  <div className="inline">
                    <Button disabled={busy} data-action="vent-init-closed" onClick={() => void establish("closed")}>{t("ventilation.set.closed")}</Button>
                    <Button disabled={busy} data-action="vent-init-open" onClick={() => void establish("open")}>{t("ventilation.set.open")}</Button>
                  </div>
                  <p className="hint">{t("ventilation.set.hint")}</p>
                </>
              )}
            </>
          )}
        </Card>
      </div>
    </>
  );
}
