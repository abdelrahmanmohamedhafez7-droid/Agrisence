# G06 CP00 — consolidated requirement ledger, blockers and non-claims

**Directive:** GC-G06-S01, checkpoint CP00 (consolidation).
**Document class:** additive candidate evidence. It records what the candidate *does and does not* satisfy.
No acceptance flag moves and no gate is closed by this document.

**Flags carried unchanged:** `GATE_SW_ACCEPTED=FALSE`, `GATE_FULL_ACCEPTED=FALSE`, `TERM1_ACCEPTED=FALSE`,
`PHYSICAL_ENABLEMENT=FALSE`, `G03_CANONICAL_A06=OPEN_ENVIRONMENT_BLOCKED`,
`G03_ACCEPTED=FALSE_PENDING_CANONICAL_QUALIFICATION`, `G04_ACCEPTED=FALSE_PENDING_INTEGRATED_QUALIFICATION`,
`G05_ACCEPTED=FALSE`, `G06_ACCEPTED=FALSE`.

**Scope of consolidation.** Everything inherited by GC-G06-S01 from the accepted G01/G02/G03/G04/G05 work
plus the two S01 boundary corrections, against the candidate tree that this checkpoint accompanies.
Governing text: `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` — G06 row (§ acceptance
matrix) and the mandatory modularity gate (§4.2).

---

## 1. Requirement inventory — inherited requirement vs candidate state

Status vocabulary is deliberately narrow:

| Status | Meaning |
| --- | --- |
| `executed-passed` | a real control, executed, passing, at the boundary named in the row |
| `executed-refused-as-designed` | the candidate *refuses* and the control pins the refusal as the correct outcome |
| `environment-blocked` | the candidate cannot exercise it here; the dependency is missing and is named in §3 |
| `not-claimed` | no evidence at all in this candidate; nothing is asserted |

