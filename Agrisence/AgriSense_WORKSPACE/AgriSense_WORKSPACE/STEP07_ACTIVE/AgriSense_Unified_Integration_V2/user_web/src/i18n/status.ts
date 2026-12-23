/**
 * The farm's own status words, said in the reader's language — or not said at all.
 *
 * Every lane answers with a token (`initialized`, `no_current_feedback_contract`,
 * `awaiting_confirmation`). A normal page must not print a token as if it were English, and it
 * must not bend an unknown token into something the farm did not mean. So: a token the
 * catalogue knows is translated; a token it does not know is shown quoted, exactly as the farm
 * said it, and `statusLabel` returns that quoted form rather than a guess.
 */
import type { MessageKey } from "./catalogue";
import type { useI18n } from "./I18nProvider";

/** The translator the provider hands out. */
export type Translator = ReturnType<typeof useI18n>["t"];

export const STATUS_WORDS: Record<string, MessageKey> = {
  // window lifecycle
  uninitialized: "status.window.uninitialized",
  initialized: "status.window.initialized",
  open: "status.window.open",
  closed: "status.window.closed",
  // window feedback / faults
  ok: "status.feedback.ok",
  unavailable: "status.feedback.unavailable",
  no_current_feedback_contract: "status.feedback.noContract",
  mismatch: "status.feedback.mismatch",
  missing_confirmation: "status.feedback.missingConfirmation",
  confirmed_at_result: "status.feedback.confirmedAtResult",
  invalid: "status.feedback.invalid",
  stale_or_out_of_sequence: "status.feedback.stale",
  not_established: "status.feedback.notEstablished",
  // pump lane
  command_created: "status.pump.commandCreated",
  command_acknowledged: "status.pump.commandAcknowledged",
  simulated_running: "status.pump.running",
  awaiting_confirmation: "status.pump.awaitingConfirmation",
  confirmed: "status.pump.confirmed",
  delivery_confirmed: "status.pump.deliveryConfirmed",
  failed: "status.pump.failed",
  cancelled: "status.pump.cancelled",
  // alerts
  ACTIVE: "status.alert.active",
  ACKNOWLEDGED: "status.alert.acknowledged",
  RESOLVED: "status.alert.resolved",
  MUTED: "status.alert.muted",
  S1: "word.severity.s1",
  S2: "word.severity.s2",
  INFO: "word.severity.info",
  // alert fact kinds
  tank_low: "status.fact.tankLow",
  inference_degraded: "status.fact.inferenceDegraded",
  capture_missed: "status.fact.captureMissed",
  sensor_stale: "status.fact.sensorStale"
};

/** The translated word, or the farm's token in quotes. Never a made-up meaning. */
export function statusLabel(t: Translator, token: string | null | undefined): string {
  if (!token) return "—";
  const key = STATUS_WORDS[token];
  return key ? t(key) : `\u201c${token}\u201d`;
}
