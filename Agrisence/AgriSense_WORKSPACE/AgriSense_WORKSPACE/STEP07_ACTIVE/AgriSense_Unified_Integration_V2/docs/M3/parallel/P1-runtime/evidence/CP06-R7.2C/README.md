# CP06-R7.2C — Post-Idle Reentry, C08/C10 Identity & Size Closure, and Command Output Classification

- **Entry Commit (verified via GitHub API):** `41ecfb2507c0bdf71d76b01634b39b5f017ee697` (tree `89aaffd909eafb79b380bf42026539d32e1fc59a`, parent `be7aa48d9480891b1a51bfe4093eb2467d2b2832`) on `arena/f4ef7b58-agrisence`
- **Official Branch Snapshot:** `parallel/p1-runtime-recovery` at `012200a6c0bb417ddbb81e794d4ed50f5dd589dc`
- **Disposition:** Synthetic causal controls only (`125/125 PASS`). No actual cold recovery/resume, native build, package install, broker build/start, or model inference ran; `R7.3` remains unimplemented.

## Summary of Closures

1. **Post-Idle Reentry & Resource Preflight:** Recorded in `post-idle-reentry.json` and `resource-preflight.json`.
2. **C08 Actual Environment Identity (`cold_recovery.py`):** `measure_env_content_identity()` binds interpreter SHA-256/bytes and full `venv` file/symlink contents (`exclusions=[]`), runs full `validate_c08_install_evidence()` before returning initial `INSTALL` success, and remeasures on `REUSE`.
3. **C10 Actual Size & Identity (`cold_recovery.py`):** `c10_live_identity()` and `validate_c10_build_evidence()` bind exact measured Mosquitto archive, `libmosquitto.so.1`, `mosquitto`, `f04_identity_forward.so` bytes/SHA-256s, immutable `f04_identity_forward.c` source bytes/SHA-256/blob, `locked_paho_candidate()` provenance/expected bytes, and isolated `client` venv content identity before initial `BUILD` return and on `REUSE`.
4. **Exact Command Output Classification (`cold_recovery.py`, `verified_wheels.py`):** `Cold._exec_subprocess()` computes `raw_output_bytes` and `raw_output_sha256` from complete original bytes and classifies `tail_truncated`, `preview_truncated_8mib`, `decoded_with_replacement`, and `redacted` across `argv`/`tail` without persisting secrets.

## Focused Synthetic Controls (`python3 -B`)

| Suite | File | Result |
| --- | --- | --- |
| `progress_c08_controls.py` | `progress-c08-controls.json` | 18/18 PASS |
| `progress_c10_controls.py` | `progress-c10-controls.json` | 14/14 PASS |
| `command_output_controls.py` | `command-output-controls.json` | 4/4 PASS |
| `cold_wheel_path_controls.py` | `cold-wheel-path-controls.json` | 4/4 PASS |
| `wheel_controls.py` | `wheel-controls.json` | 35/35 PASS |
| `receipt_history_controls.py` | `receipt-history-controls.json` | 8/8 PASS |
| `stage_boundary_controls.py` | `stage-boundary-controls.json` | 10/10 PASS |
| `cold_controls.py` | `cold-protocol-controls.json` | 22/22 PASS |
| `recovery_controls.py` | `recovery-controls.json` | 10/10 PASS |
