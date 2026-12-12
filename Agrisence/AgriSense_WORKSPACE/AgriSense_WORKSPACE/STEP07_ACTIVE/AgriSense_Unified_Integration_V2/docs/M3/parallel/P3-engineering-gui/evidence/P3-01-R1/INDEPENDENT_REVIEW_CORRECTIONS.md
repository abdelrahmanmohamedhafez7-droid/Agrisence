# P3-01-R1 — Independent Review Corrections

**Revision subject:** `2be24d273bd4b9d7448af9357d1fd4e32e80ca46`
(published discovery package; tree `2fe14fcdce566b2361c51bf4eea60ead7f72a292`).
**Correction revision:** applied on top of that commit; see `STATUS.json`
`publication` and `STATUS.md` §9.

This record maps each review finding to the artefact changed and the evidence
that the change was made. It does not re-run discovery, does not re-execute the
A4 campaign, and does not claim runtime verification of the backend.

## Accepted findings (not changed)

| Finding | Disposition |
|---|---|
| Published head, tree, linear ancestry, three commits, nineteen files, zero out-of-root files | Confirmed unchanged; the revision adds files only inside the same root. |
| Protected refs preserved; no merge commit | Confirmed; revision uses fast-forward only. |
| All 18 manifest entries independently downloaded, hashed and size-checked | Confirmed; the manifest is regenerated for this revision and re-verified. |
| 99 unique feature IDs; six journey records; fifteen channel records | Confirmed; preserved and asserted by the validator. |
| Capability distribution (0 / 66 / 15 / 0 / 17 / 1) | Confirmed; no capability status was upgraded. |
| Historical A4 conformance accepted as prototype-scoped evidence | Confirmed; not re-run and not presented as real-browser proof. |

## Corrections applied

### R1-C01 — Strict read-only semantics

**Finding.** The architecture proposal described the read-only view as GET-only
while also admitting `POST /api/v1/readings` and listing
`POST /api/v1/rules/5/evaluate` as part of the read-only view.

**Why it matters.** `POST /api/v1/readings` mutates the in-memory cadence
buffer. The absence of a durable database write does not make a process-state
mutation read-only. A reviewer reading the proposal could reasonably conclude
that any non-persistent operation was admissible.

**Change.**
- `P3_ARCHITECTURE_PROPOSAL.md` §3 now states that the read-only view calls
  only allowlisted, source-reviewed GET routes and admits no non-GET method.
- §4.1 is retitled "Candidate GET routes (transport admissibility only)" and
  no longer lists the Rule 5 evaluation endpoint.
- §4.2 lists `POST /api/v1/rules/5/evaluate`, the readings routes and the cycle
  route as excluded, with the reason in each case.
- §5.2 states that synthetic ingestion belongs to the simulator/mock profile and
  is not part of `READ_ONLY_BACKEND`.
- §11 adds explicit non-goals: no non-GET operation is read-only, and GET is not
  automatically safe.

**Evidence of correction.** `READ_ONLY_ADAPTER_ALLOWLIST.json` now carries a
`strict_invariant` block listing prohibited methods and prohibited features,
and `SCENARIO_TEST_MATRIX.md` S38 asserts the invariant.

### R1-C02 — Feature classification reconciliation

**Finding.** Six records were observed with POST methods, or with no route, while
carrying `read_only_safe=true`: `P3-D-10`, `P3-D-12`, `P3-F-03`, `P3-G-04`,
`P3-G-06`, `P3-G-07`.

**Why it matters.** A single boolean conflated three different questions: does
the operation mutate state, is it safe to run without side effects, and may a
client transport call it in a read-only profile. Conflating them made an
advisory inference endpoint look transport-safe.

**Change.**
- A new field `read_only_backend_eligible` was added to every one of the 99
  records. It is `true` only where the recorded handler is a GET and was
  reviewed as non-mutating; it is `false` for every non-GET record and for every
  record without a concrete verified route.
- `read_only_safe` was re-reviewed rather than inherited. It remains `true` for
  pure reads and for pure local computations; it is now `false` for
  `/api/v1/models/crops` and the three `/api/v1/pump-simulation/*` reads, whose
  handlers write or lazily initialise state.
- `FEATURE_CONTRACT_MATRIX.json` gained a `read_only_eligibility` block stating
  the rule, the excluded GET routes and the scope of the claim.
- `P3_ARCHITECTURE_PROPOSAL.md` §4.3 records the per-handler review that
  justifies each decision.

