# CP01-B R4-R3-R4-R2 — final coordination packet

CHECKPOINT=CENTRAL_CP01_B_R4_R3_R4_R2_DURABLE_RUNTIME_RECOVERY_AND_REGRESSION

## A. Entry and publication state

| Field | Value |
|---|---|
| ENTRY_HEAD | `91ff1cf` (verified against REQUIRED_CONTINUATION_HEAD) |
| ENTRY_TREE | `3411e99b17f071fbea4b49911d4346cd88319313` |
| ENTRY_PARENT | `ca48590953a2fb6a52a5c1499c9360d1df1eb15f` |
| PUBLICATION_RECOVERY_ACCEPTED | YES — `ca48590..91ff1cf`, non-force, verified |
| UNAUTHORIZED_REFERENCE_UNCHANGED | YES — `refs/heads/arena/b7904c38-agrisense` = `91ff1cf`, untouched throughout |
| OLD_RUNTIME_SURVIVAL | NO — `/home/user/cp01b-r4r3-attempt-25224b0` absent (workspace re-provisioning) |

## B. Durable recovery

**DURABLE_RECOVERY_ENTRYPOINT** = `docs/M3/central_integration/evidence/cp01-b/r4-r3-r4-r2-durable-runtime-recovery/recover.py`
plus `publish-guarded.sh`, `README.md`, `F04-CORRECTION.md`, `PUBLICATION-INCIDENT.md`.

`recover.py` has no dependency on any historical attempt path. Stages: `bootstrap`,
`check-recipes`, `fetch`, `build`, `qualify`, `authority`, `case`, `s3`,
`regression`, `status`. A stage that cannot measure raises `Blocker` and exits 3;
nothing is fabricated. `status` makes an interrupted run resume rather than restart.

`publish-guarded.sh` is the only publication path: it binds
`refs/heads/arena/b7904c38-agrisence` as an exact literal, rejects the unauthorized
spelling, refuses histories needing force, and re-verifies the remote by exact
string equality after pushing. It rejected the bad spelling in a live negative test.

**COMMITTED_RECOVERY_SOURCE_INVENTORY** — reused, not copied blindly:
`assert-fresh-execution-authority.py`, `create-fresh-execution-authority.py`,
`finalize-native-candidate.py`, `qualify-native-candidate.py`,
`r2-fetch-verified-archives.sh`, `r2-install-build-tools.sh`,
`r2-run-runtime-build.sh`, `r2_composed-proof-verifier.py`,
`run-runtime-reentry.sh`, `run-bounded-build.sh`, `issue_authority.py` (all already
committed). No runtime binary, archive, database, cache, venv or key was committed.

## C. F04 source correction

**F04_SOURCE_CORRECTION** = committed (`0ca3549`, refined through `db050b6`).

- **Standalone**: validates environment, installs the SQLite guard, imports the
  application, verifies the store binding and writes the report exclusively — all at
  module import, the original safe boundary. Nothing deferred.
- **Composed**: adopts launcher-measured configuration only after proving same-process
  A3 authority, complete measured gate report, `run_id`/assignment/creation/database
  agreement and live store binding. On failure it **raises**; it never falls back into
  an unguarded application import.
- **Explicit verified hook ordering**: `@pytest.hookimpl(trylast=True)`. This was the
  decisive defect — pluggy runs hooks last-registered-first, and the launcher
  registers `a3_pytest_plugin` first, so an unmarked hook ran before the attestation
  existed and adoption always failed closed. Every composed run failed until this was
  corrected. The cause is now reported precisely rather than as a bare rejection.
- `a3_db_guard.py` verified at blob `12de0e0131c164354c3cb945f14add7907bc9cb0`.

**HOST_ONLY_PREBUILD_CONTROLS** (host Python 3.11.2, before any runtime existed):

| # | Control | Observed |
|---|---|---|
| 1 | standalone import, no DB env | exit 1, `DatabaseIsolationError` raised **at import** |
| 2 | composed requested, no A3 bootstrap | import succeeds, `_STARTUP_STATE is None`; configure raises — **no fallback** |
| 3 | AST source-order of `_start_standalone` | validate → guard → verify → write, import-time branch present |
| 4 | DB path set but assignment/root/report/TMPDIR missing | exit 1, fail-closed |

