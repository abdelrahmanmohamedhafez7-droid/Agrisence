# P5 — Component Lifecycle / Dependency Acceptance

- **Read-only validation kit.** No installer, no changes to AgriSense source, registries, model files or project database.
- Verifies prior P4A HF01 evidence, all 292 P2B pinned source hashes and disabled physical adapter.
- Runs accepted full Windows regression and 54 existing release/registry/profile/lifecycle tests plus an independent matrix.
- CRUD and staged activation tests operate on isolated temporary registry/profile copies only.
- Covers active crop deletion/disable guards, hot-swap constraints, bad release plans, explicit confirmation, rollback and fail-closed behavior.
- Does **not** activate any new crop or verify agronomic profile thresholds.
- Does **not** test real/physical actuator writes, the teammates' external Simulator or field-validated sensor units.
- This test closes the existing software lifecycle safety scope only, not the separate production provisioning/deployment certification.
