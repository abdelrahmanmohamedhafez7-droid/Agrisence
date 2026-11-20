# Gate04 M08 — Conditional Decision Fusion (source-first scope)

## Current evidence basis
- M07 full regression: 489 passed, 1 skipped, 1 warning.
- M07 real models: cucumber and tomato PASS, Rule3 `insufficient_data` because `light` missing, Rule4 `blocked_unverified_threshold` and no physical command.
- M07 is only a gated localhost `coordination-preview`, not the complete Unified Workflow engine.

## Planned implementation (NOT installed yet)
1. Inspect actual `api/unified_workflow.py`, `services/decision_fusion.py`, M07 scoped modules, and Rule contracts before editing.
2. Expose an opt-in, versioned `DecisionBundle` that records `executed/skipped/blocked/not_available`, missing inputs, provenance, per-rule evidence and safety precedence; avoid changing established V1 calls silently.
3. Build conditional routing for the 6 journeys: open field / greenhouse × select / recommend / monitor; honor currently available models (cucumber + tomato only).
4. Integrate only requested, available optional branches. Disease/Rule5 advisory cannot start irrigation; Rule4 always enforces its independent guards.
5. Cross-rule conflicts or out-of-scope/old data must report `insufficient_data`/`blocked`, not fabricate recommendations or pretend scientifically verified thresholds.
6. Add tests for isolation, cross-crop data, stale events, optional branches, unverified irrigation, no simulator or device commands.
7. Dry-run preflight on exact M07 file hashes; atomic writes with backup/rollback; regression including real climate model smoke.

## Next after M08 (planned, not yet delivered)
- Egyptian multi-crop Catalog research / profiles / sources / season and units; Rule2 robust ranking, with coverage and verified-vs-draft status.
- Weather current + forecast in all 6 journeys with honest failure status and suitability evidence, no invented scores.
- Simulation-only feedback and bounded loop, unified history/event logs and lifecycle safety.
- Gate05 complete tests; Gate06 contracts for Flutter/Simulation/ESP32; Gate07 frozen Step08 handoff ZIP.

**Not in scope:** Disease Severity, physical pump or fan control, claims of field validation, or treating simulation fixtures as real measurements.
