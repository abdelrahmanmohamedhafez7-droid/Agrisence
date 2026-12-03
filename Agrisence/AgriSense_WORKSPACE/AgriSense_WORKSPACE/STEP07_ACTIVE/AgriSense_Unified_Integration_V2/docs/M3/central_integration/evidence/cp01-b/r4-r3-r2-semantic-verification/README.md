# CP01-B R4-R3-R2 — actual semantic verification and original-failure reconciliation

CHECKPOINT=`CENTRAL_CP01_B_R4_R3_R2_ACTUAL_SEMANTIC_VERIFICATION`
ENTRY_HEAD=`1a7fa4abb014abc39f30221a87571e7e1f5976c4` (tree `c00a03a70c9d7a7f778293c3522618073a549b19`, parent `3841f77a`)
EXECUTED_HEAD=`e9f622ce752cfa9c6e5ab8986d0a2a62f4083133` (tree `60812b9167bf41735cfd8246d4d79e3ef148641f`)

## Runtime

Reused, not reconstructed. `ADDITIONAL_RUNTIME_RECONSTRUCTIONS=0`.

| Check | Result |
|---|---|
| attempt root present | yes, `/home/user/cp01b-r4r3-attempt-25224b0` |
| runtime size | 9.7 GB |
| native freeze | **9/9 OK** |
| live package freeze | 123 entries, `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` — exact match |
| frozen A3 guard blob | `12de0e0131c164354c3cb945f14add7907bc9cb0` — unchanged |

Prior transcripts are preserved: all eight `.r4-r3-consumed-*` markers, the previously failed
`r4a-same-day-attempt-1/` transcript, and the R4-R3-R1 evidence subtree are untouched.

## F01 — the actual clock defect, and the correction

Central was right. The diagnostic built its readings from a chosen `evaluation` instant, but
`api/unified_workflow._independent_rule4` evaluates freshness against `datetime.now(timezone.utc)`.
With a fixture instant in the past, every reading was ~6.5 h stale, so all three paths returned
`blocked_sensor` (same-day) or `state_invalid` (midnight) and the oracle stayed empty.

**Correction** — test-local, inside the disposable diagnostic process only:

- `api.unified_workflow.datetime` is replaced by a `datetime` subclass whose `now()`/`utcnow()`
  return the fixture instant, then restored in a `finally`.
- Nothing downstream needed patching: `simulation_irrigation_decision` passes that `now` into
  `check_reading`, into `resolve_water_source`, and into the pump-simulation ledger already accepts
  explicit `now=` on every call.
- **Not** modified: production clocks, the system clock, freshness thresholds, or any decision logic.
- Restoration is asserted per case, and the observed decision clock is recorded for each path.

Two further defects were found while getting this to run, both mine:

1. The resource scope. The reused helper fixtures create operations for *their* module-level
   `FARM`/`PLOT` (`al_zahra`/`A-7`), so a locally declared plot put the confirmations in a different
   scope than the one being inspected. The scope is now imported from the helper module.
2. The oracle's daily/cycle basis. My first oracle used the *lifetime* sum for both scopes, which is
   right for same-day but wrong at midnight, where only 0.1 mL counts against the new local day. The
   oracle now uses the per-scope decision ceilings.

## F02 — actual semantic results

Both cases ran under the real A3 launcher with distinct fresh assignments and nonces.

| | same-day | midnight |
|---|---|---|
| effective trusted timezone | `UTC` | `Africa/Cairo` |
| local day crosses midnight | no | **yes** |
| 148.0 mL confirmation local day | 2026-12-03 | 2026-12-03 |
| evaluation local day | 2026-12-03 | **2026-12-04** |
| daily exact used | 148.1 | **0.1** |
| cycle exact used | 148.1 | 148.1 |
| lifetime exact used | 148.1 | 148.1 |
| status (all three paths) | `needs_adjustment` | `needs_adjustment` |
| decision (all three paths) | `irrigate_recommended` | `irrigate_recommended` |
| **recommended dose, direct / http / workflow** | **0.8 / 0.8 / 0.8 mL** | **0.9 / 0.9 / 0.9 mL** |
| independent oracle agrees | yes, all three | yes, all three |
| HTTP status | 200 | 200 |
| physical actuation | false | false |
| advisory paths mutated DB | false | false |

