# A3 — Final Coordination Packet

```
LANE=A3
CHECKPOINT=CP01-P4
BASE_SHA=d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d
ACTUAL_BRANCH=arena/eb780cb6-agrisence
APPROVED_BRANCH_MAPPING=APPROVED (arena/eb780cb6-agrisense; originally proposed parallel/runtime-reproducibility left UNCREATED, verified absent at origin)
LOCAL_HEAD=<see "Identities" below — evidence commit>
REMOTE_HEAD=<same as LOCAL_HEAD after push>
TESTED_EXECUTABLE=044d915ee1c410c42b949534e7a6452712ab4e48
TESTED_TREE=f8cce4e5be7659a76f0f35b898597709fe5ab6f7
EVIDENCE_HEAD=<the commit that adds this packet>
WORKTREE_STATUS=clean (only A3-owned paths ever added)
ENVIRONMENT_KIND=INDEPENDENT_FRESH_HOST_OR_CONTAINER
HOST_PROVENANCE=E2B sandbox ixirxl42i678vca8i3unx / template jalyrq61z6ksrcytlqtk; Debian 12 bookworm; Linux 6.1.158+ x86_64; glibc 2.36; gcc 12.2.0; image digest NOT exposed to guest
WORKSPACE_ISOLATION=EXCLUSIVE (private 0700 A3 root outside the repository; no A1/A2/CP05/CP06 path exists in this sandbox)
DISK_PREFLIGHT=PASS 18.1 GiB free / 5.68 M inodes free before downloads; 12 GiB used afterwards
A3_01=COMPLETE (source, environment, ownership, prerequisite inventory recorded)
A3_02=COMPLETE (11/11 archives exact, clean build exit 0, runtime identity exact, freeze byte-identical, pip check 0)
A3_03=COMPLETE (guarded boundary 39/39 controls, real backend + real model inference, full regression 6196 passed)
A3_04=COMPLETE (this documentation set + checksummed evidence)
ARCHIVE_INTEGRITY=PASS 11/11 exact digests; SQLite header abd1514e… verified separately; R12 vs CP06 xorgproto identities kept distinct
PACKAGE_FREEZE=PASS 123 entries byte-identical; sha256 75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597
NATIVE_LINKAGE=PASS _ssl→deps/lib64/libssl.so.3, _sqlite3→deps/lib/libsqlite3.so.0, zlib→deps/lib/libz.so.1, libGL.so.1→libGLX/libGLdispatch (genuine GLVND 1.6.0)
DATABASE_PREIMPORT_SAFETY=PASS gate runs stdlib-only before any application import; tripwire checked first
DATABASE_CAUSAL_CONTROLS=PASS 39/39 (every control asserts exact exit + exact reason)
DATABASE_POST_EXECUTION_SAFETY=PASS mandatory parent re-validation on every invocation
Q1_POST_STATE_ENFORCEMENT=PASS (missing→5, malformed→5, incomplete→5, attestation fail→5, child fail preserved→7, positive→0)
Q2_STARTUP_PREIMPORT_BOUNDARY=PASS (sitecustomize/.pth/PYTHONSTARTUP/user-site/pre-gate import all rejected; rejected import created no DB)
Q3_ASSIGNMENT_ROOT_SAFETY=PASS (permissions/ownership/symlink/missing root and symlink/foreign/sibling child all rejected)
BACKEND_STARTUP=PASS loopback start 1.02 s, health 200, OpenAPI 48 paths, 6 readings 200, workflow evaluate 200, restart on same file (inode identical), 13 tables persisted
REAL_MODEL_INFERENCE=PASS tomato GRU 79.3428 / persistence 23.6 / CatBoost diag 23.6327; cucumber ensemble 19.9173/83.9168; tomato Leaf_Mold 0.4643; cucumber Powdery_Mildew 0.2145; Rule5 via rules_bridge; all 3 import orders exit 0; 14/14 artifact digests match
FULL_REGRESSION=PASS 6196 passed, 1 skipped, 1 warning, exit 0 (195.61 s) on the exact committed executable
PROTECTED_INTEGRITY=PASS 26/26 artifacts, 6/6 components, V3/V4, freeze, shared scripts, default DB absent — before and after
PATH_OWNERSHIP=PASS only docs/M3/parallel/A3/** and scripts/f02_b3_2_runtime/parallel_a3/** added
CHANGED_PATHS=<list below>
RT01=PASS BY REFERENCE (archive integrity controls exercised by the regression suite; no RT01 artifact was modified)
RT02=NOT CLOSED BY A3 (remains open; A3 provides reproducibility evidence only)
M3_B_RUNTIME_EXCEPTION_001=NOT CLOSED BY A3 (remains open)
WINDOWS_LINUX_INTEGRITY=NOT VERIFIED (Linux-only execution; no line-ending or LFS policy changed)
CLEAN_HOST_REPRODUCIBILITY=ESTABLISHED_PENDING_REVIEW
SHARED_CHANGE_REQUESTS=NONE RAISED (two observations recorded, both handled in-lane)
REMAINING_MATERIAL_BLOCKERS=None for A3 scope; limitations listed below
FINAL_COMBINED_RELEASE_RETEST=PENDING
READY_FOR_INDEPENDENT_REVIEW=YES
```