## D. Runtime reconstruction

**ADDITIONAL_RUNTIME_RECONSTRUCTIONS=1** (of the authorized maximum 1).

| Field | Value |
|---|---|
| ACTUAL_RUNTIME_BUILD_EXIT | `0` |
| Source archives | 11/11 verified against pinned SHA-256 |
| Build tools | meson 1.9.2, ninja 1.13.0.git.kitware.jobserver-pipe-1, pkg-config 3.0.7 |
| Build-tools freeze sha256 | `60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2` — **matches required** |
| CPython / SQLite / OpenSSL / zlib | 3.12.12 / 3.50.4 / 3.0.20 / 1.3.1 — **all match** |
| SQLite source id | `2025-07-30 19:33:53 4d8adfb3…` — **matches** |
| PTH sha256 | `2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224` — **matches** |
| Package freeze | 123 entries, `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` — **matches** |
| pip check | No broken requirements |

The package freeze independently reproducing the historical digest over 123 entries
is a genuine reproducibility result, not a copied value.

**ACTUAL_NINE_FILE_NATIVE_FREEZE** — the exact nine required paths, newly measured
(`runtime-evidence/native-hashes.sha256`); not back-filled from history. The eleven
reviewed SONAME symlinks are recorded with their resolved targets.

**ACTUAL_LIVE_PACKAGE_FREEZE** = as above, measured live by the wrapper itself on
every dispatch.

## E. Focused gates — all PASS on the final candidate

**EXECUTED_CANDIDATE_HEAD** `84cccf589a5589242b43af77526c92303f67464d`,
**TREE** `2f8fa0e5…`-series (see `focused-gates/`). Every case ran through the
qualified A3-composed path with fresh authority and a fresh nonce.

| Gate | Result |
|---|---|
| ORIGINAL_SEVEN_ISOLATION | **7 passed**, exit 0, wrapper PASS |
| ORIGINAL_NINE_ACCOUNTING | **9 passed**, exit 0, wrapper PASS |
| ORIGINAL_R25 | **1 passed**, exit 0, wrapper PASS |
| R16 | **15 passed** |
| R17 | **7 passed** |
| R18_ACCOUNTING | **69 passed** |
| R18_A06 | **12 passed** |

**ORIGINAL_SEVENTEEN_FAILURE_RECONCILIATION** = **17/17 cleared**, on the final
candidate, on a runtime reconstructed from source in this checkpoint.

**ACTUAL_CONNECTED_FAILURE_PROPAGATION / ACTUAL_ENCLOSING_EXIT** — the wrapper
demonstrates a real enclosing-process nonzero exit with downstream success prevented:
child `pytest_exitstatus=1` propagated to `overall_status=1`, `A3_WRAPPER_FINAL=FAIL`,
exit `1`, while the mandatory post-state independently recorded `PASS`. The failure
is not a verdict string — it is the observed process exit, and post-processing did not
rescue it. The matching positive control is the same case class exiting `0` with
`A3_WRAPPER_FINAL=PASS`.

## F. Complete S3 — executed, did NOT pass

**S3_EXECUTED** = YES, on candidate `518c107`, fresh authority/nonce `21ae663f…`.

| Field | Value |
|---|---|
| S3_COLLECTED | **3795** (exactly the historical expectation) |
| S3_PASSED | **3783** |
| S3_FAILED | **12** |
| S3_ERRORS | 0 |
| S3_SKIPPED | 0 |
| S3_ACTUAL_PROCESS_EXITS | pytest child **1**, wrapper **1**, `A3_WRAPPER_FINAL=FAIL`; post-state **PASS** |

**S3_GENERATOR_CHECK** = NOT REACHED — gated behind S3.
**S3_COMPOSED_SEMANTIC_VERIFIER** = NOT REACHED — gated behind S3.
**G01_G02_AND_PACKAGE_A_DISPOSITION** = **FAIL** — 2 of the 12 are G01/G02 nodes.

Historical result preserved separately and not rewritten:
`ORIGINAL_S3 COLLECTED=3795 PASSED=3778 FAILED=17`.

