/**
 * The watering example: two soils a reader can change, and one question to the farm.
 *
 * Four things are kept apart on purpose: the picture (an illustration), the number typed (an
 * input), the farm's advice (an answer to that number), and the simulated watering (a record the
 * farm keeps). Choosing an example or moving the slider changes only the first two.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import type { IrrigationAdviceView } from "../api/contract";
import { useI18n } from "../i18n/I18nProvider";
import type { MessageKey } from "../i18n/catalogue";
import { readNumber } from "../i18n/number";
import { SceneStage } from "../scene/SceneStage";
import { irrigationBody, isOpen, MOISTURE, moistureOf, moveBench, readBench, runCycle } from "../state/bench";
import type { BenchRecord, CycleEnd } from "../state/bench";
import { Says } from "./JourneyReading";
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
/** A watering this page is moving now. How it ended is kept apart, because it outlives the page. */
type Cycle = { phase: "opening" | "closing" } | { phase: "running"; seconds: number; passed: number };
type Shown = Exclude<CycleEnd, { kind: "left" }>;

const ANSWER: Record<string, { key: MessageKey; tone: "good" | "act" | "stop" }> = {
  irrigate_recommended: { key: "sim.answer.water", tone: "act" },
  target_reached: { key: "sim.answer.enough", tone: "good" },
  stop_target_reached: { key: "sim.answer.enough", tone: "good" },
  no_action: { key: "sim.answer.wait", tone: "good" },
  flow_fault: { key: "sim.answer.noRise", tone: "act" },
  limit_reached: { key: "sim.answer.hold", tone: "stop" },
  withhold: { key: "sim.answer.hold", tone: "stop" }
};
const answerOf = (view: IrrigationAdviceView) => {
  const decision = view.rule4.decision ?? "";
  const newer = view.rule4.reasons.some((reason) => /must be newer than the previous/.test(reason));
  if (decision === "waiting" || newer) return { key: "sim.answer.pause" as const, tone: "act" as const };
  if (decision.startsWith("blocked")) return ANSWER.withhold!;
  return ANSWER[decision] ?? { key: "sim.answer.other" as const, tone: "act" as const };
};

export function SoilSample({ examples, setExamples, current, setCurrent, ready, checking, setup, vents,
                             vent, busy, setBusy }: {
  examples: Examples;
  setExamples: (update: (now: Examples) => Examples) => void;
  current: ExampleId;
  setCurrent: (id: ExampleId) => void;
  ready: boolean;
  checking: boolean;
  /** Shown instead of the question until the practice plot exists. */
  setup: ReactNode;
  vents: { a: VentPicture; b: VentPicture };
  vent: (picture: VentPicture) => string;
  busy: boolean;
  setBusy: (busy: boolean) => void;
}) {
  const { t, locale, formatNumber } = useI18n();
  const [asking, setAsking] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [cycle, setCycle] = useState<Cycle | null>(null);
  const [end, setEnd] = useState<Shown | null>(null);
  /** The farm's record of this plot, or null while it has not been read. */
  const [record, setRecord] = useState<BenchRecord | null>(null);
  const [focused, setFocused] = useState(false);
  const input = useRef<HTMLInputElement | null>(null);
  const answer = useRef<HTMLHeadingElement | null>(null);
  /** Every change of input makes the question on its way an old question. */
  const question = useRef(0);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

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
  const pumpState = running || open?.status === "simulated_running" ? "on"
    : end?.kind === "unknown" || (ready && record === null) ? "unknown" : "off";

  useEffect(() => {
    if (started === null) return undefined;
    const from = Date.now();
    const timer = window.setInterval(() => setCycle((now) => now?.phase === "running"
      ? { ...now, passed: Math.min(now.seconds, Math.floor((Date.now() - from) / 1000)) } : now), 1000);
    return () => window.clearInterval(timer);
  }, [started]);

  /** Read the record of this plot. A watering left open by a reload or a lost reply shows up here. */
  const check = useCallback(async () => {
    const result = await readBench();
    if (!alive.current) return;
    if (result.state !== "ok") { setRecord(null); setEnd({ kind: "unknown", failure: result }); return; }
    setRecord(result.data);
    const last = result.data.last;
    setEnd((now) => last && isOpen(last) ? { kind: "open", operation: last, failure: null }
      : last && now && now.kind !== "refused" ? { kind: "ended", operation: last, failure: null } : null);
  }, []);
  useEffect(() => { if (ready) void check(); }, [check, ready]);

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
    setCycle(null);
    setBusy(false);
    setEnd(result);
    const now = await readBench();
    if (alive.current && now.state === "ok") setRecord(now.data);
  };
  const water = async () => {
    if (!example.advice) return;
    setBusy(true);
    setEnd(null);
    setCycle({ phase: "opening" });
    await finish(await runCycle(example.advice.value, {
      here: () => alive.current,
      running: (seconds) => { if (alive.current) setCycle({ phase: "running", seconds: Math.round(seconds), passed: 0 }); },
      stopped: () => { if (alive.current) setCycle({ phase: "closing" }); }
    }));
  };
  /** One step a person asked for on a watering that was left open. */
  const move = async (eventType: "stop" | "confirm" | "cancel") => {
    if (!open) return;
    setBusy(true);
    await finish(await moveBench(open, eventType));
  };

  const pump = t(`sim.pump.${pumpState}` as const);
  const windows = t("sim.vents", { a: vent(vents.a), b: vent(vents.b) });
  const shown = value === null ? null : amount(value);
  const other: ExampleId = current === "dry" ? "moist" : "dry";
  const advice = example.advice;
  // The practice-only limits are said once, under the comparison.
  const may = advice?.view.rule4.decision === "irrigate_recommended" && cycle === null && !open && end?.kind !== "unknown";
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
          {failure ? <FailurePanel failure={failure} onRetry={() => void ask()} /> : null}
        </div>

        <figure className="sample-scene">
          <div className="sample-stage">
          <SceneStage view="bench" moisture={value} water={pumpState === "on"} selected={focused}
                      vents={{ a: vents.a.trusted && vents.a.state === "open", b: vents.b.trusted && vents.b.state === "open" }}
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

      {end ? <Watering end={end} record={record} busy={busy} onMove={(step) => void move(step)} onCheck={() => void check()} /> : null}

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
                      : t(cycle.phase === "opening" ? "sim.cycle.opening" : "sim.cycle.closing")}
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

