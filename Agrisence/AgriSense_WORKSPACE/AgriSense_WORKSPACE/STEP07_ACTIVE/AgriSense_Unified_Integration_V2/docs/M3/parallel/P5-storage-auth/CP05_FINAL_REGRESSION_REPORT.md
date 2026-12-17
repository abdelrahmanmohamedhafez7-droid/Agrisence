# CP05 final regression — PARTIAL, external governing checks unresolved

Frozen executable `35667a14965daa19f6edab97628c30f23ca0929c`, tree
`df935acc37e06e5e318af6f7803959d6647a711c`, parent
`385631256ffc6619db97cdff6c5d3d217c6c8eef`. Runtime and package identities:
`evidence/CP05/00_identity.txt`; CPython 3.11.2, SQLite 3.40.1, pytest 9.2.0;
not the P1 or any qualified production runtime.

* Full P5 collection: 326 (`01_collection.txt`); full P5 lane: 326 passed,
  no failures or skips (`02_lane_test.txt`, `02_lane_junit.xml`).
* CP01, CP02, CP03, CP04 runners each exit 0 / ok=true (`03_cp01.json` through
  `06_cp04.json`, command receipts below). CP02 causal 3/3, CP03 9/9,
  CP04 7/7 detected/restored. CP04 backup controls 7/7 and history 8/8.
* Finite freshness and previous correction causal campaigns each 2/2
  detected/restored: `09_freshness_causal.json`, `10_correction_causal.json`.
* Nine focused governing suites: 266 passed, one warning (`07_governing.txt`,
  `07_governing_junit.xml`).
* Known vent initialization regression: one failed, same pump-table assertion
  as retained CP04 historical raw evidence (`08_vent_regression.txt`,
  `evidence/CP04/13_preexisting_vent_regression_receipt.txt`); source blobs
  `services/persistence.py` 18cba2a37597fe061242392793b1277768287f76 and test
  77b07b2552b9c62ceeae3be6d3035e18d3c03eeb unchanged since initial base.
* Additional applicable F04/A5/A6 suites: **12 passed, 2 failed, 3 skipped**
  (`11_a6_governing.txt`, JUnit). `iot/f03_wire.py` actual blob
  `254a0a96407add4b077b06fe4e01ca8cff20b621` differs from test prefix
  `da9f8d5b`; `iot/f03_connected.py` blob
  `f798df56b311815eeddd4a3c3aa6cff5f18fd0ab` differs from prefix `19ea616c`.
  Both blobs and the pin test blob `53221ab689f8592ca15ebf88b88e1fa9e6bebd85`
  are identical at initial base, blocked entry and frozen executable. Three
  A6 broker probes skipped because mosquitto source for the forwarding plugin
  was unavailable. No native rebuild was authorized. These are not P5 passes.
* A6_INT_01 remains OPEN_BLOCKING_APPLICABLE_REUSE;
  B23_SPECIFIC_NEGATIVE_CAUSE remains NOT_ESTABLISHED; no global A5/A6 closure.

Commands from ACTIVE_ROOT, `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.` with
`/tmp/p5venv/bin/python`: `-m pytest --collect-only -q tests/parallel/p5_storage_auth`;
`-m pytest -q tests/parallel/p5_storage_auth --junitxml=.../02_lane_junit.xml`;
`-B scripts/parallel/p5_storage_auth/run_cp0N.py --repo-root /home/user/Agrisence
--output .../0N.json` for N=1..4 (actual paths use indices 03..06); governing
and vent node IDs in their raw receipts. No historical counts are added.

No integrated or production approval. CP05 bounded acceptance is not claimed
while governing applicability is unresolved; General Central must resolve
or classify A5 pin drift and provide approved broker prerequisites.

The initial focused test setup failure raw stdout was not retained; its actual reason and the successful retry are recorded in CHECKPOINT_RESUME.md. The failed causal attempt raw output is retained as `evidence/CP04-correction/R1/04_causal.txt`. Complete command/exit receipt: `evidence/CP05/13_commands_and_exits.txt`.
