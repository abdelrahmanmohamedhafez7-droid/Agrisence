# G06-S02 — consolidated candidate packet (CP00–CP05)

**Directive:** GC-G06-S02. **Branch:** `arena/92fe256e-agrisense`. **Entry:** `19e03f20` (G06-S01 CP05 publication).
**Document class:** additive candidate evidence. It accepts nothing.

| Flag | Value |
| --- | --- |
| `GATE_SW_ACCEPTED` | **FALSE** |
| `GATE_FULL_ACCEPTED` | **FALSE** |
| `TERM1_ACCEPTED` | **FALSE** |
| `PHYSICAL_ENABLEMENT` | **FALSE** |
| `G03_CANONICAL_A06` | **OPEN_ENVIRONMENT_BLOCKED** (now with a measured Route B runtime, still no authorized rebinding) |
| `G04/G05/G06_ACCEPTED` | **FALSE** |

---

## 1. CP00 — B6 corrected at the reachable boundary

Anonymous `POST /api/v1/workflow/evaluate` → **401** (`a bearer session token is required`); invalid bearer →
401; authorized owner in own scope → 200; scoped principal in another farm → **403 before any durable
effect**; VIEWER → 403. Root cause was a **lazy `_IncludedRouter`** that the policy census and the middleware
matcher both could not see, not a missing policy line. `iter_effective_routes()` now flattens included routers;
census 79 registered / `unclassified_count 0`; `workflow:evaluate` is a reviewed OWNER+OPERATOR decision.

```
tests/g06/test_g06_s02_cp00_authorization.py      → 10 passed   (named corrective controls)
tests/g06                                          → 113 passed
affected-suite comparison vs 19e03f20              → 77 → 43 failures, 0 new, 34 fixed
```

Detail: `G06_S02_CP00_EVALUATION_ROUTE_AUTHORIZATION.md`.

## 2. CP01 — Route B executed, end to end, and qualified

The S01 runbook's two errors are corrected in `G06_S02_R1_QUALIFICATION_RUNBOOK.md`: the recovery machinery
exists on `parallel/p1-runtime-recovery @ ad830a79` (entry `f2b79f45`, contract `52ac9491`), and the 15 GiB
initial gate says nothing about the later gates.

```
recover --cold --input-cache /tmp/p1-cache   →  disposition COLD_RUNTIME_QUALIFIED
stages                                        →  C01 … C13 (13/13), scratch_removed true, 13.5 min wall clock
```

- One operational correction was required and is documented: the C03 intake of `sqlite-header.tar.gz`
  (123 MB) failed inside `intake.py`'s `curl --max-time 90`; the pinned archive is intact (re-fetched:
  `122998606` bytes, `6791cbe6…` exactly), and the sanctioned `--input-cache` import path completed the run.
- Measured new identity: Python **3.12.12** (`5de12a02…`), canonical 123-line freeze (`75d305cf…`),
  torch 2.11.0+cu130 / numpy 2.1.3 / ultralytics 8.4.192 / lightgbm 4.6.0 / xgboost 3.1.3 / cv2 5.1.0.95,
  25 native libraries, rebuilt Mosquitto 2.0.23 + plugin.
- The rebuilt broker digests **differ** from the constants pinned in `tests/f04_a06_binding.py` — as the
  contract requires them to. Route B measures a new identity; it can never reproduce the old fingerprint.

Evidence: `s02-runtime/receipts/` (C01–C13 + `target.json`), `s02-runtime/runtime-identity.json`,
`s02-runtime/freeze-all.txt`.

## 3. CP02 — canonical A06 selectors: **not passed, and not faked**

```
tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one   FAILED
tests/test_f04_d40_a06_binding.py                                              4 failed, 5 passed
  → AssertionError: mandatory runtime absent        tests/f04_a06_binding.py:57
    (require_target pins /home/user/agrisence-a3/runtime and /home/user/p1s17-broker)
```

