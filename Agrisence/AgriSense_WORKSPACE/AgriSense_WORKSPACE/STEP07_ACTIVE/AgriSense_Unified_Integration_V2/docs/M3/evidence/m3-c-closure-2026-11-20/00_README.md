# M3-C Closure Evidence Pack

**Scope:** M3-C Final Correctness and Evidence Closure — durable evidence for the corrected
source commit.

**Tested source commit (exact):** `0e7918e20b551f1460c0d5b480d025da023a7c93`
(separate evidence-only commit follows — it is NEVER the tested source commit)

**Branch:** `arena/m3-c-soil-nutrition`
**Base:** `arena/m3-b-ai-integration` @ `ce12feb1718cd3b3f0ff87d8527be7682545a18c`
**Runtime identity:** Python 3.11.2 (CPython), isolated virtualenv `/tmp/venv-isolated`
**Capture date:** 2026-11-20 (UTC)

## Files

| File | Contents |
| --- | --- |
| `01_python_version.txt` | Runtime identity (Python 3.11.2) |
| `02_git_status.txt` | Exact clean-tree verification at source commit (porcelain empty) |
| `03_focused_m3c.txt` | Focused M3-C suite (4 files) — **137 passed, 1 warning in 1.20s, exit 0** |
| `04_focused_m3b.txt` | Focused M3-B six-file suite — **74 passed, 1 warning in 55.68s, exit 0** |
| `05_full_regression.txt` | Full regression `python -m pytest tests tests_disease -q` — **945 passed, 1 skipped, 1 warning in 65.59s, exit 0** |
| `06_exhaustive_coverage.txt` | Exhaustive verification over all 5,151 integer sand+silt+clay=100 compositions — every composition exactly-one predicate; per-class counts sum 5151; 12 classes |
| `07_criterion_conversions.txt` | Criterion-unit comparison: 200 mg/kg vs >= 0.5 g/kg (canonical 200>=500 is False), ppm equivalence, malformed/non-finite/absent bands fail closed, environment propagation, in-call production_approved not trusted by string alone |
| `08_defect_closures.txt` | Pre-fix defect reproductions (a–h) and post-fix closure verification |
| `09_changed_file_hashes.txt` | sha256 of the four changed production files at the tested commit (rules/nutrition_assessment.py, rules/soil_texture.py, services/preplanting_service.py, api/unified_workflow.py) |

## Notes

- Pre-fix defect reproductions were captured in-session; the current files record the
  post-fix closure state. Defect reproductions (a–h): particle per-value >100,
  total out of tolerance, malformed never-absent, lab 5000 mg/kg (was wrongly rejected
  for the hardware range; now valid), incompatible criterion unit comparison, and
  production_approved in-call promotion.
- M3-B focused six-file suite matches the accepted count (74). No Rule 2 re-run during
  monitoring is performed (monitoring never re-runs Rule 2 ranking).
- Frozen artifacts preserved: Rule 1 `ca8d32c6…`, Rule 2 wrapper `c33ccbbd…`, Rule 2
  trusted `2b8db1ca…`, rule2_comprehensive_v3 spec `97a19961…` — all byte-identical to
  base `ce12feb`.
- Baseline crop counts preserved: 18 open-field enabled, 9 greenhouse enabled (verified
  identical between base `ce12feb` and this source commit).
- This evidence pack is NOT a production deployment record. M3-B-RUNTIME-EXCEPTION-001
  remains OPEN. No production nutrient criteria are published (empty production collection).
