# J1–J6 Actual Semantic Dispositions

Component vocabulary is finite and used precisely:

`EXECUTED` · `NOT_REQUESTED` · `INAPPLICABLE` · `MISSING_INPUT` ·
`UNSUPPORTED_CAPABILITY` · `DEGRADED_INDEPENDENT_BRANCH` · `SIMULATION_AVAILABLE` ·
`DOWNSTREAM_DEPENDENCY`

## C04 correction — the Rule4 assertion Central identified

`tests/test_six_journey_contracts.py` lines 156–157 assert, for the greenhouse
monitoring case:

```
assert d["rule4_independent"]["evaluated"] is False
assert d["rule4_independent"]["status"] == "not_requested"
```

That case proves Rule4 was **not requested**. It does **not** prove successful
independent Rule4 execution, and the CP01 packet must not be read as claiming it did.

Independent Rule4 *execution* is proven by different nodes, executed in this
checkpoint:

| Node | Asserts |
|---|---|
| `test_f02_b3_2_s3_r4.py:219` | `rule4_independent['evaluated'] is True` |
| `test_f02_b3_2_s3_r4.py:247` | `evaluated is True` **and** `not pump_command_sent` |
| `test_f02_b3_2_s3_r2.py:260` | `evaluated is True` and no pump command |
| `test_m3_e_workflow_vent.py:186,317` | `evaluated is True` |
| `test_f02_b3_2_feature_compatibility.py:207` | `evaluated is True` with degraded climate |

## J1 — open_field / plant_selected_crop

| Component | Disposition |
|---|---|
| Rule1 soil ingestion | `EXECUTED` |
| Rule2 | `EXECUTED` (target crop only) |
| Weather/observation | `EXECUTED` — fresh injected, scored |
| Climate model / Rule3 | `NOT_REQUESTED` (pre-planting) |
| Rule4 | `INAPPLICABLE` — greenhouse-only independent path |
| Disease model + Rule5 | `MISSING_INPUT` — no image in pre-planting |
| Outcome | `partial_assessment`; actuator false |

## J2 — open_field / recommend_crop

| Component | Disposition |
|---|---|
| Rule1 | `EXECUTED` |
| Rule2 | `EXECUTED` (ranked discovery) |
| Weather | `EXECUTED`, fresh, scored |
| Rule3 / Rule4 | `NOT_REQUESTED` / `INAPPLICABLE` |
| Disease + Rule5 | `MISSING_INPUT` |
| Outcome | `partial_assessment`; actuator false |

## J3 — open_field / monitor_existing_crop

| Component | Disposition |
|---|---|
| Rule1 | `EXECUTED` |
| Rule2 | `NOT_REQUESTED` — **no rerun during monitoring**, preserved |
| Weather | `EXECUTED` — **advisory only**, never planting clearance |
| Rule4 | `INAPPLICABLE` (greenhouse-only) |
| Disease + Rule5 | `MISSING_INPUT` → `disease_model_no_image` / `rule5_no_prediction` |
| Confirmed-dose ledger | `EXECUTED` (trusted token) |
| Outcome | `monitoring_partial_without_image`; actuator false |

## J4 — greenhouse / plant_selected_crop

| Component | Disposition |
|---|---|
| Rule1 | `EXECUTED` |
| Rule2 | `EXECUTED` (target crop only) |
| Weather | `EXECUTED` — **context only**; `greenhouse_observations` advisory |
| Greenhouse structural/outdoor-heat block | `EXECUTED` |
| Disease + Rule5 | `MISSING_INPUT` |
| Outcome | `partial_assessment`; actuator false |

## J5 — greenhouse / recommend_crop

| Component | Disposition |
|---|---|
| Rule1 | `EXECUTED` |
| Rule2 | `EXECUTED` (ranked discovery) |
| Weather | `EXECUTED` — context only |
| Disease + Rule5 | `MISSING_INPUT` |
| Outcome | `partial_assessment`; actuator false |

## J6 — greenhouse / monitor_existing_crop

| Component | Disposition |
|---|---|
| Rule1 | `EXECUTED` |
| Rule2 | `NOT_REQUESTED` — no rerun during monitoring |
| Weather | `EXECUTED` — advisory only |
| Climate model / Rule3 | `NOT_REQUESTED` in the captured journey case (tested separately by suite) |
| Rule4 independent | `SIMULATION_AVAILABLE` — executed independently under double opt-in; **`not_requested` when not opted in** (the journey case) |
| Confirmed-dose registration + persisted state read-back | `EXECUTED` |
| Disease + Rule5 | `MISSING_INPUT` → skipped |
| Outcome | `monitoring_partial_without_image`; actuator false; Rule4 simulation `provisional_unverified_not_for_production` |

### J6 honesty note

The journey contract case and the Rule4-executed nodes are **different evidence for
different requests**. Opting in produces `evaluated is True`; the journey case did
not opt in and correctly records `not_requested`. Both are true simultaneously and
neither implies the other.

## Preserved invariants

- No Rule2 rerun during monitoring (J3, J6).
- Greenhouse Rule4 independent of climate/Rule3 where applicable.
- Disease and Rule5 advisory-only.

## Explicit non-claims

No physical execution, no planting clearance, no complete M3-G integration.

## Executed evidence in this checkpoint

`cp02-C04-journey-rule4` — 469 passed, wrapper exit 0, post-state PASS, run
`9cb22cfdc3c3`, covering `test_six_journey_contracts.py`,
`test_m1_six_journey_config.py`, `test_f02_b3_2_s3_r4.py`,
`test_m3_e_workflow_vent.py`, `test_f02_b3_2_s3_r2.py`.
