# S5 CP02 — Final Compatibility Closeout and F02-B4 Readiness

**CHECKPOINT** `CENTRAL_S5_CP02_FINAL_COMPATIBILITY_AND_B4_READINESS`
**STATUS** `READY_FOR_CENTRAL_S5_FREEZE_AND_B4_AUTHORIZATION`

## 1. Identity

| Field | Value |
|---|---|
| `ENTRY_HEAD` | `1b25d58f60d459938669c8b5c1b418a70d4cc5ab` |
| `ENTRY_TREE` | `99d13852ba607b8a99730db611265b5fe3e762ee` |
| `ENTRY_PARENT` | `e7af58c91133a0d185fc3f2d9df1499db6fa223a` |
| `EXISTING_RUNTIME_SURVIVAL` | `SURVIVED` — 10G, python 3.12.12, pytest 9.2.0, OpenSSL 3.0.20 |
| `ADDITIONAL_RUNTIME_RECONSTRUCTIONS` | `0` |
| `S4_FREEZE_PRESERVED` | `YES` — `3792303`/`88e566dd…` still an ancestor |
| `CP01_258_PASS_PRESERVED` | `YES` — untouched; not re-run, not re-claimed |

### Additive correction of the stale published identity

The CP01 record's `PUBLISHED_HEAD` was stated as `e7af58c`. The actual CP01
publication tip is **`1b25d58`** (its child, which contains the corrected identity
text). `e7af58c` was an intermediate. No history rewritten.

## 2. C01 — finite scratch-control corrections

### C01-A — helper identity before execution → `CORRECTED`

The child now resolves the reviewed helper's exact origin, verifies it, then
verifies its SHA-256, and **only then** imports or executes it. A wrong path exits
`41`; wrong bytes exit `42`. The parent re-verifies **both** origin and digest and
records parent/child PIDs. Subprocess now has a bounded 120 s timeout.

Measured negatives (`helper-identity-controls/`):

| Case | Exit | Verdict |
|---|---|---|
| correct origin + digest | 0 | `VERIFIED`, `verified_before_import: true` |
| wrong origin | **41** | `ORIGIN_MISMATCH` |
| wrong digest | **42** | `DIGEST_MISMATCH` |
| wrong origin + digest | **41** | `ORIGIN_MISMATCH` |

### C01-B — complete synthetic positive/negative → `CORRECTED`

A7 now probes **every** claimed sentinel, not only the first, and its final
assertion requires: refusal of every sentinel, the causal
`DatabaseIsolationError`, successful permitted disposable access, a distinct child
process, verified helper identity, and unchanged sentinel bytes.

A4 requires its actual measured observation (`created`, `audited_opens`,
`created_inside_scratch`) and explicitly states that an observational `open`-event
hook does **not** prove the complete isolation mechanism.

### C01-C — resource ownership → `CORRECTED`

A2, A3, A5, A10 and A11 use fresh unique identifiers and exclusive creation
(`mkdir(..., exist_ok=False)`). No pre-existing path is adopted, chmod-ed or
unlinked. The canonical parent `/tmp/a3-tmp` is verified for symlink-freedom,
ownership and mode before use. Cleanup removes only verified current-test resources
and never follows a symlink. The single remaining `exist_ok=True` is the shared
canonical parent, which is verified immediately after.

### C01-D — genuine composed authority → `CORRECTED`

`COMPOSED` is no longer derived from `AGRISENSE_R4_ISOLATION_ACTIVE`. It comes from
**measured same-process bootstrap state**: the real `pytest_db_isolation` module,
`_STARTUP_STATE.mode == 'composed'` and `bound_at == 'pytest_configure'`, plus
`COMPOSED_MODE is True`. A marker without measured bootstrap records
`MARKER_WITHOUT_BOOTSTRAP` and falls back to standalone.

A10's composed branch previously returned success unconditionally. It now asserts
the measured state (`bound_at_configure`, `report_not_written_here`,
`composed_mode_attr`) and records `authority: MEASURED_A3_BOOTSTRAP_STATE`,
`marker_alone_accepted: false`.