Required result was 10 passed. Delivered: 5 passed (the refusal controls), 5 failed (the positive identity
controls), for two independent, measured reasons — the accepted prefixes do not exist here, and even staged
at those paths a sanctioned rebuild carries different digests. Closing this needs an **authorized rebinding**,
which this checkpoint is not permitted to perform. No verifier was weakened and no `--allow-findings` was used.

## 4. CP03 — real inference, executed (not simulated)

The recovered runtime executes the shipped, digest-guarded cucumber package (frozen policy
`hybrid-selective-fusion-v1`, EfficientNet-B0 + YOLO11n, temperature 0.53787), CPU, `cuda.is_available() False`:

| Artifact | Provenance | Output | Time |
| --- | --- | --- | --- |
| `…-1.jpg` `cd7df4ce…` | image search, WSU Mount Vernon extension pathology gallery | `Anthracnose` **97.92** `accepted` | 0.44 s |
| `…-2.jpg` `e1338c02…` | image search, stock photo captioned downy mildew | `Downy_Mildew` **88.37** `accepted` | 0.11 s |
| synthetic grey 640×480 `d7a63f76…` | generated probe, **not** a capture | `Downy_Mildew` **32.78** `accepted` | 0.11 s |

Evidence: `s02-runtime/real-inference.json`. Findings, reported not smoothed over:

1. **F-MOD-1** — the first artifact's source caption is downy mildew and the model says Anthracnose at 97.92.
   Reported as measured output; the policy declares `clinical_or_agronomic_diagnosis_certified: false`, so no
   correctness claim follows either way.
2. **F-MOD-2 (residual)** — an unusable (uniform grey) input returns a *confident class* rather than an
   abstention, while `knn_gate` and `automatic_leaf_miner_abstention` are `false` and
   `general_unknown_detection_certified` is `false`. `not_supported_for_unusable_input: true` must **not** be
   read as "the package abstains". It does not.
3. Real inference *is* now demonstrated: on the qualified runtime `tests/g03` runs **0 failed** (it previously
   contributed 14 environment-blocked failures).

## 5. CP05 — mandatory regression, on the exact candidate, on the qualified interpreter

Interpreter: `/tmp/p1-runtime2.BQRYcsVB/venv/bin/python` → Python 3.12.12, runtime prefix and contract as in §2;
`LD_LIBRARY_PATH` = the runtime's own `deps/lib:deps/lib64`; `CUDA_VISIBLE_DEVICES=-1`.

```
declared CP05 scope (g01 g02 g04 g05 g06 + 4 integration modules)
  → 4 failed, 836 passed, 26 skipped, 225.00 s
published baseline at 19e03f20 (Python 3.11.2, degraded host)
  → 830 passed, 26 skipped, 143.43 s

model-dependent suites (tests/g03 + test_m3_b_real_models + test_m3_b_rule3_end_to_end + test_m3_d_e2e)
  → 15 failed, 137 passed, 68.63 s
      tests/g03                                  →  0 failed
      test_m3_b_real_models.py                   →  2 failed
      test_m3_b_rule3_end_to_end.py              → 13 failed
      every one: "a trusted internal adapter credential is required for this route" (403)
```

### 5.1 The four scope failures are environment-assumption controls, and they now fail *because* the host works

| Control | Why it fails on a qualified runtime |
| --- | --- |
| `tests/g05/test_cp01_model_lifecycle.py::test_the_shipped_runtime_is_blocked_not_faked` | asserts the shipped runtime is `ENVIRONMENT_BLOCKED`; it is no longer blocked, so `detail` is `None` (`TypeError` at line 39) |
| `tests/g06/test_g06_cp02_r1_correspondence.py::test_a_g03_fact_that_g03_itself_derives_is_verified` | its fixture `durable_g03_degradation` relies on "the model runtime is absent on this host"; G03 now records `RESULT_AVAILABLE` |
| `tests/g06/test_g06_cp02_r1_correspondence.py::test_a_fact_that_differs_from_its_durable_origin_in_any_field_is_not_verified` | same fixture |
| `tests/g06/test_g06_cp04_autonomy.py::test_camera_degradation_is_durable_and_does_not_depend_on_the_alert_store` | same fixture |

