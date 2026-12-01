# A2-CP02-R1 — Six-Journey Applicability Mapping (R05)

**Checkpoint:** A2-CP02-R1 · **Owner:** A2 lane · **Date:** 2026-12-01
**Sources (frozen):** V4 §3 journeys table (line 89+, sha `61d2ec02…`), V3 journeys (line 31+, sha `46d4a1d4…`), `docs/M3/M3_A_SIX_JOURNEY_MATRIX.md`.
**Method:** applicability mapping only — existing tests + the final regression provide evidence; **no new journey testing was performed, no journey was invented, no S3 claim is made** (R12 strict S3 markers are preserved as recorded; this document does not touch them).

**Fields (10 per journey):** `JOURNEY_ID` · `JOURNEY_NAME` · `ENVIRONMENT` · `DISEASE_APPLICABILITY` · `RULE5_APPLICABILITY` · `EVIDENCE_SOURCES` · `APPLICABLE_TEST_IDS` · `FINAL_REGRESSION_COVERAGE` · `S3_STATUS` · `LIMITATIONS_OWNERSHIP`

---

## J1 — Open-field selected crop

- **JOURNEY_ID:** J1
- **JOURNEY_NAME:** Open-field selected crop
- **ENVIRONMENT:** open_field
- **DISEASE_APPLICABILITY:** Not applicable — no existing-crop disease monitoring step in this journey (V4 §3: disease→R5 is optional only in J3/J6).
- **RULE5_APPLICABILITY:** Not applicable (Rule5 only attaches via the optional disease step of J3/J6).
- **EVIDENCE_SOURCES:** V4 §3 journey table (read-only); final regression exercises open-field workflow tests generically.
- **APPLICABLE_TEST_IDS:** none disease-specific (by canonical journey definition).
- **FINAL_REGRESSION_COVERAGE:** Covered generically by `tests` workflow suites in the single final regression; no disease-specific assertion required.
- **S3_STATUS:** Unchanged from R12 record — no S3 claim made here.
- **LIMITATIONS_OWNERSHIP:** Journey composition centrally owned; A2 maps applicability only.

## J2 — Open-field recommendation

- **JOURNEY_ID:** J2
- **JOURNEY_NAME:** Open-field recommendation
- **ENVIRONMENT:** open_field
- **DISEASE_APPLICABILITY:** Not applicable (recommendation flow, no existing-crop disease step).
- **RULE5_APPLICABILITY:** Not applicable.
- **EVIDENCE_SOURCES:** V4 §3 (read-only).
- **APPLICABLE_TEST_IDS:** none disease-specific.
- **FINAL_REGRESSION_COVERAGE:** Generic workflow coverage in the final regression.
- **S3_STATUS:** Unchanged from R12 record.
- **LIMITATIONS_OWNERSHIP:** Centrally owned; A2 maps applicability only.

## J3 — Open-field existing crop (optional disease → R5)

- **JOURNEY_ID:** J3
- **JOURNEY_NAME:** Open-field existing crop
- **ENVIRONMENT:** open_field
- **DISEASE_APPLICABILITY:** **APPLICABLE (optional step)** — existing crop may invoke disease monitoring, feeding R5 advisory output (V4 §3 line for J3).
- **RULE5_APPLICABILITY:** **APPLICABLE (advisory-only)** — attaches only when the optional disease step runs; `automatic_treatment=False`, no actuation.
- **EVIDENCE_SOURCES:** disease route contract (standalone `POST /api/v1/disease/predict`), integrated `monitor_existing_crop` seam tests, Rule5 authority tests, F03/F04 R1 partitions — all existing/committed tests; plus the single final regression.
- **APPLICABLE_TEST_IDS:** `test_parallel_s4_integration_seams.py` (monitor_existing_crop path), `test_parallel_s4_rule5_guidance.py`, `test_parallel_s4_f03_inconclusive_partitions.py` (integrated partitions), `test_parallel_s4_image_validation.py`, `test_parallel_s4_tomato_model.py`, `test_parallel_s4_cucumber_hybrid.py`; pre-A2 accepted `tests/test_multipart_*.py` (read-only).
- **FINAL_REGRESSION_COVERAGE:** All of the above run inside the one final full regression (`pytest -q tests tests_disease`); journey-level workflow assertions come from existing `tests/` workflow suites in that same run.
- **S3_STATUS:** Unchanged from R12 record — strict S3 markers preserved; no S3 claim made here.
- **LIMITATIONS_OWNERSHIP:** Disease/R5 slice evidence owned by A2 within bounded scope; journey orchestration and actuation gating centrally owned. Synthetic fixture limitation: real-inference evidence uses the labeled synthetic JPEG (no accuracy claim).

