# GC-G06-S02-R1 CP05 — final consolidated qualification record

**Directive:** GC-G06-S02-R1 (CP00–CP05), executed in one qualified allocation before its runtime was lost.
**Document class:** qualification record. It accepts nothing; every flag stays false.

| Flag | Value |
| --- | --- |
| `GATE_SW_ACCEPTED` | **FALSE** |
| `GATE_FULL_ACCEPTED` | **FALSE** |
| `TERM1_ACCEPTED` | **FALSE** |
| `PHYSICAL_ENABLEMENT` | **FALSE** |
| `G03_CANONICAL_A06` | **EVIDENCED IN THIS ALLOCATION** (rebound, 10/10) — acceptance is Central's |
| `G04/G05/G06_ACCEPTED` | **FALSE** |

---

## 1. CP00 — reference synchronization

```
arena/92fe256e-agrisence  19e03f20 → c9ccaef6   (fast-forward, no force, no deletion, no merge)
readback: git ls-remote → c9ccaef6…  |  authenticated gh api ref → c9ccaef6…
```

## 2. CP01 — authorized A06 rebinding

Full record: `S02_CP01_A06_REBINDING.md`. Summary:

- the recovered runtime **survived** and its identity was re-measured live (binary `5de12a02…`, canonical
  123-line freeze `75d305cf…`, broker/plugin digests) before any edit;
- the official exporter produced the full export (`EXPORTED`, 800 payload files, manifest
  `8d8f007d…`, verification `76df309b…`, run id `r7-export-20261219T160110Z-9b46ab10`), installed at
  `evidence/g06/s02-cp01/p1-runtime-export/`; the historical S17 export is untouched;
- the prefix discrepancy Central flagged was a mis-citation in the S02 report: the authorized binding pins
  `/home/user/p1s17-runtime`, and the `/home/user/agrisence-a3/runtime` literal is a dead constant in the
  F03 entry module;
- identity data only was amended (`tests/f04_a06_binding.py`, blob `ab70c472…` → `fedef4af…`); every verifier
  function, assertion and refusal control is unchanged;
- the two canonical selectors: **10 passed, 0 failed, 0 errors, 0 skipped** (60.39 s) —
  `junit/junit-s02-cp01-a06-rebind.xml`.

## 3. CP02 — the environment-premise controls, corrected

| Control | Before | Now |
| --- | --- | --- |
| `tests/g05/test_cp01_model_lifecycle.py::test_the_shipped_runtime_is_blocked_not_faked` | assumed "blocked"; crashed on `detail=None` when the runtime works | derives from the probe: blocked **or** genuinely executed, never faked |
| `tests/g06/test_g06_cp02_r1_correspondence.py` (2 controls) | borrowed degradation from an absent model | degradation **produced deliberately** (`G03Unavailable` predictor) |
| `tests/g06/test_g06_cp04_autonomy.py::test_camera_degradation_…` | same | same |
| `tests/g05/test_cp06_report.py` (2 controls) | asserted `environment-blocked ≥ 1` | every requirement carries one explicit disposition; the register still carries `DEP-09` |

Added, per the directive's "matching positive real-runtime controls":

- `test_the_unavailable_runtime_control_deliberately_exercises_an_unavailable_runtime` — hides
  `torch`/`ultralytics`/`torchvision` (`sys.modules[...] = None`) and requires the refusal, on a host that has them;
- `test_the_same_boundary_publishes_a_real_result_when_the_qualified_runtime_is_present` — with the approved
  runtime available and `require_actual=True`, G03 must publish `RESULT_AVAILABLE` (it does).

Result: `tests/g05/test_cp01_model_lifecycle.py` + the two g06 modules → **38 passed**.

One supporting defect found and fixed: `tests/g01_operational_support.provision_owner()` left
`AGRISENCE_G01_BOOTSTRAP_TOKEN` in the process environment, which is exactly what the G01 harness control
refuses; it now restores the previous value.

## 4. CP03 — trusted internal adapter, provisioned and qualified

An allocation-local credential is generated per process (`secrets.token_urlsafe(32)`), installed through
`monkeypatch` and never printed, published or committed; no production credential is requested or reused.

`tests/g06/test_g06_s02_r1_adapter_credential.py` → **5 passed**:

| Control | Result |
| --- | --- |
| anonymous caller, credential configured but not presented | 403, no reading admitted |
| **human session only** | 403 — a session is not an internal adapter |
| wrong token | 403 |
| unconfigured deployment | 403 (fail closed) |
| the provisioned credential | six readings admitted, the six-reading cycle `completed`, credential never echoed |

Previously blocked model/climate suites: `tests/test_m3_b_real_models.py` +
`tests/test_m3_b_rule3_end_to_end.py` → **32 passed, 0 failed** (was 15 failed on `403`).

## 5. CP04 — input safety at the boundary, and the unscoped workflow

`agrisense/images.require_usable_content` (luminance spread < 1.0 grey level, or ≤ 4 distinct colours) refuses
contentless frames at **both** boundaries — `read_upload` (public `/api/v1/disease/predict`) and
`ApprovedModelRuntime.predict` (G03) — and the G03 lifecycle now publishes a refusal as
`TERMINAL_FAILURE`/`UNUSABLE_INPUT` instead of retrying it as a degraded execution.

