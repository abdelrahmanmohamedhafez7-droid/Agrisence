# AgriSense AI V1 — Independent General Central Review of D60-R5

**Decision:** `F05_D60_R5_GENERAL_CENTRAL_TECHNICAL_REVIEW_01`  
**Reviewed execution HEAD:** `9e1b164f7572885de40cee7f06526da78ada8907`  
**Execution branch:** `arena/803721a2-agrisence`  
**Date:** 2026-12-16 (Africa/Cairo)  
**Disposition:** `GENERAL_CENTRAL_TECHNICAL_REVIEW=ACCEPTED_BOUNDED_SOFTWARE_SIMULATION`  
**Formal status:** `F05_ACCEPTED=FALSE` until distinct owner acceptance is explicitly recorded.  
**Protected status:** `CENTRAL_PROMOTION=DEFERRED`; `SUCCESSOR_ACTIVATION=NOT_YET`.

## 1. Independent source and publication review

Using the authorized GitHub account, General Central inspected the current branch, both D60-R5 commits, compared `78d239631654f010f4ddd250fd37ec19942fdb62` against `9e1b164f7572885de40cee7f06526da78ada8907` (2 commits ahead, 0 behind, 24 changed paths), and confirmed the protected refs remain `main=d80f903eb4d980c8e21d64447c31fc904f860a86`, `arena/b7904c38-agrisence=3649cc69e16ecd49d80ca08a0bf806738a1f888f`, `parallel/p1-runtime-recovery=ad830a796473485dc0ca9c15db4dd8ba842e5fb4`.

Actual final Git blobs inspected:
- `iot/f03_clock.py`: `25f3c3287ee68ae7aa8456799a14dfd142c815e6` — strict canonical input, one-row check, `compare_instants`, exact-value SQLite CAS (`IS ?`), rowcount 1, and in-transaction post-state verification.
- `tests/test_f04_reuse_predicates.py`: `0cdb2c2852a9a0053b106b81f7e8c5633f511884` — preserves CP02/D1/OE/D55 historical SHA pins and separately pins the D60-R4 contract amendment `7276cc8e6e02c01c830c9f0b876b2679d9dd6794` -> `2bec8ce4bc837b0aeeb58df3c9e477825e42a2b3`, with drift-refusal tests.
- `tests/test_f03_d60_r5_high_water_controls.py`: `8e043050fc944ecd54d0c1aae992c2b933fcbd5b`.

This corrects the previously independently reproduced SQLite lexical order defect. Direct live runtime execution was **not** independently repeated by General Central; preserved authenticated GitHub JUnit receipts were inspected.

The user-supplied cumulative patch 69 (62,378,344 bytes, SHA-256 `8de8debf1133d782d3679e7e0de0e98bb2c9475f064421a6c383591d21ded5e8`) matches the earlier stale cumulative patch. It is **not** the D60-R5 increment and was not applied.

## 2. Exact D60-R5 recorded test outcomes

The following 11 post-fix/functional JUnit XML files were retrieved and their `testsuite` counts and testcase identities inspected at the reviewed HEAD:

| Receipt group | Passed/total |
| --- | ---: |
| High-water HW01–HW14 (`junit-d60r5-high-water-post-fix.xml`) | 21/21 |
| A5 reuse/governance (`junit-d60r5-a5-reuse-predicates-post-fix.xml`) | 11/11 |
| Exact A06 (`junit-d60r5-a06-10of10.xml`) | 10/10 |
| F05 integrated (`junit-d60r5-f05-integrated-campaign.xml`) | 5/5 |
| CLOCK01–CLOCK12 (`junit-d60r5-clock-discriminators.xml`) | 18/18 |
| F03 CP03 entry (`junit-d60r5-f03-cp03-entry.xml`) | 68/68 |
| F03 impact (`junit-d60r5-impact-f03-suites.xml`) | 202/202 |
| F04 clock/STOP/owner impact (`junit-d60r5-impact-f04-clock-stop-owner.xml`) | 235/235 |
| M3/D50/D36 impact (`junit-d60r5-impact-m3-d50-d36.xml`) | 798/798 |
| F04 domain reconciliation (`junit-d60r5-impact-domain-reconciliation.xml`) | 44/44 |
| Remaining F04 impact (`junit-d60r5-impact-f04-remaining.xml`) | 220/220 |

**Corrected accounting:** 1,632 passing **test executions**, zero failures/skips in these 11 JUnits, but **1,631 unique** (`classname::name`) test identities. Exactly one identity occurs twice: `tests.test_f03_cp03_entry::test_A06_runtime_identity_is_the_qualified_one`, in A06 and F03 CP03-entry receipts. Do not describe 1,632 as unique. The 9,427-node earlier complete regression is preserved historical evidence, not a fresh D60-R5 rerun.