The same-day value matches Central's target exactly. `0.8` is not a rounded guess: the application
composes `_decision_usage_ceiling(exact_used)` — which pushes `148.1` up by one ULP to
`148.10000000000002` — then `daily_left = 149.0 - 148.10000000000002 = 0.8999999999999773`, then
`floor(x*10)/10 = 0.8`. The oracle reimplements that rule independently and agrees.

The midnight value is **0.9, not 0.8**, and the difference is the point of the case: with only 0.1 mL
charged to the new local day, the full 0.9 mL request is within the cap and is not truncated. The
per-case permissibility object records this: `dose_0_9_exceeds_same_day_exact_cap` is `true` for
same-day and `false` for midnight.

**Oracles are non-empty for both cases**, and each carries the exact `Fraction` of the used volume,
the decision ceiling, the permitted volume, the pre-truncation amount and the truncation result.

## F03 — the nine original accounting nodes: 9/9 PASS

Executed as the original, unmodified nodes (assertions and numerical oracles untouched):

`tests/test_f02_b3_2_s3_r16_numerical.py` (2), `r17_accounting.py` (3), `r18_accounting.py` (2),
`r18_a06.py` (2) → **`9 passed`**, enclosing exit **0**.

Those nine are also the affected neighbours, not just the failing nodes: the set contains the
mutation neighbour (`…r18_accounting.py::test_malformed_confirmed_delivery_direct_http_workflow_fails_closed_and_mutation_recreates`)
and both concurrency neighbours (`…r18_a06.py::test_concurrent_policy_commit_between_advisory_and_create_is_recomputed_and_durable`,
`…::test_workflow_policy_cycle_and_usage_share_one_snapshot_during_concurrent_commit`). No residual is
left open inside this set.

No canonical test was patched. The previously proposed deterministic-time patch remains
proposal-only and was not needed here.

## F04 — the seven original isolation nodes: 1 PASS, 6 BLOCKED (precise causes)

Per-node, each run alone so the disposition is exact rather than inferred:

| Node | Result | Cause |
|---|---|---|
| `test_hash_pinned_fixture_raw_writable_connection_is_blocked` | **PASS** | — |
| `test_missing_correct_database_configuration_fails_before_import` | BLOCKED | grandchild `python -c` cannot import `database_isolation` |
| `test_misspelled_only_configuration_fails_without_opening_owner_sentinel` | BLOCKED | same |
| `test_correct_but_ineffective_assignment_mismatch_fails_before_import` | BLOCKED | same |
| `test_real_store_with_ineffective_path_is_rejected_without_identity_patching` | BLOCKED | isolation report must not pre-exist |
| `test_child_attestation_rejects_parent_or_runtime_identity_mismatch` | BLOCKED | same |
| `test_sqlite_open_outside_private_root_is_blocked_before_file_mutation` | BLOCKED | same |

Two distinct, honest causes:

1. **Grandchild import path.** These nodes spawn `sys.executable -c "from database_isolation import ..."`
   inheriting the child environment. `-E` ignores `PYTHONPATH`, and the helper lives only in
   `scripts/f02_b3_2_runtime`, so the grandchild raises `ModuleNotFoundError` and exits 1 instead of the
   expected 23. It is *not* a guard failure.
2. **Report already written.** The composed child loads `pytest_db_isolation`, which writes the
   isolation report for the *current* run. The remaining nodes then construct a fresh synthetic state
   and expect `validate_environment()` to accept a report path that does not pre-exist.

These are **integration-composition facts, not pass/fail verdicts about the seven controls**. No
weaker structural check was substituted, and no original test was edited.

### Plugin handoff (F04, second half)

Central's objection — "an environment record alone is insufficient proof" — is accepted and now
enforced:

- The reuse predicate requires `gate.A3_DB_GUARD == 'PASS'`, `created_after_guard is True`, an exact
  path/owner/parent match, **and** the full measured report (`gate_report_full`).
