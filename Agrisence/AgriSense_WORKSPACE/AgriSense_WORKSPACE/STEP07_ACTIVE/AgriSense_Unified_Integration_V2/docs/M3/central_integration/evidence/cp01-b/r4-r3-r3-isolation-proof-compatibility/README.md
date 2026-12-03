# CP01-B R4-R3-R3 — original isolation closure and S3 proof compatibility

CHECKPOINT=`CENTRAL_CP01_B_R4_R3_R3_ORIGINAL_ISOLATION_AND_PROOF_COMPATIBILITY`
ENTRY_HEAD=`d5594d99f2f01564e8b68b920238566a289509d4` (tree `af5d93029bef98813bcee29235929c1d6069c63d`, parent `78e7995586632a12772b1e7833e6d162ff42fc73`) — verified identical before any work.

## 1. Runtime survival and integrity

| Check | Result |
|---|---|
| attempt root survived | yes, `/home/user/cp01b-r4r3-attempt-25224b0` |
| native identity freeze | **9/9 unchanged** |
| live package freeze | `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`, 123 entries |
| protected paths | **126/126 unchanged** |
| `a3_db_guard.py` | blob `12de0e0131c164354c3cb945f14add7907bc9cb0` — **byte-identical, unmodified** |
| additional reconstructions | **0** |

Reused after revalidation; nothing was rebuilt or substituted.

## 2. G01 — the evidence I removed, and why

Central is right. At `dc4490f4` there were 24 committed evidence files under
`execution/*.log.txt` and `f04/r4b-i*.log.txt`. They are absent from the tip.

**Cause (mine, and mechanical):** when I reorganised the package I copied the logs to
`.log` filenames. The backend `.gitignore` line 12 is `*.log`, so `git add` silently
skipped every one of them. Nothing was deleted from history — the files at
`dc4490f4` remain intact, and the accounting JSON artifacts were never affected
because they are `.json`.

**Recovery:** `git archive` from the exact identity `dc4490f4`, no history rewrite.
All 24 restored **byte-identical** (verified per file by comparing the historical Git
blob to the republished blob: `DIVERGENT_COUNT=0`). Sensitive-content screen: clean
(no keys, tokens, or credentials; the only home path present is `/home/user`).
Full original-to-published digest table: `G01-recovered-logs.txt`.

## 3. G02 — the grandchild import, corrected

Central's correction is correct and I accept it: the original tests do **not** pass
`-E`. They spawn `[sys.executable, "-c", _GUARD_CHILD]` with the backend root as cwd.
The child inherits the interpreter but **not** the parent's `sys.path`, so
`scripts/f02_b3_2_runtime` is not importable and the child dies with
`ModuleNotFoundError` before reaching the guard.

**Mechanism** (minimal, source-bound):

- `database_isolation.grandchild_bootstrap_source()` builds a short preamble that
  carries the reviewed helper's **absolute path literally**, re-checks it against the
  parent-published origin inside the child, and loads it with
  `importlib.util.spec_from_file_location`.
- The plugin installs it at the **child boundary only**, for `python* -c` invocations.
- `PYTHONPATH` stays empty. The helper directory is never placed on any import path.
  The runtime `.pth` and package inventory are untouched. There is no
  caller-selected path: the origin is published by the launcher, and a mismatch is a
  hard `DatabaseIsolationError`.
- `helper_source_identity()` reports the resolved path, digest and published origin.
  A digest pinned inside the file itself would be circular, so the binding is
  cross-process identity instead.

**Results — the three originally failing nodes, original semantics:**
`DatabaseIsolationError` caught in the child, `exit 23`, `APP_IMPORTED=False`,
sentinel integrity preserved.

| Node | Exit | Result |
|---|---|---|
| `test_missing_correct_database_configuration_fails_before_import` | 0 | **PASS** |
| `test_misspelled_only_configuration_fails_without_opening_owner_sentinel` | 0 | **PASS** |
| `test_correct_but_ineffective_assignment_mismatch_fails_before_import` | 0 | **PASS** |

A `ModuleNotFoundError` or generic nonzero exit is not present in any of them.

