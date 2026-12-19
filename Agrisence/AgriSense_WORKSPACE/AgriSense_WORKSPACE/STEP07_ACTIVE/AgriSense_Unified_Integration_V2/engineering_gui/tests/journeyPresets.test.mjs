/**
 * GC-M4-B05 — J1–J6 presets against the canonical journey contract.
 *
 * The presets are only allowed to carry operator inputs. These controls prove they use
 * the *original* journey ids, that they cannot emit a field the backend validator would
 * reject, and that they refuse to invent an observation the hardware cannot make.
 */
import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

import {
  JOURNEY_PRESETS, GREENHOUSE_CAPABILITY_FIELDS, buildJourneyRequest,
  observationSupport, presetFor
} from "../src/domain/journeyPresets.js";

const contractUrl = new URL("../src/domain/CANONICAL_JOURNEY_CONTRACT.json", import.meta.url);

test("the six presets are exactly the six canonical journeys", async () => {
  const contract = JSON.parse(await readFile(contractUrl, "utf8"));
  const canonical = contract.journeys.map((journey) => journey.id).sort();
  const presets = JOURNEY_PRESETS.map((preset) => preset.id).sort();
  assert.deepEqual(presets, canonical);
  assert.equal(presets.length, 6);
  for (const preset of JOURNEY_PRESETS) {
    const source = contract.journeys.find((journey) => journey.id === preset.id);
    assert.equal(preset.environment, source.environment);
    assert.equal(preset.scenario, source.scenario);
  }
});

test("each preset builds the request the backend actually accepts", () => {
  for (const preset of JOURNEY_PRESETS) {
    const body = buildJourneyRequest(preset.id, { crop: "tomato", farm: "Riverside", plot: "p1" });
    assert.equal(body.environment, preset.environment);
    assert.equal(body.scenario, preset.scenario);
    if (preset.scenario !== "monitor_existing_crop") assert.ok(body.soil, `${preset.id} needs soil`);
    if (preset.requiresGreenhouse) {
      assert.ok(body.greenhouse_capability, `${preset.id} needs the capability block`);
      for (const key of Object.keys(body.greenhouse_capability)) {
        assert.ok(GREENHOUSE_CAPABILITY_FIELDS.includes(key), `${preset.id}: unknown field ${key}`);
      }
    }
    assert.equal(body.run_climate_cycle, undefined, "a preset never asks for the cycle on its own");
  }
});

test("a preset that requires a crop refuses to run without one", () => {
  assert.throws(() => buildJourneyRequest("open_field:plant_selected_crop", {}), /requires a crop/);
  assert.throws(() => buildJourneyRequest("greenhouse:monitor_existing_crop", {}), /requires a crop/);
  assert.doesNotThrow(() => buildJourneyRequest("open_field:recommend_crop", {}));
});

/**
 * F-01 (UX-CP00). The observed defect: the runner supplies a crop for every journey, and
 * the builder attached it unconditionally, so J2 and J5 were refused by the evidence
 * validator with 422 `recommend_crop must not supply a selected crop`. The crop is now
 * attached when and only when `requiresCrop` is true — one rule, both directions.
 */
test("the crop is attached when and only when the journey requires one", () => {
  for (const preset of JOURNEY_PRESETS) {
    const body = buildJourneyRequest(preset.id, { crop: "tomato", farm: "Riverside", plot: "p1" });
    assert.equal("crop" in body, preset.requiresCrop,
      `${preset.id}: crop must be ${preset.requiresCrop ? "present" : "absent"}`);
  }
});

test("a recommendation journey never carries a selected crop, even when one is supplied", () => {
  for (const id of ["open_field:recommend_crop", "greenhouse:recommend_crop"]) {
    assert.equal(presetFor(id).requiresCrop, false);
    for (const crop of ["tomato", "cucumber"]) {
      const body = buildJourneyRequest(id, { crop, farm: "Riverside", plot: "p1" });
      assert.equal("crop" in body, false, `${id} must not carry a crop`);
      assert.equal(body.scenario, "recommend_crop");
    }
  }
});

test("a crop-requiring journey still carries the selected crop", () => {
  const requiring = JOURNEY_PRESETS.filter((preset) => preset.requiresCrop);
  assert.equal(requiring.length, 4);
  for (const preset of requiring) {
    assert.equal(buildJourneyRequest(preset.id, { crop: "cucumber" }).crop, "cucumber");
  }
});

test("an unknown greenhouse field is refused before it reaches the backend", () => {
  assert.throws(
    () => buildJourneyRequest("greenhouse:plant_selected_crop",
      { crop: "tomato", greenhouse: { cooling: true } }),
    /not accepted by the backend/
  );
});

test("CO2 and PPFD are not offered as supported observations", () => {
  const support = observationSupport();
  assert.equal(support.find((entry) => entry.id === "co2_ppm").supported, false);
  assert.equal(support.find((entry) => entry.id === "light_ppfd").supported, false);
  assert.match(support.find((entry) => entry.id === "co2_ppm").reason, /MQ-135/);
  assert.match(support.find((entry) => entry.id === "light_ppfd").reason, /BH1750/);
});

test("a monitoring preset sends only the observations the operator declared", () => {
  const body = buildJourneyRequest("greenhouse:monitor_existing_crop", {
    crop: "tomato",
    observations: { air_temperature_c: 25.1, co2_ppm: null, light_ppfd: null, relative_humidity_pct: 70 }
  });
  assert.deepEqual(body.greenhouse_observations, { air_temperature_c: 25.1, relative_humidity_pct: 70 });
  assert.equal("co2_ppm" in body.greenhouse_observations, false);
  assert.equal("light_ppfd" in body.greenhouse_observations, false);
});

test("the climate cycle is opt-in and never implied", () => {
  const without = buildJourneyRequest("greenhouse:monitor_existing_crop", { crop: "tomato" });
  assert.equal(without.run_climate_cycle, undefined);
  const withCycle = buildJourneyRequest("greenhouse:monitor_existing_crop",
    { crop: "tomato", runClimateCycle: true, climateContext: { window: "A" } });
  assert.equal(withCycle.run_climate_cycle, true);
  assert.deepEqual(withCycle.climate_context, { window: "A" });
});

test("presets resolve by id and refuse an unknown journey", () => {
  assert.equal(presetFor("greenhouse:recommend_crop").scenario, "recommend_crop");
  assert.equal(presetFor("open_field:invented"), null);
  assert.throws(() => buildJourneyRequest("open_field:invented", {}), /unknown journey/);
});