## Identities

| Item | Value |
|---|---|
| Base commit / tree | `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` / `cf71d1ce232ab7dec89c947be0c9bf8dddb3f1d6` |
| CP01-P1 (A3-01 inventory) | `51bdbb4` |
| A3-03 boundary scripts | `ddfe601` |
| Executable validation candidate | `fecbd84` |
| Executable candidate + TMPDIR fix = **tested executable** | **`044d915`** (tree `f8cce4e5be7659a76f0f35b898597709fe5ab6f7`) |
| Evidence commit (this packet) | the commit adding `docs/M3/parallel/A3/*` and its evidence |
| Remote | `origin/arena/eb780cb6-agrisence` |
| Immutable source branch | `parallel/s4-disease-compatibility` = `d57dfd0…` (unchanged) |
| `parallel/runtime-reproducibility` | absent (never created) |

The executable candidate (`044d915`) and the execution evidence are deliberately in
separate commits.

## Changed paths (all new files)

```
docs/M3/parallel/A3/CLEAN_RUNTIME_CANDIDATE_REPORT.md
docs/M3/parallel/A3/runtime-provenance.md
docs/M3/parallel/A3/archive-and-wheel-verification.md
docs/M3/parallel/A3/clean-install-runbook.md
docs/M3/parallel/A3/path-ownership-manifest.txt
docs/M3/parallel/A3/regression-summary.md
docs/M3/parallel/A3/database-isolation-evidence.md
docs/M3/parallel/A3/shared-change-requests.md
docs/M3/parallel/A3/coordination-packet.md
docs/M3/parallel/A3/evidence-manifest.sha256
docs/M3/parallel/A3/evidence/**                          (raw logs, JUnit, JSON records)
scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py
scripts/f02_b3_2_runtime/parallel_a3/a3_bootstrap.py
scripts/f02_b3_2_runtime/parallel_a3/a3_pytest_plugin.py
scripts/f02_b3_2_runtime/parallel_a3/a3_run.py
scripts/f02_b3_2_runtime/parallel_a3/a3_controls.py
scripts/f02_b3_2_runtime/parallel_a3/a3_infer.py
scripts/f02_b3_2_runtime/parallel_a3/a3_serve.py
```

No existing file was modified, renamed or deleted. Both sides of the path set were
checked; no file-mode change was made to any pre-existing file.

## Exact test commands and exits

```bash
# 1. full backend regression (tested executable 044d915)
<A3PY> scripts/f02_b3_2_runtime/parallel_a3/a3_run.py --mode pytest \
  --label full-regression-final -- -q tests tests_disease -ra --tb=short \
  --junitxml=<A3_ROOT>/evidence/junit-full-regression.xml
# child exit 0 · post-state PASS · overall 0 · 6196 passed, 1 skipped, 1 warning, 195.61 s

# 2. finite safety controls
<A3PY> scripts/f02_b3_2_runtime/parallel_a3/a3_controls.py
# A3_CONTROLS=PASS · 39 controls, 39 passed, 0 failed, 3.8 s

# 3. real-model inference
<A3PY> scripts/f02_b3_2_runtime/parallel_a3/a3_run.py --mode script --label real-inference -- a3_infer.py
# overall 0 · 26.3 s · 14/14 artifact digests match

# 4. backend start/stop/probe/restart
<A3PY> scripts/f02_b3_2_runtime/parallel_a3/a3_run.py --mode script --label backend-startup -- a3_serve.py
# overall 0 · 3.5 s · restart on the same file (inode identical)
```

## Shared dependencies

* Unmodified R12 runtime recipe: `scripts/f02_b3_2_runtime/{runtime,build-native,build-python,build-gl}.sh` (blobs `08cb0a79…`, `aa39cf30…`, `5d01047b…`, `0a6c4b64…`).
* Unmodified recorded inventories: `docs/M3/evidence/cp06-2/pip-freeze-before.txt` (`5315e2ed…`), `docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt` (`75d305cf…`).
* Unmodified application, tests, registries, artifacts, V3/V4 plans and historical evidence.
* Read-only engineering references consulted: A2 accepted `db_guard.py` / `run_lane.py` and A2/A1 recovery records at their pinned SHAs (inspected through git objects; never merged, cherry-picked or executed).

## Remaining limitations

1. No guest-visible image digest or hardware attestation — independence is established as
   "separate sandbox, no shared writable state, cold acquisition of every input".
2. Same distribution family as earlier lanes (Debian 12); no cross-distribution or
   cross-ABI portability claim.
3. CPU-only; no GPU claim (the CUDA wheel stack is installed because the freeze requires it).
4. Windows / cross-platform byte-integrity and LFS obligations not verified.
5. R12 strict completion audit's known incomplete S3 obligations untouched and open.
6. RT02 and `M3-B-RUNTIME-EXCEPTION-001` remain open.
7. The runtime root is ephemeral and not committed; recovery is via the runbook and the
   verified identities only.

A3 does not declare integrated S3/S4/S5 acceptance, Gate SW/FULL, external-client
interoperability, general portability or production readiness, and does not self-approve.