| ID | Inherited requirement (source) | Candidate state | Carrying check(s) | Note |
| --- | --- | --- | --- | --- |
| G06-L01 | Registry and model-lifecycle mutators require an operational principal (G01 authority; V4 §4.2 "keep permission checks coherent") | `executed-passed` | `tests/g06/test_g06_cp01_authority.py` (14) | `services/g01/operational_authority.require_operational`; verified actor for `assets:write`, or a refusal. HTTP-boundary-only authorization is gone at the service layer. |
| G06-L02 | Offline maintenance is a genuine, single-use, bound capability — a directly constructed grant must never authorize (S01 correction; V4 §4.2) | `executed-passed` | `tests/g06/test_g06_cp01_r1_capability.py` (14) | issuer/ledger/nonce lifecycle in the same module; no second authority system. See `G06_CP01_CP02_R1_CORRECTION_RECORD.md` §1. |
| G06-L03 | Rule 1 executes the *activated* version through the reviewed lifecycle, not a direct import (V4 §4.2.1) | `executed-passed` | `tests/g06/test_g06_cp01_routing.py` (7) | `rule1_routing = {component_key, route: services.core_component_registry.invoke, direct_module_import: False}`; pinned R1–R5 artifacts unaltered. |
| G06-A01 | Alert operations need their own reviewed permission family, not borrowed ones (G04 CP02 obligation) | `executed-passed` | `tests/g06/test_g06_cp02_alerts.py` (23) | `alerts:read` / `alerts:act` / `notifications:manage`, with an explicit owner/operator/viewer decision. |
| G06-A02 | Producer evidence must correspond to the producer's durable record; a label is not proof (G04 CP02 obligation; S01 correction) | `executed-passed` | `tests/g06/test_g06_cp02_alerts.py` (23), `tests/g06/test_g06_cp02_r1_correspondence.py` (21) | R1 strengthens it: readback of the *complete* fact, producer-subsystem kind separation, node scope from authoritative assignment. See the R1 record §2. |
| G06-A03 | A notification claim inside its absolute bound may proceed; past the bound it is settled, not delivered; recipients are revalidated at dispatch | `executed-passed` | `tests/g06/test_g06_cp02_alerts.py` (23) | `NOTIFICATION_CLAIM_TTL_S`; revoked recipient refused at dispatch. |
| G06-A04 | No delivery may be claimed without a configured provider (G04) | `executed-refused-as-designed` | `tests/g06/test_g06_cp02_alerts.py` (23) | `provider_unavailable` is reported as `provider_unavailable`. Real delivery: see §3 B3. |
| G06-J1–J6 | Complete J1–J6 through real product entry points — identity/scope, registry-selected routing, model eligibility/availability, dependent/unavailable branches, durable results and history, irrigation independent of the climate model, camera receipt/alert correspondence (V4 G06 row) | `executed-passed` (J1–J6) with `environment-blocked` sub-branches | `tests/g06/test_g06_cp03_journeys.py` (15) | All six journeys HTTP 200 through `POST /api/v1/workflow/evaluate` with a real session and a real allocation scope; no physical actuation anywhere. Model-dependent branches are reported unavailable rather than substituted. See `G06_CP05_CONSOLIDATED_PACKET.md` §1. |
| G06-J7 | Both irrigation windows evaluated in software, independent of the climate model | `executed-passed` | `tests/g06/test_g06_cp03_journeys.py`, `tests/g04/*` regression | `rule4_independent = {evaluated: True, independent_of_climate_model: True, pump_command_sent: False}` on J3/J6. |
| G06-D01 | Scheduler autonomy: restart recovery, lease fencing, idempotency across restarts (G02) | `executed-passed` | `tests/g06/test_g06_cp04_autonomy.py` (9) | Recovered state is a *new object graph over the same durable files*; recovery is a declared sweep, never an implicit side effect of claiming. |
| G06-D02 | Outbox/notification autonomy: claimed notifications survive restart, delivered ones are not re-delivered (G02/G04) | `executed-passed` | `tests/g06/test_g06_cp04_autonomy.py` (9) | Duplicate producer events collapse to one alert with many occurrences. |
| G06-D03 | Revocation is authoritative mid-flight (G01/G04) | `executed-passed` | `tests/g06/test_g06_cp04_autonomy.py` (9) | `AUTHORITY_REVOKED`; the revoked session is gone from the durable store, not just from a cache. |
| G06-D04 | A producer subsystem may degrade without taking the alert plane, or the product, with it (G03/G04) | `executed-passed` | `tests/g06/test_g06_cp04_autonomy.py` (9) | G03 camera degradation is durable (`inference_degraded`) and admitted only from re-readable evidence. |
| G06-D05 | A6 operation reconciliation over the operations the campaign actually performed (G04) | `executed-passed` | `tests/g06/test_g06_cp04_autonomy.py` (9) | The population pin `G04_CAMPAIGN_OPENS=59` and `undeclared_observed == []`; a drift fails the verdict instead of being absorbed. |
| G06-E1 | Real inference on the canonical P1 runtime (V4 G06 row "real inference where supported"; `G03_CANONICAL_A06`) | `environment-blocked` | none | `torch`, `numpy`, `ultralytics`, `cv2` are absent from this host. See §3 B1. |
| G06-E2 | Real camera capture / leaf-image disease branch | `environment-blocked` | refusal pinned in `test_g06_cp03_journeys.py` | J3 reports `awaiting_leaf_image` + `disease_model_no_image`. No image is fabricated. |
| G06-E3 | Real push delivery to a registered recipient | `not-claimed` | refusal pinned in `test_g06_cp02_alerts.py` | No authorized APNs/FCM credential exists in this environment. §3 B3. |
| G06-E4 | Physical actuation (pump/valve/MCU), `PHYSICAL_ENABLEMENT` | `not-claimed` | refusal pinned in every journey record | `safety = {actuator_execution_performed: False, pump_command_sent: False, automatic_treatment: False, hardware_connected: False}`. |
| G06-E5 | Climate cycle over six cadenced readings | `environment-blocked` | refusal pinned in `test_g06_cp03_journeys.py` | `POST /api/v1/readings` is `TRUSTED_INTERNAL_ENFORCED` and no trusted adapter token is provisioned here. §3 B5. |
| G06-E6 | Flutter client / GUI journey presets (V4 G06 row, GUI column) | `not-claimed` | none | No Flutter sources or build in this environment. Backend contract only. |

## 2. Corrections this checkpoint carries

| Correction | Where | Evidence |
| --- | --- | --- |
| Maintenance-capability authenticity (a constructed `MaintenanceGrant` must not authorize) | `services/g01/operational_authority.py` | `tests/g06/test_g06_cp01_r1_capability.py` (14) |
| Indicator/producer evidence correspondence (allowlist membership is not proof) | `services/g04/{facts,lifecycle,store,constants}.py` | `tests/g06/test_g06_cp02_r1_correspondence.py` (21) |

Both corrections are recorded in `G06_CP01_CP02_R1_CORRECTION_RECORD.md`, including the negative controls
that must keep failing and the positive controls that must keep passing.

## 3. Genuine blockers and external dependencies

None of these is worked around, simulated, or reported as satisfied.

