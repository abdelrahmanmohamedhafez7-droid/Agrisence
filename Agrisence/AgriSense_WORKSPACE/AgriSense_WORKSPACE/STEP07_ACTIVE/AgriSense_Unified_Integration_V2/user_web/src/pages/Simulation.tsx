/**
 * UX-CP05-B: the Simulation Lab.
 *
 * A bench, not a second farm. It works in its own scope (`synthetic-lab` / `bench-1`), which it
 * prepares through the same routes a grower uses and never touches an operational plot. Every
 * panel calls the real service: Rule 1 on typed soil, the climate question, a simulated pump
 * cycle, and two independent window lifecycles. Nothing is fabricated for the occasion, and
 * nothing outside the simulation lane is reachable from here.
 *
 * The step log is the point of the page. It records what the farm answered at each step — its
 * status word, its own detail — so a reader can see where a demonstration stopped and why.
 */
import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import { useI18n } from "../i18n/I18nProvider";
import { Button, Card, FailurePanel, PageHead, Pill, StatePanel } from "../components/ui";

const LAB_FARM = "synthetic-lab";
const LAB_PLOT = "bench-1";
const LAB = { farm: LAB_FARM, plot: LAB_PLOT };

type Step = {
  id: string;
  label: string;
  state: "ok" | "refused" | "skipped" | "running";
  status: string | null;
  detail: string | null;
};

function nowStamp(): string {
  return new Date().toISOString();
}

function soilBlock(): Record<string, unknown> {
  return {
    timestamp: nowStamp(),
    measurements: { ph: 6.4, ec: 1150, soil_moisture: 42, soil_temperature: 21,
                    nitrogen: 45, phosphorus: 30, potassium: 180 }
  };
}

function waterSource() {
  return { type: "tank", tank: { level_pct: { value: 80, unit: "%",
    timestamp: nowStamp(), quality: "ok" } } };
}

function moisture(value: number) {
  return { value, unit: "%VWC", method: "capacitive_calibrated",
           timestamp: nowStamp(), quality: "ok" };
}

function reading(value: number, unit: string) {
  return { value, unit, timestamp: nowStamp(), quality: "ok",
           source: "notebook_simulation" };
}

function weatherSafety() {
  return { provenance: "notebook_simulation", hazard_state: "clear", quality: "ok",
           timestamp: nowStamp(), scope: LAB, wind_speed_m_s: 2, rain_mm: 0 };
}

