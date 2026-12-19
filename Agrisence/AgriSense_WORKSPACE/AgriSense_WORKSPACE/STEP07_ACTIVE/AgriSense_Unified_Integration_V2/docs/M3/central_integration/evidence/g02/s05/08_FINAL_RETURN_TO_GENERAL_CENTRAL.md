# GC-G02 S03 — FINAL RETURN TO GENERAL CENTRAL

**Status: S03 complete as a bounded cycle, returned for Central review. Nothing is claimed as
accepted. Every token below is FALSE or unaccepted.**

Branch `arena/92fe256e-agrisence`, head at packet publication `8423e4c9` plus this
evidence-only commit. No merge, no force push, no deployment, no actuation, no protected-
reference change, no new lane, no change to any other lane's working tree.

This cycle existed to answer the findings Central raised against S02. Each finding below is
answered by a named control that fails if the answer regresses — not by prose.

---

## 1. The findings, and where each was answered

| # | S02 finding (Central) | Answer | Checkpoint | Named control |
|---|---|---|---|---|
| 1 | the typed owner-thread projection was never supplied by the production entry, so `OPERATIONAL_GATEWAY_SCHEDULER_COMPOSITION` was `NOT_YET_PROVEN` | the **real supervised gateway** runs it: broker over mutual TLS, contained child, the gateway's own executor on its own owner thread, recurring cycles, clean SIGTERM shutdown, durable state a restart resumes | CP01 | `test_the_operational_gateway_projects_on_its_own_owner_thread` |
| 2 | authority was re-derived before a queue but not at the protected effect's boundary; a reclaim could be ordered *between* the last read and the commit | `EffectBoundary` / `ProjectionGuard`: one transaction validates owner, token, fence, deadline and authority and is held until the domain commit is durable | CP02 | `test_the_boundary_excludes_a_concurrent_completion…`, `test_a_replaced_worker_cannot_write_after_its_fence…` |
| 3 | a capture request could be created outside the job's claim | `record_camera_request(claim=…)` is mandatory and fenced; scope is read from the job row inside the same transaction | CP02 | `test_a_capture_request_cannot_be_created_outside_its_claim` |
| 4 | a lease could be lost mid-work, and an expired lease could still write | renewal is fenced and refuses an already-expired deadline; an expired lease cannot write the effect | CP02 | `test_long_running_work_renews_its_lease…`, `test_an_expired_lease_cannot_be_used_to_write_the_effect` |
| 5 | the status view returned every tenant's workers and camera requests; farm membership did not inherit plots; a revision was authorized against the body's scope; read/decide/write were separate; family×mode permissions were unenforced; whole rows leaked; the allocation path was used as given; `execution_independent_of_api` was metadata | all eight corrected: scope-filtered views and minimal fields; `selection_constraints` inheritance; identity-scoped revision authorization; `expect_scope`/`expect_revision` checked inside the write; `G02_FAMILY_MODES` map onto accepted G01 permissions; canonical 0700 allocation with `G02_BINDING_MISMATCH`; the metadata flag is gone and a worker process that cannot import the API is the causal control | CP03 | eight controls in `test_g02_s03_api_scope.py` |
| 6 | Rule 4 (irrigation) trusted caller inputs, schedule-declared readings, and a caller-supplied tank unit | readings come from the authoritative sensor/G01/F02 path only; `tank_unit` is derived from the reservoir reading's own unit; caller tunables are refused by name; outside evidence absence is recorded, never fabricated | CP04 | 11 controls in `test_g02_s03_evidence.py` |
| 7 | the dual-window climate controls did not use the accepted controller's simulation lane with provenance discipline | the accepted `vent_controller` runs it with `READING_PROVENANCE_ALLOWED`; both windows are independent and neither takes a payload reading | CP04 | climate controls retained + provenance table in `cp04_authoritative_inputs.md` |
| 8 | camera "readiness" was *a module name imports* (`AGRISENSE_G03_CAMERA_CONSUMER=json` produced `issued` + a receipt); the request identity was random per call; the binding was not the pinned one; pending was indistinguishable from a produced capture | readiness requires the **pinned P6 commit** to verify from the Git object database *and* a G03 consumer to exist (it does not); an importable module is refused by name; the request identity is derived, so creation is one-time and the read-back row is returned; the row carries the `CaptureBinding`, the contract version and the pin status; `image_state/inference_state = NONE`, `delivery = NOT_AUTHORIZED`, no receipt | CP05 | `test_an_importable_module_is_refused_by_name_not_promoted`, `test_the_request_identity_is_stable_and_creation_is_one_time`, `test_the_request_carries_the_pinned_capture_binding`, `test_a_pending_request_is_not_an_effect_and_fabricates_nothing` |
| 9 | terminal and uncertain outcomes were never offered to a consumer; the producer half of P7 did not exist | `services/g02/handoff.py`: `g02-p7-handoff/1` events with an exact crosswalk, stable identity, durable in this allocation's audit state, deduplicated by primary key, exportable and readable back; no severity, recipient, channel or delivery is invented | CP05 | `test_a_blocked_outcome_is_offered_exactly_once`, `test_re_emission_is_deduplicated_by_identity`, `test_export_and_readback_round_trip_a_versioned_stream` |
| 10 | A06 population discipline: any authoritative open must be a declared member | every operation id is classified — **13** scheduler-store (reconciled), **2** owner-store (delegated to F02/G01), undeclared = census failure; the native suite passes only when reconciliation **and** classification both pass | CP06 | `test_the_native_suite_reconciles_and_classifies`, `test_an_undeclared_operation_id_is_a_census_failure` |
| 11 | CP03 residual: the `enabled` route 404'd before admission, so a foreign and an unknown id answered differently (CWE-639) | decided and fixed: a scope refusal answers exactly like an unknown id; `401`/`503` untouched; the legitimate member path proven intact | CP06 | `test_a_foreign_schedule_is_indistinguishable_from_an_unknown_one`, `test_a_member_can_still_disable_its_own_schedule` |
| 12 | S02's 30 s soak could not show renewal or a supervisor restart; a cross-suite harness leak was disclosed but unfixed | 300 s measured soak with a supervisor `SIGKILL` mid-lease and a restart that recovers from evidence; renewal proven inside the soak; the leak fixed at its cause in test support | CP07 | `test_the_integrated_soak_survives_a_supervised_sigkill`, `test_the_combination_that_used_to_leak_now_passes_in_one_process` |