| ID | Blocker | Evidence of the blocker | Consequence for G06 |
| --- | --- | --- | --- |
| B1 | Canonical P1 inference runtime absent on this host | `import torch / numpy / ultralytics / cv2` → `ModuleNotFoundError` on `3.11.2` (`/home/user/g03-runtime/venv/bin/python`) | No real model inference, no canonical A06 qualification; `G03_CANONICAL_A06=OPEN_ENVIRONMENT_BLOCKED` stands. `real_model_inference = 0` in every journey record. |
| B2 | Canonical G03 A06 payload absent from this host | measured 2026-12-17: `/home/user/p1s17-runtime` and `/home/user/p1s17-broker` absent; no `python3.12` binary anywhere under `/usr/bin`, `/home/user`, `/opt` (depth 3); the `parallel/p1-runtime-recovery` machinery is not in this checkout; the G01 S17 export is a receipt set (868 files, no executable payload). Free space is now **17.6 GiB** (18,925,228,032 B) against the pipeline's 15 GiB gate, so space is no longer the binding constraint — the payload's absence is. | G03 acceptance stays `FALSE_PENDING_CANONICAL_QUALIFICATION`; recovery is S02 work on a qualified environment and was **not** attempted here. |
| B3 | No authorized push provider credential (APNs/FCM) | `AlertLifecycle` reports `provider_unavailable`; CP04 uses an explicitly labelled dispatcher double | No delivery is claimed, ever, for any alert in this candidate. |
| B4 | No camera hardware and no privileged capture path | G03 capture is exercised through its own durable stage logic; J3 reports `awaiting_leaf_image` | Camera receipt/alert *correspondence* is proven; real capture is not. |
| B5 | Trusted internal adapter credential not provisioned; `POST /api/v1/readings` refuses user sessions | CP03 control `test_the_readings_ingress_is_not_reachable_from_a_user_session` | The six-reading buffer cannot be opened, so the climate cycle is honestly `awaiting_six_cadenced_readings` with `received: 0`. |
| B6 | `POST /api/v1/workflow/evaluate` is not classified in the route policy and is reachable anonymously | `services/g01/route_policy.POLICY` has no entry; `classify()` → `None`; CP03 control asserts the observed 200 | Pinned as a finding for CP05/central review. Not fixed here: G06 does not own the route policy, and silently inventing a policy entry would change an accepted boundary outside this directive. |
| B7 | Root-level collection errors from missing third-party modules (`jsonschema`, `numpy`, `torch`, `database_isolation`) | 9 collection errors, pre-existing and identical before this checkpoint | The consolidated G06 regression selects executable suites explicitly (see §4) rather than pretending a green whole-repo run. |

### 3.1 Mapping onto the inherited closure register (G05 `campaign_summary.json`)

G05 handed forward ten carried dependencies. Their state **in this candidate** is:

| Inherited id | Item | State in this candidate | Note |
| --- | --- | --- | --- |
| DEP-01 | canonical A06 qualification | `carried` | B1/B2; S02 runbook step 2 |
| DEP-02 | actual model-runtime regression (torch/ultralytics) | `carried` | B1; S02 runbook step 4 |
| DEP-03 | approved alert-specific permission and scope authority contracts | **closed in candidate** | CP02 alert permission family (G06-A01) |
| DEP-04 | authoritative health-fact provenance, incl. fabricated labels | **closed in candidate** | CP02 + R1 readback (G06-A02) |
| DEP-05 | mandatory node/scope correspondence, refusal when scope absent | **closed in candidate** | `g04_node_assignment`, `NODE_NOT_ASSIGNED` |
| DEP-06 | notification authorization and claim validity at dispatch | **closed in candidate** | CP02 claim bound + recipient revalidation (G06-A03) |
| DEP-07 | remaining producer/sensor/notification integration dependencies | `carried` (partially reduced) | delivery and hardware remain B3/B4 |
| DEP-08 | in-process registry mutations carried no principal | **closed in candidate** | CP01 + R1 (G06-L01/L02) |
| DEP-09 | real inference over shipped crop weights not executable here | `environment-blocked` | B1 |
| DEP-10 | no physical transport; disabled adapter is the production default | `by-design` | `PHYSICAL_ENABLEMENT=FALSE` |

"Closed in candidate" means *the boundary is now enforced and controlled*; it does **not** mean accepted.
Acceptance of these closures is Central's decision, and G04/G05/G06 remain unaccepted.

## 4. Regression evidence used by this ledger

```
combined (tests/g01, tests/g02, tests/g04, tests/g05, tests/g06,
          test_core_lifecycle_unified.py, test_unified_workflow_phase3.py,
          test_m3_c_workflow.py, test_api_smoke.py)
        → 830 passed, 26 skipped, 0 failed          (143 s, exit 0)

tests/g06                                        → 103 passed
tests/g03                                        → 14 failed, 102 passed
```

The `tests/g03` failures are pre-existing and environment-caused (B1); they are unchanged by this
checkpoint and are **not** counted as anything but open. They are reproduced with the exact command in
`G06_CP05_CONSOLIDATED_PACKET.md` §4.

## 5. Claims explicitly not made

- No real model inference, no canonical A06 qualification, no G03 acceptance.
- No notification delivered, no push provider exercised, no recipient reached.
- No camera hardware, no leaf image, no disease prediction.
- No physical actuation of any kind; `PHYSICAL_ENABLEMENT=FALSE`.
- No Flutter client, GUI journey preset, or client-side rendered workflow.
- No route-policy change; the anonymous `/api/v1/workflow/evaluate` finding (B6) is reported, not resolved.
- No acceptance for G04, G05 or G06; no movement of `GATE_SW_ACCEPTED`, `GATE_FULL_ACCEPTED`, `TERM1_ACCEPTED`.
- No unsupported P1 recovery was attempted on unchanged inadequate host conditions.
