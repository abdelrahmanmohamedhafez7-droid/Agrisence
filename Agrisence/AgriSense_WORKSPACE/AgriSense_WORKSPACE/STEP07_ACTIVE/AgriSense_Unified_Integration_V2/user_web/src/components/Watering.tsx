/**
 * The farm's watering advice as one short answer, and one practice watering as the farm holds it.
 * The simulation page and the irrigation page read both the same way.
 */
import { useEffect, useRef } from "react";
import type { ReactNode } from "react";
import type { IrrigationAdviceView, PumpOperationView } from "../api/contract";
import { useI18n } from "../i18n/I18nProvider";
import type { MessageKey } from "../i18n/catalogue";
import type { BenchRecord, CycleEnd } from "../state/bench";
import { dropOpening } from "../state/opening";
import { Button, FailurePanel, Icons, Steps } from "./ui";

export type Shown = Exclude<CycleEnd, { kind: "left" }>;

const ANSWER: Record<string, { key: MessageKey; tone: "good" | "act" | "stop" }> = {
  irrigate_recommended: { key: "sim.answer.water", tone: "act" },
  target_reached: { key: "sim.answer.enough", tone: "good" },
  stop_target_reached: { key: "sim.answer.enough", tone: "good" },
  no_action: { key: "sim.answer.wait", tone: "good" },
  flow_fault: { key: "sim.answer.noRise", tone: "act" },
  limit_reached: { key: "sim.answer.hold", tone: "stop" },
  withhold: { key: "sim.answer.hold", tone: "stop" }
};
/** The farm's own states, in order. A failed or cancelled watering is on none of them. */
const COURSE = ["command_created", "command_acknowledged", "simulated_running", "awaiting_confirmation", "confirmed"] as const;
/** Where the recorded amount came from, as the farm's confirmation says it. */
const BASIS = ["typed", "practice_estimate", "unverified"] as const;
export const answerOf = (view: { rule4: Pick<IrrigationAdviceView["rule4"], "decision" | "reasons"> }) => {
  const decision = view.rule4.decision ?? "";
  const newer = view.rule4.reasons.some((reason) => /must be newer than the previous/.test(reason));
  if (decision === "waiting" || newer) return { key: "sim.answer.pause" as const, tone: "act" as const };
  if (decision.startsWith("blocked")) return ANSWER.withhold!;
  return ANSWER[decision] ?? { key: "sim.answer.other" as const, tone: "act" as const };
};

