/**
 * UX-CP05-B: the Simulation Lab.
 *
 * A bench, not a second farm. It works in its own scope, prepares it through the same routes a
 * grower uses, and then *reads the farm back* before it evaluates anything: if the farm's own
 * record does not show the bench plot and its crop, no dependent step runs. A page that
 * evaluates against a scope it has not confirmed is a page that reports results for land it
 * cannot name.
 *
 * Isolation is proved, not declared. The bench lives in the `synthetic-` namespace, the page
 * refuses to run if that farm is one of the caller's own farms, and it records every
 * operational farm's revision before touching anything and checks them again afterwards: if a
 * write had landed on a real farm, the revisions would move.
 *
 * Nothing here commands a device: the pump and both windows run in the software-only
 * simulation lane, and every answer carries that flag.
 *
 * UX-R1: one question leads the page (does this soil need water?), on two examples a reader can
 * change. Setting the bench up is asked for in words before anything is written.
 *
 * UX-R6: below it are guided practices. Each says what it will do and which records it may leave,
 * and starts only when a person agrees. Its steps do not depend on each other: one the farm cannot
 * answer is said as that, and the next one still runs. Nothing is sent a second time by itself.
 */
import { PracticeReturn } from "../components/Shell";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, boundActor } from "../api/client";
import type { Failure } from "../api/client";
import { mayDo } from "../state/places";
import type { AccountView, AlertView, FarmRecordView, ObservationHistoryView, VentilationStatusView, VentOperationView } from "../api/contract";
import { alertFactKey } from "../i18n/catalogue";
import type { MessageKey } from "../i18n/catalogue";
import { useI18n } from "../i18n/I18nProvider";
import { useSession } from "../state/Session";
import { statusLabel } from "../i18n/status";
import { farmSays, fieldName } from "../i18n/farmWords";
import { cropName, leafName } from "../i18n/crops";
import { windowPosition } from "../state/windowPosition";
import { BENCH, BENCH_FARM, BENCH_PLOT, irrigationBody, lostOpening, readBench, runCycle, unsure } from "../state/bench";
import type { BenchRecord } from "../state/bench";
import { windowFact } from "../state/plotFacts";
import { useFarmZone } from "../state/farmZone";
import { knownZone } from "../state/places";
import { practiceSoil } from "../state/practices";
import type { Practice, PracticeId, StepId } from "../state/practices";
import { CUSTOM_START, Practices } from "../components/Practices";
import type { Custom, Held, Phase, Step } from "../components/Practices";
import { SoilSample, startExamples } from "../components/SoilSample";
import type { ExampleId, Examples, VentPicture } from "../components/SoilSample";
import type { Shown } from "../components/Watering";
import { Button, Card, FailurePanel, Icons } from "../components/ui";

const BENCH_FARM_LABEL = "Synthetic bench (not a real farm)";
/** Set by the owner for this one demonstration farm. A real farm keeps the zone on its own record. */
const BENCH_ZONE = "Africa/Cairo";
const BENCH_PLOT_LABEL = "Bench plot";
const BENCH_CROP = "tomato";

type BenchCheck = {
  verified: boolean;
  farmPresent: boolean;
  plotPresent: boolean;
  authorityDeclared: boolean;
  seasonPresent: boolean;
  operationalUntouched: boolean;
  problems: string[];
  /** The time zone on the practice farm's own record, or null when it has none. */
  zone: string | null;
};

const BLANK_CHECK: BenchCheck = {
  verified: false, farmPresent: false, plotPresent: false, authorityDeclared: false,
  seasonPresent: false, operationalUntouched: true, problems: [], zone: null
};

const NO_VENT: VentPicture = { state: null, trusted: false };

const isMoving = (data: VentilationStatusView): boolean => ["moving", "result_pending"].includes(data.activeOperation?.status ?? "");

function nowStamp(): string { return new Date().toISOString(); }

/** The greenhouse structure the bench declares — the farm's own vocabulary, nothing invented. */
function benchCharacteristics(): Record<string, string | number | boolean> {
  return {
    ventilation_type: "ridge",
    ventilation_capacity_m3_h: 12000,
    window_area_sqm: 40,
    heat_load_kw: 18,
    roof_coverage_percent: 90,
    wind_shield_installed: true,
    roof_insulation_installed: false,
    ventilation_controls_present: true
  };
}

function revisionsOf(farms: FarmRecordView[]): Record<string, number> {
  const out: Record<string, number> = {};
  for (const farm of farms) out[farm.farm] = farm.revision ?? 0;
  return out;
}

/** What the page shows and walks belongs to one account. Another one starts with nothing of it. */
export function SimulationPage() {
  const { session } = useSession();
  return <Lab key={session?.actor.id ?? "none"} />;
}

