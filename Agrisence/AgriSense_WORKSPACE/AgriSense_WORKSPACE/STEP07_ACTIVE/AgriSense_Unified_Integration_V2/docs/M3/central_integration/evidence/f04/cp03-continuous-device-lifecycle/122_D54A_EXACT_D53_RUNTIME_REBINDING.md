# D54-A Exact D53 Runtime Rebinding (`F04_D54_D53_EXACT_RUNTIME_REBIND_01`)

**Entry binding acceptance increment only — not final integrated A06, not CP03 acceptance.**

Executed strictly under Central decision `F04_D54_D53_EXACT_RUNTIME_REBIND_01` (`CONDITIONAL_EXACT_REPLACEMENT_BINDING`) on execution branch `arena/803721a2-agrisence` (base `c60d3eecf690b6b9775eb4aa3c6a9bd0009cd3a5`).

## Entry & Precondition Verification (All 7 Verified Before Edit)
- `WORKSPACE_SURVIVAL=SURVIVED`, `RUNTIME_SURVIVAL=SURVIVED` (`/home/user/p1-runtime-d53` and `/home/user/p1-broker-d53` live, `0700`, non-symlink).
- Base execution HEAD/tree/parent verified locally and on origin (`c60d3eecf690b6b9775eb4aa3c6a9bd0009cd3a5` / `ecd623f49c1b131eab0c1888b801da488dd21589` / `90246413fd1697c2996300b49fad0ae4a7b979f3`); Central (`3649cc69e16ecd49d80ca08a0bf806738a1f888f`) and `main` (`d80f903eb4d980c8e21d64447c31fc904f860a86`) untouched.
- D53 tested subtree identity verified: intermediate tree `549bc7399e5e1900f0cfb83898d8d9555724fa03` survived locally with identical `iot` (`bf93b652bd30f1feca97b41a2617be88ced7e34d`) and `tests` (`18ad3aff236fdceac7cda8ba0895dfe9aa94edd2`) subtrees and zero diffs outside the evidence directory.
- Verified all 800 `d53-p1-r7f-export/export-manifest.json` payloads (exact byte lengths + SHA-256) and exact 802-file coverage (`export-manifest.json` 273599 B / `21ebe8de...`, `export-verification.json` 170 B / `9ececbe0...`, `target.json` 222 B / `e9a7e9af...`, `campaign-summary.json` `6cef8987...`, `C09.json` `30622926...`, `C13.json` `0aca5cb8...`), `C01–C13` all `PASS`, `campaign_disposition=FULL_COLD_RUNTIME_QUALIFIED`, `run_id=r7-export-20261215T132340Z-a6a3d870`.
- Verified executing interpreter (`3.12.12`, `7b58efe1...`), native libs (`SQLite 3.50.4`, `OpenSSL 3.0.20`, `zlib 1.3.1`), broker (`2.0.23`, `690c9f2f...`), `libmosquitto.so.1` (`ae68e8d6...`), plugin (`a97bdb8b...`), Paho (`2.1.0`, `5a3f0f73...`), and live C13 composite fingerprint (`0466936d35c655b89dbc41751f294d8ca5741742b0db994977690b366863b449`).
- Protected blobs unchanged (`F01=33b3d633...`, `D52_RECOVERY=9d115738...`, `D52_F02=6a827354...`, `D52_F03=63bf999b...`); prior `tests/f04_a06_binding.py` confirmed at `ea737f1f790d1278b4884ed91713f9c62971d026`; D53 mismatch receipt `junit-d53-entry-a06-honest-mismatch.xml` preserved untouched.

## Authorized Change
- `tests/f04_a06_binding.py` -> blob `ffc9c0335d8bff6150e84abfbe6c0316bf571ffc` (SHA-256 `703ffae9dcc2e35fc5e26eeec8e42604eeb03663b1006d44b5c7d3722ce3c867`).
- Updated ONLY the exact Central-authorized D53 binding tuple (`RUNTIME`, `BROKER`, `EVIDENCE_RELATIVE`, `MANIFEST_BYTES=273599`, `MANIFEST_SHA`, `run_id=r7-export-20261215T132340Z-a6a3d870`, `file_count=800`, `export-verification.json`, `campaign-summary.json`, `target.json`, `stages/C09.json`, `stages/C13.json`, `FINGERPRINT`, `BROKER_SHA`, `PLUGIN_SHA`, `PAHO_SHA`). All existing predicates preserved without weakening. Zero changes in `tests/test_f04_d40_a06_binding.py`.

## Qualification Result
- Receipt: `junit-d54a-a06-rebind-verified.xml` — blob `9a10ed3d64229886be65cf4a1a0d053864b131af` (SHA-256 `415bc3b3749a67dd991255aa43df444cb58f355d1ff286487c83d0ea72e2d50c`).
- `tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one`: **PASSED**
- `tests/test_f04_d40_a06_binding.py` (`N01`–`N08`, 9 items): **9 PASSED**
- `A06_ENTRY_POSITIVE=PASS`, `A06_NEGATIVE_CONTROLS=9_PASS`, `A06_TOTAL=10_PASS`, `A06_SKIPS=0` (`10 passed in 48.99s`).