/** One watering as the farm recorded it, with the steps a person may still take on it. */
function Watering({ end, record, busy, onMove, onCheck }: {
  end: Shown; record: BenchRecord | null; busy: boolean;
  onMove: (step: "stop" | "confirm" | "cancel") => void; onCheck: () => void;
}) {
  const { t, formatNumber } = useI18n();
  const heading = useRef<HTMLHeadingElement | null>(null);
  useEffect(() => { heading.current?.closest("section")?.scrollIntoView?.({ block: "nearest" }); }, [end.kind]);
  const recheck = <Button disabled={busy} onClick={onCheck}>{t("sim.open.check")}</Button>;
  if (end.kind === "refused") {
    return (
      <section className="verdict" data-tone="stop" role="status">
        <span className="verdict-icon" aria-hidden="true"><Icons.alert size={32} /></span>
        <div className="guide-head"><h2 ref={heading}>{t("sim.cycle.stopped")}</h2><p>{t("sim.cycle.stopped.body")}</p></div>
      </section>
    );
  }
  if (end.kind === "unknown") {
    return (
      <section className="verdict" data-tone="stop" role="status">
        <span className="verdict-icon" aria-hidden="true"><Icons.alert size={32} /></span>
        <div className="guide-head">
          <h2 ref={heading}>{t("sim.cycle.unknown")}</h2>
          <p>{t("sim.cycle.unknown.body")}</p>
          {end.failure?.state === "unauthenticated" ? <FailurePanel failure={end.failure} />
            : <div className="next-actions">{recheck}</div>}
        </div>
      </section>
    );
  }

  const { operation } = end;
  const { status } = operation;
  const ml = (value: number | null) => (value === null ? "—" : t("sim.fact.ml", { value: formatNumber(value) }));
  const open = end.kind === "open";
  const sure = status === "confirmed" || status === "delivery_confirmed";
  const mine = operation.mine === true;
  const facts: [MessageKey, string][] = [
    ["sim.fact.asked", ml(operation.requestedMl ?? null)], ["sim.fact.reserved", ml(operation.reservedMl)],
    ["sim.fact.run", operation.authorizedRunS === null ? "—" : t("sim.fact.seconds", { value: formatNumber(operation.authorizedRunS) })],
    // Before the end nothing was recorded, and the farm's zero there is not a measured zero.
    ["sim.fact.recorded", sure ? ml(operation.deliveredMl) : "—"],
    ["sim.fact.uncertain", open ? "—" : ml(operation.uncertainMl)]
  ];
  const title: MessageKey = open ? "sim.open.title" : sure ? "sim.cycle.done" : status === "cancelled" ? "sim.cycle.cancelled" : "sim.cycle.failed";
  return (
    <section className="verdict" data-tone={sure ? "good" : "act"} role="status">
      <span className="verdict-icon" aria-hidden="true">{sure ? <Icons.check size={32} /> : <Icons.droplet size={32} />}</span>
      <div className="guide-head">
        <h2 ref={heading}>{t(title)}</h2>
        <p>{open ? t(status === "simulated_running" ? "sim.open.running" : status === "awaiting_confirmation" ? "sim.open.awaiting" : "sim.open.created")
          : sure ? t("sim.cycle.done.body", { ml: formatNumber(operation.deliveredMl ?? 0) })
            : t("sim.cycle.unsure", { ml: formatNumber(operation.uncertainMl ?? 0) })}</p>
        <dl className="facts">{facts.map(([key, value]) => <div key={key}><dt>{t(key)}</dt><dd>{value}</dd></div>)}</dl>
        {open && !mine ? <p>{t("sim.open.other")}</p> : null}
        <div className="next-actions">
          {open && mine && status === "simulated_running" ? <Button variant="primary" disabled={busy} onClick={() => onMove("stop")}>{t("sim.open.stop")}</Button> : null}
          {open && mine && status === "awaiting_confirmation" ? <Button variant="primary" disabled={busy} onClick={() => onMove("confirm")}>{t("sim.open.confirm")}</Button> : null}
          {open && mine && status !== "simulated_running" ? <Button disabled={busy} onClick={() => onMove("cancel")}>{t("sim.open.cancel")}</Button> : null}
          {open ? recheck : null}
        </div>
        {open && mine && status !== "simulated_running" ? <p className="small">{t("sim.open.cancel.body")}</p> : null}
        {!open && record?.totals ? <p className="small">{t("sim.fact.today", {
          delivered: record.totals.deliveredTodayMl === null ? "—" : formatNumber(record.totals.deliveredTodayMl),
          uncertain: record.totals.uncertainTodayMl === null ? "—" : formatNumber(record.totals.uncertainTodayMl) })}{" "}
          <a href="/irrigation">{t("nav.irrigation")}</a></p> : null}
      </div>
    </section>
  );
}
