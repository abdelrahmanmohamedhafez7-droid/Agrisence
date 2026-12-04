# CP01-R3 — finite final verification packet

**STATUS** `READY_FOR_CENTRAL_B4_R3_REVIEW`

```text
CHECKPOINT=F02_B4_CP01_R3_FINAL_VERIFICATION
ENTRY_HEAD=8e4f85579ee13c35f3b2419c4b6788969ae5d4aa
ENTRY_TREE=8d6158dc69729887448c01f8c6427f5deced97d8
ENTRY_PARENT=dfecba092fef5676914ee92af5dc0b102b64a119
ACTUAL_REMOTE_ENTRY_HEAD=8e4f85579ee13c35f3b2419c4b6788969ae5d4aa
ENTRY_RECOVERY_METHOD=existing_worktree_preserved; literal ref guard; no reset/clean/stash/force
LITERAL_REF_GUARD_RESULT=APPROVED_ACCEPTED; FORBIDDEN+3_VARIANTS_REFUSED; 10/10_FROZEN_IDENTICAL
```

## 1. Decisive Central finding — the freeze was available

```text
CANONICAL_PACKAGE_FREEZE_LOCATED=TRUE
CANONICAL_PACKAGE_FREEZE_BLOB=d3dcf43ff386d929985b9c0587dd259bb67c7c15
CANONICAL_PACKAGE_FREEZE_ENTRIES=123
CANONICAL_PACKAGE_FREEZE_SHA256=75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597
R2_MISSING_INVENTORY_ASSERTION_CORRECTED=TRUE
```

Three byte-identical sources, verified from Git blobs: the current candidate path,
A2 (`73075c29`), and A3 (`2c3c4775`). A2 was read only; nothing merged, nothing
modified.

R2's second related error is also corrected: `BUILD_TOOLS_FREEZE_SHA256`
`60a5bf7f…8dd2` **is** reproducible — it is a separate Python 3.11 tooling venv, and
the preserved install procedure says so.

## 2. Runtime

```text
RUNTIME_SURVIVAL=PARTIAL; canonical runtime ABSENT; non-canonical /tmp/rbuild survived but unqualified
RUNTIME_RECOVERY_METHOD=canonical runtime.sh --build from preserved procedure
ADDITIONAL_RECOVERY_CONTINUATIONS_USED=1
RUNTIME_CORE_IDENTITIES=CPython 3.12.12 / SQLite 3.50.4 / OpenSSL 3.0.20 / zlib 1.3.1 / GLVND 1.6.0
PACKAGE_FREEZE_MATCH=YES (123 entries, 75d305cf…, byte-identical to canonical file)
BUILD_TOOLS_FREEZE_MATCH=YES (60a5bf7f…)
PTH_MATCH=YES (2638ce9e…)
NATIVE_MANIFEST_RESULT=PASS (_ssl→deps/lib64, _sqlite3→deps/lib, zlib→deps/lib, libGL→deps/lib)
PIP_CHECK=PASS (No broken requirements found)
CANONICAL_PREFLIGHT=PASS (LOCAL_RUNTIME_PREFLIGHT=PASS)
COMPOSED_LAUNCHER_QUALIFICATION=PASS (r3_launch + composed_execute; collection and execution both inside assignment)
DURABLE_RECOVERY_INFRASTRUCTURE=recovery/CANONICAL-RECOVERY-PROCEDURE.md (in Git)
```

SQLite source id reproduced exactly:
`2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3`

## 3. V01 — process-owned isolation

```text
V01_ACTUAL_CHILD_DATABASE_ASSIGNMENT=PASS (child pid reported; child AGRISENSE_DB_PATH == assigned db; child cwd == backend root)
V01_APPLICATION_STORE_PRAGMA_AGREEMENT=PASS (application_db_path == assigned db; store_bound_to_assignment=True)
V01_DEFAULT_DB_AND_SIDECAR_CONSERVATION=PASS (absent before collection and after execution, all four populations, symlink-aware)
```

R2's disconnected evidence is acknowledged as disconnected. This replaces it.

## 4. V02 — bounded profile semantics

```text
V02_PROFILE_MEASUREMENT_KIND_APPLICABILITY=DEFECT_CONFIRMED_AND_CORRECTED
V02_UNKNOWN_PROFILE_DISPOSITION=unsupported, snapshot columns NULL
V02_INTERNAL_AUTHORITY_FAILURE_DISPOSITION=fails closed (propagates); no longer downgraded
V02_PROFILE_SNAPSHOT_SEMANTICS=active+exact_units+input==output -> snapshot; nonactive/unit-incompatible/kind-mismatch -> omitted
```