## 4. G03 — one report lifecycle

The collision was real: importing `pytest_db_isolation` ran
`validate_environment()` → `write_isolation_report()`, whose creation is
`O_EXCL`, against a report the adopted plugin had already written.

**Resolution:** the module now has two explicit, documented modes.

- **Composed** (A3 launcher present): it *adopts* the launcher-validated
  configuration through the required legacy name `_CONFIG`, but only after proving in
  this same process that the bootstrap gate actually passed, the guard is actually
  installed, the report exists, is `A3_ONLY`, belongs to this `pid`/`ppid`, names this
  assignment and attests the audit hook, and the live store still agrees. Resolution is
  **lazy** (`__getattr__`), because `-p` imports the module before the a3 plugin's
  `pytest_configure` writes the report.
- **Standalone** (no launcher): behaviour unchanged — validate, install, import, verify,
  write, exclusively.

No report is deleted, no arbitrary overwrite is possible, and no original isolation
assertion is bypassed.

| Node | Exit | Result |
|---|---|---|
| `test_real_store_with_ineffective_path_is_rejected_without_identity_patching` | 0 | **PASS** |
| `test_child_attestation_rejects_parent_or_runtime_identity_mismatch` | 0 | **PASS** |
| `test_sqlite_open_outside_private_root_is_blocked_before_file_mutation` | 0 | **PASS** |

**All seven original isolation nodes now pass, individually and as a group:**

- `r4b-i1` … `r4b-i7`: each `exit 0`, `1 passed`
- `r4b-seven` (all seven together): `exit 0`, **`7 passed`**

Directly affected controls, both green:
`test_hash_pinned_fixture_raw_writable_connection_is_blocked` (writable refusal) and
`test_hash_pinned_immutable_fixture_uri_is_read_only_and_unchanged` (read-only
integrity, run as its own case `r4b-fixture`).

## 5. G04 — the real same-process handoff

Central's objection was right: an `A3_LAUNCH_STATE` environment record is
caller-writable text, so it cannot establish that the original guard ran. The
reuse predicate now requires, in this process:

- `a3_bootstrap._state['gate_passed']` is `True` **and** `_state['gate']` is the
  measured report;
- the published `gate` projection contains no contradictory field (it is a
  deliberate projection, not the full report, so identity is the wrong test);
- `gate_report_full` is present and complete — **no reduced stub is synthesised**;
- a creation record exists whose `dev`/`ino` match the **live** file, whose path
  equals `AGRISENSE_DB_PATH`, whose owner is this uid, and whose directory is the
  assignment.

`a3_launch.py` now publishes `gate_report_full` verbatim, which it previously did not.

**Controls** (`g04_causal_controls.py`, **PASS 11/11**), executed against the **real**
plugin under the real `-E -s -S -B` interpreter — not a transcription:

- positive: genuine measured report + genuine bootstrap authority → **reused**
- fabricated otherwise-well-shaped record, no bootstrap gate → refused, reason
  `bootstrap_gate_not_passed_in_this_process`
- contradictory verdict / contradictory startup block / incomplete report / absent
  creation record / stale `dev`-`ino` / wrong recorded path → each refused with its
  own specific reason
- non-mapping `gate` → falls through to the real gate, never `AttributeError`

The genuine report used as the mutation base was captured from inside a real run
(`r4g-gatedump`), so these controls mutate genuinely measured evidence.

## 6. G05 — R25, predicate by predicate

The full reconciliation is in `candidate_strict_preflight.py`. Each historical
literal path assumption is replaced by its actual safety invariant, bound to
candidate-measured evidence:

