# A2-CP02-R1 — Canonical MOD-01..12 Mapping (R01 corrective record)

**Checkpoint:** A2-CP02-R1 · **Owner:** A2 lane · **Date:** 2026-12-01
**Canonical source (frozen):** `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` §4.2.5, lines 180–191 (verified against V4 sha `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d`).
**Purpose:** Correct the CP02-era MOD references (which mis-mapped MOD-03/04/05/06/07 and under-specified MOD-09/12). This record supersedes the MOD table previously embedded in `disease-contract-ledger.md` §4. **No system-wide MOD acceptance is claimed anywhere in A2.**

**Disposition vocabulary (closed set):**
`DISEASE_SIDE_SUB_OBLIGATION_VERIFIED` · `PARTIAL_APPLICABLE_PROOF` · `CENTRALLY_OWNED_INTEGRATION_DEPENDENCY` · `LATER_STAGE_IMPLEMENTATION_DEPENDENCY` · `NOT_APPLICABLE_WITH_REASON`

**Field set (11 per record):** `CANONICAL_ID` · `CANONICAL_TEXT` · `APPLICABILITY_TO_DISEASE_SIDE` · `DISEASE_SIDE_SUB_OBLIGATIONS` · `EVIDENCE` · `DISPOSITION` · `COMPLETENESS` · `CENTRALLY_OWNED_RESIDUAL` · `RELATED_SCR` · `TEST_COUNT` · `RATIONALE`

**Test-ID legend:** `LC` = `tests_disease/test_parallel_s4_lifecycle_cache.py`, `F04` = `tests_disease/test_parallel_s4_f04_ancillary_lifecycle.py`, `F03` = `tests_disease/test_parallel_s4_f03_inconclusive_partitions.py`, `SEAMS` = `tests_disease/test_parallel_s4_integration_seams.py`, `R5` = `tests_disease/test_parallel_s4_rule5_guidance.py`, `TOM` = `test_parallel_s4_tomato_model.py`, `CUC` = `test_parallel_s4_cucumber_hybrid.py`, `IMG` = `test_parallel_s4_image_validation.py`, `LIFEPRE` = pre-A2 accepted `tests_disease/test_model_lifecycle_v1_3.py` (read-only).

---

## MOD-01 — New component registration and wrong-digest rejection

- **CANONICAL_ID:** MOD-01
- **CANONICAL_TEXT:** "New component registers with artifact digests; wrong digest reject" (V4 line 180).
- **APPLICABILITY_TO_DISEASE_SIDE:** Applies — the disease model registry is a component registration surface.
- **DISEASE_SIDE_SUB_OBLIGATIONS:** (a) registration pins artifact digests and recomputes them from bytes; (b) wrong pinned digest refuses registration; (c) duplicate key refused; (d) duplicate public version under a new key refused; (e) rejected candidate preserves active selection and registry bytes; (f) registration never activates.
- **EVIDENCE:** `LC::test_mod01_wrong_digest_candidate_preserves_active`, `LC::test_f04_duplicate_registration_and_public_version_refused`, `F04::test_f04_cucumber_wrong_detector_digest_refused_at_registration`, `F04::test_mod01_cucumber_duplicate_key_and_public_version_refused`, `F04::test_mod01_cucumber_new_version_registers_but_incompatible_smoke_rejected`, `F04::test_f04_cucumber_valid_ancillary_identity_reverified`; focused run `s4-guarded.log` (129 passed).
- **DISPOSITION:** `DISEASE_SIDE_SUB_OBLIGATION_VERIFIED`
- **COMPLETENESS:** Disease-side registration surface only (PARTIAL vs system-wide MOD-01).
- **CENTRALLY_OWNED_RESIDUAL:** Registration of non-disease components (rules/guidance/transport) remains centrally owned; A2 makes no claim over those registries.
- **RELATED_SCR:** none
- **TEST_COUNT:** 6
- **RATIONALE:** Every registration path reachable on the disease side enforces digest verification, uniqueness and active-preservation; wrong digests fail closed before any write.

## MOD-02 — Activation, routing and rollback