These are **not** product regressions and they were not edited in this checkpoint: each of them encodes the
degraded host as a premise, and correcting them means injecting an explicitly unavailable predictor (or
accepting the real-inference branch) so the control asserts its property on *both* hosts. That is a fixture
correction of accepted G03/G05/G06 suites and belongs in its own additive checkpoint, with its counts
republished — not silently folded into CP00.

### 5.2 Remaining environment-dependent failures

The 15 `test_m3_b_*` failures are all the same missing prerequisite: `H4`, the trusted internal adapter
credential for `POST /api/v1/readings`. They are environment-blocked, not inference failures, and were
reported as such in S01 (B5/B7) with the same cause.

## 6. CP04 — what closed and what did not

| Requirement | Disposition |
| --- | --- |
| J1–J6 through authenticated, scope-authorized entry points | **closed** — `test_all_six_journeys_still_run_for_an_authorized_principal` (all six 200 on the qualified runtime) |
| real model inference | **closed (software path)** — §4 |
| rule evaluation, irrigation/vent logic, Window A–B | **closed** — g04/g05/g06 scopes green except the four fixture-premise controls above |
| trusted *simulated* telemetry | **blocked** — needs `H4` adapter credential |
| real climate six-reading cycle | **blocked** — `H4` |
| camera upload | **partial** — software path exercised with provenance-recorded artifacts; no hardware capture (`H6`) |
| alert construction/correspondence | **closed**; push **delivery** remains blocked (`H5`, no provider) |
| worker paths | **closed** — g03 worker pass on the qualified runtime |
| physical actuation | **not attempted** (`PHYSICAL_ENABLEMENT=FALSE`) |

## 7. Durability caveat (must travel with this packet)

The qualified runtime and broker live under `/tmp` in this allocation. The sandbox persists only the Git
workspace, and the transfer contract forbids storing a runtime in Git. What persists here is the **evidence**:
13 stage receipts, `target.json`, the measured identity, the freeze, and the inference outputs. Reconstitution
is a 13.5-minute re-run of §2's command on an allocation that satisfies `H1`–`H3`.

## 8. Finite remaining prerequisites

| # | Requirement | State |
| --- | --- | --- |
| H1 | accepted A06 prefixes `/home/user/agrisence-a3/runtime` + `/home/user/p1s17-broker`, persisted | absent |
| H2 | an authorized A06 **rebinding** for a Route B identity | not authorized, not performed |
| H3 | ≥ 20 GiB free with C09's 11 GiB headroom (measured fit: 16.88 → 6.4 GiB, ~1 GiB slack) | marginal |
| H4 | `AGRISENCE_TRUSTED_ADAPTER_TOKEN` for `POST /api/v1/readings` | absent — blocks 15 model/rule suites and the climate cycle |
| H5 | authorized APNs/FCM provider | absent |
| H6 | camera capture source or authorized capture artifact | artifacts only |
| H7 | physical enablement | explicitly FALSE |

## 9. Evidence index

```
docs/M3/central_integration/evidence/g06/
  G06_S02_CP00_EVALUATION_ROUTE_AUTHORIZATION.md   the B6 correction + controls
  G06_S02_R1_QUALIFICATION_RUNBOOK.md              corrected runbook + execution record + host packet
  G06_S02_CP05_CONSOLIDATED_PACKET.md              this packet
  s02-runtime/receipts/                            C01–C13 receipts, attempt journals, target.json
  s02-runtime/runtime-identity.json                new measured identity
  s02-runtime/freeze-all.txt                       canonical 123-line freeze
  s02-runtime/real-inference.json                  three real model executions + provenance
  s02-runtime/artifacts/                           the two provenance-recorded still images
```
