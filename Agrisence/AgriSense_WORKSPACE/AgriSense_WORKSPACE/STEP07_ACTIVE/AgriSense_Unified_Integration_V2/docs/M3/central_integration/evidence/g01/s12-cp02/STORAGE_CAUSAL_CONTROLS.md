# GC-S12 CP02 — D01 schema identity and D02 causal exclusion, published

`CHECKPOINT`: `S12-CP02`
`DATE`: 2026-12-18
`SCOPE`: close `DIFFERENT_DDL_SAME_DIGEST` and the three reproduced D02 escapes, with causal
controls on the actual authoritative consumers. No new storage authority, no dependency
installation, no runtime modification.

## 1. D01 — the digest now carries the schema identity

Central's measurement `DIFFERENT_DDL_SAME_DIGEST=TRUE` showed that a table with a `CHECK`
constraint and the same table without it produced identical digests: the canonical
representation covered column names, values and `user_version`, but not constraints.

Correction, inside the **existing** serializer (no second serializer, no new state):

* `services/g01/backup_adapter.py` — `canonical_state()` gains a per-table
  `schema` element from `_schema_identity()`: the normalized `sqlite_master` DDL text
  (which carries `CHECK`, `UNIQUE`, `FOREIGN KEY`, affinity and `STRICT`) plus the table's
  index set with its uniqueness. The representation declares itself:
  `CANONICAL_REPRESENTATION = "g01-canonical-v2"`, and that identifier is part of every
  digest, so a change of algorithm can never be mistaken for a change of data.
* `services/g01/storage_adoption.py` — `_logical_digest` continues to delegate to
  `canonical_digest` (one serializer). The journal declares the representation it was
  written with: `JOURNAL_SCHEMA = "g01-migration-journal-v4"` plus
  `digest_representation`.
* Migration snapshots and restoration verification are verified through the journal's own
  declared representation (`_journal_digest`), so the schema identity is bound into both the
  snapshot check and the restored-domain check without invalidating historical evidence.

### 1.1 Historical journals are conserved, never relabelled

`LEGACY_JOURNAL_SCHEMAS = ("g01-migration-journal-v2", "g01-migration-journal-v3")`.

* A legacy journal is **accepted** and verified with the representation it was written with
  (`_legacy_logical_digest`, retained *only* for that purpose), then recovered.
* The recovery result records `journal_schema`, `legacy_digest=True` and the disposition
  `"recovered under its declared historical representation"`, so the weaker proof is visible
  rather than being relabelled as the current one.
* A legacy journal that fails verification is **preserved** and the allocation is closed with
  a durable blocked marker. Schema age is never a reason to discard or relabel an unresolved
  journal.
* New conservation claims are only ever made through the schema-aware representation.

`TYPE_PRESERVING_CONSERVATION=PASS` (unchanged, re-measured).
`SCHEMA_IDENTITY_CONSERVATION=PASS`.

## 2. D02 — exclusion is operation-specific and causally enforced

Central reproduced three escapes against the published S11 functions:

| Central's measurement | S11 cause | S12 correction |
| --- | --- | --- |
| `SAME_PROCESS_UNRELATED_THREAD_WRITE=ALLOWED` | ownership was keyed on the pid | the authority is an **operation token**; only the context of the operation that holds it may proceed |
| `MALFORMED_LOCK_ADMISSION=ALLOWED` | an unreadable lock degraded to "absent" | unreadable/malformed/partial ownership **fails closed** for normal operations, for maintenance and for F03 |
| `PREEXISTING_CONNECTION_WRITE_DURING_LEASE=ALLOWED` | the check ran only before `connect` | admission is atomic against **real in-flight work**: the gate closes before the drain, so no operation can straddle the boundary |

Implementation (`services/g01/storage_adoption.py`,
`services/g01/sqlite_open_reconciliation.py`, `iot/f03_schema.py`):

* `D02-A` — `_MAINTENANCE_TOKEN` is a `ContextVar`; the lease mints `maint-<uuid>` and
  publishes it in the lock record (`operation_id`, `pid`, `caller`, `at_utc`). A thread in the
  same process does not inherit the token, so a same-pid, unrelated operation is refused.
  `maintenance_owner_of` reports `owned_by_this_operation`, never `owned_by_this_process`.
* `D02-B` — atomic normal-vs-maintenance admission: under `_OPERATION_LOCK` the lease closes
  the gate (`_PENDING_MAINTENANCE`) **before** draining, and `register_authoritative_open`
  refuses while the gate is closed unless the caller carries the pending operation's token.
  Cross-process ordering is the `O_EXCL` lock file created under the same lock.
