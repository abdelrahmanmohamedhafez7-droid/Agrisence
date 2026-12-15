# D52-A Exact D51 Runtime Rebinding (`F04_D52_D51_EXACT_RUNTIME_REBIND_01`)

**Entry binding acceptance increment only — not final integrated A06, not CP03 acceptance.**

Executed strictly under Central decision `F04_D52_D51_EXACT_RUNTIME_REBIND_01` (`AUTHORIZE_EXACT_D51_A06_REPLACEMENT_BINDING`) on execution branch `arena/803721a2-agrisence` (base `8d8058072783fb1366a0cb1146918b76512f4dd9`).

## Entry Verification
- `WORKSPACE_SURVIVAL=SURVIVED`, `RUNTIME_SURVIVAL=SURVIVED` (`/home/user/p1-runtime-d51` and `/home/user/p1-broker-d51` live and verified byte-identical to the authorized D51 tuple).
- Base execution HEAD/tree/parent verified locally and via authenticated GitHub API (`8d8058072783fb1366a0cb1146918b76512f4dd9` / `fda24f83430c1e0ff326a4017cfedd2457335b65` / `837c2060fb1e10e2e236b095defe150090b3d745`); Central branch untouched at `3649cc69e16ecd49d80ca08a0bf806738a1f888f`.
- Frozen `iot/f01_contracts.py` unchanged (`33b3d6330de56f6df14e97790a25e30c21a0f45f`); old `tests/f04_a06_binding.py` confirmed at blob `17299ee0ba94d58c93e701c94306793beeb8b4dd` prior to edit; `d39-p1-r7f-export/` (`1120` tracked files), prior receipts, and all `22/22` preserved unactivated D48 sender candidate files untouched.

## Authorized Change
- `tests/f04_a06_binding.py` -> blob `ea737f1f790d1278b4884ed91713f9c62971d026` (SHA256 `f7ac05f993c42843330e732939e326eaedef30d9481ad311b8a00d05330329d2`).
- Replaced only the exact Central-authorized D51 tuple values (`RUNTIME`, `BROKER`, `EVIDENCE_RELATIVE`, `MANIFEST_BYTES=373628`, `MANIFEST_SHA`, `run_id=r7-export-20261215T084804Z-da42932d`, `file_count=1052`, `export-verification.json`, `campaign-summary.json`, `target.json`, `stages/C09.json`, `stages/C13.json`, `FINGERPRINT`, `BROKER_SHA`, `PLUGIN_SHA`, `PAHO_SHA`). All existing predicates, native binary checks (including `python312/bin/python3.12` via C09), executing-interpreter checks, complete manifest coverage, and live C13 calculation are preserved unchanged. No environment variable bypass or arbitrary target acceptance was added.
- Zero changes required in `tests/test_f04_d40_a06_binding.py`.

## Qualification Result
- Receipt: `junit-d52a-a06-rebind-verified.xml` — blob `0bf5e144c4a63870af7371b3f2eb8fb878135430` (SHA256 `e116a34650cf01475088c6a2f3c20c5717b2d79652712e893da2ee4ac7d4f4bc`).
- Command executed on `/home/user/p1-runtime-d51/venv/bin/python` (CPython `3.12.12`, SQLite `3.50.4`, OpenSSL `3.0.20`, zlib `1.3.1`, Mosquitto `2.0.23`, Paho MQTT `2.1.0`):
  - `tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one`: **PASSED**
  - `tests/test_f04_d40_a06_binding.py` (`N01`–`N08`, 9 items): **9 PASSED**
- `A06_RUNTIME_IDENTITY=PASS`, `A06_NEGATIVE_CONTROLS=PASS`, `A06_SKIPS=0` (`10 passed in 46.25s`).
