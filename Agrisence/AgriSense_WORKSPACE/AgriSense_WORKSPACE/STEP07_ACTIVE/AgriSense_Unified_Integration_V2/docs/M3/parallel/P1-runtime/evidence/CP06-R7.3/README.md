# CP06-R7.3 — Durable Evidence Export and Final Execution Readiness

- **Entry Commit (verified via GitHub API, both refs matching):** `d9396e75f42a890641e8f74d7393b5de193647ed` (tree `e252346334c7deb1e5518d9b56dd8b597dc44b17`, parent `41ecfb2507c0bdf71d76b01634b39b5f017ee697`)
- **Disposition:** Synthetic causal controls and read-only preflight/ancestry gates only (`67/67 PASS`). No actual cold recovery/resume, native build, package install, broker build/start, or model inference ran.

## Key Artifacts

- `post-idle-reentry.json`: environment reentry & 300-file / 298-entry manifest validation.
- `c01-ancestry-verification.json`: read-only `git fetch --deepen=7 origin refs/heads/arena/f4ef7b58-agrisence`, local `0f04da11...` commit/ancestry verification (`exit 0`), and protected-source `git diff` verification (`exit 0`).
- `resource-preflight.json`: fresh host/CPU/RAM/cgroup/disk/inode/ABI/build-tool measurements.
- `immutable-execution-pin.json`: detached read-only execution checkout workflow + synthetic demonstration (`15_immutable_execution_pin_unchanged`).
- `R7-EXECUTION-PACKET.md` & `R7-EXECUTION-PACKET.json`: finite `R7-A`..`R7-F` execution packet using `--stop-after`.
- `tested-source-hashes.json` & control results: `export_evidence_controls.py` **17/17 PASS**, `stage_boundary_controls.py` **10/10 PASS**, `receipt_history_controls.py` **8/8 PASS**, `cold_controls.py` **22/22 PASS**, `recovery_controls.py` **10/10 PASS** (**67 passed, 0 failed**).
