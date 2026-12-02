# WP-02 — F02-C — Independent durable freshness/recovery status

Status: PLANNED (future work package; design/test plan only) · Lane: A4 (preparation) · Baseline: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (`parallel/integration-preparation`).

> This is a downstream work package prepared by the A4 integration lane. It performs NO executable production change (NO_DOWNSTREAM_IMPLEMENTATION). Execution happens only at its named gate with owner/coordinator authorization. Contract status vocabulary: `IMPLEMENTED_AT_R12` / `REFERENCE_OFFLINE_ONLY` / `PLANNED` / `BLOCKED` / `FIXTURE_ONLY` (implementation vs evidence status always kept separate).

## 1. Purpose and scope

F02-C prepares the downstream stage named by V4 and the A4 handoff §A4-05 table. Scope of THIS package: an exact, source-grounded crosswalk (current assets, prerequisites, open decisions, candidate data/contracts, test obligations, DoD) so the future stage executes without re-discovery or re-design. Handoff-doc §A4-05 table text transcribed at A4-05 execution time (the uploaded handoff document lives outside the repository); quotations below are the lane's recorded copy.

## 2. Source paths and symbols to reuse — source paths and symbols to reuse

All paths are relative to the backend root at the frozen baseline; hashes computed at build time (a missing citation fails the build):

| Path | Role | sha256 @ baseline | Bytes |
|---|---|---|---|
| `iot/f02_database.py` | durable primitives F02-C builds on | `17f5556fa6464618e683d8e467a1caca8a234d9c2235ba3f811c6c4626ed8fc7` | 19157 |
| `iot/f02_managed_database.py` | managed layer (leases/cursors reuse base) | `fc2a639362a6f11c30588dbc0bb4cbdd5556aa1aaa8753252aa06ff5936f8d1f` | 10999 |
| `iot/f02_schema.py` | iot_stream_cursor, iot_observation, iot_sequence_gap tables | `527def199f1aa4b752b7955be7fe8842f213b80b3e322f847a70320047ef97c3` | 28547 |
| `docs/M3/M3_F_F02_A_DURABLE_IOT_PERSISTENCE_DESIGN.md` | F02-A design (F02-C blueprint section) | `d4f385de94ddc56579177d7f06c840235ab43a4e22e78ac2b410e7656151e4b3` | 43589 |
| `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` | V4 §6.3 F02-C scope (status worker, deterministic time, offline != stopped) | `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d` | 71112 |
| `api/unified_workflow.py` | R12 request-path freshness precedent (cycle buffer/age rules; stale never screened as current) | `d23808a6b93e9cffe177cae64c07668d3745e82e31de7592cca7e81ffed0029b` | 85838 |

## 3. Current code/assets at the R12 baseline

R12 has no independent status worker: freshness today is computed inside request-triggered paths (cycle buffer <6 readings / MAX_INPUT_AGE_SECONDS=600 discipline in api/unified_workflow.py and app.py handlers). No durable receipt-time vs source-clock separation exists at runtime; A4-01 lists F02-C status endpoints as PLANNED (no R12 surface).

## 4. Accepted predecessors and evidence

B4 acceptance is the named predecessor (handoff gate column). F02-A design review and accepted B-layer schema evidence are inputs.

## 5. Prerequisites and execution gate

Execution gate (handoff): 'B4 accepted'. Prerequisites: durable ingestion producing accepted receipts with server receipt times; review of scheduling/lease/outbox/clock policies BEFORE implementation (V4 §6.3 explicit).

## 6. Boundaries and prohibitions

No worker/scheduler implementation in A4. No UI polling design (worker must be independent of user requests). No assumption that offline means pump stopped (V4 §6.3). No physical state claims. Do not merge F02-C into G02 orchestration (V4 keeps them separate).

## 7. Open decisions (owner/coordinator)

Owner decisions outstanding: final DB engine/hosting (affects lease durability), retention policy. Coordinator must confirm the lease/outbox policy review outcome before execution.

## 8. Candidate data and contract changes (proposals only)

Candidate (proposal only): scoped status surface (device online/degraded/offline/unknown; per-channel freshness) computed by a worker over durable accepted receipts, distinguishing device-claimed state from server liveness; late data never overwrites newer eligible projection; duplicate never refreshes freshness (V4 §6.3).

## 9. Test obligations

Handoff 'Outputs now' (transcribed): freshness/receipt/source clock, stale session, late/duplicate, leases/race/restart, offline != stopped test plan. Concretely: trusted receipt time vs source timestamp divergence; clock regression/future-dated claims; stale session/binding rejection; late-data no-overwrite; duplicate-no-refresh; lease expiry races; worker restart recovery; offline device with pump commanded (status must not claim stopped without evidence); deterministic time injection for all tests.

## 10. Evidence and definition of done

DoD: s9 plan fully specified with expected outcomes per case; worker runs without any UI/API polling; boundary + concurrency cases pass with deterministic clocks; scoped state exposed without cross-scope leakage; evidence on integration candidate SHA.

## 11. Dependencies on other lanes/workstreams

Depends on B4 (WP-01) receipts; central integration owns combined execution; A1 lane unaffected except that status projections must respect the shared versioned safety contract when it lands.

## 12. Risks and failure modes

Lease split-brain (mitigation: single-writer lease tests); clock manipulation hiding staleness (mitigation: dual-clock columns + regression tests); offline misread as physical stop (mitigation: explicit unknown semantics); status storms (mitigation: per-scope cadence caps).

## 13. Distinctions from similarly named or related work

F02-C != G02 (broader autonomous orchestration — V4: 'Separate from G02 broader orchestration'); F02-C != B4 (ingestion vs post-ingest status); F02-C != R12 request-path freshness (which stays as-is until F02-C is accepted).

## 14. Status vocabulary and non-commitment

Package status: PLANNED. Evidence status of THIS document: source-grounded crosswalk at `d57dfd05`; no execution evidence exists or is claimed. Preparation artifacts (A4-01 inventory, A4-02/A4-03 packages, A4-04 GUI fixtures) are REFERENCE_OFFLINE_ONLY / FIXTURE_ONLY inputs, never acceptance evidence for this package. Nothing here commits any lane, gate, owner or timeline; the central coordinator and owner decide execution. PHYSICAL_ACTUATION=NOT_AUTHORIZED; MERGE=NOT_AUTHORIZED.
