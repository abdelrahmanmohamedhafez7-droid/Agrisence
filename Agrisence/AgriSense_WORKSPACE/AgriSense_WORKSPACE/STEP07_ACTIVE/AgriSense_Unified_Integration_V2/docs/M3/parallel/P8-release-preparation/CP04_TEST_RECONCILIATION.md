# CP04 execution and test-inventory reconciliation

**Final fresh run:** `evidence/P8-CP04/attempt-12/CP04_VALIDATION_REPORT.json` on CP03 source HEAD `629ea02f6af32b5ebeeaf288c84c258a7fed4a95`, exact candidate docs/tests in the working tree. Python executable `/usr/bin/python`, CPython 3.11.2 on Linux x86_64/glibc 2.36.

## Population and result

| Fresh group | Exact command (full arguments recorded in report) | Collected | Passed | Failed/errors | Skipped |
|---|---|---:|---:|---:|---:|
| Accepted CP01 regression | `python scripts/parallel/p8_release_preparation/run_cp01_regression.py --tests tests/parallel/p8_release_preparation --junit evidence/P8-CP04/attempt-12/CP01.junit.xml` | 28 | 28 | 0 | 0 |
| Accepted CP02-R2 focused controls | `python scripts/parallel/p8_release_preparation/run_staging_tests.py --tests tests/parallel/p8_release_preparation --junit evidence/P8-CP04/attempt-12/CP02-R2.junit.xml` | 37 | 37 | 0 | 0 |
| Accepted CP03-R1 synthetic controls | `python scripts/parallel/p8_release_preparation/run_cp03_synthetic_tests.py --project-root <AgriSense_Unified_Integration_V2> --junit evidence/P8-CP04/attempt-12/CP03-R1.junit.xml` | 62 | 62 | 0 | 0 |
| CP04 docs structure/traceability | `python -m unittest discover -s tests/parallel/p8_release_preparation -p test_cp04_documentation.py -v` | 8 | 8 | 0 | 0 |
| Existing production source inventory | `python scripts/parallel/p8_release_preparation/validate_inventory.py --inventory docs/M3/parallel/P8-release-preparation/SOURCE_INVENTORY.json --repo-root <repository-root>` | 118 source records and 127 declared test IDs resolved | `INVENTORY_VALID` | 0 | n/a |

The 127-node accepted regression union was freshly collected: 28 + 37 + 62 = 127, 127 unique exact node IDs, matching the recorded accepted P8 population. The eight new CP04 test methods are listed separately. Detailed collected IDs are in the report; raw stdout/stderr, JUnit outputs, command arguments, return codes, durations and SHA-256 values are adjacent in `attempt-12/`.

`CP04_TEST_INVENTORY.json` is an additive execution inventory with 135 per-node records (127 fresh accepted regression nodes plus eight CP04 documentation controls), unique-node count, source file digest/object identities, report/log references and unrun populations. `SOURCE_INVENTORY.json` remains the preserved CP03-era requirements/source/evidence baseline; this does not retroactively change any historical test claim.

## Initial failed attempt retained

The first CP04 orchestrator attempt ran the three accepted groups successfully (127/127), then the initial CP04 documentation module failed to import because of a syntax typo. Its log and `FAIL_OR_INCOMPLETE` report remain at `evidence/P8-CP04/` root. The source was corrected; standalone CP04 documentation tests then passed and the full accepted population plus documentation controls and inventory validation were run again in `attempt-12/`. Earlier logs were not overwritten.

## Interpretation and unrun work

Passing establishes only these exact tests and source inventory identity checks. It does not validate every prose claim, whole backend correctness, live APIs, current Flutter/GUI/firmware integration, real models, clean install, full backend test suite, deployment, production restore, physical behavior or final M5 acceptance. Not run: full backend suite; client or firmware builds; actual model inference; external APIs/providers; server/broker/worker startup; owner DB; staging/production deployment; physical validation.


## Directive 09 fresh closeout run (pre-publication)

`evidence/P8-CP04/directive-09-attempt-07/CP04_VALIDATION_REPORT.json` is the latest fresh full run on the recovered session branch at `c1bcc253974691e0118d96453bb81d928b82bd27`. It passed all five jobs: accepted CP01 28/28, CP02-R2 37/37, CP03-R1 62/62, CP04 documentation 8/8, and production source inventory validation (118 immutable source records, 127 declared test nodes, 15 explicit exclusions). The accepted union is 127 unique IDs. JUnit, logs, commands, return codes and hashes are adjacent in that attempt directory.

The D09 records-only reconciliation is `evidence/P8-CP04/directive-09-attempt-07/D09_CP04_CLOSEOUT.json`. Attempts 01–03 and 05 remain retained as incomplete: detached branch context, missing historical Git objects, shallow parent history, and stale manifest after the D09 documentation update, respectively. Attempt 06 was a passing full run and is preserved. History was fetched read-only; no prior evidence was rewritten. This latest full run establishes local test/inventory predicates only; publication/readback remained a separate gate at the close of Part A. CP05 was authorized only after the recorded CP04 authenticated readback; the bounded handoff is documented separately.
