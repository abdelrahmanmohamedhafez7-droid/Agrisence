/**
 * MOCK source adapter.
 *
 * Returns the deterministic fixture bundle assembled in src/fixtures. It has no
 * network code path at all: `fetch` is never called, and no value can be
 * attributed to a device, a database or a scientific measurement.
 */
import { SCENARIOS, scenarioList } from "../fixtures/scenarios.js";
import { nominalReadings, edgeCaseReadings, FIXTURE_AS_OF, FIXTURE_TIMESTAMP } from "../fixtures/channels.js";
import { IRRIGATION_FIXTURES, WINDOW_PAIR_FIXTURES, CAMERA_FIXTURES, ALERT_FIXTURES, RECOVERY_FIXTURE } from "../fixtures/operations.js";
import { JOURNEY_IDS } from "../domain/journeys.js";
import { CHANNEL_IDS } from "../domain/channels.js";

const REGISTRY = Object.freeze({
  crops: Object.freeze([
    { id: "tomato", label: "Tomato", trainedModel: true },
    { id: "cucumber", label: "Cucumber", trainedModel: true }
  ]),
  components: Object.freeze([
    { id: "rule-registry", version: "3.2.1", note: "Static fixture; no live registry query." },
    { id: "rule5-guidance", version: "1.4.0", note: "Advisory only; never authorises treatment." },
    { id: "crop-model-router", version: "2.0.0", note: "Presence reported; no compatibility verdict is claimed." }
  ]),
  ruleFamilies: Object.freeze(["R1", "R2", "R3", "R4", "R5"].map((id) => Object.freeze({
    id,
    description: "Rule family referenced by the workflow graph; its logic is not duplicated in this shell.",
    execution: "not_performed"
  }))),
  profiles: Object.freeze(["MOCK"])
});

export const MOCK_BUNDLE_ID = "agrisense-mock-bundle-v1";

export class MockSource {
  constructor() {
    this.bundleId = MOCK_BUNDLE_ID;
    this.asOf = FIXTURE_AS_OF;
    this.provenance = "synthetic";
  }

  getSnapshot() {
    return Object.freeze({
      source: "MOCK",
      bundleId: this.bundleId,
      asOf: this.asOf,
      provenance: this.provenance,
      networkCalls: 0,
      journeys: scenarioList().map((s) => ({
        id: s.journeyId,
        label: s.summary,
        environment: s.environment,
        intent: s.intent,
        actuation: s.actuation,
        fixtureId: s.id
      })),
      registry: REGISTRY,
      nominalReadings: nominalReadings(),
      edgeCaseReadings: edgeCaseReadings(),
      irrigation: IRRIGATION_FIXTURES,
      windowPairs: WINDOW_PAIR_FIXTURES,
      camera: CAMERA_FIXTURES,
      alerts: ALERT_FIXTURES,
      recovery: RECOVERY_FIXTURE,
      channelIds: CHANNEL_IDS,
      journeyIds: JOURNEY_IDS
    });
  }

  getSnapshotFor(journeyId) {
    const scenario = SCENARIOS.find((s) => s.journeyId === journeyId);
    if (!scenario) throw new Error(`no fixture for journey ${journeyId}`);
    return scenario;
  }

  getScenario(id) {
    return SCENARIOS.find((s) => s.id === id) ?? null;
  }

  /** Explicitly states that this source cannot produce a real reading. */
  assertNotReal() {
    return "synthetic";
  }
}

export function createMockSource() {
  return new MockSource();
}
