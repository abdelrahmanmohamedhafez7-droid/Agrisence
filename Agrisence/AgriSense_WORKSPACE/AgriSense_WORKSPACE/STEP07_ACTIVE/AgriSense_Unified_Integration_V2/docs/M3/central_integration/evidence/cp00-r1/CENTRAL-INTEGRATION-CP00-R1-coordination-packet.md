# CENTRAL-INTEGRATION-CP00-R1 — Coordination Packet

**Role:** `CENTRAL_INTEGRATION_EXECUTOR`  
**Checkpoint:** read-only discovery and CP01 proposal only  
**Artifact root:** `/home/user/central-integration-cp00-r1-arena-d047b5b9/`  
**Canonical source:** `parallel/central-integration`  
**Origin:** `https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git`

```text
CENTRAL_CP00=READY_FOR_INDEPENDENT_REVIEW
CENTRAL_CP01=NOT_STARTED
CP01_PROPOSAL=COMPLETE_BUT_NOT_APPLIED_NOT_AUTHORIZED
S4_INTEGRATED=NOT_ACCEPTED
STRICT_COMPLETION=NOT_RUN_HISTORICAL_A1_EVIDENCE_ONLY
BACKEND_TESTS=NOT_EXECUTED
MODEL_INFERENCE=NOT_EXECUTED
APPLICATION_IMPORT=NOT_EXECUTED
DATABASE_OPEN_CREATE_MIGRATE_DELETE=NONE
TRACKED_WORKTREE_MODIFICATIONS=NONE
MERGE=NOT_AUTHORIZED
DEPLOYMENT=NOT_AUTHORIZED
PHYSICAL_ACTUATION=NOT_AUTHORIZED
```

`READY_FOR_INDEPENDENT_REVIEW` means the requested discovery and proposal are
complete enough for review. It does **not** mean that the runtime exists, that the
combined tree has executed, that CP01 is authorized, or that a fresh central strict
S3 marker can be issued unchanged.

---

## 1. Entry identity and immutable source identities

### 1.1 Independently observed local identity

| Field | Value |
|---|---|
| Approved CP00 branch | `arena/d047b5b9-agrisence` |
| HEAD | `41db190a46bd7427c0077035df8d13c0ceb34a22` |
| Tree | `ebfbe9ab58df5e95b809de903259e77a1c264680` |
| Foundation | A1 frozen production tree, already present at HEAD |
| Worktree | clean at entry; tracked source remained untouched |
| Branch operations | no switch/create/rename/remap |
| Git mutations | no commit, merge, cherry-pick, push, PR, tag, or deployment |

The branch is the conditionally approved Arena CP00 branch. The canonical remote
`parallel/central-integration` independently resolved to the same A1 frozen commit.
An absent remote ref for the local Arena execution branch was not treated as a
blocker.

### 1.2 Frozen lane identities used for all diffs and exports

| Lane | Execution branch | Executable commit / tree | Frozen commit |
|---|---|---|---|
| A1 | `arena/39adb68d-agrisence` | `7eba346a09ae543e9de106ca999dc6b6fc657444` / `9c0758a702e41a86f4a6123104a60f9328b35ce7` | `41db190a46bd7427c0077035df8d13c0ceb34a22` |
| A2 | `arena/33eb9825-agrisence` | `71a9df1fabd70e75d938c0ddedcd270b30f7605c` / `6cd4969f17f02dc4ae9d0ac570b2a035021c0e88` | `73075c2952d1fc4d42a82735e09a883f5443d150` |
| A3 | `arena/eb780cb6-agrisence` | `697f140e8cdc3cb4715f5704aedce6ba84b636c0` / `507a0e69fd0ba179fdcfffda11ed5e9a77b70d39` | `2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4` |
| A4 | `arena/ab4efc72-agrisence` | `884d0ad769297132d64eda3f93afd378e87b37f2` / `202c8debf2549450d263c5b20d2c4e9faad7ad61` | `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9` |

