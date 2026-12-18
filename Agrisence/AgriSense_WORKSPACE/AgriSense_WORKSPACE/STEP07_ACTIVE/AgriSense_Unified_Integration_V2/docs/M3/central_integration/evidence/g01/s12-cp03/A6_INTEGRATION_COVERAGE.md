# GC-S12 CP03 — A6 integration coverage on the actual consumers

`CHECKPOINT`: `S12-CP03`
`DATE`: 2026-12-18
`STATUS`: `A6_INT_01=IMPLEMENTED_CANDIDATE_HOST_TESTED_NOT_NATIVE_QUALIFIED`
`SCOPE`: extend the reconciler's coverage to real authoritative operations; account for
refused required operations; record what is still open. The S02 reconciler is **preserved**:
no predicate was relaxed, replaced or re-implemented.

## 1. What §7 asked for, and what is now measured

| §7 family | Before S12-CP03 | Now | How it is observed |
| --- | --- | --- | --- |
| device authority lookup | raw `sqlite3.connect` (unobserved) | **OBSERVED** | F03 ledger open, then `iot.f03_connected.current_authority` (the accepted resolver) |
| G01 identity/ownership | authority ledger only | **OBSERVED** | G01 authority open, then `device_authority.binding_for`'s own query on that connection |
| device ownership lookup | raw connect | **OBSERVED** | same consumer, explicit observed connection |
| migration inventory | managed but not in an integration population | **OBSERVED** | application store open, then the P5 `describe` primitive |
| migration verification | managed | **OBSERVED** | application store open, then the single canonical serializer |
| snapshot source | outside the population | **OBSERVED** | live store open; the online backup runs **on that connection** |
| snapshot destination | outside the population | **OBSERVED** | **child** open of the produced snapshot, parented to the source |
| coordinated backup | not observed | **PARTIAL** | source opened, verified and closed; produced artifact opened as a **child**; the copy loop itself is file-level and not observed |
| restore | not observed | **OBSERVED** | restored domain opened from the manifest-verified backup |
| interrupted recovery | not observed | **NOT_COVERED** | the coordinator's verification is still read-only file-level digest work |
| unrelated probe connections | — | **none** | the campaign opens only the databases named by the plan |

`A6_ACTUAL_CONNECTION_COVERAGE=PARTIAL` (8 of 9 families observed, coordinated backup
partial, interrupted recovery not covered). `A6_NATIVE_QUALIFICATION=FALSE`; this is host
evidence only.

## 2. The campaign

`services/g01/a6_integration.py` — `run_integration_campaign(root, node_id=...)`.

* The **plan is declared before execution**: ten operations, eight parents, two children,
  sealed by the instrumentation (`declare_expected`). A verdict therefore cannot be
  manufactured from whatever happened to be observed.
* Every successful open must carry exactly one attestation, every failed open exactly one
  failure record, every child must name a real parent, and no stage failure may exist — the
  accepted predicates, unchanged.
* Each family runs inside `attempt(...)`: a refusal is recorded in the family result **and**
  accounted in the population. A refused required operation cannot disappear.
* The application store's source connection is closed before the coordinator takes its
  exclusive lease. This is the drain rule working as designed: an in-flight authoritative
  operation may not straddle a maintenance boundary, so the campaign does not try to.

## 3. Refused operations are now accounted (was: silently lost)

`G01PolicyError` now derives from `PolicyRefusal`
(`services/g01/sqlite_open_reconciliation.py`), so `managed_connection` records:

* one failed observation (`outcome=failed`, the real `operation_id`),
* one failure record (`kind=G01PolicyError`),
* one stage failure carrying the **exact refusal cause** and `refusal: True`.

Before this change a policy refusal was raised before `sqlite3.connect` and produced no
record at all, so the refused operation vanished from the reconciled population and the
verdict described a campaign that never happened. Control:
`test_d02_a_refused_required_operation_is_accounted_not_lost`.

## 4. Controls

`tests/g01/test_a6_integration.py` — **6 passed**:

| Control | What it establishes |
| --- | --- |
| `test_the_campaign_reconciles_the_real_population` | verdict ok; 10 operations, 8 roots, 2 children, 0 failures |
| `test_every_covered_family_reports_a_real_result` | every family returns a real answer from the real consumer (users ≥ 1, authority resolved, binding found, digest verified, snapshot tables, backup domains, restore integrity) |
| `test_the_snapshot_destination_is_a_real_child_of_the_source` | the destination open is attributable to the source open |
| `test_the_campaign_declares_its_plan_before_running` | the plan is fixed and pre-declared, not derived from observations |
| `test_the_coverage_map_names_its_own_gaps` | interrupted recovery is reported `NOT_COVERED`, backup `PARTIAL` |
| `test_a_refused_family_is_an_accounted_failure_not_a_silent_gap` | a malformed ownership state refuses the families, and the verdict is **not** ok |

No control is satisfied by a foreign-lock fixture: the refusals come from the real
maintenance boundary, and the positives come from real operations on a real allocation.

## 5. Population (host, `-B`, `PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`)

| Population | Result |
| --- | --- |
| G01 + 10 adjacent suites | **430 passed**, 0 failures, 0 errors, 0 skips (`junit-g01-s12-cp03-host.xml`) |
| `tests/g01/` alone | 301 passed (S11: 286 → CP02: 295 → CP03: 301) |

The two nonpasses recorded at CP02 are unchanged and are not claimed green here:
`tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one`
(environment-limited: no `paho` on this host; runs at CP04 with the approved broker-client
path) and `tests/test_f03_b07_matrix.py::test_B07_R14_no_actuation_or_network_symbol_exists`
(pre-existing module-set condition owned by the F03 lane).

## 6. Still open after CP03

* `interrupted recovery` coverage — the coordinator's verification opens must become
  observable before `A6_ACTUAL_CONNECTION_COVERAGE` can be `COMPLETE`.
* `A5_R1_Q02` — wrapper/containment controls and their applicability evidence are **not**
  completed here. `A5_R1_Q02=NOT_QUALIFIED`.
* Native qualification, the C13-bound A06 rebind, and the connected-device positive remain
  CP04 work, gated on the recovery's verified C13.

## 7. Non-claims

`A06 success ≠ A6_INT_01 closure`. `A6_INT_01=IMPLEMENTED_CANDIDATE_HOST_TESTED_NOT_NATIVE_QUALIFIED`.
`G01_ACCEPTED=FALSE`, `GATE_SW=FALSE`, `GATE_FULL=FALSE`, `PHYSICAL_ENABLEMENT=FALSE`.
