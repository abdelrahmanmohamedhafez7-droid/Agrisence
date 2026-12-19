# G06 CP01 — correction record (bounded candidate evidence)

**Directive:** GC-G06-S01, checkpoint CP01.
**Status of this document:** additive candidate evidence. It does **not** move any acceptance flag.
**Flags carried unchanged:** `G03_CANONICAL_A06=OPEN_ENVIRONMENT_BLOCKED`, `GATE_SW_ACCEPTED=FALSE`,
`GATE_FULL_ACCEPTED=FALSE`, `TERM1_ACCEPTED=FALSE`, `PHYSICAL_ENABLEMENT=FALSE`,
`G04_ACCEPTED=FALSE_PENDING_INTEGRATED_QUALIFICATION`,
`G05_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW`.

## 1. What was corrected

Two G05 findings, and only these two, were closed **inside the candidate**.

### (a) registry authorization

`agrisense/model_lifecycle.py` and `services/core_component_registry.py` exposed in-process mutators
with **no principal at all**. Every authorization guarantee therefore rested on the HTTP boundary: a
caller inside the process could register, activate, roll back or remove a released artifact.

Central rejected the first proposal — an **optional** `actor=None` parameter — because an optional
parameter is a fail-open mechanism: a caller that forgets it keeps the old, unguarded behaviour. The
accepted shape is closed by construction:

* `services/g01/operational_authority.py::require_operational(operation=, target=, actor=, maintenance=)`
  returns an authority mode or raises `OperationalAuthorityError`. It is called **before** any read or
  mutation in `register`, `activate`, `rollback` and `remove`;
* a **verified actor** is admitted only through the accepted G01 authority
  (`G01Authority.require(actor, "assets:write")`). A bare string is resolved by G01's own
  `resolve_session`; anything else is `AUTHORITY_REQUIRED`. There is no boolean, no default and no
  "trusted caller" path;
* the second door is `offline_maintenance(operation=, target=, reason=)`: a **single-use,
  operation-and-target-bound** grant, issued only when `AGRISENSE_OFFLINE_MAINTENANCE=1`, refused on
  a production deployment (`AGRISENSE_DEPLOYMENT`), refused without a declared reason, and audited
  (one row at issue, one row if it is abandoned unused) at `data/offline_maintenance_audit.jsonl`;
* every history row now carries `authority_mode`, `authority_grant`, `authority_principal`, so the
  registry's own audit trail says *who* authorized each change. `model_lifecycle` gained the missing
  `rollback` operation and `previous_active` tracking.

**No second authorization system was introduced.** The actor path calls the accepted G01 matrix; the
maintenance path is a local, explicitly-isolated capability that never touches a network route.

### (b) rule routing

`api/unified_workflow.py` imported `rules.rule1_soil_analysis` directly, so the version the registry
had **activated** was not necessarily the version that answered a request — a registry-only
activation is a claim, not a route.

Rule 1 is now executed as `invoke("rule1", rule1_payload)` through the reviewed lifecycle, and the
response carries the route it used:

```json
"rule1_routing": {"component_key": "<active key>",
                  "route": "services.core_component_registry.invoke",
                  "direct_module_import": false}
```

The two optional auxiliaries (`assess_nutrition`, `analyze_texture`) resolve from the **active**
rule1 version's module when it exposes them, and otherwise from the pinned reviewed helper modules —
with the resolution recorded in `rule1_auxiliary.{nutrition,texture}`. No scientific rule was
rewritten, and no pinned R1–R5 artifact was altered.

## 2. Exact change inventory

| File | Change |
| --- | --- |
| `services/g01/operational_authority.py` | **new**: `require_operational`, `offline_maintenance`, `MaintenanceGrant`, `stamp` |
| `agrisense/model_lifecycle.py` | authority parameter on `register`/`activate`; **new** `rollback`; `previous_active` in the atomic registry write; CLI `--reason` |
| `services/core_component_registry.py` | authority gate in `register`/`activate`/`rollback`/`remove` (before any read/mutation); `_commit(..., authority=)` stamps the history row; **new** `active_module(name)`; CLI `--reason` + offline wrapping for the four mutating subcommands |
| `api/unified_workflow.py` | Rule 1 dispatched via `invoke`; `rule1_routing`; `_active_rule1_auxiliary`; `rule1_auxiliary`; the direct `analyze_soil` import removed |

## 3. Consumer analysis (inventory, not a broad grant)

| Consumer | Before | Now |
| --- | --- | --- |
| `api/unified_workflow.py` | direct module import (bypass) | `invoke("rule1", …)` |
| `services/g05/models.py`, `services/g05/rules.py` | called the registry mutators bare | declare `offline_maintenance` around each mutator, including the negative controls |
| `tests/test_core_lifecycle_unified.py`, `tests/g05/*` | called the mutators bare | declare a grant (`_grant`) or, for the G05 suite as a whole, an autouse offline fixture |
| CLI (`python -m services.core_component_registry …`) | no principal | `--reason` required; the grant is opened around the single action |
| HTTP routes | already authorized | unchanged; no route gained a permission |

