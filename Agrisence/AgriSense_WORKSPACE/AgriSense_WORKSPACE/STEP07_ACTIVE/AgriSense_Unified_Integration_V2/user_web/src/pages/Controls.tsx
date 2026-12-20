import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import type {
  CropProfileView, FarmRecordView, IrrigationAdviceView, IrrigationStatusView,
  PumpOperationView, SimulationProfileView, VentEvaluateView, VentOperationView,
  VentilationStatusView
} from "../api/contract";
import { useI18n } from "../i18n/I18nProvider";
import { useSession } from "../state/Session";
import { Button, Card, FailurePanel, Field, PageHead, Pill, StatePanel } from "../components/ui";

/**
 * Irrigation and ventilation: the two places where a button could move water or air.
 *
 * Three rules hold these pages together.
 *
 * 1. What is shown is the domain's. Rule 4 and Rule 3 decisions, their reasons, their
 *    missing inputs and their limits are printed as the farm sent them; this file contains
 *    no threshold, no dose and no target.
 * 2. The crop and the shelter come from the plot's own records, never from a control here.
 *    The grower types measurements and declares limits; the farm decides.
 * 3. Every mutation is the software-only simulation lane with its double opt-in, and the
 *    page says so on the button: nothing here can switch a pump or a window.
 */

const STAGES = ["seedling", "vegetative", "flowering", "fruiting", "harvest"] as const;

type WindowId = "a" | "b";

type PlotChoice = {
  key: string; farm: string; plot: string;
  /** The shelter the plot's record declares — or null when it declares none. */
  environment: "open_field" | "greenhouse" | null; crop: string | null; described: boolean;
};

function usePlots() {
  const { scope } = useSession();
  const [choices, setChoices] = useState<PlotChoice[]>([]);
  const [selected, setSelected] = useState<PlotChoice | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);

  const load = useCallback(async () => {
    const [farmResult, seasonResult] = await Promise.all([api.farms(), api.cropSessions()]);
    if (farmResult.state !== "ok") { setFailure(farmResult); return; }
    const seasons = seasonResult.state === "ok" ? seasonResult.data.cropSessions : [];
    const rows: PlotChoice[] = [];
    for (const farm of farmResult.data.farms as FarmRecordView[]) {
      for (const plot of farm.plots ?? []) {
        const live = seasons.filter((row) => row.farm === farm.farm && row.plot === plot.plot
          && row.status === "ACTIVE");
        rows.push({
          key: `${farm.farm}::${plot.plot}`, farm: farm.farm, plot: plot.plot,
          // A plot whose record does not say how it is sheltered is not offered as either
          // kind. UX-CP05-C review: this used to fall back to `open_field`, which meant an
          // undeclared plot was silently evaluated as an open field.
          environment: plot.environment === "greenhouse" || plot.environment === "open_field"
            ? plot.environment : null,
          crop: live.length === 1 ? live[0]?.crop ?? null : null,
          described: plot.environment !== null && plot.environment !== undefined
        });
      }
    }
    setChoices(rows);
    setFailure(null);
    setSelected((current) => {
      if (current) {
        const same = rows.find((row) => row.key === current.key);
        if (same) return same;
      }
      if (scope && scope.farm !== "*") {
        const wanted = rows.find((row) => row.farm === scope.farm && row.plot === scope.plot);
        if (wanted) return wanted;
        const sameFarm = rows.find((row) => row.farm === scope.farm);
        if (sameFarm) return sameFarm;
      }
      return rows[0] ?? null;
    });
  }, [scope]);

  useEffect(() => { void load(); }, [load]);
  return { choices, selected, setSelected, failure, reload: load };
}

function PlotPicker({ choices, selected, onSelect }: {
  choices: PlotChoice[]; selected: PlotChoice | null; onSelect: (row: PlotChoice) => void;
}) {
  const { t } = useI18n();
  if (!choices.length) {
    return <StatePanel kind="custom" title={t("control.noPlot.title")} body={t("control.noPlot.body")} />;
  }
  return (
    <Field id="control-plot" label={t("control.plot")} hint={t("control.plot.hint")} required>
      <select id="control-plot" className="input" value={selected?.key ?? ""}
              onChange={(event) => {
                const found = choices.find((row) => row.key === event.target.value);
                if (found) onSelect(found);
              }}>
        {choices.map((row) => (
          <option key={row.key} value={row.key}>
            {`${row.farm} · ${row.plot} — ${row.environment === null
              ? t("control.environment.undeclared")
              : t(`control.environment.${row.environment}` as const)}`}
          </option>
        ))}
      </select>
    </Field>
  );
}

