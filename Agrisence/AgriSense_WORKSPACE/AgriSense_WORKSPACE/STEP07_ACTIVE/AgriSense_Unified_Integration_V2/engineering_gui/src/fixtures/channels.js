/**
 * Deterministic channel readings for the fixture scenarios.
 *
 * Every value here is invented for demonstration and carries the synthetic
 * marker. Nothing in this file measures, estimates or converts a physical
 * quantity. Missing, stale, invalid and conflicting readings are represented
 * explicitly; a missing value is `null` and is never replaced by zero.
 */
import {
  CHANNEL_IDS,
  QUALITY,
  PROVENANCE,
  makeReading
} from "../domain/channels.js";

export const FIXTURE_TIMESTAMP = "2026-12-12T09:15:00Z";
export const FIXTURE_AS_OF = "2026-12-12T09:15:05Z";

/** Freshness thresholds in seconds; a reading older than this is stale. */
export const FRESHNESS_SECONDS = Object.freeze({
  temperature: 600,
  humidity: 600,
  pressure: 1800,
  soil_moisture: 900,
  soil_temperature: 1800,
  soil_ph: 3600,
  soil_ec: 3600,
  soil_nitrogen: 86400,
  soil_phosphorus: 86400,
  soil_potassium: 86400,
  illuminance: 300,
  raw_adc: 300,
  flow_pulses: 600,
  float_low: 60,
  float_high: 60
});

function secondsBetween(later, earlier) {
  const a = Date.parse(later);
  const b = Date.parse(earlier);
  if (Number.isNaN(a) || Number.isNaN(b)) return null;
  return Math.max(0, Math.floor((a - b) / 1000));
}

/** Returns fresh | stale | unknown. Never converts the value. */
export function freshnessOf(reading, asOf = FIXTURE_AS_OF) {
  if (!reading || reading.quality === QUALITY.MISSING) return "unknown";
  if (!reading.timestamp) return "unknown";
  const age = secondsBetween(asOf, reading.timestamp);
  if (age === null) return "unknown";
  const limit = FRESHNESS_SECONDS[reading.channel] ?? 600;
  return age > limit ? "stale" : "fresh";
}

function reading(channel, value, overrides = {}) {
  return makeReading({
    channel,
    value,
    provenance: overrides.provenance ?? PROVENANCE.SYNTHETIC,
    quality: overrides.quality ?? QUALITY.GOOD,
    timestamp: overrides.timestamp ?? FIXTURE_TIMESTAMP,
    freshness: overrides.freshness ?? null,
    synthetic: overrides.synthetic ?? true,
    note: overrides.note ?? null
  });
}

/** A complete nominal set: all fifteen channels present and fresh. */
export function nominalReadings(asOf = FIXTURE_AS_OF) {
  return [
    reading("temperature", 24.6),
    reading("humidity", 61),
    reading("pressure", 1012.4),
    reading("soil_moisture", 31.5),
    reading("soil_temperature", 19.8),
    reading("soil_ph", 6.4),
    reading("soil_ec", 1.35),
    reading("soil_nitrogen", 18),
    reading("soil_phosphorus", 12),
    reading("soil_potassium", 24),
    reading("illuminance", 68400),
    reading("raw_adc", 2147),
    reading("flow_pulses", 128),
    reading("float_low", false),
    reading("float_high", true)
  ];
}

/** A set that exercises every non-nominal quality in one deterministic bundle. */
export function edgeCaseReadings() {
  return [
    reading("temperature", 23.9),
    reading("humidity", 58),
    reading("pressure", 1011.8),
    reading("soil_moisture", 30.2),
    reading("soil_temperature", 19.1),
    reading("soil_ph", 6.5),
    reading("soil_ec", 1.28),
    reading("soil_nitrogen", 17),
    reading("soil_phosphorus", 11),
    reading("soil_potassium", 22),
    reading("illuminance", 64200),
    reading("raw_adc", 2098),
    // Missing: no value, never zero.
    reading("flow_pulses", null, { quality: QUALITY.MISSING, timestamp: null }),
    reading("float_low", false),
    // Stale: timestamp far outside the freshness window.
    reading("float_high", true, { timestamp: "2026-12-12T08:02:00Z" }),
    // Invalid: out of physical range for the channel.
    reading("soil_moisture", 148.0, { quality: QUALITY.INVALID, note: "exceeds the 0–100 %VWC envelope" }),
    // Conflicting: two sources disagree; no winner is chosen.
    reading("temperature", 25.4, { quality: QUALITY.CONFLICT, note: "device and legacy payload disagree by 1.5 °C" })
  ];
}

/** Returns readings for a channel in display order, preserving gaps. */
export function readingsForChannel(readings, channel) {
  return readings.filter((r) => r.channel === channel);
}

export function channelCount(readings) {
  return new Set(readings.map((r) => r.channel)).size;
}

export function missingChannels(readings) {
  const seen = new Set();
  const missing = [];
  for (const id of CHANNEL_IDS) {
    const entries = readings.filter((r) => r.channel === id);
    if (!entries.length) missing.push(id);
    else if (entries.every((r) => r.value === null || r.value === undefined)) missing.push(id);
    seen.add(id);
  }
  return missing;
}

export { CHANNEL_IDS, QUALITY, PROVENANCE };