**GET routes excluded after review, with the observed mechanism.**
- `GET /api/v1/models/crops` — lazily constructs `CropModelRouter` and stores it
  in a module global; may load pipelines.
- `GET /api/v1/pump-simulation/operations` — `list_operations()` opens
  `BEGIN IMMEDIATE` and calls `_reconcile_resource()`.
- `GET /api/v1/pump-simulation/operations/{operation_id}` — `get()` calls
  `_reconcile_one()`.
- `GET /api/v1/pump-simulation/accounting` — `accounting_for_resource()` calls
  `_reconcile_resource()`.

**Not changed.** No capability status was upgraded or downgraded, and no
record's `mutates_state` or `physical_effect_possible` value was altered merely
to satisfy the metadata test.

### R1-C03 — Authorization and isolation

**Finding.** The backend has no accepted G01 tenant ownership model, and farm and
plot identifiers are partition keys rather than authorization.

**Change.**
- `P3_ARCHITECTURE_PROPOSAL.md` §11 and `READ_ONLY_ADAPTER_ALLOWLIST.json`
  `isolation_preconditions` now forbid production or owner-data connectivity,
  public deployment, physical-device connectivity, credential entry into the
  browser bundle, arbitrary remote host configuration, and access to real
  farm/plot operational data.
- Optional backend access is limited to an explicitly configured private
  loopback test backend with synthetic data and an isolated store; the default
  profile is MOCK.
- The test-import guard is documented: any test importing `api.app` must set
  `AGRISENSE_DB_PATH` to a dedicated temporary path before import, because
  `api/app.py` constructs a process-wide `GreenhouseStore` at module scope.

**Not done.** G01 is not solved here, and no authorization mechanism was
invented. The correction constrains the GUI; it does not claim the backend has
an identity model.

### R1-C04 — Coordination and recovery schema

**Finding.** `STATUS.json` used a bespoke nested structure and did not expose
the mandatory coordination fields.

**Change.** `STATUS.json` now carries `lane`, `checkpoint`, `base_sha`,
`subject_sha`, `status`, `lane_accepted`, `project_accepted`, `completed`,
`remaining`, `dependency_pins`, `test_results`, `blockers`, `next_action`,
`general_central_review_required` and `owner_action_required`. `subject_sha`
names the prior published commit (`2be24d27…`), not the future containing
commit, so no commit embeds its own SHA. `STATUS.md`, `STATUS.json`,
`RECOVERY.md` and `CHANGELOG.md` now state the same entry identity, completed
gates, remaining gates, limitations and next action.

**Manifest handling.** `HANDOFF_MANIFEST.json` continues to list every
immutable artefact except itself; the exclusion is stated inside the file. A
stale hash is never left in place: the manifest is regenerated after the final
content edit and re-verified by `validate_p3_01_r1.py`.

**Historical material.** Historical evidence documents are unchanged. The new
correction record is additive; no previous test result or inventory was edited
to look better.

### R1-C05 — Design ambiguities

**Finding.** Several design questions were at risk of being silently resolved by
wording.

**Change.**
- `P3_ARCHITECTURE_PROPOSAL.md` §7.1 and the discovery report now state that
  no complete authoritative event ledger exists; the interim timeline may only
  present clearly labelled operation records.
- Unit and provenance ambiguities (soil EC, humidity, raw ADC, physical versus
  logical sensor identity, profile versus trained-model availability, camera
  capture-status admission) are preserved as documented disagreements.
- No conversion is introduced for CO₂ ppm, PPFD, delivered litres, tank
  percentage or physical position; the existing prohibitions are restated in
  the allowlist's `derived_value_rules`.

## Explicitly out of scope for this revision

- Any backend route, schema, migration or registry change.
- Any change to `api/`, `services/`, `rules/`, `iot/`, `config/` or CI.
- Any A4 modification, merge or cherry-pick.
- Any new GUI implementation; `engineering_gui/` remains the future root.
- Any real-device, broker or production-network interaction.
- Any re-execution of A4 conformance or of unrelated A1–A7 / F04 / F05 work.

## Verification

`evidence/P3-01-R1/validate_p3_01_r1.py` implements the structural checks
requested for this revision. Its output is recorded in
`evidence/P3-01-R1/VALIDATION_RESULTS.json`. The validator is a source-analysis
tool: a PASS line means the document structure or internal consistency check
held, not that a backend or GUI behaviour was exercised.
