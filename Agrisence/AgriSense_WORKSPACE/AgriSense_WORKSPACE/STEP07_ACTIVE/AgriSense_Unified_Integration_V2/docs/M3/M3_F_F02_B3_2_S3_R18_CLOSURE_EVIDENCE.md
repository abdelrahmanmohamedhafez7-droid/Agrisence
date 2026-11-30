# F02-B3.2 S3 R18 — bounded A04/A05 closure, Package A still open

## Executive disposition

This is an in-progress S3 evidence packet, not an S3 readiness or release claim. Work remains exclusively on A1, branch `arena/39adb68d-agrisence`, descended from immutable baseline `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`. R18 A04's owner-approved representation validation is committed at `2de4247c4b472040e0b18d000f8941d7875bff01`; the independently verified A05 accounting checkpoint is committed and pushed at `4ffc84327168905497820b04d807a7637c392aa5`. The remote branch was observed at the A04 SHA before the A05 work; the A05 push succeeded. No branch switch, merge, PR, force push, other stream action, physical actuation, production release, or S4 work occurred.

Current dispositions:

| Obligation | Disposition | Bounded scope |
|---|---|---|
| A01 | `VERIFIED_EXISTING` | Existing direct represented dose/runtime and independent create final-reservation guards. |
| A02 | `VERIFIED_EXISTING` | Existing actual SQLite workflow policy/cycle/usage snapshot and private decision ceiling. |
| A03 | `VERIFIED_NEW` | Original delivered int/float hard-cap comparison, raw evidence, and own-reservation replacement/replay; not whole transition closure. |
| A04 | `VERIFIED_NEW` | Owner-approved original flow representation validation at confirmation, with existing scientific consistency policy preserved. |
| A05 | `VERIFIED_NEW` | Exact selected persisted accounting values, fault-day attribution, cycle identity/current budget/carried uncertainty and malformed-state/reconciliation fail-closed proof. |
| A06 | `PENDING_SPECIFIC_PROOF` | Existing R15/R16 proofs and R18 advisory interleaving are retained; the full requested transaction/authority/error-path proof is not yet established. |

`PACKAGE_A_NUMERICAL_CLOSURE=OPEN` because A06 remains pending. Do not clear the strict numerical/accounting marker on the strength of the passing A05 selection. B01–B04, C01, D01–D05 and G01–G02 remain pending; no individual closure beyond the prior bounded accepted obligations is claimed. S3 is `NOT_READY` pending the full queue, strict proof and exact-executable comprehensive regression.

## R17 owner decision and A04 — completed bounded correction

`R17_OWNER_FLOW_REPRESENTATION_DECISION=APPROVED_BOUNDED_VALIDATION_CORRECTION`.

The actual prior boundary in `services/pump_simulation.py::PumpSimulation._validate_confirm_evidence` called `float(flow)` and used only the converted value. In the preserved R17 lifecycle reproduction, original `2**53 + 1` and exact `2**53` both became the same binary64 rate and both confirmed; independent exact comparison distinguished them at the unchanged existing consistency boundary. Neither delivery exceeded its immutable authorized dose. `10**400` previously escaped as `OverflowError` without durable mutation.

R18 validates only built-in `int`/`float` values before consistency arithmetic: bool, unsupported types/strings, non-finite, nonpositive, conversion-overflow and original-value-inexact integers reject via `PumpSimulationError`; exactly representable original values remain supported. This does not reject all magnitudes above `2**53`: exact `2**53` and `2**53 + 2` controls pass representation validation. Direct and actual HTTP transition tests cover the controlled service/REST rejection, SQLite before/after state, scope/version/identity, legitimate deadline reconciliation, and distinction from framework malformed-JSON rejection. A meaningful actual omission mutation reinstates the old float-only acceptance. The original R17 reproduction node identity remains and asserts safe rejection; the exact-representable control retains successful behavior. Historical R17 evidence is preserved in `evidence/f02-b3-2-s3-r17/`.

The actual consistency semantics were not changed:

```text
expected_volume = flow * computed_duration / 60.0
consistency_gap = abs(delivered - expected_volume) / max(expected_volume, 1e-9)
```

The existing server-governed tolerance, additional allowance, denominator safeguard, minimum observable duration, nominal-rate semantics, duration attribution, immutable dose/runtime authorization, software-only classification and valid response envelopes remain in force. No physical flow threshold, new tolerance, decimal reinterpretation, migration, or hard-cap exceedance is claimed. R18 A04 focused selection: 35 passed, 1 warning, exit 0. The prior complete A04 acceptance selection: 299 passed, 1 warning, exit 0, before the A05-only source correction. The exact R18 A04 code/evidence SHA is `2de4247c4b472040e0b18d000f8941d7875bff01`; post-A05 combined regression is still required.

## A05 — verified new within exact accounting scope