/** The measurement and limit inputs both control pages share. */
function NumberInput({ id, label, value, onChange, hint, step = "0.1" }: {
  id: string; label: string; value: string; onChange: (value: string) => void;
  hint?: string; step?: string;
}) {
  return (
    <Field id={id} label={label} hint={hint}>
      <input id={id} className="input" type="number" inputMode="decimal" step={step}
             value={value} onChange={(event) => onChange(event.target.value)} />
    </Field>
  );
}

/** An absent record value is a dash, never a zero. */
function useAmount() {
  const { formatNumber } = useI18n();
  return useCallback((value: number | null | undefined): string =>
    (typeof value === "number" && Number.isFinite(value) ? formatNumber(value) : "—"),
  [formatNumber]);
}

function asNumber(value: string): number | null {
  const parsed = Number(value);
  return value.trim() !== "" && Number.isFinite(parsed) ? parsed : null;
}

function DecisionPanel({ title, status, decision, reasons, missing, extra }: {
  title: string; status: string | null; decision: string | null;
  reasons: string[]; missing: string[]; extra?: React.ReactNode;
}) {
  const { t } = useI18n();
  return (
    <Card>
      <div className="card-head">
        <h2>{title}</h2>
        <Pill tone={decision === null ? "muted" : "info"}>{decision ?? status ?? t("common.unknown")}</Pill>
      </div>
      {extra}
      {missing.length ? (
        <>
          <h3 className="subhead">{t("control.missing")}</h3>
          <ul className="list">{missing.map((entry) => (
            <li key={entry} className="row-item"><span className="row-title mono">{entry}</span></li>
          ))}</ul>
        </>
      ) : null}
      {reasons.length ? (
        <>
          <h3 className="subhead">{t("control.reasons")}</h3>
          <ul className="list">{reasons.map((entry) => (
            <li key={entry} className="row-item"><span className="row-text">{entry}</span></li>
          ))}</ul>
        </>
      ) : null}
    </Card>
  );
}

/* --------------------------------------------------------------------- irrigation */

const BLANK_IRRIGATION = {
  stage: "" as "" | (typeof STAGES)[number],
  moisture: "", doseMl: "150", tankLevel: "80",
  maxDaily: "400", maxCycle: "300", maxRun: "300", flow: "105"
};