## 2. Checkpoints and commits

| checkpoint | delivered | commit |
|---|---|---|
| CP01 | operational gateway composition, proven natively | `ef1821e8` |
| CP02 | effect ordering and fencing through the protected effect | `3df28f78` |
| CP03 | scoped, versioned interface with identity-scoped revision guards | `6f204a80` |
| CP04 | authoritative sensor inputs, dual-window climate provenance, bounded soil/nutrition evidence adapter | `f5fefe3b` |
| CP05 | pinned P6 camera conformance; P7 producer-side handoff | `ea5d7a87` |
| CP06 | A06 reclassification, native A06 suite, enumeration decision | `bee6c054` |
| CP07 | 300 s integrated soak, supervised `SIGKILL` restart, harness-leak fix | `8423e4c9` |
| CP08 | this packet | evidence only |

## 3. Evidence, with the numbers

| what | number | where |
|---|---|---|
| G02 lane | **138 passed, 3 skipped, 0 failures** | `junit-g02-cp07.xml` |
| G01 regression (includes the A6 campaigns) | **373 passed** | `junit-g01-cp07.xml` |
| integrated soak (gated, executed) | **300.9 s** measured, 602 jobs, 301 completed, 301 blocked, **602 / 602 unique occurrences**, 301 handoff events, **147 lease renewals** | `junit-g02-soak.xml` |
| native A06 suite | **13/13 operations**, 17/17 root opens, 0 failures, classification `13 reconciled / 2 delegated / 0 undeclared`, `verdict_ok=true` | `a06_native_qualification.json` |
| runtime identity | unchanged: `2fcde1483f6fc16b88b3dbe15521e4188fe1a294ddc4ad84a95ae408d300f860`, 73,340 entries | `runtime_fingerprint.json` |
| P6 conformance | pin `d14cd7a4…` verified from Git objects, interface `IF-G02-01`, status **PROPOSED / NONDEPLOYABLE** | `cp05_p6_conformance_p7_handoff.md` |
| P7 handoff | `g02-p7-handoff/1`, deduplicated, exportable (`0600`, fsynced), readback verifies version and identity | `cp05_p6_conformance_p7_handoff.md` |

