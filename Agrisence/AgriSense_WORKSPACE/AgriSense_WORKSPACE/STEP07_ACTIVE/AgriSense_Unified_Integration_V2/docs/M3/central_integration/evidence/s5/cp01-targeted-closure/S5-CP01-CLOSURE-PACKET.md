# S5 CP01 — Targeted Compatibility Closure

**Checkpoint:** `CENTRAL_S5_CP01_TARGETED_COMPATIBILITY_CLOSURE`
**Status:** `CP01_COMPLETE_PENDING_CENTRAL_S5_FINAL_REVIEW`

## §1 Entry and executed identity

| Field | Value |
|---|---|
| `ENTRY_HEAD` | `36936396e4a59f20651fb79a71ee5d473df50891` |
| `ENTRY_TREE` | `9ab3b5c2b76778cbe93aa4bdd5eb4e0f2de7d9c1` |
| `EXECUTED_CANDIDATE_HEAD` | `9735d2233608b47b5a383dae92a16a25f2f61d8e` |
| `EXECUTED_CANDIDATE_TREE` | `f00e419867ed37bacef1728f9b776e4ecf560b64` |
| Parent of executed candidate | `36936396e4a59f20651fb79a71ee5d473df50891` (= `ENTRY_HEAD`) |
| Branch | `arena/b7904c38-agrisence` |
| Changed paths vs entry | 2 (`tests/test_f02_b3_2_s3_c01_scratch_controls.py`, `tests/_s5_aftermath_probe.py`) |
| `PUBLISHED_HEAD` | `e7af58c91133a0d185fc3f2d9df1499db6fa223a` (adds this packet; child of the executed candidate) |

`EXECUTED_CANDIDATE_HEAD` names the commit **every measurement in this packet was
actually taken on**. `PUBLISHED_HEAD` is its child and contains only the evidence
documents themselves, so no measurement is attributed to a commit that did not
produce it.

The executed candidate is a single commit directly on top of the verified entry
commit, and the candidate was committed **and pushed before** any of the
attributable live measurements below were taken.

### §1a Additive correction to the CP00 publication identity

The S5 record carried the CP00 publication identity as `0647e6c`. That commit
built the s5 tree objects but did **not** attach them; it is not the accepted
publication. The accepted CP00 publication identity is:

- `PUBLISHED_HEAD` **`36936396e4a59f20651fb79a71ee5d473df50891`**
- `PUBLISHED_TREE` `9ab3b5c2b76778cbe93aa4bdd5eb4e0f2de7d9c1`
- Commit chain: `3792303` → `0647e6c` (s5 tree built, not attached) → `75c10fa` (s5 tree attached, 7 files) → `3693639` (S5 packet + manifest, 9 files total)

This is recorded additively. No history was rewritten. The manifest lists
**eight** artifacts, and the manifest file itself makes **nine** committed files
in the S5 evidence directory. The figure is not nine listed and not seven.

## §2 S5-INC-01 — the defect and its correction

### §2a Measured defect (CP00)

Sequential probes on the CP00 candidate:

| Probe | `COMPOSED=0` | `COMPOSED=1` |
|---|---|---|
| A6 | 7 failed / 1 passed | 1 failed / 7 passed |
| A7 | 7 failed / 1 passed | 8 passed |

Neither mode was clean. Central required the actual reason for A6's residual
composed failure, and this checkpoint establishes it.

### §2b Root cause

Python audit hooks added with `sys.addaudithook` **cannot be uninstalled** through
any supported API. The standalone branches of A4, A6 and A7 installed
process-wide hooks — `sys.addaudithook(...)` in A4 and
`database_isolation.install_sqlite_open_guard(config)` in A6/A7. A synthetic
policy whose guarded root was `/tmp/a3-tmp` therefore stayed live for the
remainder of that interpreter.

Consequence, now measured directly rather than inferred: whichever test file ran
*second* in a shared pytest process faced a stale synthetic policy scoped to
`/tmp/a3-tmp`, and its legitimate temporary SQLite databases were refused. That
is why ordering mattered — and it is the reason A6's residual composed failure
was not an A6 defect at all but contamination from an earlier control in the same
process.