`ProfileCatalog.resolve()` enforces applicability, but ingress never called it — it
called `historical_profile()`, a bare identity lookup "with no present
authorization". A pressure profile could therefore be attached to an
air-temperature channel. Two minimal corrections in `_normalization`; no
scientific artifact, schema or contract touched. 10 R3 controls pass.

## 5. V03 — actual regression population

```text
V03_B12_B23_EXACT_SELECTED_POPULATION=288 node identities (executions/b12.collection.node-ids.txt)
V03_B12_B23_REGRESSION_RESULT=288 passed, 0 failed, 0 skipped
V03_B3_EXACT_SELECTED_POPULATION=146 node identities (executions/b3.collection.node-ids.txt)
V03_B3_NEIGHBOUR_RESULT=146 passed, 0 failed, 0 skipped
```

Derived from the ownership boundary (search for importers of the changed modules),
**not** from R1's count. The derived B1/B2/B2.3 population independently measures
**288** — the same figure R1 reported, now established from a selector rather than
transferred.

## 6. V04 — causal classification

```text
V04_EXACT_FAILED_NODE_IDENTITIES=7 (listed in executions/v04.collection.node-ids.txt)
V04_SIX_SEVEN_COUNT_RECONCILIATION=DIFFERENT_SCOPES (s2_r1 alone = 6; wider sweep adds 1 node from s2.py)
V04_BASELINE_CAUSAL_COMPARISON=all 7 failed on ModuleNotFoundError (numpy, then pandas)
V04_CANDIDATE_CAUSAL_COMPARISON=all 7 PASS on the qualified runtime (7 passed)
V04_FINAL_FAILURE_DISPOSITION=ENVIRONMENT_RELATED; RESOLVED_BY_CANONICAL_FREEZE; NOT_PRE_EXISTING; NOT_B4_INDUCED
```

Classification was established by **intervention**: installing numpy moved the
failure to the next absent package (`pandas`), proving a dependency chain rather
than a source defect. All seven now pass. No B4-induced regression is demonstrated.

## 7. Authoritative execution

```text
EXECUTED_CANDIDATE_HEAD=9ddfee71aad8ef97978b40c9628901e1374feb5a
EXECUTED_CANDIDATE_TREE=8b8bca5c959af65a4adf42e0ae8c2d66a8d85aca

B4_ACTUAL_COLLECTED=106   B4_ACTUAL_PASSED=106   B4_ACTUAL_FAILED=0
B4_ACTUAL_SKIPPED=0       B4_ACTUAL_DESELECTED=0
```

| Run | Collected | Tests | Failures | Errors | Skipped | producer/wrapper/enclosing exit |
|---|---|---|---|---|---|---|
| b4 | 106 | 106 | 0 | 0 | 0 | 0 / 0 / 0 |
| b12 | 288 | 288 | 0 | 0 | 0 | 0 / 0 / 0 |
| b3 | 146 | 146 | 0 | 0 | 0 | 0 / 0 / 0 |
| v04 | 7 | 7 | 0 | 0 | 0 | 0 / 0 / 0 |
| r3-controls | 9 | 9 | 0 | 0 | 0 | 0 / 0 / 0 |

The previously deselected default-database guard runs and passes.

```text
ACTUAL_TYPED_CONCURRENCY=PASS (conflicting submissions accept exactly one; duplicates accept once with identical receipts)
ACTUAL_SEALED_PAYLOAD_CONSERVATION=PASS (persisted raw bytes == submitted bytes)
ACTUAL_SQLITE_COMMIT_REFUSAL=PASS (SQLITE_AUTH 23, sqlite3.DatabaseError 'not authorized')
ACTUAL_DISTINCT_PROCESS_RESTART=PASS (history conserved across a distinct process)
ACTUAL_LOST_RESPONSE_RECOVERY=PASS (recovered from persisted history)
ACTUAL_FULL_ROW_CONSERVATION=PASS (row-for-row identity across a refused commit)
```

## 8. Evidence artefacts

```text
ACTUAL_JUNIT_ARTIFACTS=5 (b4, b12, b3, v04, r3-controls .junit.xml)
ACTUAL_ISOLATION_ATTESTATIONS=5 (each V01-ISOLATION-ATTESTATION.json, status EXECUTED)
ACTUAL_MANDATORY_POST_STATE=PASS (default DB absent after every run)
ACTUAL_PROCESS_EXITS=all producer 0, wrapper 0, enclosing 0
```