Common baseline: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`, tree
`cf71d1ce232ab7dec89c947be0c9bf8dddb3f1d6`. Immutable object type, tree, ancestry,
and executable-to-frozen checks are in `immutable_verification.txt`. Only the
explicit frozen refs were fetched; the shallow-history recovery fetch is recorded in
`safe_unshallow_fetch.txt`. No moving HEAD was consumed.

---

## 2. Complete path inventory and collision analysis

### 2.1 Method

`build_inventories.py` used `git diff --raw -z -M --full-index` for every transition,
not the capped 300-path API response. It retained:

- complete root-relative NUL path sets and current-path sets;
- raw records and parsed JSON with full blob IDs, old/new modes and statuses;
- both source and destination for rename/copy records;
- additions, deletions, type changes, symlinks, gitlinks, and mode pairs;
- same-transition pairwise lane intersections and additional frozen-versus-other-
  transition intersections.

Raw files are under `inventories/`; intersections are under `intersections/`.
`inventory_summary.json` is the aggregate index. Empty intersection NUL files have
the standard empty SHA-256
`e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`.

### 2.2 Measured transitions

| Lane | Transition | Paths | Statuses | Mode pairs |
|---|---|---:|---|---|
| A1 | baseline→executable | 697 | 676 A / 21 M | 670 added 100644; 6 added 100755; 21 unchanged 100644 |
| A1 | baseline→frozen | 792 | 771 A / 21 M | 765 added 100644; 6 added 100755; 21 unchanged 100644 |
| A1 | executable→frozen | 95 | 95 A | 95 added 100644 |
| A2 | baseline→executable | 73 | 72 A / 1 M | 72 added 100644; 1 unchanged 100644 |
| A2 | baseline→frozen | 85 | 84 A / 1 M | 84 added 100644; 1 unchanged 100644 |
| A2 | executable→frozen | 19 | 12 A / 7 M | 12 added 100644; 7 unchanged 100644 |
| A3 | baseline→executable | 107 | 107 A | 107 added 100644 |
| A3 | baseline→frozen | 118 | 118 A | 118 added 100644 |
| A3 | executable→frozen | 15 | 11 A / 4 M | 11 added 100644; 4 unchanged 100644 |
| A4 | baseline→executable | 154 | 154 A | 154 added 100644 |
| A4 | baseline→frozen | 157 | 157 A | 157 added 100644 |
| A4 | executable→frozen | 4 | 3 A / 1 M | 3 added 100644; 1 unchanged 100644 |

Across all 12 transitions:

```text
DELETIONS=0
RENAMES_OR_COPIES=0
EXISTING_PATH_MODE_CHANGES=0
SYMLINKS=0
GITLINKS=0
TYPE_CHANGES=0
SAME_TRANSITION_PAIRWISE_INTERSECTIONS=18/18 EMPTY
ADDITIONAL_CROSS_TRANSITION_INTERSECTIONS=36/36 EMPTY
TOTAL_INTERSECTION_CHECKS=54/54 EMPTY
```

Thus there is no textual add/add or modify/modify collision among the frozen lane
path sets. Semantic compatibility still requires execution; disjoint paths alone are
not integrated acceptance.

### 2.3 Production ownership and protected intersections

A1's production foundation changes exactly six files (455 insertions, 101 deletions):

- `api/app.py`
- `api/unified_workflow.py`
- `preprocessing/feature_compatibility.py`
- `services/pump_simulation.py`
- `services/rule4_simulation.py`
- `services/vent_contracts.py`

A2 changes only `agrisense/adapters.py` in production. Its baseline and A1 foundation
blob are identical, so the A2 hunk has no competing A1 edit.

`protected_path_intersections.json` compares every lane transition with scientific,
registry/model, plan, package/runtime, 73-source, 49-proof, and S3-control sets. A2,
A3, and A4 have no intersections with those protected sets. A1's already-foundation
changes are the only intersections and are preserved as the current expected state.
The proposed 24-file CP01 payload intersects **none** of the 126 unique protected
paths in `cp01_protected_identities.json`.

---

## 3. A2 source and 19-file disease inspection

### 3.1 Exact adapter change

The A2 executable adds a 20-line hunk inside the existing inconclusive branch of
`agrisense/adapters.py::predict`:

- missing/`None` raw labels remain permitted;
- registered class strings remain permitted;
- raw `Not Supported` is accepted only for the exact cucumber identity:
  crop `cucumber`, registry key `v1`, public version `cucumber-model-v1.0.0`,
  adapter type `cucumber_hybrid_v1`, and implementation
  `models/cucumber/v1/inference.py`;
  merely containing the sentinel text in another implementation is insufficient;
- non-string, unregistered, empty/malformed, non-finite, and non-serializable raw
  labels fail closed as `PredictionContractError`; there is no coercion to a class
  or silent conversion to `None`;
- normalized inconclusive output remains `predicted_class=None`, `rule_label=None`,
  `confidence=0.0`, `status=inconclusive`, with honest raw provenance.

The exact patch is `a2_adapters_baseline_to_executable.patch`;
`a2_adapters_against_a1_frozen.patch` confirms its application context against A1.

### 3.2 Functional allowlist derived from real imports and tests

Nine functional modules plus `parallel_s4/__init__.py` and `parallel_s4/helpers.py`
are proposed. They contain 120 statically identified test functions and 146 measured
historical pytest cases. None imports the excluded A2 wrapper, DB-proof, integrity,
or capture helpers.

| Module | Historical cases | Principal coverage |
|---|---:|---|
| `test_parallel_s4_cucumber_hybrid.py` | 16 | frozen cucumber weights/detector/policy/preprocessing, real classifier and detector, fusion, percent→probability, inconclusive raw fault path |
| `test_parallel_s4_f03_inconclusive_partitions.py` | 29 | permitted and malformed raw labels, standalone/integrated loud failures, cucumber-vs-tomato sentinel boundary |
| `test_parallel_s4_f03_sentinel_identity.py` | 8 | exact registry/version/adapter/implementation binding and wrong-identity rejection |
| `test_parallel_s4_f04_ancillary_lifecycle.py` | 13 | ancillary identity, cache identity, active routing, rollback, bounded version consistency, sandbox-only registry mutations |
| `test_parallel_s4_image_validation.py` | 26 | MIME/decoded-format intersection, byte/pixel/side envelopes, EXIF/RGB, preprocessing metadata, internal-vs-validation errors |
| `test_parallel_s4_integration_seams.py` | 6 | optional unavailability vs contract/internal failures, workflow degradation boundary, invalid image handling |
| `test_parallel_s4_lifecycle_cache.py` | 8 | digest-bound cache, registration/activation/rollback, no unrelated fallback |
| `test_parallel_s4_rule5_guidance.py` | 24 | advisory guidance partitions, non-authority flags, integrated Rule5, assertion sensitivity |
| `test_parallel_s4_tomato_model.py` | 16 | frozen tomato registry/weights, real direct/route inference, class/confidence/version/malformed-output failures |
| **Total** | **146** | no skip in the historical S4 JUnit |

Minimal dependencies are the existing runtime packages (`torch` before TensorFlow
where documented, FastAPI TestClient, Pillow, pytest), existing `agrisense` modules,
A1 `api.app`, and the two selected helper files. Registry and model lifecycle probes
operate on verified temporary copies. Real-inference tests use the disclosed
synthetic leaf image; they establish execution/contracts, not diagnostic accuracy.

### 3.3 Exclusions and reasons

The following are **not** transplanted:

- `tests_disease/test_parallel_s4_db_guard_controls.py` (25 cases);
- `parallel_s4/db_guard.py`, `db_isolation_proof.py`, `guard_probe_driver.py`,
  `posthoc_isolation_check.py`, `protected_integrity_check.py`,
  `real_inference_capture.py`, and `run_lane.py`;
- all A2 historical docs/evidence;
- A2's wrapper and integrity checker as central mechanisms.

The A2 wrapper hardcodes A2 paths/runtime/launcher state, uses ordinary interpreter
startup, allocates its tripwire before canonical private-parent validation, and can
report post-check findings without failing the enclosing result. Its integrity
checker carries pre-A1 matrix/feature hashes. These are not central controls.
Real inference is still covered by the selected test modules, so
`real_inference_capture.py` is unnecessary.

---

## 4. A1/A3 isolation composition and Q1–Q3 disposition

### 4.1 Independent source observations

A1 supplies `database_isolation.py`, `pytest_db_isolation.py`, and
`isolated_pytest.py`: a fresh private per-process DB, correct-variable enforcement,
actual child app/store/PRAGMA attestation, executable/PPID/UID checks, sidecar
containment, and parent report validation. These remain in the foundation and their
proof tests remain unchanged.

A3 supplies the stronger top-level execution boundary:

- suppressed `-E -s -S -B` startup and explicit runtime/site activation;
- trusted `.pth` byte validation and constrained `sys.path`;
- pre-backend-import tripwire and pre-import database gate;
- literal canonical root and assignment-parent validation before allocation;
- unique direct-child private assignments;
- actual child attestation and mandatory post-state;
- fail-closed enclosing exit and finite causal controls.

### 4.2 Dispositions

| Question | Disposition | Reason |
|---|---|---|
| **Q1 — fail-closed post-state** | **ADOPT A3 WRAPPER** | Child success cannot rescue missing/malformed/failed post-state; post-state failure cannot rescue a failing child. The proposed checker independently requires child 0, overall 0, post-state PASS, four pytest/script safety values, and actual DB agreement. |
| **Q2 — safe interpreter startup** | **ADOPT A3 LAUNCHER** | `-E -s -S -B`, verified flags, inactive user site, pinned `.pth`, constrained paths, and pre-gate tripwire address execution before an ordinary pytest plugin could run. |
| **Q3 — canonical private root before tripwire allocation** | **ADOPT A3 ROOT/ASSIGNMENT GATE** | Literal path components, real directories, owner/mode/symlink checks, and trusted parent validation precede direct-child allocation. |

This is one bounded composition, not a third loosely coupled DB framework. Top-level
focused and final pytest processes use A3 directly; A1's runner is not nested beneath
them. A1 isolation tests remain test subjects and retain their own accepted internal
mechanisms.

### 4.3 Strict-audit composition limit

The existing strict audit is pinned to:

- branch `arena/39adb68d-agrisence`;
- runtime `/home/user/.cache/agrisence-b32`;
- that runtime's venv/base prefixes and exact CPython executable SHA;
- its own nested ordinary `sys.executable -m pytest` child and A1 evidence layout.

Wrapping that audit in A3 would not rebind those checks and would create two
isolation ownership layers. Editing its pins or bypassing its child is outside the
approved CP01 payload and would alter an authority/proof boundary.

Therefore:

1. CP01 may execute the unchanged 49 proof suites / 3,795 cases through A3.
2. That run is labeled `s3-proof-cases-not-strict-marker`.
3. Historical A1 `STRICT_COMPLETION=PASS` remains historical evidence only.
4. No new central `STRICT_COMPLETION=PASS` is proposed. A fresh marker requires a
   separate S3-authority-reviewed design and authorization.

The selected A3 tooling closure is 12 files: bootstrap, controls plus R1/R2,
DB guard, F04 probe, launcher, probe, `.pth` baseline, pytest plugin, runner, and
server validator (needed by R2 controls). `a3_infer.py` and all A3 docs/evidence are
excluded. Historical A3 acceptance remains preparation, not integrated acceptance.

---

## 5. S3 matrix, inventory, strict proof, and protected-identity impact

### 5.1 Independent static results

- All **73/73** current source files match the independent source inventory.
- All **7/7** protected source identities in the final inventory proposal match.
- The strict manifest contains **49 suites / 3,795 pinned cases**.
- `agrisense/adapters.py` is not one of the 73 source identities.
- None of the new A2 disease suites belongs to the 49 proof suites.
- Current matrix, generator, source inventory, global condition manifest, strict
  audit, and final proposal hashes are recorded in `s3_proof_static_analysis.json`.
- No selected payload path intersects the 126-path protected snapshot.

Accordingly, no automatic matrix row, inventory entry, condition-manifest field,
strict pin, proof count, scientific pin, registry selection, numerical bound, plan,
or authority status change is justified by this CP00 discovery. New disease tests
are additional S4/regression evidence, not silently promoted S3 proofs.

### 5.2 Required CP01 proof behavior

- Verify all 126 protected identities before and after.
- Run the generator with `--check` through the guarded boundary.
- Run S1, S2, and all 49 S3 proof suites unchanged.
- Reconcile exact collected identities/counts from JUnit, not console estimates.
- Keep the strict-audit limitation explicit; do not relabel proof-case success as
  strict completion or global closure.

---

## 6. Frozen model and preprocessing identity

Independent static checks found the A1/A2 registry blob identical and active tomato
and cucumber selections both `v1`.

| Artifact | SHA-256 |
|---|---|
| Tomato weights | `b5c498e22a2162f6a6ba84e45a7747426f65f1181325594dc771f0a9fa1184c7` |
| Cucumber weights | `22b80a1570ee071341eee00cb64b25834667388b0d97c08856721c93cb0bb0a0` |
| Cucumber detector | `15d4399e4f20ff774969cab2c06495e13c96fb2365b707d3a278e54fcaf57ec2` |
| Cucumber inference | `a78522ba401761ffb8590fd15d5c61f6fb556b543b2c74840ae2d0edc81f4b73` |
| Cucumber frozen policy | `1e2df3ace0b9f5214b8ce3e8406e56ea8af9099552feb37b20ee3c2144e0a530` |
| Cucumber portable preprocessing | `f51de68704318c4c053d748824c9d30a4f7373bf73a81e968963ce58087df014` |

These match the A2 constants. Registry and artifact files remain protected. No
active/rollback choice, threshold, class order, weight, detector, preprocessing, or
release status is changed by the proposal. Real execution of those artifacts remains
an unexecuted CP01 gate.

---

## 7. Runtime discovery and mandatory recovery plan

### 7.1 Independent current-host observations

The following candidate roots/interpreters were absent at inspection:

- `/home/user/.cache/agrisence-b32`
- `/home/user/agrisence-a3`
- `/home/user/.cache/agrisence-a2`
- `/home/user/central-integration-cp01-runtime`

Both DB environment variables were absent. The repository default database and its
`-wal`, `-shm`, and `-journal` sidecars were absent by presence-only checks. No owner
or default database was opened to establish this.

The tracked A1/A2/A3 freezes are byte-identical, 123 entries, SHA-256
`75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`.
The CP06-2 constraint file is SHA-256
`5315e2ed07ce6bd9cc59602a8e71a624db86890e0caf3091ac0323bc09fb198d`.
Required runtime identities remain CPython 3.12.12, SQLite 3.50.4 with the pinned
source ID, OpenSSL 3.0.20, zlib 1.3.1, private native linkage, no CUDA, and
`YOLO_AUTOINSTALL=False`.

The current Debian 12 x86_64 host has gcc/make/curl/tar and the named system FFI,
lzma, X11, and Xext libraries, but lacks Meson, Ninja, and pkg-config. No build was
attempted. System Python 3.11 is not an acceptable application/test substitute.

### 7.2 CP01 recovery gates

`cp01_proposed_commands.txt` requires, before any backend test, inference, or app
import:

1. a fresh owner-only central root and no unexpected runtime/temp destinations;
2. a Python-3.11 **build-tools-only** venv with the historical Meson/Ninja/pkgconfig
   pins;
3. unmodified A1 runtime recipes, all pinned archive/header checks, and no overwrite
   of an existing Python/venv;
4. CPython 3.12.12 and the exact native/runtime preflight;
5. `pip check`, exact 123-line byte-identical freeze, and the pinned
   `distutils-precedence.pth` SHA-256
   `2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224`;
6. recording the newly built interpreter's actual digest without pretending it is
   byte-identical to an unavailable historical binary;
7. stopping on any failed download, hash, native dependency, package, preflight, or
   `.pth` check. No baseline regeneration or fallback to Python 3.11 is permitted.

Runtime reconstruction is host-specific and is not deployment guidance. Archive
hashes authenticate expected bytes against the recorded recipe; they do not create
portable deployment approval.

---

## 8. Database safety plan

Every relevant CP01 test/script process uses the A3 wrapper with caller database
variables removed:

- only `AGRISENSE_DB_PATH` is valid; `AGRISENCE_DB_PATH` is rejected if present,
  including when empty;
- the wrapper, never the caller, allocates a unique `state.sqlite3` after Q3 checks;
- each assignment is a new owner-only direct child of the central private
  `db-assignments` root;
- no target or sidecar may preexist, including dangling symlinks;
- the actual child must attest assigned environment path = app `_db_path` = store
  path = PRAGMA main path, with exactly one matching `main` row;
- pytest/script safety requires `gate=PASS`, `tripwire=EMPTY`, `startup=PASS`, and
  `launch=SUPPRESSED_OK`; serving attestations use the separate seven-field schema
  and are not substituted for it;
- missing/malformed/incomplete/failed post-state fails the enclosing result;
- all JUnit, logs, post-state, caches, and runtime outputs stay outside the checkout;
- default repository DB and sidecars must remain absent before and after;
- protected artifacts, worktree identity, runtime binary/freeze, and unique process
  assignments are rechecked after execution;
- no cleanup/delete command for an unexpected owner/default DB or partial assignment
  is included. A failed precondition stops for review.

The A3 finite controls use only synthetic stand-ins and disposable private DBs.
Historical ENV-002 limitations remain: absent historical initial DB fingerprints do
not become proof about every preexisting external database.

---

## 9. Exact CP01 path proposal

`cp01_proposed_file_manifest.json` binds every selected path to its source commit,
blob, mode, byte count, SHA-256, foundation presence, and add/modify action.

### 9.1 Selected paths: 24 total

**A2: 12 paths**

- `agrisense/adapters.py`
- `tests_disease/parallel_s4/__init__.py`
- `tests_disease/parallel_s4/helpers.py`
- the nine functional `tests_disease/test_parallel_s4_*.py` modules listed in §3.2

**A3: 12 paths**, all under `scripts/f02_b3_2_runtime/parallel_a3/`:

- `a3_bootstrap.py`, `a3_controls.py`, `a3_controls_r1.py`, `a3_controls_r2.py`
- `a3_db_guard.py`, `a3_f04_probe.py`, `a3_launch.py`, `a3_probe.py`
- `a3_pth_baseline.json`, `a3_pytest_plugin.py`, `a3_run.py`, `a3_serve.py`

**Excluded:** all A2/A3 historical evidence, all A2 wrapper/DB/integrity/capture
helpers, `a3_infer.py`, and all 157 A4 frozen-lane paths. No A1 copy is needed because
A1 is already the complete foundation.

### 9.2 Materialization and ownership

The proposal uses `git restore --source=<immutable executable>` from the backend
directory for only the two literal arrays, verifies exact bytes and the exact staged
set with `cp01_verify_payload.py`, and creates one executable commit **only after
future CP01 authorization**. It does not merge or cherry-pick lane history, switch or
create branches, push, open a PR, or remap production integration.

---

## 10. Literal CP01 execution plan and expected reconciliation

The complete unexecuted commands are in **`cp01_proposed_commands.txt`**. They include
entry/remote gates, exact recovery, protected snapshots, control and test commands,
JUnit verification, unique-assignment checks, final integrity, and hashes.

| Gate | Real source of expected count | Proposed expectation |
|---|---|---:|
| A3 Q1–Q3/finite controls | A3 final control entry point | 121/121 PASS |
| Nine functional disease modules | A2 R3 JUnit, 171 minus 25 excluded DB controls | 146 passed / 0 skipped |
| Shared workflow modules | A1 historical JUnit and A2 shared selection | 74 passed |
| S1 six modules | A1 historical JUnit | 265 passed |
| S2 two modules | A1 historical JUnit | 140 passed |
| S3 49 proof suites | Strict manifest and A1 strict JUnit | 3,795 passed / 0 skipped |
| Canonical generator | Actual A1 generator `--check` | exit 0 and byte-identical matrix |
| **One final `tests tests_disease` run** | **7,658 A1 + 146 selected new cases** | **7,804 collected; 7,803 passed; 0 failed/errors; 1 known conditional skip** |

The sole allowed skip is
`tests_disease.test_integration_contracts::test_missing_ultralytics_never_silent_classifier_fallback`
with message `Ultralytics installed; test the full cucumber model separately`.
The 25 excluded A2 DB controls are not in the combined tree; A3's 121 controls are a
separate gate. The earlier arithmetic 7,829 would incorrectly include those excluded
25 cases and is not the proposal.

`cp01_verify_wrapped_run.py` validates actual wrapper and JUnit evidence. All counts
above are reconciliation targets, **not observed CP00 or integrated results**. Any
count difference, unexpected skip, failure, error, wrapper/post-state problem, or
protected change stops the plan.

---

## 11. Workflow independence and six journeys

The proposed focused workflow command runs:

- `tests/test_m3_b_multipart_rule5.py`
- `tests/test_unified_disease_phase4.py`
- `tests/test_m3_c_workflow.py`
- `tests/test_unified_workflow_v2.py`

These real tests cover both crops and both monitoring environments, generic
pre-planting/monitoring behavior, climate/disease independence, invalid image/model
selection, no-image behavior, and non-actuation. Full regression retains all other
workflow coverage.

| Journey | Disease → Rule5 applicability | Required evidence disposition |
|---|---|---|
| J1 open-field selected crop | Not applicable | retain generic workflow tests; do not invent disease assertions |
| J2 open-field recommendation | Not applicable | retain generic workflow tests |
| J3 open-field existing crop | Optional, advisory-only | disease/image/Rule5 seams plus both-environment workflow tests |
| J4 greenhouse selected crop | Not applicable | retain generic workflow tests |
| J5 greenhouse recommendation | Not applicable | retain generic workflow tests |
| J6 greenhouse existing crop | Optional, advisory-only | disease/image/Rule5 plus climate/R3/R4 independence and non-actuation tests |

Rule5 remains guidance only: no confirmed diagnosis, automatic treatment, physical
model eligibility, actuator authorization, pump command, or hardware execution is
created by these tests.

---

## 12. A4 and remaining lane coordination

### 12.1 A4 review

A4's frozen executable `884d0ad…` records an offline strict gate of **35 suites and
controls passed / 0 failed / 0 skipped**. Its route/interface fingerprints target the
R12 baseline. Flutter/embedded artifacts remain drafts, the GUI is fixture-only,
OpenAPI is static-only, and live backend interoperability is not established. Its
historical results were not rerun and are not integrated acceptance.

No A4 file enters CP01. A future contract-package refresh must explicitly reconcile
A1/A2 behavior and must not treat the old 25 protected fingerprints as current truth.

### 12.2 Boundaries

- **A5** owns the assigned A4 P12 offline correction. CP00/CP01 does not modify or
  absorb that work.
- **A6** owns storage/auth preparation; no storage engine, credentials, tenant/auth,
  hosting, or migration decision is made here.
- **A7** owns secure transport; no MQTT/HTTPS/gateway/production transport work is
  implemented.
- A3/A4 remain preparation, not alternate production or integrated acceptance.
- Downstream S5, B4/F02-C/F03/F04/F05/M3-G/M5 execution and owner hardware decisions
  remain outside this checkpoint.

---

## 13. Shared-change requests and decision items

### Existing A2 requests

- **SCR-A2-01:** remains `REJECTED_AS_BLANKET_CONVERSION`; loud component 503 behavior
  is retained.
- **SCR-A2-02:** remains deferred to central API compatibility review. Any future
  structured error schema must be additive/versioned and preserve existing
  `{"detail": ...}` clients. No such change is in CP01.

### Central decision request CI-01 — strict marker

A fresh central strict marker would require a separately reviewed authority-controlled
strict-audit/runtime composition. CP01 does not alter the existing audit, its runtime
or branch pins, its nested runner, proof identities, or completion semantics. Reviewers
must decide whether retained A1 strict evidence plus fresh unchanged proof-case
execution is sufficient for the next gate or whether CI-01 must block that gate.

No other shared production change is requested by CP00.

---

## 14. Historical evidence — not independently rerun

| Lane / executable | Historical result retained as evidence only |
|---|---|
| A1 `7eba346a…` | strict 3,795 passed; full 7,658 collected / 7,657 passed / one known conditional Ultralytics skip |
| A2 `71a9df1…` | S4 171 cases, of which 146 functional and 25 DB-wrapper controls; full 6,368 cases = 6,367 passed + one skip |
| A3 `697f140…` | final finite controls 121/121; finite server controls 49/49; earlier R1 full 6,197 cases = 6,196 passed + one skip; no new comprehensive final-closeout regression |
| A4 `884d0ad…` | offline strict 35/35 suites and controls; no supported app runtime or live interoperability |

None includes the proposed combined tree. No historical output has been relabeled as
a CP00 observation or CP01 result. Independent CP00 observations are the Git,
source, static hash, filesystem-presence, AST/import, and historical-JUnit analyses
described above.

---

## 15. Remaining blockers and review conditions

1. **RUNTIME_RECOVERY_REQUIRED:** all approved runtime directories are absent. CP01
   cannot execute until §7 recovery passes exactly. Missing build tools or any
   archive/package/native failure remains a hard stop.
2. **FRESH_CENTRAL_STRICT_MARKER_NOT_AVAILABLE_UNCHANGED:** the strict audit's A1
   branch/runtime/binary and nested-child ownership require CI-01 review. This blocks
   any new strict-completion claim, not the completion of read-only CP00 discovery.
3. **COMBINED_TREE_UNEXECUTED:** no combined test, app import, inference, server, or DB
   execution has occurred. Compatibility and all expected counts remain proposals.
4. **A4_REFRESH_AND_DOWNSTREAM_LANES_SEPARATE:** A4's old static fingerprints and A5,
   A6, A7 assignments are not resolved by this backend composition.
5. **ACCEPTANCE_AUTHORITY_SEPARATE:** independent/central acceptance, S4 integration,
   strict closure, merge, deployment, and physical authority remain unapproved.

These are disclosed execution/acceptance blockers, not grounds to hide or convert
CP00 into an implementation checkpoint.

---

## 16. Artifact map and key hashes

All artifacts are outside the checkout under the artifact root. `SHA256SUMS` covers
the complete artifact set except itself.

### Discovery and source evidence

- `entry_verification.txt`, `immutable_verification.txt`, `safe_fetch.txt`,
  `safe_unshallow_fetch.txt`
- `build_inventories.py`, `inventory_summary.json`, `inventories/`, `intersections/`
- `path_ownership_prefixes.txt`, `protected_path_intersections.json`
- `a1_production_source_changes.patch`, A1 runner/runtime/proof reference files
- `a2_adapters_*.patch`, `a2_source/`, `a2_reports/`, `a2_frozen_reports/`
- `a3_source/`, `a3_frozen_reports/`, `a3_local_dependency_scan.txt`
- `a4_frozen_filelist.txt`, `a4_frozen_reports/`
- `runtime_filesystem_discovery.txt`, `runtime_tracked_metadata.txt`,
  `recovery_host_prerequisites.txt`, `A1/A2/A3-pip-freeze.txt`
- `s3_proof_static_analysis.json`, `model_static_identity.txt`,
  `a1_historical_junit_module_counts.json`, `a2_historical_s4_junit_counts.json`

### CP01 proposal

- `cp01_proposed_commands.txt` — complete literal commands, unexecuted
- `cp01_proposed_file_manifest.json` — exact 24-file blob manifest
- `cp01_protected_identities.json` — 126 protected path expectations
- `cp01_verify_payload.py` — exact staged/committed ownership and bytes
- `cp01_integrity_snapshot.py` — protected hashes, Git identity, DB presence only
- `cp01_verify_wrapped_run.py` — wrapper/post-state/JUnit reconciliation

### Key SHA-256 values

| Artifact | SHA-256 |
|---|---|
| `cp01_proposed_commands.txt` | `7646dc6f9e9588382620a6b18bae0d33aeac2f36d72ff03165b795967c8d77e6` |
| `cp01_proposed_file_manifest.json` | `f3cc70142555d08ad1d628a7950533129d52f470e2ee234f51d0dcfe6f5c9475` |
| `cp01_protected_identities.json` | `5f0a49fdfb56f5e3575783b1b1bbbb814ea2c18471e2ec7d6a68bb46ea4c3e4e` |
| `cp01_verify_payload.py` | `77300bb01c56461155568429ab7bcc18bf5dbbb9d5e7a3c39296d11c0c5bf422` |
| `cp01_integrity_snapshot.py` | `e2900d7c5c1ffe9b54a3232822ec359573f166558916c72f78fbde7219e7b40d` |
| `cp01_verify_wrapped_run.py` | `ea02bed2ed18d6cc411f321f6195e1c06e6b1180d17aa4b5e41dc4bf35161231` |
| `inventory_summary.json` | `5bdcab8271d91bdafe4036579063aeb96308fc19af1dc9256b78733cf50b68c6` |
| `s3_proof_static_analysis.json` | `1aa484cb9b8be060f68ce0d023b0200d788bce72d16f6150a6c65840de93ac9b` |
| A2 adapter patch | `589896b91e8c96aebd1f928b5d8f9193ed56002257117366e676349936eef641` |
| A2 historical S4 JUnit count analysis | `5d6a9f50caae59af6ca1c04e1b985456418f3022304c3088dadf1e6aec408f57` |

The command file and helpers passed Bash/AST static syntax checks only. Their runtime
verification logic was not executed during CP00.

---

## 17. Final coordination status

The A1 foundation is retained; the exact A2 production/test allowlist and A3 control
closure are defined; all complete path intersections are empty; protected/model/S3
identities are statically accounted for; runtime recovery and fail-closed DB controls
are explicit; focused/final commands and real-test count reconciliation are prepared;
strict-audit and lane boundaries are disclosed; and every artifact is outside the
checkout.

```text
CENTRAL_CP00=READY_FOR_INDEPENDENT_REVIEW
CENTRAL_CP01=NOT_STARTED
MERGE=NOT_AUTHORIZED
DEPLOYMENT=NOT_AUTHORIZED
PHYSICAL_ACTUATION=NOT_AUTHORIZED
```
