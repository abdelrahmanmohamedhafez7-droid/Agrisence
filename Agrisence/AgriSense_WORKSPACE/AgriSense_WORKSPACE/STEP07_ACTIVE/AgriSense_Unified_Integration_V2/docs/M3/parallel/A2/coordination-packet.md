# A2-CP02-R1 — Coordination Packet (§23)

**From:** A2 lane (`arena/33eb9825-agrisence`) · **To:** central review / lead / owners
**Subject:** A2-CP02 + A2-CP02-R1 bounded independent S4 disease compatibility implementation — corrective continuation complete
**Status:** `READY_FOR_REVIEW`

## 1. What was delivered

| Artifact | Path (backend-relative) |
|---|---|
| Independent candidate report (11 dispositions) | `docs/M3/parallel/A2/S4_INDEPENDENT_CANDIDATE_REPORT.md` |
| C1 contract ledger (14 obligations, producer↔consumer, F01–F04 + MOD table) | `docs/M3/parallel/A2/disease-contract-ledger.md` |
| Shared change requests (2 × 17-field, PROPOSED, none applied) | `docs/M3/parallel/A2/shared-change-requests.md` |
| Real inference evidence (REAL vs CONTROLLED, synthetic disclosed) | `docs/M3/parallel/A2/real-inference-evidence.md` |
| Path ownership manifest (deny-by-default) | `docs/M3/parallel/A2/path-ownership-manifest.txt` |
| Regression summary (literal commands) | `docs/M3/parallel/A2/regression-summary.md` |
| CP01 acceptance record (lane-local, CP01 archives untouched) | `docs/M3/parallel/A2/CP01_ACCEPTANCE_RECORD.md` |
| This packet | `docs/M3/parallel/A2/coordination-packet.md` |
| Tests (6 files, 91 items) | `tests_disease/test_parallel_s4_*.py` |
| Lane helpers + DB proof workers + capture worker | `tests_disease/parallel_s4/**` |
| Raw evidence logs (failed attempts preserved) + JUnit + manifests | `docs/M3/parallel/A2/evidence/**` |
| **R01 canonical MOD-01..12 mapping (11 fields each)** | `docs/M3/parallel/A2/A2_R01_CANONICAL_MOD_MAPPING.md` |
| **R05 six-journey applicability mapping (10 fields each)** | `docs/M3/parallel/A2/A2_R05_SIX_JOURNEY_APPLICABILITY.md` |
| **R02 F03 partition tests (25)** | `tests_disease/test_parallel_s4_f03_inconclusive_partitions.py` |
| **R03 F04 ancillary lifecycle tests (13)** | `tests_disease/test_parallel_s4_f04_ancillary_lifecycle.py` |
| **R05 DB guard + protected integrity workers** | `tests_disease/parallel_s4/db_guard.py`, `protected_integrity_check.py` |

## 2. Headline results (CP02-R1 final)

- **11/11 CP02 dispositions: `EXISTING_CONTRACT_ALREADY_PROTECTS`** (candidate report §4);
  **R1 dispositions in report §10.7** (A2_R01..R05 + S4_F01..F04 + SCR decisions).
- **R01:** canonical MOD-01..12 mapping (11 fields each) committed; misleading MOD claims and
  test names corrected (withdrawal trail retained); no system-wide MOD acceptance.
- **R02/F03:** 25 finite-partition tests — contract holds (200-normalize / 500-loud /
  503-fail-closed); disposition `EXISTING_CONTRACT_ALREADY_PROTECTS`; no production edit.
- **R03/F04:** 13 new + 8 renamed tests — cucumber identity, warm cache, activation→routing→
  rollback with REAL frozen inference, threaded version consistency; disposition
  `EXISTING_CONTRACT_ALREADY_PROTECTS`; no production edit.
- Focused (after executable commit `9988760`): disease **214 passed / 1 skip**, s4 subset
  **129 passed**, shared/journey **74 passed**, real capture exit 0.
- **ONE final full regression: `tests tests_disease` → 6325 passed, 1 pre-existing conditional
  skip, 0 failed, exit 0, wall 211 s** — JUnit `junit-full-regression-r1.xml` agrees
  (6326 = 6325 + 1, 0 failures, 0 errors); literal invocation + DB_GUARD_JSON in
  `evidence/raw/r1-full-regression.log`.