## 9. Incident in this checkpoint — disclosed, not hidden

A default database was created at 20:17:04 by **this checkpoint's own tooling**: the
first composed executor collected with a bare subprocess, outside any assignment.
Collection imports `api.app`, whose module scope constructs the store at the default
path.

```text
bytes=151552  tables=13  rows=0  sha256=c03dbcc3fbc276b1081f1f369ff5a91fb805971d1d6b86cd3bc0502478a6c134
```

Same fingerprint as the R1 incident but a **different digest**, so it is a new
occurrence, not recovered R1 bytes. The guard fired and refused the b3 stage; that
`STOPPED` record is preserved and is **not** a passing run. The cause was confirmed
by differential on a disposable copy. The bytes were preserved outside the tree and
the path cleared — nothing deleted. Collection now routes through the assignment
launcher, and the four later runs created nothing.

## 10. Integrity

```text
COMMITTED_SHA256_MANIFEST_VERIFICATION=74/74 (verified from freshly fetched remote objects)
SCIENTIFIC_ARTIFACT_INTEGRITY=UNCHANGED (no equation, calibration, schema or model altered)
PROTECTED_DATABASE_INTEGRITY=PRESERVED (incident bytes retained at c03dbcc3…)
FROZEN_REFERENCE_INTEGRITY=10_OF_10_IDENTICAL
```

## 11. Inversions and honest boundaries

- R2's freeze claim was wrong and is corrected; R2 files are untouched.
- R2's build-tools claim was wrong and is corrected.
- My own tooling caused the V01/R1-class incident here, and it is reported as my
  error, not as an external fault.
- A direct pytest transcript is **not** labelled a composed A3 authoritative
  execution; the composed runs carry their own Stage/Wrapper/Enclosing exits.
- The SQLite refusal is a **real engine refusal**, not a disk fault. No crash or
  power-loss guarantee is established or claimed.
- R1's "61" remains unreproducible (count preserved, module list not).
- I did not replace the canonical launcher; the lane-local helper supplies only the
  assignment and attestation that R2 lacked.

## 12. Remaining finite items for Central

1. `B4_FINAL_ACCEPTANCE_RECOMMENDATION` — see §13.
2. The `s2_r1` failures are resolved on the qualified runtime; if Central wants them
   treated as a durable downstream obligation, they are documented with their exact
   node identities.
3. Test-only tooling (`pytest-timeout`) is added after the qualified freeze; the
   recorded freeze is the pre-tooling snapshot.

## 13. Recommendation

```text
B4_FINAL_ACCEPTANCE_RECOMMENDATION=RECOMMEND_ACCEPT
```

All five corrections are closed with measured evidence on a runtime that reproduces
every required pin, the mandatory guard runs and passes, and the previously failing
nodes pass. Two R2 assertions were wrong and are corrected rather than defended; one
new incident was caused by my tooling and is disclosed. Central holds final
authority.

---

## 14. Publication

```text
PUBLISHED_HEAD=33c02f2d35e7265cfc735d56a6cb7fd72c620deb
PUBLISHED_TREE=39abc95baac9db904c942ceac503b531c9285482
ACTUAL_REMOTE_HEAD=33c02f2d35e7265cfc735d56a6cb7fd72c620deb
FINAL_WORKTREE_STATUS=clean; 6 commits on the entry; entry ancestry preserved
```

Pushed non-force to the literal target `refs/heads/arena/b7904c38-agrisence`
(`8e4f855..33c02f2`), only after the literal ref guard reported the approved ref
reachable, the forbidden ref unchanged at `91ff1cf`, and 10/10 frozen refs identical.

Verified from a **fresh clone of origin**: remote HEAD matches `33c02f2`, remote tree
`39abc95b`, entry ancestry preserved, and the manifest re-verified **74/74** from
remote objects.

Protected refs after publication: A1 `41db190a`, A2 `73075c29`, A3 `2c3c4775`,
A4 `40ed0c3f`, A5 `40e6eb71`, A6 `0b811b56`, previous Central `bca1ad5a`, canonical
Central `41db190a`, A7 `d57dfd05` — all unchanged. The unauthorized duplicate
`arena/b7904c38-agrisense` remains at `91ff1cf`. PR #7 remains **OPEN**.

```text
B4_FINAL_ACCEPTANCE_RECOMMENDATION=RECOMMEND_ACCEPT
STATUS=READY_FOR_CENTRAL_B4_R3_REVIEW
```
