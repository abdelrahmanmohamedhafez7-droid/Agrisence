# G06 CP05 — consolidated packet (candidate)

**Directive:** GC-G06-S01, checkpoint CP05 (consolidation and handoff).
**Document class:** additive candidate evidence. This packet **does not** accept G06 and does not move any
gate. It consolidates what was executed, what remains blocked, and exactly how G06-S02 must be qualified.

**Flags carried unchanged:**

```
GATE_SW_ACCEPTED=FALSE
GATE_FULL_ACCEPTED=FALSE
TERM1_ACCEPTED=FALSE
PHYSICAL_ENABLEMENT=FALSE
G03_CANONICAL_A06=OPEN_ENVIRONMENT_BLOCKED
G03_ACCEPTED=FALSE_PENDING_CANONICAL_QUALIFICATION
G04_ACCEPTED=FALSE_PENDING_INTEGRATED_QUALIFICATION
G05_ACCEPTED=FALSE
G06_ACCEPTED=FALSE
```

Companion documents in this directory:

| Document | Contents |
| --- | --- |
| `G06_CP00_CONSOLIDATED_REQUIREMENT_LEDGER.md` | every inherited requirement vs the candidate, blockers B1–B7, non-claims |
| `G06_CP01_CORRECTION_RECORD.md` | CP01 boundary corrections (published earlier) |
| `G06_CP02_CORRECTION_RECORD.md` | CP02 G04 boundary corrections (published earlier) |
| `G06_CP01_CP02_R1_CORRECTION_RECORD.md` | R1: maintenance-capability authenticity, producer-evidence correspondence |
| `G06_S02_QUALIFICATION_RUNBOOK.md` | the exact G06-S02 procedure (canonical A06, real inference, remaining MOD, final integrated regression) |
| `G06_CP05_CANDIDATE_PUBLICATION_RECEIPT.json` | machine-readable identities, counts and flags |

---

## 1. Journeys J1–J6 (CP03) — through real product entry points

Executed on `tests/g06/test_g06_cp03_journeys.py` (**15 passed**). Every journey is one
`POST /api/v1/workflow/evaluate` sent by an authenticated client with a real session over a real allocation
scope `{farm: al_zahra, plot: A-7}`. Nothing is called in-process, no route is stubbed, and no sensor value
is invented at assertion time.

| Journey | Environment / scenario | Executed plan | Branch outcome as reported by the product |
| --- | --- | --- | --- |
| J1 | open field, selected crop (tomato) | `rule1_team_soil_analysis`, `rule2_team_crop_suitability` | advisory ranking; no irrigation window; no actuation |
| J2 | open field, crop recommendation | `rule1_team_soil_analysis`, `rule2_team_crop_suitability` | advisory ranked selection; no planting permit claimed |
| J3 | open field, existing crop (cucumber) | `rule1_team_soil_analysis`, `rule4_team_irrigation` | `rule4_independent.evaluated=true`, `independent_of_climate_model=true`, `pump_command_sent=false`; disease branch `awaiting_leaf_image` (skipped `disease_model_no_image`) |
| J4 | greenhouse, selected crop (tomato) | `rule1_team_soil_analysis`, `rule2_team_crop_suitability` | as J1, greenhouse environment |
| J5 | greenhouse, crop recommendation | `rule1_team_soil_analysis`, `rule2_team_crop_suitability` | as J2, greenhouse environment |
| J6 | greenhouse, existing crop (tomato) | `rule1_team_soil_analysis`, `rule4_team_irrigation` | `rule4_independent` as J3; `environment_monitoring.status = climate_cycle_not_requested`; camera/R5 correspondence recorded without a capture |

All six:

- HTTP **200**, scope as granted, `rule1_routing = {component_key: team_v1_2_4, route:
  services.core_component_registry.invoke, direct_module_import: False}` — Rule 1 executed the *activated*
  version on every journey;
- the declared plan equals the plan the workflow graph declares for that `(environment, scenario)` pair;
- `safety = {actuator_execution_performed: False, pump_command_sent: False, automatic_treatment: False,
  hardware_connected: False}`.

**Summary of the six records:** `http_200 = 6`, `rule1_dispatched_through_registry = 6`, `rule2_executed = 4`,
`rule4_evaluated = 2`, `climate_executed = 0`, `physical_actuation_claimed = 0`, `real_model_inference = 0`,
`environment_blocked_branches = 2`.

