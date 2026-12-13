# CP06-R7.2B — Progressive C10 Mosquitto, Plugin & Paho Evidence

## Entry & Session Identity

- Execution branch: `arena/f4ef7b58-agrisence`
- Entry commit (R7.2A): `be7aa48d9480891b1a51bfe4093eb2467d2b2832` (tree `23f3f67b4cd9e891c5b4e5c7691d45e40e770a1c`, parent `012200a6c0bb417ddbb81e794d4ed50f5dd589dc` verified via authenticated GitHub API).
- Official P1 ref: `refs/heads/parallel/p1-runtime-recovery` (unmodified by executor; Arena writes only to `refs/heads/arena/f4ef7b58-agrisence`).

## Implemented Behavior

- Reused `scripts/parallel/p1-runtime/progress_records.py` in `cold_recovery.py` (`build_broker`, `Cold.execute('C10', ...)`, `validate_c10_build_evidence`) to record 10 ordered progressive C10 records under `evidence/progress/C10/<attempt_id>/`: `c10_mosquitto_archive` (annotated tag/peeled commit + archive SHA-256/bytes), `c10_mosquitto_extract`, `c10_mosquitto_build_lib` (`libmosquitto.so.1` SHA-256/bytes), `c10_mosquitto_build_src` (`mosquitto` SHA-256/bytes), `c10_plugin_source_check` (immutable `plugin_source_blob`), `c10_plugin_build` (`f04_identity_forward.so` SHA-256/bytes), `c10_client_venv`, `c10_paho_wheel_archive`, `c10_paho_wheel_install` (bound to Paho archive receipt), and `c10_final_validation` (`broker_live()` binaries + scientific venv excludes Paho).
- Prohibited unqualified C10 `REUSE` without a valid prior `PASS` `C10.json` receipt, complete single-attempt 10-record progressive evidence matching live binaries, and passing `broker_live()` + Mosquitto archive SHA-256 check; interrupted/failed attempts quarantine outputs and rebuild cleanly.
- `docs/M3/parallel/P1-runtime/evidence/CP06-R7.2A/` was left untouched.

## Tested Source Hashes

- `scripts/parallel/p1-runtime/progress_records.py`: `14709` bytes, SHA-256 `e89bf3b89729be2588ea8bd76af9e1df9b86125a94f2300f3fa7f04aa1286af8`
- `scripts/parallel/p1-runtime/cold_recovery.py`: `66737` bytes, SHA-256 `2543f237e483ae8411ce7a1bc3d7be60c3971c4dbf78f333d41f2461e9d8aa71`
- `scripts/parallel/p1-runtime/progress_c10_controls.py`: `26627` bytes, SHA-256 `694903e03f236b1ce1c47be14f2a68fdfd0645adc45a7a6ccc565dae2fb929d4`
- `scripts/parallel/p1-runtime/progress_c08_controls.py`: `44093` bytes, SHA-256 `69ff827259fede4c429347e4720955bfcddbdaf8ba43568e6a8789c5b9c4c2f3`
- `scripts/parallel/p1-runtime/cold_wheel_path_controls.py`: `8471` bytes, SHA-256 `fdc2e6b7fdf3f1ba1f23926f814a10eafdd662705aafe5006560ffb63a9b7758`
- `scripts/parallel/p1-runtime/receipt_history_controls.py`: `13100` bytes, SHA-256 `8508bbdbc4252574f0b7b56d7a1d2d289f673eb920513c1e7384077c9326fff9`
- `scripts/parallel/p1-runtime/stage_boundary_controls.py`: `20485` bytes, SHA-256 `1a970518049b453457ddbc54fad76b7064edb383b138fd8495b3b3324d0d7814`
- `scripts/parallel/p1-runtime/cold_controls.py`: `5235` bytes, SHA-256 `db647d59df3d5f08fe66e60b8df4dd27ee36a9026db02c4356612d734b028c37`
- `scripts/parallel/p1-runtime/recovery_controls.py`: `2214` bytes, SHA-256 `132e9bfbdb4c86f83495c8ab727215fe42d10dcc505013d20721d1afd79d3eea`

## Focused Control Outcomes (All Synthetic, `python3 -B`)

- `progress-c10-controls.json` (`scripts/parallel/p1-runtime/progress_c10_controls.py`): **10 passed, 0 failed**, exit `0`.
- `progress-c08-controls.json` (`scripts/parallel/p1-runtime/progress_c08_controls.py`): **15 passed, 0 failed**, exit `0`.
- `cold-wheel-path-controls.json` (`scripts/parallel/p1-runtime/cold_wheel_path_controls.py`): **4 passed, 0 failed**, exit `0`.
- `receipt-history-controls.json` (`scripts/parallel/p1-runtime/receipt_history_controls.py`): **8 passed, 0 failed**, exit `0`.
- `stage-boundary-controls.json` (`scripts/parallel/p1-runtime/stage_boundary_controls.py`): **10 passed, 0 failed**, exit `0`.
- `cold-protocol-controls.json` (`scripts/parallel/p1-runtime/cold_controls.py`): **22 passed, 0 failed**, exit `0`.
- `recovery-controls.json` (`scripts/parallel/p1-runtime/recovery_controls.py`): **10 passed, 0 failed**, exit `0`.
- Total across all 7 R7.2B suites: **79 passed, 0 failed**.

## Scope & Limitations

- Synthetic disposable-scratch controls only; no actual `C01`–`C13` cold recovery/resume, native build, actual package installation, Mosquitto build/startup, or model inference ran.
- R7.3 (durable exporter/resume packaging) is not started.