`services/g05/inventory.py::cp00_inventory()` re-run after the correction reports: registry-invoked
components `["rule1","rule4"]`, direct module imports only the two auxiliaries
(`rules.nutrition_assessment.assess_nutrition`, `rules.soil_texture.analyze_texture`),
`authorization_gap_controls().in_process_mutations_without_permission_argument == []`.

## 4. Controls executed for this checkpoint (all in `tests/g06/`)

`tests/g06/test_g06_cp01_authority.py` — **14 passed**

| Control | What it proves |
| --- | --- |
| `test_a_mutator_with_no_authority_argument_refuses_and_changes_nothing` (×4) | each mutator refuses with `AUTHORITY_REQUIRED`, and the registry bytes, history rows and audit rows are unchanged |
| `test_the_refusal_code_names_the_operation_and_the_target_it_protected` | the refusal identifies what it protected and points at a grant, not at another argument |
| `test_an_actor_that_is_not_a_verified_session_is_refused` | a typed name is not a principal |
| `test_a_forged_grant_object_is_not_a_grant` | a dictionary cannot impersonate a capability |
| `test_offline_maintenance_requires_the_switch_to_be_set_deliberately` | no ambient capability |
| `test_offline_maintenance_is_refused_on_a_production_deployment` | the offline door closes in production |
| `test_offline_maintenance_must_declare_why_it_exists` | no undeclared capability |
| `test_a_grant_is_single_use_and_bound_to_one_operation_and_target` | reuse and retargeting both refuse; the audit row exists |
| `test_an_authorized_isolated_activation_records_the_authority_it_used` | authorized activation succeeds and the history names the mode and grant |
| `test_the_whole_activation_history_is_conserved_and_replayable` | one row per mutation, each backup is the prior state, the chain is consistent |
| `test_an_operational_actor_is_accepted_by_the_same_gate_as_the_grant` | the actor path uses the accepted G01 authority (real login, `usr-…` principal) |

`tests/g06/test_g06_cp01_routing.py` — **7 passed**

| Control | What it proves |
| --- | --- |
| `test_the_workflow_executes_the_version_the_registry_has_active` | the served response carries the activated plugin's stamp **and** the matching route |
| `test_the_shipped_builtin_serves_when_it_is_the_active_version` | negative control: no stamp can appear when nothing is activated |
| `test_an_in_flight_rule1_call_is_pinned_to_the_version_it_started_with` | a competing activation during an in-flight call does not change that call's answer; the next call does use the new version |
| `test_rollback_moves_the_route_without_a_code_edit` | rollback changes the route and the content |
| `test_the_auxiliaries_report_which_module_served_them` | auxiliary provenance is reported, not assumed |
| `test_a_genuinely_separate_process_reads_the_activated_version_from_disk` | **a real second and third interpreter** (distinct pids) read the activated version from the registry file, and agree with the in-process workflow. Cache clearing is not a restart; this is a restart |
| `test_the_workflow_never_reaches_into_the_rule_module_directly` | the correction is structural, not incidental |

## 5. Evidence class (machine-derived, split)

| Class | Count |
| --- | --- |
| executed and passed (CP01 controls) | 21 |
| executed with synthetic scope (fixture authority, fixture G03/G02 allocations) | 21 of those 21 |
| genuinely executed against real inference | 0 — the model runtime remains absent on this host |
| environment-blocked | model-plane activation/rollback through the API (torch absent) |
| not executed | none claimed |

The 21 controls exercise **registry and workflow mechanics on a synthetic allocation**, with an
explicitly labelled synthetic fixture authority, and with real G01 sessions where the actor path is
under test. That is engineering evidence for the correction; it is not scientific validation and it
is not an acceptance of G04, G05 or G06.

## 6. Regression evidence (rerun only where the changed path requires it)

```
tests/g01 tests/g02 tests/g04 tests/g05 tests/g06 tests/test_core_lifecycle_unified.py
tests/test_unified_workflow_phase3.py tests/test_m3_c_workflow.py tests/test_api_smoke.py
→ 768 passed, 26 skipped
```

`tests/g03` was rerun and shows **14 failures that are identical at the base commit `38dc338d`** in a
detached worktree; they are caused by the absent `torch`/`ultralytics` runtime, not by this
correction. They are recorded as environment-blocked, not as regressions, and not as passes.

## 7. What this checkpoint does not claim

* no real model inference was executed, and none is claimed;
* the actor path was exercised with a real G01 session, but no production principal was created;
* the offline capability is a *test/maintenance* capability and was never used on a production
  deployment, so its production refusal is proven by control, not by exercise;
* model-plane rollback is single-level (`previous_active`); no multi-level history is claimed.
