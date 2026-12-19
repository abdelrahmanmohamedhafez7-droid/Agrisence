/**
 * Source-profile control — three operating profiles, deliberately unmistakable.
 *
 *   MOCK                 historical fixtures only. No network path exists at all:
 *                        the MOCK adapter never calls fetch.
 *   SIMULATION           the actual integrated backend in an isolated allocation:
 *                        authoritative services, durable simulation state, synthetic
 *                        inputs. Actions are enabled; every mutation is simulated.
 *   HARDWARE_MONITORING  authorized read-only view of the same backend. It is
 *                        *unavailable* unless a genuine enrolled device and real data
 *                        exist, and it never writes, never actuates and never falls
 *                        back to fixtures.
 *
 * There is no automatic fallback in either direction. A failure in a profile is an
 * error in that profile; the operator must choose another profile explicitly.
 *
 * Profile names are resolved through own-property membership only, so names such as
 * "constructor" or "__proto__" can never be treated as an authorized profile.
 */
import { SourceError } from "./errors.js";

export const PROFILES = Object.freeze({
  MOCK: Object.freeze({
    id: "MOCK",
    label: "MOCK — historical fixtures only",
    short: "MOCK",
    enabledByDefault: true,
    network: false,
    device: false,
    synthetic: true,
    persistent: false,
    actions: false,
    banner: "MOCK · historical fixtures · nothing here is measured or executed"
  }),
  SIMULATION: Object.freeze({
    id: "SIMULATION",
    label: "SIMULATION — isolated backend, simulated state",
    short: "SIMULATION",
    enabledByDefault: false,
    network: true,
    device: false,
    synthetic: true,
    persistent: true,
    actions: true,
    banner: "SIMULATION · actual backend · durable simulation state · synthetic inputs · no physical command"
  }),
  HARDWARE_MONITORING: Object.freeze({
    id: "HARDWARE_MONITORING",
    label: "REAL HARDWARE MONITORING — read-only, requires enrolled hardware",
    short: "MONITORING",
    enabledByDefault: false,
    network: true,
    device: true,
    synthetic: false,
    persistent: false,
    actions: false,
    readOnly: true,
    banner: "READ-ONLY MONITORING · no enrolled hardware in this deployment · no writes, no actuation"
  })
});

export const DEFAULT_PROFILE = "MOCK";

/** Closed enumeration: only the three names above are profiles. */
export const PROFILE_NAMES = Object.freeze(Object.keys(PROFILES));

export function isProfileName(value) {
  return typeof value === "string" && Object.prototype.hasOwnProperty.call(PROFILES, value);
}

function definitionOf(value) {
  if (!isProfileName(value)) return null;
  return PROFILES[value];
}

export class ProfileController {
  #profile;
  #generation = 0;
  #listeners = new Set();
  #availability = { backends: null };

  constructor(initial = DEFAULT_PROFILE) {
    const definition = definitionOf(initial);
    if (!definition) throw new SourceError(`unknown profile: ${String(initial)}`, "UNKNOWN_PROFILE");
    this.#profile = definition.id;
  }

  get profile() {
    return this.#profile;
  }

  get generation() {
    return this.#generation;
  }

  is(profile) {
    return isProfileName(profile) && this.#profile === profile;
  }

  /**
   * Records what the proxy reported about the backend. Nothing here enables a profile
   * on its own: SIMULATION additionally requires an authenticated session, and
   * MONITORING additionally requires enrolled hardware, which this prototype does not
   * have — so MONITORING reports its own unavailability rather than pretending.
   */
  setAvailability(availability) {
    this.#availability = { ...this.#availability, ...(availability ?? {}) };
    for (const listener of this.#listeners) {
      try { listener({ profile: this.#profile, generation: this.#generation, availability: this.#availability }); }
      catch { /* a listener must not corrupt profile state */ }
    }
    return this.#availability;
  }

  get availability() {
    return this.#availability;
  }

  /** Why a profile cannot be selected right now, or null when it can. */
  unavailableReason(name) {
    const definition = definitionOf(name);
    if (!definition) return `unknown profile: ${String(name)}`;
    if (definition.enabledByDefault) return null;
    const backends = this.#availability?.backends ?? null;
    if (definition.id === "SIMULATION") {
      if (!backends) return "the source proxy has not reported a backend yet";
      if (!backends.configured) return "no backend is configured for this studio (start the launcher with a backend origin)";
      if (!backends.authenticated) return "the proxy holds no verified session for the backend";
      return null;
    }
    if (definition.id === "HARDWARE_MONITORING") {
      if (!backends) return "the source proxy has not reported a backend yet";
      if (!backends.configured) return "no backend is configured for this studio";
      if (!backends.enrolledHardware) {
        return "requires genuine enrolled hardware and live device data; this deployment has none";
      }
      return null;
    }
    return null;
  }

  /** Switches profile, invalidating every in-flight request. */
  select(next) {
    const definition = definitionOf(next);
    if (!definition) throw new SourceError(`unknown profile: ${String(next)}`, "UNKNOWN_PROFILE");
    if (next === this.#profile) return this.#profile;
    const reason = this.unavailableReason(next);
    if (reason) throw new SourceError(`${definition.id} is unavailable: ${reason}`, "PROFILE_UNAVAILABLE");
    this.#profile = definition.id;
    this.#generation += 1;
    for (const listener of this.#listeners) {
      try { listener({ profile: next, generation: this.#generation, availability: this.#availability }); }
      catch { /* listener failures must not corrupt state */ }
    }
    return next;
  }

  subscribe(listener) {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  }

  /**
   * A request is only allowed to commit its result if the profile and the
   * generation are unchanged. This is the stale cross-profile guard.
   */
  accepts(tag) {
    return tag?.generation === this.#generation && tag?.profile === this.#profile;
  }

  invalidate() {
    this.#generation += 1;
  }
}

export function describeProfile(id) {
  const definition = definitionOf(id);
  if (!definition) return null;
  return Object.freeze({
    id: definition.id,
    label: definition.label,
    short: definition.short,
    enabledByDefault: definition.enabledByDefault,
    network: definition.network,
    device: definition.device,
    synthetic: definition.synthetic,
    persistent: definition.persistent,
    actions: Boolean(definition.actions),
    readOnly: Boolean(definition.readOnly),
    banner: definition.banner
  });
}