A9's synthetic subprocess remains explicitly distinguished from verification of the
authoritative application's actual database binding.

### C01-E — default database residue → `CORRECTED` with preserved provenance

The repository database Central flagged was **found present** on entry. Per
instruction it was **not** deleted on sight: its provenance was captured first
(`default-database-incident/default-database-incident-record.json`) — SHA-256
`c03dbcc3fbc276b1081f1f36…`, 151,552 bytes, inode and mtime `2026-12-03T23:33:25Z`,
13 tables, **0 rows**, untracked and gitignored. It predates the C01-E guard and
was created by the CP01 standalone r17 execution that did not assign
`AGRISENSE_DB_PATH`. Only then was the empty residue removed, because composed
authority refuses to issue while it exists.

A new autouse guard records the default database identity before and after every
control and fails if it appears, disappears or mutates. It reports and never
deletes. The aftermath probe uses exclusively-created fresh paths.

`DEFAULT_AND_PROTECTED_DATABASE_INTEGRITY = UNCHANGED_ACROSS_ALL_CONTROLS`

## 3. C02 — targeted verification and durable evidence

Corrected candidate committed and pushed **before** attributable measurement.

| Group | Population | Passed | Failed | Post-state | JUnit cases |
|---|---|---|---|---|---|
| A scratch→r17 composed | 18 | 18 | 0 | PASS | 18 |
| B r17→scratch composed | 18 | 18 | 0 | PASS | 18 |
| Aftermath (same process) | 12 | 12 | 0 | PASS | 12 |
| F original db isolation | 8 | 8 | 0 | PASS | 8 |
| G startup safety | 24 | 24 | 0 | PASS | 24 |
| H isolation validators | 68 | 68 | 0 | PASS | 68 |
| C04 journeys + Rule4 | 469 | 469 | 0 | PASS | 469 |
| **Total** | **617** | **617** | **0** | **all PASS** | **617** |

`ACTUAL_TARGETED_COLLECTION = 617`, `ACTUAL_PASSED = 617`, `ACTUAL_FAILED = 0`,
`ACTUAL_SKIPPED = 0`. Every JUnit case count equals its transcript exactly.

These are parameterised node executions, not distinct unique test identities. F/G/H
re-run suites that also appear in the accepted S4 regression; they are re-run only
because C01 changed the controls they share a session with, and they are not
presented as new unique identities.

### A genuine failure, preserved

The first composed aftermath run **failed** (`1 failed, 11 passed`, wrapper exit 1).
The cause was real and the assertion was wrong: in composed mode the launcher's
authoritative guard **must** refuse arbitrary `/tmp`, but the probe assumed
standalone semantics unconditionally. The probe now asserts the correct opposite
outcome in each mode, chosen from measured bootstrap state. The failing transcript,
exit, case and JUnit are preserved at `executions/prior-failures/` — not
overwritten.

### Evidence recovery

`CP01_ORIGINAL_EVIDENCE_RECOVERY = RECOVERED`
Ten surviving composed transcripts, ten post-state attestations and the
authority/bootstrap snapshot were copied out of the ephemeral attempt directory into
`recovered-cp01-execution/`. The consumed single-use nonce is redacted; every
integrity-bearing field is preserved.

**No JUnit existed for CP01** — the wrapper never emitted one. None was fabricated;
JUnit is newly generated only for CP02 runs.

`COMMITTED_SHA256_MANIFEST_VERIFICATION` — see `SHA256-MANIFEST.json`.

## 4. C03 — eleven family dispositions

