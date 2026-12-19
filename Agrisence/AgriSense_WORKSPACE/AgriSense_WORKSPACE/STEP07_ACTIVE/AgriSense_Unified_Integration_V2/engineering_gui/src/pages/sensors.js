/** Sensor Studio: the fifteen channels, each field kept separate. */
import { badge, table, sparkline, stateCard, el } from "../components/status.js";
import { CHANNEL_IDS, CHANNEL_DEFINITIONS, QUALITY, PROVENANCE } from "../domain/channels.js";
import { applySensorOverrides, readingsForScenario, scenarioNoteFor, SENSOR_SCENARIOS } from "../domain/sensorState.js";
import { freshnessOf, seriesFor } from "../fixtures/channels.js";

import { pageHeader, provenanceFooter, dataSourceLine, section, capabilityDisclosure } from "./common.js";

// Re-exported so existing page-level imports keep one vocabulary source.
export { SENSOR_SCENARIOS, readingsForScenario };

const QUALITY_BADGE = Object.freeze({
  good: ["healthy", "Good"],
  degraded: ["warning", "Degraded"],
  stale: ["warning", "Stale"],
  invalid: ["fault", "Invalid"],
  conflict: ["unknown", "Conflicting"],
  missing: ["offline", "Missing"],
  unknown: ["unknown", "Unknown"]
});