## J4 — Greenhouse selected crop

- **JOURNEY_ID:** J4
- **JOURNEY_NAME:** Greenhouse selected crop
- **ENVIRONMENT:** greenhouse
- **DISEASE_APPLICABILITY:** Not applicable (no existing-crop disease step).
- **RULE5_APPLICABILITY:** Not applicable.
- **EVIDENCE_SOURCES:** V4 §3 (read-only).
- **APPLICABLE_TEST_IDS:** none disease-specific.
- **FINAL_REGRESSION_COVERAGE:** Generic workflow coverage in the final regression.
- **S3_STATUS:** Unchanged from R12 record.
- **LIMITATIONS_OWNERSHIP:** Centrally owned; A2 maps applicability only.

## J5 — Greenhouse recommendation

- **JOURNEY_ID:** J5
- **JOURNEY_NAME:** Greenhouse recommendation
- **ENVIRONMENT:** greenhouse
- **DISEASE_APPLICABILITY:** Not applicable.
- **RULE5_APPLICABILITY:** Not applicable.
- **EVIDENCE_SOURCES:** V4 §3 (read-only).
- **APPLICABLE_TEST_IDS:** none disease-specific.
- **FINAL_REGRESSION_COVERAGE:** Generic workflow coverage in the final regression.
- **S3_STATUS:** Unchanged from R12 record.
- **LIMITATIONS_OWNERSHIP:** Centrally owned; A2 maps applicability only.

## J6 — Greenhouse existing crop (climate → R3 → vent, R4 → pump, optional disease → R5)

- **JOURNEY_ID:** J6
- **JOURNEY_NAME:** Greenhouse existing crop
- **ENVIRONMENT:** greenhouse
- **DISEASE_APPLICABILITY:** **APPLICABLE (optional step)** — after climate→R3→vent and R4→pump, the optional disease step may run and feed R5 (V4 §3 line for J6). Monitoring never re-runs Rule2.
- **RULE5_APPLICABILITY:** **APPLICABLE (advisory-only)** — attaches only when the optional disease step runs; no actuation granted by any journey.
- **EVIDENCE_SOURCES:** same disease/R5 slice as J3, exercised with `setting=greenhouse` request parameters; integrated seam tests use greenhouse workflow context; plus the single final regression.
- **APPLICABLE_TEST_IDS:** `test_parallel_s4_integration_seams.py`, `test_parallel_s4_rule5_guidance.py`, `test_parallel_s4_f03_inconclusive_partitions.py`, `test_parallel_s4_image_validation.py`, `test_parallel_s4_tomato_model.py`, `test_parallel_s4_cucumber_hybrid.py`; pre-A2 accepted `tests/test_multipart_*.py` and workflow suites (read-only).
- **FINAL_REGRESSION_COVERAGE:** All of the above run inside the one final full regression; R3/R4/vent/pump behavior is owned by other lanes and covered by their existing tests in the same run (A2 makes no claims about them).
- **S3_STATUS:** Unchanged from R12 record — strict S3 markers preserved; no S3 claim made here.
- **LIMITATIONS_OWNERSHIP:** Disease/R5 slice evidence owned by A2 within bounded scope; climate/vent/pump steps and actuation gating centrally owned. Synthetic fixture limitation applies as in J3.

---

## Mapping summary

| Journey | Environment | Disease | Rule5 | A2 evidence role |
|---------|-------------|---------|-------|------------------|
| J1 | open_field | — | — | none (canonical) |
| J2 | open_field | — | — | none (canonical) |
| J3 | open_field | optional ✓ | advisory ✓ | disease/R5 slice tests + final regression |
| J4 | greenhouse | — | — | none (canonical) |
| J5 | greenhouse | — | — | none (canonical) |
| J6 | greenhouse | optional ✓ | advisory ✓ | disease/R5 slice tests + final regression |

**Explicit non-claims:** no journey was re-executed end-to-end by A2 beyond existing tests; no S3 claim; no actuation claim; no monitoring-re-runs-Rule2 claim; R12 strict S3 markers untouched.
