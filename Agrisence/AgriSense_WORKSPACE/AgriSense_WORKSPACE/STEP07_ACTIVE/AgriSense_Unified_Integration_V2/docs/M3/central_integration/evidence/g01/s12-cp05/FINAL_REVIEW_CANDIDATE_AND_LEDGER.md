# GC-S12 CP05 — final review candidate and remaining-obligation ledger

`CHECKPOINT`: `S12-CP05`
`DATE`: 2026-12-18
`EXECUTION_REF`: `arena/92fe256e-agrisence`
`STATUS`: **candidate for G01 Central review. Nothing here is accepted.** The stop line is the
G01 review boundary: no `G02` implementation was started, no merge, no protected-ref
advancement, no deployment, no physical actuation.

## 1. Candidate identity

| Field | Value |
| --- | --- |
| `TESTED_HEAD` | `9a40280dd003a9f3f2f4d9037c74f92006908f15` (every later commit is documentation only) |
| `TESTED_TREE` | `bca89a1ae7f21a7d281526d511db7c2f1309402b` |
| parent | `6c1a4ebe3fb5e0da2e531bd99eaea435b9da37c8` |
| entry HEAD (S11) | `4bbed4b28ad4de8a54884ef29f5d1775ea3281a2` |
| branch | `arena/92fe256e-agrisence` (non-force push) |
| remote readback | `refs/heads/arena/92fe256e-agrisence = 9a40280d…` — authenticated readback MATCH |
| protected refs | `main d80f903eb4d980c8e21d64447c31fc904f860a86`, `arena/b7904c38 3649cc69e16ecd49d80ca08a0bf806738a1f888f`, `arena/803721a2 cf6ec59634987594c0a07ade0611f405cc4826ee` — unchanged |
| worktree | clean after publication |

Increment size: **838 paths** (817 of them the verified cold-runtime export), 21 non-export
paths, `+91783 / -224` lines.

## 2. Non-export changed paths

```
A  docs/M3/central_integration/evidence/g01/s12-cp01/ENTRY_AND_TERM1_GOVERNANCE.md
A  docs/M3/central_integration/evidence/g01/s12-cp01/HARDWARE_V3_1_VERIFICATION.md
A  docs/M3/central_integration/evidence/g01/s12-cp02/STORAGE_CAUSAL_CONTROLS.md
A  docs/M3/central_integration/evidence/g01/s12-cp02/junit-f03-s12-host.xml
A  docs/M3/central_integration/evidence/g01/s12-cp02/junit-g01-s12-host.xml
A  docs/M3/central_integration/evidence/g01/s12-cp03/A6_INTEGRATION_COVERAGE.md
A  docs/M3/central_integration/evidence/g01/s12-cp03/junit-g01-s12-cp03-host.xml
A  docs/M3/central_integration/evidence/g01/s12-cp04/C13_REBIND_AND_NATIVE_QUALIFICATION.md
A  docs/M3/central_integration/evidence/g01/s12-cp04/junit-*.xml                       (4 files)
A  docs/M3/central_integration/evidence/g01/s12-cp04/p1-runtime-export/**              (815 + 2 files)
M  iot/f03_schema.py
A  services/g01/a6_integration.py
M  services/g01/backup_adapter.py
M  services/g01/device_authority.py
M  services/g01/sqlite_open_reconciliation.py
M  services/g01/storage_adoption.py
M  tests/f04_a06_binding.py
A  tests/g01/test_a6_integration.py
M  tests/g01/test_maintenance_exclusion.py
```

No historical evidence was rewritten: `s01-cp*` … `s11-cp*` are untouched.

## 3. Commands and raw results (all measured in this campaign)

