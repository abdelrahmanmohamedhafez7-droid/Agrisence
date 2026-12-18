# GC-S14 CP03 — native qualification and the finite G01 return

Branch `arena/92fe256e-agrisence`, branched from `cf6ec596`. Every command below ran on the
qualified interpreter `/home/user/p1s10-runtime/venv/bin/python` (3.12.12) with `-B`,
`PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`, and the approved broker client path on
`PYTHONPATH` where a broker is involved (never installed into the runtime).

## Commands and results

| # | command | result | JUnit |
| --- | --- | --- | --- |
| 1 | `pytest tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one tests/test_f04_d40_a06_binding.py` | **10 passed, 0 failed, 0 errors, 0 skipped** | `junit-a06-native.xml` |
| 2 | `pytest tests/g01` | **326 passed, 8 skipped, 0 failed, 0 errors** | `junit-g01-native.xml` (334 tests, 8 skipped) |
| 3 | `F04_MOSQUITTO=… bash /tmp/run_e2e.sh` (both new files, real broker) | **11 passed, 0 skipped** | `junit-device-native.xml` |
| 4 | `pytest tests/test_f03_b07_matrix.py` | **17 passed** | CP02 |

The 8 skips in #2 are the pre-existing broker-dependent G01 controls (no broker binary on the
host path); they are recorded as skips and never as passes. Control #1 and #3 run with the
broker present and skip nothing.

Runtime fingerprint after all runs: **73,340 entries / `53f551c5b8673a3fa3c2aea95e6089912c1af8853985277fa2f3f12b467bba35`**
— identical to entry. Only tracked workspace files changed; no `__pycache__` was written into
the qualified roots.

## Integrated qualification

`G01_INTEGRATED_QUALIFICATION=TRUE_WITHIN_THE_S14_SCOPE` for the four finite boundaries:
the connected device loop is real (broker → verifier → G01 authorization → existing consumer
→ committed protected effect), the three default device reads are on the managed boundary and
cannot bypass maintenance, A6's actual population is conserved and extended only for the
genuinely unobserved family, and B07_R14 is pinned at the exact reviewed call site. What is
*not* claimed: `G01_ACCEPTED`, Term-1, GATE_SW, GATE_FULL, or any physical enablement.