- **R05 protected: 26/26 scientific + six registered component digests + rollbacks + pinned
  identities + generator `--check` MATCH before AND after** the final regression
  (`r1-integrity-before.log` / `r1-integrity-after.log`).
- DB: db_guard PASS in-process (wrong var unset, fresh exclusive DB, PRAGMA match, default DB
  absent); repo default DB absent throughout post-checks.
- DB isolation: prospective proofs A/B PASS + two-direction posthoc PASS; wrong var unset;
  repo default DB absent throughout.
- REAL inference (synthetic input, disclosed): tomato 0.396636/0.396649, cucumber 0.2139 —
  identical values to the CP01 record; hybrid debug shows REAL detector + default full-image
  fusion branch; CONTROLLED branches labeled separately.
- **Production edits: zero.** Allowlist held for every commit.

## 3. Decisions requested from central/owners

1. **SCR-A2-01 — `REJECTED_AS_BLANKET_CONVERSION`** (central decision applied; original
   proposal retained in `shared-change-requests.md`; loud hard-fail behavior retained; no A2
   action pending).
2. **SCR-A2-02 — `DEFERRED_TO_CENTRAL_API_COMPATIBILITY_REVIEW`** (central decision applied;
   any future structured-error change must be additive/versioned and preserve existing
   `{"detail": ...}` clients; dependent owner: central API compatibility review + Flutter).
3. Accept/reject the CP02+R1 candidate and its dispositions (report §4 + §10.7); independent
   review is the next step. No other owner decision is required for A2; no blockers hit.

## 4. Explicit non-claims

- No merge, PR, release, force-push, or other-branch operation performed.
- No system-wide MOD acceptance; no S3/S4-integrated/merge/release acceptance claimed.
- No accuracy/diagnosis/treatment claims; synthetic ≠ accuracy; Rule5 remains advisory-only
  (`automatic_treatment=false`, `guidance_only_no_actuation=true`, `physical_model_eligible=false`,
  `actuator_authorized=false` verified on every partition).
- ENV-002 historical limitation preserved; CP01 archives never rebuilt/retransmitted.
- A1 lane (`arena/39adb68d-agrisence`) and immutable source
  (`parallel/s4-disease-compatibility` @ `d57dfd05`) untouched.

## 5. Git publication

| Step | Result |
|---|---|
| Checkpoint 1 (executable first: tests + C1 docs + raw evidence) | commit `d469dc0` — 23 files, allowlist check PASS |
| First push (remote was ABSENT; created by this push, no force) | `git push origin HEAD:refs/heads/arena/33eb9825-agrisence` → `* [new branch]`, verified remote == `d469dc0…` |
| CP02 evidence commit | `c250445` (remote == local at R1 entry) |
| **R1 executable commit (tests + workers first; TESTED_EXECUTABLE)** | `9988760d73d25725d8ef7f33c40db7a325776896`, tree `50af9fa071c258ec3c58868a974730c38f5a4d2c` |
| **R1 evidence commit (docs + logs + JUnit; no executables)** | see final `git log` after publication |
| **R1 publish (only after allowlist + `ls-remote` + fast-forward check)** | `git push origin HEAD:refs/heads/arena/33eb9825-agrisence` → final remote verification |

## 6. Handover notes for the next A2 checkpoint

- Test seams that proved stable and reusable: `tests_disease/parallel_s4/helpers.py`
  (canned raw, sandbox registries, fake adapter), `sandbox_model_registry` with `extra_files`
  for artifact copies (note: tomato weights file is `models/tomato/v1/best_finetuned_model.pth`).
- Contract facts discovered during CP02 that supersede older notes: rule_5 authority fields live
  under `rule_5.details`; `common.OK` serializes as `suitable_per_available`; mapping
  `result_type` is the mapping `kind` (`disease`/`healthy`); `specialist_confirmation=True` for
  non-healthy kinds means "confirmation still required"; low-confidence route guidance on the
  synthetic fixture is `inconclusive` (<0.60); `PredictionContractError`/`RegistryError`/
  `ComponentError` surface as 503 with the exact `str(exc)` while generic exceptions get the
  fixed `Model inference failed…` message; `ComponentError` is NOT typed as
  `DiseaseComponentUnavailable` (SCR-A2-01).
