# GC-S15 CP03 — final affected native campaign

| selection | command (all with `-B`, `-p no:cacheprovider`, qualified interpreter) | result | JUnit |
| --- | --- | --- | --- |
| affected G01 campaign | `pytest tests/g01 -q` | **341 passed / 0 failed / 0 errors / 0 skipped** | `junit-g01-native.xml` |
| A06 mandatory guard | `pytest tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one tests/test_f04_d40_a06_binding.py -q` | **10 passed / 0 / 0 / 0** | `junit-a06-native.xml` |
| B07_R14 | `pytest tests/test_f03_b07_matrix.py -q` | **17 passed** | `junit-b07-native.xml` |
| operational ingress | `pytest tests/g01/test_operational_gateway_g01.py -q` | **7 passed / 0 / 0 / 0** | `../s15-cp01/junit-operational-native.xml` |
| D50/D52 corrected | see `../s15-cp02/README.md` | **15 passed / 0 / 0 / 0** | `../s15-cp02/junit-d50-d52-corrected.xml` |

Broker-configured throughout (`F04_MOSQUITTO`, `F04_PLUGIN_DIR`, approved broker-client
`PYTHONPATH`); the eight G01 controls that skip without a broker now execute, so this
campaign has **no skips at all**.

F04 consumers affected by the `Gateway.ingest` change were re-run as described in
`LEDGER.md` §6: 86 + 106 + 25 passed, no failures. Unrelated historical full-tree campaigns
were not repeated.

Runtime fingerprint after every run: 73,340 entries /
`53f551c5b8673a3fa3c2aea95e6089912c1af8853985277fa2f3f12b467bba35` — identical to entry.

The requirement ledger, the A6 disposition and the return terms are in `LEDGER.md`.