- **CANONICAL_ID:** MOD-02
- **CANONICAL_TEXT:** "Activation → routing → rollback" (V4 line 181).
- **APPLICABILITY_TO_DISEASE_SIDE:** Applies — model lifecycle activation changes disease routing.
- **DISEASE_SIDE_SUB_OBLIGATIONS:** (a) activation changes `select_model`/route to the new key; (b) rollback via supported lifecycle returns routing to the frozen entry; (c) actual (not simulated) inference before activation, after activation, and after rollback; (d) rejected activation preserves selection; (e) audit trail records the cycle.
- **EVIDENCE:** `LC::test_mod02_activate_route_rollback_sandbox`, `F04::test_mod02_plugin_activation_routing_rollback_with_real_frozen_inference` (PLUGIN-labeled candidate mechanics + REAL frozen tomato inference at the HTTP boundary on both sides of the cycle), `F04::test_f04_rollback_rereads_real_frozen_direct_inference`, `F04::test_f04_warm_cache_same_identity_hits_distinct_identity_rebuilds`.
- **DISPOSITION:** `DISEASE_SIDE_SUB_OBLIGATION_VERIFIED`
- **COMPLETENESS:** Disease-side lifecycle seam (PARTIAL vs system-wide MOD-02).
- **CENTRALLY_OWNED_RESIDUAL:** Cross-component activation orchestration (which components activate together, restart semantics for the whole engine) is centrally owned.
- **RELATED_SCR:** none
- **TEST_COUNT:** 4
- **RATIONALE:** Activation→routing→rollback is demonstrated with real frozen inference around the cycle; no fallback substitution occurs.

## MOD-03 — R1–R5 reviewed candidate versions, consumer routing, checksum, selection, rollback

- **CANONICAL_ID:** MOD-03
- **CANONICAL_TEXT:** "R1–R5 reviewed candidate versions, consumer routing, checksum, selection and rollback" (V4 line 182).
- **APPLICABILITY_TO_DISEASE_SIDE:** Applies to RULE (R1–R5) implementation version replacement — not to disease MODEL registration. **Correction (R01):** MOD-03 is NOT "joint tomato/cucumber atomicity". **Correction (R02/central):** disease MODEL registration, activation and rollback do NOT prove Rule5 implementation replacement; Rule5 advisory-only verification does NOT establish MOD-03.
- **DISEASE_SIDE_SUB_OBLIGATIONS (rule-lifecycle slice):** applicable sub-obligations are established ONLY by the pre-A2 accepted component-lifecycle suite (read-only, runs in the final regression): rule plugin swap with API contract preserved, guidance text swap restores previous version, unsafe/unreviewed plugin rejected with existing version kept, tampered artifact fails closed, rule5 code plugin swap respects abstention and rollback.
- **EVIDENCE:** pre-A2 accepted `tests_disease/test_component_lifecycle_v1_5.py` — `test_rule3_plugin_swap_rollback_and_api_contract`, `test_rule5_guidance_swap_restores_previous_text`, `test_unsafe_rule_plugin_is_rejected_and_existing_version_stays`, `test_tampered_artifact_fails_closed`, `test_rule5_code_plugin_swap_respects_abstention_and_rollback` (all passing in the R1 final regression `6325 passed`). **Explicitly NOT MOD-03 evidence:** disease model lifecycle tests (those remain under MOD-01/MOD-02/MOD-09/MOD-12 records) and Rule5 advisory-only partition tests.
- **DISPOSITION:** `PARTIAL_APPLICABLE_PROOF`
- **COMPLETENESS:** Specific rule-lifecycle sub-obligations only (swap/checksum/selection/rollback/abstention for rule components); reviewed-version GOVERNANCE unverified within A2.
- **CENTRALLY_OWNED_RESIDUAL:** R1–R5 reviewed-version governance (human review of candidate rule versions, cross-rule reviewed-version compatibility, review records) is centrally owned and unverified within A2; no rule infrastructure implemented by A2.
- **RELATED_SCR:** none
- **TEST_COUNT:** 5 (pre-A2 accepted rule-lifecycle tests; 0 new A2 tests claim MOD-03)
- **RATIONALE:** The canonical requirement concerns RULE version replacement; the accepted component-lifecycle suite establishes the listed sub-obligations, while disease model lifecycle and Rule5 advisory behavior are excluded from MOD-03 proof per central decision.

## MOD-04 — Rule graph

- **CANONICAL_ID:** MOD-04
- **CANONICAL_TEXT:** "Rule graph" (V4 line 183).
- **APPLICABILITY_TO_DISEASE_SIDE:** Not applicable. **Correction (R01):** MOD-04 is NOT "adapter-cache rollback" (CP02 ledger claim withdrawn).
- **DISEASE_SIDE_SUB_OBLIGATIONS:** none.
- **EVIDENCE:** n/a — disease side contains no rule-graph component; Rule5 guidance is an advisory consumer, not the rule graph.
- **DISPOSITION:** `NOT_APPLICABLE_WITH_REASON`
- **COMPLETENESS:** n/a
- **CENTRALLY_OWNED_RESIDUAL:** The rule graph itself is centrally owned (rules engine lanes).
- **RELATED_SCR:** none
- **TEST_COUNT:** 0
- **RATIONALE:** The disease lane neither implements nor mutates the rule graph.