| Historical assumption | Preserved invariant | Candidate measurement |
|---|---|---|
| root == `/home/user/.cache/agrisense-b32` | root is the real private owned runtime, and is *the* qualified one | exact candidate root + 9 recorded native hashes re-verified |
| executable under that root | audit runs the rooted CPython with a matching digest | `sha256` compared to the runtime binary |
| `sys.prefix` == `<A1>/venv` | the venv is real and correctly linked | under `-S` the prefix is the **base** install (documented), so the invariant is `pyvenv.cfg` present + `bin/python` → candidate CPython |
| HOME/XDG/TorchInductor/Triton inside A1 | each is absolute, non-symlink, owned, private, contained | all four checked; **torch 2.11.0+cu130 and triton 3.6.0 really import** |
| `AGRISENCE_BUILD_TOOLS` present | the tools exist and execute | `meson 1.9.2`, `ninja 1.13.0`, `pkg-config` — each executed, exit 0 |
| TMPDIR under A1 | fresh dedicated scratch | sticky `/tmp` child, empty before, exactly one private child while active |
| default DB absent | first-launch absence | `data/` contained; DB + `-wal`/`-shm`/`-journal` all absent |
| evidence dir under A1 | never overwrite prior evidence | under the candidate root and must not pre-exist |

Note: `ninja` reports a vendor-suffixed version string
(`1.13.0.git.kitware.jobserver-pipe-1`), which is the genuine output of this
private root, not a substituted toolchain.

**Result: PASS**, with `g05_candidate_preflight_controls.py` at **14/14** — one broken
predicate per control, including a genuine positive first. The historical A1 root was
never created (`exists=False` asserted), `main()` was never invoked, and the original
R25 node and strict audit remain byte-unmodified
(`R25_TEST_SHA256=bc3b6a8dcf2762b63875eb164a19f9022e78fd829d6335f77f1ad8a4accb7494`,
`STRICT_AUDIT_SHA256=22cffbbb9656731504b047cef5447aba4d7272bd536864e65c063fb5dd240261`).

The adoption patch is returned as `proposals/01-r25-canonical-adoption.patch` and
**not applied**.

## 7. G06 — successful producer, failed postcondition

The earlier `MISSING_REQUIRED_ENV / EXIT=3` is retained only as an actual
missing-environment refusal. It is **not** evidence of producer-then-postcondition
failure.

`g06_connected_controls.py` (**PASS 13/13**) establishes the real connected sequence
using the real wrapper, the real qualified interpreter and fresh assignments:

1. the producer really runs: `exit 0`, wrapper `overall_status 0`, `child_status 0`;
2. its genuine post-state artifact passes the wrapper's own
   `validate_post_state` → `PASS`;
3. **one** mandatory predicate (`mandatory_safety.tripwire`) is corrupted →
   `POST_STATE_SAFETY_NOT_SATISFIED`, attributed to `safety_field=tripwire`;
4. downstream success is prevented: no `PASS` post-state is produced;
5. a second genuine run also succeeds, then its mandatory artifact is treated as
   absent → `POST_STATE_MISSING` on that **same** run id;
6. producer exit **0** and mandatory postcondition **FAIL** coexist — the exact shape
   Central asked for.

Every observation is the enclosing caller's verdict or the process exit status, never
a file the child wrote about itself. Run ids are exact and never globbed.

## 8. G07 — coordination corrections

See `COORDINATION-CORRECTIONS.md`. Two corrections, both additive:

- `PULL_REQUESTS_TO_DATE=0` was **wrong and wrongly scoped**. Seven PRs exist. Correct
  disposition: no unauthorized merge on Central (0 merge commits, 0 multi-parent);
  no Central-created PR in this lane (`arena/b7904c38-agrisence` heads **no** PR —
  verified explicitly); and an existing, independent PR **#7** on
  `arena/2992a1da-agrisence` at `2ec799fa045ecb3747d8250e9dc0237fc3969e0b`, which was
  observed but **not** consumed, merged or modified.
- `F05_R25_ADOPTION_DECISION=R25_ADOPTION_NOT_REQUIRED` contradicted the index.
  Corrected to `R25_CANDIDATE_SPECIFIC_PROOF_SOURCE_ADOPTION_REQUIRED`, status
  `PROPOSAL_ONLY_PENDING_CENTRAL_AUTHORIZATION`.

## 9. Boundary

Canonical proof tests, the historical strict audit, production calculations,
thresholds, scientific artifacts, farm configuration and protected schemas are
unmodified. No merge, PR creation, deployment, protected-DB migration or physical
actuation. Full S3 and full regression not run; S5 not started. Single writer, one
publication target, non-force.
