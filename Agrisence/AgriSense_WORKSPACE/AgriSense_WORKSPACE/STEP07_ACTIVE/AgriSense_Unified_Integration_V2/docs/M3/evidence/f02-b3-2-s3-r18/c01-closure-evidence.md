# R19 C01 — bounded `_independent_rule4` workflow-path proof

## Scope and disposition

**C01 = `VERIFIED_NEW` within the two named evaluate-only workflow input paths.** This is not a closure of the whole irrigation consumer, all-nine consumer semantics, all supported paths or ambiguities, production irrigation, scientific compatibility, physical evidence, or actuation.

The bounded paths are:

- `args[0].dose.dose_ml` → `rule4.dose_dose_ml` (`workflow_dose_dose_ml`)
- `args[0].require_flow_feedback` → `s3.irrigation_require_flow_feedback` (`workflow_feedback_requirement`)

`config/f02_b3_2_feature_contracts.json` retains the broader ledger disposition `PARTIAL_PENDING_INDEPENDENT_REVIEW`; only each row's `test` pointer was extended to include R19 evidence. No production implementation code changed.

## Exact proofs

`tests/test_f02_b3_2_s3_r19_c01.py` independently checks:

1. Exact family, category, representation, quantity/unit, required/optional applicability, validation, missing behavior, scope/source and authority metadata for both paths; the registered actual resolver; the reverse feature-to-path alias inventory; and the non-measurement / no-physical-authority contracts.
2. Mutations to the family, validation, missing behavior, representation and applicability are rejected. A wrong binding fails the oracle; an overlapping competing alias raises the resolver's ambiguity error. An unsupported sibling dose path remains unmapped.
3. All five B3.1 carrier classes—`SourceEvidence`, `Quantity`, `MeasurementResult`, `SimulationEvidence`, and `DailyIntegral`—are tested at each actual workflow path. Every case preserves the original evidence identity and exact path, classifies the feature as non-measurement, denies physical/actuator authority, and is rejected before storage access.
4. A direct software-only evaluate returns a 137.0 mL advisory from the valid 137 mL dose input, with `pump_command_sent=false` and no writes. Missing, boolean, zero, infinite and nonnumeric `dose_ml` values yield `insufficient_data`, no pump command and no database mutation.
5. The invalid raw feedback string `"false"` is rejected as a caller input error before database access. With a real prior confirmed simulated dose in the isolated database, absent/`None`/`False` are equivalent optional defaults; `True` with absent volume produces `flow_fault` and missing `flow_feedback`; matching delivered-volume input passes that advisory check. Evaluation is read-only and never sends a pump command.

These tests establish the observed direct software workflow behavior for the named families only; they do not promote caller declarations into authenticated physical measurements.

## Test and audit results

- Focused isolated C01 suite: **29 passed, 1 existing Starlette/httpx deprecation warning**; outer runner exit 0; child database-isolation attestation PASS.
- Exact C01 node manifest: 29 nodes; SHA-256 `1a790a4058d0ee5585944ea2de55143033621fd54dd2b342fd1656644e9183b9`.
- Updated strict-audit bounded suite: **3,035 passed, 1 existing Starlette/httpx deprecation warning**; bounded child exit 0; actual application/store/`PRAGMA database_list` all point to the private temporary database; child isolation PASS; proof collection/status PASS; Package-A finite closure PASS; `C01_WORKFLOW_DOSE_FEEDBACK=PASS_BOUNDED_ONLY`.
- Strict audit overall: **exit 1 / `STRICT_COMPLETION=FAIL`**, only because both independent global blockers remain unestablished: `independent_all_nine_consumers_bidirectional_semantics_and_carriers` and `independent_all_supported_paths_and_ambiguities`. This is not S3 global completion.

## Exact artifacts and identities

- Test module: `tests/test_f02_b3_2_s3_r19_c01.py`; SHA-256 `9d219ca3b6d3a39cbf7add76f352270afaf7a4c4e969297029007d7adfd8c58c`.
- Focused output/JUnit: `c01-focused-final.txt`, `c01-focused-final-junit.xml`.
- Strict-audit output: `strict-audit-c01-final.txt`.
- Updated audit source SHA-256: `4c75380e9be2e34a105fec6dffc0e305d86cfb683736eee133cc7647dde65726`.
- Updated feature-contract matrix SHA-256: `7e84f0a2df30a8074337ee405a8cc31c257c0bd999d7b66fde6ecf5ce9b0168b`.
- Supported Python executable SHA-256: `d49a2c2c8a2a24823eabcfa841963a6a7187de324360ca5c28f5ad2b4ae90a3b`.

The focused child used `/tmp/agrisense-pytest-isolation-povxb1gw/app.sqlite3`. The strict-audit child used `/tmp/agrisense-r6-audit-hthru50a/app.sqlite3`; its application path, store path, and `PRAGMA database_list` main path matched. `AGRISENCE_DB_PATH` was absent.

Before/after protected-state fingerprints matched: database SHA-256 `c03dbcc3fbc276b1081f1f369ff5a91fb805971d1d6b86cd3bc0502478a6c134`; workbook SHA-256 `d3c24840f4383886da73700fc1a07828a3f176369dfad6b68c59a318fc5019ff`; WAL/SHM absent. Only isolated temporary databases were used for C01 and the strict-audit child.

## Diagnostic-only attempts and clock metadata

The initial focused run had 19 passes and 10 failures, all from a test assertion indexing the already-resolved feature string as a dictionary. The assertion was corrected and the final 29-node run passed; the original output/JUnit are retained as `c01-focused-initial-diagnostic.txt` and `c01-focused-initial-diagnostic-junit.xml`. A separate runner invocation from the repository root failed closed before test collection (`ModuleNotFoundError: No module named 'api'`, exit 125); it was rerun from the active project directory, passed, and the diagnostic is retained as `c01-focused-working-directory-diagnostic.txt`. Neither diagnostic run is counted as acceptance evidence.

Arena's supplied date context is 2026-11-26 UTC. The focused and strict child logs emitted raw `verified_at_utc` timestamps on 2026-11-30; those values are preserved in the raw logs as runtime metadata only and are not used to infer chronology.

No comprehensive regression, A2/A3/A4 work, migration, hardware, physical actuation, release, S4, merge, or PR was performed. Comprehensive regression remains reserved for the exact final committed S3 executable.