- Evidence logs are force-added (`*.log` is gitignored repo-wide) — keep using
  `git add -f` for `docs/M3/parallel/A2/evidence/raw/*.log` only.
- Every future relevant process still needs a fresh exclusive `AGRISENSE_DB_PATH`
  (`env -u AGRISENCE_DB_PATH` first; never set the wrong var to an empty string — that failed
  attempt is preserved in `evidence/raw/db-proof.log`).

---

## §17 — CP02-R1 dispositions (returned to central)

| ID | Disposition | Basis |
|---|---|---|
| A2_R01 | `CORRECTED_IN_DOCUMENTATION_AND_TEST_NAMING` | canonical MOD-01..12 11-field records (`A2_R01_CANONICAL_MOD_MAPPING.md`); ledger/report corrections; lifecycle test renames (behavior preserved) |
| A2_R02 | `EXISTING_CONTRACT_ALREADY_PROTECTS` | 25 F03 partitions through real consumer; no defect; no production edit |
| A2_R03 | `ACCEPTED_BOUNDED_LIFECYCLE_AND_ROUTING_SCOPE` (R2 central) | F04 identity/warm-cache/activation/rollback/concurrency evidence + documented limitations; no production edit |
| A2_R04 | `COMPLETED_SINGLE_COMMITTED_FINAL_REGRESSION` | executable `9988760` → ONE final run: 6325 passed / 1 skip / 0 failed / exit 0; JUnit agrees |
| A2_R05 | `VERIFIED_BEFORE_AND_AFTER` | protected 26/26 + 6 components + pinned MATCH both phases; db_guard PASS; six-journey mapping committed |
| S4_F01 | `EXISTING_INDEPENDENT_ALLOWLIST_SEMANTICS_ACCEPTED_BOUNDED_SCOPE` | allowlist + decoded-format authority + caps preserved; ESP32-CAM transport documented future-only |
| S4_F02 | `EXISTING_PROTECTION_ACCEPTED_WITHIN_TESTED_SCOPE` | only `DiseaseComponentUnavailable` degrades; tests extended only where F03/F04 required |
| S4_F03 | `EXISTING_CONTRACT_ALREADY_PROTECTS` | R02 partitions (see A2_R02) |
| S4_F04 | `EXISTING_LIFECYCLE_PROTECTION_ACCEPTED_WITH_EXPLICIT_LIMITATIONS` (R2 central) | R03 evidence + limitations in ledger F04 / report §10.4 |
| SCR-A2-01 | `REJECTED_AS_BLANKET_CONVERSION` | central decision recorded in `shared-change-requests.md` |
| SCR-A2-02 | `DEFERRED_TO_CENTRAL_API_COMPATIBILITY_REVIEW` | central decision; additive/versioned requirement recorded |
| 11 candidate dispositions (CP02) | all `EXISTING_CONTRACT_ALREADY_PROTECTS` | candidate report §4 (unchanged by R1) |

**CP02-R2 partial progress (runtime-independent subset, completed earlier this session):**
workspace recovered from sandbox git-history reset to published `85db2d6` (48 files
byte-identical verified); R2-A incident disposition written (`A2_R1_DB_INCIDENT.md`);
MOD-03 evidence-basis correction (§14); F04 limitations documented (§13); inaccurate
evidence references corrected (§16). The subsequent runtime-blocked stop was SUPERSEDED by
the central runtime-recovery authorization — see §19 for the completed R2-B/R2-C/R2-D and
final regression.

Central statuses honored: `A2_CP01_FULL_GATE=ACCEPTED_WITH_DOCUMENTED_LIMITATIONS`,
`A2_CP02=IMPLEMENTED_PENDING_TARGETED_CORRECTIONS`, `A2_CP02_R1=AUTHORIZED_BOUNDED_CORRECTIVE_SCOPE`,
`S4_INTEGRATED=NOT_ACCEPTED`, `MERGE/RELEASE=NOT_AUTHORIZED`.

