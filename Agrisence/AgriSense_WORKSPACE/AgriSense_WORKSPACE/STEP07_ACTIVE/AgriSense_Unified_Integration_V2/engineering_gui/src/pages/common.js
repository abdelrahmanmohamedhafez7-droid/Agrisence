/**
 * Shared page furniture: headings, section labels, provenance footers.
 * Pages use these helpers so every destination states its data source in the
 * same place and the same words.
 */
import { el, callout, table, badge } from "../components/status.js";
import { capabilitiesFor, STATUS } from "../api/capabilities.js";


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
    line.textContent = "Data source: no profile is selected, so this view refuses to present any value.";
  }
  return line;
}

/**
 * Every page states, in the page itself, which of its controls reach the backend and
 * which do not. The list comes from the capability catalogue rather than from the page,
 * so a control cannot be added without a declared boundary, and a declared boundary
 * cannot exist without an entry here.
 */
export function capabilityDisclosure(pageId) {
  const items = capabilitiesFor(pageId);
  const card = section("Backend actions on this page",
    `${items.length} declared ${items.length === 1 ? "capability" : "capabilities"} · nothing else on this page leaves the browser`);
  card.dataset.capabilityPage = pageId;

  const implemented = items.filter((item) => item.status === STATUS.IMPLEMENTED);
  const unavailable = items.filter((item) => item.status !== STATUS.IMPLEMENTED);
  const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
  card.appendChild(el("p", "small muted",
    `${plural(implemented.length, "capability reaches", "capabilities reach")} the service when the profile allows it; ${plural(unavailable.length, "is", "are")} unavailable here with a stated reason. Read-only views never write, and nothing is claimed without a boundary behind it.`));

  card.appendChild(table(["Capability", "State", "Boundary or reason"], items.map((item) => {
    const state = item.status !== STATUS.IMPLEMENTED ? item.status
      : item.route?.path?.includes("/__gui/") ? "local" : item.route ? "live" : "browser-only";
    const boundary = item.route
      ? `${item.route.method} ${item.route.path}${item.reason ? ` — ${item.reason}` : ""}`
      : item.reason ?? "generated in this browser from the values on screen; no request is made";
    return [item.label, state, boundary];
  })));

  if (unavailable.length) {
    const reasons = document.createElement("ul");
    reasons.className = "stack small";
    for (const item of unavailable) {
      const li = document.createElement("li");
      li.textContent = `${item.label}: ${item.reason}`;
      li.dataset.capabilityId = item.id;
      reasons.appendChild(li);
    }
    card.appendChild(reasons);
  }
  return card;
}