Additional CP03 controls (refusals, and the boundaries behind the journeys):

| Boundary | Control |
| --- | --- |
| no duplicate calculation | monitoring journeys do not re-run the pre-planting ranking |
| no unsupported fallback | a missing climate model is **unavailable**, not substituted; the cycle is never reported as having predicted |
| dual-window irrigation | Rule 4 evaluates both software windows independent of the climate model |
| readings ingress | `POST /api/v1/readings` refuses a user session (`TRUSTED_INTERNAL_ENFORCED`) |
| tenant scope | a journey cannot be run for another tenant's scope |
| durability | the irrigation effect is durable and replayable; a fresh session sees the same state |
| no client-side arithmetic | the "rest" is the product's, not a calculation performed by the test |
| **route policy finding** | `/api/v1/workflow/evaluate` is unclassified in `services/g01/route_policy.POLICY` and therefore reachable **anonymously**; the control pins the observed 200. Reported for central review (CP00 §3 B6). Not fixed here: inventing a policy entry would change an accepted boundary outside this directive. |

## 2. Autonomy across services (CP04)

Executed on `tests/g06/test_g06_cp04_autonomy.py` (**9 passed**). Restarts are real: a *new object graph*
over the same durable files in the same process, with no in-memory carry-over.

| Service boundary | Control | What is proven |
| --- | --- | --- |
| scheduler | a claimed job survives a restart; its lease is honoured by the restarted process | a second worker cannot claim inside the lease; recovery only via the **declared** sweep |
| scheduler recovery | without a declared domain probe nothing can prove the dose ran, so the job is `blocked / EFFECT_OUTCOME_UNCERTAIN` and is **not** handed to a new worker | "no effect" is never assumed; S01's silent re-run is gone |
| worker fencing | with a declared no-effect probe the job is retried, the fence is bumped (`fence > 1`), and the dead worker's `complete()` is refused | a stale worker cannot publish an effect |
| idempotency | one idempotency key is still one job after a restart (`duplicate`, same `job_id`) | enqueue is idempotent across processes |
| outbox | a claimed notification is recovered after a restart | the claim, not the process, owns the work |
| delivery | a delivered notification is not delivered again | at-most-once after a successful delivery receipt |
| alert dedup | a duplicate producer event is one alert with many occurrences | occurrences are not alerts |
| revocation | a revoked operator session stops the lifecycle mid-flight (`AUTHORITY_REVOKED`); the session is gone from the durable store | revocation is authoritative, not cache-local |
| producer degradation | G03 camera degradation is durable (`inference_degraded`) and admitted only from re-readable evidence; the alert plane keeps working | one subsystem degrading cannot silently take the product with it |
| A6 reconciliation | the integrated campaign reconciles its own operations: `verdict_ok`, `campaign_opens_observed == 59`, `verdict_facts.failures == 0`, `undeclared_observed == []`, `stage_failures == []` | no operation is performed that A6 cannot account for |

**Explicitly unavailable in CP04** (and therefore not claimed): real push delivery (B3), a real broker, real
camera hardware (B4), and any physical device. Where a dispatch double was necessary it is labelled a double
in the control itself.

## 3. Operation reconciliation

- G04's A6 boundary is exercised over the operations the campaign actually performed, not over a
  hand-written list: `G04_CAMPAIGN_OPENS = 59`, with stages ending
  `…, "mute", "assign-node", "indicator-intent", "drain-outbox", "summary"`.
- The population pin is **deliberate**: a control-flow drift changes the count and fails the verdict rather
  than being absorbed into a green summary. The pin moved 53 → 55 → 56 (CP02 provenance re-derivation, then
  claim-expiry settlement) and 56 → 59 in R1 (`assign-node` plus the readback opens). Each movement is
  reported here, not silently updated.
- Every open is fenced to an operation G04 declares; `undeclared_observed == []` in the integrated campaign.

## 4. Regression evidence (affected suites, actual counts)

