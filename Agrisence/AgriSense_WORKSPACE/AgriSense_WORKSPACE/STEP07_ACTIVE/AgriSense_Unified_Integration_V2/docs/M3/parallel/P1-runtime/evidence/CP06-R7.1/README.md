# CP06-R7.1 — Cold Stage-Boundary Implementation (`--stop-after C01..C13`)

## Entry & Session Identity

- Execution branch: `arena/f4ef7b58-agrisence` (replacement session; `arena/fc6ee1ee-agrisence` retired preserved).
- Entry commit: `c61b481dfd6c38845c5317644c9b7785c7fda80d` (tree `511e900bf78f6fd0edb85c7dc3ebba526e2557cb`, parent `249cd4a698a706a62ee83fa8f823cf4054ac2a93` verified via authenticated GitHub API).
- Official P1 ref: `refs/heads/parallel/p1-runtime-recovery` (unmodified by executor; Arena writes only to `refs/heads/arena/f4ef7b58-agrisence`).

## Implemented Behavior

- Added optional `--stop-after` argument to `scripts/parallel/p1-runtime/recover_runtime.py` and `Cold.__init__`/`Cold.run` in `scripts/parallel/p1-runtime/cold_recovery.py`.
- Accepts only exact `C01`–`C13` stage identifiers and only `recover` or `resume` with `--cold` (without `--seed-from`, `--zlib-subset`, or `--fail-build`). Invalid/inapplicable combinations raise `Blocked` (exit `20`).
- Preserves default full-run behavior (`--stop-after` omitted) and full `C13` completion requirements (`--stop-after C13` executes all `C01`–`C13` including `C13` validation and returns `COLD_RUNTIME_QUALIFIED`, exit `0`).
- For `C01`–`C12`: executes/revalidates `C01`..selected stage normally in predecessor order, archives prior exact receipt bytes via `receipt_history.py`, durably writes and fsyncs `Cxx.json`, `Cxx.attempt.json`, and the evidence directory (`atomic()` + `fsync_dir()`), stops before the next stage, cleans up scratch, releases directory/evidence locks, and returns `PARTIAL_STOPPED_AFTER_Cxx` (`partial=true`, `stopped_after=Cxx`, `next_stage=C(xx+1)`) with exit code `10`. Never emits `COLD_RUNTIME_QUALIFIED` on partial stops.
- Same-target `resume --cold` revalidates prerequisites from `C01` and enforces `target.json` source/target/contract binding; stage failures propagate as `BLOCKED` (exit `20`) and are never converted into pauses.

## Tested Source Hashes

- `scripts/parallel/p1-runtime/recover_runtime.py`: `13136` bytes, SHA-256 `4241dcf6c0b3b78930ce8cc56bbef01d20d253c2f76e098fa6edcef5b61eafd3`
- `scripts/parallel/p1-runtime/cold_recovery.py`: `35783` bytes, SHA-256 `d8973bd91add0ff34c52bde1e73faf5d6d9b1e219d8fbca001d6ea40782e63a9`
- `scripts/parallel/p1-runtime/receipt_history.py`: `10184` bytes, SHA-256 `5dd18d396de23873984b8ecc242058ce0ac1442939b7f2d4f89ea76b4a4b4dc5`
- `scripts/parallel/p1-runtime/stage_boundary_controls.py`: `20485` bytes, SHA-256 `1a970518049b453457ddbc54fad76b7064edb383b138fd8495b3b3324d0d7814`
- `scripts/parallel/p1-runtime/receipt_history_controls.py`: `13100` bytes, SHA-256 `8508bbdbc4252574f0b7b56d7a1d2d289f673eb920513c1e7384077c9326fff9`
- `scripts/parallel/p1-runtime/cold_controls.py`: `5235` bytes, SHA-256 `db647d59df3d5f08fe66e60b8df4dd27ee36a9026db02c4356612d734b028c37`

## Focused Control Outcomes (All Synthetic, `python3 -B`)

- `stage-boundary-controls.json` (`scripts/parallel/p1-runtime/stage_boundary_controls.py`): **10 passed, 0 failed**, exit `0` (valid C01–C13 selection, invalid stage CLI/driver rejection, non-cold/inapplicable rejection, pause after C03 with C04 unexecuted and exit 10, same-target continuation preserving prior exact receipt bytes, prerequisite non-skipping, changed source/target/contract rejection, stage failure not converted to pause, default full & C13 preservation, fsync durability).
- `receipt-history-controls.json` (`scripts/parallel/p1-runtime/receipt_history_controls.py`): **8 passed, 0 failed**, exit `0`.
- `cold-protocol-controls.json` (`scripts/parallel/p1-runtime/cold_controls.py`): **22 passed, 0 failed**, exit `0`.
- Total: **40 passed, 0 failed**.

## Scope, Limitations & Next Action

- Synthetic stage implementations only; no actual `C01`–`C13` cold recovery/resume, native build, package install, broker execution, or model inference was run.
- Progressive `C08`/`C10` receipts and durable exporter are not implemented here (reserved for R7.2).
- Historical D22 results are not reused; historical R6 raw receipts remain absent; P1-04 remains unadjudicated; P1-05 is not started.
- **Next action:** Independent Central review and fast-forward promotion of R7.1 candidate, followed by **R7.2 progressive evidence** upon separate authorization.