| Family | Disposition | Basis |
|---|---|---|
| CF01 | `DEMONSTRATED_IN_ACCEPTED_S4` | accepted S4 |
| CF02 | `DEMONSTRATED_IN_ACCEPTED_S3_S4` | accepted S3/S4 |
| CF03 | `DEMONSTRATED_IN_ACCEPTED_S4_REGRESSION` | 2 suites, 37 nodes inside the 7816 collection |
| CF04 | `DEMONSTRATED_IN_ACCEPTED_S4_REGRESSION` | 6 suites, 77 nodes |
| CF05 | `DEMONSTRATED_BY_FRESH_EXECUTION_CP01` | 44 passed |
| CF06 | `DEMONSTRATED_BY_FRESH_EXECUTION_CP01` | 15 passed |
| CF07 | `DEMONSTRATED_IN_ACCEPTED_S3` | accepted S3 |
| CF08 | `DEMONSTRATED_IN_ACCEPTED_S4_REGRESSION` | 6 suites, 77 nodes |
| CF09 | `DEMONSTRATED_IN_ACCEPTED_S3` | accepted S3 |
| CF10 | `DEMONSTRATED_IN_ACCEPTED_S4` | accepted S4 |
| CF11 | `DEMONSTRATED_IN_ACCEPTED_S4_REGRESSION` | 6 suites, 40 nodes |

CF03/CF04/CF08/CF11 are no longer filename-level static. Their exact source files,
node counts and membership in the accepted 7,816-node `tests`+`tests_disease`
collection are recorded in `compatibility/FC01-FC05-FINAL-CROSSWALK.md` and the
family reconciliation. The 46-case consumer-boundary execution supplies the
consumer-side evidence.

No family was promoted from static inspection to executed PASS.

## 5. C04 — six-journey semantic reconciliation

`J1_J6_ACTUAL_SEMANTIC_DISPOSITIONS = RECONCILED` (see
`journeys/J1-J6-COMPONENT-DISPOSITIONS.md`).

Central's finding is confirmed and corrected. The greenhouse monitoring journey case
asserts `rule4_independent['evaluated'] is False` and `status == 'not_requested'`
(lines 156–157). That proves Rule4 was **not requested**; it does not prove execution.
Independent Rule4 *execution* is proven by separate nodes executed here —
`test_f02_b3_2_s3_r4.py:219,247`, `test_f02_b3_2_s3_r2.py:260`,
`test_m3_e_workflow_vent.py:186,317`,
`test_f02_b3_2_feature_compatibility.py:207` — all asserting `evaluated is True`
with no pump command sent.

Preserved: no Rule2 rerun during monitoring; greenhouse Rule4 independent of
climate/Rule3; disease and Rule5 advisory-only. No physical execution, no planting
clearance, no complete M3-G claim.

## 6. C05 — downstream dependency semantics corrected

F02-B4 is scoped by Master Plan §6.2 to **trusted in-process isolated simulation v3**
telemetry/heartbeat ingress — **not** production network ingress. Missing network
ingress is therefore not a blocking prerequisite; implementing bounded durable
ingress *is* the B4 task. The circular dependency is removed.

| Concept | State |
|---|---|
| `F02_B4_READINESS_FOR_ISOLATED_IMPLEMENTATION` | `READY` |
| `F02_B4_PRODUCTION_DEPLOYMENT_READINESS` | `NOT_ESTABLISHED` |
| Physical hardware readiness | `NOT_ESTABLISHED` |

`RT01_DISPOSITION = APPLICABLE_TO_CURRENT_RUNTIME`
`RT02_OPEN_QUALIFICATION = OPEN_SEPARATE_CLEAN_HOST_QUALIFICATION`

RT02 is mandatory before deployment/release claims but does not block isolated
in-process implementation. A7 final acceptance is material at F04 secure transport,
not at isolated B4.

## 7. C10 — actual A4/A5/A6 handoff reconciliation

The CP01 matrix labelled scratch tests A4–A7; those are **not** the frozen parallel
lanes. Category corrected:

| Lane | Independent deliverable | Consumed by B4? |
|---|---|---|
| A4 | `A4_FULL_OFFLINE_RUNNER_QUALIFICATION` | **No** — carried to its own later reuse checkpoint |
| A5 | `A5_R1_Q02_REUSABLE_WRAPPER_FAIL_CLOSED_REQUIRED_BEFORE_REUSE` | **No** — reuse gate carried forward |
| A6 | `A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE` | **No** — carried forward |
| A7 | `parallel/a7-secure-transport@d57dfd05` | **Not now** — material at F04 only |

