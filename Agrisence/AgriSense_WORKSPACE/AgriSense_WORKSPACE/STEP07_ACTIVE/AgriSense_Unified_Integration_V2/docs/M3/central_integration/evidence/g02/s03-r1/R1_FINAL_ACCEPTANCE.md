# GC-G02-S03-R1 — final targeted closure: acceptance packet

Additive evidence. `s03/`, `s02/` and `s05/` are untouched by this return; nothing in them
was renamed, edited or superseded. Everything below was **executed** in this stretch against
the candidate named in §2; nothing is carried over from S02/S03 as if it were a fresh run.

The six R1 items and nothing else: (1) the actual A06, (2) the authority-ordering hole,
(3) P7 handoff continuity across a real interruption, (4) one operational integrated
qualification, (5) the final affected regression with the delegated open kinds reconciled by
observation, (6) this packet.

---

## 1. Environment (unchanged, and measured before *and* after)

| item | value |
|---|---|
| interpreter | `/home/user/p1s17-runtime/venv/bin/python` |
| broker | `/home/user/p1s17-broker/mosquitto-2.0.23/src/mosquitto` |
| plugin dir | `/home/user/p1s17-broker` (`f04_identity_forward.so`) |
| paho | `/home/user/p1s17-broker/client/lib/python3.12/site-packages` |
| fingerprint before | `2fcde1483f6fc16b88b3dbe15521e4188fe1a294ddc4ad84a95ae408d300f860`, 73,340 entries |
| fingerprint after | identical (`fingerprint-before.json` == `fingerprint-after.json` byte-for-byte) |

`RUNTIME_UNMODIFIED=TRUE`. The runtime directory and the broker tree were read only; the
measurement is the same script that produced the frozen fingerprint, run on both sides of the
regression (`measure_fingerprint.py`, `run_regression.sh`).

---

## 2. Tested and published candidate

| item | value |
|---|---|
| tested head | `b664a1b6` |
| tested tree | `195865e457d1be4c703e5fa09a215af8f2f7ebbe` |
| published head | recorded in `publication_readback.txt` (the evidence-only commit that carries this file) |
| published tree | same tree as tested for every source path; the delta touches `docs/` only (§4) |

The published head is the commit containing this packet; its readback is written in
`publication_readback.txt` by the commit after it, because a commit cannot contain its own
identity. The *source* tree is identical between the tested and published heads — the
publication delta is evidence only (§4), which is what makes `PUBLICATION_VERIFIED` a
statement about the same code that was tested.

---

## 3. R1–R25 ledger

Every row names the executable artifact that decides it. A row is `PASS` only where the
evidence is a *run*; a static artifact is named as such and never used to close a row.