Other recorded and source-impact-classified qualification: D60-R4 F01 conformance 552/552; native-GL real models 34/34; F02 impact 2,936/2,936; isolated database 8/8; B4 ingest 41/41; persistence 6/6; missing-Ultralytics refusal 1/1. No independent live rerun of these was performed here.

## 3. Additive erratum for the D60-R5 candidate JSON

The published `40_D60_R5_FINAL_F05_QUALIFICATION_CANDIDATE.json` contains a **mistyped** `runtime_identity.contract_sha256` value:
- Candidate value: `52ac949166e325c6b394e4c70268534bc9e28fb3987d6574c5f3f7a440d0e0b2` (**not the P1 contract identity**).
- Correct immutable P1 contract SHA-256, independently cross-checked in `28_D60_R4A_EXACT_REPLACEMENT_TUPLE.json`, `27_D60_R4A_P1_RUNTIME_RECOVERY.md`, and the live A06 binding source: `52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a`.

This is a **candidate metadata transcription defect**, not evidence of a changed P1 contract or automatically valid runtime on a future sandbox. The original JSON is preserved; downstream handoff must use the correct tuple. C13 fingerprint `1d3207178a95280b40c31096c029d9d68eb3dd9364a0b302509d5b66e659d2a0` is a **runtime-specific recorded identity**, not a durable guarantee that the prefixes survive another reset.

## 4. Six exact P5 shared test identities (not six generic governance labels)

Original P5 shared obligations, established by actual individual test identities:
1. `tests.test_f04_reuse_predicates::test_a5_relevant_blobs_are_unchanged_by_cp02` — current D60-R5 A5 11/11 receipt: PASS.
2. `tests.test_f04_reuse_predicates::test_a5_basis_is_amended_only_where_cp03_d1_was_authorized` — current D60-R5 A5 11/11 receipt: PASS.
3. `tests.test_f04_a5_a6_discharge::test_A6_1_connection_open_accounting_comes_from_the_broker_not_the_test` — preserved `junit-d60r2-f04-ord-01.xml`, 96/96: PASS.
4. `tests.test_f04_a5_a6_discharge::test_A6_2_attestation_completeness_every_delivery_carries_an_attestation` — same preserved D60-R2 receipt: PASS.
5. `tests.test_f04_a5_a6_discharge::test_A6_4_parent_child_population_conservation_is_read_from_the_journal` — same preserved D60-R2 receipt: PASS.
6. `tests.test_m3_e_vent_cp03cb_review::test_b_r3_concurrent_store_initialization_is_safe_and_preserves_history` — current `junit-d60r5-impact-m3-d50-d36.xml`, 798/798: PASS.

The three A6 controls concern broker journal and attestation populations, not SQLite `iot/f03_clock.py` ordering; they were **reused** from their earlier exact recorded execution, **not** misrepresented as freshly executed in D60-R5. They do not discharge `A6_INT_01=OPEN_BLOCKING_APPLICABLE_REUSE` (managed SQLite connection reconciliation); that gate remains mandatory before an applicable later reuse. The original P5 lane acceptance remains bounded and its actual import is pending.

## 5. Nonpasses, limitation and handoff gates

All 20 original D60-R3 nonpasses were accounted for: eight cleared with attributed positive proof (including the two original skips), and 12 retained as explicitly nonpass or downstream:
- R25: six G01/G02 inventory tests — `OPEN_BOUNDED_REQUIREMENT`.
- D38: four intentional old QoS DUP defect-reproduction probes — original failures preserved, later positive causal tests separately qualify the fix.
- D36: one historical obsolete runtime-prefix literal — current A06 10/10 used for accepted target.
- B07-R14: one historical 12-versus-14 module inventory test — bounded static OpenSSL Ed25519 verification analysis reported; original failure preserved.

These are **not** relabeled as passed, nor do they prove full project regression is green. `A6_INT_01`, `B23`, `A5_R1_Q02`, owner-accounting scalability, night policy, RT02 and applicable A2/A4/A7 conditions stay tracked. P1–P8 were accepted **bounded preparation**, not integrated G01–G06 implementation.

**Technical verdict:** qualified F05 IoT software-simulation subset is acceptable for Central review, limited to the recorded source, environment and test scope. No real target-language interoperability, no device commissioning, no physical actuation, no production deployment, no G01–G06 integration, no actual P5 import, no Central/main merge and no Gate SW/FULL certification.

**Approval sequence:** independent General Central technical review is now complete. The continuity contract separately requires explicit owner acceptance. Therefore `F05_ACCEPTED=FALSE` until the owner approves this bounded scope; `CENTRAL_PROMOTION=DEFERRED` and `SUCCESSOR_ACTIVATION=NOT_YET`. Upon explicit owner authorization, record the owner decision in a distinct additive final acceptance/handoff increment; do not rewrite historical receipts. Future General Central then owns G01–G06, real Engineering GUI and Embedded integration and later release qualifications.