## §18 — Full coordination packet (CP02-R1)

**Entry identity:** branch `arena/33eb9825-agrisence`; entry HEAD `c2504458…` == expected;
tree `91cbac14…`; 0 behind / 2 ahead of baseline `d57dfd05…`; 33 A / 0 M / 0 D; porcelain clean;
remote work == local; remote source == baseline; A1 remote observed `659fe7c7…` (not touched).

**Executables committed before execution (deny-by-default allowlist PASS):**
`tests_disease/test_parallel_s4_f03_inconclusive_partitions.py`,
`test_parallel_s4_f04_ancillary_lifecycle.py`, `test_parallel_s4_lifecycle_cache.py` (renames),
`tests_disease/parallel_s4/db_guard.py`, `parallel_s4/protected_integrity_check.py`
→ `TESTED_EXECUTABLE=9988760d73d25725d8ef7f33c40db7a325776896`,
`TESTED_TREE=50af9fa071c258ec3c58868a974730c38f5a4d2c`.

**Runtime:** launcher `/tmp/agrisence-a2/run_a2.sh` sha `2a3517dc…` (unchanged);
freeze `runtime-preflight-freeze.txt` sha `75d305cf…` MATCH; Python 3.12.12; `YOLO_AUTOINSTALL=False`;
CPU-only; wrong var `AGRISENCE_DB_PATH` unset (`env -u`), correct `AGRISENSE_DB_PATH` set to a
fresh exclusive DB per process; db routing verified in-process before writes via
`-p tests_disease.parallel_s4.db_guard` (env-based; launcher unsets `PYTEST_ADDOPTS`).

**Focused candidate verification (post-commit):** disease 214/1/0; s4 129/0; shared+journey
74/0; REAL capture exit 0 (synthetic `a419254d…`, no accuracy claim); protected-before PASS.

**Single final regression:** literal command recorded in `evidence/raw/r1-full-regression.log`;
**6325 passed, 1 skipped (pre-existing conditional), 0 failed, 0 errors, exit 0, wall 211 s**;
JUnit `evidence/junit-full-regression-r1.xml` (6326 tests, 0 failures, 0 errors, 1 skipped);
DB_GUARD_JSON PASS inside the log; no weakened tests, no xfails, failed attempts preserved.

**Post-execution:** protected-after PASS (same scope as before); default DB + sidecars absent;
runtime shas unchanged; observability boundary respected (A2-observable artifacts only).

**Protected evidence scope:** 26 scientific artifacts
(`docs/M3/evidence/cp06-1/scientific-artifacts.sha256`), six registered component digests from
`component_registry.json` with COMPONENT_ID/REGISTRY_ENTRY/ACTIVE_VERSION/ROLLBACK_VERSION/
ACTUAL_ARTIFACT_PATH/EXPECTED_SHA256/OBSERVED_SHA256/RESULT rows, active+rollback selections,
disease/component/core registries, classifier+ancillary identities, Rule5+guidance,
Rule2 `594dbeba…`, owner inventory `8c6f3c2c…`, V3 `46d4a1d4…`, V4 `61d2ec02…`,
core registry `f3e2ebe7…`, shared matrix `2c9a9bd2…` + generator `--check` (read-only).

**Six journeys:** J1–J6 mapped with 10 fields each in `A2_R05_SIX_JOURNEY_APPLICABILITY.md`;
disease/R5 applicable to J3 + J6 only (optional); existing tests + final regression only;
no new journey testing; no invented journeys; no S3 claims; R12 strict S3 markers preserved.

**Non-claims:** no merge/PR/force-push/new-branch/release/A1 sync/physical actuation;
no system-wide MOD acceptance; no S3/S4-integrated acceptance; no camera/Flutter/firmware/
persistence/retraining/threshold work; ENV-002 preserved; CP01 archives untouched;
synthetic fixture disclosed; Rule5 advisory-only; `google_drive` connected but OFF — not used
(none needed).