The existing independent persisted-row oracle and R16/R17 positive evidence were retained. R18 actual event histories cross the configured day boundary for fail, cancel and failed confirmation; failed confirmation is persisted as `outcome='flow_fault'`. The created-day fallback test deletes the fault event from a deliberately corrupted fixture and is explicitly defensive/legacy-only, not an ordinary reachable lifecycle. Existing reverse/forward real operation order, exact 148.0 + 0.1 sum, own-reservation replacement, replay, Africa/Cairo local midnight, selected active/confirmed/fault states, and legitimate cycle completion remain required positive history controls.

Reproduced persisted confirmed-delivery defect: with an intact confirmed `148.0` plus `0.1` history under daily limit 149, actual direct/HTTP workflow recommends 0.8. Deleting `delivered_ml` from the confirmed JSON row previously converted missing evidence to zero usage (0.1) and recommended 0.9 through HTTP 200. The R18 selected-value check now rejects the malformed selected value and the evaluate-only workflow returns its existing `evaluated=false`, `status=insufficient_data`, `missing=[state]` service-unavailable projection. No command is sent and SQLite remains unchanged. An actual selected-check omission mutation recreates the 0.9 recommendation; evidence is in `evidence/f02-b3-2-s3-r18/a05-malformed-reproduction.txt` and the causal node in `tests/test_f02_b3_2_s3_r18_accounting.py`.

A second actual accounting reproduction concerns persisted cycle identity: a confirmed cycle-1 row whose payload `cycle_number` is changed to 2 while the relational binding remains 1 causes 148.0 mL to disappear from current-cycle use (148.1 → 0.1), changing recommendation 0.8 → 0.9. `_validate_cycle_identity` now checks present payload identity against the persisted relational column before accounting. A missing payload field alone retains the documented migration-backed relational-column value; present malformed/mismatched values fail closed. The omission mutation demonstrates the old undercount without database writes. See `a05-cycle-identity-reproduction.txt`.

Selected persisted `reservation_ml`, `delivered_ml` or `uncertain_ml` is accepted only as an exact, finite, nonnegative built-in integer/float representation; bool, missing, null, empty, string, negative, non-finite, overflow and inexact integers fail closed. Exact integer controls remain accepted. Current cycle budget and closed-cycle unresolved uncertainty are validated before use; falsey empty-string carried uncertainty cannot become zero and authorize a new cycle. The valid closed-cycle uncertainty control still blocks cycle reopening. Timeout reconciliation now validates the active reservation before carrying it to uncertainty; the reproduced malformed-missing case does not write or create a new operation, while omission recreates the zero-uncertainty reconciliation. No database migration or rewrite is introduced.

A05 acceptance command (supported runtime and CPU settings described below):

```text
python -m pytest -q tests/test_f02_b3_2_s3_r18_accounting.py tests/test_f02_b3_2_s3_r17_accounting.py tests/test_f02_b3_2_s3_r16_numerical.py tests/test_m3_d_pump_simulation.py --junitxml=docs/M3/evidence/f02-b3-2-s3-r18/a05-junit.xml -ra --tb=short
```

The committed A05 executable `4ffc84327168905497820b04d807a7637c392aa5` was re-tested with the command above: **165 passed, 1 Starlette/httpx deprecation warning, 0 skipped, 0 xfailed, exit 0; pytest 8.00 s, wall 12.988 s**. Exact output and JUnit are `evidence/f02-b3-2-s3-r18/a05-acceptance-4ffc843.txt` and `a05-junit-4ffc843.xml`. R18 accounting has 67 collected cases with sorted-node SHA-256 `c78eefc437e8bc99517f0099413763afc2f1b7848eb6ea53b23515650ca7314b`, pinned as mandatory proof in strict audit.

## Existing finite S3 queue and dispositions

- `A01=VERIFIED_EXISTING`, `A02=VERIFIED_EXISTING`, `A03=VERIFIED_NEW` in its original-delivery/own-reservation scope, `A04=VERIFIED_NEW`, `A05=VERIFIED_NEW`, `A06=PENDING_SPECIFIC_PROOF`; Package A remains open.
- `B01= PENDING_SPECIFIC_PROOF` path-specific carriers/exceptions; `B02= PENDING_SPECIFIC_PROOF` selected/unselected provenance and bidirectional mapping intersections; `B03= PENDING_SPECIFIC_PROOF` actual conditional semantic intersections; `B04= PENDING_SPECIFIC_PROOF` numerical dependency until Package A closure. Prior R1–R17 adequate proofs remain reusable. Rule4 simulation has not been declared established.
- `C01=PENDING_SPECIFIC_PROOF` independent irrigation workflow.
- `D01=PENDING_SPECIFIC_PROOF` greenhouse request; `D02=PENDING_SPECIFIC_PROOF` pump creation; `D03=PENDING_SPECIFIC_PROOF` pump transition; `D04=PENDING_SPECIFIC_PROOF` ventilation controller; `D05=PENDING_SPECIFIC_PROOF` vent lifecycle.
- `G01=PENDING_SPECIFIC_PROOF` independent all-nine semantics/carriers; `G02=PENDING_SPECIFIC_PROOF` all supported paths, intersections and ambiguity. Both remain in strict `UNESTABLISHED` markers until complete executed proof.

