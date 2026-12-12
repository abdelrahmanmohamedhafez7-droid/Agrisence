/**
 * Shared, pure sensor-state projection.
 *
 * Sensor Studio presentation, the effective local-override rule and the
 * current-view snapshot all consume these functions. Keeping one definition
 * prevents a page from showing a quality the export (or the snapshot) would
 * call good, and prevents the export from substituting journey fixture
 * readings for the readings the operator selected.
 */
import { CHANNEL_DEFINITIONS, CHANNEL_IDS, QUALITY } from "./channels.js";
import { freshnessOf } from "../fixtures/channels.js";

export const SENSOR_SCENARIOS = Object.freeze([
  { id: "nominal", label: "Nominal" },
  { id: "missing", label: "Missing" },
  { id: "stale", label: "Stale" },
  { id: "invalid", label: "Invalid" },
  { id: "fault", label: "Fault" },
  { id: "conflicting", label: "Conflicting" }
]);

const SCENARIO_NOTES = Object.freeze({
  nominal: "All fifteen channels carry a value.",
  missing: "flow_pulses is absent; no zero is substituted.",
  stale: "float_high keeps its value but falls outside its freshness window.",
  invalid: "soil_moisture is outside the recorded envelope and is marked invalid.",
  fault: "float_low reports a device fault; no usable value is claimed.",
  conflicting: "temperature carries two disagreeing sources; no winner is chosen."
});

export function scenarioNoteFor(scenarioId) {
  return SCENARIO_NOTES[scenarioId] ?? "";
}

function faultReading(channel) {
  return Object.freeze({
    channel,
    value: null,
    unit: CHANNEL_DEFINITIONS[channel].unit,
    provenance: "device",
    quality: QUALITY.UNKNOWN,
    timestamp: null,
    freshness: "unknown",
    synthetic: true,
    note: "Driver fault reported; no usable value is claimed."
  });
}

/**
 * Returns the readings for one scenario. The nominal set is the base; the
 * scenario replaces or adds the channels that exercise its condition so that
 * all fifteen identities stay present.
 */
export function readingsForScenario(snapshot, scenarioId) {
  const base = snapshot?.nominalReadings ?? [];
  const nominal = (channel) => base.find((entry) => entry.channel === channel) ?? null;
  switch (scenarioId) {
    case "missing": {
      const missing = nominal("flow_pulses");
      return base.map((entry) => entry.channel === "flow_pulses" && missing
        ? Object.freeze({ ...missing, value: null, quality: QUALITY.MISSING, timestamp: null, note: "No pulse reading in this window; shown as a gap." })
        : entry);
    }
    case "stale": {
      const stale = nominal("float_high");
      return base.map((entry) => entry.channel === "float_high" && stale
        ? Object.freeze({ ...stale, timestamp: "2026-12-12T08:02:00Z", freshness: "stale", note: "Value retained; older than its freshness window." })
        : entry);
    }
    case "invalid": {
      const invalid = nominal("soil_moisture");
      return base.map((entry) => entry.channel === "soil_moisture" && invalid
        ? Object.freeze({ ...invalid, value: 148.0, quality: QUALITY.INVALID, note: "exceeds the 0–100 %VWC envelope" })
        : entry);
    }
    case "fault": {
      return base.map((entry) => entry.channel === "float_low" ? faultReading("float_low") : entry);
    }
    case "conflicting": {
      const conflict = nominal("temperature");
      return base.map((entry) => entry.channel === "temperature" && conflict
        ? Object.freeze({ ...conflict, value: 25.4, quality: QUALITY.CONFLICT, note: "device and legacy payload disagree by 1.5 °C" })
        : entry);
    }
    default:
      return base;
  }
}

/**
 * Applies local overrides to one reading. Clearing an override (null or
 * undefined) makes the channel missing — the rendered state — rather than
 * leaving a null value labelled good.
 */
export function applySensorOverrides(readings, overrides) {
  const map = overrides ?? {};
  return readings.map((reading) => {
    if (!Object.prototype.hasOwnProperty.call(map, reading.channel)) return reading;
    const edited = map[reading.channel];
    const quality = edited === null || edited === undefined
      ? QUALITY.MISSING
      : (reading.quality === QUALITY.INVALID || reading.quality === QUALITY.CONFLICT ? reading.quality : QUALITY.GOOD);
    return Object.freeze({
      ...reading,
      value: edited,
      quality,
      note: "Local synthetic edit; no backend model was run."
    });
  });
}

/**
 * Projects the readings actually carried by one scenario into the
 * current-view sensor block. Baseline and effective value, quality and status
 * stay separate; a cleared override is missing, never a good-quality null.
 */
export function projectSensorState(readings, overrides) {
  const overridesByChannel = new Map(Object.entries(overrides ?? {}));
  const records = (readings ?? []).map((reading) => {
    const channel = reading.channel;
    const definition = CHANNEL_DEFINITIONS[channel] ?? null;
    const overrideApplied = overridesByChannel.has(channel);
    const baselineValue = reading.value ?? null;
    const baselineQuality = reading.quality ?? null;
    const effectiveValue = overrideApplied ? overridesByChannel.get(channel) : baselineValue;
    const quality = overrideApplied
      ? (effectiveValue === null || effectiveValue === undefined
        ? QUALITY.MISSING
        : (baselineQuality === QUALITY.INVALID || baselineQuality === QUALITY.CONFLICT ? baselineQuality : QUALITY.GOOD))
      : baselineQuality;
    return Object.freeze({
      channel,
      label: definition?.label ?? channel,
      unit: reading.unit ?? definition?.unit ?? null,
      value: effectiveValue,
      baselineValue,
      baselineQuality,
      overrideApplied,
      quality,
      status: overrideApplied && quality === QUALITY.MISSING ? "locally_overridden_missing" : quality,
      provenance: reading.provenance ?? null,
      synthetic: reading.synthetic === true,
      timestamp: reading.timestamp ?? null,
      freshness: quality === QUALITY.MISSING ? "unknown" : (reading.freshness ?? freshnessOf(reading)),
      note: reading.note ?? null
    });
  });
  return Object.freeze({
    vocabularySize: CHANNEL_IDS.length,
    presentChannels: Object.freeze(records.map((record) => record.channel)),
    recordCount: records.length,
    localOverrides: Object.freeze(records.filter((record) => record.overrideApplied).map((record) => Object.freeze({
      channel: record.channel,
      baselineValue: record.baselineValue,
      effectiveValue: record.value
    }))),
    readings: Object.freeze(records)
  });
}
