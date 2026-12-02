# WP-07 — M3-G02 — Durable autonomous scheduler/workers

Status: PLANNED (future work package; design/test plan only) · Lane: A4 (preparation) · Baseline: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (`parallel/integration-preparation`).

> This is a downstream work package prepared by the A4 integration lane. It performs NO executable production change (NO_DOWNSTREAM_IMPLEMENTATION). Execution happens only at its named gate with owner/coordinator authorization. Contract status vocabulary: `IMPLEMENTED_AT_R12` / `REFERENCE_OFFLINE_ONLY` / `PLANNED` / `BLOCKED` / `FIXTURE_ONLY` (implementation vs evidence status always kept separate).

## 1. Purpose and scope

M3-G02 prepares the downstream stage named by V4 and the A4 handoff §A4-05 table. Scope of THIS package: an exact, source-grounded crosswalk (current assets, prerequisites, open decisions, candidate data/contracts, test obligations, DoD) so the future stage executes without re-discovery or re-design. Handoff-doc §A4-05 table text transcribed at A4-05 execution time (the uploaded handoff document lives outside the repository); quotations below are the lane's recorded copy.

## 2. Source paths and symbols to reuse — source paths and symbols to reuse

All paths are relative to the backend root at the frozen baseline; hashes computed at build time (a missing citation fails the build):

| Path | Role | sha256 @ baseline | Bytes |
|---|---|---|---|
| `api/unified_workflow.py` | R12 posture: request-triggered workflow only; no autonomous execution | `d23808a6b93e9cffe177cae64c07668d3745e82e31de7592cca7e81ffed0029b` | 85838 |
| `config/workflow_graph.json` | workflow graph the scheduler would drive (accepted graph, read-only) | `1ff2c55ce6beb966ebb9bf534066628e8c582ef8c1b69b3b43f03ed42512c49e` | 2301 |
| `iot/f02_schema.py` | iot_stream_cursor/cadence-adjacent durable structures | `527def199f1aa4b752b7955be7fe8842f213b80b3e322f847a70320047ef97c3` | 28547 |
| `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` | V4 §6.7 G02 row + §6.3 'Separate from G02 broader orchestration' | `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d` | 71112 |
| `services/vent_controller.py` | climate-window day/night policy precedent (6<=h<18) a scheduler must respect | `79e729d03c1e59826da52cf96a3d2032f3100240b8b811134f84fe38cee3fb6b` | 90477 |

## 3. Current code/assets at the R12 baseline

R12 cannot run autonomous workflows: the backend executes only when requests trigger it (A4-01: M3-G02 PLANNED, 'Backend currently cannot run autonomous workflows without request triggers'). The workflow graph exists as accepted configuration; no scheduler/worker/broker exists.

## 4. Accepted predecessors and evidence

Named prerequisite (handoff gate): 'actual durable contracts fixed' — i.e., B4/F02-C/F03 durability accepted first.

## 5. Prerequisites and execution gate

Execution gate (handoff): after actual durable contracts are fixed. V4 G02 acceptance: no manual Swagger/API polling or open Flutter needed; concurrent/duplicate jobs safe; scoped cadence; missing model/sensor isolates branch; worker health, deterministic tests and restart recovery.

## 6. Boundaries and prohibitions

No scheduler implementation in A4. No UI-polling design. Missing optional branches must isolate, not erase valid branches (J3/J6 discipline). No physical actuation from scheduled automation without the respective safety gates (Gate D NOT_VERIFIED).

## 7. Open decisions (owner/coordinator)

Coordinator: cadence policy owner sign-off; automation-mode semantics; interaction with F02-C worker boundaries (V4 keeps F02-C separate from G02).

## 8. Candidate data and contract changes (proposals only)

Candidate (proposal only): durable scheduler jobs for climate windows, soil/rules cycles, scoped monitoring, automation modes, capture jobs/status, with restart/reconcile, backoff and dedup — driving the accepted workflow graph without modifying it.

## 9. Test obligations

Handoff G02 'Outputs now' (transcribed): autonomous scheduler jobs, cadence/time/restart/backoff, dependency isolation, no UI polling. Concretely: concurrent duplicate job safety; cadence boundary tests; restart recovery mid-job; backoff storms; branch isolation when a model/sensor is missing; worker health exposure; deterministic-time full-run tests; proof no external poller is required for any journey.

## 10. Evidence and definition of done

DoD: scheduler plan covers every J1–J6 automation touchpoint; concurrency/restart cases specified; branch-isolation behavior matches workflow semantics; no polling dependency; evidence on integration SHA.

## 11. Dependencies on other lanes/workstreams

Depends on durable contracts (WP-01/02/03); A2 capture jobs feed G03 (WP-08); external clients must NOT be required to poll (V4 autonomy rule); central integration executes.

## 12. Risks and failure modes

Job storms/duplication (mitigation: dedup + lease tests); cadence drift across restarts (mitigation: durable cursor anchoring); hidden physical effects from automation (mitigation: actuation-disabled posture unchanged until M4-C); graph mutation by scheduler (mitigation: graph stays read-only input).

## 13. Distinctions from similarly named or related work

IMPORTANT — future M3-G02 (V4 §6.7 autonomous scheduler gate) is DISTINCT from any 'G02' label inside A1 lane's S3 records (A1-internal numbering, no M3 meaning; A4 consumes no A1 moving head). Also distinct: F02-C status worker (V4: 'Separate from G02 broader orchestration') and R12 request-triggered execution (stays until G02 lands).

## 14. Status vocabulary and non-commitment

Package status: PLANNED. Evidence status of THIS document: source-grounded crosswalk at `d57dfd05`; no execution evidence exists or is claimed. Preparation artifacts (A4-01 inventory, A4-02/A4-03 packages, A4-04 GUI fixtures) are REFERENCE_OFFLINE_ONLY / FIXTURE_ONLY inputs, never acceptance evidence for this package. Nothing here commits any lane, gate, owner or timeline; the central coordinator and owner decide execution. PHYSICAL_ACTUATION=NOT_AUTHORIZED; MERGE=NOT_AUTHORIZED.