| Population | Interpreter | Result | Artifact |
| --- | --- | --- | --- |
| G01 + 10 adjacent suites | host 3.11.2 venv | **424 passed**, 0 F/E/S | `s12-cp02/junit-g01-s12-host.xml` |
| F03 population (wider than S11) | host | 306 passed, **2 failed** (ledger §5) | `s12-cp02/junit-f03-s12-host.xml` |
| G01 + 10 adjacent suites (post-CP03) | host | **430 passed**, 0 F/E/S | `s12-cp03/junit-g01-s12-cp03-host.xml` |
| A06 rebind gate | qualified 3.12.12 | **10 passed**, 0 F/E/S | `s12-cp04/junit-a06-rebind-native.xml` |
| `tests/g01/` | qualified 3.12.12 | **302 passed**, 0 F/E/S | `s12-cp04/junit-g01-native.xml` |
| connected MQTT/mTLS device | qualified 3.12.12 + broker | **24 passed**, 0 F/E | `s12-cp04/junit-connected-device-native.xml` |
| crop routing (real ML deps) | qualified 3.12.12 | **3 passed** | `s12-cp04/junit-crop-routing-native.xml` |

Environment for the native runs: `-B`, `PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`,
`PYTHONPATH=/home/user/p1s10-broker/client/lib/python3.12/site-packages` (paho 2.1.0),
`PATH` with mosquitto 2.0.23, `OPENSSL_CONF=/etc/ssl/openssl.cnf` (supplied from outside the
runtime so the runtime bytes stay unchanged).

## 4. Runtime identity and manifests