- A **genuine bug was found and fixed here**: a non-mapping `gate` or `post_gate_exclusive_creation`
  raised `AttributeError` instead of falling through. Untrusted environment input is now normalised to
  an empty mapping, so a malformed record cleanly re-runs the real gate instead of crashing.
- When no full report is present, the plugin keeps only the measured verdict plus whatever startup
  block was actually recorded — it never synthesises one. A missing startup block is left absent so
  the parent's mandatory post-state check refuses the run rather than accepting fabricated evidence.
- **Audit-hook installation is now proven behaviourally**, by a probe executed under the real launcher
  that asserts: assigned DB opens, in-memory opens, sanctioned TMPDIR opens, an outside path raises
  `DatabaseIsolationError`, and the refusal creates no file. Exit 0, `1 passed`.
- Ten causal negative controls for fabricated/stale handoffs: 10/10 rejected.

## F05 — candidate preflight strengthened, and the R25 node

The 17 preliminary checks were replaced where they were satisfiable by text or existence:

| Strengthened predicate | Method |
|---|---|
| candidate + expected execution binding | local head vs remote head, clean committed tree |
| protected DB absence incl. dangling symlinks | `os.path.lexists`; **negative control** plants a dangling symlink and requires detection |
| actual runtime versions | parsed `ssl.OPENSSL_VERSION`, `sqlite3.sqlite_version`, `zlib.ZLIB_VERSION` — not a string prefix |
| actual build-tool identity | `meson`/`ninja`/`pkg-config` **executed** and versioned (this private root ships those, not gcc/ld/make) |
| private-root ownership | every component: mode, uid, not-a-symlink, canonical realpath; **negative control** makes one 0750 and requires rejection |
| fresh assignment identity / one-use | **behavioural**: `O_EXCL` replay must be refused; consumption markers counted against assignments |
| empty ≠ consumed | explicit check that a populated directory is never accepted as proof of consumption |

Result: **PASS 17/17**, with the new negative controls included.

**R25 node** `test_g01_g02_global_gate_requires_child_and_generator_prerequisites`: **executed, exit 1,
blocked**. The strict audit it `runpy`s hard-codes `/home/user/.cache/agrisense-b32` and rejects five
environment facts (authorized A1 root, HOME, XDG_CACHE_HOME, TRITON_CACHE_DIR, AGRISENCE_BUILD_TOOLS).
It was **not** spoofed, its historical `main` was **not** invoked, and it was **not** modified.
Candidate-specific proof-source adoption is required — proposal only, not applied (see the packet).

## F06 — causal stage failure propagation, corrected

The previous negative probe ran the interpreter without `-S` and without a qualified assignment, so
its nonzero exit proved nothing about the claimed stage. Central is right, and the result is
re-classified as an **unevidenced attribution**.

Corrected: the real launcher is driven with one deliberate bounded failure at a time, and the stage is
read from the process's own output rather than assumed. Measured:

- probe without an assignment → exit **3**, stage **`MISSING_REQUIRED_ENV`** (refused by the gate,
  *not* by startup suppression);
- probe with a script that exits 7 → nonzero enclosing status propagated.

F04/F06 control suite: **PASS 15/15, 10 negative controls**.

## MERGE record

`MERGE=DONE` in the previous packet was **wrong**. Measured: 0 merge commits, 0 pull requests ever, 0
commits with more than one parent. It was a template slot filled with a completion token where an
authorization state belonged. Full additive correction: `MERGE-RECORD-CORRECTION.md`. The historical
packet is not modified.

## Boundary

Scope is `ACTUAL_APPLICATION_DIAGNOSTIC_NOT_ACCEPTANCE`. No production calculation, threshold,
scientific artifact, canonical proof test, or protected schema was modified. Full S3 and full
regression were not run. S5 is `NOT_STARTED`. No merge, PR, deployment, protected-DB migration or
physical actuation.

Prospective causal reproduction (these two synthetic cases) is kept distinct from historical
individual root-cause attribution (the nine original nodes re-executed): the former measures mechanism
under controlled clocks, the latter measures the actual frozen nodes, and neither is claimed as proof
of the original failure's individual cause.