The three skips are gated controls (S02 soak, S02 campaign, S03 soak). Each was **executed**
with a real time budget in this cycle and is quoted above from its own run; a gated control
reports `skipped`, never `passed`, so a suite run can never be mistaken for a soak run.

## 4. Honest negatives — what this cycle does **not** claim

1. **G03 does not exist.** The camera family is fully connected to a *proposed* interface and
   stops there: every occurrence ends `blocked / CAMERA_CONSUMER_UNAVAILABLE` with a durable
   pending request. No image, receipt or inference result is fabricated anywhere, and the
   consumer switch cannot be satisfied by an importable module.
2. **P7/G04 adoption is pending.** G02 supplies the producer half only. There is no delivery,
   no recipient, no channel, no severity, and no notification attempted.
3. **The P6 interface is proposed, not approved.** G02 conforms to the pinned register; when
   Central adopts a different `CaptureBinding`, `resolve()` raises
   `P6_INTERFACE_FIELDS_CHANGED` and CP-n must re-pin. There is no silent fallback.
4. **The two owner-store reads are delegated, not reconciled here.** `g02-scheduler-vent-read`
   (F02) and `g02-authority-binding-read` (G01) are named, opened through the accepted owner
   opener, and explicitly outside the G02 population. Their reconciliation belongs to the lane
   that owns those stores.
5. **Climate is still not in the campaign.** Its operational reader needs a live F02-C channel
   set the synthetic sandbox does not contain; CP04's dedicated controls prove the path against
   a real vent state store instead. The campaign covers three families, not five.
6. **Movement recommendations remain blocked** for lack of weather-safety evidence; the
   climate lane runs in the accepted controller's simulation lane with `PHYSICAL_ENABLEMENT`
   unchanged.
7. **Soil/nutrition evidence arrives out of band.** The adapter is bounded (`EVIDENCE_DIR`,
   90-day maximum age), but this milestone ships no ingest transport.
8. **The soak is one host, one process per lifecycle.** It proves durability across `SIGKILL`
   and across ~600 cycles; it does not prove host loss, real clock steps, or multi-host
   contention, and it does not inject faults at random.
9. **Environment-variable spelling asymmetry** (`AGRISENSE_G02_ROOT` vs `AGRISENCE_G01_DB`) is
   recorded, not renamed: renaming a deployment interface is not an evidence-cycle change.

## 5. What a demanding reviewer should re-run

```
D=$(mktemp -d); chmod 700 "$D"
python -B scripts/g01/g02_s03_a06_native.py "$D" report.json          # reconciliation + census
G02_S03_SOAK_SECONDS=300 pytest tests/g02/test_g02_s03_soak.py -q -s   # 5-minute soak + SIGKILL
G02_SOAK_SECONDS=30 pytest tests/g02/test_g02_s02_soak.py -q -s        # S02 soak, still green
G02_CAMPAIGN_SECONDS=60 G02_CAMPAIGN_REPORT=r.json \
  pytest tests/g02/test_g02_s02_campaign.py -q -s                      # S02 campaign, still green
pytest tests/g02 -q                                                    # 138 passed, 3 gated skips
pytest tests/g01 -q                                                    # 373 passed
```

`scripts/g01/g02_s03_a06_native.py` and every gated control exit non-zero on any invariant
failure. The P6 conformance claim can be re-checked without running anything else:

```
git cat-file -t d14cd7a4b8fbd6537912ef7c57d79a3f92d53de1      # commit
git cat-file -p d14cd7a4…:…/P6-camera-inference/INTERFACE_REGISTER.md | grep -A4 IF-G02-01
```

## 6. Tokens

```
G02_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW
G03_STARTED=FALSE
G04_STARTED=FALSE
P6_INTERFACE=PROPOSED_NONDEPLOYABLE
G02_P6_CONFORMANCE=IMPLEMENTED_AGAINST_PINNED_PROPOSED_INTERFACE
G02_P7_PRODUCER_HANDOFF=IMPLEMENTED_DURABLE_SCOPED_VERSIONED
G04_CONSUMER_ADOPTION=PENDING_G04
LIVE_NOTIFICATION_DELIVERY=NOT_AUTHORIZED
G02_A06_POPULATION=13_RECONCILED_2_DELEGATED_0_UNDECLARED
TERM1_ACCEPTED=FALSE
GATE_SW_ACCEPTED=FALSE
GATE_FULL_ACCEPTED=FALSE
PHYSICAL_ENABLEMENT=FALSE
```