The frozen artifacts are untouched: `models/cucumber/v1` still scores the uniform grey frame
`Downy_Mildew 32.78 accepted` **when called directly** (asserted in an isolated subprocess), which is how the
record shows the refusal was added at the boundary and not baked into the science.

`tests/g06/test_g06_s02_r1_boundary_safety.py` → **7 passed**:

- public boundary refuses the grey frame (422, "no usable content"); the package still answers it unchanged;
- a provenance-recorded leaf image passes both boundaries;
- a G03 capture of a grey frame ends `TERMINAL_FAILURE`, never `RESULT_AVAILABLE`;
- **unscoped workflow**: an unscoped evaluation mutates no protected durable state (full table digest
  unchanged), cannot read another tenant's persisted irrigation state, and the only writer of that state (the
  trusted-adapter `PUT /api/v1/irrigation/state`) refuses without the internal credential.

No new OOD detector, no confidence threshold, no accuracy claim; the guard is documented as frame usability.

## 6. CP05 — mandatory qualification, on the exact candidate, in one allocation

Interpreter `<runtime>/venv/bin/python` → `/tmp/p1-runtime2.BQRYcsVB/python312/bin/python3.12` (3.12.12),
`LD_LIBRARY_PATH=<runtime>/deps/lib:<runtime>/deps/lib64`, `CUDA_VISIBLE_DEVICES=-1` (`cuda.is_available() False`),
runtime prefix and contract as in §2, workspace `0700`, evidence `0700`.

```
mandatory set: tests/g01 g02 g03 g04 g05 g06 + core_lifecycle + workflow_phase3 + m3_c_workflow
               + api_smoke + m3_b_real_models + m3_b_rule3_end_to_end + m3_d_e2e
   → 1028 passed, 4 skipped, 0 failed     (445.53 s)   junit-cp05-mandatory.xml
canonical A06 selectors → 10 passed, 0 failed, 0 errors, 0 skipped  (60.39 s)  junit-s02-cp01-a06-rebind.xml
reconciliation set (the ten suites that held the 43) → 395 passed, 5 failed (both residuals below)
adapter credential controls → 5 passed
boundary-safety controls   → 7 passed
CP02 corrected controls    → 38 passed (g05 cp01 + g06 cp02_r1 + g06 cp04)
```

### 6.1 Skips — all four, with their reasons

| Test | Reason |
| --- | --- |
| `tests/g02/test_g02_s02_campaign.py::test_the_frozen_campaign_runs_natively_and_holds_its_invariants` | gated on `G02_CAMPAIGN_SECONDS`; "a skip is never counted as a pass" |
| `tests/g02/test_g02_s02_soak.py::test_sustained_operation_over_real_elapsed_time` | gated on `G02_SOAK_SECONDS` |
| `tests/g02/test_g02_s03_r1_operational_soak.py::test_the_operational_path_runs_for_300_seconds_…` | gated on `G02_S03_R1_SOAK_SECONDS` |
| `tests/g02/test_g02_s03_soak.py::test_the_integrated_soak_survives_a_supervised_sigkill` | gated on `G02_S03_SOAK_SECONDS` |

### 6.2 The 43 affected-suite failures reported in S02 — reconciliation

The 43 lived in ten suites. Re-executed on the qualified runtime with the corrected boundaries:

| Suite | S02 failures | Now | Cause of the S02 failures, and what changed |
| --- | --- | --- | --- |
| `test_m3_b_hardware_limited_inputs.py` | 11 | **0** | `403` adapter credential → client presents the provisioned credential; plus one uniform-frame fixture made contentful |
| `test_f02_b3_2_s3_r13_flags.py` | 10 | **0** | anonymous `TestClient` → real session (boundary arrives before the 422 schema error) |
| `test_m3_e_real_workflow_lifecycle.py` | 5 | **0** | `403` adapter credential → provisioned credential |
| `test_m3_e_workflow_vent.py` | 4 | **0** | shared solid-image fixture → contentful frame |
| `test_f02_b3_2_s3_r3.py` | 4 | **4 residual** | not a boundary failure: the mocked operation name `op` no longer exists, so the route returns `404 unknown operation 'op'` where the legacy control expects `500`/`503` sanitisation |
| `test_m3_b_multipart_rule5.py` | 3 | **0** | solid-image fixture → contentful frame |
| `test_f02_b3_2_s3_r14_downstream.py` | 2 | **0** | anonymous `TestClient` → real session |
| `test_f02_b3_2_feature_compatibility.py` | 2 | **0** | `403` adapter credential + solid-image fixture |
| `test_m1_scope_contract.py` | 1 | **0** | `403` adapter credential |
| `test_f02_b3_2_s3_r12_callers.py` | 1 | **1 residual** | both sides return `422`; the legacy control asserts the detail *text* names `plot`, the route now says "this route requires an explicit farm scope" |

Net: **38 of the 43 now pass** (`395 passed, 5 failed` in the ten suites), 2 classes remain (5 tests) and
neither is a product-boundary defect:

