/**
 * Page registry. Each entry owns its render function and states which fixture
 * domain it reads, so navigation can be checked against the documented page
 * contract.
 */

import { renderOverview } from "./overview.js";
import { renderSensors } from "./sensors.js";
import { renderJourneys } from "./journeys.js";
import { renderDiagnostics } from "./diagnostics.js";
import { renderIrrigation } from "./irrigation.js";
import { renderVentilation } from "./ventilation.js";
import { renderCamera } from "./camera.js";
import { renderAlerts } from "./alerts.js";
import { renderSettings } from "./settings.js";

export const PAGE_RENDERERS = Object.freeze({
  overview: renderOverview,
  sensors: renderSensors,
  journeys: renderJourneys,
  diagnostics: renderDiagnostics,
  irrigation: renderIrrigation,
  ventilation: renderVentilation,
  camera: renderCamera,
  alerts: renderAlerts,
  settings: renderSettings
});

export const PAGE_ORDER = Object.freeze(["overview", "sensors", "journeys", "diagnostics", "irrigation", "ventilation", "camera", "alerts", "settings"]);

export function rendererFor(pageId) {
  return PAGE_RENDERERS[pageId] ?? null;
}

export function pageIds() {
  return [...PAGE_ORDER];
}
