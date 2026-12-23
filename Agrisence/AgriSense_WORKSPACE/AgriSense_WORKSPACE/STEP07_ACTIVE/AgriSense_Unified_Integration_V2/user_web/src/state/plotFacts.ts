import type { IrrigationStatusView, VentilationStatusView } from "../api/contract";
import type { Slot } from "./live";

/**
 * What the farm's record lets a page say about the pump and one roof window, right now.
 *
 * The words and the picture are both taken from here, so they cannot disagree. A record that could
 * not be checked again is a last-known record: it is said with its time, and never drawn as now.
 */

/** A page that shows an open operation asks every five seconds; two missed answers end the claim. */
export const PUMP_TRUST_MS = 12_000;
/** Three idle checks. */
export const WINDOW_TRUST_MS = 45_000;
/** The farm records a stop a moment after the time it allowed. */
export const STOP_GRACE_MS = 2_000;

const OPEN_PUMP = new Set(["command_created", "command_acknowledged", "simulated_running", "awaiting_confirmation"]);

export type PumpFact =
  | "none" | "unread" | "asked" | "running" | "overdue" | "lost" | "stopped" | "unfinished" | "idle";

export function pumpFact(slot: Slot<IrrigationStatusView> | undefined, now: number): PumpFact {
  const data = slot?.data;
  if (!slot || !data) return slot?.failure ? "unread" : "none";
  if (data.operationsRead === false) return "unread";
  const last = data.lastOperation;
  if (!last) return "idle";
  if (last.status === "simulated_running" || last.running === true) {
    // Only a simulated run this page may vouch for: checked just now, and inside the time allowed.
    if (last.simulated !== true || last.physicalPumpCommand !== false) return "unread";
    const age = now - (slot.readAt ?? 0);
    if (slot.failure || age > PUMP_TRUST_MS) return "lost";
    const from = Date.parse(last.startedAtUtc ?? "");
    const read = Date.parse(data.readAtUtc ?? "");
    if (last.authorizedRunS && from && read && read + Math.max(0, age) > from + last.authorizedRunS * 1000 + STOP_GRACE_MS) return "overdue";
    return "running";
  }
  if (last.status === "awaiting_confirmation") return "stopped";
  if (last.status && OPEN_PUMP.has(last.status)) return "asked";
  return last.status === "failed" ? "unfinished" : "idle";
}

/** Whether something is open on this plot, so that the page should look more often for a while. */
export const pumpOpen = (data: IrrigationStatusView | null | undefined): boolean =>
  OPEN_PUMP.has(data?.lastOperation?.status ?? "");
export const windowMoving = (data: VentilationStatusView | null | undefined): boolean => Boolean(data?.activeOperation);

export type WindowSeen = "open" | "closed" | "unknown";
export type WindowFact = {
  /** Where it is now. `unknown` is a third answer, not a kind of closed. */
  seen: WindowSeen;
  /** Why it is not known. */
  why: "loading" | "unread" | "none" | "moving" | "unconfirmed" | null;
  /** Where it was last reported, when that is not a claim about now. */
  last: "open" | "closed" | null;
  /** The movement somebody asked for and the farm still holds open. */
  asked: "open" | "closed" | null;
  /** When the known position was recorded. */
  since: string | null;
  byHand: boolean;
};

const side = (word: string | null | undefined): "open" | "closed" | null => (word === "open" || word === "closed" ? word : null);

export function windowFact(slot: Slot<VentilationStatusView> | undefined, now: number): WindowFact {
  const blank = { seen: "unknown", last: null, asked: null, since: null, byHand: false } as const;
  const data = slot?.data;
  if (!slot || !data) return { ...blank, why: slot?.failure ? "unread" : "loading" };
  const state = data.state;
  if (!state || state.state === "uninitialized") return { ...blank, why: "none" };
  const reported = side(state.reportedState);
  const op = data.activeOperation;
  const asked = op ? side(op.desiredState) : null;
  const shared = { asked, byHand: Boolean(state.manualOverride) };
  if (slot.failure || now - (slot.readAt ?? 0) > WINDOW_TRUST_MS) return { ...blank, ...shared, why: "unread", last: reported };
  if (op && (op.status === "moving" || op.status === "result_pending")) {
    return { ...blank, ...shared, why: "moving", last: side(op.previousState) ?? reported };
  }
  if (state.positionTrusted !== true || state.awaitingReconciliation || !reported) {
    return { ...blank, ...shared, why: "unconfirmed", last: reported };
  }
  return { ...shared, seen: reported, why: null, last: null, since: state.lastConfirmedAtUtc ?? state.initializationTimestamp ?? null };
}
