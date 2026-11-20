# P4A HF01 scope / safety

Root cause: the SHA-pinned `P4A_SOFTWARE_LOOP_VERIFY.py` references missing `P4A_SIMULATION_SOFTWARE_LOOP_TESTS.py`; ZIP contains `P4A_SOFTWARE_LOOP_TESTS.py` (original SHA256 `25d6557f8acc839169584e7f7f75d66f7cfa00cf8db604c6f9fa1d78075589b5`).

This kit SHA-pins both original test and verifier, validates previous FAIL evidence for the precise file-not-found condition, and changes one filename literal *in memory* when executing the verifier. `__file__` resolves to the original kit; original check_kit() still checks original checksums. A fresh HF01 evidence file replaces no prior audit record. No software/model updates, production bridge, data calibration, field approvals, hardware commands, or real feedback simulator are performed. P4A not accepted until 26 non-skipped tests pass on Windows.