- **R-1 (4 tests, `test_f02_b3_2_s3_r3.py`)** — legacy sanitisation controls drive an operation name the router
  no longer has. They fail at routing (`404`) before reaching the sanitisation path they are about. This
  predates S02 and is not repaired here, because repairing it means inventing a router operation for a test.
- **R-2 (1 test, `test_f02_b3_2_s3_r12_callers.py`)** — an error-message-shape assertion. Status and refusal
  are correct (`422`); only the wording differs.

No failure was discarded, none double-counted: the table is per-suite and per-test, and both residuals are
named.

### 6.3 Classification of capabilities that are not software-qualified here

| Capability | Classification |
| --- | --- |
| physical camera commissioning | **not performed** — requires hardware the allocation does not have; software paths qualified with provenance-recorded artifacts |
| hardware actuation | **not performed** — `PHYSICAL_ENABLEMENT=FALSE`, no actuator authorisation requested |
| Flutter target integration | **out of scope** for this gate; no Flutter build or device was used |
| optional external notification delivery (APNs/FCM) | **not configured, not claimed**; alert construction and correspondence are qualified, delivery is not |

### 6.4 Frozen-to-published delta

Runtime binaries are **not** in Git (the transfer contract forbids it); only text evidence, receipts, identity
records and images are. Deltas in this candidate:

```
production:  agrisense/images.py (frame-usability guard + read_upload check)
             services/g03/model.py (boundary refusal), services/g03/lifecycle.py (refusal publishes terminal)
             services/g05/models.py (derived environment label)
binding:     tests/f04_a06_binding.py (identity data only)
support:     tests/g03/_support.py, tests/g04/_support.py, tests/g01_operational_support.py,
             tests/trusted_adapter_support.py (new)
controls:    tests/g06/test_g06_s02_r1_adapter_credential.py (new),
             tests/g06/test_g06_s02_r1_boundary_safety.py (new),
             tests/g05/test_cp01_model_lifecycle.py, tests/g05/test_cp06_report.py,
             tests/g06/test_g06_cp02_r1_correspondence.py, tests/g06/test_g06_cp04_autonomy.py
legacy rehab: tests/test_m3_b_hardware_limited_inputs.py, test_m3_b_real_models.py,
             test_m3_b_rule3_end_to_end.py, test_m3_b_multipart_rule5.py,
             test_f02_b3_2_s3_r13_flags.py, test_f02_b3_2_s3_r14_downstream.py,
             test_f02_b3_2_s3_r3.py, test_f02_b3_2_s3_r12_callers.py,
             test_f02_b3_2_feature_compatibility.py, test_m3_e_real_workflow_lifecycle.py,
             test_m3_e_workflow_vent.py, test_m1_scope_contract.py,
             test_unified_disease_phase4.py (fixtures only)
evidence:    evidence/g06/s02-cp01/** (export, receipts, identity, JUnit, real inference),
             evidence/g06/s02-runtime/** (S02 recovery receipts), this record
```

## 7. Durability caveat

The runtime lives under `/tmp` and does **not** survive the allocation; the sandbox persists only the Git
workspace. What persists is the evidence: 13 stage receipts, the export (800 payload files + manifest +
verification), the measured identity, the freeze, the inference outputs and these JUnit records.
Reconstitution is the documented 13.5-minute recovery plus a fresh rebinding with its **own** fingerprint.

## 8. Verdict

Software qualification: **green** on the mandatory set (1028 passed, 0 failed, 4 gated skips), the canonical
A06 selectors (10/10), the adapter credential (5/5), boundary safety (7/7) and the corrected environment controls
(38). Two legacy residual classes (5 tests) are named in §6.2 and are not product-boundary defects.
Nothing is claimed about physical capture, actuation, Flutter or push delivery. All acceptance flags remain
**FALSE** pending Central's evidence review.

---

## 9. Publication

Candidate commit `1f8ef9b6f6b26c27b0f6efa4d6dd1be8aad5de9e`, tree
`f387c28c879128978cb44c97ce87b52b9a8202b2`; the receipt commit that carries this record is the branch tip
(`G06_S02_R1_PUBLICATION_RECEIPT.json` names it). Pushed to `refs/heads/arena/92fe256e-agrisence` and
`refs/heads/arena/92fe256e-agrisense` without force, merge or deletion; readback via `git ls-remote` returns the
same object for both refs.

---

## 10. Post-closeout note (additive — GC-G06 final bounded closeout)

The two residual legacy classes named in §6.2 were corrected under the bounded closeout directive and now pass:
the pump-transition controls create a genuine authorized simulated operation and use its own operation id, and
the accounting-scope control asserts the route's actual 422 contract. Result: the five corrected controls
`10 passed`, their directly affected regression modules `806 passed`, reconciliation residue **zero**.
See `evidence/g06/closeout/G06_BOUNDED_CLOSEOUT_RECORD.md` and the consolidated ledger
`docs/M3/central_integration/G01_G06_BOUNDED_ACCEPTANCE_LEDGER.md`. §6.2 is kept unchanged as the historical
record of what the R1 run observed.
