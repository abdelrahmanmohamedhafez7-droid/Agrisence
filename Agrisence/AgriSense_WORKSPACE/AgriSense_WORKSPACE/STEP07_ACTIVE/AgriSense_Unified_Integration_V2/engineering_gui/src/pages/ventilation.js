/** Ventilation A & B: two independent identities, never one combined verdict. */
import { badge, callout, table, el } from "../components/status.js";
import { VENT_WINDOW_STATES, VENT_WINDOW_LABELS } from "../domain/states.js";
import { summariseWindowPair } from "../fixtures/operations.js";
import { pageHeader, provenanceFooter, dataSourceLine, section, capabilityDisclosure } from "./common.js";

const OUTCOME_BADGE = Object.freeze({
  success: ["healthy", "Confirmed"],
  fault: ["fault", "Fault"],
  blocked: ["warning", "Blocked"],
  partial: ["warning", "Partial"],
  conflict: ["unknown", "Conflicting"],
  unknown: ["unknown", "Unknown"]
});

export function renderVentilation(container, ctx) {
  const pairs = ctx.snapshot?.windowPairs ?? {};
  const variant = ctx.windowVariant && pairs[ctx.windowVariant] ? ctx.windowVariant : "both_nominal";
  const windows = ctx.windows ?? pairs[variant] ?? [];
  const summary = summariseWindowPair(windows);
  container.appendChild(pageHeader(ctx.t("page.ventilation.title"),
    "Windows A and B are separate resources with separate identities, states and histories. A failure in one is never averaged into a combined success.", {
      status: badge(summary.faults > 0 ? "fault" : summary.successes === windows.length ? "healthy" : "warning", ctx.t("label.unknown"))
    }));

  const body = document.createElement("div");
  body.className = "page__body";
  const combinedSuccess = windows.length > 0 && summary.successes === windows.length && summary.faults === 0 && summary.unknowns === 0 && summary.conflicts === 0;
  body.dataset.combinedSuccess = String(combinedSuccess);
  container.dataset.combinedSuccess = String(combinedSuccess);
  body.appendChild(dataSourceLine(ctx.snapshot?.source ?? ctx.profileId ?? "MOCK", ctx.profileId ?? "MOCK"));
  body.appendChild(callout("warning", "No open-field ventilation", "This shell exposes no open-field greenhouse ventilation control. The fixtures describe window identities only; nothing is commanded."));

  const variantBar = document.createElement("div");
  variantBar.className = "sensor-filters";
  for (const key of Object.keys(pairs)) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "button button--small";
    button.textContent = `${key.replaceAll("_", " ")} · ${summariseWindowPair(pairs[key]).outcomes.join(" / ")}`;
    button.setAttribute("aria-pressed", String(variant === key));
    button.addEventListener("click", () => ctx.onWindowVariant?.(key));
    variantBar.appendChild(button);
  }
  body.appendChild(variantBar);

  const grid = document.createElement("div");
  grid.className = "window-grid";
  for (const window of windows) {
    const card = document.createElement("article");
    card.className = "window";
    card.dataset.outcome = window.outcome;
    card.appendChild(el("p", "window__identity", `${window.id} · ${window.label}`));
    card.appendChild(el("p", "window__state", VENT_WINDOW_LABELS[window.state] ?? window.state));
    card.appendChild(badge(OUTCOME_BADGE[window.outcome]?.[0] ?? "unknown", OUTCOME_BADGE[window.outcome]?.[1] ?? window.outcome));
    const position = window.position ?? { kind: "unconfirmed", note: "No position reported." };
    const positionLabel = position.kind === "reported" ? `reported ${position.value}`
      : position.kind === "stale" ? "stale report — not current"
        : position.kind === "conflicting" ? "conflicting reports — none asserted"
          : "unconfirmed";
    card.appendChild(table(["Attribute", "Value"], [
      ["operation", window.operationId ?? "—"],
      ["desired state", window.desiredState ?? "—"],
      ["reported state", VENT_WINDOW_LABELS[window.state] ?? window.state],
      ["position", `${positionLabel} · ${position.note ?? ""}`]
    ]));
    const history = document.createElement("ul");
    history.className = "window__history";
    for (const step of window.history) {
      const item = document.createElement("li");
      item.appendChild(el("span", null, `${VENT_WINDOW_LABELS[step.state] ?? step.state} · ${step.at}`));
      item.appendChild(el("span", null, step.detail));
      history.appendChild(item);
    }
    card.appendChild(history);
    grid.appendChild(card);
  }
  body.appendChild(grid);

  const pair = section("Pair summary", "counts only — no aggregate success");
  pair.appendChild(table(["Measure", "Value"], [
    ["windows reported", String(windows.length)],
    ["confirmed successes", String(summary.successes)],
    ["faults or blocks", String(summary.faults)],
    ["unknown", String(summary.unknowns)],
    ["conflicting", String(summary.conflicts ?? 0)],
    ["combined success asserted", String(combinedSuccess)]
  ]));
  pair.appendChild(callout("fault", "No aggregate success", "If either window is not confirmed, the pair is not reported as successful. There is no averaging, no “1 of 2 ok” headline and no fallback to a single-window verdict."));
  body.appendChild(pair);

  const states = section("State vocabulary", "closed list");
  states.appendChild(table(["State", "Meaning in this shell"], VENT_WINDOW_STATES.map((state) => [state, VENT_WINDOW_LABELS[state]])));
  body.appendChild(states);

  container.appendChild(body);
  container.appendChild(capabilityDisclosure("ventilation"));

  container.appendChild(provenanceFooter(ctx.snapshot));
}