**Publication gate (executed at close):** allowlist PASS → `ls-remote` pre-check →
`git push origin HEAD:refs/heads/arena/33eb9825-agrisence` → fast-forward verified →
remote == local HEAD. Evidence-only final commit (no Python/test/helper files in it).

**Stop:** `READY_FOR_REVIEW` — independent review next.

## §19 — CP02-R2 final coordination packet (runtime recovery + gates + corrections)

**Executables commit (all R2 code, pushed with gate):**
`bd633a7af140ff595eaad9b0fd1529d7971b62a7` (parent `cd269188…`; `ls-remote` pre-check =
`cd269188` ✓, fast-forward ✓, post-push remote == local ✓, porcelain clean). Contents
(8 files, allowlist-verified): `agrisense/adapters.py` (+15 lines, inconclusive-branch raw
gate ONLY), `tests_disease/parallel_s4/db_guard.py` (fail-closed rewrite),
`tests_disease/parallel_s4/guard_probe_driver.py` (new lane probe),
`tests_disease/test_parallel_s4_db_guard_controls.py` (new, 15+1 controls),
`tests_disease/test_parallel_s4_f03_inconclusive_partitions.py` (29 tests),
`tests_disease/test_parallel_s4_rule5_guidance.py` (+R2-D section),
`docs/M3/parallel/A2/A2_R2_F03_EIGHT_CONDITIONS.md`, `A2_R2_RUNTIME_RECOVERY.md`.

**Environment:** second sandbox git-history reset recovered by byte-verified FF to
`cd269188` (30 untracked + 19 ignored files all MATCH, backup
`/tmp/agrisence-a2-recovery2.wVeEHXfS`); embedded originals decoded
(`run_a2.sh` `2a3517dc…` 1324 B, freeze `75d305cf…` 2292 B == recorded baseline);
runtime rebuilt via immutable R12 `runtime.sh --build` at
`/home/user/.cache/agrisence-a2/runtime` with A2-owned build tools —
`LOCAL_RUNTIME_PREFLIGHT=PASS`, `BUILD_EXIT=0`; identities CPython 3.12.12 / SQLite
3.50.4 (`4d8adfb3…` source id) / OpenSSL 3.0.20 / zlib 1.3.1 / freeze `75d305cf…` /
pip check clean. Launcher staged original bytes at `/tmp/agrisence-a2/run_a2.sh`;
torch-first plugin restored from documented recipe. ENV-002 unchanged; CP01 archives
untouched outside Arena; no system-wide installs; no shared script/requirements edits.

**R2-B PASS:** fail-closed pre-import guard + in-process app/store/PRAGMA triple on one
fresh exclusive lane DB; 15 negative causal controls (specific REASON codes, 5-line
proofs, import-reached flags, no PASS verdict on unsafe input) + 1 positive → 16 passed
(`evidence/raw/r2b-db-guard-controls.log`); no default DB ever created.

**R2-C PASS:** bounded `adapters.py` correction under the documented 8 conditions; 29
partition tests (permitted → 200 exact envelope; 8 malformed classes → 503 exact detail,
standalone AND integrated; cucumber sentinel positive; tomato sentinel negative)
(`evidence/raw/r2c-f03-focused.log`).

**R2-D PASS:** integrated assertions on `body["disease_monitoring"]["rule_5"]["details"]`
+ six unconditional authority flags at actual locations + 3 assertion-sensitivity
controls (`evidence/raw/r2d-rule5-focused.log`, 24 passed).

**Focused runs:** S4 lane 154 passed; `tests_disease` 239 passed + 1 skipped;
shared/journey 74 passed — default DB absent after each.

**Single final full R2 regression (after executables committed):**
`6350 passed, 1 skipped, 0 failed, exit 0, 182.60 s` (literal command in report §11 and
`evidence/raw/r2-full-regression.log`); JUnit `evidence/junit-full-regression-r2.xml`
tests=6351 / failures=0 / errors=0 / skipped=1; DB guard PASS; default DB absent.
Protected BEFORE + AFTER: 26/26 scientific + all six component/rollback/pinned digests +
matrix `--check` MATCH (`r2-protected-before.log`, `r2-protected-after.log`).
DB isolation proof PASS (`r2-db-proof.log`); real-inference capture exit 0 with frozen
values (tomato 0.396649 / cucumber 0.2139) and all authority flags false
(`r2-real-inference-capture.log`).

