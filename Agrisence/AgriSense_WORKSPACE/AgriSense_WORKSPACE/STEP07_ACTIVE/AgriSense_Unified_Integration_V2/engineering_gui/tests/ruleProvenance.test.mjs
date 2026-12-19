/** R1–R5 provenance must mirror the backend and never fill a gap with a guess. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { RULE_ENGINES, provenanceFromIntegration } from "../src/domain/ruleProvenance.js";

const live = {
  workflow_version: "unified_v1",
  canonical_core: "team_v1.2.4",
  disease_source: "v1.5",
  rules_1_to_4_authority: "team_core",
  scientific_diagnosis_certified: false,
  component_registry: {
    authoritative_core_rules: {
      active: { rule1: "team_v1_2_4", rule2: "rule2_comprehensive_v3", rule3: "team_v1_2_4", rule4: "team_v1_2_4" },
      previous_active: { rule1: null, rule2: "rule2_comprehensive_v2", rule3: null, rule4: null },
      components: {
        rule1: { team_v1_2_4: { version: "team-v1.2.4-patch01", type: "team_builtin_v1" } },
        rule2: { rule2_comprehensive_v3: { version: "rule2-comprehensive-v3.0.0", type: "reviewed_rule_plugin_v1" } },
        rule3: { team_v1_2_4: { version: "team-v1.2.4-patch01", type: "team_builtin_v1" } },
        rule4: { team_v1_2_4: { version: "team-v1.2.4-patch01", type: "team_builtin_v1" } }
      }
    },
    disease_rule5_and_guidance: {
      active: { rule5_guidance: "integrated_v1_6", rule5: "integrated_v1_6" },
      versions: { rule5: { integrated_v1_6: { version: "rule5-v1.6-management-output", type: "builtin_rule_v1", release_status: "expanded_research_advisory_not_specialist_approved" } } }
    },
    specialist_approved: false,
    live_hardware_actuation_enabled: false
  }
};

test("every engine is reported with the identity and version the backend sent", () => {
  const provenance = provenanceFromIntegration(live);
  assert.equal(provenance.rows.length, 5);
  const byId = Object.fromEntries(provenance.rows.map((row) => [row.id, row]));
  assert.equal(byId.R1.identity, "team_v1_2_4");
  assert.equal(byId.R2.version, "rule2-comprehensive-v3.0.0");
  assert.equal(byId.R2.type, "reviewed_rule_plugin_v1");
  assert.equal(byId.R5.identity, "integrated_v1_6");
  assert.equal(byId.R5.approval, "expanded_research_advisory_not_specialist_approved");
  assert.equal(provenance.rollbackAvailable.join(","), "rule2");
  assert.equal(provenance.specialistApproved, false);
  assert.equal(provenance.liveHardwareActuation, false);
});

test("a missing registry is not reported, and no identity is invented", () => {
  assert.equal(provenanceFromIntegration(null), null);
  assert.equal(provenanceFromIntegration({}), null);
  assert.equal(provenanceFromIntegration({ component_registry: null }), null);
});

test("a partially reported registry says 'not reported' instead of guessing", () => {
  const partial = provenanceFromIntegration({ component_registry: { authoritative_core_rules: { active: { rule1: "team_v1_2_4" } } } });
  const r2 = partial.rows.find((row) => row.id === "R2");
  assert.equal(r2.reported, false);
  assert.equal(r2.identity, "not reported by the backend");
  assert.equal(r2.version, "not reported by the backend");
  const r1 = partial.rows.find((row) => row.id === "R1");
  assert.equal(r1.reported, true);
  assert.equal(r1.identity, "team_v1_2_4");
  assert.equal(r1.version, "not reported by the backend");
});

test("the engine catalogue carries no thresholds or rule logic", () => {
  for (const engine of RULE_ENGINES) {
    assert.deepEqual(Object.keys(engine).sort(), ["consumedBy", "id", "key", "role"]);
    assert.equal(/\d+\s*(mm|°C|%|kw|ppm)/i.test(engine.role), false, `${engine.id} embeds a numeric threshold`);
  }
});

test("provenance is a frozen view of backend data", () => {
  const provenance = provenanceFromIntegration(live);
  assert.ok(Object.isFrozen(provenance));
  assert.ok(Object.isFrozen(provenance.rows));
  assert.ok(Object.isFrozen(provenance.rows[0]));
});