### §2c Correction (test-only)

Each synthetic policy is now installed in a **fresh bounded child process** that
dies with its hook:

- the child verifies the exact `database_isolation` helper **origin path and
  SHA-256** before importing and installing it;
- the actual guard is installed **before** the connection under test is opened;
- the child must produce **both** a permitted and a prohibited outcome, so a
  blanket refusal cannot pass as success;
- refusal must be the **causal `DatabaseIsolationError`** — a generic
  `OperationalError` or a nonexistent-file refusal is explicitly not accepted;
- the parent requires the **observed child exit status** plus structured JSON
  evidence, including that the child PID differs from the parent and that the
  helper hash matched.

A4's observational open-event hook was already process-wide and is isolated the
same way. Its record now states plainly that an observational `open`-event hook
demonstrates that the interpreter can observe file opens and does **not** prove
the full SQLite protection mechanism, which A6/A7 exercise.

Structural proof: `sys.addaudithook` and `install_sqlite_open_guard` appear **only
inside the child script string literal**. `tests/_s5_aftermath_probe.py` runs last
in the same pytest process and opens an arbitrary `/tmp` SQLite file; it passes,
proving no hook survived. Together with the eleven controls that is 12 passed.

### §2d Resource allocation and cleanup

Allocation is fresh and exclusive (`mkdir(..., exist_ok=False)`). A pre-existing
directory is never adopted, chmod-ed, unlinked or recursively cleaned, so an
unknown-ownership directory can never be damaged. Every directory the suite
creates is tracked in `_OWNED`/`_SENTINELS` and teardown touches only those. The
composed launcher's own run-bound scratch is excluded from cleanup.

A7 uses **explicitly allocated disposable owner-sentinel fixtures** placed
*outside* the synthetic guarded root — a file inside the permitted domain would be
allowed by design and would test nothing. Their bytes are hashed before and after,
so "refused before mutation" rests on measurement rather than on an absent path.

### §2e What was preserved

Production `scripts/f02_b3_2_runtime/database_isolation.py`, the A3 guard and the
composed bootstrap are **unmodified**. `PRODUCTION_AUDIT_HOOK_DISABLEMENT=PROHIBITED`
is honoured: no hook is ever restored, disabled or removed. Only the test file and
one new test-only probe were changed.

## §3 Controls A–K (executed through the approved A3 launcher)

Every row below was dispatched through `recover.py case` — the approved A3 wrapper
with same-process bootstrap — under a **fresh candidate-bound authority nonce**.
`AGRISENSE_R4_ISOLATION_ACTIVE=1` was never used as a substitute.

| Control | Population | Passed | Failed | Post-state |
|---|---|---|---|---|
| A+B standalone (scratch 11, r17 7) | 18 | 18 | 0 | n/a (direct) |
| A+B ordered, composed (scratch → r17) | 18 | 18 | 0 | PASS |
| B+A ordered, composed (r17 → scratch) | 18 | 18 | 0 | PASS |
| F original database-isolation controls | 8 | 8 | 0 | PASS |
| G startup safety (standalone + composed) | 24 | 24 | 0 | PASS |
| H isolation/scope validators | 68 | 68 | 0 | PASS |
| CF05 scope and identity | 44 | 44 | 0 | PASS |
| CF06 time authority | 15 | 15 | 0 | PASS |
| Rule2 consumer boundary | 46 | 46 | 0 | PASS |
| J1–J6 crosswalk | 17 | 17 | 0 | PASS |
| **Total** | **258** | **258** | **0** | **all PASS** |

Both orderings pass **18/18** under the real launcher. Same-process ordering
pollution is therefore eliminated by construction, not hidden by reordering: the
suite now contains no hook that can outlive the control that installed it.

## §4 CF05 — farm/crop/cycle/session/device identity

Freshly executed (CP00 left this static). Nodes were **selected**, not whole files.

