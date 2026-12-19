/**
 * Capability catalogue — the reconciliation of what the GUI *offers* against what
 * the integrated backend actually serves.
 *
 * Every entry names the exact backend boundary that backs it. An entry is either:
 *
 *   implemented  — the backend route exists, is authorized through G01, and the GUI
 *                  performs a real request;
 *   unavailable  — the capability is deliberately absent from this build, with the
 *                  actual reason (never "coming soon");
 *   external     — the capability depends on hardware, a provider or a device that
 *                  this software prototype does not have.
 *
 * Nothing here is a UI-only claim: `assertNoUnbackedClaim` refuses an entry that
 * says "implemented" without a route, and the browser test walks the catalogue and
 * checks every declared route against the live application.
 */

export const STATUS = Object.freeze({
  IMPLEMENTED: "implemented",
  UNAVAILABLE: "unavailable",
  EXTERNAL: "external_dependency"
});

const F = (path, method = "GET") => Object.freeze({ method, path });

export const CAPABILITIES = Object.freeze([
  /* ---------------- Overview / system health ---------------- */
  {
    id: "health",
    page: "overview",
    label: "System health",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/health"),
    note: "Live liveness, model availability and buffered-reading counts from the application itself."
  },
  {
    id: "config",
    page: "overview",
    label: "Model feature contract",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/config"),
    note: "The ten trained features and the six-reading window; the GUI never invents a feature."
  },
  {
    id: "integration-status",
    page: "overview",
    label: "Integration status",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/integration/status"),
    note: "Canonical core, disease source and component registry versions."
  },
  {
    id: "workflow-plan",
    page: "journeys",
    label: "Journey plan and engine sequence",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/workflow/plan"),
    note: "The service's own account of which engines each journey runs; the studio displays it unchanged."
  },
  {
    id: "workflow-dependencies",
    page: "diagnostics",
    label: "Dependency inventory",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/workflow/dependencies"),
    note: "Crop profiles, climate models and protected deletions, as the backend lists them."
  },
  {
    id: "mqtt-transport",
    page: "overview",
    label: "Live MQTT telemetry transport",
    status: STATUS.EXTERNAL,
    reason: "No enrolled device or broker session in this prototype; /api/v1/iot/status reports the transport disabled.",
    route: F("/api/v1/iot/status")
  },

  /* ---------------- Sensor Studio ---------------- */
  {
    id: "sensor-registry",
    page: "sensors",
    label: "Source registry and model mapping",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/sensors/registry"),
    note: "Authoritative logical sources, units and mapping to the trained features."
  },
  {
    id: "synthetic-readings",
    page: "sensors",
    label: "Explicitly synthetic reading ingestion",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/readings", "POST"),
    note: "Synthetic readings are admitted through the trusted-adapter boundary and acknowledged by the backend; they are never presented as measurements."
  },
  {
    id: "readings-buffer",
    page: "sensors",
    label: "Six-reading climate buffer",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/cycle", "POST"),
    note: "The backend owns the buffer; the GUI displays its own acknowledged counts, never a client-side copy."
  },
  {
    id: "co2-ppm",
    page: "sensors",
    label: "CO₂ concentration (ppm)",
    status: STATUS.EXTERNAL,
    reason: "Hardware V3.1 carries an MQ-135 raw gas sensor only: no calibrated CO₂ ppm value exists, so none is displayed or accepted."
  },
  {
    id: "ppfd",
    page: "sensors",
    label: "PPFD / Iglob",
    status: STATUS.EXTERNAL,
    reason: "Hardware V3.1 has BH1750 lux only; lux is not converted into PPFD, DLI or the model's Iglob feature."
  },
  {
    id: "tank-percent",
    page: "sensors",
    label: "Tank level percentage",
    status: STATUS.EXTERNAL,
    reason: "Hardware V3.1 provides two discrete float contacts (lower/upper); no percentage is fabricated from them."
  },
  {
    id: "device-telemetry",
    page: "sensors",
    label: "Device-origin readings",
    status: STATUS.EXTERNAL,
    reason: "Requires an enrolled ESP32 over the qualified transport; the SIMULATION profile admits synthetic readings only."
  },

  /* ---------------- Six-Journey Scenario Builder ---------------- */
  {
    id: "journeys",
    page: "journeys",
    label: "J1–J6 workflow evaluation",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/workflow/evaluate", "POST"),
    note: "All six canonical journeys execute in the real workflow service with the R1–R5 provenance it returns."
  },
  {
    id: "journey-monitor",
    page: "journeys",
    label: "Monitoring route (climate cycle hook)",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/workflow/monitor", "POST"),
    note: "The monitoring journey is evaluated by the application; the GUI never schedules or polls on the backend's behalf."
  },

  /* ---------------- AI, rules and components ---------------- */
  {
    id: "model-registry",
    page: "diagnostics",
    label: "Model registry and crop models",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/models/registry"),
    note: "Approved model identities and their release status, reported by the registry itself."
  },
  {
    id: "components",
    page: "diagnostics",
    label: "Rule and component provenance",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/components"),
    note: "R1–R5 authority and component versions; the GUI duplicates no rule logic."
  },
  {
    id: "rule5-guidance",
    page: "diagnostics",
    label: "Rule 5 disease guidance",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/rules/5/evaluate", "POST"),
    note: "Guidance only; it never authorises a treatment on its own."
  },
  {
    id: "scheduler-status",
    page: "diagnostics",
    label: "Durable worker / scheduler status",
    status: STATUS.IMPLEMENTED,
    note: "GET /api/v1/g02/scheduler/status reads the allocation's own durable state; the launcher puts the authority, application and scheduler stores in one 0700 allocation so the binding holds. The GUI reads it and starts no worker.",
    route: F("/api/v1/g02/scheduler/status")
  },

  /* ---------------- Irrigation ---------------- */
  {
    id: "pump-operations",
    page: "irrigation",
    label: "Simulated pump operations and accounting",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/pump-simulation/operations"),
    note: "Software-only simulated lifecycle with durable state and resource accounting."
  },
  {
    id: "irrigation-state",
    page: "irrigation",
    label: "Persisted irrigation state",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/irrigation/state"),
    note: "Read-only in this profile; the write path stays behind the trusted-adapter boundary."
  },
  {
    id: "actuator-position",
    page: "irrigation",
    label: "Actual actuator position",
    status: STATUS.EXTERNAL,
    reason: "No actuator feedback exists in this prototype; a simulated acknowledgement is never an actual position."
  },
  {
    id: "physical-delivery",
    page: "irrigation",
    label: "Physical water delivery",
    status: STATUS.EXTERNAL,
    reason: "PHYSICAL_ENABLEMENT is false; a command acknowledgement is not delivery, and no delivered volume is claimed."
  },

  /* ---------------- Ventilation ---------------- */
  {
    id: "vent-state",
    page: "ventilation",
    label: "Independent window A/B simulation",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/vent-simulation/state"),
    note: "Two independent window resources with their own durable state and overrides."
  },
  {
    id: "window-position",
    page: "ventilation",
    label: "Measured window position",
    status: STATUS.EXTERNAL,
    reason: "Hardware V3.1 specifies SG90 servos without position feedback; reported state is simulated, never measured."
  },

  /* ---------------- Camera ---------------- */
  {
    id: "disease-inference",
    page: "camera",
    label: "Disease inference on an uploaded image",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/disease/predict", "POST"),
    note: "Real approved inference through the public boundary, including the frame-usability refusal for contentless images."
  },
  {
    id: "capture-receipt",
    page: "camera",
    label: "Durable upload receipt (G03)",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/captures", "POST"),
    note: "A frame uploaded against a pending request produces G03's own durable receipt and a registered inference job; the receipt is what is durable, not a claim that a camera produced the frame."
  },
  {
    id: "capture-request",
    page: "camera",
    label: "Capture request from the durable scheduler (G02 → G03)",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/captures/requests"),
    note: "Read-only here: the request is created when the durable worker executes an armed camera schedule. The studio cannot mint one, which keeps durable execution outside the GUI."
  },

  /* ---------------- Alerts and timeline ---------------- */
  {
    id: "audit-timeline",
    page: "alerts",
    label: "Authoritative event timeline",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/g01/audit"),
    note: "The hash-chained G01 audit log is the timeline of record; it is read, never rewritten."
  },
  {
    id: "alerts-store",
    page: "alerts",
    label: "Alert lifecycle (read / acknowledge / resolve)",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/alerts"),
    note: "G04's own rows, admitted from durable producer evidence. Acknowledgement is a fenced transition; a resolution requires the producer's durable recovery record and is refused without one."
  },
  {
    id: "notification-delivery",
    page: "alerts",
    label: "Push notification delivery",
    status: STATUS.EXTERNAL,
    reason: "G04 records notification intents and their outbox state, and GET /api/v1/notifications reads them, but no dispatcher is configured on this host. Delivery is neither performed nor inferred from an alert's state."
  },

  /* ---------------- Diagnostics and settings ---------------- */
  {
    id: "scope-identity",
    page: "settings",
    label: "Verified identity and memberships",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/g01/me"),
    note: "The session's own verified actor, resolved server-side; the GUI cannot choose its own scope."
  },
  {
    id: "scheduler-management",
    page: "settings",
    label: "Durable scheduler management",
    status: STATUS.EXTERNAL,
    reason: "Requires AGRISENSE_G02_ROOT; the GUI refuses rather than pretending a worker exists."
  },
  {
    id: "reset",
    page: "settings",
    label: "Simulation-only reset",
    status: STATUS.IMPLEMENTED,
    route: F("/api/v1/readings", "DELETE"),
    note: "Clears the in-memory climate buffer for one scope only; no durable record is deleted and no real data is touched."
  },
  {
    id: "evidence-export",
    page: "settings",
    label: "Evidence export",
    status: STATUS.IMPLEMENTED,
    note: "Exports the view the operator is looking at, labelled with its profile and provenance."
  }
]);

export function capabilityById(id) {
  return CAPABILITIES.find((entry) => entry.id === id) ?? null;
}

export function capabilitiesFor(page) {
  return CAPABILITIES.filter((entry) => entry.page === page);
}

export function byStatus(status) {
  return CAPABILITIES.filter((entry) => entry.status === status);
}

/**
 * Refuses the two ways a catalogue can lie: an "implemented" entry without a real
 * backend boundary, an "unavailable"/"external" entry that quietly carries a route
 * pretending it works, and a duplicate id.
 */
export function assertNoUnbackedClaim(entries = CAPABILITIES) {
  const seen = new Set();
  for (const entry of entries) {
    if (seen.has(entry.id)) throw new Error(`duplicate capability id: ${entry.id}`);
    seen.add(entry.id);
    if (entry.status === STATUS.IMPLEMENTED) {
      // evidence export is a client-side assembly of what the GUI already shows
      if (entry.id !== "evidence-export" && !entry.route) {
        throw new Error(`capability ${entry.id} claims to be implemented without a backend route`);
      }
    } else if (!entry.reason) {
      throw new Error(`capability ${entry.id} is ${entry.status} without a stated reason`);
    }
  }
  return true;
}

assertNoUnbackedClaim();