**Attribution:** R1 `6325P/1S` + JUnit 6326 remain historical-only, never attributed to
R2. R2 evidence is attributed only to `bd633a7…` + the evidence commit that carries it.
No accuracy claims; Rule5 advisory-only; `S4_INTEGRATED=NOT_ACCEPTED`; no system-wide MOD
acceptance; no S3 acceptance; `MERGE/RELEASE/PHYSICAL_ACTUATION` not started/not
authorized. Historical ENV-002 and the closed R1 DB incident disposition stand as
recorded. `google_drive` connected but OFF — not used (none needed).

**Stop:** `READY_FOR_REVIEW` — independent review next.

---

# §19 CP02-R3 coordination packet (final residual checkpoint — published)

## A2_R3_EXECUTION_IDENTITY
Branch `arena/33eb9825-agrisence` (only), from source baseline
`d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`; entry HEAD `ef40dff6295307e59fd21c78e3f77094f87630fc`
+ §11 preservation `3e7c9f13807acea65d8aab2297cebffc9139c6d4`; no reset/rebase/merge/PR/merge,
no A1 sync (A1 `23cba628…` untouched). Chain:
`d469dc0 → c250445 → 9988760 → 85db2d6 → cd269188 → bd633a7 → ef40dff → 3e7c9f1 → 71a9df1` → evidence commit.
Final tested executable **`71a9df1fabd70e75d938c0ddedcd270b30f7605c`**, tree
**`6cd4969f17f02dc4ae9d0ac570b2a035021c0e88`**, verified equal to remote before execution.

## A2_R3_ENTRY_CHECK
ALL PASS — entry history/tree clean, ancestry `0/9` vs baseline, 8 changed paths vs
ef40dff pre-execution (allowlist-verified), no shared/pre-A2 modifications.

## A2_R3_SAFETY_BOUNDARIES_AND_ENVIRONMENT
NO shared edits; deny-by-default write ownership enforced (staged-path allowlist
scan printed OK for all 8 executable paths, OUT_OF_ALLOWLIST absent); the only
production change is the R3-E sentinel identity binding in `agrisense/adapters.py`
(+19/-9 lines within the R2 inconclusive branch); R2 historical results preserved
(R1 6325P/1S/1W, R2 6350P/1S/1W — never attributed to R3); ENV-002 unchanged;
`AGRISENCE_RUNTIME_ROOT` separate; runtime reused (NO rebuild — `RUNTIME_ID_OK`
3.12.12 / OpenSSL 3.0.20 / SQLite 3.50.4 / zlib 1.3.1, freeze `75d305cf…`,
launcher `2a3517dc…`); `HOME=/home/user/.agrisence-a2`,
`XDG_CACHE_HOME=/home/user/.cache/agrisence-a2`, `TMPDIR=/tmp/agrisence-a2/tmp`,
`PYTHONPATH=<runtime>/pytest-plugin:<backend>`, `YOLO_AUTOINSTALL=False`,
`CUDA_VISIBLE_DEVICES=-1`, single-line `env -u …` invocations, no credentials,
original launcher/package-freeze/build-log bytes preserved under
`docs/M3/parallel/A2/runtime-recovery/original/` (§11 commit `3e7c9f1`),
original R2 raw log untouched.

## A2_R3_ASSIGNMENT_MODEL
Independent per-process directory via `AGRISENCE_LANE_PROCESS_DIR` (never inferred
from the DB path): trusted wrapper `tests_disease/parallel_s4/run_lane.py`
allocates a fresh `mkdtemp(dir=/tmp/agrisence-a2-cp02, prefix='proc-')` 0700
uid-owned directory, binds both variables, rejects preset/unsafe values
(`WRAPPER_PRESET_ENV_UNSAFE`), verifies interpreter (3.12.12 under the runtime)
and launcher sha `2a3517dc…` BEFORE pytest, runs a stdlib-only pre-import gate
with an independent meta_path import tripwire, then `pytest.main` with the
in-process guard plugin (revalidation + app/store/PRAGMA attestation); post-run
default-DB/sidecar confinement checks + `WRAPPER_FINAL_JSON`. Collection-only
invocations run the same prerequisites (no bypass). `Path.exists()` is never
proof of absence — lstat-class inspection throughout; unsafe symlinks are
rejected, never resolved-then-accepted, never modified.