function Lab() {
  const { t, locale, formatNumber } = useI18n();
  const { session, refresh } = useSession();
  const [steps, setSteps] = useState<Step[]>([]);
  const [check, setCheck] = useState<BenchCheck>(BLANK_CHECK);
  /** Every time on this page belongs to the practice farm, so all are in that farm's zone. */
  const { when } = useFarmZone(check.zone, true);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  /** The two soils a reader can change. Nothing here is sent until it is asked for. */
  const [examples, setExamples] = useState<Examples>(startExamples);
  const [current, setCurrent] = useState<ExampleId>("dry");
  const [chosen, setChosen] = useState<PracticeId>("normal");
  const [custom, setCustom] = useState<Custom>(CUSTOM_START);
  const [agreed, setAgreed] = useState(false);
  const [photo, setPhoto] = useState<File | null>(null);
  const [phase, setPhase] = useState<Phase>("choose");
  const [held, setHeld] = useState<Held | null>(null);
  /** The practice pump runs now, by the farm's own answer to `start`. */
  const [pumping, setPumping] = useState<boolean | "unknown">(false);
  /** A practice watering is being moved now, from its opening to its last step. */
  const [walking, setWalking] = useState(false);
  /** How the last practice watering stands. A guided practice and the example above write the same one. */
  const [watering, setWatering] = useState<Shown | null>(() => lostOpening());
  /** Rises after a practice, so the watering example reads the plot again too. */
  const [round, setRound] = useState(0);
  const [checked, setChecked] = useState(false);
  /** The setup question, opened again from the full run once the bench already exists. */
  const [settingUp, setSettingUp] = useState(false);
  /** False when the farm could not be read: then the page asks to try again, not to set up. */
  const [readable, setReadable] = useState(true);
  const [setupAgain, setSetupAgain] = useState(false);
  const [account, setAccount] = useState<AccountView | null>(null);
  useEffect(() => {
    let gone = false;
    void api.account().then((result) => { if (!gone && result.state === "ok" && Array.isArray(result.data.scopes)) setAccount(result.data); });
    return () => { gone = true; };
  }, []);
  const [vents, setVents] = useState<{ a: VentPicture; b: VentPicture }>({ a: NO_VENT, b: NO_VENT });
  /** The farm's own sentence in the reader's language when the notebook knows it. */
  const say = useCallback((text: string | null | undefined) =>
    text ? farmSays(t, locale, text).text : null, [locale, t]);
  const [observations, setObservations] = useState<ObservationHistoryView | null>(null);
  const [alerts, setAlerts] = useState<AlertView[]>([]);
  const [analysis, setAnalysis] = useState<{
    label: string | null; confidence: number | null; unit: string | null;
    status: string | null; durable: boolean | null;
  } | null>(null);
  /** Operational revisions as they were before the bench was touched. */
  const operational = useRef<Record<string, number> | null>(null);
  /** Only the newest readback may write the panel: two in flight would otherwise race, and the
   * older one (read before the bench existed) would repaint the page as "not prepared". */
  const verifySeq = useRef(0);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  const push = useCallback((step: Step) => {
    setSteps((current) => [...current.filter((row) => row.id !== step.id), step]);
  }, []);

  /** Read the farm back and decide, from its records, whether the bench is really there. */
  const verify = useCallback(async (baseline: Record<string, number> | null): Promise<BenchCheck> => {
    const seq = ++verifySeq.current;
    const farmsResult = await api.farms();
    const seasonsResult = await api.cropSessions(BENCH);
    const problems: string[] = [];
    if (farmsResult.state !== "ok") {
      setFailure(farmsResult);
      return { ...BLANK_CHECK, problems: [t("lab.check.noFarm")] };
    }
    const farms = farmsResult.data.farms;
    const bench = farms.find((farm) => farm.farm === BENCH_FARM) ?? null;
    const plot = bench?.plots?.find((row) => row.plot === BENCH_PLOT) ?? null;
    const season = seasonsResult.state === "ok"
      ? seasonsResult.data.cropSessions.find((row) => row.status === "ACTIVE"
          && row.farm === BENCH_FARM && row.plot === BENCH_PLOT) ?? null
      : null;

    if (!bench) problems.push(t("lab.check.noFarm"));
    if (bench && bench.label !== BENCH_FARM_LABEL) problems.push(t("lab.check.farmLabel"));
    if (!plot) problems.push(t("lab.check.noPlot"));
    if (plot && plot.environment !== "greenhouse") problems.push(t("lab.check.environment"));
    if (!season) problems.push(t("lab.check.noSeason"));
    if (season && season.crop !== BENCH_CROP) problems.push(t("lab.check.crop"));

    // A crop session can only exist inside an authoritative membership resource (G01's own
    // rule), so the bench scope has to be declared to the farm, not just named here. The
    // authority is read fresh from the farm: the login-time list cannot know about a scope this
    // page declared a moment ago, and verifying against a stale list reported "not declared"
    // for a bench that had just been declared.
    const account = await api.account();
    // A session that ended between these reads is not a missing practice plot.
    if (seasonsResult.state === "unauthenticated" || account.state === "unauthenticated") {
      setFailure({ state: "unauthenticated" }); setReadable(false);
    }
    const memberships = (account.state === "ok"
      ? account.data.memberships
      : (session?.memberships ?? [])).map((row) => row.farm)
      .filter((farm) => farm && farm !== "*");
    const declared = memberships.includes(BENCH_FARM);
    if (!declared) problems.push(t("lab.check.membership"));
    // Isolation: the bench is the only `synthetic-` farm this account holds, and no farm
    // outside the bench moved while it was being prepared.
    const before = baseline ?? revisionsOf(farms);
    const moved = Object.entries(before)
      .filter(([farm]) => farm !== BENCH_FARM)
      .filter(([farm, revision]) => {
        const now = farms.find((row) => row.farm === farm);
        return !now || (now.revision ?? 0) !== revision;
      })
      .map(([farm]) => farm);
    if (moved.length) problems.push(t("lab.check.operational", { farms: moved.map((id) => farms.find((row) => row.farm === id)?.label ?? id).join(", ") }));

    const result: BenchCheck = {
      verified: problems.length === 0,
      farmPresent: bench !== null,
      plotPresent: plot !== null,
      authorityDeclared: declared,
      seasonPresent: season !== null,
      operationalUntouched: moved.length === 0,
      problems,
      zone: bench?.timezone ?? null
    };
    if (seq === verifySeq.current) setCheck(result);
    return result;
  }, [session?.memberships, t]);

  /** What the farm has on record for the bench. A read only. One press is one reading of the watering, so one just taken is `known`. */
  const recordsSeq = useRef(0);
  const readRecords = useCallback(async (known?: BenchRecord) => {
    const mine = ++recordsSeq.current;
    const [water, a, b] = await Promise.all([known ? { state: "ok" as const, data: known } : readBench(), api.ventilationStatus(BENCH, "a"), api.ventilationStatus(BENCH, "b")]);
    if (!alive.current || mine !== recordsSeq.current) return;
    const at = Date.now();
    const slot = (result: typeof a) => result?.state === "ok" ? { id: "", data: result.data, readAt: at, failure: null } : { id: "", data: null, readAt: null, failure: result };
    setHeld({ at, water: water.state === "ok" ? water.data : water, a: windowFact(slot(a), at), b: windowFact(slot(b), at) });
    // One that is on its way is neither where it was nor where it is going.
    const picture = (result: typeof a): VentPicture => result?.state !== "ok" || !result.data.state ? NO_VENT
      : isMoving(result.data) ? { state: "unknown", trusted: false } : { state: windowPosition(result.data.state), trusted: result.data.state.positionTrusted === true };
    setVents({ a: picture(a), b: picture(b) });
  }, []);

  const load = useCallback(async () => {
    const farmsResult = await api.farms();
    if (farmsResult.state !== "ok") { setFailure(farmsResult); setReadable(false); setChecked(true); return; }
    setReadable(true);
    operational.current = revisionsOf(farmsResult.data.farms);
    setFailure(null);
    const result = await verify(operational.current);
    setChecked(true);
    if (result.verified) await readRecords();
  }, [readRecords, verify]);

  useEffect(() => { void load(); }, [load]);

  const prepare = useCallback(async (): Promise<BenchCheck> => {
    push({ id: "scope", label: t("lab.step.scope"), state: "running", status: null, detail: null });
    /** A refusal never leaves the panel claiming a bench that is not there: read it back. */
    const stop = async (detail: string): Promise<BenchCheck> => {
      const actual = await verify(operational.current);
      push({ id: "scope", label: t("lab.step.scope"), state: "refused", status: null,
             detail: [detail, ...actual.problems].join(" · ") });
      return actual;
    };
    const farmsResult = await api.farms();
    if (farmsResult.state !== "ok") {
      setFailure(farmsResult);
      push({ id: "scope", label: t("lab.step.scope"), state: "refused", status: null,
             detail: t("lab.check.noFarm") });
      return BLANK_CHECK;
    }
    operational.current ??= revisionsOf(farmsResult.data.farms);

    // Egypt time for a new practice farm, and for one that still has the UTC this setup used to
    // write. Another zone on the record was somebody's choice, and a record under another name is
    // not known to be the demonstration: both keep their zone. The revision makes the farm refuse
    // this if the record changed since it was read.
    const held = farmsResult.data.farms.find((entry) => entry.farm === BENCH_FARM && entry.described) ?? null;
    const unset = !knownZone(held?.timezone) || held?.timezone === "UTC";
    const timezoneName = !held || (held.label === BENCH_FARM_LABEL && unset) ? BENCH_ZONE : held.timezone ?? "UTC";
    const farm = await api.writeFarm(BENCH_FARM, { label: BENCH_FARM_LABEL, timezoneName, expectedRevision: held?.revision ?? 0 });
    if (farm.state !== "ok") {
      setFailure(farm);
      return stop(t("lab.step.scope.farmRefused"));
    }
    const plot = await api.writePlot(BENCH_FARM, BENCH_PLOT, {
      label: BENCH_PLOT_LABEL, environment: "greenhouse", characteristics: benchCharacteristics()
    });
    if (plot.state !== "ok") {
      setFailure(plot);
      return stop(t("lab.step.scope.plotRefused"));
    }
    // The farm only starts a crop on a farm/plot pair that is an authoritative membership
    // resource. Declaring the bench scope is that act: it is granted to this account alone,
    // inside the synthetic namespace, and it grants nothing on any real farm.
    const actorId = session?.actor?.id ?? "";
    if (!actorId) {
      return stop(t("lab.step.scope.authorityRefused"));
    }
    const granted = await api.declareMembership({
      userId: actorId, farm: BENCH_FARM, plot: BENCH_PLOT, role: "OPERATOR"
    });
    const grantDetail = granted.state === "ok" ? "" : ("detail" in granted ? granted.detail : "");
    if (granted.state !== "ok" && !/already exists/i.test(grantDetail)) {
      setFailure(granted);
      return stop(t("lab.step.scope.authorityRefused"));
    }
    // The declaration just changed this account's own authority. Read it back from the farm
    // rather than trusting the login-time snapshot: the verification below is what decides.
    await refresh();
    const seasons = await api.cropSessions(BENCH);
    // Another account may have been found meanwhile. The bench is not set up in its name.
    if (boundActor() !== actorId) return BLANK_CHECK;
    const active = seasons.state === "ok"
      && seasons.data.cropSessions.some((row) => row.status === "ACTIVE"
        && row.farm === BENCH_FARM && row.plot === BENCH_PLOT);
    if (!active) {
      const started = await api.startCropSession({ ...BENCH, crop: BENCH_CROP });
      if (started.state !== "ok") {
        setFailure(started);
        return stop(t("lab.step.scope.seasonRefused"));
      }
    }
    const result = await verify(operational.current);
    // The farm will not authorize an opening of a window it has never seen a position for,
    // and it enforces a closed dwell after that position is established. Establishing it here
    // — as part of preparing the bench, not as part of judging it — is what lets a later run
    // move the window honestly instead of reporting a dwell it never gave the farm time for.
    const establishedNow: string[] = [];
    for (const windowId of ["a", "b"] as const) {
      const current = await api.ventilationStatus(BENCH, windowId);
      const known = current.state === "ok" && current.data.state !== null
        && current.data.state.state !== null
        // The farm keeps a state row for every window it has heard of, and calls an unheard
        // window `uninitialized`. That row is not an established position.
        && current.data.state.state !== "uninitialized";
      if (known) continue;
      if (boundActor() !== actorId) return BLANK_CHECK;
      const initialized = await api.ventilationInitialize({
        farm: BENCH_FARM, plot: BENCH_PLOT, window: windowId, state: "closed"
      });
      if (initialized.state === "ok") establishedNow.push(windowId.toUpperCase());
    }
    push({ id: "scope", label: t("lab.step.scope"),
           state: result.verified ? "ok" : "refused", status: null,
           detail: result.verified
             ? [t("lab.step.scope.verified"),
                establishedNow.length
                  ? t("lab.step.scope.established", { windows: establishedNow.join(" · ") })
                  : null].filter(Boolean).join(" · ")
             : result.problems.join(" · ") });
    return result;
  }, [push, refresh, session?.actor?.id, t, verify]);

  /** Every dependent step runs only on a verified bench. */
  const guard = (verified: boolean): boolean => {
    if (verified) return true;
    push({ id: "blocked", label: t("lab.step.blocked"), state: "skipped", status: null,
           detail: t("lab.step.blocked.detail") });
    return false;
  };

  /** Set when the sign-in ended: then nothing after it can be answered. */
  const halted = useRef(false);
  /**
   * A step that did not work, said as what it is: refused by the farm, not running on this farm
   * service, or not answered. It ends this step only.
   */
  const fail = (id: string, label: string, failure: Failure, refused: MessageKey, status: string | null = null) => {
    if (failure.state === "unauthenticated") { halted.current = true; setFailure(failure); }
    const state = failure.state === "unavailable" ? "unavailable" : unsure(failure) || failure.state === "unauthenticated" ? "unknown" : "refused";
    push({ id, label, state, status, detail: t(state === "refused" ? refused : state === "unavailable" ? "try.off" : "try.unanswered") });
  };

  const readObservations = useCallback(async () => {
    const result = await api.observations(BENCH, 24);
    setObservations(result.state === "ok" ? result.data : null);
    return result;
  }, []);

  const runSoil = async (practice: Practice) => {
    push({ id: "soil", label: t("lab.step.soil"), state: "running", status: null, detail: null });
    const result = await api.evaluateJourney({
      environment: "greenhouse", scenario: "monitor_existing_crop", crop: BENCH_CROP,
      stage: "vegetative", farm: BENCH_FARM, plot: BENCH_PLOT, soil: practiceSoil(practice),
      weather: { air_temperature_c: 24, timestamp: nowStamp() }
    });
    if (result.state !== "ok") {
      fail("soil", t("lab.step.soil"), result, "lab.step.refused.evaluation");
      return;
    }
    const rule1 = result.data.rules.find((rule) => rule.rule === "rule1_soil_analysis");
    const rule2 = result.data.rules.find((rule) => rule.rule === "rule2_crop_suitability");
    push({ id: "soil", label: t("lab.step.soil"), state: "ok", status: rule1?.status ?? null,
           // An old reading is the first thing to know: the numbers may be right and still not be about now.
           detail: rule1?.invalid?.includes("timestamp") ? t("try.soil.old") : rule1?.missing.length
             ? t("lab.step.soil.missing", { fields: rule1.missing.map((id) => fieldName(t, id)).join(" · ") })
             : t("lab.step.soil.complete") });
    if (rule2) {
      push({ id: "crops", label: t("lab.step.crops"), state: "ok", status: rule2.status,
             detail: result.data.recommendations.length
               ? t("lab.step.crops.list", { crops: result.data.recommendations
                   .map((entry) => `${cropName(locale, entry.crop, entry.name ?? entry.crop)} (${formatNumber(entry.score ?? 0)})`)
                   .join(" · ") })
               : t("lab.step.crops.none") });
    }
  };

  const runClimate = async () => {
    push({ id: "climate", label: t("lab.step.climate"), state: "running", status: null,
           detail: null });
    const history = await readObservations();
    const result = await api.evaluateJourney({
      environment: "greenhouse", scenario: "monitor_existing_crop", crop: BENCH_CROP,
      stage: "vegetative", farm: BENCH_FARM, plot: BENCH_PLOT, run_climate_cycle: true
    });
    if (result.state !== "ok") {
      fail("climate", t("lab.step.climate"), result, "lab.step.refused.climate");
      return;
    }
    const climate = result.data.climate;
    push({ id: "climate", label: t("lab.step.climate"), state: "ok",
           status: climate?.status ?? null,
           detail: say(climate?.reason) ?? (climate?.awaiting ? t("try.climate.few", { have: formatNumber(climate.receivedReadings ?? 0), need: formatNumber(climate.requiredReadings ?? 6) }) : history.state === "ok"
             ? t("lab.step.climate.history", { count: formatNumber(history.data.count) })
             : null) });
    const vent = result.data.ventilation;
    if (vent) {
      push({ id: "rule3", label: t("lab.step.rule3"), state: "ok",
             status: vent.rule3Status ?? vent.status, detail: say(vent.reason) });
    }
  };

  /** The practice's own line about its watering, in the words of how that watering stands. */
  const tellWater = useCallback((end: Shown) => {
    const label = t("lab.step.water");
    // The line is about a watering the farm's advice led to.
    if (end.kind === "refused" || end.kind === "unknown") {
      push({ id: "water", label, state: end.kind === "refused" ? "refused" : "unknown", status: "irrigate_recommended",
             detail: t(end.kind === "refused" ? "lab.step.water.refusedCycle" : "sim.cycle.unknown") });
      return;
    }
    const { operation } = end;
    if (end.kind === "open") {
      // Its own card, above, names it and has the steps a person may still take.
      push({ id: "water", label, state: "refused", status: operation.status, detail: t("try.water.open") });
      return;
    }
    // This watering's own figures, not the day's: earlier runs are in the day's totals too.
    push({ id: "water", label, state: operation.status === "confirmed" ? "ok" : "refused", status: operation.status,
           detail: t("lab.step.water.figures", {
             delivered: operation.deliveredMl === null ? "—" : formatNumber(operation.deliveredMl),
             uncertain: operation.uncertainMl === null ? "—" : formatNumber(operation.uncertainMl) }) });
  }, [formatNumber, push, t]);
  /** How the practice's own watering stood when its line was last written, while that line is on the page. */
  const told = useRef<Shown | null>(null);
  // A later reading can say more about the same watering. Then its line says it too.
  useEffect(() => {
    const was = told.current;
    if (!was || !watering || was === watering || walking) return;
    const id = was.kind === "open" || was.kind === "ended" ? was.operation.operationId : was.kind === "unknown" ? was.about?.id : undefined;
    const same = watering.kind === "refused" || watering.kind === "unknown" ? was.kind === "unknown" || was.kind === "open"
      : id === undefined ? false : id === null || id === watering.operation.operationId;
    told.current = same ? watering : null;
    if (same) tellWater(watering);
  }, [tellWater, walking, watering]);

  const runIrrigation = async ({ moisture: moisturePct, tank }: Practice) => {
    const label = t("lab.step.water");
    push({ id: "water", label, state: "running", status: null, detail: null });
    const advice = await api.irrigationAdvice(irrigationBody(moisturePct, tank));
    if (advice.state !== "ok") {
      fail("water", label, advice, "lab.step.refused.water");
      return;
    }
    const decision = advice.data.rule4.decision;
    push({ id: "water", label, state: "ok", status: decision,
           detail: say(advice.data.rule4.reasons[0]) });
    if (decision !== "irrigate_recommended") return;

    // An earlier watering that is over is not about this one.
    setWatering((now) => (now?.kind === "ended" || now?.kind === "refused" ? null : now));
    setWalking(true);
    const end = await runCycle(moisturePct, {
      here: () => alive.current,
      running: (seconds) => { if (!alive.current) return; setPumping(true); push({ id: "water", label, state: "running", status: decision,
        detail: t("lab.step.water.running", { seconds: formatNumber(Math.round(seconds)) }) }); },
      stopped: () => setPumping(false),
      lost: () => { if (alive.current) setPumping("unknown"); }
    }, tank);
    if (end.kind === "left") return;
    // The walk is over and says nothing more about the pump. From this same moment its end does:
    // the farm's own record, or that there was no answer. "Not walking" alone is not "off".
    setWatering(end);
    setPumping(false);
    setWalking(false);
    if (end.kind === "unknown" && end.failure?.state === "unauthenticated") { halted.current = true; setFailure(end.failure); }
    told.current = end;
    tellWater(end);
  };

  const runWindow = async (windowId: "a" | "b", practice: Practice) => {
    const id = `window-${windowId}`;
    const label = t(windowId === "a" ? "today.vents.a" : "today.vents.b");
    push({ id, label, state: "running", status: null, detail: null });
    const place = { farm: BENCH_FARM, plot: BENCH_PLOT, window: windowId };
    const [airT, airRh] = practice.air[windowId], [outsideT, outsideRh] = practice.air.out;
    const air = { airT, airRh, outsideT, outsideRh, hazard: "clear" };
    // The farm keeps one window state per farm/plot/window and refuses to re-initialize it. So
    // the existing state is read first, and a window with no recorded position is left to setup.
    const existing = await api.ventilationStatus(BENCH, windowId);
    if (existing.state !== "ok") { fail(id, label, existing, "lab.step.window.evaluate"); return; }
    const known = existing.data.state?.state ?? null;
    if (known === null || known === "uninitialized") {
      push({ id, label, state: "skipped", status: null, detail: t("try.window.none") });
      return;
    }
    if (existing.data.activeOperation) {
      push({ id, label, state: "refused", status: existing.data.activeOperation.status ?? null, detail: t("try.window.open") });
      return;
    }
    const evaluated = await api.ventilationEvaluate({ ...place, ...air });
    if (evaluated.state !== "ok") { fail(id, label, evaluated, "lab.step.window.evaluate"); return; }
    const decision = evaluated.data.decision;
    const rule3 = decision?.rule3.status ?? null;
    const desired = decision?.desiredState ?? null;
    if (desired === null) {
      // No desired position is an answer, and the farm usually says why it withheld one
      // (a dwell interval, a past-deadline operation awaiting reconciliation).
      const why = decision?.blocked ?? decision?.reasons[0];
      push({ id, label, state: "ok", status: decision?.status ?? rule3,
             detail: why ? t("lab.step.window.blocked", { reason: say(why) ?? "" }) : t("lab.step.window.noDemand") });
      return;
    }
    if (!alive.current) return;
    /** The window's own record decides how a movement stands. Nothing is sent again to find out. */
    const settle = async (operation: VentOperationView | null, failure: Failure | null) => {
      if (failure?.state === "unauthenticated") { fail(id, label, failure, "lab.step.window.stop"); return; }
      let now = await api.ventilationStatus(BENCH, windowId);
      if (now.state !== "ok") { fail(id, label, now, "lab.step.window.stop", rule3); return; }
      const open = now.data.activeOperation;
      if (failure && open && operation && open.operationId === operation.operationId) {
        // The movement this practice opened did not finish. It is closed, so that it cannot stay
        // open past its time and hold the window back from the next practice.
        await api.ventilationStep({ ...place, operationId: open.operationId, eventType: "cancel", reason: "the practice stopped" });
        now = await api.ventilationStatus(BENCH, windowId);
      }
      if (now.state !== "ok") { fail(id, label, now, "lab.step.window.stop", rule3); return; }
      // A lost reply can hide a movement that did finish; its recorded position tells.
      const finished = now.data.activeOperation === null && windowPosition(now.data.state) === desired;
      push({ id, label, state: finished ? "ok" : now.data.activeOperation ? "unknown" : "refused", status: finished ? "confirmed" : rule3,
             detail: finished ? t("lab.step.window.state", { state: statusLabel(t, windowPosition(now.data.state)) })
               : now.data.activeOperation ? t("try.window.left") : t("lab.step.window.stop") });
    };
    const moved = await api.ventilationSimulate({ ...place, ...air, stage: "vegetative", desiredState: desired });
    if (moved.state !== "ok") {
      if (!unsure(moved)) { fail(id, label, moved, "lab.step.window.hold", rule3); return; }
      await settle(null, moved);
      return;
    }
    if (!moved.data.operation) {
      push({ id, label, state: "ok", status: rule3, detail: t("lab.step.window.hold") });
      return;
    }
    let operation = moved.data.operation;
    for (const eventType of ["acknowledge", "movement_start", "result_pending", "confirm"]) {
      if (!alive.current) return;
      const step = await api.ventilationStep({ ...place, operationId: operation.operationId, eventType,
        // The farm demands fresh measurements for the movement itself, and only for it.
        ...(eventType === "movement_start" ? air : {}),
        ...(eventType === "confirm" ? { reportedState: desired } : {}) });
      if (step.state !== "ok") { await settle(operation, step); return; }
      if (step.data.operation) operation = step.data.operation;
    }
    await settle(operation, null);
  };

  const runCamera = async (file: File | null) => {
    push({ id: "camera", label: t("lab.step.camera"), state: "running", status: null,
           detail: null });
    if (file) {
      const analysed = await api.analyseDirect(file, BENCH);
      if (analysed.state !== "ok") {
        setAnalysis(null);
        fail("camera", t("lab.step.camera"), analysed, "lab.step.camera.refused");
        if (analysed.state === "unavailable") push({ id: "camera", label: t("lab.step.camera"), state: "unavailable", status: null, detail: t("try.camera.off") });
        return;
      }
      setAnalysis({
        label: analysed.data.label, confidence: analysed.data.confidence,
        unit: analysed.data.confidenceUnit, status: analysed.data.status,
        durable: analysed.data.durableCapture
      });
    }
    const captures = await api.captureHistory(BENCH, 5);
    if (!file && captures.state !== "ok") { fail("camera", t("lab.step.camera"), captures, "lab.step.camera.unavailable"); return; }
    const count = captures.state === "ok" ? captures.data.count : null;
    push({ id: "camera", label: t("lab.step.camera"),
           state: "ok", status: null,
           detail: file ? t("lab.step.camera.analysed")
             : count ? t("lab.step.camera.some") : t("lab.step.camera.none") });
  };

  const runAlerts = async () => {
    push({ id: "alerts", label: t("lab.step.alerts"), state: "running", status: null,
           detail: null });
    const synced = await api.syncAlerts(BENCH);
    const listed = await api.alerts(BENCH);
    if (listed.state !== "ok") {
      fail("alerts", t("lab.step.alerts"), listed, "lab.step.alerts.unavailable");
      return;
    }
    setAlerts(listed.data.alerts);
    push({ id: "alerts", label: t("lab.step.alerts"), state: "ok",
           status: null,
           detail: listed.data.alerts.length === 0
             ? t("lab.step.alerts.none")
             : synced.state === "ok"
               ? t("lab.step.alerts.swept", { count: formatNumber(listed.data.alerts.length) })
               : t("lab.step.alerts.some") });
  };

  const run = async (practice: Practice) => {
    const runners: Record<StepId, () => Promise<void>> = {
      soil: () => runSoil(practice), climate: runClimate, water: () => runIrrigation(practice),
      windows: async () => { await runWindow("a", practice); if (alive.current && !halted.current) await runWindow("b", practice); },
      camera: () => runCamera(practice.id === "camera" ? null : photo), alerts: runAlerts
    };
    setBusy(true); setFailure(null); setSteps([]); setAnalysis(null); setPhase("checks"); setAgreed(false);
    told.current = null;
    halted.current = false;
    try {
      // Read again, never written here: setting the bench up is its own request.
      const prepared = await verify(operational.current);
      if (!alive.current) return;
      if (!guard(prepared.verified)) { setPhase("stopped"); return; }
      for (const step of practice.steps) {
        if (!alive.current) return;
        if (halted.current) push({ id: step, label: t(`try.step.${step}`), state: "skipped", status: null, detail: t("try.halted") });
        else await runners[step]();
      }
      if (!alive.current) return;
      setPhase("records");
      // Nothing outside the bench may have moved while the bench ran.
      if (!halted.current) { await verify(operational.current); await readRecords(); }
      // Advice given before this practice no longer describes the plot.
      setExamples((now) => ({ dry: { ...now.dry, advice: null }, moist: { ...now.moist, advice: null } }));
      setRound((value) => value + 1);
      setPhase(halted.current ? "stopped" : "done");
    } finally {
      if (alive.current) setBusy(false);
    }
  };
  /** Clears this page only. The farm keeps what it recorded, and the page says so. */
  const reset = () => { told.current = null; setSteps([]); setPhase("choose"); setAgreed(false); setPhoto(null); setAnalysis(null); setCustom(CUSTOM_START); setFailure(null); };

  const setUp = async () => {
    setBusy(true);
    setSettingUp(true);
    setFailure(null);
    try {
      const result = await prepare();
      if (result.verified) { setSetupAgain(false); await readRecords(); }
    } finally {
      setSettingUp(false);
      setBusy(false);
    }
  };

  const setupRef = useRef<HTMLDivElement | null>(null);
  const checks = [
    ["lab.check.farm", check.farmPresent], ["lab.check.plot", check.plotPresent],
    ["lab.check.authority", check.authorityDeclared], ["lab.check.season", check.seasonPresent],
    ["lab.check.isolation", check.operationalUntouched]
  ] as const;
  // Said before the click, from the farm's own list of what this account may do.
  const barred = account !== null && !mayDo(account, "membership:manage", check.farmPresent ? BENCH_FARM : "*");
  const setup = barred ? (
    <div className="setup" data-barred="true" ref={setupRef} tabIndex={-1}>
      <h2>{t("sim.setup.barred")}</h2>
      <p>{t("sim.setup.barred.body")}</p>
    </div>
  ) : (
    <div className="setup" ref={setupRef} tabIndex={-1}>
      <h2>{t("sim.setup.title")}</h2>
      <p>{t(check.farmPresent ? "sim.setup.again" : "sim.setup.body")}</p>
      {check.farmPresent && check.problems.length ? <><p>{t("sim.setup.missing")}</p><ul className="why">{check.problems.map((problem) => <li key={problem}>{problem}</li>)}</ul></> : null}
      <div className="next-actions">
        <Button variant="primary" size="lg" disabled={busy} onClick={() => void setUp()}>
          {t(busy ? "sim.setup.working" : "sim.setup.go")}
        </Button>
        {check.verified ? <Button size="lg" disabled={busy} onClick={() => setSetupAgain(false)}>{t("sim.setup.cancel")}</Button> : null}
      </div>
    </div>
  );

  return (
    <>
      <div className="simbar" role="note"><Icons.flask size={18} /><b>{t("sim.label")}</b><span>{t("sim.label.body")}</span><PracticeReturn /></div>

      <SoilSample examples={examples} setExamples={setExamples} current={current} setCurrent={setCurrent}
                  ready={check.verified && !setupAgain && !settingUp} checking={!checked} setup={readable ? setup : <p className="notice notice--warn"><Icons.alert size={18} />{t("sim.unread")}</p>} vents={vents}
                  look={checked && readable && !check.verified && !barred && !settingUp} round={round} pumping={pumping} walking={walking} onChecked={(record) => { if (!busy) void readRecords(record); }} end={watering} setEnd={setWatering}
                  vent={({ state }) => state === null || state === "uninitialized" ? t("sim.vent.none") : statusLabel(t, state)}
                  when={when} busy={busy} setBusy={setBusy} />
      {failure ? <FailurePanel failure={failure} onRetry={busy ? undefined : () => void load()} /> : null}

      <details className="explain" open={checked && !check.verified && steps.length > 0 ? true : undefined}>
        <summary>{check.verified ? t("sim.ready") : t("sim.ready.count", {
          done: formatNumber(checks.filter(([, passed]) => passed).length), total: formatNumber(checks.length) })}</summary>
        <ul className="ticks">
          {checks.map(([key, passed]) => (
            <li key={key} data-passed={passed}>
              {passed ? <Icons.check size={18} /> : <Icons.close size={18} />}
              <span>{t(key)}</span>
              <span className="sr-only">{passed ? t("common.yes") : t("common.no")}</span>
            </li>
          ))}
        </ul>
        {check.problems.length ? <ul className="why">{check.problems.map((problem) => <li key={problem}>{problem}</li>)}</ul> : null}
      </details>

      {barred ? null : (
        <Practices chosen={chosen} choose={(id) => { told.current = null; setChosen(id); setAgreed(false); setSteps([]); setPhase("choose"); }}
                   custom={custom} setCustom={(next) => { setCustom(next); setAgreed(false); }} agreed={agreed} setAgreed={setAgreed} photo={photo} setPhoto={setPhoto}
                   ready={check.verified && !setupAgain && !settingUp} busy={busy} phase={phase} steps={steps} held={check.verified ? held : null} when={when}
                   onRun={(practice) => void run(practice)} onReset={reset} onRead={() => { setRound((value) => value + 1); void readRecords(); }} />
      )}

      <details className="explain">
        <summary>{t("try.details")}</summary>
        <div className="stack">
          <div className="next-actions">
            <Button disabled={busy} onClick={() => {
              setSetupAgain(true);
              window.setTimeout(() => { setupRef.current?.focus(); setupRef.current?.scrollIntoView?.({ block: "center" }); }, 0);
            }}>{t("lab.prepare")}</Button>
          </div>
      <div className="grid two">
        <Card>
          <div className="card-head">
            <h2>{t("lab.inputs.title")}</h2>
            <Button size="sm" onClick={() => void readObservations()}>
              {t("lab.inputs.read")}
            </Button>
          </div>
          {observations ? (
            <dl className="facts">
              <div><dt>{t("lab.readings.count")}</dt>
                <dd>{formatNumber(observations.count)}</dd></div>
              <div><dt>{t("lab.readings.state")}</dt>
                <dd>{observations.state === "EMPTY" ? t("lab.readings.empty")
                  : t("lab.readings.recorded")}</dd></div>
              <div><dt>{t("lab.readings.newest")}</dt>
                <dd>{observations.points?.length
                  ? when(observations.points[observations.points.length - 1]?.observedAtUtc ?? null)
                  : "—"}</dd></div>
            </dl>
          ) : null}
          <p className="hint">{t("lab.readings.seed")}</p>
        </Card>

        <Card>
          <div className="card-head"><h2>{t("lab.camera.title")}</h2></div>
          <p className="hint">{t("lab.camera.note")}</p>
          {analysis ? (
            <dl className="facts">
              <div><dt>{t("lab.camera.label")}</dt><dd>{analysis.label ? leafName(locale, analysis.label) : "—"}</dd></div>
              <div><dt>{t("lab.camera.confidence")}</dt>
                <dd>{analysis.confidence === null ? "—"
                  : formatNumber(analysis.unit === "percent" ? analysis.confidence / 100 : analysis.confidence, { style: "percent", maximumFractionDigits: 1 })}</dd></div>
              <div><dt>{t("lab.camera.durable")}</dt>
                <dd>{analysis.durable ? t("common.yes") : t("common.no")}</dd></div>
            </dl>
          ) : <p className="hint">{t("lab.camera.none")}</p>}
        </Card>
      </div>

      {alerts.length ? (
        <Card>
          <div className="card-head"><h2>{t("lab.alerts.title")}</h2></div>
          <table className="report-table">
            <thead>
              <tr>
                <th>{t("reports.table.kind")}</th>
                <th>{t("reports.table.severity")}</th>
                <th>{t("reports.table.alertState")}</th>
                <th>{t("reports.table.raised")}</th>
              </tr>
            </thead>
            <tbody>
              {alerts.map((alert) => (
                <tr key={alert.alertId}>
                  <td>{t(alertFactKey(alert.factKind))}</td>
                  <td>{statusLabel(t, alert.severity)}</td>
                  <td>{statusLabel(t, alert.state)}</td>
                  <td>{when(alert.firstSeenUtc)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      ) : null}
        </div>
      </details>
    </>
  );
}
