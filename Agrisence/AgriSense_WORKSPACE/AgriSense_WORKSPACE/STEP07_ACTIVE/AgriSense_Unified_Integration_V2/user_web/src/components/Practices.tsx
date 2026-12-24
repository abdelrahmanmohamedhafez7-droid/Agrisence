/**
 * The guided practices: choose one, read what it will do, agree, run it, and read the answers and
 * the records it left (UX-R6). This part only shows and asks. The page runs the steps.
 */
import { useRef } from "react";
import type { Failure } from "../api/client";
import type { VentilationStatusView } from "../api/contract";
import { useI18n } from "../i18n/I18nProvider";
import type { MessageKey } from "../i18n/catalogue";
import { statusLabel } from "../i18n/status";
import { STATUS_LABEL } from "./JourneyReading";
import { AIR, inside, NumberInput, PERCENT } from "../pages/Controls";
import { PRACTICES, practiceOf, recordsOf } from "../state/practices";
import type { Practice, PracticeId } from "../state/practices";
import type { BenchRecord } from "../state/bench";
import type { WindowFact } from "../state/plotFacts";
import type { useFarmZone } from "../state/farmZone";
import { Button, Icons, Pill, Steps } from "./ui";

export type Step = {
  id: string; label: string; status: string | null; detail: string | null;
  /** `refused` is the farm's own no. `unknown` is a farm that did not answer. */
  state: "ok" | "refused" | "unavailable" | "unknown" | "skipped" | "running";
};
export type Phase = "choose" | "checks" | "records" | "done" | "stopped";
/** What the farm holds for the practice plot, read again after every run and on every visit. */
export type Held = { at: number; water: BenchRecord | Failure; a: WindowFact; b: WindowFact };
export type Custom = { moisture: string; tank: string; airT: string; airRh: string; outsideT: string; outsideRh: string };
export const CUSTOM_START: Custom = { moisture: "22", tank: "80", airT: "33.5", airRh: "70", outsideT: "25", outsideRh: "55" };

/** The practice with a reader's own numbers in it, or null while one of them cannot be sent. */
export function practiceWith(id: PracticeId, custom: Custom): Practice | null {
  const base = practiceOf(id);
  if (id !== "custom") return base;
  const [moisture, tank] = [inside(custom.moisture, PERCENT), inside(custom.tank, PERCENT)];
  const [t, rh, outT, outRh] = [inside(custom.airT, AIR.airT), inside(custom.airRh, AIR.airRh), inside(custom.outsideT, AIR.outsideT), inside(custom.outsideRh, AIR.outsideRh)];
  if (moisture === null || tank === null || t === null || rh === null || outT === null || outRh === null) return null;
  return { ...base, moisture, tank, air: { a: [t, rh], b: [t, rh], out: [outT, outRh] } };
}

const TONE = { ok: "ok", refused: "warn", unavailable: "warn", unknown: "warn", skipped: "muted", running: "muted" } as const;
const FAILED: Partial<Record<Step["state"], MessageKey>> = { running: "lab.state.running", refused: "lab.state.refused", skipped: "lab.state.skipped",
  unavailable: "lab.state.unavailable", unknown: "lab.state.unknown" };

