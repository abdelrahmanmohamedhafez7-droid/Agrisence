/**
 * Small, accessible DOM builders.
 *
 * Everything is built with createElement and textContent: fixture strings are
 * data, not markup, and must never be interpolated into HTML.
 */

export function el(tag, className = null, text = null) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== null && text !== undefined) node.textContent = String(text);
  return node;
}

export function clear(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
  return node;
}

const STATUS_ICONS = Object.freeze({
  healthy: "✓",
  warning: "!",
  fault: "✕",
  unknown: "?",
  offline: "◌",
  synthetic: "◇"
});

/**
 * A status badge always renders a visible text label and an icon glyph, so the
 * state survives colour-blindness and forced-colours rendering.
 */
export function badge(kind, label) {
  const node = el("span", `badge badge--${kind}`);
  const icon = el("span", "badge__icon", STATUS_ICONS[kind] ?? "•");
  icon.setAttribute("aria-hidden", "true");
  node.appendChild(icon);
  node.appendChild(el("span", null, label ?? kind));
  return node;
}

export const STATES = Object.freeze({
  LOADING: "loading",
  EMPTY: "empty",
  ERROR: "error",
  DEGRADED: "degraded",
  UNAVAILABLE: "unavailable",
  STALE: "stale"
});

const ICONS = Object.freeze({
  loading: "◌",
  empty: "∅",
  error: "✕",
  degraded: "!",
  unavailable: "⊘",
  stale: "◷"
});

/** One component for loading / empty / error / degraded / unavailable. */
export function stateCard({ state, title, detail }) {
  const wrapper = el("div", `state-card state-card--${state}`);
  wrapper.appendChild(el("span", "state-card__icon", ICONS[state] ?? "•"));
  wrapper.appendChild(el("p", "state-card__title", title));
  if (detail) wrapper.appendChild(el("p", "state-card__detail", detail));
  return wrapper;
}

export function syntheticBanner(text) {
  const node = el("div", "synthetic-banner");
  node.appendChild(el("span", null, "SYNTHETIC"));
  node.appendChild(el("span", null, text ?? "Values in this view are fixtures, not measurements."));
  return node;
}

export function callout(kind, title, body) {
  const node = el("div", `callout callout--${kind}`);
  if (title) node.appendChild(el("p", "callout__title", title));
  if (body) node.appendChild(el("p", null, body));
  return node;
}

export function metric(label, value, unit, noteText = null) {
  const node = el("div", "metric");
  node.appendChild(el("p", "metric__label", label));
  const valueNode = el("p", "metric__value", value);
  if (unit) valueNode.appendChild(el("span", "metric__unit", ` ${unit}`));
  node.appendChild(valueNode);
  if (noteText) node.appendChild(el("p", "metric__note", noteText));
  return node;
}

/**
 * Renders a table. `rows` is an array of arrays of cell specifications:
 * either a string, or {text, missing, badge:{kind,label}}.
 */
export function table(headers, rows, caption = null) {
  const wrap = el("div", "table-wrap");
  const tableNode = el("table");
  if (caption) tableNode.appendChild(el("caption", null, caption));
  const thead = el("thead");
  const headRow = el("tr");
  for (const header of headers) headRow.appendChild(el("th", null, header));
  thead.appendChild(headRow);
  tableNode.appendChild(thead);
  const tbody = el("tbody");
  for (const row of rows) {
    const tr = el("tr");
    for (const cell of row) {
      const td = el("td");
      if (typeof cell === "string" || typeof cell === "number") {
        td.textContent = cell;
      } else if (cell && typeof cell === "object") {
        if (cell.badge) td.appendChild(badge(cell.badge.kind, cell.badge.label));
        if (cell.text !== undefined && cell.text !== null) td.appendChild(document.createTextNode(String(cell.text)));
        if (cell.missing) td.dataset.missing = "true";
      }
      tr.appendChild(td);
    }
    tbody.appendChild(tr);
  }
  tableNode.appendChild(tbody);
  wrap.appendChild(tableNode);
  return wrap;
}

export function kvList(pairs) {
  const dl = el("dl", "definition");
  for (const [term, value] of pairs) {
    dl.appendChild(el("dt", null, term));
    dl.appendChild(el("dd", null, value ?? "—"));
  }
  return dl;
}

export function timelineList(entries, ordered = null) {
  const list = el("ol", "timeline");
  const orderedEntries = ordered?.entries ?? entries;
  for (const entry of orderedEntries) {
    const item = el("li", "timeline__item");
    item.dataset.provenance = entry.provenance ?? "synthetic";
    item.appendChild(el("span", "timeline__time", entry.at ?? ""));
    const body = el("div", "timeline__body");
    body.appendChild(el("p", null, entry.label ?? entry.kind ?? ""));
    if (entry.kind) body.appendChild(el("span", "chip", entry.kind));
    item.appendChild(body);
    list.appendChild(item);
  }
  return list;
}

/**
 * A minimal SVG sparkline that keeps gaps: null values become a hatched gap
 * segment rather than a zero, so an absent reading cannot be read as a drop.
 */
export function sparkline(values, { width = 320, height = 64, unit = "" } = {}) {
  const safe = Array.isArray(values) ? values : [];
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "sparkline");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("role", "img");
  const present = safe.filter((v) => v !== null && v !== undefined && Number.isFinite(v));
  const label = present.length
    ? `Sparkline of ${present.length} available reading(s)${unit ? ` in ${unit}` : ""} with ${safe.length - present.length} gap(s).`
    : "Sparkline with no available readings.";
  svg.setAttribute("aria-label", label);
  if (!present.length) return svg;
  const min = Math.min(...present);
  const max = Math.max(...present);
  const span = max - min || 1;
  const step = safe.length > 1 ? width / (safe.length - 1) : width;
  const yFor = (v) => height - 8 - ((v - min) / span) * (height - 16);
  let gapStart = null;
  let path = "";
  safe.forEach((value, index) => {
    const x = index * step;
    if (value === null || value === undefined || !Number.isFinite(value)) {
      if (gapStart === null) gapStart = x;
      return;
    }
    if (gapStart !== null) {
      const gap = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      gap.setAttribute("class", "sparkline__gap");
      gap.setAttribute("x", String(gapStart));
      gap.setAttribute("y", "0");
      gap.setAttribute("width", String(Math.max(step, x - gapStart)));
      gap.setAttribute("height", String(height));
      svg.appendChild(gap);
      gapStart = null;
    }
    path += `${path ? " L" : "M"}${x.toFixed(1)} ${yFor(value).toFixed(1)}`;
  });
  if (gapStart !== null) {
    const gap = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    gap.setAttribute("class", "sparkline__gap");
    gap.setAttribute("x", String(gapStart));
    gap.setAttribute("y", "0");
    gap.setAttribute("width", String(Math.max(step, width - gapStart)));
    gap.setAttribute("height", String(height));
    svg.appendChild(gap);
  }
  const line = document.createElementNS("http://www.w3.org/2000/svg", "path");
  line.setAttribute("d", path);
  line.setAttribute("fill", "none");
  line.setAttribute("stroke", "currentColor");
  line.setAttribute("stroke-width", "2");
  line.setAttribute("stroke-linejoin", "round");
  svg.appendChild(line);
  return svg;
}
