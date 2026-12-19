/** Overview page: what the current profile can and cannot show. */
import { badge, metric, callout, syntheticBanner, stateCard, kvList, timelineList, table, el } from "../components/status.js";
import { pageHeader, provenanceFooter, dataSourceLine, section, capabilityDisclosure } from "./common.js";

export function renderOverview(container, ctx) {
  const { snapshot, state } = ctx;
  container.appendChild(pageHeader(ctx.t("page.overview.title"), "What this shell can and cannot show in the current source profile.", {
    status: badge(state === "degraded" ? "warning" : "synthetic", ctx.t("label.synthetic"))
  }));

  if (state === "unavailable" || state === "error") {
    container.appendChild(stateCard({
      state,
      title: ctx.t(`state.${state}`),
      detail: state === "error" ? ctx.error?.message ?? "Unknown source error." : ctx.t("profile.unavailable.reason")
    }));
    return;
  }

  const body = document.createElement("div");
  body.className = "page__body";
  if ((ctx.profileId ?? "MOCK") === "MOCK") body.appendChild(syntheticBanner(ctx.t("profile.mock.note")));
  body.appendChild(dataSourceLine(snapshot?.source ?? "MOCK", ctx.profileId ?? "MOCK"));

  const grid = document.createElement("div");
  grid.className = "overview__grid";
  grid.appendChild(metric(ctx.t("label.fixture"), String(snapshot?.journeys?.length ?? 0), ctx.t("label.fixture"), "canonical journeys available"));
  grid.appendChild(metric("15", "channels", ctx.t("label.synthetic"), "one typed vocabulary; gaps stay gaps"));
  const networkCalls = snapshot?.networkCalls ?? 0;
  grid.appendChild(metric(String(networkCalls), "network calls", "",
    (ctx.profileId ?? "MOCK") === "MOCK"
      ? "the MOCK profile never performs one"
      : `requests this session made to the backend through the same-origin proxy`));
  grid.appendChild(metric("0", "actuator commands", "",
    "no physical pump, valve or window command exists in any profile; simulation is software-only"));
  body.appendChild(grid);

  const journey = section("Current journey", "selection changes what is displayed, never what is sent");
  const journeyId = ctx.selectedJourney ?? snapshot?.journeys?.[0]?.id ?? "—";
  journey.appendChild(kvList([
    ["selected journey", journeyId],
    ["fixture scenario", ctx.scenario?.id ?? "—"],
    ["actuation", ctx.scenario?.actuation ?? "none"],
    ["request issued by selection", "none"]
  ]));
  if (ctx.scenario?.timeline?.length) {
    journey.appendChild(el("h3", "card__title", "Recent operation records"));
    journey.appendChild(timelineList(ctx.scenario.timeline));
  }
  body.appendChild(journey);

  const limits = section("Explicit limits", "stated so the same text can be quoted in review");
  const list = document.createElement("ul");
  list.className = "stack";
  for (const line of [
    "No measurement is displayed: fixture values and synthetic inputs carry the synthetic marker, and device readings never appear here.",
    "No scientific rule, model or conversion is reimplemented in JavaScript; the services compute and the studio displays.",
    "Inference runs only on an image an operator uploads, through the reviewed boundary, and its verdict is shown unedited — including refusals.",
    "No device, broker, MQTT topic or production endpoint is contacted; the only remote party is this machine's own backend.",
    "Hardware monitoring is unavailable until genuine enrolled hardware exists, and it stays read-only even then."
  ]) {
    const item = document.createElement("li");
    item.textContent = line;
    list.appendChild(item);
  }
  limits.appendChild(list);
  body.appendChild(limits);

  const profileCard = section("Source profile", "the switch in the header changes this");
  const profileText = document.createElement("p");
  profileText.className = "small";
  profileText.textContent = state === "degraded"
    ? "The current fixture set includes a deliberately unsupported model case; the page reports it instead of substituting a model."
    : (ctx.profileId === "SIMULATION"
        ? "SIMULATION: the actual backend serves these pages. Mutations are simulated and durable; no physical command is issued. HARDWARE MONITORING stays unavailable until genuine enrolled hardware exists."
        : (ctx.profileId === "HARDWARE_MONITORING"
            ? "READ-ONLY MONITORING: the backend is read through the same boundaries, and no write is possible from this profile."
            : (ctx.availability?.configured
                ? "MOCK is the fixture profile; SIMULATION is available because the studio proxy holds a verified session."
                : "MOCK is the only available profile: no backend is configured for this studio.")));
  profileCard.appendChild(profileText);
  body.appendChild(profileCard);

  container.appendChild(body);
  // Resilience: what the studio shows when the backend is unreachable, and what it
  // refuses to do about it. The values are the last measured ones, never re-estimated.
  const health = ctx.backend?.health ?? null;
  const iot = ctx.backend?.iot ?? null;
  const resilience = section("Connection and resilience", "measured state, no auto-recovery claims");
  resilience.appendChild(table(["Signal", "Reported value", "What the studio does"], [
    ["Backend reachability", ctx.profileId === "MOCK" ? "not used in MOCK" : (health?.status ?? "unreachable"),
      "A failed request surfaces the transport error and keeps the previous view; the studio never swaps in fixtures."],
    ["Readings buffer", health ? `${health.buffered_readings ?? "?"} buffered · ${health.readings_required ?? "?"} required` : "not reported",
      "The buffer state is the backend's; the studio shows it and can clear it explicitly."],
    ["Models loaded", health ? String(health.models_loaded) : "not reported",
      "Inference availability is read, not assumed."],
    ["Actuation", health ? String(health.actuation_enabled) : "not reported",
      "Even when the backend permits actuation, this build issues no physical command."],
    ["Device transport", iot?.mode ?? "not reported",
      "No MQTT session is enrolled here; the mode is displayed as reported."],
    ["Recovery behaviour", ctx.error ? `last error: ${ctx.error.code ?? "error"}` : "no error this session",
      "Recovery is an explicit refresh. There is no retry loop, no backoff fiction and no silent fallback."]
  ]));
  body.appendChild(resilience);

  container.appendChild(capabilityDisclosure("overview"));

  container.appendChild(provenanceFooter(snapshot));
  if (state === "stale") container.appendChild(callout("warning", ctx.t("state.stale"), "Cached values are shown; freshness is recomputed on reconnect."));
}
