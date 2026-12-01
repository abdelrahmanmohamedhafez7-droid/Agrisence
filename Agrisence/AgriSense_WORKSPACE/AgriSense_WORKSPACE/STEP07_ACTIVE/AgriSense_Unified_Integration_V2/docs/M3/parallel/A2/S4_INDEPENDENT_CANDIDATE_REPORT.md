# A2-CP02 — S4 Independent Candidate Report

**Workstream:** A2 · **Checkpoint:** CP02 — bounded independent S4 disease compatibility implementation
**Branch:** `arena/33eb9825-agrisence` · **Baseline / immutable source:** `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (`parallel/s4-disease-compatibility`)
**Status:** `READY_FOR_REVIEW` (all CP02 obligations completed; **CP02-R1 bounded corrective continuation completed — see §10**; stop point = completed independent candidate)
**A1 lane:** continues independently at `arena/39adb68d-agrisence` — never synced, never modified (observational remote head at R1 entry: `659fe7c7…`).

---

## 1. Executive summary

A2 executed the authorized CP02 checkpoint: a finite C1 contract ledger mapping every disease
compatibility obligation (standalone route, image pipeline, model selection, adapters, Rule 5,
lifecycle, integrated seam) with source fingerprints and test mappings; active reproduction of
findings S4-F01..F04 (hypotheses, not presumed defects); 91 new lane-local tests covering image
partitions, REAL tomato + cucumber inference, fusion branches (REAL vs CONTROLLED separated),
Rule 5 advisory partitions with authority flags, workflow error classification, and lifecycle/cache
guarantees; prospective DB isolation proofs; a full `tests tests_disease` regression
(**6287 passed, 1 pre-existing conditional skip, 0 failed, exit 0**); and before/after protected
verification (**26/26 scientific + 6/6 core files MATCH both times**).

**All 11 dispositions are `EXISTING_CONTRACT_ALREADY_PROTECTS`.** No production file was modified.
Two low-severity observations were filed as shared change requests; **CP02-R1 central decisions:**
`SCR_A2_01=REJECTED_AS_BLANKET_CONVERSION`, `SCR_A2_02=DEFERRED_TO_CENTRAL_API_COMPATIBILITY_REVIEW`
(both recorded in `shared-change-requests.md`; A2 applied none either way).

**CP02-R1 (bounded corrective continuation, this report §10):** corrected the R01 traceability
defects (canonical MOD-01..12 mapping with 11 fields each; misleading test names/docstrings
renamed), completed the R02/F03 finite-partition battery (25 tests) and R03/F04 ancillary
identity/warm-cache/activation/concurrency evidence (13 tests + renamed lifecycle tests), added
R05 protected-integrity + db-guard verification workers and the six-journey applicability
mapping, and executed exactly one committed-candidate final regression (§10.6).

## 2. Checkpoint entry facts (preflight, all PASS)

- Branch `arena/33eb9825-agrisence` == expected; HEAD == `d57dfd05…` == BASE; porcelain 0;
  baseline ancestor YES; `rev-list BASE...HEAD` = 0/0 before work.
- Source remote `parallel/s4-disease-compatibility` @ `d57dfd05` verified; exec remote
  `arena/33eb9825-agrisence` ABSENT at entry (successful `ls-remote`, 0 lines) → first push
  created it (verified: remote now at `d469dc0…` after checkpoint 1).
- A1 remote at `15b424ac…` (advanced past centrally observed `3348a440…`) — not synced.
- Runtime freeze `75d305cf…` MATCH; Python 3.12.12 / SQLite 3.50.4 / OpenSSL 3.0.20 / zlib 1.3.1.
- CP01 archives byte-preserved (re-verified sizes/shas); `docs/M3/parallel/A2/` did not exist.
- No retained plant images anywhere → all fixtures synthetic (disclosed everywhere).
- `google_drive` connected but OFF — not used (none needed).

## 3. Work packages delivered

| Package | Deliverable | Location |
|---|---|---|
| CP02-C1 | contract ledger (14 obligations, producer↔consumer matrix, standalone-vs-integrated table, F/MOD dispositions) | `disease-contract-ledger.md` |
| CP02-C1 | path ownership manifest (deny-by-default) | `path-ownership-manifest.txt` |
| CP02-C1 | shared change requests (17-field templates) | `shared-change-requests.md` |
| S4-F01..F04 | active reproductions + dispositions | ledger §4 + tests |
| C2 | image partitions (JPEG/PNG/octet carrier, empty/corrupt/truncated, MIME-vs-decoded matrix, 96 px, 15 MiB, 20 MP, EXIF, grayscale, alpha, RGB, palette) | `test_parallel_s4_image_validation.py` (18 tests) |
| C3 | tomato REAL inference + no-fallback + fault injection | `test_parallel_s4_tomato_model.py` (16) |
| C3 | cucumber hybrid REAL + fusion branches REAL/CONTROLLED + frozen identities | `test_parallel_s4_cucumber_hybrid.py` (16) |
| C4 | Rule 5 advisory partitions + authority flags + input contract | `test_parallel_s4_rule5_guidance.py` (15) |
| C4 seam | standalone vs integrated error classification (F02) | `test_parallel_s4_integration_seams.py` (6) |
| lifecycle | F04 cache identity + MOD-01/02 sub-obligations (R01-renamed, descriptive OBL IDs) | `test_parallel_s4_lifecycle_cache.py` (8) |
| DB isolation | prospective proof + two-direction posthoc workers | `parallel_s4/db_isolation_proof.py`, `posthoc_isolation_check.py` |
| evidence | capture worker + raw logs + JUnit | `evidence/` |
| **R1-R02** | F03 finite partitions (14 raw partitions + confidence discards + contract errors + integrated + sentinel) | `test_parallel_s4_f03_inconclusive_partitions.py` (25) |
| **R1-R03** | cucumber ancillary identity, warm cache, activation/routing/rollback with real frozen inference, threaded MOD-09 sub-obligation, MOD-07 surface sub-obligations | `test_parallel_s4_f04_ancillary_lifecycle.py` (13) |
| **R1-R05** | process DB guard plugin (pytest `-p`) + protected integrity verifier (26 scientific + 6 components + rollbacks + pinned identities + generator `--check`) | `parallel_s4/db_guard.py`, `parallel_s4/protected_integrity_check.py` |
| **R1-R01/R05** | canonical MOD-01..12 mapping (11 fields each) + six-journey applicability mapping (10 fields each) | `A2_R01_CANONICAL_MOD_MAPPING.md`, `A2_R05_SIX_JOURNEY_APPLICABILITY.md` |

Focused suite final: **91 passed** (`evidence/raw/s4-focused-run5.log`).
Full regression: **6287 passed / 1 skipped / 0 failed / exit 0** (`evidence/raw/full-regression.log`,
`evidence/junit-full-regression.xml`).

## 4. The 11 individual dispositions

Dispositions are drawn only from {CONFIRMED_FIXED, CONFIRMED_SHARED_CHANGE_REQUEST,
NOT_REPRODUCED_WITH_EVIDENCE, EXISTING_CONTRACT_ALREADY_PROTECTS, BLOCKED_WITH_EXACT_REPRODUCTION}.

| # | Item | Disposition | One-line evidence |
|---|---|---|---|
| 1 | **S4-F01** — 15 MiB envelope / MIME / decoded-format conflation | **EXISTING_CONTRACT_ALREADY_PROTECTS** | Full declared×decoded matrix (9 partitions: both gates independent and enforced; accepted-set mismatch succeeds with decoded truth reported); byte-cap and pixel-cap boundaries proven at exact constants via narrow constant seams; route read window `MAX_FILE_BYTES+1` proven to feed the same decoder cap. 18 tests. |
| 2 | **S4-F02** — internal defect disguised as degraded monitoring | **EXISTING_CONTRACT_ALREADY_PROTECTS** | Single seam through both entry points: only `ModelUnavailable`→`DiseaseComponentUnavailable` degrades (200 + `disease_monitoring.prediction=None` + explicit reason + `image_validation='not_established'`); `PredictionContractError` and `RuntimeError` re-raise as 503 and are absent from degraded JSON; invalid image → 422, bad MIME → 415/422, none degraded. 6 tests. Residual typing nuance → SCR-A2-01 (not a safety defect). |
| 3 | **S4-F03** — inconclusive/malformed outputs bypass validation | **EXISTING_CONTRACT_ALREADY_PROTECTS** | `model_version` + `status` validated before the inconclusive branch (wrong version/missing version/bad status = contract error, never KeyError); inconclusive normalizes `predicted_class=None, confidence=0.0, rule_label=None`; classified-only label/confidence checks correctly scoped; provenance set from registry, not raw; Rule5 receives `no_classification` (no fabricated guidance). Fault battery: 7+ classes. |
| 4 | **S4-F04** — cache key omits detector/class_names/implementation digest | **EXISTING_CONTRACT_ALREADY_PROTECTS** | Cache hit requires identical `(crop, version, weights_sha256)`; digest change = different key = fresh construction that re-verifies ALL artifacts and fails loudly (`Artifact SHA-256 mismatch`, `Registry changed during adapter load`); `predict` re-reads the registry per call; lifecycle refuses in-place overwrite and duplicate public versions (any artifact change must mint a new key/version → new cache key); MOD-01 rejected candidate leaves active + bytes unchanged. 8 tests. Residual: out-of-contract manual registry edits (protected by repo/manifest integrity, disclosed). |
| 5 | **MOD-01** — rejected candidate alters active selection | **EXISTING_CONTRACT_ALREADY_PROTECTS** | wrong-digest candidate `activate` → `ReleaseError("Checksum mismatch for weights")`, active stays `v1`, registry bytes byte-identical. |
| 6 | **MOD-02** — activation→routing→rollback + race safety | **EXISTING_CONTRACT_ALREADY_PROTECTS** | Sandbox full cycle: register never activates → activate v2 (technical smoke only, `scientific_accuracy_checked=False`) → `select_model`/`predict` route to v2 → activate v1 rollback → audit jsonl records both activations; concurrent-sha write aborts with `"Concurrent registry modification; no change made"` and file unchanged. |
| 7 | **MOD-03** — joint cucumber+tomato release atomicity | **EXISTING_CONTRACT_ALREADY_PROTECTS** (scope disclosed) | No joint-release API exists; each crop activates independently through the same `_atomic_registry_write`; per-crop atomicity verified (tomato full cycle, cucumber digest gate). No cross-crop transaction exists to violate. |
| 8 | **MOD-04** — rollback reuses stale adapters | **EXISTING_CONTRACT_ALREADY_PROTECTS** | Version+digest keyed cache; rollback selects v1 entry and constructs under the v1 digest key; v2 cache entries are unreachable after active flips (MOD-02 cycle + cache identity tests). |
| 9 | **MOD-05** — concurrent registry write corrupts state | **EXISTING_CONTRACT_ALREADY_PROTECTS** | `_atomic_registry_write` re-checks file sha between snapshot and commit → aborts pre-write, bytes unchanged (tested). |
| 10 | **MOD-06** — manifest/version inconsistency | **EXISTING_CONTRACT_ALREADY_PROTECTS** | `manifest()` repeated reads deep-equal; `active` matches registry; models keyed by crop (tested). |
| 11 | **MOD-07** — artifact removal/retirement path | **EXISTING_CONTRACT_ALREADY_PROTECTS** | No `remove/retire/delete/unregister` symbol exists in `model_lifecycle` (negative test) — frozen artifacts cannot be retired through the tool; absence of any removal path preserves them. |

No item is `CONFIRMED_FIXED` (no defect existed to fix), `CONFIRMED_SHARED_CHANGE_REQUEST`
(no reproduced safety defect requires a shared patch), `NOT_REPRODUCED_WITH_EVIDENCE` (every
hypothesis was actively exercised), or `BLOCKED_WITH_EXACT_REPRODUCTION` (nothing blocked).

## 5. Write-ownership compliance

- New files ONLY under `tests_disease/test_parallel_s4_*.py`, `tests_disease/parallel_s4/**`,
  `docs/M3/parallel/A2/**` (manifest: `path-ownership-manifest.txt`).
- **Production edits: NONE.** The eight-condition gate for `agrisense/images.py` /
  `agrisense/adapters.py` was never reached — no defect was reproduced that would justify a
  production change (all candidate defects resolved to EXISTING_CONTRACT_ALREADY_PROTECTS).
- `agrisense/api.py`, registries, lifecycle, workflow, existing tests: read-only, untouched
  (`git status` clean for all tracked files after the full regression).
- No new production helper; no shared schema/transport change; no registry active-selection
  change; no protected artifact touched; no retraining/threshold tuning.
- Existing tests never weakened/edited/replaced; the single skip is pre-existing and conditional.

## 6. CP03 regression + protected verification

See `regression-summary.md` for literal commands. Headlines:

- Full command `"$P" -m pytest -q tests tests_disease -ra --tb=short` (+ `--junitxml`),
  fresh exclusive DB per process (`env -u AGRISENCE_DB_PATH`, `AGRISENSE_DB_PATH=<new>`),
  `YOLO_AUTOINSTALL=False`: **6287 passed, 1 skipped, 0 failed, exit 0**.
- Protected BEFORE and AFTER: 26/26 scientific artifacts OK; V3/V4/core-registry/Rule2/
  owner-inventory/Rule5-frozen all MATCH CP01-recorded shas.
- DB proofs: A/B PASS (app path == store path == PRAGMA main == assigned disposable path,
  sidecars confined, wrong var unset, sitecustomize absent) + two-direction posthoc PASS +
  repo default DB absent before and after.
- Failed attempts preserved: focused runs 1–4 and DB-proof run1 logs are committed verbatim.

## 7. Real vs controlled evidence (C3)

See `real-inference-evidence.md`. Highlights:

- Synthetic fixture byte-identical to CP01 (`a419254d…`, 20693 B) — disclosed.
- REAL tomato: direct 0.396636 / route 0.396649 (identical pair to CP01), `Tomato___Leaf_Mold`.
- REAL cucumber: 0.2139 probability (21.39 percent at pipeline), `Powdery_Mildew`;
  REAL detector executed (`roi_label: none`), fusion = default full-image branch observed.
- CONTROLLED: ROI override, classifier disagreement, detector-label block, no-ROI, and all
  candidate filters — real fusion/filter code under test, model outputs seamed and labeled.
- Frozen constants observed live: conf 0.25 / iou 0.7 / imgsz 640 / margin 0.25 / min_side 4 /
  T 0.53787; policy status `frozen_for_reserved_test`; OOD gates off with
  `ood_gate_validation_failed: true` disclosed.
- **No accuracy claim anywhere.**

## 8. Known limitations (disclosed, not hidden)

1. ENV-002 historical limitation stands (`A2_ENV_002=DOCUMENTED_HISTORICAL_LIMITATION`,
   `INITIAL_DATABASE_FINGERPRINT=UNAVAILABLE`, `PREEXISTING_DATABASE_IMPACT=NOT_FULLY_PROVABLE`) —
   not reopened.
2. Synthetic fixture only; no real plant images exist in scope — no field/accuracy conclusions.
3. Fusion ROI-override branch has no real anthracnose fixture → CONTROLLED seam evidence, labeled.
4. Detector/class_names/implementation digests are not in the adapter cache *key*; protection
   relies on construction-time re-verification + immutable versioned lifecycle (tested). Residual
   risk limited to out-of-contract manual registry edits (covered by repo/manifest integrity).
5. ~~MOD-03 per-crop atomicity~~ — **withdrawn by R01**: canonical MOD-03 is the R1–R5
   reviewed-candidate requirement; disease-side slice recorded as `PARTIAL_APPLICABLE_PROOF`
   in `A2_R01_CANONICAL_MOD_MAPPING.md`.
6. SCR-A2-01 **rejected as blanket conversion**; SCR-A2-02 **deferred to central API
   compatibility review** (additive/versioned error proposal required) — A2 applied neither;
   `agrisense/api.py` read-only for A2.
7. CP01 historical record gaps remain as accepted (archives byte-exact, never rebuilt).
8. Full regression skip = pre-existing conditional (ultralytics present → absent-dep test skips;
   the absent-dep contract is covered by the new typed-unavailability test).

## 9. Stop statement

A2 stops here at a **completed independent candidate** (`READY_FOR_REVIEW`). No merge, no PR,
no release, no system-wide MOD acceptance claim, no claim of S3/S4-integrated acceptance.
Next steps belong to central review of the coordination packet.

---

## 10. CP02-R1 — bounded corrective continuation record

**Central decisions applied:** `A2_CP01_FULL_GATE=ACCEPTED_WITH_DOCUMENTED_LIMITATIONS` ·
`A2_CP02=IMPLEMENTED_PENDING_TARGETED_CORRECTIONS` · `A2_CP02_R1=AUTHORIZED_BOUNDED_CORRECTIVE_SCOPE` ·
five confirmed findings `R01–R05` · `S4_INTEGRATED=NOT_ACCEPTED` · `MERGE/RELEASE=NOT_AUTHORIZED`.
No CP01/runtime/historical retrieval restart; no unrelated acceptance requirements.

### 10.1 Entry identity (all PASS)

Branch `arena/33eb9825-agrisence`; HEAD `c2504458d6d40a9242347431a9a74f082eafb5c0` (tree
`91cbac14ec159963f1e622b8cd73e0303890474f`) == expected; porcelain clean; baseline
`d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` ancestor YES; `LEFT_RIGHT=0 2`; diff 33 A / 0 M / 0 D;
`ls-remote` work branch == `c250445`, source branch == `d57dfd05`; A1 remote observed at
`659fe7c7e98146758728a5dc8d3287196780da74` (observational only).

### 10.2 R01 — traceability corrections

- Canonical MOD-01..12 definitions taken verbatim from frozen V4 §4.2.5 (lines 180–191);
  **11-field records** for all twelve MODs in `A2_R01_CANONICAL_MOD_MAPPING.md`.
- Misleading CP02 MOD claims withdrawn in `disease-contract-ledger.md` (correction trail retained):
  MOD-03 ≠ joint tomato/cucumber atomicity; MOD-04 ≠ adapter-cache rollback; MOD-05 ≠ concurrent
  registry writing; MOD-06 ≠ manifest consistency (that is a MOD-12 sub-property); MOD-07 ≠ mere
  absence of removal functions; concurrent activation evidence → MOD-09 sub-obligations; stable
  client-envelope/integration snapshots → MOD-12; Rule5 advisory alone ≠ MOD-03/MOD-11.
- Misleading A2 test names/docstrings corrected in `test_parallel_s4_lifecycle_cache.py`
  (behavior-preserving renames to `test_obligation_*`/`test_f04_*` + corrected module docstring);
  valid cache/registration/concurrency/manifest tests kept with descriptive obligation IDs.
- Dispositions use only the closed set; no system-wide MOD acceptance anywhere.
- **R2 residual (central `A2_R01=RESIDUAL_MOD03_DOCUMENTATION_CORRECTION`):** MOD-03 evidence
  basis corrected — disease MODEL registration/activation/rollback is NOT MOD-03 proof; the
  applicable sub-obligations come only from the pre-A2 accepted rule-lifecycle suite
  (`test_component_lifecycle_v1_5.py`: swap/checksum/selection/rollback/abstention); reviewed
  R1–R5 version governance is marked centrally owned/unverified within A2. Model lifecycle
  evidence retained under MOD-01/MOD-02/MOD-09/MOD-12. All twelve canonical definitions
  preserved (mapping doc MOD-03 record + ledger table updated).

### 10.3 R02/F03 — malformed inconclusive partitions (25 tests, no production edit)

> **R2 SUPERSESSION NOTE (central, now COMPLETED):** `S4_F03=AUTHORIZED_BOUNDED_CONTRACT_CORRECTION`
> — the binding central contract permits only missing/None/registered-class-string/applicable
> frozen-sentinel raw labels and requires `PredictionContractError` → HTTP 503 for malformed
> exposed raw labels. The R1 disposition and HTTP-200/500 results below are PRESERVED as
> historical exact-reproduction evidence of the pre-correction behavior. The bounded
> `agrisense/adapters.py` correction (8-condition justification:
> `A2_R2_F03_EIGHT_CONDITIONS.md`) and the updated 29-test partitions were completed and
> published in executable commit `bd633a7af140ff595eaad9b0fd1529d7971b62a7`; see §11.

Contract derived from frozen outputs/registry/HTTP/Rule5; finite partitions executed through the
real `adapters.predict` consumer with `TestClient(raise_server_exceptions=False)`:
- 10 serializable raw-label partitions (missing/None/valid/`Not Supported` sentinel/empty/
  unsupported/int/bool/list/mapping) → HTTP 200, exact normalized fields
  (`predicted_class=null, rule_label=null, confidence=0.0`), `raw_predicted_class` echoed as
  provenance; integrated consumer stays advisory with honest inconclusive payload.
- Raw confidence (NaN/string/out-of-range/None/bool) intentionally discarded → 0.0; no
  `raw_confidence` field exists in the accepted contract.
- Non-finite label / non-serializable label → actual HTTP 500 (loud; never fabricated success).
- Wrong/missing `model_version` → 503 contract error; invalid `status` → 503; non-dict → 503.
- Rule5 on every partition: `no_classification`, `automatic_treatment=False`,
  `diagnosis_confirmed=False`, no actions.
- **Disposition: `EXISTING_CONTRACT_ALREADY_PROTECTS`** — evidence-backed; no defect; no
  production edit; no broad exception swallowing.

### 10.4 R03/F04 — ancillary identity / warm cache / lifecycle (13 new + 8 renamed tests)

- Cucumber detector identity via sandbox copies: valid identity re-verified; wrong detector
  digest refused at registration; artifact mismatch refused at `ensure_artifact`; originals
  untouched; duplicate key/public-version refused; supported new-version registration succeeds
  but incompatible smoke activation is rejected preserving active + audit.
- Warm-cache: cold construct → same-identity hit → compatible new version rebuild →
  changed-identity routing → rejected mismatch without stale reuse; external-mutation probes
  labeled isolated-copy probes (no continuous warm-cache tamper-detection claim).
- Activation proof: frozen route + envelope → PLUGIN-labeled candidate activation + actual
  candidate routing → rejected activation preserving selection → supported rollback → REAL
  frozen model inference after rollback + post-rollback client response; no unrelated fallback;
  Rule5 advisory throughout.
- Bounded concurrency: 4 genuine reader threads × 12 activation flips — zero key/version
  violations; deterministic SHA pre-write rejection recorded separately; **no MOD-09 acceptance
  claim; no shared locking added.**
- **Accepted limitations (central `S4_F04=EXISTING_LIFECYCLE_PROTECTION_ACCEPTED_WITH_EXPLICIT_LIMITATIONS`;
  not reopened):** thread tests observe `select_model` only — complete in-flight inference
  consistency NOT established; observation of both versions not guaranteed by current final
  assertions; thread exception capture limited; restart safety outside the bounded proof;
  continuous warm-cache tamper detection NOT established (construction-time verification only).
- **Disposition: `EXISTING_CONTRACT_ALREADY_PROTECTS`** (R1) → R2 central:
  `ACCEPTED_BOUNDED_LIFECYCLE_AND_ROUTING_SCOPE` with the limitations above.

### 10.5 R05 — protected + integration evidence

- **Protected BEFORE final execution:** PASS — 26/26 scientific artifacts, six registered
  component digests (from `component_registry.json`) MATCH, active + rollback selections,
  disease/model/core registries, Rule5+guidance, Rule2 `594dbeba…`, owner inventory `8c6f3c2c…`,
  V3 `46d4a1d4…`, V4 `61d2ec02…`, core registry `f3e2ebe7…`, shared matrix
  `2c9a9bd2…` + generator `--check` MATCH (read-only, never overwritten). Log:
  `evidence/raw/r1-integrity-before.log`.
- **Six-journey applicability mapping** (10 fields each, J1–J6) in
  `A2_R05_SIX_JOURNEY_APPLICABILITY.md`: disease/R5 applies to J3 + J6 only (optional);
  existing tests + final regression used; no new journey testing; no invented journeys; no S3
  claims; R12 strict S3 markers preserved.
- **DB evidence:** `db_guard.py` (`-p tests_disease.parallel_s4.db_guard`) verified at configure
  of the final run: wrong var unset, correct var fresh exclusive DB, `api.app._db_path` /
  store path / `PRAGMA database_list` all match, sitecustomize absent, default DB absent
  (`DB_GUARD_JSON ... "status": "PASS"` inside `r1-full-regression.log`).
- **Protected AFTER final execution:** PASS — identical scope. Log:
  `evidence/raw/r1-integrity-after.log`.
- Workspace preservation + exact observability boundary: assertions limited to A2-observable
  artifacts; no unsupported cross-workspace claims.

### 10.6 R04 — committed-candidate final verification

- **Executable commit first:** `9988760d73d25725d8ef7f33c40db7a325776896`
  (`TESTED_EXECUTABLE`), tree `50af9fa071c258ec3c58868a974730c38f5a4d2c` (`TESTED_TREE`);
  allowlist PASS; docs uncommitted at execution time.
- **Focused candidate verification (after executable commit):**
  - all `tests_disease` (91 original s4 + 38 R1 + pre-A2 accepted): **214 passed, 1 skipped,
    exit 0**, DB guard PASS → `evidence/raw/r1-focused-disease.log`
  - s4 guarded subset: **129 passed** → `evidence/raw/r1-s4-guarded-129.log`
  - shared/journey regressions (`test_m3_b_multipart_rule5`, `test_unified_disease_phase4`,
    `test_m3_c_workflow`, `test_unified_workflow_v2`): **74 passed** →
    `evidence/raw/r1-focused-shared.log`
  - REAL tomato + cucumber CPU inference capture re-run, exit 0, synthetic fixture sha
    `a419254d…` → `evidence/raw/r1-real-inference-capture.log` (REAL/CONTROLLED labels kept;
    synthetic limitation; no accuracy claim).
- **ONE final full regression** (single execution against the exact committed candidate):
  `env -u AGRISENCE_DB_PATH AGRISENSE_DB_PATH=<fresh> /tmp/agrisence-a2/run_a2.sh -m pytest -q
  tests tests_disease -ra --tb=short -p tests_disease.parallel_s4.db_guard
  --junitxml=<evidence>/junit-full-regression-r1.xml`
  (inner command is literally `"$P" -m pytest -q tests tests_disease -ra --tb=short …`,
  `P=/home/user/.cache/agrisence-a2/runtime/venv/bin/python`, launcher sha `2a3517dc…`).
  **Result: 6325 passed, 1 skipped (pre-existing conditional), 0 failed, 0 errors, exit 0,
  wall 211 s (pytest 204.84 s), 1 warning (pre-existing StarletteDeprecation).**
  JUnit agrees: 6326 tests = 6325 + 1 skipped, 0 failures, 0 errors.
  Raw log: `evidence/raw/r1-full-regression.log` (literal invocation, guard JSON, exit, wall).
  The 1 skip = `test_missing_ultralytics_never_silent_classifier_fallback` pre-existing
  conditional — preserved, not modified; no weakened tests, no xfails added.
- **Post-execution checks:** default DB + sidecars absent; launcher/freeze shas unchanged;
  protected-after PASS; JUnit/log agreement verified.

### 10.7 R1 dispositions summary

| ID | Disposition |
|---|---|
| A2_R01 | `CORRECTED_IN_DOCUMENTATION_AND_TEST_NAMING` (canonical MOD records + renames; no production edit) |
| A2_R02 | `EXISTING_CONTRACT_ALREADY_PROTECTS` (F03 partitions; no defect; no production edit) |
| A2_R03 | `EXISTING_CONTRACT_ALREADY_PROTECTS` (F04 identity/cache/lifecycle; no production edit) |
| A2_R04 | `COMPLETED_SINGLE_COMMITTED_FINAL_REGRESSION` (6325/1/0, exit 0, JUnit agrees) |
| A2_R05 | `VERIFIED_BEFORE_AND_AFTER` (protected + DB + journeys mapping) |
| S4_F01 | `EXISTING_INDEPENDENT_ALLOWLIST_SEMANTICS_ACCEPTED_BOUNDED_SCOPE` |
| S4_F02 | `EXISTING_PROTECTION_ACCEPTED_WITHIN_TESTED_SCOPE` |
| S4_F03 | `EXISTING_CONTRACT_ALREADY_PROTECTS` |
| S4_F04 | `EXISTING_CONTRACT_ALREADY_PROTECTS` |
| SCR-A2-01 | `REJECTED_AS_BLANKET_CONVERSION` |
| SCR-A2-02 | `DEFERRED_TO_CENTRAL_API_COMPATIBILITY_REVIEW` |
| 11 candidate dispositions | all `EXISTING_CONTRACT_ALREADY_PROTECTS` (CP02 §4, unchanged) |

## §11 — CP02-R2 completion (runtime recovery + gates + corrections + final regression)

**Environment recovery (`A2_R2_RUNTIME_RECOVERY.md`, full text record):** second sandbox
git-history reset detected and recovered by byte-verified fast-forward to published
`cd269188` (49 files, 0 diffs); embedded original materials decoded and verified
(`run_a2.sh` 1324 B `2a3517dc…`, freeze 2292 B `75d305cf…` == recorded baseline); runtime
rebuilt ONLY from the immutable R12 scripts with `AGRISENCE_RUNTIME_ROOT=
/home/user/.cache/agrisence-a2/runtime` and A2-owned build tools (pinned meson/ninja/
pkgconf; the `agrisence-f02` default was never used):
`LOCAL_RUNTIME_PREFLIGHT=PASS; BUILD_EXIT=0`. Identities: CPython 3.12.12, SQLite 3.50.4
(source id `2025-07-30 19:33:53 4d8adfb3…`), OpenSSL 3.0.20, zlib 1.3.1, freeze
`75d305cf…` byte-clean, pip check clean, native libs linked to A2 deps, AUTOINSTALL off.
Launcher staged at `/tmp/agrisence-a2/run_a2.sh` (original bytes, smoke-tested);
torch-first plugin restored from the documented recipe (docstring + `import torch` +
`import torchvision`, no hooks). No historical DB touched; no system-wide installs; no
shared script/requirements edits; no `sitecustomize`.

**R2-B database-safety gate — PASS.** `tests_disease/parallel_s4/db_guard.py` rewritten
fail-closed: every prerequisite (correct `AGRISENSE_DB_PATH` present+nonempty; forbidden
`AGRISENCE_DB_PATH` absent including empty-set; canonical absolute lane-owned parent by
path components; repo/runtime/HOME/historical-location denial; traversal/symlink/
prefix-lookalike rejection; existing target+sidecar rejection; default-DB absence;
diagnostic-control absence; premature-import tripwire) is validated BEFORE any `api.app`
import, then the in-process `api.app._db_path` / `GreenhouseStore.db_path` /
`PRAGMA database_list` main triple must identify the same fresh exclusive path. Causal
controls `tests_disease/test_parallel_s4_db_guard_controls.py` + lane probe driver:
**15 negative controls (each with a case-specific REASON code + 5-line proof, never a
PASS verdict) + 1 positive control → 16 passed** (`evidence/raw/r2b-db-guard-controls.log`).
No default DB was created at any point.

**R2-C F03 correction — COMPLETED (8 conditions, `A2_R2_F03_EIGHT_CONDITIONS.md`).**
`agrisense/adapters.py` inconclusive branch now type-checks the exposed raw label before
membership and raises `PredictionContractError` for anything outside
{missing, None, registered-class string, cucumber-only `Not Supported` sentinel derived
from `adapter_type` + registered implementation}; route 503 standalone AND integrated;
no coercion/silent-None; classified path and envelope
(`predicted_class=None, rule_label=None, confidence=0.0, status=inconclusive`) untouched;
raw confidence still discarded. Updated partitions: **29 passed**
(`evidence/raw/r2c-f03-focused.log`).

**R2-D integrated Rule5 assertions — PASS.** `test_parallel_s4_rule5_guidance.py` now
asserts UNCONDITIONALLY on `body["disease_monitoring"]["rule_5"]["details"]` with all six
authority flags at their actual locations (4 at details level, `physical_model_eligible` +
`actuator_authorized` under `details.input_compatibility`), plus three
assertion-sensitivity controls (missing `rule_5` → KeyError; wrong authority flag →
AssertionError; wrong compat flag → AssertionError): **24 passed**
(`evidence/raw/r2d-rule5-focused.log`).

**Focused runs (post-commit code, pre-final-regression):** S4 lane 154 passed
(`r2-focused-s4.log`), full `tests_disease` 239 passed + 1 skipped
(`r2-focused-disease.log`), shared/journey 74 passed (`r2-focused-shared.log`); default DB
absent after every run.

**Single final full regression (R2, after executable commit `bd633a7…`):**
`env -u AGRISENCE_DB_PATH AGRISENSE_DB_PATH=/tmp/agrisence-a2-cp02/r2final.gL2MDEIw/state.sqlite3 HOME=/home/user/.agrisence-a2 YOLO_AUTOINSTALL=False /tmp/agrisence-a2/run_a2.sh -m pytest -q -p tests_disease.parallel_s4.db_guard tests tests_disease -ra --tb=short --junitxml=docs/M3/parallel/A2/evidence/junit-full-regression-r2.xml`
→ **6350 passed, 1 skipped, 0 failed, exit 0, 182.60 s**, 1 pre-existing Starlette
deprecation warning (`evidence/raw/r2-full-regression.log`); the 1 skip = pre-existing
conditional `test_integration_contracts.py:181` (Ultralytics installed). JUnit
`evidence/junit-full-regression-r2.xml`: tests=6351, failures=0, errors=0, skipped=1 —
agrees with the log. DB guard PASS in-process; default DB absent. Protected BEFORE
(`r2-protected-before.log`) and AFTER (`r2-protected-after.log`): 26/26 scientific pins,
six component digests + rollbacks, V3 `46d4a1d4…`, V4 `61d2ec02…`, core `f3e2ebe7…`,
Rule2 `594dbeba…`, owner `8c6f3c2c…`, matrix `2c9a9bd2…` + generator `--check` — all
MATCH, `failures: []`. DB isolation proof PASS (`r2-db-proof.log`); real-inference capture
exit 0 with the same frozen values as historical evidence (tomato 0.396649
`Tomato___Leaf_Mold`, cucumber 0.2139 `Powdery_Mildew`, all authority flags false;
`r2-real-inference-capture.log`).

**Historical attribution:** R1 `6325 passed/1 skipped` + JUnit 6326 remain historical-only
and are never attributed to R2; ENV-002 permanent; CP01 archives remain outside Arena.
`S4_INTEGRATED=NOT_ACCEPTED`; `MERGE/RELEASE/PHYSICAL_ACTUATION` not started/not
authorized. R2 dispositions: S4_F03 = `AUTHORIZED_BOUNDED_CONTRACT_CORRECTION` (completed
here, 8 conditions documented); all other R1/R2 dispositions unchanged.

**Stop:** A2 stops after this evidence-only publication.
`READY_FOR_REVIEW`; independent review next. `google_drive` connected but OFF — not used
(none needed).

---

## §11.9 CP02-R3 final residual checkpoint (this report supersedes nothing; R1/R2 sections remain historical)

**Status:** `A2_CP02_R3=COMPLETED_WITH_FINAL_REGRESSION_AND_EVIDENCE`.
Executables `71a9df1fabd70e75d938c0ddedcd270b30f7605c` (tree `6cd4969f…`),
published before execution and verified equal to remote.

**Authorized residuals closed:**
- **R3-A** — symlink-aware (lstat) rejection of dangling/existing target and
  sidecar symlinks; canonical component containment before any app import;
  independent per-process directory assignment (`AGRISENCE_LANE_PROCESS_DIR`)
  with exact-binding enforcement (wrong/other-valid dirs rejected; `exists()`
  never used as proof of absence; unsafe symlinks never resolved-then-accepted
  nor modified); bounded threat model documented.
- **R3-B** — earliest-safe-boundary trusted wrapper
  `tests_disease/parallel_s4/run_lane.py`: interpreter (3.12.12) + launcher
  (`2a3517dc…`) verification, safe-env enforcement (preset unsafe values
  rejected), private dir allocation + binding, stdlib-only pre-import gate with
  independent import tripwire, controlled startup (torch-first plugin preserved),
  in-process revalidation, app/store/PRAGMA attestation, status + post-state
  capture (`WRAPPER_FINAL_JSON`), collect-only accounted for, original launcher
  bytes preserved separately as historical reference (§11 `3e7c9f1`),
  in-process guard retained.
- **R3-C** — 25/25 causal controls (23 negatives incl. all newly required
  symlink/assignment/default/startup/wrapper-boundary cases + 2 positives),
  five-line proofs with independent tripwires, no count inflation, no
  mutation-capable execution before controls passed.
- **R3-D** — attestation contradiction corrected (`FORBIDDEN_VAR_VALUE` is the
  forbidden variable's own value or null; correct value recorded only under
  `CORRECT_VAR_VALUE`; runtime root separate); positive/negative/detection
  sequences distinguished; narrow consistency assertions in controls; R2 raw
  log preserved unchanged.
- **R3-E** — sole production change: explicit frozen-model sentinel identity
  binding replacing source-text occurrence; inconclusive contract and
  classified path preserved; malformed → 503; 8 finite identity controls PASS;
  eight-condition doc reconciled to the canonical §9 list with R3 evidence.
- **R3-F** — legacy integrated Rule5 test now asserts the mandatory safety
  properties unconditionally via the shared mandatory helper.
- **R3-G** — functioning runtime reused (NO rebuild); originals durably
  preserved at `runtime-recovery/original/` before mutation-capable execution
  (`3e7c9f1`); secrets scan clean; no binaries/venvs/caches/DBs committed;
  no transcript manufacturing; no headers inserted into historical logs.

**Final full regression (THE one):** **6367 passed, 1 skipped, 0 failed,
exit 0, wall 179 s**; JUnit 6368/0/0/1 agrees; protected before+after PASS;
DB proof PASS; real capture exit 0 (frozen anchors, no accuracy claim).
R1 (6325P/1S/1W) and R2 (6350P/1S/1W) remain historical-only.

**Unchanged dispositions:** `S4_INTEGRATED=NOT_ACCEPTED`, `S5=NOT_STARTED`,
`MERGE/RELEASE/PHYSICAL_ACTUATION=NOT_AUTHORIZED`, ENV-002 unchanged,
SCR-A2-01/02 unchanged, no scientific/registry/shared-path reopening.
