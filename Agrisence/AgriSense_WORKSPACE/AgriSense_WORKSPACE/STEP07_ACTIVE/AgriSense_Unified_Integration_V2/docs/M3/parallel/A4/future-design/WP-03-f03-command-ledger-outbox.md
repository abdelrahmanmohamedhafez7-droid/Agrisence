# WP-03 — F03 — Command ledger, transactional outbox, reconciliation

Status: PLANNED (future work package; design/test plan only) · Lane: A4 (preparation) · Baseline: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (`parallel/integration-preparation`).

> This is a downstream work package prepared by the A4 integration lane. It performs NO executable production change (NO_DOWNSTREAM_IMPLEMENTATION). Execution happens only at its named gate with owner/coordinator authorization. Contract status vocabulary: `IMPLEMENTED_AT_R12` / `REFERENCE_OFFLINE_ONLY` / `PLANNED` / `BLOCKED` / `FIXTURE_ONLY` (implementation vs evidence status always kept separate).

## 1. Purpose and scope

F03 prepares the downstream stage named by V4 and the A4 handoff §A4-05 table. Scope of THIS package: an exact, source-grounded crosswalk (current assets, prerequisites, open decisions, candidate data/contracts, test obligations, DoD) so the future stage executes without re-discovery or re-design. Handoff-doc §A4-05 table text transcribed at A4-05 execution time (the uploaded handoff document lives outside the repository); quotations below are the lane's recorded copy.

## 2. Source paths and symbols to reuse — source paths and symbols to reuse

All paths are relative to the backend root at the frozen baseline; hashes computed at build time (a missing citation fails the build):

| Path | Role | sha256 @ baseline | Bytes |
|---|---|---|---|
| `services/pump_simulation.py` | accepted pump simulation service (reuse base, NOT command authority) | `dd3bb264d0252ee2a18baf49577df625f029dbf53080a362139fb1d8be1ff24d` | 132559 |
| `services/vent_controller.py` | accepted vent controller (A/B identity, modern/legacy precedence precedent) | `79e729d03c1e59826da52cf96a3d2032f3100240b8b811134f84fe38cee3fb6b` | 90477 |
| `iot/f01_contracts.py` | F01 command/ack/result structural validation (kind+direction binding) | `2798037d7aad2626723f629da272a2e69f1ff33de180b95a8661a8f9b0a58452` | 32912 |
| `contracts/f01/vectors/v2/vectors.json` | vectors: command_pump, command_window_a/b, result*, ack*, run_result_for_stop, stop_result_for_run, result_pump_stop_unknown | `2574c4c2128c9a9427952db2538d91d8b5d438e3acfd7f95547439284e215848` | 88387 |
| `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` | V4 §6.4 F03 scope | `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d` | 71112 |
| `docs/M3/parallel/A4/packages/embedded/resource-ids.json` | A4-03 logical A/B resource ids + binding_revision matching discipline | `674e3e7b5620c3373e0285087d439306fb8c5c2c0f097d21baff2a9a27e6a1ea` | 3701 |

## 3. Current code/assets at the R12 baseline

R12 pump/vent behavior lives in simulation services reached through REST routes (A4-01: 61 routes; pump-simulation/vent-simulation families IMPLEMENTED_AT_R12) with actuation disabled everywhere (physical actuation BLOCKED). There is NO command ledger, no transactional outbox, no ACK/result expiry, no reconciliation worker at R12 (A4-01 records F03 endpoints as PLANNED).

## 4. Accepted predecessors and evidence

F02 acceptance is the named predecessor, plus 'command design reviewed' (handoff gate column). F01 command/ack/result vector suite and the accepted simulation services are the reusable base.

## 5. Prerequisites and execution gate

Execution gate (handoff): 'F02 accepted and command design reviewed'. Prerequisites: durable ingestion (B4) for result/ack paths; reviewed command design distinguishing simulation commands from any future physical authority (Gate D NOT_VERIFIED).

## 6. Boundaries and prohibitions

No ledger/outbox implementation in A4. No physical actuation claims (PHYSICAL_ACTUATION=NOT_AUTHORIZED). Simulation envelopes must keep simulated:true / physical_pump_command:false / actuation_enabled:false discipline (A4-02/A4-03). No silent state transitions; unknown outcomes stay unknown until evidenced.

## 7. Open decisions (owner/coordinator)

Owner/coordinator: command design review outcome; whether F03 precedes or parallels F04 transport work; expiry/stop semantics for unknown results (F01 vectors already encode result_pump_stop_unknown expectations).

## 8. Candidate data and contract changes (proposals only)

Candidate (proposal only): command ledger rows keyed (node_id, boot_id, binding_revision, resource_id, sequence) with transactional outbox for downstream delivery; ACK/result expiry policy; reconciliation worker resolving pending commands; idempotent replay per A4-03 gap-duplicate-replay semantics. Resource ids reuse the A4-03 logical A/B split.

## 9. Test obligations

Handoff 'Outputs now' (transcribed): command ledger/outbox/ACK/result/expiry/unknown stop, pump/A/B scoping, idempotence/recovery design delta. Concretely: command→ack→result happy path; missing ack (expiry); result after binding_revision change (conflict); duplicate command idempotence; stop-unknown reconciliation (run_result_for_stop / stop_result_for_run vectors); A/B cross-satisfaction impossibility (pump_a result never closes pump_b command); outbox atomicity with ledger commit; restart recovery of pending commands.

## 10. Evidence and definition of done

DoD: design delta documented against accepted simulation services (no duplicate controller architecture — handoff §S3 constraint); every s9 case specified with F01 vector or schema anchor; reconciliation invariants provable; no physical authority anywhere in the design.

## 11. Dependencies on other lanes/workstreams

A1 lane: shared versioned safety contract governs any future command authority semantics; A4 prepares fixtures only. Central integration: execution. F02-C: result/ack freshness inputs.

## 12. Risks and failure modes

Split-brain outbox (mitigation: transactional commit tests); expiry racing with late results (mitigation: deterministic time + vector-anchored cases); A/B identity confusion (mitigation: resource-id-keyed matching tests); invented physical completion (mitigation: forbidden-claim scan like A4-03/A4-04 checkers).

## 13. Distinctions from similarly named or related work

F03 != R12 pump/vent simulation REST services (ledger is durability+authority infrastructure, not a controller rewrite); F03 != F04 (ledger is in-process; transport delivery is F04); F03 != G02 (scheduler orchestration).

## 14. Status vocabulary and non-commitment

Package status: PLANNED. Evidence status of THIS document: source-grounded crosswalk at `d57dfd05`; no execution evidence exists or is claimed. Preparation artifacts (A4-01 inventory, A4-02/A4-03 packages, A4-04 GUI fixtures) are REFERENCE_OFFLINE_ONLY / FIXTURE_ONLY inputs, never acceptance evidence for this package. Nothing here commits any lane, gate, owner or timeline; the central coordinator and owner decide execution. PHYSICAL_ACTUATION=NOT_AUTHORIZED; MERGE=NOT_AUTHORIZED.
