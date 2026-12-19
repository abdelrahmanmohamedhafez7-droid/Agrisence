import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  CANONICAL_REQUEST_SCHEMA,
  JOURNEY_CONTRACTS,
  buildCanonicalContractRecord,
  contractFor
} from "../src/domain/journeyContract.js";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const GUI = path.resolve(HERE, "..");
const DELIVERY = path.resolve(GUI, "..", "docs", "M3", "parallel", "P3-engineering-gui");

let JSDOM = null;
try {
  JSDOM = (await import("jsdom")).JSDOM;
} catch {
  JSDOM = null;
}

const EXPECTED_FIELDS = [
  "environment", "scenario", "crop", "soil", "soil_type", "growing_medium",
  "measurement_methods", "weather", "greenhouse_observations", "stage",
  "run_climate_cycle", "climate_context", "disease_model_version", "weather_source",
  "weather_region", "weather_latitude", "weather_longitude", "farm", "plot", "month",
  "farm_region", "planting_date", "planting_intent", "greenhouse_capability", "irrigation"
];

const EXPECTED_JOURNEYS = [
  "open_field:plant_selected_crop",
  "open_field:recommend_crop",
  "open_field:monitor_existing_crop",
  "greenhouse:plant_selected_crop",
  "greenhouse:recommend_crop",
  "greenhouse:monitor_existing_crop"
];

test("the canonical inventory lists all twenty-five WorkflowRequest fields", () => {
  assert.equal(CANONICAL_REQUEST_SCHEMA.fieldCount, EXPECTED_FIELDS.length);
  assert.deepEqual(CANONICAL_REQUEST_SCHEMA.fields.map((field) => field.name), EXPECTED_FIELDS);
  for (const field of CANONICAL_REQUEST_SCHEMA.fields) {
    assert.equal(typeof field.name, "string");
    assert.equal(typeof field.type, "string");
    assert.equal(typeof field.required, "boolean");
    assert.ok("default" in field, `${field.name} must document a default`);
    assert.ok(field.constraint, `${field.name} must document its constraint`);
    assert.ok(field.journeys, `${field.name} must document journey applicability`);
  }
});

test("required, optional and conditional distinctions are explicit", () => {
  const byName = new Map(CANONICAL_REQUEST_SCHEMA.fields.map((field) => [field.name, field]));
  assert.equal(byName.get("environment").required, true);
  assert.equal(byName.get("scenario").required, true);
  assert.equal(byName.get("crop").required, false, "crop is schema-optional but journey-conditional");
  assert.equal(byName.get("soil").required, false, "soil is schema-optional but required for pre-planting");
  assert.equal(byName.get("stage").default, "\"vegetative\"");
  assert.equal(byName.get("run_climate_cycle").default, false);
  assert.equal(byName.get("measurement_methods").default, "{}");
  assert.match(byName.get("crop").constraint, /plant_selected_crop and monitor_existing_crop/);
  assert.match(byName.get("soil").constraint, /pre-planting/);
});

test("all six canonical journeys are documented with sequences", () => {
  assert.equal(CANONICAL_REQUEST_SCHEMA.journeys.length, 6);
  assert.deepEqual(CANONICAL_REQUEST_SCHEMA.journeys.map((journey) => journey.id), EXPECTED_JOURNEYS);
  for (const journey of CANONICAL_REQUEST_SCHEMA.journeys) {
    assert.ok(journey.sequence.length >= 3);
    assert.ok(journey.required.includes("environment"));
    assert.ok(journey.required.includes("scenario"));
    if (journey.scenario === "recommend_crop") {
      assert.ok(!journey.required.includes("crop"), "recommend_crop must not require a selected crop");
    } else {
      assert.ok(journey.required.includes("crop"), `${journey.id} requires a crop`);
    }
  }
  const openFieldMonitor = CANONICAL_REQUEST_SCHEMA.journeys.find((journey) => journey.id === "open_field:monitor_existing_crop");
  assert.ok(openFieldMonitor.conditional.some((line) => /simulation/.test(line)));
  const greenhouseMonitor = CANONICAL_REQUEST_SCHEMA.journeys.find((journey) => journey.id === "greenhouse:monitor_existing_crop");
  assert.ok(greenhouseMonitor.conditional.some((line) => /six cadenced/.test(line)));
});

test("the canonical source pin is reproducible and immutable", () => {
  assert.equal(CANONICAL_REQUEST_SCHEMA.source.commit, "ad0ee98dfd76346f7e0e341b0558d8a023cf08d3");
  assert.equal(CANONICAL_REQUEST_SCHEMA.source.path, "api/unified_workflow.py");
  for (const journey of CANONICAL_REQUEST_SCHEMA.journeys) {
    assert.equal(journey.id, journey.id.trim());
    assert.ok(journey.components.length > 0);
  }
  assert.equal(contractFor("open_field:plant_selected_crop").canonicalSource.commit, CANONICAL_REQUEST_SCHEMA.source.commit);
  assert.equal(contractFor("unknown:journey"), null);
});

