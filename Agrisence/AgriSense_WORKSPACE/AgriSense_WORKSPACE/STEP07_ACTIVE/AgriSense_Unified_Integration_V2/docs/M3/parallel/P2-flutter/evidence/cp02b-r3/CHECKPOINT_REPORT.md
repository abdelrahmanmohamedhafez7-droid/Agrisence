# CP02B-R3 checkpoint report — integration specification

**Checkpoint:** `P2_CP02B_R3_INTEGRATION_QUALIFICATION`
**Verdict:** `R3_QUALIFIED` — 20 of 20 controls and 12 of 12 isolated semantic negative controls (`evidence/cp02b-r3/qualification.json`)
**Entry:** `5c46450ba0bf8eeb2be87c9fb216b6837c97928c` (tree `77faef3e1e833290aa2f4903079ce35e4382cec2`, parent `c04f15199d686a84aeee0f3156414254b35afdcf`)
**Backend base (pinned):** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`
**Branch:** `arena/39c0fe61-agrisence`, uncommitted, unpublished. No commit, push, pull request, merge or review request was made.
**Acceptance:** `lane_accepted=false`, `project_accepted=false`, `external_team_released=false`, `merge_performed=false`, `cp03_handoff_declared=false`, `cp04_acceptance_declared=false`.

## 1. Scope as executed

R3 was authorized to add documentation, reference adapter examples, conformance tests, a historical runner and a scoped package correction. It was not authorized to change shared source, write to a general central tree, create another remote branch, merge, force-push, open a pull request, actuate a physical device, deploy, release to the external team, execute against live staging, or re-run A7. Nothing in the unauthorized set happened.

Everything R3 wrote is under `docs/M3/parallel/P2-flutter/`. Four pre-existing files changed and one mock function is new:

| Path | Change |
|---|---|
| `integration/FLUTTER_ADAPTER_CONTRACT.md` | new, 710 lines |
| `integration/API_INTEGRATION_SEQUENCES.md` | new, 356 lines |
| `integration/CURRENT_API_CONSUMER_INDEX.md` | new, 130 lines |
| `integration/ERROR_AND_RETRY_POLICY.md` | new, 141 lines |
| `integration/ENVIRONMENT_CONFIGURATION.md` | rewritten to the two-profile contract, 139 lines |
| `FLUTTER_TEAM_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md` | §10.1–§10.11 replace the reserved placeholders; TOC and progress note updated |
| `mock/scenario_responses.py` | `addressed_scope()` added |
| `mock/server.py` | one call site after `echo_payload` |
| `conformance/validate_cp02b_r3.py`, `test_cp02b_r3.py`, `export_integration_examples.py`, `run_historical_campaigns.py`, `package_cp02b_r3.py` | new |
| `STATUS.md`, `STATUS.json`, `README.md`, `RECOVERY.md`, `HANDOFF_MANIFEST.json`, `CHANGELOG.md`, `manifests/artifact-manifest.json` | refreshed for R3 |
| `evidence/cp02b-r3/` | integration-examples, qualification, historical-campaigns, transfer-inventory, this report |

## 2. What the documents commit the Flutter team to

- One adapter, one envelope, one failure type. Current FastAPI errors (`{"detail": [...]}`) and proposed envelope errors (`{"error": {...}}`) are normalized into a single `AppFailure` with a code, a user-facing reason and a retry posture; no raw status text reaches a widget.
- No invented data. Unknown quantities are `null` with a state and a reason code, never `0`; a measurement is `{value, unit, unit_status, state, reason_code, observed_at_utc}`, and inference confidence is `PROBABILITY_0_TO_1`.
- No invented capability. The consumer index allows 25 of 57 routes (17 read, 8 mutation); the other 32 are excluded by class, and `production_eligible_route_count` stays 0.
- No invented delivery. `G02-PUMP-INTENT-V1` carries `authorized_volume` and the lifecycle, not a delivered quantity; delivery accounting exists only on the mock's scenario-only operation record. A `202` is a submission, never a confirmation.
- No blind retry. Mutations retry only behind an idempotency key, non-idempotent reads are re-read rather than replayed, and reconciliation replaces retry after an ambiguous outcome.
- No fallback. One profile per build, chosen at compile time; there is no live→mock downgrade, no offline command queue and no optimistic actuation.
- No hidden field. The 18 `UNRESOLVED_FAIL_CLOSED` bindings ship as `UNAVAILABLE` with the reason and the resolver written down.

## 3. Measurements

| Measure | Value |
|---|---|
| controls | 20 of 20 pass |
| isolated semantic negative controls | 12 of 12 fail on the mutated corpus with the expected control id |
| R3 pytest | 6 passed (`conformance/test_cp02b_r3.py`) |
| executed journey exchanges | 108 |
| executed lifecycle exchanges | 100 |
| supplementary refusals | 13, all matching their documented status and code |
| observed current fixtures replayed | 9 |
| distinct proposed contracts exercised | 21 |
| current routes reconciled | 57 (25 consumer-eligible, 32 excluded, 0 production-eligible) |
| historical campaigns verified | 7 (41 evidence files intact) |
| historical campaigns re-executed off-tree | 2 (`CP02B-R2A` `CONTROLS_PASS`, `CP02B-R2B` `R2B_QUALIFIED`) |
| whole `conformance/` suite | 16 failed, 88 passed — all 16 explained in §5 |

## 4. Controls

| Control | Subject | Result | Problems |
|---|---|---|---|
| DOC-01 | documents present with their required content | PASS | 0 |
| REF-01..03 | contract, endpoint and screen references resolve | PASS | 0 |
| COV-01..03 | journeys, sequences and contracts are covered | PASS | 0 |
| EX-01 | the captured example pack is complete and passing | PASS | 0 |
| EX-03 | captured responses satisfy their contract schemas | PASS | 0 |
| EX-04 | observed fixtures are preserved | PASS | 0 |
| SEP-01..04 | current, proposed and scenario-only surfaces stay apart | PASS | 0 |
| PROD-01 | no production approval is claimed anywhere | PASS | 0 |
| FIELD-01..02 | unresolved bindings fail closed with guidance | PASS | 0 |
| WIN-01..02 | window A and B stay independent | PASS | 0 |
| CAM-01..02 | a receipt is not a diagnosis | PASS | 0 |
| NUL-01..02 | unknown values stay unknown | PASS | 0 |
| UNIT-01..02 | units and enums are explicit | PASS | 0 |
| RETRY-01..02 | retry policy forbids blind mutation retry | PASS | 0 |
| API-01..05 | the consumer index reconciles all 57 routes | PASS | 0 |
| ENV-01..03 | the environment document is safe | PASS | 0 |
| DART-01..04 | the Dart examples are present and honestly labelled | PASS | 0 |
| GUIDE-01..03 | the main guide carries the chapters | PASS | 0 |
| INT-01..03 | the artifact manifest describes this package | PASS | 0 |
| OPENAPI-01 | the pinned OpenAPI file is untouched | PASS | 0 |

Negative controls: NC-01 `REF-02`, NC-02 `SEP-01`, NC-03 `SEP-04`, NC-04 `PROD-01`, NC-05 `ENV-01`, NC-06 `RETRY-02`, NC-07 `NUL-01`, NC-08 `WIN-01`, NC-09 `CAM-01`, NC-10 `FIELD-01`, NC-11 `ENV-02`, NC-12 `ENV-03` — each mutated exactly one semantic property and each tripped exactly the control it was built to trip.

## 5. Known failures and limits (not hidden, not repaired)

1. **Sixteen pytest failures, none new in kind.** Fourteen are `test_cp02b_r1b.py` asserting the R1B package identity (its manifest, its transfer inventory, its entry integrity, its "not yet implemented" doc state), one is `test_cp01_r4_conformance.py` asserting the CP01-R4 inventory, and one is new in count but not in kind: `test_cp02a_conformance.py::test_required_cp02a_documents` requires the guide to contain the literal `PENDING — CP02B` marker. R3 removed that marker because the CP02B chapters are now written; re-adding it would be a false statement, so the assertion is recorded as superseded rather than satisfied.
2. **Five historical validators fail against the working tree** (`CP01-R4`, `CP02A`, `CP02B-R1A`, `CP02B-R1B`, `CP02B-R2`). They reconstruct a whole-package artifact set or repository-wide git provenance; R3 added ten files and changed four they read. `conformance/run_historical_campaigns.py` records each of them, verifies their evidence byte-for-byte at their own subjects (41 files, all intact) and re-executes the two package-scoped campaigns from exported subjects.
3. **The mock fix post-dates the R2B evidence tag.** `addressed_scope()` prevents a ventilation response from echoing `unit-greenhouse-01` for an open-field unit. The R2B evidence files were not edited; the correction is visible only in R3 evidence and is stated here explicitly.
4. **The proposed contracts still cannot express two things** the team will eventually need: a delivered-water quantity (`G02-PUMP-INTENT-V1` has `authorized_volume` only) and dedicated `PENDING`/`DENIED`/`STOPPED`/`EXPIRED` lifecycle stages. Both are documented; neither was patched into a shared contract to make a screen look finished.
5. **No Flutter evidence exists.** There is no Dart or Flutter toolchain in this environment. Every Dart snippet is marked "Illustrative Dart (not compiled)" and the validator fails any document that claims a build, a test run or a compiled artifact.
6. **No runtime, staging or production evidence was produced.** The 9 observed current fixtures were replayed, not re-captured; no host outside loopback was contacted; no credential exists in the package.

## 6. Commands

```bash
python3 conformance/validate_cp02b_r3.py                 # R3_QUALIFIED (20 controls + 12 negative controls)
python3 -m pytest conformance/test_cp02b_r3.py -q        # 6 passed
python3 conformance/export_integration_examples.py       # re-derives the example pack from the mock
python3 conformance/run_historical_campaigns.py          # historical split
python3 conformance/package_cp02b_r3.py [--check]        # transfer inventory + artifact manifest
```

## 7. What R3 does not declare

No CP03 handoff, no CP04 acceptance, no lane/project/external-team acceptance, no merge, no publication, no production approval, no route made production-eligible, no Flutter build, no physical actuation, no staging execution, and no change outside `docs/M3/parallel/P2-flutter/`. The next action is `INDEPENDENT_P2_CENTRAL_CP02B_R3_REVIEW`.
