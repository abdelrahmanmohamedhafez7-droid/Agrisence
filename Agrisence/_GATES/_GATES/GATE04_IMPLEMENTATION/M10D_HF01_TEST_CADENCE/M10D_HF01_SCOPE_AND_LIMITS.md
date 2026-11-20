# M10D HF01 — Test-only, fail-closed cadence repair

- Old M10D Windows: 717 passed, 1 failed, 2 skipped. Only failed test incorrectly expected a full 6-frame snapshot after adding a seventh reading 1 second later.
- Correct behavior: the 5-minute cadence guard restarts buffer; a read-only Lifecycle preview returns HTTP 409 `m10d_six_readings_required` while fewer than 6 valid readings are present.
- New independent synthetic replacement-snapshot test: a valid 6-frame set with a different sequence and changed feature fingerprint yields `snapshot_superseded`, `ack_matches_current_snapshot=False`, `irrigation_authorized=False`.
- Scope: `tests/test_gate04_lifecycle_m10d.py` and `SHA256SUMS.txt` only.
- Production code unchanged. No real simulator, physical actuation, persistent decision history, or new crop activation.
- Windows full regression plus preserved M10D real-model smoke needed before acceptance.