/** Formats a raw value without turning absence into zero. */
export function valueTextFor(reading) {
  const absent = reading.value === null || reading.value === undefined;
  if (absent) return "—";
  const unit = reading.unit;
  const bare = unit === "count" || unit === "boolean";
  return `${reading.value}${bare ? "" : ` ${unit}`}`;
}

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
  body.appendChild(dataSourceLine(snapshot.source, ctx.profileId));

  const scenarioId = SENSOR_SCENARIOS.some((entry) => entry.id === ctx.sensorScenario) ? ctx.sensorScenario : "nominal";
  const readings = applySensorOverrides(readingsForScenario(snapshot, scenarioId), ctx.overrides);
  const filtered = readings.filter((reading) => {
    const matchesQuery = !query || reading.channel.includes(query) || CHANNEL_DEFINITIONS[reading.channel].label.toLowerCase().includes(query);
    const matchesQuality = !qualityFilter || reading.quality === qualityFilter;
    return matchesQuery && matchesQuality;
  });

  const filters = document.createElement("div");
  filters.className = "sensor-filters";
  const search = document.createElement("input");
  search.type = "search";
  search.dataset.focusKey = "sensor-search";
  search.placeholder = "Filter channels…";
  search.setAttribute("aria-label", "Filter channels");
  search.value = query;
  search.addEventListener("input", (event) => ctx.onFilterChange?.({ query: event.target.value }));
  filters.appendChild(search);
  const scenarioSelect = document.createElement("select");
  scenarioSelect.dataset.focusKey = "sensor-scenario";
  scenarioSelect.setAttribute("aria-label", "Reading scenario");
  const nominalOption = document.createElement("option");
  nominalOption.value = "nominal";
  nominalOption.textContent = "Nominal";
  scenarioSelect.appendChild(nominalOption);
  for (const entry of SENSOR_SCENARIOS.filter((item) => item.id !== "nominal")) {
    const option = document.createElement("option");
    option.value = entry.id;
    option.textContent = entry.label;
    scenarioSelect.appendChild(option);
  }
  scenarioSelect.value = scenarioId;
  scenarioSelect.addEventListener("change", (event) => ctx.onScenarioChange?.(event.target.value));
  filters.appendChild(scenarioSelect);
  const select = document.createElement("select");
  select.dataset.focusKey = "sensor-quality";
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

  const scenarioNote = el("p", "small muted");
  scenarioNote.dataset.role = "scenario-note";
  scenarioNote.textContent = `${scenarioId}: ${scenarioNoteFor(scenarioId)} Freshness is reported separately from quality, so a stale reading is never hidden by a good-quality filter.`;
  body.appendChild(scenarioNote);

  const rows = filtered.map((reading) => {
    const def = CHANNEL_DEFINITIONS[reading.channel];
    const freshness = freshnessOf(reading);
    const absent = reading.value === null || reading.value === undefined;
    const valueText = valueTextFor(reading);
    return [
      { channel: reading.channel },
      { text: valueText, missing: absent },
      { text: def.unit },
      { text: reading.provenance },
      { badge: QUALITY_BADGE[reading.quality] ? { kind: QUALITY_BADGE[reading.quality][0], label: QUALITY_BADGE[reading.quality][1] } : { kind: "unknown", label: reading.quality } },
      { text: freshness },
      { text: reading.synthetic ? (Object.prototype.hasOwnProperty.call(ctx.overrides ?? {}, reading.channel) ? "local edit" : "synthetic") : "—" }
    ];
  });

  const tableWrap = el("div", "table-wrap");
  const tableNode = el("table");
  tableNode.dataset.role = "sensor-readings";
  tableNode.appendChild(el("caption", null, `${filtered.length} of ${readings.length} readings shown. A dash means no value; it is not zero.`));
  const thead = el("thead");
  const headRow = el("tr");
  for (const header of ["Channel", "Raw value", "Unit", "Provenance", "Quality", "Freshness", "Marker"]) {
    headRow.appendChild(el("th", null, header));
  }
  thead.appendChild(headRow);
  tableNode.appendChild(thead);
  const tbody = el("tbody");
  for (const row of rows) {
    const tr = el("tr");
    const channelCell = el("td");
    const button = el("button", "channel-select");
    button.type = "button";
    button.dataset.channel = row[0].channel;
    button.dataset.focusKey = `channel-${row[0].channel}`;
    button.setAttribute("aria-pressed", String(ctx.selectedChannel === row[0].channel));
    button.textContent = row[0].channel;
    button.addEventListener("click", () => ctx.onSelectChannel?.(row[0].channel));
    channelCell.appendChild(button);
    tr.appendChild(channelCell);
    for (const cell of row.slice(1)) {
      const td = el("td");
      if (typeof cell === "string" || typeof cell === "number") td.textContent = cell;
      else if (cell && typeof cell === "object") {
        if (cell.badge) td.appendChild(badge(cell.badge.kind, cell.badge.label));
        if (cell.text !== undefined && cell.text !== null) td.appendChild(document.createTextNode(String(cell.text)));
        if (cell.missing) td.dataset.missing = "true";
      }
      tr.appendChild(td);
    }
    tbody.appendChild(tr);
  }
  tableNode.appendChild(tbody);
  tableWrap.appendChild(tableNode);
  body.appendChild(tableWrap);

  const detail = section("Selected channel", "the same record, unpacked");
  detail.dataset.live = "polite";
  const selected = ctx.selectedChannel && readings.find((r) => r.channel === ctx.selectedChannel);
  if (!selected) {
    detail.appendChild(document.createElement("p"));
    detail.appendChild(stateCard({ state: "empty", title: ctx.t("state.empty"), detail: "Choose a channel in the table above." }));
    body.appendChild(detail);
  } else {
    const def = CHANNEL_DEFINITIONS[selected.channel];
    detail.appendChild(badge("synthetic", `selected: ${selected.channel}`));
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
    chart.appendChild(sparkline(seriesFor(selected.channel).map((point) => point.value), { unit: def.unit }));
    const chartCaption = el("p", "small muted");
    chartCaption.textContent = "Synthetic series; hatched segments are preserved gaps, not zero.";
    chart.appendChild(chartCaption);
    detail.appendChild(chart);
    const noteNode = document.createElement("p");
    noteNode.className = "small muted";
    noteNode.textContent = def.note;
    detail.appendChild(noteNode);
    body.appendChild(detail);
  }

  const editor = section("Local synthetic input", "edited values stay in this browser session; no model is run");
  const status = el("p", "small muted");
  status.dataset.role = "editor-status";
  status.textContent = ctx.editorMessage ?? "Edits stay in this browser session; the fixture bundle is not modified.";
  editor.appendChild(status);
  const editorTable = el("div", "table-wrap");
  const editorNode = el("table");
  editorNode.dataset.role = "sensor-editor";
  const editorHead = el("thead");
  const editorRow = el("tr");
  for (const header of ["Channel", "Local value", "Action"]) editorRow.appendChild(el("th", null, header));
  editorHead.appendChild(editorRow);
  editorNode.appendChild(editorHead);
  const editorBody = el("tbody");
  for (const channel of CHANNEL_IDS) {
    const def = CHANNEL_DEFINITIONS[channel];
    const tr = el("tr");
    tr.appendChild(el("td", null, `${channel} · ${def.unit}`));
    const valueCell = el("td");
    const input = document.createElement("input");
    if (def.kind === "boolean") {
      input.type = "checkbox";
      input.checked = ctx.overrides?.[channel] === true;
    } else {
      input.type = "number";
      input.step = def.kind === "count" ? "1" : "any";
      if (typeof ctx.overrides?.[channel] === "number") input.value = String(ctx.overrides[channel]);
    }
    input.dataset.channel = channel;
    input.setAttribute("aria-label", `Local value for ${channel}`);
    valueCell.appendChild(input);
    tr.appendChild(valueCell);
    const actionCell = el("td");
    const apply = el("button", "button button--small");
    apply.type = "button";
    apply.textContent = "Apply local value";
    apply.addEventListener("click", () => {
      if (def.kind === "boolean") ctx.onSetOverride?.(channel, input.checked);
      else {
        const parsed = Number(input.value);
        if (input.value.trim() === "" || !Number.isFinite(parsed)) {
          status.textContent = `${channel}: enter a finite number or leave the field empty to clear it.`;
          input.setAttribute("aria-invalid", "true");
          return;
        }
        if (def.kind === "count" && !Number.isInteger(parsed)) {
          status.textContent = `${channel}: a pulse count must be a whole number.`;
          input.setAttribute("aria-invalid", "true");
          return;
        }
        input.removeAttribute("aria-invalid");
        ctx.onSetOverride?.(channel, parsed);
      }
      status.textContent = `${channel}: local synthetic value applied in this session only.`;
    });
    actionCell.appendChild(apply);
    if (typeof ctx.overrides?.[channel] !== "undefined") {
      const clear = el("button", "button button--small");
      clear.type = "button";
      clear.textContent = "Clear";
      clear.addEventListener("click", () => ctx.onSetOverride?.(channel, null));
      actionCell.appendChild(clear);
    }
    tr.appendChild(actionCell);
    editorBody.appendChild(tr);
  }
  editorNode.appendChild(editorBody);
  editorTable.appendChild(editorNode);
  editor.appendChild(editorTable);
  const reset = el("button", "button");
  reset.type = "button";
  reset.textContent = "Reset all local inputs";
  reset.addEventListener("click", () => ctx.onResetOverrides?.());
  editor.appendChild(reset);
  body.appendChild(editor);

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
  container.appendChild(capabilityDisclosure("sensors"));

  container.appendChild(provenanceFooter(snapshot));
}
