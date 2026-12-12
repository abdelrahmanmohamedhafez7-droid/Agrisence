/**
 * The fifteen-channel vocabulary (F04 G3).
 *
 * A channel definition is metadata only: it never converts, derives or
 * imputes a value. Raw value, unit, provenance, quality, timestamp, freshness
 * and the synthetic marker are carried as separate fields by the reading
 * objects the fixtures produce (see fixtures/channels.js).
 *
 * Unit notes are deliberately explicit. Where the repository itself leaves the
 * unit ambiguous (soil EC, humidity), the ambiguity is recorded rather than
 * resolved by invention.
 */

export const CHANNEL_IDS = Object.freeze([
  "temperature",
  "humidity",
  "pressure",
  "soil_moisture",
  "soil_temperature",
  "soil_ph",
  "soil_ec",
  "soil_nitrogen",
  "soil_phosphorus",
  "soil_potassium",
  "illuminance",
  "raw_adc",
  "flow_pulses",
  "float_low",
  "float_high"
]);

export const CHANNEL_DEFINITIONS = Object.freeze({
  temperature: Object.freeze({
    id: "temperature",
    label: "Air temperature",
    unit: "°C",
    kind: "number",
    precision: 1,
    provenance: ["device", "fixture"],
    note: "Measured air temperature. Never derived from soil or leaf proxies."
  }),
  humidity: Object.freeze({
    id: "humidity",
    label: "Relative humidity",
    unit: "%",
    kind: "number",
    precision: 0,
    provenance: ["device", "fixture"],
    note: "Unit is percent relative humidity. The repository does not pin the sensor's calibration family; no conversion is applied."
  }),
  pressure: Object.freeze({
    id: "pressure",
    label: "Barometric pressure",
    unit: "hPa",
    kind: "number",
    precision: 1,
    provenance: ["device", "fixture"],
    note: "Static atmospheric pressure; not used to derive altitude in this shell."
  }),
  soil_moisture: Object.freeze({
    id: "soil_moisture",
    label: "Soil moisture",
    unit: "%VWC",
    kind: "number",
    precision: 1,
    provenance: ["device", "fixture"],
    note: "Volumetric water content as reported by the configured probe. Not a tank or reservoir level."
  }),
  soil_temperature: Object.freeze({
    id: "soil_temperature",
    label: "Soil temperature",
    unit: "°C",
    kind: "number",
    precision: 1,
    provenance: ["device", "fixture"],
    note: "Probe temperature; distinct from air temperature."
  }),
  soil_ph: Object.freeze({
    id: "soil_ph",
    label: "Soil pH",
    unit: "pH",
    kind: "number",
    precision: 2,
    provenance: ["device", "fixture"],
    note: "pH is dimensionless; shown with the pH label rather than a physical unit."
  }),
  soil_ec: Object.freeze({
    id: "soil_ec",
    label: "Soil electrical conductivity",
    unit: "mS/cm",
    kind: "number",
    precision: 2,
    provenance: ["device", "fixture"],
    note: "Unit retained as recorded. The repository does not settle whether the raw channel is dS/m or mS/cm; the shell must not silently rescale it."
  }),
  soil_nitrogen: Object.freeze({
    id: "soil_nitrogen",
    label: "Soil nitrogen",
    unit: "mg/kg",
    kind: "number",
    precision: 0,
    provenance: ["device", "fixture"],
    note: "Reported nutrient index; not converted to fertiliser mass."
  }),
  soil_phosphorus: Object.freeze({
    id: "soil_phosphorus",
    label: "Soil phosphorus",
    unit: "mg/kg",
    kind: "number",
    precision: 0,
    provenance: ["device", "fixture"],
    note: "Reported nutrient index; not converted to fertiliser mass."
  }),
  soil_potassium: Object.freeze({
    id: "soil_potassium",
    label: "Soil potassium",
    unit: "mg/kg",
    kind: "number",
    precision: 0,
    provenance: ["device", "fixture"],
    note: "Reported nutrient index; not converted to fertiliser mass."
  }),
  illuminance: Object.freeze({
    id: "illuminance",
    label: "Illuminance",
    unit: "lux",
    kind: "number",
    precision: 0,
    provenance: ["device", "fixture"],
    note: "Lux only. PPFD is not derivable from lux without an invented conversion, so none is offered."
  }),
  raw_adc: Object.freeze({
    id: "raw_adc",
    label: "Raw ADC count",
    unit: "count",
    kind: "integer",
    precision: 0,
    provenance: ["device", "fixture"],
    note: "Uncalibrated converter output. No physical quantity is inferred from it in this shell."
  }),
  flow_pulses: Object.freeze({
    id: "flow_pulses",
    label: "Flow pulses",
    unit: "count",
    kind: "integer",
    precision: 0,
    provenance: ["device", "fixture"],
    note: "Pulse count only. Litres are never derived without a calibrated pulse constant, which is not available here."
  }),
  float_low: Object.freeze({
    id: "float_low",
    label: "Tank float — low",
    unit: "boolean",
    kind: "boolean",
    precision: null,
    provenance: ["device", "fixture"],
    note: "Binary switch state. Two floats do not yield a tank percentage."
  }),
  float_high: Object.freeze({
    id: "float_high",
    label: "Tank float — high",
    unit: "boolean",
    kind: "boolean",
    precision: null,
    provenance: ["device", "fixture"],
    note: "Binary switch state. Not combined with float_low into a level."
  })
});

