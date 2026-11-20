# AgriSense — G5C HF01 Regression Reconciliation (Windows)

- Result: **PASS**
- Original G5C I/O: **17/17 PASS**, not rerun or overwritten.
- Original G5C regression: **812 passed, 1 skipped** from `pytest tests -q`.
- P5 accepted full regression: **897 passed, 2 skipped** from `pytest tests tests_disease`.
- Omitted `tests_disease`: **85 passed, 1 skipped**.
- Corrected full regression: **897 passed, 2 skipped**, exit 0.
- Source unchanged: True; project DB unchanged: True.
- Original evidence/ZIP preserved: True.
- Skipped tests: ['SKIPPED [1] tests\\test_gate04_scoped_history_m10a.py:180: symlink unavailable', 'SKIPPED [1] tests_disease\\test_integration_contracts.py:181: Ultralytics installed; test the full cucumber model separately'].

**Limitation:** PASS here reconciles a test collection omission only. It does not repair G5B Trace or Top-3, approve disease labels, validate agriculture, or close Gate05. No Gate06/07 authorization.