## A2_R3_DATABASE_INVOCATION
Final regression (canonical, cwd backend root):
`env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH -u AGRISENCE_LANE_PROCESS_DIR /tmp/agrisence-a2/run_a2.sh -m tests_disease.parallel_s4.run_lane -- -q -p tests_disease.parallel_s4.db_guard tests tests_disease -ra --tb=short --junitxml=docs/M3/parallel/A2/evidence/junit-full-regression-r3.xml`
(wrapper → `proc-fu8l2a71`). Controls/proofs/real-capture used single-line
`env -u AGRISENCE_DB_PATH AGRISENSE_DB_PATH=<fresh-cp02-dir>/state.sqlite3 AGRISENCE_LANE_PROCESS_DIR=<fresh-cp02-dir> …`
invocations for probe/workers. Repo default DB never created (verified ABSENT
after every execution). Historical DBs never opened/restored/deleted/overwritten.

## A2_R3_GUARD_RATIONALE_AND_FAIL_CLOSED_BEHAVIOR
Pre-import: assignment validity (root existence+lstat-not-symlink, uid, mode
`&0o077==0`) → correct var present+absolute → parent = lstat-inside-assignment
(exact binding; prefix-lookalike and other-valid-sibling rejected) →
lstat-not-symlink parent → protected roots → historical recovery marker →
symlink-aware target/sidecar/default-DB inspection (`TARGET_SYMLINK`,
`SIDECAR_SYMLINK`, `EXISTING_DB_OR_SIDECAR`, `UNEXPECTED_DEFAULT_DB` —
dangling included) → no pre-existing default DB → no startup hooks →
pre-import app-import tripwire. Any failure ⇒ FAIL JSON + exit 3, no app
import, no file creation/deletion. Post-import: `api.app._db_path` =
`GreenhouseStore.db_path` = `PRAGMA database_list main` = assignment target;
attestation records `FORBIDDEN_VAR_VALUE=null` (absent) and the correct
variable's value only under `CORRECT_VAR_VALUE` (R3-D correction — the R2 raw
log is preserved unchanged); positive sequences are explicitly disclosed as
`positive_sequence_initializes_application_and_disposable_db`.

## A2_R3_CAUSAL_CONTROLS
25/25 PASS (`evidence/raw/r3-controls.log`): retained R2 reasons
(`CORRECT_VAR_MISSING_OR_EMPTY`, `FORBIDDEN_VAR_PRESENT`×3, `DB_PATH_NOT_ABSOLUTE`,
`DB_PARENT_NOT_LANE_OWNED` lookalike, `DB_PATH_INSIDE_PROTECTED_ROOT`,
`DB_PATH_TRAVERSAL_COMPONENT`, `DB_PARENT_SYMLINK`, `DB_PATH_HISTORICAL_LOCATION`,
`EXISTING_DB_OR_SIDECAR`×2, `UNEXPECTED_DEFAULT_DB`, `DIAGNOSTIC_CONTROL_PRESENT`,
`PREMATURE_IMPORT:api.app` — detection-after-violation, tripwire records 29
pre-gate import modules) + new `TARGET_SYMLINK` (dangling + existing),
`SIDECAR_SYMLINK` (dangling), `ASSIGNMENT_UNSET_OR_INVALID`,
`TARGET_PARENT_NOT_ASSIGNED` (other-valid-dir), default-DB dangling symlink,
`STARTUP_HOOK_LOADED:sitecustomize`, wrapper `WRAPPER_PRESET_ENV_UNSAFE`
(pre-pytest, tripwire files empty) + positives: full fresh-dir attestation
(`ACTUAL_ASSIGNED_PROCESS_DIRECTORY`/app/store/PRAGMA triple,
`CANONICAL_AGREEMENT`, `SIDECAR_CONFINEMENT`, `PROTECTED_DEFAULT_DATABASE_STATE`,
`FORBIDDEN_VAR_VALUE=null`) and wrapper collect-only boundary. Causal proof =
independent meta_path tripwire + filesystem observation + 5-line printed proof —
not the guard's self-report alone.