| Field | Value |
| --- | --- |
| C13 disposition | `COLD_RUNTIME_QUALIFIED`, `status=PASS` |
| C13 fingerprint | `53f551c5b8673a3fa3c2aea95e6089912c1af8853985277fa2f3f12b467bba35` |
| live recomputation | MATCH before **and** after the native runs (73,340 payload entries) |
| subject | `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (tree `00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`) |
| contract | `52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a` |
| export | `status=EXPORTED`, verification `PASS`, 815 files, byte identity and coverage exact |
| export manifest | `e1ae5b22a1aacc5983a1b28234116d8da8f5ec87c2a030b860d851d9c8d9e99d` (279606 B) |
| run id | `r12-export-20261218T163000Z-p1s10` |

## 5. Nonpass ledger (exact IDs, causes, dispositions — nothing hidden)

| ID | Cause | Disposition |
| --- | --- | --- |
| `tests/test_f03_b07_matrix.py::test_B07_R14_no_actuation_or_network_symbol_exists` | `unexpected F03 module set`: `iot/f03_owned_recovery_inspection.py` exists but is not in the row's pinned set (pre-existing at entry HEAD) | **Unresolved, owned by the F03 lane.** Not widened here — that would be an unauthorized relabelling. Read-only check: 0 forbidden symbols in the module, so the row's safety claim is intact |
| `tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one` (host only) | `ModuleNotFoundError: No module named 'paho'` on the host | **Resolved natively** at CP04 (10 passed with the approved broker-client path) |
| S06 class E (host) | crop routing needed lightgbm/tensorflow/catboost, absent on the host | **Resolved natively** (3 passed on the qualified runtime) |
| S06 class C / class F | not re-derived here | unchanged; no failure list fabricated |

No aggregate green claim is made for any population containing a nonpass.

## 6. Required return ledger

```
OWNER_TERM1_DECISION_RECORDED=TRUE (OWNER_TERM1_SCOPE_20261218_01, PROJECT_OWNER, FUNCTIONAL_SOFTWARE_PROTOTYPE)
TERM1_REQUIREMENTS_TRACEABILITY=TRUE (T01-T10 matrix, s12-cp01/ENTRY_AND_TERM1_GOVERNANCE.md)
HARDWARE_CATALOG_IMPORTED=TRUE (3/3 verified byte-identical in place; no bytes reconstructed)
TYPE_PRESERVING_CONSERVATION=PASS
SCHEMA_IDENTITY_CONSERVATION=PASS
ROW_ORDER_CAUSAL_TEST=PASS (distinct databases, opposite insertion orders, real content-change control)
V2_JOURNAL_DISPOSITION=ACCEPTED_AND_RECOVERED_UNDER_ITS_DECLARED_REPRESENTATION (legacy_digest=True; refused verification preserves the journal and closes the allocation)
SAME_PROCESS_CONCURRENT_EXCLUSION=ENFORCED (operation token, not pid)
CROSS_PROCESS_CONCURRENT_EXCLUSION=ENFORCED (real second process refused)
PREEXISTING_CONNECTION_EXCLUSION=ENFORCED_BY_DRAIN (admission refused with operations_in_flight)
MALFORMED_LOCK_FAIL_CLOSED=TRUE (3 malformed shapes x normal/maintenance/F03 refused)
F03_REQUIRED_ENFORCEMENT=ENFORCED (ImportError => F03SchemaError, no silent bypass)
MAINTENANCE_ACTUAL_EXCLUSION=CAUSALLY_PROVEN_HOST (21 controls, 0 failures)
REPLACEMENT_TARGETS_STARTED=1
REPLACEMENT_LAST_COMPLETED_STAGE=C13
REPLACEMENT_C13_VERIFIED=TRUE
REPLACEMENT_A06_RESULT=REBOUND_AND_VERIFIED (10 passed)
A6_ACTUAL_CONNECTION_COVERAGE=PARTIAL (8/9 families; interrupted recovery NOT_COVERED)
A6_NATIVE_QUALIFICATION=HOST_COLOCATED_QUALIFIED_RUNTIME (not Central acceptance)
A6_INT_01=IMPLEMENTED_CANDIDATE_HOST_TESTED_NOT_NATIVE_QUALIFIED
A5_R1_Q02=NOT_QUALIFIED
DEVICE_ACTUAL_CONNECTED_POSITIVE=EXECUTED (P1 passed against the real broker, mTLS)
DEVICE_CAPABILITY_SCOPE_ENFORCEMENT=ENFORCED
G01_AFFECTED_NATIVE_TEST_RESULT=302 passed / 0 failures / 0 errors / 0 skips
S06_AFFECTED_NONPASS_DISPOSITION=PARTIAL (class E resolved natively; B07_R14 open; C/F unchanged)
A6_G01_G17_LEDGER=UNCHANGED_FROM_S08
R25_G01_DISPOSITION=STORAGE_DEFECTS_D01_D02_CLOSED; A6_INT_01 AND A5_R1_Q02 OPEN
R25_G02_RESIDUAL=OPEN
G01_INTEGRATED_QUALIFICATION=FALSE
G01_CANDIDATE_READY_FOR_CENTRAL_REVIEW=TRUE
TESTED_HEAD=9a40280dd003a9f3f2f4d9037c74f92006908f15
TESTED_TREE=bca89a1ae7f21a7d281526d511db7c2f1309402b
FINAL_HEAD_AND_TREE=RECORDED_IN_THE_SESSION_RETURN_AND_AUTHENTICATED_READBACK (a commit cannot contain its own identity; the code under test is exactly TESTED_HEAD/TESTED_TREE above, and every later commit in this campaign is documentation only)
PROTECTED_REFS_UNCHANGED=TRUE
PUBLICATION_VERIFIED=TRUE
RUNTIME_UNMODIFIED_BY_QUALIFICATION=TRUE
G01_ACCEPTED=FALSE
TERM1_ACCEPTED=FALSE
GATE_SW=FALSE
GATE_FULL=FALSE
PHYSICAL_ENABLEMENT=FALSE
```

## 7. Remaining obligations (explicit, unowned work is not silently dropped)

1. `A5_R1_Q02` — wrapper/containment controls with precise applicability evidence. **Not started.**
2. A6 interrupted-recovery observation coverage — the coordinator's verification still opens
   files read-only; making it observable is a distinct change.
3. `B07_R14` module-set decision — belongs to the F03 lane.
4. `G02`–`G06`, `M4-B05` GUI, Term-1 integration (T01/T02/T05/T08/T09/T10) — **not started**,
   gated on this review boundary.
5. Term-1 embedded/physical/Flutter/`M5` — deferred, **not waived**.
6. `R25_G02_RESIDUAL` — open.

## 8. Stop line

This campaign stops at the G01 Central review boundary. It does not claim acceptance, does not
advance a protected ref, does not merge, does not deploy, and does not authorize physical
effects.