## MOD-05 — Sensor calibration

- **CANONICAL_ID:** MOD-05
- **CANONICAL_TEXT:** "Sensor calibration" (V4 line 184).
- **APPLICABILITY_TO_DISEASE_SIDE:** Not applicable. **Correction (R01):** MOD-05 is NOT "concurrent registry writing" (CP02 ledger claim withdrawn).
- **DISEASE_SIDE_SUB_OBLIGATIONS:** none.
- **EVIDENCE:** n/a.
- **DISPOSITION:** `NOT_APPLICABLE_WITH_REASON`
- **COMPLETENESS:** n/a
- **CENTRALLY_OWNED_RESIDUAL:** Sensor calibration is centrally owned (sensor/transport lanes).
- **RELATED_SCR:** none
- **TEST_COUNT:** 0
- **RATIONALE:** The disease side consumes images, not calibrated sensors.

## MOD-06 — Optional sensor suspension

- **CANONICAL_ID:** MOD-06
- **CANONICAL_TEXT:** "Optional sensor suspension" (V4 line 185).
- **APPLICABILITY_TO_DISEASE_SIDE:** Not applicable. **Correction (R01):** MOD-06 is NOT "manifest consistency" (CP02 ledger claim withdrawn; manifest snapshot stability is recorded under MOD-12 sub-obligations).
- **DISEASE_SIDE_SUB_OBLIGATIONS:** none.
- **EVIDENCE:** n/a.
- **DISPOSITION:** `NOT_APPLICABLE_WITH_REASON`
- **COMPLETENESS:** n/a
- **CENTRALLY_OWNED_RESIDUAL:** Sensor suspension policy centrally owned.
- **RELATED_SCR:** none
- **TEST_COUNT:** 0
- **RATIONALE:** No sensors exist in the disease side to suspend.

## MOD-07 — Refused removal of active/rollback/referenced artifacts + safe retirement

- **CANONICAL_ID:** MOD-07
- **CANONICAL_TEXT:** "Refused removal of active/rollback/referenced; safe retirement" (V4 line 186).
- **APPLICABILITY_TO_DISEASE_SIDE:** Partially applicable. **Correction (R01):** MOD-07 is NOT merely "absence of remove/retire/delete/unregister functions" (CP02 ledger claim narrowed); the canonical requirement also includes refused-removal behavior and safe retirement.
- **DISEASE_SIDE_SUB_OBLIGATIONS:** (a) supported surface exposes no removal/retirement operation; (b) out-of-contract deletion of the active entry fails closed (no fallback, loud error); (c) original registry/artifacts remain intact after probes.
- **EVIDENCE:** `LC::test_obligation_no_removal_api_exists`, `LC::test_obligation_select_model_fails_closed_manifest_snapshot` (fail-closed part), `F04::test_mod07_active_entry_removal_attempt_fails_closed`, `F04::test_mod07_original_registry_intact_after_removal_probe`.
- **DISPOSITION:** `PARTIAL_APPLICABLE_PROOF`
- **COMPLETENESS:** Disease-side surface + fail-closed behavior verified; canonical refused-removal/retirement procedure incomplete.
- **CENTRALLY_OWNED_RESIDUAL:** System-level refused-removal enforcement and safe-retirement procedures across all components are centrally owned.
- **RELATED_SCR:** none
- **TEST_COUNT:** 4
- **RATIONALE:** The supported surface cannot delete, and unsupportable deletion fails closed; full canonical retirement semantics exceed the disease lane.

## MOD-08 — Transport adapter