/** One watering as the farm recorded it, with the steps a person may still take on it. */
export function Watering({ end, record, busy, readOnly = false, late = null, look, onMove, onCheck, steps }: {
  end: Shown; record: BenchRecord | null; busy: boolean;
  /** This account may read the watering and not move it. The page says so itself. */
  readOnly?: boolean;
  /** Said instead of "it is running" when the farm's record can no longer stand for that. */
  late?: string | null;
  /**
   * How "Check again" stands, on a page whose steps can be locked while a reading is still allowed.
   * `may` is false only while a step of this very watering is on its way.
   */
  look?: { may: boolean; reading: boolean; note: string | null; /** Why the steps are locked. */ held: string | null };
  onMove: (step: "stop" | "confirm" | "cancel") => void; onCheck: () => void;
  /** A page that walks the watering by hand gives its own controls for the state it is in. */
  steps?: (operation: PumpOperationView) => ReactNode;
}) {
  const { t, formatNumber } = useI18n();
  const heading = useRef<HTMLHeadingElement | null>(null);
  /** The button was pressed, and its answer may take it off the page. The reader then goes to the answer. */
  const pressed = useRef(false);
  const state = end.kind === "open" || end.kind === "ended" ? end.operation.status : end.kind;
  useEffect(() => { heading.current?.closest("section")?.scrollIntoView?.({ block: "nearest" }); }, [end.kind]);
  useEffect(() => {
    if (pressed.current && (document.activeElement === null || document.activeElement === document.body)) heading.current?.focus({ preventScroll: true });
    pressed.current = false;
  }, [state]);
  // The farm's record names the request that opened it, so nobody waits for that request any more.
  const attempt = end.kind === "open" || end.kind === "ended" ? end.operation.attempt : null;
  useEffect(() => { dropOpening(attempt); }, [attempt]);
  // It keeps the focus while it reads: a button that is switched off would lose it.
  const recheck = <Button disabled={look ? !look.may : busy} aria-disabled={look?.reading || undefined}
                          onClick={() => { if (look?.reading) return; pressed.current = true; onCheck(); }}>{t(look?.reading ? "alerts.looking" : "sim.open.check")}</Button>;
  const note = look?.note ? <p className="small">{look.note}</p> : null;
  if (end.kind === "refused") {
    return (
      <section className="verdict" data-tone="stop" role="status">
        <span className="verdict-icon" aria-hidden="true"><Icons.alert size={32} /></span>
        <div className="guide-head"><h2 ref={heading} tabIndex={-1}>{t("sim.cycle.stopped")}</h2><p>{t("sim.cycle.stopped.body")}</p></div>
      </section>
    );
  }
  if (end.kind === "unknown") {
    return (
      <section className="verdict" data-tone="stop" role="status">
        <span className="verdict-icon" aria-hidden="true"><Icons.alert size={32} /></span>
        <div className="guide-head">
          <h2 ref={heading} tabIndex={-1}>{t("sim.cycle.unknown")}</h2>
          <p>{t("sim.cycle.unknown.body")}</p>
          {end.about?.id === null ? <p>{t("sim.cycle.unknown.opening")}</p> : null}
          {end.failure?.state === "unauthenticated" ? <FailurePanel failure={end.failure} />
            : <><div className="next-actions">{recheck}</div>{note}</>}
        </div>
      </section>
    );
  }

  const { operation } = end;
  const { status } = operation;
  const ml = (value: number | null) => (value === null ? "—" : t("sim.fact.ml", { value: formatNumber(value) }));
  const open = end.kind === "open";
  const sure = status === "confirmed" || status === "delivery_confirmed";
  const mine = operation.mine === true && !readOnly;
  const at = status === "delivery_confirmed" ? COURSE.length - 1 : COURSE.findIndex((entry) => entry === status);
  const basis = sure ? BASIS.find((entry) => entry === operation.deliveryBasis) : undefined;
  const facts: [MessageKey, string][] = [
    ["sim.fact.asked", ml(operation.requestedMl ?? null)], ["sim.fact.reserved", ml(operation.reservedMl)],
    ["sim.fact.run", operation.authorizedRunS === null ? "—" : t("sim.fact.seconds", { value: formatNumber(operation.authorizedRunS) })],
    // How long it was allowed to run and how long it did run are two facts; the second needs a recorded stop.
    ["sim.fact.ran", operation.startedAtUtc && operation.stoppedAtUtc
      ? t("sim.fact.seconds", { value: formatNumber((Date.parse(operation.stoppedAtUtc) - Date.parse(operation.startedAtUtc)) / 1000, { maximumFractionDigits: 1 }) }) : "—"],
    // Before the end nothing was recorded, and the farm's zero there is not a measured zero.
    ["sim.fact.recorded", sure ? ml(operation.deliveredMl) : "—"],
    ["sim.fact.uncertain", open ? "—" : ml(operation.uncertainMl)]
  ];
  const title: MessageKey = open ? "sim.open.title" : sure ? "sim.cycle.done" : status === "cancelled" ? "sim.cycle.cancelled" : "sim.cycle.failed";
  return (
    <section className="verdict" data-tone={sure ? "good" : "act"} role="status">
      <span className="verdict-icon" aria-hidden="true">{sure ? <Icons.check size={32} /> : <Icons.droplet size={32} />}</span>
      <div className="guide-head">
        <h2 ref={heading} tabIndex={-1}>{t(title)}</h2>
        <p>{open ? status === "simulated_running" && late ? late : t(status === "simulated_running" ? "sim.open.running" : status === "awaiting_confirmation" ? "sim.open.awaiting" : "sim.open.created")
          : sure ? t(steps ? "irrigation.done.body" : "sim.cycle.done.body", { ml: formatNumber(operation.deliveredMl ?? 0) })
            : t("sim.cycle.unsure", { ml: formatNumber(operation.uncertainMl ?? 0) })}</p>
        {at >= 0 ? <Steps label={t("irrigation.course")} names={COURSE.map((entry) => t(`irrigation.course.${entry}`))} at={at} /> : null}
        <dl className="facts">{facts.map(([key, value]) => <div key={key}><dt>{t(key)}</dt><dd>{value}</dd></div>)}</dl>
        {basis ? <p className="small">{t(`irrigation.basis.${basis}`)}</p> : null}
        {open && !mine && !readOnly ? <p>{t("sim.open.other")}</p> : null}
        {open && mine && steps ? steps(operation) : null}
        <div className="next-actions">
          {open && mine && !steps && status === "simulated_running" ? <Button variant="primary" disabled={busy} onClick={() => onMove("stop")}>{t("sim.open.stop")}</Button> : null}
          {open && mine && !steps && status === "awaiting_confirmation" ? <Button variant="primary" disabled={busy} onClick={() => onMove("confirm")}>{t("sim.open.confirm")}</Button> : null}
          {open && mine && (steps || status !== "simulated_running") ? <Button disabled={busy} data-action="pump-cancel" onClick={() => onMove("cancel")}>{t("sim.open.cancel")}</Button> : null}
          {open ? recheck : null}
        </div>
        {open && mine && look?.held ? <p className="small">{look.held}</p> : null}
        {note}
        {open && mine && (steps || status !== "simulated_running") ? <p className="small">{t("sim.open.cancel.body")}</p> : null}
        {!open && !steps && record?.totals ? <p className="small">{t("sim.fact.today", {
          delivered: record.totals.deliveredTodayMl === null ? "—" : formatNumber(record.totals.deliveredTodayMl),
          uncertain: record.totals.uncertainTodayMl === null ? "—" : formatNumber(record.totals.uncertainTodayMl) })}{" "}
          <a href="/irrigation">{t("nav.irrigation")}</a></p> : null}
      </div>
    </section>
  );
}