export function SimulationPage() {
  const { t, formatNumber } = useI18n();
  const [steps, setSteps] = useState<Step[]>([]);
  const [prepared, setPrepared] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [gasLevel, setGasLevel] = useState(42);

  const push = useCallback((step: Step) => {
    setSteps((current) => [...current.filter((row) => row.id !== step.id), step]);
  }, []);

  const load = useCallback(async () => {
    const farms = await api.farms();
    if (farms.state !== "ok") { setFailure(farms); setPrepared(false); return; }
    const found = farms.data.farms.some((farm) => farm.farm === LAB_FARM
      && (farm.plots ?? []).some((plot) => plot.plot === LAB_PLOT));
    setPrepared(found);
    setFailure(null);
  }, []);

  useEffect(() => { void load(); }, [load]);

  const prepare = async () => {
    setBusy(true);
    setFailure(null);
    try {
      const farm = await api.writeFarm(LAB_FARM, { label: "Synthetic bench (not a real farm)",
        timezoneName: "Africa/Cairo" });
      if (farm.state !== "ok") throw new Error("lab farm refused");
      const plot = await api.writePlot(LAB_FARM, LAB_PLOT, {
        label: "Bench plot", environment: "greenhouse",
        characteristics: { ventilation_type: "ridge", ventilation_capacity_m3_h: 12000,
                           window_area_sqm: 40, heat_load_kw: 18, roof_shield_installed: false }
      });
      if (plot.state !== "ok") throw new Error("lab plot refused");
      const seasons = await api.cropSessions(LAB);
      const open = seasons.state === "ok"
        && seasons.data.cropSessions.some((row) => row.status === "ACTIVE");
      if (!open) {
        const session = await api.startCropSession({ ...LAB, crop: "tomato" });
        if (session.state !== "ok") throw new Error("lab season refused");
      }
      setPrepared(true);
      push({ id: "scope", label: t("lab.step.scope"), state: "ok", status: null,
             detail: t("lab.step.scope.detail") });
    } catch (error) {
      setPrepared(false);
      push({ id: "scope", label: t("lab.step.scope"), state: "refused", status: null,
             detail: error instanceof Error ? error.message : String(error) });
    } finally {
      setBusy(false);
    }
  };

  const runSoil = async () => {
    push({ id: "soil", label: t("lab.step.soil"), state: "running", status: null, detail: null });
    const result = await api.evaluateJourney({
      environment: "greenhouse", scenario: "monitor_existing_crop", crop: "tomato",
      stage: "vegetative", farm: LAB_FARM, plot: LAB_PLOT, soil: soilBlock(),
      weather: { air_temperature_c: 24, timestamp: nowStamp() }
    });
    if (result.state !== "ok") {
      push({ id: "soil", label: t("lab.step.soil"), state: "refused", status: null,
             detail: "the farm refused this evaluation" });
      return;
    }
    const rule1 = result.data.rules.find((rule) => rule.rule === "rule1_soil_analysis");
    push({ id: "soil", label: t("lab.step.soil"), state: "ok",
           status: rule1?.status ?? null,
           detail: rule1?.missing.length
             ? t("lab.step.soil.missing", { fields: rule1.missing.join(" · ") }) : null });
    const rule2 = result.data.rules.find((rule) => rule.rule === "rule2_crop_suitability");
    if (rule2) {
      push({ id: "crops", label: t("lab.step.crops"), state: "ok", status: rule2.status,
             detail: result.data.recommendations.length
               ? t("lab.step.crops.list", {
                   crops: result.data.recommendations
                     .map((entry) => entry.name ?? entry.crop).join(" · ") })
               : null });
    }
  };

  const runClimate = async () => {
    push({ id: "climate", label: t("lab.step.climate"), state: "running", status: null,
           detail: null });
    const result = await api.evaluateJourney({
      environment: "greenhouse", scenario: "monitor_existing_crop", crop: "tomato",
      stage: "vegetative", farm: LAB_FARM, plot: LAB_PLOT, run_climate_cycle: true,
      greenhouse_observations: { air_temperature_c: 31.5, relative_humidity_pct: 68,
                                 stage: "vegetative" }
    });
    if (result.state !== "ok") {
      push({ id: "climate", label: t("lab.step.climate"), state: "refused", status: null,
             detail: "the farm refused the climate question" });
      return;
    }
    push({ id: "climate", label: t("lab.step.climate"), state: "ok",
           status: result.data.climate?.status ?? null,
           detail: result.data.climate?.reason ?? null });
    const vent = result.data.ventilation;
    if (vent) {
      push({ id: "rule3", label: t("lab.step.rule3"), state: "ok",
             status: vent.rule3Status ?? vent.status,
             detail: vent.reason });
    }
  };

  const runIrrigation = async () => {
    push({ id: "water", label: t("lab.step.water"), state: "running", status: null, detail: null });
    const advice = await api.irrigationAdvice({
      farm: LAB_FARM, plot: LAB_PLOT, stage: "vegetative", medium: "mineral_soil",
      moistureMethod: "capacitive_calibrated", moisturePct: gasLevel, doseMl: 150,
      tankLevelPct: 80
    });
    if (advice.state !== "ok") {
      push({ id: "water", label: t("lab.step.water"), state: "refused", status: null,
             detail: "the farm refused the irrigation evaluation" });
      return;
    }
    const decision = advice.data.rule4.decision;
    push({ id: "water", label: t("lab.step.water"), state: "ok", status: decision,
           detail: advice.data.rule4.reasons[0] ?? null });
    if (decision !== "irrigate_recommended") return;

    const created = await api.irrigationSimulate({
      farm: LAB_FARM, plot: LAB_PLOT, stage: "vegetative", medium: "mineral_soil",
      moistureMethod: "capacitive_calibrated", moisturePct: gasLevel, doseMl: 150,
      tankLevelPct: 80
    });
    if (created.state !== "ok" || !created.data.operation) {
      push({ id: "water", label: t("lab.step.water"), state: "refused", status: null,
             detail: "the simulated cycle was refused" });
      return;
    }
    let operation = created.data.operation;
    const stepsToRun: { eventType: string; extra?: Record<string, unknown> }[] = [
      { eventType: "acknowledge" }, { eventType: "start" }, { eventType: "stop" },
      { eventType: "confirm", extra: { deliveredMl: 148 } }
    ];
    for (const next of stepsToRun) {
      const moved = await api.irrigationStep({
        farm: LAB_FARM, plot: LAB_PLOT, operationId: operation.operationId,
        eventType: next.eventType, tankLevelPct: 80, ...(next.extra ?? {})
      });
      if (moved.state !== "ok") {
        push({ id: "water", label: t("lab.step.water"), state: "refused",
               status: null, detail: t("lab.step.water.stop", { step: next.eventType }) });
        return;
      }
      if (moved.data.operation) operation = moved.data.operation;
    }
    const status = await api.irrigationStatus(LAB);
    push({ id: "water", label: t("lab.step.water"), state: "ok", status: decision,
           detail: status.state === "ok"
             ? t("lab.step.water.figures", {
                 delivered: formatNumber(status.data.accounting?.deliveredTodayMl ?? 0),
                 uncertain: formatNumber(status.data.accounting?.uncertainTodayMl ?? 0)
               })
             : null });
  };

  const runWindow = async (windowId: "a" | "b", airT: number, airRh: number) => {
    const id = `window-${windowId}`;
    const label = t("lab.step.window", { name: windowId });
    push({ id, label, state: "running", status: null, detail: null });
    const initialized = await api.ventilationInitialize({
      farm: LAB_FARM, plot: LAB_PLOT, window: windowId, state: "closed", quality: "ok",
      initializationEvidence: { provenance: "notebook_simulation", synthetic: true }
    });
    if (initialized.state !== "ok") {
      push({ id, label, state: "refused", status: null, detail: t("lab.step.window.init") });
      return;
    }
    const evaluated = await api.ventilationEvaluate({
      farm: LAB_FARM, plot: LAB_PLOT, window: windowId, crop: "tomato", stage: "vegetative",
      airT: reading(airT, "°C"), airRh: reading(airRh, "%RH"),
      outsideT: reading(25, "°C"), outsideRh: reading(55, "%RH"), weatherSafety: weatherSafety()
    });
    if (evaluated.state !== "ok") {
      push({ id, label, state: "refused", status: null, detail: t("lab.step.window.evaluate") });
      return;
    }
    const rule3 = evaluated.data.decision?.rule3.status ?? null;
    const moved = await api.ventilationSimulate({
      farm: LAB_FARM, plot: LAB_PLOT, window: windowId, airT, airRh, outsideT: 25,
      outsideRh: 55, hazard: "clear", stage: "vegetative"
    });
    if (moved.state !== "ok" || !moved.data.operation) {
      push({ id, label, state: "ok", status: rule3,
             detail: t("lab.step.window.hold") });
      return;
    }
    let operation = moved.data.operation;
    for (const eventType of ["acknowledge", "movement_start", "result_pending", "confirm"]) {
      const step = await api.ventilationStep({
        farm: LAB_FARM, plot: LAB_PLOT, window: windowId, operationId: operation.operationId,
        eventType, ...(eventType === "confirm" ? { reportedState: "open" } : {})
      });
      if (step.state !== "ok") {
        push({ id, label, state: "refused", status: rule3,
               detail: t("lab.step.window.stop", { step: eventType }) });
        return;
      }
      if (step.data.operation) operation = step.data.operation;
    }
    const state = await api.ventilationStatus(LAB, windowId);
    push({ id, label, state: "ok", status: rule3,
           detail: state.state === "ok"
             ? t("lab.step.window.state", { state: state.data.state?.state ?? "—" }) : null });
  };

  const runCamera = async () => {
    push({ id: "camera", label: t("lab.step.camera"), state: "running", status: null,
           detail: null });
    const captures = await api.captureHistory(LAB, 5);
    if (captures.state !== "ok") {
      push({ id: "camera", label: t("lab.step.camera"), state: "refused", status: null,
             detail: t("lab.step.camera.unavailable") });
      return;
    }
    push({ id: "camera", label: t("lab.step.camera"), state: "ok",
           status: String(captures.data.count),
           detail: captures.data.count
             ? t("lab.step.camera.some")
             : t("lab.step.camera.none") });
  };

  const runAlerts = async () => {
    push({ id: "alerts", label: t("lab.step.alerts"), state: "running", status: null,
           detail: null });
    const alerts = await api.alerts(LAB);
    if (alerts.state !== "ok") {
      push({ id: "alerts", label: t("lab.step.alerts"), state: "refused", status: null,
             detail: t("lab.step.alerts.unavailable") });
      return;
    }
    push({ id: "alerts", label: t("lab.step.alerts"), state: "ok",
           status: String(alerts.data.alerts.length),
           detail: alerts.data.alerts.length
             ? t("lab.step.alerts.some") : t("lab.step.alerts.none") });
  };

  const runAll = async () => {
    setBusy(true);
    setFailure(null);
    try {
      if (!prepared) await prepare();
      await runSoil();
      await runClimate();
      await runIrrigation();
      await runWindow("a", 30.5, 70);
      await runWindow("b", 33.5, 55);
      await runCamera();
      await runAlerts();
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHead title={t("simulation.title")} lede={t("simulation.lede")}
                eyebrow={t("nav.group.farm")}
                actions={
                  <div className="inline">
                    <Button variant="primary" onClick={() => void runAll()} disabled={busy}>
                      {busy ? t("lab.running") : t("lab.run")}
                    </Button>
                    <Button onClick={() => void prepare()} disabled={busy}>
                      {t("lab.prepare")}
                    </Button>
                  </div>
                } />

      <Card>
        <div className="card-head">
          <h2>{t("lab.scope.title")}</h2>
          <Pill tone={prepared ? "ok" : "warn"}>
            {prepared === null ? t("common.unknown")
              : prepared ? t("lab.scope.ready") : t("lab.scope.missing")}
          </Pill>
        </div>
        <p className="card-sub">{t("lab.scope.body", { farm: LAB_FARM, plot: LAB_PLOT })}</p>
        <p className="hint">{t("lab.scope.isolation")}</p>
        {failure ? <FailurePanel failure={failure} /> : null}
      </Card>

      <Card>
        <div className="card-head"><h2>{t("lab.inputs.title")}</h2></div>
        <label className="field" htmlFor="lab-moisture">
          <span>{t("lab.inputs.moisture")}</span>
          <input id="lab-moisture" className="input" inputMode="decimal"
                 value={String(gasLevel)}
                 onChange={(event) => setGasLevel(Number(event.target.value) || 0)} />
        </label>
        <p className="hint">{t("lab.inputs.note")}</p>
      </Card>

      <Card>
        <div className="card-head"><h2>{t("lab.log.title")}</h2></div>
        {steps.length === 0
          ? <StatePanel kind="custom" title={t("lab.log.empty")} body={t("lab.log.emptyBody")} />
          : (
            <ul className="list">
              {steps.map((step) => (
                <li key={step.id} className="row-item">
                  <span className="row-main">
                    <span className="row-title">{step.label}</span>
                    {step.detail ? <span className="row-meta">{step.detail}</span> : null}
                  </span>
                  <Pill tone={step.state === "ok" ? "ok"
                    : step.state === "refused" ? "warn" : "muted"}>
                    {step.state === "running" ? t("lab.state.running")
                      : step.state === "refused" ? t("lab.state.refused")
                        : step.state === "skipped" ? t("lab.state.skipped")
                          : step.status ?? t("lab.state.ok")}
                  </Pill>
                </li>
              ))}
            </ul>
          )}
        <p className="hint">{t("lab.log.noActuation")}</p>
      </Card>
    </>
  );
}