- **CANONICAL_ID:** MOD-08
- **CANONICAL_TEXT:** "Transport adapter" (V4 line 187).
- **APPLICABILITY_TO_DISEASE_SIDE:** Not applicable within A2 scope.
- **DISEASE_SIDE_SUB_OBLIGATIONS:** none (disease-side boundary is the HTTP multipart upload, governed by F01).
- **EVIDENCE:** n/a; `S4_F01_LEGACY_DISEASE_API=EXISTING_INDEPENDENT_ALLOWLIST_SEMANTICS_ACCEPTED_BOUNDED_SCOPE` documents future ESP32-CAM transport requirements as future-only.
- **DISPOSITION:** `NOT_APPLICABLE_WITH_REASON`
- **COMPLETENESS:** n/a
- **CENTRALLY_OWNED_RESIDUAL:** Transport adapters (MQTT/ESP32-CAM and any future camera transport) centrally owned; no camera/transport work in A2.
- **RELATED_SCR:** none (F01 decision recorded in ledger/report)
- **TEST_COUNT:** 0
- **RATIONALE:** A2 neither implements nor tests transport adapters; the legacy HTTP allowlist semantics are accepted as bounded scope (F01).

## MOD-09 — Concurrent activation, in-flight requests, rollback, restart

- **CANONICAL_ID:** MOD-09
- **CANONICAL_TEXT:** "Concurrent activation, in-flight requests, rollback, restart" (V4 line 188).
- **APPLICABILITY_TO_DISEASE_SIDE:** Partially applicable.
- **DISEASE_SIDE_SUB_OBLIGATIONS:** (a) bounded genuine-thread observations of `select_model` during activation/rollback cycles always see internally consistent (key → public version) pairs; (b) the deterministic pre-write sha recheck aborts concurrent registry modification before any write (recorded distinctly — deterministic rejection is NOT in-flight concurrency evidence); (c) version consistency at the routing boundary.
- **EVIDENCE:** `F04::test_mod09_bounded_concurrent_selection_version_consistency` (4 reader threads × 12 activation flips, zero violations), `LC::test_obligation_concurrent_registry_write_precheck_deterministic`.
- **DISPOSITION:** `PARTIAL_APPLICABLE_PROOF`
- **COMPLETENESS:** Bounded disease-side version-consistency sub-obligations only. **No MOD-09 acceptance claim is made.**
- **CENTRALLY_OWNED_RESIDUAL:** Shared locking design, restart atomicity, cross-component in-flight orchestration centrally owned; A2 adds no shared locking.
- **RELATED_SCR:** none
- **TEST_COUNT:** 2
- **RATIONALE:** Threaded consistency is proven for the disease routing boundary under bounded load; the full canonical requirement (restart, cross-component in-flight) is central.

## MOD-10 — Missing dependency fails closed