* `D02-C` — in-flight drain: every managed open registers on open and unregisters on close
  (including refusal paths); the lease requires zero in-flight operations within the drain
  window, so a pre-existing managed connection prevents admission instead of being ignored.
* `D02-D` — `read_maintenance_state` returns `absent|held|malformed`; malformed never
  degrades. A dead holder does not wedge normal operation, but reclamation requires
  `RECOVERY_TOKEN`, and `recover_interrupted_migration` proves the entire snapshot set
  (`verify_journal_snapshots`) **before** taking the lease.
* `D02-E` — the F03 bypass is gone: `iot/f03_schema.py::admit_owned` raises `F03SchemaError`
  (`"refusing to admit an unguarded ledger"`) if the boundary cannot be imported. There is no
  `except ImportError: pass` on any authoritative path.
* `D02-E (accounting)` — a refused required open is now a **failed observation**:
  `G01PolicyError` derives from `PolicyRefusal`, so `managed_connection` records one failed
  observation, one failure record with `kind=G01PolicyError` and a stage failure carrying the
  exact refusal cause. Previously a policy refusal raised before `connect` and produced **no
  record at all**, so the refused operation disappeared from the reconciled population.
* `D02-F` — conserved: interrupted-migration recovery, verified snapshots, rollback, blocked
  allocation and coordinated backup all still behave as accepted.

### 2.1 Exact refusal causes (recorded, not paraphrased)

```
refused: malformed_ownership_state - the ownership record ... is unreadable (...); failing closed
refused: maintenance_in_progress - the allocation is under maintenance by operation maint-..., ...
refused: maintenance_pending - the allocation is closing for maintenance by <caller>; ...
refused: dead_holder_requires_recovery - a stale ownership record may only be reclaimed by the verified recovery path
refused: operations_in_flight - N authoritative operation(s) are still open in this allocation; ...
```

## 3. Causal controls (real threads, real processes, actual consumers)

File: `tests/g01/test_maintenance_exclusion.py` — **21 passed**, 0 failures, 0 errors,
0 skips. Every exclusion control uses the real G01 authority (`G01Authority._connect`), the
real F03 owned ledger (`f03_schema.admit_owned`) or the real coordinator
(`migrate_allocation`, `recover_interrupted_migration`). No foreign-lock fixture stands in for
a causal claim: where a second party is needed, a **second process** holds the lease.

### D01 (9 controls)

| Control | Result |
| --- | --- |
| `test_d01_blob_and_text_do_not_collide` | PASS |
| `test_d01_every_distinct_type_is_distinct` (INT/REAL/TEXT/BLOB/NULL) | PASS |
| `test_d01_identical_content_in_different_insertion_order_agrees` — two **distinct** databases, same logical content, opposite physical order; plus a real content difference still differs | PASS (the S11 tautology `digest(one) == digest(one)` is replaced) |
| `test_d01_different_ddl_is_a_different_identity` (CHECK, UNIQUE index, TEXT affinity) | PASS |
| `test_d01_the_coordinator_reuses_the_single_serializer` | PASS |
| `test_d01_the_schema_identity_is_bound_into_snapshot_verification` (a constraint added to a snapshot is refused) | PASS |
| `test_d01_a_legacy_journal_is_recovered_never_discarded` (v3 journal, real divergence, `legacy_digest=True`) | PASS |
| `test_d01_a_legacy_journal_that_fails_verification_is_preserved` (journal kept, allocation closed) | PASS |

### D02 (12 controls)

| Control | Result |
| --- | --- |
| `test_d02_same_process_unrelated_thread_is_refused` — thread inside the lease, same pid, refused; admitted after release | PASS |
| `test_d02_the_owner_operation_keeps_its_own_access` | PASS |
| `test_d02_an_independent_process_is_refused` — a real second process, real `G01Authority` | PASS |
| `test_d02_a_pre_existing_connection_blocks_maintenance_admission` — in-flight connection ⇒ `operations_in_flight`; admitted after close | PASS |
| `test_d02_admission_cannot_race_a_registration` — 4 real threads × 6 admission rounds; no open inside any exclusive window | PASS |
| `test_d02_malformed_ownership_state_fails_closed` — 3 malformed bodies × (normal, maintenance, F03) all refused with `malformed_ownership_state` | PASS |
| `test_d02_f03_ledger_is_refused_during_maintenance` | PASS |
| `test_d02_f03_required_enforcement_cannot_silently_disappear` — blocked import ⇒ `F03SchemaError`, ledger untouched | PASS |
| `test_d02_a_crashed_holder_is_reclaimed_only_by_verified_recovery` — real `SIGKILL` of a real holder process | PASS |
| `test_d02_refusal_leaves_no_protected_mutation` — digests identical before/after three refused authoritative attempts | PASS |
| `test_d02_a_refused_required_operation_is_accounted_not_lost` — a maintenance refusal of a required open produces one failed observation, one `G01PolicyError` failure record and a recorded refusal cause, and its campaign verdict is **not** ok (§7: rejected operations must not vanish from accounting) | PASS |
| `test_d02_interrupted_migration_leaves_the_authority_closed` | PASS |
| `test_d02_migration_and_coordinated_backup_still_work` | PASS |