| Dimension | Evidence node |
|---|---|
| Trusted source | `test_m1_scope_contract.py::test_weather_location_from_trusted_farm_config` |
| Authorized binding | `::test_response_provenance_identifies_effective_scope` |
| Cross-farm isolation | `::test_two_farms_six_readings_do_not_mix`, `::test_cross_scope_light_history_is_isolated`, `::test_scoped_irrigation_state_is_isolated` |
| Missing / contradictory identity | `::test_conflicting_farm_between_climate_and_irrigation_rejected`, `::test_conflicting_plot_between_climate_and_irrigation_rejected`, `::test_explicit_invalid_blank_scope_rejected`, `::test_request_override_of_pinned_trusted_scope_rejected` |
| Legacy unscoped input preserved | `::test_legacy_unscoped_request_still_works` |
| Crop identity, no fallback | `test_api_crop_routing.py::test_unknown_crop_does_not_fall_back_to_tomato_model`, `::test_cucumber_crop_uses_its_own_real_ensemble_through_api`, `test_crop_model_router.py::test_registry_rejects_unregistered_crop` |
| Cycle/session/device authority | `test_f02_b2_3_sessions.py::test_authority_does_not_trust_claimed_node`, `::test_authority_change_invalidates_current_session_atomically` |
| Pre-DB refusal | `test_f02_b3_2_s3_r11_scope.py::test_policy_malformed_scope_cannot_update_absent_resource`, `::test_scope_rejected_before_db_access_all_pump_boundaries`, `::test_scope_typed_evidence_keeps_original_guard_diagnostic` |

**Disposition: `DEMONSTRATED_BY_FRESH_EXECUTION` — 44 passed, 0 failed.**

## §5 CF06 — trusted time authority

Two source findings must be stated plainly, because they change what may be claimed:

1. `tests/test_moisture_timestamp_cases.py` defines **zero pytest nodes**. It is a
   `main()` demo using `datetime.now()`, a non-deterministic clock. It is **not**
   evidence of anything and is not counted in any population here.
2. `test_moisture_timestamp_cases.py` therefore cannot supply CF06 evidence; the
   applicable executed nodes come from `test_p0_1_trusted_timezone.py`,
   `test_m1_weather_eligibility.py` and `test_p1_1_provisional_weather.py`.

| Dimension | Evidence node |
|---|---|
| Trusted timezone | `test_p0_1_trusted_timezone.py::test_default_timezone_is_utc` |
| Missing/invalid timezone refused, not defaulted | `::test_unparseable_timezone_rejected_not_silently_defaulted`, `::test_non_timezone_values_rejected` |
| UTC/local-day boundary | `::test_daily_rollover_uses_cairo_date_not_utc_date`, `::test_two_events_same_cairo_day_accumulate_not_split_by_own_offset`, `::test_timestamp_offset_never_controls_the_day` |
| Observation time, missing/invalid timestamp | `::test_record_rejects_naive_timestamp`; `test_m1_weather_eligibility.py::test_missing_timestamp_is_not_eligible`, `::test_unparseable_timestamp_is_not_eligible` |
| Fresh input accepted | `test_m1_weather_eligibility.py::test_fresh_trusted_celsius_key_is_eligible` |
| Future refusal | `::test_future_dated_observation_is_not_eligible`; `test_p0_1_trusted_timezone.py::test_record_rejects_future_timestamp` |
| Stale handling, never scored | `::test_stale_observation_is_not_eligible_and_never_scores`; `test_p1_1_provisional_weather.py::test_direct_stale_timestamp_reading_is_never_scored_or_provisional`, `::test_api_workflow_stale_timestamped_weather_is_never_scored_or_provisional` |

Degradation carries **no unintended authority**: stale and future observations are
not merely flagged, they are ineligible to score. No production clock or freshness
threshold was changed; the deterministic clock helper was used by identity only.

**Disposition: `DEMONSTRATED_BY_FRESH_EXECUTION` — 15 passed, 0 failed.**

## §6 FC01–FC05 finite inventory

