# A2-CP02 — S4 Independent Candidate Report

**Workstream:** A2 · **Checkpoint:** CP02 — bounded independent S4 disease compatibility implementation
**Branch:** `arena/33eb9825-agrisence` · **Baseline / immutable source:** `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (`parallel/s4-disease-compatibility`)
**Status:** `READY_FOR_REVIEW` (all CP02 obligations completed; stop point = completed independent candidate)
**A1 lane:** continues independently at `arena/39adb68d-agrisence` — never synced, never modified.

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
Two low-severity observations are filed as *proposed* shared change requests (central decision
required; A2 applied none).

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
| lifecycle | F04 cache identity + MOD-01..07 | `test_parallel_s4_lifecycle_cache.py` (8) |
| DB isolation | prospective proof + two-direction posthoc workers | `parallel_s4/db_isolation_proof.py`, `posthoc_isolation_check.py` |
| evidence | capture worker + raw logs + JUnit | `evidence/` |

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
5. MOD-03 per-crop atomicity only (no joint-release API exists).
6. SCR-A2-01/SCR-A2-02 proposed, not applied (central decision required; `agrisense/api.py`
   read-only for A2).
7. CP01 historical record gaps remain as accepted (archives byte-exact, never rebuilt).
8. Full regression skip = pre-existing conditional (ultralytics present → absent-dep test skips;
   the absent-dep contract is covered by the new typed-unavailability test).

## 9. Stop statement

A2 stops here at a **completed independent candidate** (`READY_FOR_REVIEW`). No merge, no PR,
no release, no system-wide MOD acceptance claim, no claim of S3/S4-integrated acceptance.
Next steps belong to central review of the coordination packet.