- **CANONICAL_ID:** MOD-10
- **CANONICAL_TEXT:** "Missing dependency fails closed" (V4 line 189).
- **APPLICABILITY_TO_DISEASE_SIDE:** Applies to disease-side dependencies.
- **DISEASE_SIDE_SUB_OBLIGATIONS:** (a) missing ultralytics never yields silent classifier fallback; (b) optional-component unavailability degrades ONLY via the explicit `DiseaseComponentUnavailable` contract (F02); contract/internal errors re-raise as 503, absent from degraded JSON.
- **EVIDENCE:** pre-A2 accepted `test_missing_ultralytics_never_silent_classifier_fallback` (read-only; the single skip in full regression is this test's pre-existing conditional), `SEAMS` F02 degraded-contract tests, `F03` contract-error partitions (wrong version/status → 503).
- **DISPOSITION:** `DISEASE_SIDE_SUB_OBLIGATION_VERIFIED`
- **COMPLETENESS:** Disease-side dependency paths (PARTIAL vs system-wide MOD-10).
- **CENTRALLY_OWNED_RESIDUAL:** Missing-dependency behavior of non-disease components centrally owned.
- **RELATED_SCR:** SCR-A2-01 (rejected as blanket conversion — see `shared-change-requests.md`)
- **TEST_COUNT:** ≥4 (disease slice)
- **RATIONALE:** Every disease-side missing/failed dependency path fails closed or degrades only through the single explicit contract; nothing fabricates success.

## MOD-11 — Permission/simulation vs physical authority

- **CANONICAL_ID:** MOD-11
- **CANONICAL_TEXT:** "Permission/simulation vs physical" (V4 line 190).
- **APPLICABILITY_TO_DISEASE_SIDE:** Applies to disease-side authority claims. **Correction (R01):** Rule5 advisory behavior ALONE does not establish MOD-03 or MOD-11.
- **DISEASE_SIDE_SUB_OBLIGATIONS:** (a) disease guidance carries `automatic_treatment=False`, `guidance_only_no_actuation=True`, `diagnosis_confirmed=False`, `agronomist_approved=False` on every path (classified, inconclusive, malformed); (b) no actuation path exists in the disease side; (c) workflow payloads never claim a confirmed diagnosis.
- **EVIDENCE:** `R5` authority tests, `F03::_assert_safe_envelope` (all partitions), `SEAMS` authority-flag tests, `F04::test_mod02_...` post-rollback authority assertions.
- **DISPOSITION:** `DISEASE_SIDE_SUB_OBLIGATION_VERIFIED`
- **COMPLETENESS:** Disease-side authority claims only (PARTIAL vs system-wide MOD-11).
- **CENTRALLY_OWNED_RESIDUAL:** Physical permission/simulation gating for rules R1–R4 and actuators centrally owned; no journey grants actuation (V4 §3).
- **RELATED_SCR:** none
- **TEST_COUNT:** ≥15 (authority assertions across partitions)
- **RATIONALE:** The disease side can only ever advise; authority flags are enforced by the real consumer code on every tested path — but the canonical requirement spans physical permission systems owned centrally.

## MOD-12 — Stable integration snapshots

- **CANONICAL_ID:** MOD-12
- **CANONICAL_TEXT:** "Stable integration snapshots" (V4 line 191).
- **APPLICABILITY_TO_DISEASE_SIDE:** Applies to disease-side snapshot surfaces. **Correction (R01):** stable client-envelope/integration snapshots belong to MOD-12 (not MOD-06).
- **DISEASE_SIDE_SUB_OBLIGATIONS:** (a) repeated `manifest()` reads are deep-equal and mirror registry active selections; (b) the HTTP response envelope key set is stable across activation and rollback; (c) snapshot reads do not mutate state.
- **EVIDENCE:** `LC::test_obligation_select_model_fails_closed_manifest_snapshot`, `F04::test_mod02_plugin_activation_routing_rollback_with_real_frozen_inference` (`set(b1) == set(b0) == set(b2)`), `F03` envelope stability across all partitions.
- **DISPOSITION:** `DISEASE_SIDE_SUB_OBLIGATION_VERIFIED`
- **COMPLETENESS:** Disease-side snapshot sub-obligations (PARTIAL vs system-wide MOD-12).
- **CENTRALLY_OWNED_RESIDUAL:** Snapshot contracts of unrelated APIs, clients, transports, workflows and persistence centrally owned.
- **RELATED_SCR:** SCR-A2-02 (deferred to central API compatibility review)
- **TEST_COUNT:** 3
- **RATIONALE:** Disease-side snapshots are stable and read-only; the canonical requirement covers all integration surfaces and is not accepted here.

---

## Summary table

| MOD | Canonical (frozen) | Disposition | Tests |
|-----|--------------------|-------------|-------|
| MOD-01 | register + wrong-digest reject | DISEASE_SIDE_SUB_OBLIGATION_VERIFIED | 6 |
| MOD-02 | activation → routing → rollback | DISEASE_SIDE_SUB_OBLIGATION_VERIFIED | 4 |
| MOD-03 | R1–R5 reviewed candidates/checksum/selection/rollback | PARTIAL_APPLICABLE_PROOF (rule-lifecycle tests only; disease MODEL lifecycle excluded) | 5 |
| MOD-04 | rule graph | NOT_APPLICABLE_WITH_REASON | 0 |
| MOD-05 | sensor calibration | NOT_APPLICABLE_WITH_REASON | 0 |
| MOD-06 | optional sensor suspension | NOT_APPLICABLE_WITH_REASON | 0 |
| MOD-07 | refused removal + safe retirement | PARTIAL_APPLICABLE_PROOF | 4 |
| MOD-08 | transport adapter | NOT_APPLICABLE_WITH_REASON | 0 |
| MOD-09 | concurrent activation/in-flight/rollback/restart | PARTIAL_APPLICABLE_PROOF | 2 |
| MOD-10 | missing dependency fails closed | DISEASE_SIDE_SUB_OBLIGATION_VERIFIED | ≥4 |
| MOD-11 | permission/simulation vs physical | DISEASE_SIDE_SUB_OBLIGATION_VERIFIED | ≥15 |
| MOD-12 | stable integration snapshots | DISEASE_SIDE_SUB_OBLIGATION_VERIFIED | 3 |

**Explicit non-claims:** no system-wide MOD acceptance; no S3/S4-integrated acceptance; MOD-03/MOD-11 are not established by Rule5 advisory behavior alone; MOD-03 is not established by disease MODEL lifecycle (only by rule-lifecycle sub-obligations); MOD-09 has no acceptance claim; MOD-04/05/06/08 are out of disease-side scope by canonical definition, not by convenient reading.
