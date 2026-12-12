# P3-04-R2-R1 — Canonical-contract provenance distinctions

The canonical contract was not rewritten: the twenty-five-field inventory, the
six journey identifiers, the field types and the journey sequences are
unchanged. `src/domain/journeyContract.js` now adds a `provenance` block to the
machine-readable record, and both shipped copies of
`CANONICAL_JOURNEY_CONTRACT.json` were regenerated from the module. The record
grew from 16,106 to 17,887 bytes; the two copies remain byte-identical and the
parity test remains in `tests/canonicalContract.test.mjs`.

The provenance block states:

- `schemaRequired` — `required` reflects the `WorkflowRequest` schema
  validator; a `false` value does not make a field optional for every journey.
- `conditionalDomainRequirements` — journey `requiredInputs` and
  `conditionalRequirements` are domain preconditions and never change
  schema-required status.
- `validationVsEligibility` — request validation (including 422 rejection) is
  distinct from downstream evidence eligibility; an accepted request can still
  produce `awaiting_*` outcomes or skipped components.
- `skippedExecution` — `skippedComponents` names components not executed;
  skipped is not failed and not evaluated.
- `nestedContractScope` — soil is documented at request level, weather as an
  opaque injected payload, `climate_context` by its validated mutual exclusion
  with an independent irrigation block, and irrigation by the validated
  `water_source`/`water_level` exclusivity and simulation double opt-in. No
  nested contract is inferred from fixtures.
- `fixtureProvenance` — fixtures illustrate rendering only and are not a
  backend contract.
- `mockEditability` — MOCK editability is limited to crop and note in the
  journey draft; it does not imply backend writeback, model execution or
  actuation.

The existing test also continues to assert that no actuation grant or fabricated
inference is claimed.
