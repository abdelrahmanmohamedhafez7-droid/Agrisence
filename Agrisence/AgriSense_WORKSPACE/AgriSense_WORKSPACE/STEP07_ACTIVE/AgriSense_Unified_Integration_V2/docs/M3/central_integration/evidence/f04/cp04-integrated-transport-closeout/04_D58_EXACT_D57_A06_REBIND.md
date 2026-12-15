# D58-A Exact D57 Runtime Rebinding (`F04_D58_D57_EXACT_RUNTIME_REBIND_01`)

**Entry binding acceptance increment — executed strictly under Central decision `F04_D58_D57_EXACT_RUNTIME_REBIND_01` (`EXACT_D57_REPLACEMENT_RUNTIME_ONLY`).**

## 1. Mandatory Live Verification Before Binding Update
All 12 live verification preconditions passed before modifying `tests/f04_a06_binding.py`:
- `WORKSPACE_SURVIVAL=SURVIVED` (`/home/user/Agrisence` `HEAD=a3d19838...` untouched; clean isolated worktree at `5994e9d5cc13041b68cce8dbf3700f0d86bc3ff8`).
- `RUNTIME_SURVIVAL=SURVIVED` (`/home/user/p1-runtime-d57`, `/home/user/p1-broker-d57`, `/home/user/p1-evidence-d57` live, `0700`, non-symlink).
- Executing interpreter `/home/user/p1-runtime-d57/venv/bin/python` -> `/home/user/p1-runtime-d57/python312/bin/python3.12` (`sys.prefix`, `sys.base_prefix` verified).
- Full `export-manifest.json` (`373,628` bytes, SHA-256 `f26a8eda90e8073cf5b523a419a400b37c60815c9924fbe8575f4c4280d39f98`): all `1,052` payload sizes & SHA-256s verified; exact `1,054`-file export set verified.
- `export-verification.json` (`c0f9557e58be7f77d779f5101fa60e2dea24fff57fb3586c6f8abe742f8b6758`), `target.json` (`02ec91f69488f3cdce39dea5efc27ee92e0f69fd455643fbebb245421c7cd3be`), `campaign-summary.json` (`b6519905582edf7b504ab414e236d09f857a4dc013d25030a2d1d201f7854b36`), `stages/C09.json` (`a06e58887feee215ba384edf43c477e095686c20ed87d395d696156920e7564d`), `stages/C13.json` (`e531bf3d7d6592c9250b525f5f27c011cb47af9ac0f57e15a35dd52e7a1aeb2f`), all `C01–C13` `PASS`.
- Live versions: CPython `3.12.12` (`b97e7d787f7a2cfa307918be813b167847712a8d1d2331221791bb3193010335`), SQLite `3.50.4`, OpenSSL `3.0.20`, zlib `1.3.1`, Mosquitto `2.0.23` (`445c7a55c0024fc2db76cb81d38e83f6f879c1c103dfafb883d64395730d3c04`), `libmosquitto.so.1` (`cf1bcae7cefab812dc8a4ab5437a44066e83f4900668922dc3f30398866ccaa1`), `f04_identity_forward.so` (`71ea58d1d654970cf73733853a4306b63ecf9ef4c319d7f0a4a3163e4d052132`), Paho MQTT `2.1.0` (`client.py` SHA-256 `5a3f0f73b344541828586a90f79a6beecb8e4396d8b81064bc2920c1a853618a`).
- Loaded native libraries verified via `/proc/self/maps` and all `C09` native hashes verified.
- Full C13 fingerprint recomputed live: `f6b3cdf783e4d764e65c68bdb23c9d4f4c755d88cfd5f47492a5a1706c152ee6`.

## 2. Exact Test-Harness Amendment
- Prior `tests/f04_a06_binding.py` verified at blob `ffc9c0335d8bff6150e84abfbe6c0316bf571ffc`.
- Updated `tests/f04_a06_binding.py` -> blob `a0ddc6071c9699fd7a40af7a65571ca4c92dc2f8` with exact D57 values only; all negative discriminators (`N01–N08`), strict checks, and symlink boundaries preserved unchanged.
- Zero production source edits (`iot/`, `services/`, `rules/`, `scripts/`).

## 3. A06 Qualification Result
- Command: `PYTHONPATH=/home/user/p1-broker-d57/client/lib/python3.12/site-packages F04_MOSQUITTO=/home/user/p1-broker-d57/mosquitto-2.0.23/src/mosquitto F04_PLUGIN_DIR=/home/user/p1-broker-d57 /home/user/p1-runtime-d57/venv/bin/python -B -m pytest tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one tests/test_f04_d40_a06_binding.py --junitxml=.../junit-d58-a06-rebind-verified.xml -v`
- Result: **`10 passed, 0 failed, 0 errors, 0 skipped`** (`47.48s`).
- Receipt: `junit-d58-a06-rebind-verified.xml`.
