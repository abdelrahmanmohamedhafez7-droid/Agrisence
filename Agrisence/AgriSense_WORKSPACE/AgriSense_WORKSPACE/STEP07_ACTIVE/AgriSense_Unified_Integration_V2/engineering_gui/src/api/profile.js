/**
 * Source-profile control.
 *
 * MOCK is the default and the only profile that is enabled without a separate
 * authorization. READ_ONLY_BACKEND is declared but disabled: enabling it
 * requires a private loopback origin and an explicit operator action. There is
 * no automatic fallback from one profile to the other — a failure in one profile
 * is an error in that profile, never a silent switch.
 */
import { SourceError } from "./errors.js";

export const PROFILES = Object.freeze({
  MOCK: Object.freeze({
    id: "MOCK",
    label: "MOCK — deterministic local fixtures",
    enabledByDefault: true,
    network: false,
    device: false,
    synthetic: true,
    persistent: false
  }),
  READ_ONLY_BACKEND: Object.freeze({
    id: "READ_ONLY_BACKEND",
    label: "READ_ONLY_BACKEND — private loopback test backend (disabled)",
    enabledByDefault: false,
    network: true,
    device: false,
    synthetic: false,
    persistent: false
  })
});

export const DEFAULT_PROFILE = "MOCK";

export class ProfileController {
  #profile;
  #generation = 0;
  #listeners = new Set();

  constructor(initial = DEFAULT_PROFILE) {
    if (!PROFILES[initial]) throw new SourceError(`unknown profile: ${initial}`, "UNKNOWN_PROFILE");
    this.#profile = initial;
  }

  get profile() {
    return this.#profile;
  }

  get generation() {
    return this.#generation;
  }

  is(profile) {
    return this.#profile === profile;
  }

  /** Switches profile, invalidating every in-flight request. */
  select(next) {
    const definition = PROFILES[next];
    if (!definition) throw new SourceError(`unknown profile: ${next}`, "UNKNOWN_PROFILE");
    if (next === this.#profile) return this.#profile;
    if (next === "READ_ONLY_BACKEND" && !definition.enabledByDefault) {
      throw new SourceError(
        "READ_ONLY_BACKEND is disabled until a private isolated test backend is configured and verified",
        "PROFILE_DISABLED"
      );
    }
    this.#profile = next;
    this.#generation += 1;
    for (const listener of this.#listeners) {
      try { listener({ profile: next, generation: this.#generation }); } catch { /* listener failures must not corrupt state */ }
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
  const definition = PROFILES[id];
  if (!definition) return null;
  return Object.freeze({
    id: definition.id,
    label: definition.label,
    enabledByDefault: definition.enabledByDefault,
    network: definition.network,
    device: definition.device,
    synthetic: definition.synthetic,
    persistent: definition.persistent
  });
}
