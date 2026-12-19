/**
 * Session state for the currently selected source profile.
 *
 * Switching profiles clears every source-specific datum and action, keeps the
 * provenance label of what was last shown, and invalidates outstanding
 * requests. Nothing from MOCK is ever promoted into READ_ONLY_BACKEND or the
 * reverse.
 */
import { SourceError, ERROR_CODES } from "../api/errors.js";

export const STATE = Object.freeze({
  LOADING: "loading",
  READY: "ready",
  EMPTY: "empty",
  DEGRADED: "degraded",
  ERROR: "error",
  UNAVAILABLE: "unavailable",
  STALE: "stale"
});

export class SourceState {
  constructor(profile = "MOCK") {
    this.profile = profile;
    this.generation = 0;
    this.state = STATE.LOADING;
    this.data = null;
    this.provenance = null;
    this.staleSince = null;
    this.error = null;
    this.lastGood = null;
    this.actionsEnabled = false;
  }

  get sourceLabel() {
    if (!this.provenance) return this.profile;
    return `${this.profile} · ${this.provenance}`;
  }

  /** Applies a result only if it belongs to the current generation. */
  apply(result) {
    if (!result || result.generation !== this.generation || result.profile !== this.profile) {
      throw new SourceError("result belongs to an invalidated generation", ERROR_CODES.STALE_RESPONSE);
    }
    this.data = result.data;
    this.provenance = result.provenance ?? this.profile;
    this.state = result.state ?? STATE.READY;
    this.error = null;
    this.lastGood = this.data;
    this.actionsEnabled = Boolean(result.actionsEnabled);
    return this.data;
  }

  markStale(reason = "transport interruption") {
    this.staleSince = new Date().toISOString();
    if (this.state === STATE.READY || this.state === STATE.DEGRADED) this.state = STATE.STALE;
    this.actionsEnabled = false;
    return this.state;
  }

  fail(error) {
    this.state = STATE.ERROR;
    this.error = error;
    this.actionsEnabled = false;
  }

  /** A profile that is declared but cannot be used is an explicit unavailable state. */
  unavailable(error) {
    this.state = STATE.UNAVAILABLE;
    this.error = error ?? null;
    this.data = null;
    this.actionsEnabled = false;
  }

  /** Returns the same profile to a clean loading state without inventing data. */
  reset() {
    this.state = STATE.LOADING;
    this.error = null;
    this.data = null;
    this.actionsEnabled = false;
    this.staleSince = null;
  }

  clearForProfile(nextProfile) {
    this.generation += 1;
    this.profile = nextProfile;
    this.data = null;
    this.error = null;
    this.actionsEnabled = false;
    this.state = STATE.LOADING;
    this.staleSince = null;
    return this.state;
  }

  /** Keeps the last provenance label but drops the data itself. */
  purge() {
    this.data = null;
    this.lastGood = null;
    this.actionsEnabled = false;
    if (this.state === STATE.READY) this.state = STATE.EMPTY;
  }
}

export function assertStateTransition(from, to) {
  if (from === to) return true;
  const allowed = {
    [STATE.LOADING]: [STATE.READY, STATE.EMPTY, STATE.ERROR, STATE.UNAVAILABLE],
    [STATE.READY]: [STATE.STALE, STATE.DEGRADED, STATE.ERROR],
    [STATE.STALE]: [STATE.READY, STATE.ERROR],
    [STATE.DEGRADED]: [STATE.READY, STATE.ERROR],
    [STATE.EMPTY]: [STATE.READY, STATE.ERROR],
    [STATE.ERROR]: [STATE.LOADING],
    [STATE.UNAVAILABLE]: [STATE.LOADING]
  };
  return (allowed[from] ?? []).includes(to);
}
