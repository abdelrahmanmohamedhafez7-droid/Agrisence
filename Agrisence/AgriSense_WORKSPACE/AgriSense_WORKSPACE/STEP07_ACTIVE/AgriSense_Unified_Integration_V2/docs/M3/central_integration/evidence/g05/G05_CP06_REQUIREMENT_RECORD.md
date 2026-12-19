# CP06 — per-requirement record

`services/g05/report.py::run_cp06()` · machine-readable: `campaign_summary.json`.

## Requirement status

| MOD | phase | evidence class | status | key evidence |
| --- | --- | --- | --- | --- |
| MOD-01 | CP01 | synthetic scope | **partial** (real runtime environment-blocked) | digests pinned, 6 refusals, no removal API, reversible referenced-artifact deletion |
| MOD-02 | CP01 | synthetic scope | executed | activation routed, rollback re-activated, envelope identical |
| MOD-03 | CP02 | executed | executed-passed | 13 controls, pinned artifact unchanged, bypass reported |
| MOD-04 | CP02 | executed | executed-passed | 8 unsafe edits refused, compatible addition accepted, 6 journeys |
| MOD-05 | CP03 | synthetic scope | executed-passed | packaged v1→v2 digests, calibration 52.0→61.0, history stable |
| MOD-06 | CP03 | synthetic scope | executed | rev 1→2 ingestion, stale session/binding refused |
| MOD-07 | CP03 | executed | executed-passed | dependent unavailable, optional removed in isolation |
| MOD-08 | CP04 | executed | executed-passed | 30 controls, API identical across adapter swap |
| MOD-09 | CP05 | executed | executed-passed | concurrent activation consistent, rollback after restart |
| MOD-10 | CP05 | executed | executed-passed | in-flight version pinned, dependency isolation |
| MOD-11 | CP05+CP04 | executed | executed-passed | HTTP boundary enforced; in-process gap reported |
| MOD-12 | CP04 | executed | executed-passed | identical domain result, no client recalculation, no downgrade |

Counts: **62 executed-passed · 32 executed-synthetic-scope · 0 executed-failed · 1
environment-blocked**. Nine records `executed-passed`, one `partial`, two `executed-synthetic-scope`.

## Counting rules applied

* a registry-only demonstration is **not** counted as routing (`activation` records the routed key
  from the shipped adapter path; the HTTP rule bypass is recorded as a bypass);
* a mathematical reference calculation (calibration coefficients) is **not** counted as full sensor
  replacement integration — CP03 records the B2/B3.1 machinery as the integration and the
  coefficients as reference-level only;
* synthetic-scope evidence is **not** counted as scientific validation or field commissioning;
* the environment-blocked shipped runtime is **not** counted as a pass;
* **`twelve_of_twelve_claimed: false`** — twelve rows exist; nine are executed-passed, one is
  partial for a real, named blocker.

## Not executed (carried)

1. real torch/ultralytics inference over the shipped crop weights;
2. ingestion from real hardware / physical commissioning;
3. a physical transport (none exists in this build);
4. multi-process (not merely multi-thread) registry contention.

## Regression at this HEAD

| suite | result |
| --- | --- |
| `tests/g05` (new) | 40 passed |
| `tests/g01 tests/g02 tests/g04` | 625 passed, 26 skipped |
| `tests/g03` | 102 passed, 14 failed — the same 14 environment-blocked (torch/ultralytics absent) failures present at entry HEAD, not a regression |

## Flags

Unchanged: `G05_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW`, `G04_ACCEPTED=FALSE_PENDING_INTEGRATED_QUALIFICATION`,
`G03_ACCEPTED=FALSE_PENDING_CANONICAL_QUALIFICATION`, `G06_STARTED=FALSE`, `TERM1_ACCEPTED=FALSE`,
`GATE_SW_ACCEPTED=FALSE`, `GATE_FULL_ACCEPTED=FALSE`, `PHYSICAL_ENABLEMENT=FALSE`;
`G01_ACCEPTED=TRUE`, `G02_ACCEPTED_BOUNDED=TRUE`.