export const CHANNEL_ORDER = Object.freeze(CHANNEL_IDS);

export function getChannel(id) {
  return CHANNEL_DEFINITIONS[id] ?? null;
}

export function channelLabel(id) {
  const def = getChannel(id);
  return def ? def.label : id;
}

/** Quality vocabulary shared by fixtures and adapters. */
export const QUALITY = Object.freeze({
  GOOD: "good",
  DEGRADED: "degraded",
  STALE: "stale",
  INVALID: "invalid",
  CONFLICT: "conflict",
  MISSING: "missing",
  UNKNOWN: "unknown"
});

/** Provenance vocabulary. `synthetic` is mandatory for fixture values. */
export const PROVENANCE = Object.freeze({
  DEVICE: "device",
  FIXTURE: "fixture",
  SYNTHETIC: "synthetic",
  DERIVED: "derived",
  UNVERIFIED: "unverified"
});

/**
 * A reading is a flat, explicit record. `value` is null whenever the channel is
 * missing, invalid or conflicting — it never becomes zero.
 */
export function makeReading({
  channel,
  value,
  unit,
  provenance = PROVENANCE.SYNTHETIC,
  quality = QUALITY.GOOD,
  timestamp,
  freshness,
  synthetic = provenance === PROVENANCE.SYNTHETIC || provenance === PROVENANCE.FIXTURE,
  note = null
}) {
  const def = getChannel(channel);
  if (!def) throw new Error(`unknown channel: ${channel}`);
  if (quality === QUALITY.MISSING) {
    if (value !== null && value !== undefined) {
      throw new Error("missing readings must not carry a value");
    }
    value = null;
  }
  if (value === null || value === undefined) quality = quality === QUALITY.GOOD ? QUALITY.MISSING : quality;
  // INVALID and CONFLICT keep their value: the value is what makes them
  // inspectable. It is never displayed as if trustworthy.
  return Object.freeze({
    channel,
    value,
    unit: unit ?? def.unit,
    provenance,
    quality,
    timestamp: timestamp ?? null,
    freshness: freshness ?? null,
    synthetic: Boolean(synthetic),
    note
  });
}

export function isPresent(reading) {
  return Boolean(reading) && reading.value !== null && reading.value !== undefined && reading.quality !== QUALITY.MISSING;
}

export function formatReading(reading) {
  if (!isPresent(reading)) return "—";
  const def = getChannel(reading.channel);
  const decimals = def.precision ?? 0;
  const text = def.kind === "boolean" ? (reading.value ? "on" : "off") : Number(reading.value).toFixed(decimals);
  return `${text}${def.unit && def.unit !== "count" && def.unit !== "boolean" ? ` ${def.unit}` : ""}`;
}