| Field | Disposition |
|---|---|
| Field identities | Typed B3.1 evidence is distinguished from legacy scalars throughout; identity retained, not converted. |
| Units | `test_quantity_and_unit_are_not_interchangeable`; `test_m3_b_feature_unit_validation.py` (executed). |
| Shapes | `test_actual_mapping_and_merge_reject_evidence_objects`; dimension checks. |
| Applicability | `test_estimate_and_plain_quantity_remain_ineligible`; scope/quality/profile/future checked without invented freshness. |
| Active / rollback versions | Rule2 `active = rule2_comprehensive_v3`, `rollback = rule2_comprehensive_v2`. |
| Missing / degraded dispositions | `test_unavailable_climate_does_not_suppress_independent_rule4`; unavailable disease inference preserves unrelated monitoring. |
| Unsupported input behaviour | `test_unsupported_crop_model_does_not_block_real_independent_rule4`; `test_unsupported_disease_crop_has_no_fallback`. |
| Consumer boundary | `test_actual_model_validator_rejects_evidence_before_numeric_conversion`. |
| Actual test evidence | 46 passed, 0 failed (executed §3). |

### §6a Rule2 `guard_consumer_evidence` — positive/negative control

Static reading of `guard_consumer_evidence` is source evidence only. The executed
controls bind it:

- **Negative (refusal):** `test_actual_model_validator_rejects_evidence_before_numeric_conversion`
  and `test_b31_evidence_is_rejected_in_shared_actual_rule_reading_validator` prove
  unsupported typed evidence is refused **before** numerical consumption, raising
  `EvidenceNotEligible` while retaining the original object identity and path.
- **Negative (no correction):** `test_bme_method_mismatch_is_reported_not_corrected`,
  `test_contradictory_and_missing_float_states_cannot_be_tank_percentage`.
- **Positive (legitimate legacy preserved):** `test_existing_cycle_exposes_unverified_legacy_disposition`
  and `test_legacy_status_does_not_claim_fixture_or_physical_proof` confirm
  source-authorized legacy scalar input still flows, labelled
  `legacy_scalar_unverified`, with no physical-model eligibility and **no actuator
  authorization**.

Legacy scalar regression is thereby preserved as a compatibility path and is **not**
reclassified as a trusted sensor ingress route.

## §7 Family dispositions

| Family | Disposition |
|---|---|
| CF01 | `DEMONSTRATED_IN_ACCEPTED_S4` |
| CF02 | `DEMONSTRATED_IN_ACCEPTED_S3_S4` |
| CF03 | `STATIC_EVIDENCE_ONLY` |
| CF04 | `STATIC_EVIDENCE_ONLY` |
| CF05 | **`DEMONSTRATED_BY_FRESH_EXECUTION`** (44 passed) |
| CF06 | **`DEMONSTRATED_BY_FRESH_EXECUTION`** (15 passed) |
| CF07 | `DEMONSTRATED_IN_ACCEPTED_S3` |
| CF08 | `STATIC_EVIDENCE_ONLY` |
| CF09 | `DEMONSTRATED_IN_ACCEPTED_S3` |
| CF10 | `DEMONSTRATED_IN_ACCEPTED_S4` |
| CF11 | `STATIC_EVIDENCE_ONLY` |

No family was promoted without execution. CF03/CF04/CF08/CF11 remain static and are
reported as such.

## §8 J1–J6 crosswalk

Executed `test_six_journey_contracts.py` + `test_m1_six_journey_config.py` — 17 passed.

| # | Journey | Status | Honest limit |
|---|---|---|---|
| J1 | open_field · plant_selected_crop | `partial_assessment`, actuator false | Rule 3/4, disease skipped by design |
| J2 | open_field · recommend_crop | `partial_assessment`, actuator false | ranked discovery only |
| J3 | open_field · monitor_existing_crop | `monitoring_partial_without_image`, actuator false | disease/Rule5 skipped without image |
| J4 | greenhouse · plant_selected_crop | `partial_assessment`, actuator false | weather is context only |
| J5 | greenhouse · recommend_crop | `partial_assessment`, actuator false | weather is context only |
| J6 | greenhouse · monitor_existing_crop | `monitoring_partial_without_image`, actuator false; Rule4 simulation `provisional_unverified_not_for_production` | Rule 4 independent; climate not requested |

Downstream components that are unimplemented are recorded as **dependencies**, not
as working features. No M3-G claim is made.

## §9 Downstream dependency matrix

