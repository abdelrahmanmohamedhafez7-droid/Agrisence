# G5C HF01 — Scope and limitations

Root cause: original `G5C_RUN_WINDOWS.py` called `python -m pytest tests -q -p no:cacheprovider` but the P5 accepted full regression called `pytest tests tests_disease`; original `812 passed, 1 skipped` vs `897 passed, 2 skipped` is a test discovery scope mismatch. It is not 85 failed tests.

HF01 verifies pinned 292 source hashes, original G5C evidence and full 17-case I/O archive SHA256, P5 accepted full regression evidence, re-runs only the omitted suite and the correct complete regression in isolated temporary databases. Original G5C output/evidence remain untouched. No new production code or model weights are installed.

The original G5C run still bears its original `NEEDS_REVIEW` status; successful HF01 is a **supplemental reconciliation evidence**, not a rewrite of historical evidence. Software safety contract only; not external simulator, real sensors, live weather, field agronomic acceptance, AI model correctness, or Gate05 closure. Gate06 and Gate07 remain unauthorized until explicit user review/approval.