Acceptance of these preparation lanes does not authorize production implementation.
The moving A7 branch is not consumed.

## 8. F02-B4 readiness

`F02_B4_EXISTING_REUSABLE_SOURCE_INVENTORY = 14 modules / 4,778 lines` measured from
committed blobs (`f02-b4/readiness/existing-reusable-source-inventory.json`).

The storage substrate **already exists**: `iot_event`, `iot_ingest_attempt`,
`iot_sequence_gap`, `iot_stream_cursor`, `iot_observation`, `iot_heartbeat`, plus
deployment/principal/credential/node registry, binding revisions, channel and
resource grants, boot tombstones and `ManagedSimulation` with commit/rollback.
`EVENT_KEY = boot_id + stream + sequence` already fixes the replay-key shape.

What is absent is the transactional *accept* path that writes them atomically under
authorization — a materially smaller delta than "no persistence".

`F02_B4_APPROVED_DECISION_REGISTER` — 16 evidence-backed decisions (D1–D16) in
`F02-B4-READINESS-RECORD.md` §3.

`F02_B4_UNRESOLVED_OWNER_DECISIONS` — five, **not guessed**:
(1) initial-sequence policy, (2) gap-record granularity, (3) trusted receipt clock
source, (4) duplicate receipt return shape, (5) counter-interval durable
representation.

`F02_B4_EXACT_IMPLEMENTATION_DELTA` — one new module `iot/f02_ingest.py`
implementing B4-A…E; read-only consumption of registry/session/cursor; no
production API wiring; no schema migration unless an owner decision forces one.

`F02_B4_PROPOSED_WRITE_SCOPE` — `iot/f02_ingest.py` (new) and one new test suite.
No SQLite guard, scientific model, threshold or historical artifact touched.

`F02_B4_PROPOSED_TEST_POPULATION` — protocol selection and downgrade; raw
JCS/digest failure; kind restriction; cross-tenant/environment/node/session/mixed
binding/revoked credential/stale boot/missing grant; replay first/in-order/gap/
duplicate-no-refresh/conflicting-digest/reused-ID/old-sequence/max-exhaustion;
rollback at each write boundary; commit failure; concurrent writers and revocation;
duplicate after restart; lost response after commit; conservation of historical
domain records.

`PROPOSED_NEXT_B4_EXECUTION_ASSIGNMENT`
`F02_B4_ISOLATED_INGRESS_IMPLEMENTATION` — implement `iot/f02_ingest.py` against the
16 approved decisions, resolve the five open owner decisions first, and satisfy the
six acceptance gates in the readiness record §7. Production source is **not**
implemented in this checkpoint.

## 9. Integrity

- `PROTECTED_STATE_INTEGRITY = PASS` — no production source, schema, guard,
  accounting, model or threshold modified.
- `SCIENTIFIC_ARTIFACT_INTEGRITY = PASS` — none touched.
- `FROZEN_REFERENCE_INTEGRITY = PASS` — all ten frozen/protected refs verified
  unchanged by authenticated `ls-remote`; `UNAUTHORIZED_CENTRAL_DUPLICATE` still
  `91ff1cf`; PR #7 untouched.
- Rule2 `active=rule2_comprehensive_v3`, `rollback=rule2_comprehensive_v2` preserved.

## 10. Remaining material blockers

1. Five B4 owner decisions unresolved (§8) — block B4 *acceptance*, not the skeleton.
2. `RT02 = OPEN_SEPARATE_CLEAN_HOST_QUALIFICATION` — blocks deployment claims only.
3. A4/A5/A6 independent lanes unconsumed — carried to their own reuse checkpoints.
4. A7 final acceptance pending — material at F04.
5. `F02_B4_PRODUCTION_DEPLOYMENT_READINESS = NOT_ESTABLISHED`.

## 11. Status

`STATUS = READY_FOR_CENTRAL_S5_FREEZE_AND_B4_AUTHORIZATION`
