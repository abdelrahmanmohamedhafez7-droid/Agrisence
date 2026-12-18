# S07-CP02 — authorized exact A06 rebind, 10/10 actual

Procedure: `29_D60_R4A_EXACT_A06_REBIND.md`, authorization
`GC_S02_CONDITIONAL_EXACT_A06_REBIND_01`, decision
`GC_S07_G01_INTEGRATION_QUALIFICATION_01`.

## Amendment (minimum literals only, all refusal predicates preserved)

`tests/f04_a06_binding.py`: `RUNTIME`, `BROKER`, `EVIDENCE_RELATIVE`,
`MANIFEST_SHA`, `FINGERPRINT`, `BROKER_SHA`, `PLUGIN_SHA`, and inside
`verified_export()` the manifest byte length, `run_id`, `file_count` and the five
pinned digests (`export-verification`, `campaign-summary`, `target`, `C09`,
`C13`). `PAHO_SHA` is unchanged because the client package is unchanged.

Unchanged: `require_target` (symlink/resolution refusal), `require_execution`
(interpreter and prefix refusal), `require_binding`, `require_hash`,
`require_fingerprint`, the native-module and `/proc/self/maps` checks, the exact
`paho` path and version assertions, the per-file manifest verification and the
`payload` fingerprint recomputation. No dynamic self-pinning, no runtime selector,
no weakened client verification, no historical binding removed.

## Actual run

```
PYTHONPATH=/home/user/p1s04-broker/client/lib/python3.12/site-packages \
PYTHONDONTWRITEBYTECODE=1 /home/user/p1s04-runtime/venv/bin/python -B -m pytest \
  tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one \
  tests/test_f04_d40_a06_binding.py -p no:cacheprovider
..........                                                               [100%]
10 passed in 34.89s          exit code 0
```

**10 passed / 0 failed / 0 errors / 0 skipped** — JUnit `s07-cp02/junit-a06.xml`.
The ten nodes include the positive identity node and the five refusal controls
(wrong interpreter, wrong native identity, wrong broker identity, wrong plugin
identity, wrong target binding).

A06 is qualified. It is **not** evidence of storage, human authorization or device
integration, and A6_INT_01 remains a separate obligation.
