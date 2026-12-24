/**
 * The watering example: two soils a reader can change, and one question to the farm.
 *
 * Four things are kept apart on purpose: the picture (an illustration), the number typed (an
 * input), the farm's advice (an answer to that number), and the simulated watering (a record the
 * farm keeps). Choosing an example or moving the slider changes only the first two.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import type { Dispatch, ReactNode, SetStateAction } from "react";
import { api } from "../api/client";
import type { Failure, Result } from "../api/client";
import type { IrrigationAdviceView, PumpOperationView } from "../api/contract";
import { useI18n } from "../i18n/I18nProvider";
import type { MessageKey } from "../i18n/catalogue";
import { readNumber } from "../i18n/number";
import { SceneStage } from "../scene/SceneStage";
import { BENCH, irrigationBody, MOISTURE, moistureOf, moveBench, readBench, reconcile, runCycle, unread as notRead } from "../state/bench";
import type { BenchRecord, CycleEnd } from "../state/bench";
import { STOP_GRACE_MS } from "../state/plotFacts";
import { Says } from "./JourneyReading";
import { answerOf, Watering } from "./Watering";
import type { Shown } from "./Watering";
import { Button, FailurePanel, Icons } from "./ui";

export type ExampleId = "dry" | "moist";
/** `typed` keeps what a reader wrote exactly as written; other values follow the page's digits. */
export type Example = { text: string; typed?: boolean; advice: { value: number; view: IrrigationAdviceView } | null };
export type Examples = Record<ExampleId, Example>;
export const EXAMPLE_IDS: readonly ExampleId[] = ["dry", "moist"];
export const EXAMPLE_START: Record<ExampleId, number> = { dry: 22, moist: 42 };
export const startExamples = (): Examples => ({
  dry: { text: String(EXAMPLE_START.dry), advice: null },
  moist: { text: String(EXAMPLE_START.moist), advice: null }
});

export type VentPicture = { state: string | null; trusted: boolean };
const seenIn = ({ state, trusted }: VentPicture) => (trusted && (state === "open" || state === "closed") ? state : "unknown");
/** When the farm's own time for a running watering is over. After that, an old "running" proves nothing. */
const dueAt = (operation: PumpOperationView | null): number | null => {
  const from = Date.parse(operation?.startedAtUtc ?? "");
  return operation?.status === "simulated_running" && operation.authorizedRunS && from ? from + operation.authorizedRunS * 1000 + STOP_GRACE_MS : null;
};
/** The longest a reading of the plot may take. After that it counts as not answered. */
const READ_MS = 20_000;
/** A watering this page is moving now. How it ended is kept apart, because it outlives the page. */
type Cycle = { phase: "opening" | "closing" } | { phase: "running"; seconds: number; passed: number };