export function IrrigationPage() {
  const { t } = useI18n();
  const amount = useAmount();
  const plots = usePlots();
  const plot = plots.selected;
  const [profiles, setProfiles] = useState<SimulationProfileView[]>([]);
  const [profileNote, setProfileNote] = useState<{ mode: string | null; approval: string | null } | null>(null);
  const [cropProfile, setCropProfile] = useState<CropProfileView | null>(null);
  const [status, setStatus] = useState<IrrigationStatusView | null>(null);
  const [form, setForm] = useState({ ...BLANK_IRRIGATION });
  const [medium, setMedium] = useState("");
  const [method, setMethod] = useState("");
  const [advice, setAdvice] = useState<IrrigationAdviceView | null>(null);
  const [operation, setOperation] = useState<PumpOperationView | null>(null);
  const [delivered, setDelivered] = useState("");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // The farm's own documentation of which (medium, method) pairs a simulation may use,
  // and the crop's own vocabulary for this plot's shelter. Nothing is assumed here.
  useEffect(() => {
    let live = true;
    void (async () => {
      const result = await api.irrigationProfiles();
      if (!live) return;
      if (result.state === "ok") {
        setProfiles(result.data.profiles);
        setProfileNote({ mode: result.data.mode, approval: result.data.approvalStatus });
      } else setFailure(result);
    })();
    return () => { live = false; };
  }, []);

  useEffect(() => {
    // No declared shelter, or no crop session on the plot: there is no crop profile to ask
    // about, and asking one about "open_field" would decide the shelter here.
    const shelter = plot?.environment ?? null;
    if (!plot || !plot.crop || !shelter) { setCropProfile(null); return; }
    let live = true;
    void (async () => {
      const result = await api.cropProfile(plot.crop as string, shelter);
      if (!live) return;
      if (result.state === "ok") setCropProfile(result.data); else setCropProfile(null);
    })();
    return () => { live = false; };
  }, [plot]);

  const pairs = useMemo(() => {
    const documented = cropProfile?.media ?? [];
    if (documented.length === 0) return [];
    const allowed = new Set(documented);
    return profiles.filter((row) => row.media !== null && allowed.has(row.media));
  }, [profiles, cropProfile]);

  // The medium and the method are the grower's choice among what is documented — never a
  // default the page picked, and never a moisture reading the page invented from a threshold.
  useEffect(() => {
    if (!pairs.some((row) => row.media === medium && row.method === method)) {
      setMedium("");
      setMethod("");
    }
  }, [pairs, medium, method]);

  // A result belongs to the inputs that produced it. When the plot, the stage, the medium or
  // the method changes, the old answer is gone: it described a different question.
  useEffect(() => {
    setAdvice(null);
    setOperation(null);
    setDelivered("");
    setNotice(null);
  }, [plot?.key, form.stage, medium, method]);

  const loadStatus = useCallback(async () => {
    if (!plot) { setStatus(null); return; }
    const result = await api.irrigationStatus({ farm: plot.farm, plot: plot.plot });
    if (result.state !== "ok") { setFailure(result); return; }
    setStatus(result.data);
    // An open cycle outlives this tab. Without rehydrating it the grower can see that a
    // simulated operation is open but has no control over it — and opening another is refused
    // as incompatible. So the record's own last operation becomes the operation on screen.
    const last = result.data.lastOperation;
    const open = ["command_created", "command_acknowledged", "simulated_running",
                  "awaiting_confirmation"];
    if (last && open.includes(last.status ?? "")) setOperation(last);
  }, [plot]);

  useEffect(() => { void loadStatus(); }, [loadStatus]);

  const body = useMemo(() => (plot === null ? null : {
    farm: plot.farm, plot: plot.plot, stage: form.stage, medium, moistureMethod: method,
    moisturePct: asNumber(form.moisture), doseMl: asNumber(form.doseMl),
    tankLevelPct: asNumber(form.tankLevel), maxDailyMl: asNumber(form.maxDaily),
    maxCycleMl: asNumber(form.maxCycle), maxRunS: asNumber(form.maxRun),
    flowMlPerMin: asNumber(form.flow)
  }), [plot, form, medium, method]);

  const ask = async () => {
    if (!body) return;
    setBusy(true); setFailure(null); setNotice(null); setOperation(null);
    const result = await api.irrigationAdvice(body);
    setBusy(false);
    if (result.state === "ok") { setAdvice(result.data); setNotice(null); }
    else { setAdvice(null); setFailure(result); }
  };

  const run = async () => {
    if (!body) return;
    setBusy(true); setFailure(null); setNotice(null);
    const result = await api.irrigationSimulate(body);
    setBusy(false);
    if (result.state === "ok") {
      setOperation(result.data.operation);
      setNotice(t("irrigation.opened"));
      void loadStatus();
    } else setFailure(result);
  };

  const step = async (eventType: string) => {
    if (!plot || !operation?.operationId) return;
    setBusy(true); setFailure(null); setNotice(null);
    const result = await api.irrigationStep({
      farm: plot.farm, plot: plot.plot, operationId: operation.operationId, eventType,
      // The farm demands fresh water-source evidence before a cycle may start. The only honest
      // source in this notebook is the tank level the grower declared for this cycle.
      tankLevelPct: asNumber(form.tankLevel),
      ...(eventType === "confirm" ? { deliveredMl: asNumber(delivered) } : {})
    });
    setBusy(false);
    if (result.state === "ok") { setOperation(result.data.operation); void loadStatus(); }
    else setFailure(result);
  };

  const rule4 = advice?.rule4 ?? null;
  const blocked = rule4 !== null && rule4.decision !== "irrigate_recommended";

  return (
    <>
      <PageHead title={t("irrigation.title")} lede={t("irrigation.lede")} eyebrow={t("nav.group.farm")} />
      {plots.failure ? <FailurePanel failure={plots.failure} onRetry={() => { void plots.reload(); }} /> : null}
      {failure ? <FailurePanel failure={failure} onRetry={() => { void loadStatus(); }} /> : null}
      {notice ? <p className="hint" role="status">{notice}</p> : null}

      <Card>
        <div className="card-head"><h2>{t("control.plot")}</h2></div>
        <PlotPicker choices={plots.choices} selected={plot} onSelect={plots.setSelected} />
        {plot && !plot.crop ? <p className="hint">{t("control.noCrop")}</p> : null}
        {profileNote ? (
          <p className="card-sub" style={{ marginBlockStart: "var(--space-3)" }}>
            {t("irrigation.profiles.note", { mode: profileNote.mode ?? "—",
                                             approval: profileNote.approval ?? "—" })}
          </p>
        ) : null}
      </Card>

      <div className="grid two">
        <Card>
          <div className="card-head">
            <h2>{t("irrigation.record")}</h2>
            <button type="button" className="btn btn--sm" onClick={() => { void loadStatus(); }}>
              {t("common.reload")}
            </button>
          </div>
          {status === null ? <p className="muted">{t("common.loading")}</p> : (
            status.accounting === null ? <p className="muted">{t("irrigation.record.empty")}</p> : (
              <ul className="list">
                <li className="row-item"><span className="row-title">{t("irrigation.today")}</span>
                  <span className="mono">{status.accounting.today ?? "—"}</span></li>
                <li className="row-item"><span className="row-title">{t("irrigation.deliveredToday")}</span>
                  <span className="mono">{amount(status.accounting.deliveredTodayMl)}
                    {" "}{t("control.ml")}</span></li>
                <li className="row-item"><span className="row-title">{t("irrigation.reservedToday")}</span>
                  <span className="mono">{amount(status.accounting.reservedTodayMl)}
                    {" "}{t("control.ml")}</span></li>
                <li className="row-item"><span className="row-title">{t("irrigation.uncertainToday")}</span>
                  <span className="mono">{amount(status.accounting.uncertainTodayMl)}
                    {" "}{t("control.ml")}</span></li>
                <li className="row-item"><span className="row-title">{t("irrigation.deliveredLifetime")}</span>
                  <span className="mono">{amount(status.accounting.deliveredLifetimeMl)}
                    {" "}{t("control.ml")}</span></li>
              </ul>
            )
          )}
          {status?.history?.length ? (
            <>
              <h3 className="subhead">{t("irrigation.history")}</h3>
              <ul className="list">
                {status.history.map((row) => (
                  <li key={row.operationId ?? String(row.createdAtUtc)} className="row-item">
                    <span className="row-main">
                      <span className="row-title mono">{row.operationId ?? "—"}</span>
                      <span className="row-meta">
                        {`${row.status ?? "—"} · ${amount(row.doseMl)} ${t("control.ml")}`}
                      </span>
                    </span>
                    <Pill tone="muted">{t("control.simulated")}</Pill>
                  </li>
                ))}
              </ul>
            </>
          ) : null}
          <p className="card-sub">{status?.accounting?.note ?? t("irrigation.record.note")}</p>
        </Card>

        <Card>
          <div className="card-head"><h2>{t("irrigation.inputs")}</h2></div>
          {!plot?.environment ? (
            <p className="hint" role="status">{t("control.shelterUnknown")}</p>
          ) : null}
          <Field id="irr-stage" label={t("control.stage")} hint={t("control.stage.hint")}>
            <select id="irr-stage" className="input" value={form.stage}
                    onChange={(event) => setForm({
                      ...form, stage: event.target.value as "" | (typeof STAGES)[number] })}>
              <option value="">{t("control.choose")}</option>
              {(cropProfile?.stages ?? []).map((value) => (
                <option key={value} value={value}>{t(`journeys.stage.${value}` as never) as string}</option>
              ))}
            </select>
          </Field>
          {plot?.environment && cropProfile && cropProfile.stages.length === 0 ? (
            <p className="hint" role="status">{t("control.stagesUndocumented")}</p>
          ) : null}
          <Field id="irr-medium" label={t("irrigation.medium")} hint={t("irrigation.medium.hint")}>
            <select id="irr-medium" className="input" value={medium}
                    onChange={(event) => {
                      const found = pairs.find((row) => row.media === event.target.value);
                      setMedium(event.target.value);
                      if (found?.method) setMethod(found.method);
                    }}>
              {pairs.length === 0
                ? <option value="">{t("control.noProfile")}</option>
                : <option value="">{t("control.choose")}</option>}
              {pairs.map((row) => (
                <option key={row.profileId ?? `${row.media}-${row.method}`} value={row.media ?? ""}>
                  {row.media ?? ""}
                </option>
              ))}
            </select>
          </Field>
          <NumberInput id="irr-moisture" label={t("irrigation.moisture")}
                       hint={cropProfile?.moisture.unit
                         ? t("control.unit", { unit: cropProfile.moisture.unit })
                         : t("irrigation.moisture.hint")}
                       value={form.moisture}
                       onChange={(value) => setForm({ ...form, moisture: value })} />
          <p className="hint">{t("control.moistureSynthetic")}</p>
          <NumberInput id="irr-dose" label={t("irrigation.dose")} value={form.doseMl}
                       onChange={(value) => setForm({ ...form, doseMl: value })} step="1" />
          <NumberInput id="irr-tank" label={t("irrigation.tank")} value={form.tankLevel}
                       onChange={(value) => setForm({ ...form, tankLevel: value })} />
          <fieldset className="field">
            <legend>{t("irrigation.limits")}</legend>
            <p className="hint">{t("irrigation.limits.hint")}</p>
            <div className="inline">
              <NumberInput id="irr-max-daily" label={t("irrigation.maxDaily")} value={form.maxDaily}
                           onChange={(value) => setForm({ ...form, maxDaily: value })} step="10" />
              <NumberInput id="irr-max-cycle" label={t("irrigation.maxCycle")} value={form.maxCycle}
                           onChange={(value) => setForm({ ...form, maxCycle: value })} step="10" />
            </div>
            <div className="inline">
              <NumberInput id="irr-max-run" label={t("irrigation.maxRun")} value={form.maxRun}
                           onChange={(value) => setForm({ ...form, maxRun: value })} step="10" />
              <NumberInput id="irr-flow" label={t("irrigation.flow")} value={form.flow}
                           onChange={(value) => setForm({ ...form, flow: value })} step="1" />
            </div>
          </fieldset>
          <div className="panel-actions">
            <Button variant="primary" disabled={busy || !plot?.crop} data-action="irrigation-advice"
                    onClick={() => { void ask(); }}>
              {t("irrigation.ask")}
            </Button>
            <Button disabled={busy || blocked || !plot?.crop} data-action="irrigation-run"
                    onClick={() => { void run(); }}>
              {t("irrigation.run")}
            </Button>
          </div>
          <p className="hint">{t("irrigation.simulationOnly")}</p>
        </Card>
      </div>

      {rule4 ? (
        <DecisionPanel title={t("irrigation.decision")} status={rule4.status}
                       decision={rule4.decision} reasons={rule4.reasons} missing={rule4.missing}
                       extra={(
                         <>
                           <p className="card-sub">{t("irrigation.sources", {
                             crop: advice?.crop ?? "—", environment: advice?.environment ?? "—" })}</p>
                           {rule4.recommendation.doseMl !== null ? (
                             <p className="row-item"><span className="row-title">{t("irrigation.recommendedDose")}</span>
                               <span className="mono">{amount(rule4.recommendation.doseMl)}
                                 {" "}{t("control.ml")}</span></p>
                           ) : null}
                           {rule4.approval.note ? <p className="hint">{rule4.approval.note}</p> : null}
                           {rule4.policy.max_daily_ml !== null ? (
                             <p className="hint">{t("irrigation.policy", {
                               daily: amount(rule4.policy.max_daily_ml),
                               cycle: amount(rule4.policy.max_cycle_ml),
                               run: amount(rule4.policy.max_run_s),
                               flow: amount(rule4.policy.nominal_flow_ml_per_min) })}</p>
                           ) : null}
                           <p className="hint">{t("irrigation.noCommand")}</p>
                         </>
                       )} />
      ) : null}

      {operation ? (
        <Card>
          <div className="card-head">
            <h2>{t("irrigation.operation")}</h2>
            <Pill tone={operation.running ? "warn" : "info"}>
              {operation.status ?? t("common.unknown")}
            </Pill>
          </div>
          <ul className="list">
            <li className="row-item"><span className="row-title">{t("irrigation.op.dose")}</span>
              <span className="mono">{amount(operation.doseMl)} {t("control.ml")}</span></li>
            <li className="row-item"><span className="row-title">{t("irrigation.op.reserved")}</span>
              <span className="mono">{amount(operation.reservedMl)} {t("control.ml")}</span></li>
            <li className="row-item"><span className="row-title">{t("irrigation.op.delivered")}</span>
              <span className="mono">{amount(operation.deliveredMl)} {t("control.ml")}</span></li>
            <li className="row-item"><span className="row-title">{t("irrigation.op.runtime")}</span>
              <span className="mono">{amount(operation.authorizedRunS)} {t("control.seconds")}</span></li>
            <li className="row-item"><span className="row-title">{t("irrigation.op.version")}</span>
              <span className="mono">{operation.version ?? "—"}</span></li>
          </ul>
          <div className="inline">
            <Button size="sm" disabled={busy} data-action="pump-acknowledge"
                    onClick={() => { void step("acknowledge"); }}>{t("irrigation.step.acknowledge")}</Button>
            <Button size="sm" disabled={busy} data-action="pump-start"
                    onClick={() => { void step("start"); }}>{t("irrigation.step.start")}</Button>
            <Button size="sm" disabled={busy} data-action="pump-stop"
                    onClick={() => { void step("stop"); }}>{t("irrigation.step.stop")}</Button>
          </div>
          <div className="inline" style={{ marginBlockStart: "var(--space-3)" }}>
            <NumberInput id="pump-delivered" label={t("irrigation.step.deliveredLabel")}
                         value={delivered} onChange={setDelivered} step="1" />
            {/* A confirmation without a delivered figure is a claim, not a reading. */}
            <Button size="sm" disabled={busy || delivered.trim() === ""} data-action="pump-confirm"
                    onClick={() => { void step("confirm"); }}>{t("irrigation.step.confirm")}</Button>
          </div>
          <p className="hint">{t("control.simulationOnly")}</p>
        </Card>
      ) : null}
    </>
  );
}