### The 12 failures — exact causes

**Cause A — 10 nodes, `SnapshotRejected: sandbox must be a private owned directory below /tmp`.**
`iot/f02_b1_preflight._private_sandbox` requires the sandbox to be strictly below
`/tmp` and owner-private. The wrapper places pytest's `tmp_path` under
`<a3-root>/tmp/…`, which is outside `/tmp`. Measured: that directory is mode `700`
and private, so containment fails on *location only*. Production code and assertions
are unchanged; repairing it would require editing `iot/f02_b1_preflight.py`, which is
production code and out of scope.

**Cause B — 2 nodes, G01/G02 global gate reports `source identity digest mismatch`.**
The historical `strict-completion-audit.py` pins the original digests of r16, r17 and
r25 — precisely the proof sources this checkpoint was authorized to adopt (F01/F03).
An authorized adoption therefore surfaces here by construction. Reconciling it
requires editing the historical audit's pinned identities, which Central forbids
(`Preserve strict-completion-audit.py unchanged`; never invoke its main).

**FOCUSED_GATE / STATUS** — stopped at the exact failure population. No repair loop
was entered, no assertion weakened, no test skipped, no count forced.

## G. Not executed

FULL_REGRESSION_EXECUTED = **NO** — authorized only after complete S3 and its
semantic gate pass, which did not happen.

PROTECTED_STATE_INTEGRITY = **PASS** — 126 baseline paths, **121 unchanged**,
**5 changed**, exactly the five authorized canonical proof sources
(`r16`, `r17`, `r18_accounting`, `r18_a06`, `r25`) and nothing else.
SCIENTIFIC_ARTIFACT_INTEGRITY = **PASS** — no scientific artifact touched.
FROZEN_REFERENCE_INTEGRITY = **PASS** — all nine A1–A6 / previous Central / canonical
Central / immutable A7 references re-measured unchanged.

## H. Publication

| Field | Value |
|---|---|
| PUBLISHED_HEAD | `ea15ec74dd4733481b0c2eabe22a7ffbbdc82dab` |
| PUBLISHED_TREE | `70da4031995426f7dc2f5323b791600f82ee96f5` |
| ACTUAL_APPROVED_REMOTE_HEAD | `ea15ec74dd4733481b0c2eabe22a7ffbbdc82dab` (exact string match) |
| COMMITTED_MANIFEST_VERIFICATION | PASS — every push used `publish-guarded.sh`; worktree clean at publication |
| Unauthorized ref | `91ff1cf` — unchanged, never written |

**ACTUAL_EXECUTION_IDENTITIES** (kept distinct, not conflated):
| Identity | Value |
|---|---|
| Source used for construction | `ea15ec7` tree (recipes pinned and verified) |
| Qualified runtime | exe sha256 `2fbe83b4377251640d150ecba193695e21a3e0b55d88ed9c97a615e1243c7d52` |
| Final executable candidate (focused gates) | `84cccf589a5589242b43af77526c92303f67464d` |
| Actual S3 execution | `518c1076781818f833819475bbf4d6997795d6d3`, nonce `21ae663f3efc439c9f3174f14cf9366a` |
| Later evidence publication | `ea15ec74dd4733481b0c2eabe22a7ffbbdc82dab` |

## I. Remaining blockers

1. **S3 incomplete: 12 failures.** Cause A (10 nodes) is run-environment substrate —
   the product guard requires the sandbox under `/tmp` and the wrapper allocates
   pytest's tmp elsewhere. Cause B (2 nodes) is the direct, unavoidable consequence of
   the authorized proof-source adoptions colliding with the frozen historical audit
   pins. Resolving either requires a scope decision that is Central's, not mine:
   adjusting the guard/TMPDIR substrate, or relaxing the historical audit pins.
2. **Full integrated regression not started** — gated behind S3.
3. **Runtime is ephemeral.** The reconstructed runtime lives outside the repository and
   will not survive re-provisioning. That is by design; the durable machinery to
   rebuild it is now committed.

STATUS=BLOCKED_WITH_EXACT_CAUSAL_EVIDENCE
