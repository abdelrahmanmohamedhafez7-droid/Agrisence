# M11C — Scoped Advisory Decision History

**Dependency:** accepted M11B; the installer validates SHA256 for 42 protected source files and acceptance evidence before it writes.

## Implementation

- Existing modified: `api/app.py` (router registration only).
- New: `api/scoped_decision_history_m11c.py`, `services/decision_history_m11c.py`, `tests/test_gate04_decision_history_m11c.py`.
- No modifications to V1 API, Rule1–Rule5, AI weights, crop profiles/catalog, weather, IoT adapter, or legacy history databases.
- Immutable event id per five-part scope; idempotent for equal summary, 409 on changed payload. Limits: 10,000 total, 128 per scope, 50 query rows.
- Caller cannot post fabricated DecisionBundle. Local guarded API creates M11A or M11B bundle once from original request, projects a strict status-only summary, persists separately using SQLite with `finally: conn.close()`.
- Only `farm_id, plot_id, crop_id, device_id, session_id`, event id, interface/schema, environment/scenario, non-agronomic status codes, issue/missing/conflict codes, and checksum are stored. No images, model class predictions, treatment guides, soil/weather values, coordinates, commands or ACK tokens.
- Default OFF, loopback only, no auto-write. Audit is neither an authorization nor a field-validated agronomic history.
- No real disease model weights are exercised in the smoke tests; existing climate model chain and M11B mocked-disease integration are preserved.

## Acceptance

Expected full Windows regression count: 855 passed / 2 skipped (817 baseline + 38 new test cases; the local partial source runs 36 and skips two full-runtime HTTP tests). Preserve previous checks and verify temporary database is deletable on Windows.
