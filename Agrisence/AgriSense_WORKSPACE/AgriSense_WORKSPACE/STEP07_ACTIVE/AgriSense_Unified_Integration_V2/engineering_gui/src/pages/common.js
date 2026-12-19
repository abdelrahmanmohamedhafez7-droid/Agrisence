/**
 * Shared page furniture: headings, section labels, provenance footers.
 * Pages use these helpers so every destination states its data source in the
 * same place and the same words.
 */
import { el, callout } from "../components/status.js";


export function section(title, subtitle = null) {
  const wrapper = document.createElement("section");
  wrapper.className = "card";
  const header = document.createElement("div");
  header.className = "card__header";
  const heading = document.createElement("h2");
  heading.className = "card__title";
  heading.textContent = title;
  header.appendChild(heading);
  if (subtitle) header.appendChild(el("span", "card__meta", subtitle));
  wrapper.appendChild(header);
  return wrapper;
}

export function note(text, kind = null) {
  if (kind) return callout(kind, null, text);
  const paragraph = document.createElement("p");
  paragraph.className = "muted small";
  paragraph.textContent = text;
  return paragraph;
}

export function pageHeader(title, purpose, { status = null } = {}) {
  const header = document.createElement("header");
  header.className = "page__header";
  const heading = document.createElement("h1");
  heading.textContent = title;
  header.appendChild(heading);
  const purposeNode = document.createElement("p");
  purposeNode.className = "page__purpose";
  purposeNode.textContent = purpose;
  header.appendChild(purposeNode);
  if (status) {
    const row = document.createElement("div");
    row.className = "alert__meta";
    row.appendChild(status);
    header.appendChild(row);
  }
  return header;
}

export function provenanceFooter(snapshot) {
  const footer = document.createElement("p");
  footer.className = "small muted";
  const bits = [snapshot?.source ?? "MOCK", `bundle ${snapshot?.bundleId ?? "unknown"}`, `as-of ${snapshot?.asOf ?? "—"}`, `provenance ${snapshot?.provenance ?? "synthetic"}`];
  footer.textContent = `Source: ${bits.join(" · ")}`;
  return footer;
}

export function dataSourceLine(source, profile) {
  const line = document.createElement("p");
  line.className = "small muted";
  if (profile === "MOCK") {
    line.textContent = "Data source: local deterministic fixtures. No network request is made.";
  } else if (profile === "SIMULATION") {
    line.textContent = "Data source: the actual integrated backend in an isolated simulation allocation. Values are the backend's; inputs are declared synthetic.";
  } else if (profile === "HARDWARE_MONITORING") {
    line.textContent = "Data source: the actual integrated backend, read-only. Requires genuine enrolled hardware and live device data.";
  } else {
    line.textContent = "Data source: private loopback test backend (disabled in this build).";
  }
  return line;
}
