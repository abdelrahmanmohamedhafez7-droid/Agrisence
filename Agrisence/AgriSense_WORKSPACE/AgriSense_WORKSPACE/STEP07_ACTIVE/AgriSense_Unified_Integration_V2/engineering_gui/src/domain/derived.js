/**
 * Conversions the repository explicitly refuses (F04 G3).
 *
 * The F04 main node raises `NodeRefused` for exactly these four conversions.
 * This module makes the refusal executable and testable: a caller that asks for
 * one of them receives an explicit error, never a plausible-looking number.
 */

export const FORBIDDEN_CONVERSIONS = Object.freeze([
  Object.freeze({ id: "co2_ppm_from_raw", from: "raw_adc", to: "co2_ppm", reason: "No validated CO2 transfer curve exists for the installed sensor; raw ADC is not CO2." }),
  Object.freeze({ id: "ppfd_from_lux", from: "illuminance", to: "ppfd", reason: "Lux is weighted for human vision; PPFD is a photon flux density. A conversion requires a spectral assumption the repository does not make." }),
  Object.freeze({ id: "litres_from_pulses", from: "flow_pulses", to: "litres", reason: "Delivered volume requires a calibrated pulses-per-litre constant; none is authorised." }),
  Object.freeze({ id: "tank_percentage", from: "float_low+float_high", to: "tank_percent", reason: "Two discrete floats give an ordering, not a level; no percentage can be inferred." })
]);

const REFUSED = new Map(FORBIDDEN_CONVERSIONS.map((c) => [c.id, c]));

export function forbiddenConversion(id) {
  return REFUSED.get(id) ?? null;
}

export function isForbiddenConversion(id) {
  return REFUSED.has(id);
}

/**
 * Guard used by every rendering path. Throws rather than returning a
 * substitute value, so a forbidden conversion cannot leak into the UI.
 */
export function refuseConversion(id) {
  const entry = REFUSED.get(id);
  if (entry) {
    const error = new Error(`refused conversion ${id}: ${entry.reason}`);
    error.code = "FORBIDDEN_CONVERSION";
    error.conversion = entry;
    throw error;
  }
  return null;
}

/** Explicitly reports that a derived value is not offered. */
export function unavailableDerived(id) {
  return Object.freeze({
    id,
    available: false,
    reason: REFUSED.get(id)?.reason ?? "No approved derivation exists for this value."
  });
}