| Dependency | State | Consequence |
|---|---|---|
| Rule 3 / climate model in offline capture | skipped in offline capture; covered by suite | J6 climate path is dependency-bound |
| Disease model + Rule 5 | skipped without an uploaded image | J3/J6 report `disease_model_no_image` |
| Rule 4 simulation | `provisional_unverified_not_for_production` | no actuator authority |
| Real sensor ingress | not implemented | legacy scalars stay `legacy_scalar_unverified` |
| F02-B4 production implementation | **not started** | out of scope for S5 |

`F02_B4_READINESS = NOT_READY` — dependency-bound on real sensor ingress,
provisional Rule 4 promotion and the RT02 clean-host qualification.

## §10 RT01 / RT02

- **RT01 — `APPLICABLE_TO_CURRENT_RUNTIME`.** Runtime `3.12.12`, pytest `9.2.0`,
  OpenSSL `3.0.20`, `Linux-6.1.158+-x86_64-with-glibc2.36`, 123 frozen package
  entries, executable sha256 `2fbe83b4377251640d150ecba193695e21a3e0b55d88ed9c97a615e1243c7d52`.
  Qualification measured `2026-12-03` from the runtime reconstructed in this
  checkpoint. The qualification record does **not** bind a candidate head; it is a
  runtime identity, and every measurement in this packet was taken on it.
- **RT02 — `OPEN_SEPARATE_CLEAN_HOST_QUALIFICATION`.** Not closed here. The
  deployment items that depend on it: production runtime deployment, host-level
  environment reproducibility, F02-B4 production readiness, and any claim that the
  measured isolation behaviour holds outside this sandbox.

## §11 A4/A5/A6/A7 dependency matrix

| Control | Depends on | Disposition |
|---|---|---|
| A4 | bounded child + observational hook | `ISOLATED_CHILD_OBSERVATION`; explicitly **not** proof of the protection mechanism |
| A5 | sibling run-id scratch derivation | `DEMONSTRATED` (refused for foreign run, accepted for its own) |
| A6 | child-installed real guard; both directions | `DEMONSTRATED` — prohibited refused with causal `DatabaseIsolationError`, permitted allowed |
| A7 | disposable sentinels outside guarded root; bytes before/after | `DEMONSTRATED` — refused before mutation, bytes identical |

A6 and A7 both demonstrate **prohibited arbitrary-DB refusal** and **permitted
exact run-bound scratch access**, which is the pair Central required.

## §12 Unprovable provenance (disclosed)

- Historical node-by-node attribution for the 7,816 population is **not** claimed;
  7,804 was a planning figure only.
- The Q01 reviewed-binding producer is `NOT_RECORDED`.
- The runtime qualification does not bind a candidate head.

## §13 Integrity

| Item | Value |
|---|---|
| `PUBLISHED_HEAD` | `e7af58c91133a0d185fc3f2d9df1499db6fa223a` |
| `PUBLISHED_TREE` | `f1b450a3cc80d0411daa958e2a0803542c7857cc` |
| `ACTUAL_REMOTE_HEAD` | `e7af58c91133a0d185fc3f2d9df1499db6fa223a` |
| Frozen S4 | `379230384013e66e8ce77c785c70fb3465edf828` / tree `88e566dfddd53bf2e498b2d3bd8ba0a501d5f234`, still an ancestor |
| Unauthorized refs | `arena/d047b5b9-agrisense`, `91ff1cf`, PR #7 untouched |

## §14 Remaining blockers

1. **RT02** `OPEN_SEPARATE_CLEAN_HOST_QUALIFICATION` — no clean-host deployment
   qualification has been executed.
2. **F02-B4 readiness** `NOT_READY` — production implementation not started by design.
3. **CF03/CF04/CF08/CF11** remain `STATIC_EVIDENCE_ONLY`.
4. Downstream dependencies in §9 remain unimplemented.

## §15 Status

`CP01_COMPLETE_PENDING_CENTRAL_S5_FINAL_REVIEW`

All authorized CP01 work is executed and measured. The S5-INC-01 defect is corrected
and demonstrated fixed in both orderings under the real launcher. No production
source, guard, scientific artifact or protected schema was modified. S5 final
acceptance remains **RESERVED** to Central.