export function SoilSample({ examples, setExamples, current, setCurrent, ready, checking, setup, look = false, round = 0, pumping = false, walking = false, end, setEnd, onChecked,
                             vents, vent, busy, setBusy }: {
  examples: Examples;
  setExamples: (update: (now: Examples) => Examples) => void;
  current: ExampleId;
  setCurrent: (id: ExampleId) => void;
  ready: boolean;
  checking: boolean;
  /** Shown instead of the question until the practice plot exists. */
  setup: ReactNode;
  /** Setup is not complete, but a watering may be open there all the same: read the record and say so. */
  look?: boolean;
  /** Rises when something else on the page changed the plot, so that its record is read again. */
  round?: number;
  /** A guided practice has the pump running now, by the farm's own answer. */
  pumping?: boolean | "unknown";
  /** A guided practice is moving a watering now, from its opening to its last step. */
  walking?: boolean;
  /** How the last watering stands: the farm's record of it, or that the farm did not answer. */
  end: Shown | null;
  setEnd: Dispatch<SetStateAction<Shown | null>>;
  /** A person had the plot read again, and the farm answered. */
  /** A person's check, with what it read. */
  onChecked?: (record: BenchRecord) => void;
  vents: { a: VentPicture; b: VentPicture };
  vent: (picture: VentPicture) => string;
  busy: boolean;
  setBusy: (busy: boolean) => void;
}) {
  const { t, locale, formatNumber, formatDateTime } = useI18n();
  const [asking, setAsking] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [cycle, setCycle] = useState<Cycle | null>(null);
  /** The farm's record of this plot, or null while it has not been read. */
  const [record, setRecord] = useState<BenchRecord | null>(null);
  /** Before setup is complete the farm may refuse this record. Then the page says so. */
  const [unread, setUnread] = useState(false);
  /** A reply was lost and the farm is being read back: the pump is neither on nor off here. */
  const [lost, setLost] = useState(false);
  const [focused, setFocused] = useState(false);
  const input = useRef<HTMLInputElement | null>(null);
  const answer = useRef<HTMLHeadingElement | null>(null);
  /** Every change of input makes the question on its way an old question. */
  const question = useRef(0);
  const settled = useRef(ready);
  settled.current = ready;
  const alive = useRef(true);
  /** Counts the readings of the plot. Only the newest one may say anything, and there is one at a time. */
  const turn = useRef(0);
  const under = useRef<AbortController | null>(null);
  useEffect(() => { alive.current = true; return () => { alive.current = false; under.current?.abort(); }; }, []);
  const [reading, setReading] = useState(false);
  /** The last time a person had the plot read, and whether the farm answered. */
  const [tried, setTried] = useState<{ at: number; read: boolean } | null>(null);
  /** This page is moving a watering itself: what is read meanwhile is already old. */
  const moving = useRef(false);
  // By reference: `check` must stay the same function, or every render would read the plot again.
  const now = useRef({ end, walking, onChecked });
  now.current = { end, walking, onChecked };
  useEffect(() => { if (walking) setTried(null); }, [walking]);

  const example = examples[current];
  const value = moistureOf(example.text);
  const amount = (percent: number) => {
    const text = `${formatNumber(percent, { maximumFractionDigits: 2 })}%`;
    return locale === "ar" ? `\u2066${text}\u2069` : text;
  };
  const changed = readNumber(example.text) !== EXAMPLE_START[current];
  const running = cycle?.phase === "running";
  const locked = busy || cycle !== null;
  const started = running ? cycle.seconds : null;
  const open = end?.kind === "open" ? end.operation : null;
  // Said only from the farm's record: a request that failed does not say the pump is off.
  const due = dueAt(open);
  const overdue = due !== null && Date.now() >= due;
  const pumpState = lost || pumping === "unknown" ? "unknown" : running || pumping || (open?.status === "simulated_running" && !overdue) ? "on"
    : end?.kind === "unknown" || record === null || overdue ? "unknown" : "off";
  // Nobody reads the plot by itself here, so the page has to notice that the time is up.
  const [, wake] = useState(0);
  useEffect(() => {
    if (due === null || overdue) return undefined;
    const timer = window.setTimeout(() => wake((value) => value + 1), due - Date.now());
    return () => window.clearTimeout(timer);
  }, [due, overdue]);

  useEffect(() => {
    if (started === null) return undefined;
    const from = Date.now();
    const timer = window.setInterval(() => setCycle((now) => now?.phase === "running"
      ? { ...now, passed: Math.min(now.seconds, Math.floor((Date.now() - from) / 1000)) } : now), 1000);
    return () => window.clearInterval(timer);
  }, [started]);

  /** One reading of the plot, or null when the page was left or a newer reading took its place. */
  const read = useCallback(async (): Promise<Result<BenchRecord> | null> => {
    under.current?.abort();
    const mine = ++turn.current, gone = new AbortController();
    under.current = gone;
    setReading(true);
    const timer = window.setTimeout(() => gone.abort(), READ_MS);
    const result = await readBench(BENCH, gone.signal);
    window.clearTimeout(timer);
    if (!alive.current || mine !== turn.current) return null;
    setReading(false);
    return result;
  }, []);

  /**
   * Read the record of this plot. A watering left open by a reload or a lost reply shows up here.
   * It only reads. An answer from before the watering changed is dropped: what changed it knows more.
   */
  const check = useCallback(async (asked = false) => {
    if (moving.current || now.current.walking) return;
    const before = now.current.end;
    const result = await read();
    if (!result || moving.current || now.current.walking || now.current.end !== before) return;
    if (asked) { setTried({ at: Date.now(), read: result.state === "ok" }); if (result.state === "ok") now.current.onChecked?.(result.data); }
    setUnread(result.state !== "ok");
    if (result.state !== "ok") {
      setRecord(null);
      // Nothing was asked for here yet, so a plot that cannot be read is not a lost watering.
      if (!settled.current) { setEnd((now) => notRead(now, result)); return; }
      // An ended session says nothing about a watering, unless one was already on this page.
      setEnd((now) => (now === null && result.state !== "unauthenticated" ? { kind: "unknown", failure: result } : notRead(now, result)));
      if (result.state === "unauthenticated") setFailure(result);
      return;
    }
    setRecord(result.data);
    setEnd((now) => reconcile(now, result.data));
  }, [read, setEnd]);
  useEffect(() => { if (ready || look) void check(); }, [check, ready, look, round]);

  const forget = () => {
    question.current += 1; setAsking(false); setFailure(null);
    // A new number is a new question; it does not close a watering the farm still holds.
    setEnd((now) => (now?.kind === "ended" || now?.kind === "refused" ? null : now));
  };
  const type = (text: string, typed = false) => {
    forget();
    setExamples((now) => ({ ...now, [current]: { text, typed, advice: null } }));
  };
  const choose = (id: ExampleId) => { if (id !== current) { forget(); setCurrent(id); } };

  const ask = async () => {
    if (value === null) { input.current?.focus(); return; }
    forget();
    const mine = question.current;
    setAsking(true);
    const result = await api.irrigationAdvice(irrigationBody(value));
    if (!alive.current || mine !== question.current) return;
    setAsking(false);
    if (result.state !== "ok") { setFailure(result); return; }
    setExamples((now) => ({ ...now, [current]: { ...now[current], advice: { value, view: result.data } } }));
    window.setTimeout(() => {
      answer.current?.focus({ preventScroll: true });
      answer.current?.closest("section")?.scrollIntoView?.({ block: "nearest" });
    }, 0);
  };

  const finish = async (result: CycleEnd) => {
    if (!alive.current || result.kind === "left") return;
    moving.current = false;
    setCycle(null);
    setLost(false);
    setBusy(false);
    setEnd(result);
    const plot = await read();
    if (plot?.state === "ok") setRecord(plot.data);
  };
  const water = async () => {
    if (!example.advice) return;
    moving.current = true; setTried(null);
    setBusy(true);
    setEnd(null);
    setCycle({ phase: "opening" });
    await finish(await runCycle(example.advice.value, {
      here: () => alive.current,
      running: (seconds) => { if (alive.current) setCycle({ phase: "running", seconds: Math.round(seconds), passed: 0 }); },
      stopped: () => { if (alive.current) setCycle({ phase: "closing" }); },
      lost: () => { if (alive.current) { setLost(true); setCycle({ phase: "closing" }); } }
    }));
  };
  /** One step a person asked for on a watering that was left open. */
  const move = async (eventType: "stop" | "confirm" | "cancel") => {
    if (!open) return;
    moving.current = true; setTried(null);
    setBusy(true);
    await finish(await moveBench(open, eventType, undefined, () => { if (alive.current) setLost(true); }));
  };

  const pump = t(`sim.pump.${pumpState}` as const);
  const windows = t("sim.vents", { a: vent(vents.a), b: vent(vents.b) });
  const shown = value === null ? null : amount(value);
  const other: ExampleId = current === "dry" ? "moist" : "dry";
  const advice = example.advice;
  // The practice-only limits are said once, under the comparison.
  const may = advice?.view.rule4.decision === "irrigate_recommended" && record !== null && cycle === null && !open && end?.kind !== "unknown";
  const reasons = advice?.view.rule4.reasons.filter((reason) => !reason.startsWith("Software-only simulation")) ?? [];

  return (
    <>
      <section className="sample" aria-label={t("sim.title")}>
        <div className="sample-form">
          <h1>{t("sim.title")}</h1>
          <p className="lede">{t("sim.lede")}</p>
          <div className="types" role="group" aria-label={t("sim.examples")}>
            {EXAMPLE_IDS.map((id) => {
              const own = moistureOf(examples[id].text);
              return (
                <button key={id} type="button" aria-pressed={current === id} disabled={locked}
                        onClick={() => choose(id)}>
                  <span>{t(id === "dry" ? "sim.dry" : "sim.moist")}</span>
                  <b>{own === null ? "—" : amount(own)}</b>
                </button>
              );
            })}
          </div>
          <div className="ask">
            <label htmlFor="sim-moisture">{t("sim.moisture")}</label>
            <div className="dial">
              <input className="range" type="range" min={MOISTURE.min} max={MOISTURE.max} step={1}
                     value={value ?? EXAMPLE_START[current]} disabled={locked}
                     data-empty={value === null ? "true" : undefined}
                     aria-label={t("sim.slider")} aria-valuetext={shown ?? t("sim.bed.none")}
                     onChange={(event) => type(event.target.value)} />
              <span className="with-unit">
                <input id="sim-moisture" ref={input} className="input" inputMode="decimal" autoComplete="off"
                       value={example.typed || value === null ? example.text : formatNumber(value)} disabled={locked} aria-invalid={value === null}
                       aria-describedby="sim-moisture-note"
                       onFocus={() => setFocused(true)} onBlur={() => setFocused(false)}
                       onKeyDown={(event) => { if (event.key === "Enter" && ready) void ask(); }}
                       onChange={(event) => type(event.target.value, true)} />
                <span className="unit" aria-hidden="true"><span dir="ltr">%VWC</span></span>
              </span>
            </div>
            {value === null
              ? <p id="sim-moisture-note" className="field-error" role="alert">
                  {t("sim.bad", { min: formatNumber(MOISTURE.min), max: formatNumber(MOISTURE.max) })}</p>
              : <p id="sim-moisture-note" className="hint">
                  {changed ? t("sim.own", { value: amount(EXAMPLE_START[current]) }) : t("sim.moisture.hint")}</p>}
            {changed ? <button type="button" className="link" disabled={locked}
                               onClick={() => type(String(EXAMPLE_START[current]))}>{t("sim.reset")}</button> : null}
          </div>
          {checking ? <p className="next-wait" role="status"><span className="spinner" aria-hidden="true" />{t("sim.checking")}</p>
            : ready ? (
              <Button variant="primary" size="lg" disabled={asking || locked} onClick={() => void ask()}>
                {t(asking ? "sim.asking" : "sim.ask")}
              </Button>
            ) : setup}
          {look && !ready ? (
            <p className="small" role="status" data-open-check={open ? "open" : unread ? "unread" : record ? "none" : "reading"}>
              {open ? t("sim.setup.openFirst") : unread ? t("sim.setup.openUnread") : record ? t("sim.setup.openNone") : t("sim.setup.openReading")}</p>
          ) : null}
          {failure ? <FailurePanel failure={failure} onRetry={() => void ask()} /> : null}
        </div>

        <figure className="sample-scene">
          <div className="sample-stage">
          <SceneStage view="bench" moisture={value} water={pumpState === "on"} selected={focused}
                      vents={{ a: seenIn(vents.a), b: seenIn(vents.b) }}
                      onPickBed={() => input.current?.focus()}
                      label={t("sim.scene", { value: shown ?? "—", pump, vents: windows })} />
          <button type="button" className="sample-bed" disabled={locked} onClick={() => input.current?.focus()}>
            <Icons.soil size={18} />{shown === null ? t("sim.bed.none") : t("sim.bed", { value: shown })}
          </button>
          </div>
          <figcaption>
            <span data-on={pumpState === "on" ? "true" : undefined}><Icons.droplet size={16} />{pump}</span>
            <span><Icons.wind size={16} />{windows}</span>
          </figcaption>
        </figure>
      </section>

      {end ? <Watering end={end} record={record} busy={busy} late={overdue ? t("today.water.overdue") : null} onMove={(step) => void move(step)} onCheck={() => void check(true)}
                       look={{ may: !walking && !moving.current, reading, held: busy && !walking && !moving.current ? t("sim.open.held") : null,
                               note: tried ? t(tried.read ? "sim.check.at" : "sim.check.unread", { time: formatDateTime(new Date(tried.at).toISOString()) }) : null }} /> : null}

      {advice ? (
        <section className="verdict" data-tone={answerOf(advice.view).tone}>
          <span className="verdict-icon" aria-hidden="true">
            {answerOf(advice.view).tone === "good" ? <Icons.check size={32} /> : <Icons.droplet size={32} />}
          </span>
          <div className="guide-head">
            <p className="step">{t("sim.for", { value: amount(advice.value) })}</p>
            <h2 ref={answer} tabIndex={-1}>{t(answerOf(advice.view).key)}</h2>
            {reasons.map((reason) => <p key={reason}><Says text={reason} /></p>)}
            {advice.view.rule4.recommendation.doseMl !== null ? (
              <p><b>{t("sim.dose", { ml: formatNumber(advice.view.rule4.recommendation.doseMl) })}</b>
                {typeof advice.view.rule4.estimatedRunS === "number"
                  ? <> {t("sim.dose.time", { seconds: formatNumber(Math.round(advice.view.rule4.estimatedRunS)) })}</> : null}</p>
            ) : null}
            {advice.view.rule4.decision === "waiting" && typeof advice.view.rule4.waitRemainingS === "number"
              ? <p>{t("sim.wait", { minutes: formatNumber(Math.ceil(advice.view.rule4.waitRemainingS / 60)) })}</p> : null}
            {may && end === null ? <p className="small">{t("sim.notGiven")}</p> : null}
            <div className="next-actions">
              {may && end === null ? (
                <Button variant="primary" disabled={locked} onClick={() => void water()}><Icons.play size={18} />{t("sim.run")}</Button>
              ) : null}
              <Button disabled={locked} onClick={() => choose(other)}>{t(other === "dry" ? "sim.try.dry" : "sim.try.moist")}</Button>
            </div>
            {may && end === null ? <p className="small">{t("sim.run.body")}</p> : null}
            <div aria-live="polite">
              {cycle ? (
                <div className="score">
                  <span aria-hidden={running ? "true" : undefined}>
                    {cycle.phase === "running" ? t("sim.cycle.running", { passed: formatNumber(cycle.passed), seconds: formatNumber(cycle.seconds) })
                      : t(lost ? "alerts.looking" : cycle.phase === "opening" ? "sim.cycle.opening" : "sim.cycle.closing")}
                  </span>
                  {cycle.phase === "running" ? (
                    <><span className="sr-only">{pump}</span>
                      <span className="score-bar"><i style={{ inlineSize: `${(cycle.passed / cycle.seconds) * 100}%` }} /></span></>
                  ) : null}
                </div>
              ) : null}
            </div>
          </div>
        </section>
      ) : null}

      {EXAMPLE_IDS.some((id) => examples[id].advice) ? (
        <section className="block">
          <h2>{t("sim.compare")}</h2>
          <div className="compare">
            {EXAMPLE_IDS.map((id) => {
              const known = examples[id].advice;
              const own = moistureOf(examples[id].text);
              const width = known?.value ?? own ?? 0;
              return (
                <div key={id} data-tone={known ? answerOf(known.view).tone : undefined}>
                  <h3>{t(id === "dry" ? "sim.dry" : "sim.moist")}</h3>
                  <p className="compare-value">{own === null && !known ? "—" : amount(width)}</p>
                  <span className="score-bar" aria-hidden="true"><i style={{ inlineSize: `${width}%` }} /></span>
                  <p className="compare-answer">{known ? t(answerOf(known.view).key) : t("sim.compare.none")}</p>
                </div>
              );
            })}
          </div>
          <p className="notice notice--warn"><Icons.alert size={18} />{t("sim.provisional")}</p>
        </section>
      ) : null}
      <p className="small">{t("sim.picture")}</p>
    </>
  );
}