### 3.1 Honest boundary of the mechanism

The exclusion is enforced at every **managed** authoritative open (application store, G01
authority, F02 registry, F03 ledger). A process that bypasses the package and opens a raw
SQLite handle is not revoked mid-connection — no software mechanism can do that safely — but
such a write is **detected** by the snapshot/restoration verification and the allocation is
then closed rather than adopted. This is stated so the control is not read as a claim of
in-memory revocation.

## 4. Populations executed (host, `-B`, `PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`)

| Population | Command shape | Result |
| --- | --- | --- |
| Affected G01 + 10 adjacent suites (the S11 population) | `pytest tests/g01/ tests/test_api_{controller_routing,persistence,smoke}.py tests/test_confirmed_dose_trusted_adapter.py tests/test_core_lifecycle_unified.py tests/test_f04_{authority,broker_verifier,connected_authority}.py tests/test_unified_workflow_{phase3,v2}.py` | **424 passed**, 0 failures, 0 errors, 0 skips (`junit-g01-s12-host.xml`) |
| F03 population (wider collection than S11, run because `iot/f03_schema.py` changed) | `pytest tests/test_f03_*.py` | 306 passed, **2 failed** — see the ledger below (`junit-f03-s12-host.xml`) |

`tests/g01/` alone: 295 passed (was 286 at S11; the 11 S11 controls became 21 causal
controls).

### 4.1 Nonpass ledger — exact IDs, causes, dispositions

| Test ID | Cause (measured) | Disposition |
| --- | --- | --- |
| `tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one` | `ModuleNotFoundError: No module named 'paho'` (`tests/f04_a06_binding.py:101`) — the approved broker-client import path is absent from this host image | **Environment-limited here, not relabelled.** This is the §9 native test: it executes at CP04 with the qualified interpreter and the separate approved broker-client path, after C13 is verified. It is not an assertion about D01/D02 |
| `tests/test_f03_b07_matrix.py::test_B07_R14_no_actuation_or_network_symbol_exists` | `AssertionError: unexpected F03 module set` — the tree contains `iot/f03_owned_recovery_inspection.py`, which is not in the module set the row pins (a **pre-existing** condition at entry HEAD `4bbed4b2…`; the file was added before S12 and this suite was not in the S10/S11 populations) | **Unresolved pre-existing nonpass, reported not fixed.** The pinned set exists so no module joins without an explicit decision; widening it in this directive would be an unauthorized relabelling. Read-only check: the module contains **no** forbidden actuation/network symbol (0 hits across `FORBIDDEN_SYMBOLS`), so the row's safety claim is intact, but its pinned-set assertion is not satisfied. Owed to the F03 lane, not to G01 |

No aggregate green claim is made for a population that contains a nonpass.

## 5. What changed, exactly

| Path | Change |
| --- | --- |
| `services/g01/backup_adapter.py` | `CANONICAL_REPRESENTATION`, `_schema_identity`, schema element in `canonical_state` |
| `services/g01/storage_adoption.py` | operation-token exclusion, malformed fails closed, drain, pending gate, `read_maintenance_state`, `in_flight_operations`, `register/unregister_authoritative_open`, journal v4 + representation, legacy journal acceptance, `_legacy_logical_digest` (verification only), `_journal_digest`, `verify_journal_snapshots` before any lease, recovery reports its disposition |
| `services/g01/sqlite_open_reconciliation.py` | `PolicyRefusal`, refusal accounting (failed observation + failure record + stage failure), and register/unregister paired on refusal and on close |
| `iot/f03_schema.py` | required enforcement, no silent `ImportError` bypass |
| `tests/g01/test_maintenance_exclusion.py` | 20 causal controls (replaces the 11 S11 controls) |

## 6. Non-claims

`G01_ACCEPTED=FALSE`, `TERM1_ACCEPTED=FALSE`, `A6_NATIVE_QUALIFICATION=FALSE`,
`G01_INTEGRATED_QUALIFICATION=FALSE`, `GATE_SW=FALSE`, `GATE_FULL=FALSE`,
`PHYSICAL_ENABLEMENT=FALSE`. These are host results on the candidate; native qualification
follows only after the recovery's C13 is verified and the A06 rebind is applied (CP04).