test("the machine-readable record matches the module and both shipped copies", async () => {
  const expected = `${JSON.stringify(buildCanonicalContractRecord(), null, 2)}\n`;
  const moduleCopy = await readFile(path.join(GUI, "src/domain/CANONICAL_JOURNEY_CONTRACT.json"), "utf8");
  assert.equal(moduleCopy, expected);
  let deliveryCopy = null;
  try {
    deliveryCopy = await readFile(path.join(DELIVERY, "CANONICAL_JOURNEY_CONTRACT.json"), "utf8");
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
  }
  if (deliveryCopy !== null) assert.equal(deliveryCopy, expected);
  const parsed = JSON.parse(expected);
  assert.equal(parsed.requestSchema.fieldCount, 25);
  assert.equal(parsed.journeys.length, 6);
});

test("provenance distinctions separate schema, domain and execution claims", () => {
  const record = buildCanonicalContractRecord();
  assert.equal(record.provenance.schemaRequired.includes("schema validator"), true);
  assert.equal(record.provenance.conditionalDomainRequirements.includes("never change schema-required"), true);
  assert.equal(record.provenance.validationVsEligibility.includes("422"), true);
  assert.equal(record.provenance.skippedExecution.includes("not failed"), true);
  assert.equal(record.provenance.fixtureProvenance.includes("not a backend contract"), true);
  assert.equal(record.provenance.mockEditability.includes("actuation"), true);
  for (const field of ["soil", "weather", "climate_context", "irrigation"]) {
    assert.ok(record.provenance.nestedContractScope[field], `${field} states its nested scope`);
    assert.ok(record.provenance.nestedContractScope[field].status, `${field} states a nested-contract status`);
  }
  assert.equal(record.provenance.nestedContractScope.soil.status, "request-level");
  assert.equal(record.provenance.nestedContractScope.weather.status, "payload-level");
  assert.equal(record.provenance.nestedContractScope.climate_context.status, "mutual-exclusion-validated");
  assert.equal(record.provenance.nestedContractScope.irrigation.status, "nested-validation-documented");
});

test("the contract documents no actuation or fabricated inference", () => {
  const record = JSON.stringify(buildCanonicalContractRecord());
  assert.doesNotMatch(record, /pump_command_sent\s*:\s*true/i);
  assert.doesNotMatch(record, /actuation\s*:\s*"(granted|enabled)"/i);
  assert.match(record, /never executes/);
  for (const journey of CANONICAL_REQUEST_SCHEMA.journeys) {
    assert.ok(journey.unavailable.length > 0, `${journey.id} must name unavailable capabilities`);
  }
});

test("fixture matching semantics are unchanged", async () => {
  const { resolveFixtureMatch } = await import("../src/viewState.js");
  assert.equal(resolveFixtureMatch({ crop: { id: "tomato" } }, "").status, "REQUIRED_INPUT_MISSING");
  assert.equal(resolveFixtureMatch({ crop: { id: "tomato" } }, "tomato").status, "MATCHING_FIXTURE_OUTCOME");
  assert.equal(resolveFixtureMatch({ crop: { id: "tomato" } }, "cucumber").status, "NO_CORRESPONDING_FIXTURE_RESULT");
  assert.equal(resolveFixtureMatch({}, "").status, "NO_CROP_CONSTRAINT");
});

test("the journeys page renders the canonical source pin", { skip: JSDOM ? false : "jsdom is not installed" }, async () => {
  const dom = new JSDOM(await readFile(path.join(GUI, "index.html"), "utf8"), { url: "http://127.0.0.1:8080/#/journeys" });
  const { window } = dom;
  globalThis.window = window;
  globalThis.document = window.document;
  Object.defineProperty(globalThis, "navigator", { value: window.navigator, configurable: true });
  globalThis.localStorage = window.localStorage;
  globalThis.HTMLElement = window.HTMLElement;
  globalThis.Node = window.Node;
  globalThis.CustomEvent = window.CustomEvent;
  globalThis.Event = window.Event;
  globalThis.KeyboardEvent = window.KeyboardEvent;
  await import(`../src/main.js?dom=canonical`);
  const text = window.document.querySelector("#page-journeys").textContent;
  assert.match(text, /canonical source pin/);
  assert.match(text, /ad0ee98dfd76346f7e0e341b0558d8a023cf08d3/);
  assert.match(text, /api\/unified_workflow\.py/);
});