```
python -V                                   → Python 3.11.2  (/home/user/g03-runtime/venv/bin/python)

PYTHONPATH="$LANE:$LANE/tests" python -B -m pytest -p no:cacheprovider -q \
  tests/g01 tests/g02 tests/g04 tests/g05 tests/g06 \
  tests/test_core_lifecycle_unified.py tests/test_unified_workflow_phase3.py \
  tests/test_m3_c_workflow.py tests/test_api_smoke.py
        → 830 passed, 26 skipped, 1 warning in 143.43s   (exit 0)

tests/g06                                   → 103 passed
    test_g06_cp01_authority.py              →  14 passed
    test_g06_cp01_r1_capability.py          →  14 passed
    test_g06_cp01_routing.py                →   7 passed
    test_g06_cp02_alerts.py                 →  23 passed
    test_g06_cp02_r1_correspondence.py      →  21 passed
    test_g06_cp03_journeys.py               →  15 passed
    test_g06_cp04_autonomy.py               →   9 passed

tests/g03                                   → 14 failed, 102 passed
```

- CP02 baseline was **768 passed, 26 skipped**; the delta **+62** is exactly the new/edited G06 controls
  (35 R1 + 15 CP03 + 9 CP04 + 3 added CP02/R1-era cases), with no pre-existing test changing state.
- The **14 `tests/g03` failures are pre-existing and environment-caused** (B1: `torch`, `numpy`,
  `ultralytics`, `cv2` absent). They are reproduced above rather than omitted, and they are unchanged by
  this candidate.
- The **9 root-level collection errors** (`jsonschema`, `numpy`, `torch`, `database_isolation` missing) are
  pre-existing. This packet therefore reports a *selected* executable regression, and says so.
- The skipping is **26**, unchanged: none of the skips is new and no skip was introduced to make a control
  pass.
- One contamination was found while producing this packet and fixed (see the R1 record §5): a CP04 control
  had revoked the process-wide session and left a revoked principal behind for `tests/test_api_smoke.py`.
  It now runs against its own accepted authority on the same product code path.

## 5. Tested and published identities

| Item | Value |
| --- | --- |
| Branch | `arena/92fe256e-agrisense` |
| Previously published checkpoint | content `e06b7094c3a51ac85bbf78e8e0f9820afe2c30e6` (receipt commit `8e7c961a`) |
| This candidate | recorded in `G06_CP05_CANDIDATE_PUBLICATION_RECEIPT.json` (`content_commit`, `content_tree`) |
| Remote refs | `refs/heads/arena/92fe256e-agrisense` (fast-forward only; both arena references verified) |
| Runtime used for all counts above | CPython 3.11.2, `/home/user/g03-runtime/venv/bin/python` — **not** the canonical P1 runtime |

## 6. Requirement and blocker summary

Full inventory: `G06_CP00_CONSOLIDATED_REQUIREMENT_LEDGER.md` §1. In short:

- **`executed-passed`:** G06-L01..L03 (authority, maintenance capability, registry routing),
  G06-A01..A03 (alert permission family, producer correspondence, claim validity),
  G06-J1..J7 (all six journeys, dual-window irrigation), G06-D01..D05 (scheduler, outbox, revocation,
  producer degradation, A6 reconciliation).
- **`executed-refused-as-designed`:** no delivery without a configured provider.
- **`environment-blocked`:** real inference / canonical A06 (B1, B2), real camera capture (B4), the
  six-reading climate cycle (B5).
- **`not-claimed`:** real push delivery (B3), physical actuation (B4/E4), Flutter client (E6).

## 7. What the next checkpoint must do

G06-S02 is a **qualification on a qualified environment**, not more engineering here. It is specified
step-by-step in `G06_S02_QUALIFICATION_RUNBOOK.md`: canonical A06, real inference, the remaining MOD items,
and one final integrated regression on the qualified host. No further unsupported P1 recovery is attempted
on these unchanged host conditions — the blockers in CP00 §3 are host-level and were already shown to be
insufficient.

## 8. Claims explicitly not made

- No real model inference; `real_model_inference = 0` in every journey record. `G03_CANONICAL_A06` stays
  `OPEN_ENVIRONMENT_BLOCKED`.
- No notification delivered to any recipient; no provider exercised.
- No camera hardware, no leaf image, no disease prediction (J3 reports `awaiting_leaf_image`).
- No physical actuation of any kind; `PHYSICAL_ENABLEMENT=FALSE`.
- No Flutter/GUI evidence; backend contract only.
- No route-policy change; the anonymously reachable `/api/v1/workflow/evaluate` is reported, not resolved.
- No acceptance of G03, G04, G05 or G06; no gate is closed by this packet. Gate SW, Gate Full and TERM1
  remain **FALSE**.