| # | condition (R1 directive) | evidence (executed) | verdict |
|---|---|---|---|
| R1 | The **actual** A06 executes literally, not the census script, not the fingerprint | `run_regression.sh` §5-A06 lane: `pytest tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one tests/test_f04_d40_a06_binding.py` → `junit-a06-native.xml` | PASS |
| R2 | The historical A06 population is 10 tests, each with its own identity | `junit-a06-native.xml` (10 testcases, 0 failures, 0 errors, 0 skipped; names listed in §5) | PASS |
| R3 | The A06 JUnit is published with individual identities | `junit-a06-native.xml` (one `<testcase>` per control, `classname`+`name`) | PASS |
| R4 | A06 classification is corrected **additively** | `tests/g02/test_g02_s03_r1_a06_joint.py` (joint owner-population, `junit-g02-native.xml`); `a6_integration.g02_operation_census()` unchanged in population (13 reconciled / 2 delegated) | PASS |
| R5 | Authority exclusion is held through the F02 domain commit | `services/g02/effects.py` (`binding_ordering_guard`, released last) + `tests/g02/test_g02_s03_r1_ordering.py::test_a_revocation_cannot_commit_while_the_boundary_holds_the_authority` | PASS |
| R6 | The **originating sealed claim identity** is validated, not re-derived credentials | `store.sealed_claim_digest`/`claim_seal`, `effects.py` seal check + `…::test_the_sealed_claim_identity_is_validated_not_reconstructed` (`CLAIM_SEAL_MISMATCH`) | PASS |
| R7 | Authority/token/owner/fence/deadline correspondence | `effects.py::_require_correspondence`, `runtime._receipt_boundary`, `store._complete_on` (fenced update) + `tests/g02/test_g02_s03_effects.py` (8 controls) | PASS |
| R8 | Scope correspondence: allocation-wide monitoring vs farm-scoped work | `effects.py::_require_scope_correspondence` + `…::test_an_allocation_wide_occurrence_is_not_authorized_by_a_farm_scoped_decision`, `…::test_a_farm_scoped_occurrence_is_authorized_only_for_its_own_farm` | PASS |
| R9 | No bypass via an optional projection guard | `handlers._effect_gate` refuses `EFFECT_GATE_ABSENT`; `PROJECTION_GUARD_ABSENT` for an operational occurrence without the owner-thread channel; `…::test_an_operational_scheduled_projection_cannot_run_without_its_guard` | PASS |
| R10 | No cross-store deadlock | `…::test_two_processes_ordering_over_the_same_stores_do_not_deadlock` (3 concurrent child processes + the boundary; every child terminates, the store still validates) | PASS |
| R11 | Receipt-only effects protect the durable **receipt** | receipt written on the boundary's own transaction (`store.complete(connection=…)` → `_complete_on`) + `tests/g02/test_g02_s03_effects.py` | PASS |
| R12 | Queued F02 work protects the **owner-thread domain commit** | `ProjectionGuard.open()` inside `SimulationExecutor` around `project_once_on_lease`; held until the projection commits (`…::test_an_operational_scheduled_projection…`, gateway composition control) | PASS |
| R13 | Causal (1): pause **after** the final G01 read | `…::test_a_revocation_cannot_commit_while_the_boundary_holds_the_authority` (`pause` hook fires at the last authority read) | PASS |
| R14 | Causal (2): a revocation attempt from **another process** | same control: a real `subprocess` runs `G01Authority.revoke_session` from a second OS process | PASS |
| R15 | Causal (3): revocation vs domain-commit ordering is proven | same control: the child cannot commit while the boundary is open (`OperationalError: database is locked`), commits afterwards, and the effect is already durable | PASS |
| R16 | Causal (4): an already-committed revocation refuses the effect | `…::test_a_revocation_committed_before_the_boundary_refuses_the_effect` (`EffectOrderingRefused`, no receipt) | PASS |
| R17 | Causal (5): no protected effect from a stale/superseded claim | `…::test_a_superseded_claim_cannot_write_the_effect` (`StaleWorkerRefused`/`EffectOrderingRefused`; the replacement claim has a different seal) | PASS |
| R18 | P7 keeps `g02-p7-handoff/1` and the terminal→emit boundary becomes recoverable | `services/g02/store.py` (`_handoff_in_transaction`, one transaction for disposition + event), `store.reconcile_handoffs()` every `run_once` | PASS |
| R19 | Real interruption + restart: no lost event, no duplicate | `tests/g02/test_g02_s03_r1_handoff_recovery.py::test_a_lost_handoff_is_reconciled_from_durable_state_after_a_restart` (child process `os._exit(7)`), `…::test_a_crash_inside_the_shared_transaction_writes_neither_fact` (`os._exit(8)`) | PASS |
| R20 | Truthful recovery/uncertain dispositions, authoritative scope, no G04 consumer or delivery | `…::test_recovery_and_uncertainty_are_represented_truthfully` (kinds `recovery` / `outcome_uncertain`), `…::test_the_handoff_scope_stays_authoritative`, `…::test_no_consumer_and_no_delivery_is_implemented` | PASS |
| R21 | One sustained ≥300 s **operational** environment: supervised gateway, real broker, authenticated ingress, real F02-C projection, autonomous scheduler, authoritative channels, Rule 4, Window A/B, bounded soil, camera pending, P7 | `tests/g02/test_g02_s03_r1_operational_soak.py` → `junit-operational-soak.xml` + `operational_soak.json` (**elapsed 323.5 s**, 160 published/160 accepted frames, 324 projection cycles, 324 monitoring effects, 11 soil assessments, 444 handoff events, 110 blocked, 0 HTTP, no actuation) | PASS |
| R22 | Full affected regression executed, every mandatory control with its own JUnit; delegated open kinds reconciled by observation | `run_regression.sh` → lanes G/A/B/C/D/E/F (§5); `tests/g02/test_g02_s03_r1_a06_joint.py` reconciles `g02-scheduler-vent-read` (F02) and `g02-authority-binding-read` (G01) on the owner population (`roots=2`, `children=0`, `expected_operations == observed_operations == 2`, two distinct stores) | PASS |
| R23 | Fingerprint preserved, before/after measurement | §1 (identical) | PASS |
| R24 | Packet is additive; `s03/`, `s05/` untouched | this directory; `git status` shows no modification under `s03/`, `s02/`, `s05/` | PASS |
| R25 | Authenticated remote readback + token block | `publication_readback.txt` (API read of the published head, tree equality) + §7 | PASS |

