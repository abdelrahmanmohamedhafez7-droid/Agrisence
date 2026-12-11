# 06 — impact analysis for evidence carried forward from EP-01

Central's instruction: carried-forward evidence may be used **only with an explicit
impact/equivalence analysis**, and must **not** be relabelled as a fresh run on the new candidate.

This document is that analysis. Three EP-01 result sets are carried forward. Each is labelled below
as either **re-executed in R1** or **carried, with reasoning**.

## Summary

| Result set | EP-01 label | Impact of the R1 correction | R1 status |
|---|---|---|---|
| A06 runtime identity + accepted F02-C source | `f04-entry-a06` | **none** — does not touch the corrected file | **re-executed inside the 225-node population** (both nodes PASS there) |
| F02 dependency regression, 785 nodes | `f04-entry-f02-dependency` | **none** — none of the 785 nodes is in the corrected file | carried, with proof of non-impact below |
| Targeted mutants, 6/6 | EP-01 sweep | **none** — all six mutants target production `iot/` files | **re-executed in R1** on the corrected candidate: 6/6 killed |
| R1/R5 durable post-state | EP-01 probe | **none** — probe is greenfield, uses no fixture from the corrected file | carried, with proof below |

## A06 — carried forward, and also observed fresh

The corrected file is `tests/test_f03_cp03_connected.py`. The A06 controls live in
`tests/test_f03_cp03_entry.py`:

* `test_A06_runtime_identity_is_the_qualified_one`
* `test_A06_accepted_f02c_source_is_unchanged`

Neither imports nor exercises `_init_window`. In R1's 225-node population JUnit both are **PASS**
(independently of the EP-01 run). So A06 is both **carried** (EP-01: 2 passed, post-state PASS) and
**independently observed PASS** in R1 at the corrected candidate. There is no relabelling: the EP-01
`a06_attempt2.log` is preserved verbatim in `../05_a06/`, and R1's result is the JUnit in
`../08_corrected_f03/`.

## F02 regression, 785 nodes — carried, with non-impact proof

**Claim:** no part of the fixture correction can affect these 785 nodes.

**Evidence, three independent lines:**

1. *File disjointness.* The 785 nodes are distributed across 17 `tests/test_f02_*` modules. The
   corrected file is `tests/test_f03_cp03_connected.py`. No F02 module imports it. Verified by
   node-ID set comparison against the historical JUnit: the 785-node set and the corrected file's
   nodes are disjoint (`classname` prefixes `tests.test_f02_` vs `tests.test_f03_cp03_connected`).
2. *Symbol disjointness.* `_init_window` and `_vent_clock` are module-private (`_`-prefixed) and
   fully-qualified as `tests.test_f03_cp03_connected._init_window`. Grep across `tests/` shows the
   only external name collision is an **unrelated local helper of the same name** in
   `tests/test_m3_e_vent_override_api.py:77` with a different signature
   (`_init_window(env, window="a", event_id="init-a")`) — a separate definition, not an import.
3. *No production change.* The correction touches no production module, so the F02 code path under
   test is byte-identical to the EP-01 run.

**Therefore the 785/785 EP-01 result transfers.** It is **carried, not re-executed**, and is
labelled as an EP-01 result throughout this packet (`pytest_f02_dependency.log`, run id
`e0edacae…`).

**Residual risk, stated honestly:** "no import path exists" is an argument from search, not a
runtime proof. A 49-second re-execution would settle it, and if Central prefers measured results
over a non-impact argument, that is a cheap rerun. It was not performed in R1 because Central's
instruction was to rerun only controls actually affected by the correction, runtime change or
evidence deficiency, and none of the three applies.

## Mutants — RE-EXECUTED in R1, genuinely

Not carried forward. Re-executed against the **corrected candidate source** on the qualified
runtime:

```
corrected test blob in mutation tree: b253d4a0ca1926220807db961d5fb89c1db4df53
  M1_no_live_lease_probe: KILLED  [test_P1_]
  M2_raw_conn_accepted: KILLED  [test_P1_raw_connection]
  M3_stop_trusts_caller_target: KILLED  [test_P2_same_scope]
  M4_stop_skips_run_link: KILLED  [test_P2_stop_naming_a_run]
  M5_version_veto_before_replay: KILLED  [test_P2_stop_replay]
  M6_no_abandonment_gate: KILLED  [test_P3_fresh]
  6/6 mutants killed
```

Two supporting facts:

* All six mutants target `iot/f03_schema.py`, `iot/f03_domain.py`, `iot/f03_prepare.py` — **no
  mutant targets the corrected test file**, so the correction cannot have "helped" a mutant survive.
* The killing selectors (`test_P1_*`, `test_P2_*`, `test_P3_fresh`) all have
  `uses _init_window: False` — verified by static inspection of each test body — so the corrected
  helper is not on the causal path of any mutant-killing selector either.

The result is reported as an **R1 re-execution**, not as the EP-01 result.

## R1/R5 durable post-state — carried, with non-impact proof

`probe_r1_r5_state.py` drives the **pump** simulation (`PumpSimulation`), not the vent simulation.
It never imports `tests.test_f03_cp03_connected`, and takes no fixture from it. The corrected helper
is therefore unreachable from it: the correction cannot change reserved/delivered/uncertain
accounting. Carried as an EP-01 result (`../07_mutation/r1_r5_durable_post_state_qualified.txt`).

## Artifact inventory, 17/17 — re-verified in R1

Not carried on trust: the freeze-gate `ARTIFACTS.md` manifest was re-verified against the files at
this commit in R1, and all 17 artifacts are present and byte-identical
(`../01_ep01_packet/10_ARTIFACT_CROSSCHECK.json`). That is a fresh verification against committed
bytes, not a restatement of the EP-01 claim.
