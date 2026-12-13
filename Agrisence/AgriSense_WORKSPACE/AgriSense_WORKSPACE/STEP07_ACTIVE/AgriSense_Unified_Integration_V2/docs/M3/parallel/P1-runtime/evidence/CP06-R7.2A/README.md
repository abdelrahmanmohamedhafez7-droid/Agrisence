# CP06-R7.2A — Private Progressive Records & C08 Wheel Evidence

## Entry & Session Identity

- Execution branch: `arena/f4ef7b58-agrisence`
- Entry commit: `012200a6c0bb417ddbb81e794d4ed50f5dd589dc` (tree `42e82f98d1fb358597ff17c18fe1a538fa442d41`, parent `c61b481dfd6c38845c5317644c9b7785c7fda80d` verified via authenticated GitHub API).
- Official P1 ref: `refs/heads/parallel/p1-runtime-recovery` (unmodified by executor; Arena writes only to `refs/heads/arena/f4ef7b58-agrisence`).

## Implemented Behavior

- Added `scripts/parallel/p1-runtime/progress_records.py`: reusable fail-closed owner-private progressive record store (`evidence/progress/<STAGE>/<attempt_id>/`) using exclusive non-overwriting `O_CREAT|O_EXCL|O_NOFOLLOW` `0o600`/`0o700` creation, `fsync` on files and directories, and strict verification binding `target.json`, `entry`, `contract`, `stage`, `attempt_id`, monotonic `seq`, `operation`, `status`, and measured SHA-256/byte counts.
- Added optional `observer` hook to `verified_wheels.install_named_wheels()` emitting verified `wheel_archive` and `wheel_install` events (`PASS`/`FAIL`) without altering pins, URLs, digests, `--require-hashes`, `--no-index`, `--no-deps`, `--only-binary`, or the exact LightGBM tag-mismatch policy.
- Updated `cold_recovery.py` (`install_scientific_sequential`, `Cold.pip`, `Cold.packages_live`, `Cold.execute`, `Cold.run`, `validate_c08_install_evidence`): C08 persists archive receipts before install and install receipts bound to archive receipts before advancing across all 122 external wheels; `C08` `REUSE` now requires a prior `PASS` `C08.json` receipt AND complete single-attempt 122-wheel progressive evidence bound to the same `venv_identity` AND passing `packages_live()`, preserving original `INSTALL` evidence bindings while quarantining/rebuilding interrupted attempts.

## Tested Source Hashes

- `scripts/parallel/p1-runtime/progress_records.py`: `14709` bytes, SHA-256 `e89bf3b89729be2588ea8bd76af9e1df9b86125a94f2300f3fa7f04aa1286af8`
- `scripts/parallel/p1-runtime/verified_wheels.py`: `46012` bytes, SHA-256 `4da769cd841aa9698d0435da466fad7c8a3a0a12e8f0cd1bea8114f108375d95`
- `scripts/parallel/p1-runtime/cold_recovery.py`: `47835` bytes, SHA-256 `b0e4559982d270b00f0c43fa07710b4e5e9b56cf0317af8213fef062291789b1`
- `scripts/parallel/p1-runtime/progress_c08_controls.py`: `44093` bytes, SHA-256 `69ff827259fede4c429347e4720955bfcddbdaf8ba43568e6a8789c5b9c4c2f3`
- `scripts/parallel/p1-runtime/wheel_controls.py`: `18203` bytes, SHA-256 `0b8d68e05cb2f2eb591107c7f7a8dcb65eb3aebc11080b66072a168c10136241`
- `scripts/parallel/p1-runtime/cold_wheel_path_controls.py`: `8471` bytes, SHA-256 `fdc2e6b7fdf3f1ba1f23926f814a10eafdd662705aafe5006560ffb63a9b7758`
- `scripts/parallel/p1-runtime/receipt_history_controls.py`: `13100` bytes, SHA-256 `8508bbdbc4252574f0b7b56d7a1d2d289f673eb920513c1e7384077c9326fff9`
- `scripts/parallel/p1-runtime/stage_boundary_controls.py`: `20485` bytes, SHA-256 `1a970518049b453457ddbc54fad76b7064edb383b138fd8495b3b3324d0d7814`
- `scripts/parallel/p1-runtime/cold_controls.py`: `5235` bytes, SHA-256 `db647d59df3d5f08fe66e60b8df4dd27ee36a9026db02c4356612d734b028c37`
- `scripts/parallel/p1-runtime/recovery_controls.py`: `2214` bytes, SHA-256 `132e9bfbdb4c86f83495c8ab727215fe42d10dcc505013d20721d1afd79d3eea`

## Focused Control Outcomes (All Synthetic, `python3 -B`)

- `progress-c08-controls.json` (`scripts/parallel/p1-runtime/progress_c08_controls.py`): **15 passed, 0 failed**, exit `0`.
- `wheel-controls.json` (`scripts/parallel/p1-runtime/wheel_controls.py`): **35 passed, 0 failed**, exit `0`.
- `cold-wheel-path-controls.json` (`scripts/parallel/p1-runtime/cold_wheel_path_controls.py`): **4 passed, 0 failed**, exit `0`.
- `receipt-history-controls.json` (`scripts/parallel/p1-runtime/receipt_history_controls.py`): **8 passed, 0 failed**, exit `0`.
- `stage-boundary-controls.json` (`scripts/parallel/p1-runtime/stage_boundary_controls.py`): **10 passed, 0 failed**, exit `0`.
- `cold-protocol-controls.json` (`scripts/parallel/p1-runtime/cold_controls.py`): **22 passed, 0 failed**, exit `0`.
- `recovery-controls.json` (`scripts/parallel/p1-runtime/recovery_controls.py`): **10 passed, 0 failed**, exit `0`.
- Total across all 7 suites: **104 passed, 0 failed**.

## Scope & Limitations

- Synthetic disposable-scratch controls only; no actual `C01`–`C13` cold recovery/resume, native build, actual package installation, archive downloads, live broker startup, or model inference ran.
- R7.2B progressive C10 broker/Paho evidence and R7.3 exporter are not yet implemented in this R7.2A micro-checkpoint.
- Historical R6 raw receipts remain absent; P1-04 remains unadjudicated; P1-05 is not started.