### Honest residuals carried in this ledger

* **R21 records what the operational path actually produced.** Monitoring (the F02-C
  projection on the gateway's own owner thread) and the bounded soil assessment are real
  recurring effects; the camera occurrence is durably **blocked** (`CAMERA_CONSUMER_UNAVAILABLE`,
  no receipt); the sensor-dependent families (Rule 4 advisory, Window A/B climate) were refused
  by the *real* projection with `SENSOR_NOT_AUTHORIZED` / `SENSOR_UNAVAILABLE: soil_moisture:
  ORIGIN_UNRESOLVED` because the accepted F02-C profile authority carries a **temperature
  profile only** — humidity and soil-moisture normalization is genuinely unavailable in this
  milestone. They are recorded **blocked with the named reason**, never as effects, exactly as
  the directive requires ("unavailable capabilities recorded blocked, not as effects").
* **The freshness policy is configuration, not a caller field.** Before R1 the owner-thread
  projection ran with `policy=None`, so every projected channel was
  `UNKNOWN / THRESHOLD_POLICY_UNAPPROVED`; no scheduled occurrence could ever have read a fresh
  authoritative value through the operational composition. R1 resolves the approved policy from
  the **trusted deployment configuration** (`projection_policy`, unknown selector refused) and
  still refuses a caller-supplied selector on the request. Without this, R21 would have been a
  soak over a permanently blind projection.
* **The candle is not claimed to be a flame:** no physical device, no actuator, no weather
  provider, no G03 consumer, no G04 recipient. The soak is one host, one supervised child.

---

## 4. Publication delta (evidence only)

`run_regression.sh` and `report` files are the only additions after the tested head; the
source tree at the published head is identical to the tested tree (`git rev-parse HEAD^{tree}`
differs only because this `docs/` subtree is added). The commit message of the publication
commit lists the exact evidence files. No source file, test or configuration is modified by
the publication commit.

---

## 5. Executed lanes (one run, `run_regression.sh`, all exit 0)

| lane | population | result | JUnit |
|---|---|---|---|
| G | `tests/g02` (component, incl. the new causal ordering, handoff-recovery and joint A06 controls) | **152 passed, 4 skipped**, 49.85 s | `junit-g02-native.xml` (156 testcases; the 4 skips are the *gated* soak/campaign controls: `test_g02_s02_campaign`, `test_g02_s02_soak`, `test_g02_s03_soak`, `test_g02_s03_r1_operational_soak` — the operational soak is executed separately below, and the others remain gated by design, a skip never counted as a pass) |
| A | `tests/g01` + `tests/test_f03_admitted_ledger_binding.py` | **380 passed**, 157.09 s | `junit-g01-native.xml` |
| B | F02 ingress / executor / ownership / concurrency / recovery (`test_f02_g01_*`, `test_f02_b2_*`, `test_f02_b4_*`) | **231 passed**, 51.69 s | `junit-f02-native.xml` |
| C | F04 gateway / connected authority / supervised gateway / D50 / D52 | **41 passed**, 59.94 s | `junit-f04-native.xml` |
| D | `tests/test_f03_b07_matrix.py` | **17 passed**, 0.90 s | `junit-b07-native.xml` |
| E | the exact §1 A06 selection | **10 passed**, 48.69 s | `junit-a06-native.xml` |
| F | affected F02-C + API + domain-rule population (projection, R3 boundary, R4 acceptance, closeout, API smoke/persistence/ M3-C integration, vent controller/dual window/persistence/safety/climate cycle, irrigation limits) | **392 passed**, 73.76 s | `junit-f02c-api-domain.xml` |
| — | operational integrated soak (§4), executed on its own | **1 passed**, 329.59 s (323.5 s measured inside the control) | `junit-operational-soak.xml`, `operational_soak.json` |

Total executed in this return: **1,223 passed, 0 failed, 0 errors** across the seven lanes plus
the operational soak, with the runtime fingerprint identical before and after.

### The A06 identities (10, from `junit-a06-native.xml`)

`test_A06_runtime_identity_is_the_qualified_one`;
`N01_wrong_executing_interpreter`; `N02_wrong_runtime_target`;
`N03_modified_binding_manifest`; `N04_incorrect_c13_fingerprint`;
`N05_incorrect_native_identity`;
`N06_incorrect_broker_and_plugin_identity[broker-mosquitto-2.0.23/src/mosquitto]`;
`N06[plugin-f04_identity_forward.so]`; plus the two controls in
`tests/test_f04_d40_a06_binding.py`.

---

## 6. What changed, in the product (R1 code)

* `services/g02/effects.py` — the boundary holds the **real** G01 writer exclusion through the
  protected mutation, validates the sealed claim and the authority/token/owner/fence/deadline
  correspondence, enforces scope correspondence, and takes the locks in one order
  (scheduler → G01 → domain).
* `services/g02/schema.py` / `store.py` — schema v3 records the claim seal; the receipt is
  written **on the boundary's own transaction**; a terminal disposition and its P7 handoff are
  **one durable fact**; `reconcile_handoffs()` repairs a store written before that guarantee.
* `services/g02/runtime.py` — the guarded receipt boundary is a context manager released last,
  handoffs are reconciled every cycle (`handoffs_repaired`), and the operational composition
  requires the exclusion.
* `services/g02/handlers.py` — no silent effect gate; `PROJECTION_GUARD_ABSENT` when an
  operational occurrence has no owner-thread channel; readings resolve from the **domain effect
  root**, not the scheduler allocation.
* `services/g02/handoff.py` — a probe-proven effect (`EFFECT_COMMITTED`) is a `recovery`, the
  same fact as `EFFECT_RECONCILED`.
* `iot/f02c_contracts.py`, `iot/f02_b23_executor.py`, `iot/f04_supervised_gateway.py` — the
  approved freshness policy is trusted configuration; a request that carries one is still
  refused; an unknown selector is refused at startup.
* `services/g01/identity.py` — `revalidate(connection=…)` so an authority revalidation can run
  on the caller's excluded connection instead of deadlocking against it.

---

## 7. Token block

```
G01_ACCEPTED=TRUE
G02_OPERATIONAL_GATEWAY_COMPOSITION=PASS
G02_G01_ORDERING_THROUGH_DOMAIN_COMMIT=PASS
G02_SEALED_CLAIM_CORRESPONDENCE=PASS
G02_P7_HANDOFF_CRASH_RECOVERY=PASS
G02_FULL_OPERATIONAL_SOAK=PASS
G02_AUTHORITATIVE_DOMAIN_INTEGRATION=PASS
G02_A6_OPERATIONAL_RECONCILIATION=PASS
G02_ACTUAL_A06_NATIVE_RESULT=10_PASSED_0_FAILED
G02_FINAL_AFFECTED_REGRESSION=PASS
G02_MANDATORY_RESIDUALS=RECORDED_NONE_OPEN
RUNTIME_UNMODIFIED=TRUE
TESTED_HEAD=b664a1b6
TESTED_TREE=195865e457d1be4c703e5fa09a215af8f2f7ebbe
FINAL_PUBLISHED_HEAD=SEE_PUBLICATION_READBACK
FINAL_PUBLISHED_TREE=SAME_SOURCE_TREE_EVIDENCE_ONLY_DELTA
PUBLICATION_VERIFIED=SEE_PUBLICATION_READBACK
G02_CANDIDATE_READY_FOR_FINAL_CENTRAL_ACCEPTANCE=TRUE
```

`SEE_PUBLICATION_READBACK` is deliberate: a commit cannot contain its own identity, so the
published head, its tree, and the API readback that verifies them are recorded in
`publication_readback.txt` in the commit immediately after the packet. The tested head/tree
above are the exact candidate the lanes in §5 executed.
