/** Sensor Studio: the fifteen channels, each field kept separate. */
import { badge, table, sparkline, stateCard } from "../components/status.js";
import { CHANNEL_IDS, CHANNEL_DEFINITIONS, QUALITY, PROVENANCE } from "../domain/channels.js";
import { freshnessOf } from "../fixtures/channels.js";
import { pageHeader, provenanceFooter, dataSourceLine, section } from "./common.js";

const QUALITY_BADGE = Object.freeze({
  good: ["healthy", "Good"],
  degraded: ["warning", "Degraded"],
  stale: ["warning", "Stale"],
  invalid: ["fault", "Invalid"],
  conflict: ["unknown", "Conflicting"],
  missing: ["offline", "Missing"],
  unknown: ["unknown", "Unknown"]
});

export function renderSensors(container, ctx) {
  const { snapshot, state, query, qualityFilter } = ctx;
  container.appendChild(pageHeader(ctx.t("page.sensors.title"),
    "The fifteen-channel vocabulary. Raw value, unit, provenance, quality, timestamp, freshness and the synthetic marker are separate fields; none is inferred from another.", {
      status: badge("synthetic", ctx.t("label.synthetic"))
    }));

  if (!snapshot) {
    container.appendChild(stateCard({ state: state === "error" ? "error" : "unavailable", title: ctx.t("state.error"), detail: "The fixture bundle is not loaded." }));
    return;
  }

  const body = document.createElement("div");
  body.className = "page__body";
  body.appendChild(dataSourceLine(snapshot.source, snapshot.source));

  const readings = snapshot.nominalReadings;
  const filtered = readings.filter((reading) => {
    const matchesQuery = !query || reading.channel.includes(query) || CHANNEL_DEFINITIONS[reading.channel].label.toLowerCase().includes(query);
    const matchesQuality = !qualityFilter || reading.quality === qualityFilter;
    return matchesQuery && matchesQuality;
  });

  const filters = document.createElement("div");
  filters.className = "sensor-filters";
  const search = document.createElement("input");
  search.type = "search";
  search.placeholder = "Filter channels…";
  search.setAttribute("aria-label", "Filter channels");
  search.value = query;
  search.addEventListener("input", (event) => ctx.onFilterChange?.({ query: event.target.value }));
  filters.appendChild(search);
  const select = document.createElement("select");
  select.setAttribute("aria-label", "Filter by quality");
  while (select.firstChild) select.removeChild(select.firstChild);
  const all = document.createElement("option");
  all.value = "";
  all.textContent = "All qualities";
  select.appendChild(all);
  for (const [value, [, label]] of Object.entries(QUALITY_BADGE)) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    select.appendChild(option);
  }
  select.value = qualityFilter ?? "";
  select.addEventListener("change", (event) => ctx.onFilterChange?.({ quality: event.target.value }));
  filters.appendChild(select);
  body.appendChild(filters);

  const rows = filtered.map((reading) => {
    const def = CHANNEL_DEFINITIONS[reading.channel];
    const freshness = freshnessOf(reading);
    const valueText = reading.value === null || reading.value === undefined ? "—" : `${reading.value}${def.unit && def.unit !== "count" && def.unit !== "boolean" ? ` ${def.unit}` : ""}`;
    return [
      { text: `${reading.channel}`, missing: false },
      { text: valueText, missing: !reading.value },
      { text: def.unit },
      { text: reading.provenance },
      { badge: QUALITY_BADGE[reading.quality] ? { kind: QUALITY_BADGE[reading.quality][0], label: QUALITY_BADGE[reading.quality][1] } : { kind: "unknown", label: reading.quality } },
      { text: freshness },
      { text: reading.synthetic ? "synthetic" : "—" }
    ];
  });

  body.appendChild(table(["Channel", "Raw value", "Unit", "Provenance", "Quality", "Freshness", "Marker"], rows,
    `${filtered.length} of ${readings.length} readings shown. A dash means no value; it is not zero.`));

  const detail = section("Selected channel", "the same record, unpacked");
  const selected = ctx.selectedChannel && readings.find((r) => r.channel === ctx.selectedChannel);
  if (!selected) {
    detail.appendChild(document.createElement("p"));
    detail.appendChild(stateCard({ state: "empty", title: ctx.t("state.empty"), detail: "Choose a channel in the table above." }));
    body.appendChild(detail);
  } else {
    const def = CHANNEL_DEFINITIONS[selected.channel];
    detail.appendChild(table(["Field", "Value"], [
      ["channel", selected.channel],
      ["raw value", selected.value === null ? "—" : String(selected.value)],
      ["unit", def.unit],
      ["provenance", selected.provenance],
      ["quality", selected.quality],
      ["timestamp", selected.timestamp ?? "—"],
      ["freshness", freshnessOf(selected)],
      ["synthetic marker", selected.synthetic ? "true" : "false"],
      ["note", selected.note ?? "—"]
    ]));
    const chart = document.createElement("div");
    chart.appendChild(sparkline(readings.filter((r) => r.channel === selected.channel).map((r) => r.value), { unit: def.unit }));
    detail.appendChild(chart);
    const noteNode = document.createElement("p");
    noteNode.className = "small muted";
    noteNode.textContent = def.note;
    detail.appendChild(noteNode);
    body.appendChild(detail);
  }

  const caveat = section("Unit and provenance caveats", "recorded, not resolved by invention");
  caveat.appendChild(table(["Channel", "Why the shell does not convert"], [
    ["soil_ec", "The repository does not settle whether the raw channel is dS/m or mS/cm. The recorded unit is shown as-is; no rescale is applied."],
    ["humidity", "Percent relative humidity is displayed; the sensor calibration family is not pinned, so no absolute-humidity conversion is offered."],
    ["raw_adc", "An uncalibrated converter count. No CO₂, temperature or other physical quantity is inferred."],
    ["illuminance", "Lux only. PPFD is not derivable from lux without a spectral assumption."],
    ["flow_pulses", "Pulse count only. Litres require a calibrated constant that is not authorised."],
    ["float_low / float_high", "Two discrete switches give an ordering, not a tank level."]
  ]));
  body.appendChild(caveat);
  container.appendChild(body);
  container.appendChild(provenanceFooter(snapshot));
}
