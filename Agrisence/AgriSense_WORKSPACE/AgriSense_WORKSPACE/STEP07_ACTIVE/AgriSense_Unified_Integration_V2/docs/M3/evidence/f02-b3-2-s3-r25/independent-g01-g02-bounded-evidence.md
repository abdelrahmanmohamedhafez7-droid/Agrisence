# R25 — bounded independent evidence for G01/G02

**Disposition: bounded evidence added and executed; G01 and G02 remain `UNESTABLISHED`.** This report is not an S3-readiness, physical-safety, or strict-completion claim. The global obligations remain explicit blockers pending complete independent review and evidence.

## Executed results

At execution time, the R25 runs used local CPython 3.12.12 at `/home/user/.cache/agrisense-b32` (runtime freeze SHA-256 `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`):

- Focused R25 inventory: **7 passed, 1 existing Starlette/httpx deprecation warning**. Log: `focused-r25-global-inventory.txt`.
- Focused nine-consumer entry/carrier cross-product: **315 passed, 1 existing Starlette/httpx deprecation warning**. Log: `focused-r9-nine-consumers-carriers.txt`.
- Last executed strict audit: **3,597 passed, 1 existing warning**, child-process database isolation `PASS`, proof collection/status `PASS`. Every declared G01 and G02 bounded group passed. Overall `STRICT_COMPLETION=FAIL`, exit 1, because both global obligations below remain unestablished. Full output: `strict-audit-g01-g02-bounded.txt`.
- Exact collected manifests enforced by the audit include R1 **82** nodes (`f00829c51a175bd850a863eab7ce68f2c22f9bdb30324fc251b6a06b1f1d4bd4`), expanded R9 **369** nodes (`190f708d2235ccc93328814cfd86687966b1fff0b439e948d338f35fbcb9c878`), and R25 **7** nodes (`e85c77e8101a32d6de269b429171dbe773edf91e4860b7ee0c6b04a923a78145`). The audit requires every declared proof node to be collected and passing, not skipped.
- Canonical generator `python3 scripts/generate_f02_b3_2_partial_matrix.py --check` exited 0 (system Python 3.11.2; standard-library consistency only). The supported runtime cache is **absent in the current sandbox snapshot**, so no current preflight or rerun is claimed; the prior supported-runtime freeze and preflight evidence are retained and referenced in `checkpoint-runtime-availability.txt`.

## G01 — semantics and carriers: finite, bounded support

The strict audit now requires 11 named G01 bounded groups spanning independent path oracles; the R5/R6 consumer contract oracles and their mutation checks; actual greenhouse, pump-create, pump-transition, ventilation-controller, and ventilation-lifecycle intersections; and carrier probes at real entry boundaries. They report `PASS_BOUNDED_ONLY` and do **not** remove G01 from `UNESTABLISHED`.

The expanded R9 real-entry probe exercises **nine consumers × five typed evidence classes × seven carrier shapes = 315 cases**. The five classes are `SourceEvidence`, `Quantity`, `MeasurementResult`, `SimulationEvidence`, and `DailyIntegral`; the shapes are direct, nested dictionary, list, tuple, `Reading.value`, `Reading.unit`, and `Result.details`. Each case enters the actual selected consumer boundary, asserts the expected path (and the independent feature binding for direct values), preserves the original evidence object by identity, and denies actuator authority. The store's connection method is replaced with a raising sentinel before each tested boundary call, so any subsequent persistence attempt would fail the test. Existing R9 checks separately document consumer-specific `Result` traversal and mutation controls.

This is deliberately a cross-product over representative actual entry paths, not all 528 contract rows at every consumer. The consumer-specific R5/R6 and D01–D05 proofs also remain finite scopes. In particular, the `Result.status` surface is not treated as universally traversed; the existing probes distinguish the supported consumer-specific cases. A full independently reviewed account of every consumer's semantics and all applicable carrier surfaces has not been established.

## G02 — static/dynamic paths and ambiguity: finite, bounded support

R25 adds an independent expected-path reconciliation against the existing R1 transcription. Its **540 expected S3 path witnesses** cover all **528** current S3 contract rows across the nine consumers. Each witness must full-match exactly one row and one alias, agree on feature/category, and resolve through the actual consumer resolver. Reverse coverage requires every current S3 row to have an independent witness. Twelve rows intentionally have two concrete witnesses (shared root and `.value`); the other 516 have one. Per-consumer expected counts are pinned in the test.

A finite epsilon-NFA checks the language intersections of the **4,855** current static aliases in **16 consumer namespaces**. It rejects duplicate records and any intersecting languages that select different features; it also validates a concrete witness for every S3 alias against the actual resolver. The compiler explicitly models Unicode decimal digits and Python `$`'s final-newline behavior, and fails closed for unsupported syntax. The current catalog/row/grammar fingerprints are pinned as inventory checks; those fingerprints are not themselves an independent correctness oracle. R9 separately accounts for the **98** S3 aliases beyond the S3 row inventory (96 greenhouse aliases and two simulation positional aliases).

Dynamic coverage remains bounded: the independent Rule2 grammar oracle and current checked-in profile corpus are required; R25 compares the 1,736-leaf corpus with structured resolution and checks those leaves against static intersections. Existing R6/R8 probes cover ventilation and simulation finite grammars, and R25 checks selected dynamic/static root separation. These checks do not enumerate every possible future profile, every runtime context, or every interaction outside the declared grammar and corpus.

The regex proof uses Python's private `re._parser` with an intentionally restricted accepted grammar. A new or unsupported operator fails the test rather than being silently approximated. The proof is scoped to the represented static patterns; it does not establish that the catalog is complete or semantically correct for every supported path.

## Remaining blockers and limits

The retained strict-audit output prints both:

- `UNESTABLISHED= independent_all_nine_consumers_bidirectional_semantics_and_carriers`
- `UNESTABLISHED= independent_all_supported_paths_and_ambiguities`

Accordingly, `STRICT_COMPLETION=FAIL`; S3 readiness is not established. The passing bounded groups are evidence inputs for future independent review, not waivers or replacements for G01/G02. No physical actuation, deployment, historical database restoration, or protected-cache restoration is claimed. The original stash object is not available in the current repository object database, and historical cache/database availability cannot be verified in this sandbox snapshot; see `preservation-inventory.txt`. The mandatory full backend regression was not run as a readiness gate while the global obligations remain open.

## Evidence files

- `focused-r25-global-inventory.txt` — focused R25 test command and result.
- `focused-r9-nine-consumers-carriers.txt` — 315-case real-entry carrier command and result.
- `strict-audit-g01-g02-bounded.txt` — complete strict-audit output (expected exit 1).
- `generator-check.txt` — canonical generator consistency command and exit.
- `checkpoint-runtime-availability.txt` — current runtime-cache availability and retained preflight/freeze reference.
- `preservation-inventory.txt` — bounded read-only stash/cache/database/workbook availability, integrity and isolation disposition.
- `runtime-build-command.txt` and `runtime-build-python312.txt` — supported-runtime build record.