The exact R01–R08 dispositions remain: R01–R07 incomplete; R08 implemented and verified only for bounded synthetic journeys. No broader R08 or overall S3 acceptance follows.

## Strict audit, final regression, integrity and execution

At committed A05 executable `4ffc84327168905497820b04d807a7637c392aa5`, the strict audit command `python docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py` ran **2,937 passed, 1 Starlette/httpx warning, 0 skipped, 0 xfailed; bounded test exit 0; proof collection/status PASS; strict completion FAIL, audit exit 1; wall 66.534 s**. Exact output is `evidence/f02-b3-2-s3-r18/strict-audit-4ffc843.txt`. Mandatory A04/A05 groups and manifests pass. The three preserved unestablished blockers are `end_to_end_numerical_domain_and_accounting_equivalence`, `independent_all_nine_consumers_bidirectional_semantics_and_carriers`, and `independent_all_supported_paths_and_ambiguities`. This is not a comprehensive backend regression and does not clear Package A while A06 is pending.

At the same executable, `env -u PYTHONPATH bash scripts/f02_b3_2_runtime/runtime.sh --preflight` exited 0: Python 3.12.12, pip check passed, freeze SHA `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`. All 26 protected artifact hashes, six registered component digests, active and rollback selections, registry, downstream Rule2, inventory V2, V3 and V4 hashes passed in `evidence/f02-b3-2-s3-r18/integrity-4ffc843.txt`. Original dirty checkout at `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd` retains status NUL SHA `4c16af753b11c316510bbcf387737aa260eabb4b7aed36ab3bb4a51bdfdfdff2`, binary diff SHA `773cd58332c01f0d1955c5c90375eda24dd2f0f9714cb1c2ef85962e6b7472fd`, and untracked contents SHA `13b4cfccaf32f98be15f5accc9ab655737b0bb69a2fa411778de9d80494a6c71` in `original-check-4ffc843.txt`.

R18 comprehensive final regression is **NOT YET RUN**. Mandatory final command remains full backend `tests tests_disease -ra --tb=short` plus all exact retained R12–R1, B3.1, S1/S2, historical-nine, deterministic trusted-dose, irrigation, ventilation and boundary/journey selections at one exact final committed SHA. Do not claim R16/R17 tests as R18 final regression. Record exact counts, skips, xfails, warnings, durations and exit codes at the final executable.

Supported local runtime: Python 3.12.12, Torch-first pytest bootstrap and CPU/thread configuration; expected freeze SHA is `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`. The documented preflight previously passed; it must be revalidated for the final packet. Clean-host reproducibility remains A3 and is not established here. R18 A05 modifies no scientific artifact, registry selection, Rule2, hardware inventory or frozen artifact. Recheck the 26 protected artifacts, six registered component digests and active/rollback selections, registry, Rule2, inventory V2, frozen V3 and committed V4 before/after final verification. V3/V4 and MOD-01–MOD-12 remain unchanged. Preserve the original dirty checkout and compare its established HEAD/status/binary-diff/untracked fingerprints before/after; never reset or edit it.

## A1-only Coordination Packet (A2–A4)

- A1 is the only active writer in this turn. A2 immutable source remains `parallel/s4-disease-compatibility`; previously approved reported A2 execution branch is `arena/33eb9825-agrisence`. A3 owns independent clean-host runtime reproducibility. A4 owns integration preparation. All share baseline `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`.
- R18 shared paths changed: `services/pump_simulation.py` (flow representation validation from A04 plus A05 persisted accounting/cycle-identity validation), `tests/test_f02_b3_2_s3_r18_flow.py`, `tests/test_f02_b3_2_s3_r18_accounting.py`, the existing strict audit, existing finite acceptance crosswalk, R18 evidence directory and this report. No protected scientific artifact, external stream, Flutter/firmware client, production actuator, migration, or public API was added.
- Observable compatibility: previously accepted inexact integer flow representations are now rejected at confirmation as explicitly owner-approved; exact representable int/float flow behavior and valid response envelopes are retained. Malformed stored selected accounting values or contradictory cycle identities no longer collapse to zero/use a different cycle; workflow evaluation fails closed and emits no physical authority. A legacy missing payload cycle field still uses the relational migration-backed identity; explicit malformed types are rejected. Actual external client interoperability has not been tested.
- A2/A4 integration should execute all R18 flow/accounting nodes plus existing R15–R17 numerical/accounting, pump lifecycle and full final regression. A3 must independently reproduce the supported runtime; this local preflight is not evidence of A3. No parallel stream was launched, modified, reset, advanced or merged.

## Safety and stop boundary

All simulation remains provisional and non-actuating. `PHYSICAL_ACTUATION=NOT_AUTHORIZED`; `MERGE=NOT_AUTHORIZED`. Complete A06, Package A, B01–B04, C01, D01–D05, G01–G02, strict proof, integrity and exact final regression in order, commit/push each individually verified checkpoint, then stop for independent review before any expansion beyond S3.