/* -------------------------------------------------------------------- ventilation */

const BLANK_VENT = { airT: "", airRh: "", outsideT: "", outsideRh: "", hazard: "clear" };

export function VentilationPage() {
  const { t } = useI18n();
  const plots = usePlots();
  const plot = plots.selected;
  const [windowId, setWindowId] = useState<WindowId>("a");
  const [status, setStatus] = useState<VentilationStatusView | null>(null);
  const [form, setForm] = useState({ ...BLANK_VENT, stage: "vegetative" });
  const [evaluation, setEvaluation] = useState<VentEvaluateView | null>(null);
  const [operation, setOperation] = useState<VentOperationView | null>(null);
  const [reported, setReported] = useState<"open" | "closed">("open");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadStatus = useCallback(async () => {
    if (!plot) { setStatus(null); return; }
    const result = await api.ventilationStatus({ farm: plot.farm, plot: plot.plot }, windowId);
    if (result.state === "ok") setStatus(result.data); else setFailure(result);
  }, [plot, windowId]);

  useEffect(() => { void loadStatus(); }, [loadStatus]);
  // A window's answer belongs to that window, that plot and that stage. Changing any of them
  // discards it — an old movement must never be acknowledged against a new window.
  useEffect(() => { setEvaluation(null); setOperation(null); setNotice(null); },
            [windowId, plot?.key, form.stage]);

  const body = useMemo(() => (plot === null ? null : {
    farm: plot.farm, plot: plot.plot, window: windowId, stage: form.stage,
    airT: asNumber(form.airT), airRh: asNumber(form.airRh),
    outsideT: asNumber(form.outsideT), outsideRh: asNumber(form.outsideRh), hazard: form.hazard
  }), [plot, form, windowId]);

  const initialise = async (state: "open" | "closed") => {
    if (!plot) return;
    setBusy(true); setFailure(null); setNotice(null);
    const result = await api.ventilationInitialize({ farm: plot.farm, plot: plot.plot,
                                                     window: windowId, state });
    setBusy(false);
    if (result.state === "ok") {
      setNotice(t("ventilation.initialised", { window: windowId.toUpperCase(), state }));
      void loadStatus();
    } else setFailure(result);
  };

  const evaluate = async () => {
    if (!body) return;
    setBusy(true); setFailure(null); setNotice(null); setOperation(null);
    const result = await api.ventilationEvaluate(body);
    setBusy(false);
    if (result.state === "ok") setEvaluation(result.data); else { setEvaluation(null); setFailure(result); }
  };

  const open = async () => {
    if (!body) return;
    setBusy(true); setFailure(null); setNotice(null);
    const result = await api.ventilationSimulate({
      ...body, desiredState: evaluation?.decision.desiredState ?? undefined
    });
    setBusy(false);
    if (result.state === "ok") {
      setOperation(result.data.operation);
      setNotice(t("ventilation.opened", { window: windowId.toUpperCase() }));
      void loadStatus();
    } else setFailure(result);
  };

  const step = async (eventType: string) => {
    if (!body || !operation?.operationId) return;
    setBusy(true); setFailure(null); setNotice(null);
    const result = await api.ventilationStep({
      ...body, operationId: operation.operationId, eventType,
      ...(eventType === "confirm" ? { reportedState: reported } : {})
    });
    setBusy(false);
    if (result.state === "ok") { setOperation(result.data.operation); void loadStatus(); }
    else setFailure(result);
  };

  const decision = evaluation?.decision ?? null;
  const stateRow = status?.state ?? null;

  return (
    <>
      <PageHead title={t("ventilation.title")} lede={t("ventilation.lede")} eyebrow={t("nav.group.farm")} />
      {plots.failure ? <FailurePanel failure={plots.failure} onRetry={() => { void plots.reload(); }} /> : null}
      {failure ? <FailurePanel failure={failure} onRetry={() => { void loadStatus(); }} /> : null}
      {notice ? <p className="hint" role="status">{notice}</p> : null}

      <Card>
        <div className="card-head"><h2>{t("control.plot")}</h2></div>
        <PlotPicker choices={plots.choices} selected={plot} onSelect={plots.setSelected} />
        <div className="seg" role="group" aria-label={t("ventilation.window")}
             style={{ marginBlockStart: "var(--space-3)" }}>
          {(["a", "b"] as WindowId[]).map((id) => (
            <button key={id} type="button" aria-pressed={windowId === id} data-window={id}
                    onClick={() => setWindowId(id)}>
              {t("ventilation.windowValue", { window: id.toUpperCase() })}
            </button>
          ))}
        </div>
      </Card>

      <div className="grid two">
        <Card>
          <div className="card-head">
            <h2>{t("ventilation.state")}</h2>
            <Pill tone="muted">{stateRow?.state ?? status?.window ?? "—"}</Pill>
          </div>
          {stateRow === null ? <p className="muted">{t("common.loading")}</p> : (
            <ul className="list">
              <li className="row-item"><span className="row-title">{t("ventilation.reported")}</span>
                <span className="mono">{stateRow.reportedState ?? "—"}</span></li>
              <li className="row-item"><span className="row-title">{t("ventilation.trusted")}</span>
                <span className="mono">{String(stateRow.positionTrusted)}</span></li>
              <li className="row-item"><span className="row-title">{t("ventilation.initialisedAt")}</span>
                <span className="mono">{stateRow.initializationTimestamp ?? "—"}</span></li>
              <li className="row-item"><span className="row-title">{t("ventilation.reasons")}</span>
                <span className="mono">{(Array.isArray(stateRow.activeVentilationReasons)
                  ? stateRow.activeVentilationReasons.join(", ") : "") || "—"}</span></li>
            </ul>
          )}
          {status?.fault ? (
            <p className="hint">{t("ventilation.fault", {
              feedback: status.fault.feedbackStatus ?? "—",
              freshness: status.fault.feedbackFreshness ?? "—",
              communication: status.fault.communicationStatus ?? "—" })}</p>
          ) : null}
          <div className="inline">
            <Button size="sm" disabled={busy} data-action="vent-init-closed"
                    onClick={() => { void initialise("closed"); }}>{t("ventilation.init.closed")}</Button>
            <Button size="sm" disabled={busy} data-action="vent-init-open"
                    onClick={() => { void initialise("open"); }}>{t("ventilation.init.open")}</Button>
          </div>
          <p className="hint">{t("ventilation.init.hint")}</p>
        </Card>

        <Card>
          <div className="card-head"><h2>{t("ventilation.evidence")}</h2></div>
          <p className="card-sub">{t("ventilation.evidence.hint")}</p>
          <div className="inline">
            <NumberInput id="vent-air-t" label={t("ventilation.airT")} value={form.airT}
                         onChange={(value) => setForm({ ...form, airT: value })} />
            <NumberInput id="vent-air-rh" label={t("ventilation.airRh")} value={form.airRh}
                         onChange={(value) => setForm({ ...form, airRh: value })} />
          </div>
          <div className="inline">
            <NumberInput id="vent-out-t" label={t("ventilation.outsideT")} value={form.outsideT}
                         onChange={(value) => setForm({ ...form, outsideT: value })} />
            <NumberInput id="vent-out-rh" label={t("ventilation.outsideRh")} value={form.outsideRh}
                         onChange={(value) => setForm({ ...form, outsideRh: value })} />
          </div>
          <Field id="vent-hazard" label={t("ventilation.weather")}>
            <select id="vent-hazard" className="input" value={form.hazard}
                    onChange={(event) => setForm({ ...form, hazard: event.target.value })}>
              <option value="clear">{t("ventilation.weather.clear")}</option>
              <option value="adverse">{t("ventilation.weather.adverse")}</option>
              <option value="unknown">{t("ventilation.weather.unknown")}</option>
            </select>
          </Field>
          <div className="panel-actions">
            <Button variant="primary" disabled={busy} data-action="vent-evaluate"
                    onClick={() => { void evaluate(); }}>{t("ventilation.evaluate")}</Button>
            <Button disabled={busy || decision === null || decision.desiredState === null}
                    data-action="vent-open" onClick={() => { void open(); }}>
              {t("ventilation.openMovement")}
            </Button>
          </div>
          <p className="hint">{t("control.simulationOnly")}</p>
        </Card>
      </div>

      {decision ? (
        <DecisionPanel title={t("ventilation.decision", { window: windowId.toUpperCase() })}
                       status={decision.status}
                       decision={decision.advisory?.to ?? decision.desiredState}
                       reasons={decision.rule3.reasons} missing={decision.rule3.missing}
                       extra={(
                         <>
                           <ul className="list">
                             <li className="row-item"><span className="row-title">{t("ventilation.rule3")}</span>
                               <span className="mono">{decision.rule3.status ?? "—"}</span></li>
                             <li className="row-item"><span className="row-title">{t("ventilation.targets")}</span>
                               <span className="mono">
                                 {`${decision.rule3.targets.t?.join("–") ?? "—"} °C · ${decision.rule3.targets.rh?.join("–") ?? "—"} %RH`}
                               </span></li>
                             <li className="row-item"><span className="row-title">{t("ventilation.hold")}</span>
                               <span className="mono">{String(decision.hold)}</span></li>
                           </ul>
                           {decision.blocked ? <p className="hint">{decision.blocked}</p> : null}
                           {decision.advisory?.reason ? <p className="hint">{decision.advisory.reason}</p> : null}
                           <p className="hint">{t("ventilation.noCommand")}</p>
                         </>
                       )} />
      ) : null}

      {operation ? (
        <Card>
          <div className="card-head">
            <h2>{t("ventilation.operation", { window: windowId.toUpperCase() })}</h2>
            <Pill tone="info">{operation.status ?? t("common.unknown")}</Pill>
          </div>
          <ul className="list">
            <li className="row-item"><span className="row-title">{t("ventilation.op.desired")}</span>
              <span className="mono">{operation.desiredState ?? "—"}</span></li>
            <li className="row-item"><span className="row-title">{t("ventilation.op.previous")}</span>
              <span className="mono">{operation.previousState ?? "—"}</span></li>
            <li className="row-item"><span className="row-title">{t("ventilation.op.version")}</span>
              <span className="mono">{operation.version ?? "—"}</span></li>
          </ul>
          <div className="inline">
            <Button size="sm" disabled={busy} data-action="vent-acknowledge"
                    onClick={() => { void step("acknowledge"); }}>{t("ventilation.step.acknowledge")}</Button>
            <Button size="sm" disabled={busy} data-action="vent-start"
                    onClick={() => { void step("movement_start"); }}>{t("ventilation.step.start")}</Button>
            <Button size="sm" disabled={busy} data-action="vent-pending"
                    onClick={() => { void step("result_pending"); }}>{t("ventilation.step.pending")}</Button>
          </div>
          <div className="inline" style={{ marginBlockStart: "var(--space-3)" }}>
            <Field id="vent-reported" label={t("ventilation.step.reported")}>
              <select id="vent-reported" className="input" value={reported}
                      onChange={(event) => setReported(event.target.value as "open" | "closed")}>
                <option value="open">{t("ventilation.position.open")}</option>
                <option value="closed">{t("ventilation.position.closed")}</option>
              </select>
            </Field>
            <Button size="sm" disabled={busy} data-action="vent-confirm"
                    onClick={() => { void step("confirm"); }}>{t("ventilation.step.confirm")}</Button>
          </div>
          <p className="hint">{t("control.simulationOnly")}</p>
        </Card>
      ) : null}
    </>
  );
}