## A2_R3_F03_SENTINEL_BINDING
Production change (sole): source-text occurrence predicate replaced by explicit
frozen-model identity binding — CROP=cucumber, REGISTRY_KEY=v1,
PUBLIC_VERSION=cucumber-model-v1.0.0, ADAPTER_TYPE=cucumber_hybrid_v1,
IMPLEMENTATION=models/cucumber/v1/inference.py, SENTINEL='Not Supported'
(registry entry verified field-by-field). No mutable-active dependence;
inconclusive contract preserved (raw confidence discarded; normalized
`None/None/0.0/inconclusive`); classified path untouched; malformed →
`PredictionContractError` → 503. 8 finite identity controls PASS
(`test_parallel_s4_f03_sentinel_identity.py`): genuine identity, explicit
selection independent of active (active key does NOT inherit), another registry
key, another public version, another adapter type, another implementation
identity, future implementation containing the same text (rejected), HTTP
explicit-selection boundary. Real artifacts untouched (implementation sha
`a78522ba…` RECORDED-observed unchanged). Eight-condition justification updated
to the canonical §9 list with R3 correction+evidence
(`A2_R2_F03_EIGHT_CONDITIONS.md`, committed with executables).

## A2_R3_RULE5_ASSERTION_FIX
`test_f03_integrated_permitted_none_stays_advisory` now asserts unconditionally at
`body["disease_monitoring"]["rule_5"]["details"]` via the mandatory
`_assert_integrated_rule5` helper: all six authority flags, `guidance_status=
no_classification`, empty actions, no confirmed diagnosis, no fabricated healthy,
no physical eligibility, no actuator authorization, plus honest inconclusive
prediction + model/version provenance. R2-D integrated Rule5 proof, sensitivity
controls, and the shared workflow untouched.

## A2_R3_FOCUS_VERIFICATION
controls 25, sentinel+F03+rule5 61, S4 lane 171, disease 256+1S, shared 74 —
all PASS via the wrapper (`r3-controls.log`, `r3-f03-sentinel-focused.log`,
`r3-focused-s4.log`, `r3-focused-disease.log`, `r3-focused-shared.log`);
default DB absent after each; no mutation-capable F03/full-regression ran
before these controls passed.

## A2_R3_FULL_REGRESSION
**6367 passed, 1 skipped, 0 failed, pytest exit 0, enclosing exit 0, wall 179 s**
(the ONE final full regression; literal command in §A2_R3_DATABASE_INVOCATION;
complete stdout/stderr `evidence/raw/r3-full-regression.log`; JUnit
`evidence/junit-full-regression-r3.xml` tests=6368/failures=0/errors=0/skipped=1 —
agrees; pipeline status NOT_APPLICABLE; runner/producer statuses 0/0; wall 179 s).
Attribution: R3 executable `71a9df1…` only.

## A2_R3_PROTECTED_STATE
BEFORE `r3-protected-before.log` + AFTER `r3-protected-after.log`: 26/26
scientific pins, six component digests + rollbacks, V3/V4/core/Rule2/owner
digests, matrix + generator `--check` — all MATCH, `failures: []`.
Default DB ABSENT before/during/after; assignment dirs confined under
`/tmp/agrisence-a2-cp02`; sidecars confined; no historical DB touched;
no shared edits; deny-by-default honored; no credentials/secrets/binaries/DBs
staged (staged diff scanned: NO_SENSITIVES, binary scan clean).

## A2_R3_STATUS
`A2_CP02_R3=COMPLETED_WITH_FINAL_REGRESSION_AND_EVIDENCE` — all authorized
residuals closed (R3-A…R3-G); `S4_INTEGRATED=NOT_ACCEPTED`; `S5=NOT_STARTED`;
`MERGE/RELEASE/PHYSICAL_ACTUATION=NOT_AUTHORIZED`; R1/R2 results historical-only;
ENV-002 unchanged; stop for final independent review.
