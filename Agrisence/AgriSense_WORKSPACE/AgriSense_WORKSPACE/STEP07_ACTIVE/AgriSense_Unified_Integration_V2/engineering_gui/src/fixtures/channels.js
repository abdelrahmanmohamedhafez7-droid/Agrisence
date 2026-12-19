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

/* ------------------------------------------------------------------ */
/* Deterministic per-channel series                                    */
/* ------------------------------------------------------------------ */

/**
 * A short synthetic series per channel. The values are invented for
 * demonstration only; the gaps are deliberate so that a chart cannot imply a
 * continuous measurement where none exists. `null` entries are missing, never
 * zero, and are rendered as hatched gaps.
 */
export const SERIES_TIMESTAMPS = Object.freeze([
  "2026-12-12T09:00:00Z",
  "2026-12-12T09:05:00Z",
  "2026-12-12T09:10:00Z",
  "2026-12-12T09:15:00Z",
  "2026-12-12T09:20:00Z",
  "2026-12-12T09:25:00Z",
  "2026-12-12T09:30:00Z",
  "2026-12-12T09:35:00Z",
  "2026-12-12T09:40:00Z",
  "2026-12-12T09:45:00Z",
  "2026-12-12T09:50:00Z",
  "2026-12-12T09:55:00Z"
]);

export const SERIES_VALUES = Object.freeze({
  temperature: [24.1, 24.3, 24.4, 24.6, 24.5, 24.7, 24.6, 24.8, 24.9, 25.0, 25.1, 25.2],
  humidity: [60, 61, 61, 62, 61, 63, 62, 64, 63, 65, 64, 66],
  pressure: [1012.1, 1012.3, 1012.0, 1012.4, 1011.9, 1012.2, 1012.5, 1012.3, 1012.1, 1011.8, 1011.9, 1012.0],
  soil_moisture: [31.0, 31.2, 31.1, 31.5, 31.4, 31.6, 31.5, 31.7, 31.6, 31.8, 31.7, 31.9],
  soil_temperature: [19.6, 19.7, 19.7, 19.8, 19.8, 19.9, 19.8, 19.9, 19.9, 20.0, 19.9, 20.0],
  soil_ph: [6.3, 6.3, 6.4, 6.4, 6.4, 6.5, 6.4, 6.5, 6.5, 6.4, 6.4, 6.5],
  soil_ec: [1.31, 1.32, 1.33, 1.34, 1.35, 1.34, 1.33, 1.34, 1.35, 1.35, 1.36, 1.35],
  soil_nitrogen: [17, 17, 17, 18, 18, 18, 18, 18, 18, 19, 19, 18],
  soil_phosphorus: [11, 11, 12, 12, 12, 12, 12, 13, 13, 12, 12, 13],
  soil_potassium: [23, 23, 24, 24, 24, 24, 25, 25, 25, 24, 24, 25],
  illuminance: [66000, 67000, 66500, 68000, 68400, 69000, 68500, 69500, null, 70500, 71000, 71500],
  raw_adc: [2100, 2110, 2120, 2130, 2140, 2150, null, 2160, 2170, 2165, 2180, 2190],
  flow_pulses: [10, 12, 11, 13, null, 15, null, 18, 19, 20, 21, 22],
  float_low: [false, false, true, false, false, false, false, false, false, false, false, false],
  float_high: [false, false, false, false, false, false, false, false, false, true, true, true]
});

/** Returns the synthetic series for one channel, gaps preserved as `null`. */
export function seriesFor(channel) {
  const values = SERIES_VALUES[channel];
  if (!values) return Object.freeze([]);
  return Object.freeze(values.map((value, index) => Object.freeze({
    at: SERIES_TIMESTAMPS[index],
    value,
    quality: value === null ? QUALITY.MISSING : QUALITY.GOOD,
    synthetic: true
  })));
}

/** Number of points in the synthetic series. */
export function seriesLength() {
  return SERIES_TIMESTAMPS.length;
}