export function Practices({ chosen, choose, custom, setCustom, agreed, setAgreed, photo, setPhoto, ready, busy, phase, steps, held, when, onRun, onReset, onRead }: {
  chosen: PracticeId; choose: (id: PracticeId) => void; custom: Custom; setCustom: (next: Custom) => void;
  agreed: boolean; setAgreed: (yes: boolean) => void; photo: File | null; setPhoto: (file: File | null) => void;
  ready: boolean; busy: boolean; phase: Phase; steps: Step[]; held: Held | null;
  /** Writes a moment in the practice farm's time. */
  when: ReturnType<typeof useFarmZone>;
  onRun: (practice: Practice) => void; onReset: () => void; onRead: () => void;
}) {
  const { t, locale, formatNumber } = useI18n();
  const file = useRef<HTMLInputElement | null>(null);
  const practice = practiceWith(chosen, custom);
  const base = practiceOf(chosen);
  const records = recordsOf(base);
  const running = phase === "checks" || phase === "records";
  const over = phase === "done" || phase === "stopped";
  const number = (value: number, unit = "") => `\u2066${formatNumber(value)}${unit}\u2069`;
  const air = (pair: readonly [number, number]) => t("try.air", { t: number(pair[0], " °C"), rh: number(pair[1], "%") });
  const facts = practice ? [
    ...(practice.steps.includes("water") || (practice.steps.includes("soil") && practice.soil !== "missing") ? [t("try.fact.soil", { value: number(practice.moisture, "%") })] : []),
    ...(practice.steps.includes("water") ? [t("try.fact.tank", { value: number(practice.tank, "%") })] : []),
    ...(practice.steps.includes("windows") ? [t("try.fact.air", { a: air(practice.air.a), b: air(practice.air.b), out: air(practice.air.out) })] : [])
  ] : [];
  const wait = !ready ? "try.wait.setup" : !practice ? "try.wait.numbers" : base.needsPhoto && !photo ? "try.wait.photo" : records.length && !agreed ? "try.wait.agree" : null;
  const pill = (step: Step): string => {
    const own = FAILED[step.state];
    if (own) return t(own);
    if (step.status && STATUS_LABEL[step.status]) return t(STATUS_LABEL[step.status]!);
    const word = statusLabel(t, step.status);
    return word === "—" ? t("lab.state.ok") : word;
  };
  const place = (fact: WindowFact) => fact.seen !== "unknown" ? statusLabel(t, fact.seen) : fact.why === "none" ? t("sim.vent.none") : fact.why === "moving" ? t("today.vents.moving") : t("today.vents.unknown");
  const ml = (value: number | null | undefined) => (typeof value === "number" ? t("sim.fact.ml", { value: formatNumber(value) }) : "—");
  const last = held && !("state" in held.water) ? held.water.last : null;

  return (
    <section className="block practices" aria-label={t("try.title")}>
      <div className="guide-head"><h2>{t("try.title")}</h2><p>{t("try.lede")}</p></div>
      <div className="types practice-list" role="group" aria-label={t("try.choose")}>
        {PRACTICES.map(({ id }) => (
          <button key={id} type="button" aria-pressed={chosen === id} disabled={busy} data-practice={id} onClick={() => choose(id)}>{t(`try.${id}`)}</button>
        ))}
      </div>

      <div className="practice-plan">
        <h3>{t(`try.${chosen}`)}</h3>
        <p>{t(`try.${chosen}.body`)}</p>
        {chosen === "custom" ? (
          <fieldset className="grid two" disabled={busy}>
            <legend className="sr-only">{t("try.custom.numbers")}</legend>
            {([["moisture", "try.custom.moisture", PERCENT], ["tank", "irrigation.tank", PERCENT], ["airT", "ventilation.airT", AIR.airT], ["airRh", "ventilation.airRh", AIR.airRh],
              ["outsideT", "ventilation.outsideT", AIR.outsideT], ["outsideRh", "ventilation.outsideRh", AIR.outsideRh]] as const).map(([key, label, bounds]) => (
              <NumberInput key={key} id={`try-${key}`} label={t(label)} bounds={bounds} value={custom[key]} onChange={(value) => setCustom({ ...custom, [key]: value })} />
            ))}
          </fieldset>
        ) : null}
        <h4>{t("try.will")}</h4>
        <ol className="practice-steps">{base.steps.map((step) => <li key={step}>{t(chosen === "camera" && step === "camera" ? "try.do.cameraOnly" : `try.do.${step}`)}</li>)}</ol>
        {facts.length ? <p className="small">{t("try.made")} {facts.join(" ")}</p> : null}
        {base.steps.includes("camera") && chosen !== "camera" ? (
          <div className="practice-photo">
            {/* The browser's own file button follows the browser's language, not the page's. */}
            <label className="button-like" htmlFor="lab-frame">
              <input id="lab-frame" ref={file} className="sr-only" type="file" accept="image/jpeg,image/png" disabled={busy}
                     onChange={(event) => { setPhoto(event.target.files?.[0] ?? null); }} />
              {t("camera.file.choose")}
            </label>
            {photo ? <span role="status"><bdi>{photo.name}</bdi></span> : <span className="hint">{t(base.needsPhoto ? "try.photo.need" : "try.photo.may")}</span>}
          </div>
        ) : null}
        {records.length ? (
          <label className="practice-agree">
            <input type="checkbox" checked={agreed} disabled={busy || !ready} data-action="practice-agree" onChange={(event) => setAgreed(event.target.checked)} />
            <span>{t("try.agree", { list: records.map((step) => t(`try.record.${step as "water" | "windows" | "alerts"}`)).join(locale === "ar" ? "، " : ", ") })}</span>
          </label>
        ) : <p className="small">{t("try.noRecords")}</p>}
        <div className="next-actions">
          <Button variant="primary" size="lg" disabled={busy || wait !== null} data-action="practice-run" aria-describedby="practice-wait"
                  onClick={() => { if (practice) onRun(practice); }}><Icons.play size={18} />{t(running ? "try.running" : over ? "try.again" : "try.run")}</Button>
          {over ? <Button size="lg" disabled={busy} data-action="practice-reset" onClick={() => { if (file.current) file.current.value = ""; onReset(); }}>{t("try.reset")}</Button> : null}
        </div>
        <p id="practice-wait" className="small">{running ? t("try.stay") : wait ? t(wait) : t("try.once")}</p>
      </div>

      <Steps label={t("try.course")} names={(["prepare", "agree", "checks", "answers", "records"] as const).map((name) => t(`try.course.${name}`))}
             at={!ready ? -1 : phase === "checks" ? 1 : phase === "records" ? 3 : phase === "done" ? 4 : phase === "stopped" ? 1 : 0} />

      {steps.length ? (
        <div className="practice-answers" aria-live="polite">
          <h3>{t("try.answers")}</h3>
          <ul className="list">
            {steps.map((step) => (
              <li key={step.id} className="row-item" data-step={step.id} data-state={step.state}>
                <span className="row-main"><span className="row-title">{step.label}</span>{step.detail ? <span className="row-meta">{step.detail}</span> : null}</span>
                <Pill tone={step.state === "ok" && /^(awaiting|waiting|blocked|hold|insufficient)/.test(step.status ?? "") ? "warn" : TONE[step.state]}>{pill(step)}</Pill>
              </li>
            ))}
          </ul>
          {over ? <p role="status">{t(phase === "done" ? steps.every((step) => step.state === "ok") ? "try.end" : "try.end.some" : "try.end.stopped")}</p> : null}
          <p className="hint">{t("lab.log.noActuation")}</p>
        </div>
      ) : null}

      {held ? (
        <div className="practice-held">
          <div className="card-head"><h3>{t("try.held")}</h3><Button size="sm" disabled={busy} data-action="practice-read" onClick={onRead}>{t("try.held.read")}</Button></div>
          <dl className="facts">
            <div><dt>{t("try.held.water")}</dt><dd>{"state" in held.water ? t("today.unread") : last
              ? t("try.held.watering", { state: statusLabel(t, last.status), asked: ml(last.requestedMl), allowed: ml(last.reservedMl), recorded: last.status === "confirmed" ? ml(last.deliveredMl) : "—", uncertain: ml(last.uncertainMl) }) : t("try.held.noWater")}</dd></div>
            <div><dt>{t("today.vents.a")}</dt><dd>{held.a.why === "unread" ? t("today.unread") : place(held.a)}</dd></div>
            <div><dt>{t("today.vents.b")}</dt><dd>{held.b.why === "unread" ? t("today.unread") : place(held.b)}</dd></div>
          </dl>
          <p className="hint">{t("try.held.at", { time: when(held.at, { timeStyle: "medium" }) })}</p>
        </div>
      ) : null}
    </section>
  );
}
