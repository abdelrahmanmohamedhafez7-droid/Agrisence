# WP-05 — F05 — IoT integration acceptance gate

Status: PLANNED (future work package; design/test plan only) · Lane: A4 (preparation) · Baseline: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (`parallel/integration-preparation`).

> This is a downstream work package prepared by the A4 integration lane. It performs NO executable production change (NO_DOWNSTREAM_IMPLEMENTATION). Execution happens only at its named gate with owner/coordinator authorization. Contract status vocabulary: `IMPLEMENTED_AT_R12` / `REFERENCE_OFFLINE_ONLY` / `PLANNED` / `BLOCKED` / `FIXTURE_ONLY` (implementation vs evidence status always kept separate).

## 1. Purpose and scope

F05 prepares the downstream stage named by V4 and the A4 handoff §A4-05 table. Scope of THIS package: an exact, source-grounded crosswalk (current assets, prerequisites, open decisions, candidate data/contracts, test obligations, DoD) so the future stage executes without re-discovery or re-design. Handoff-doc §A4-05 table text transcribed at A4-05 execution time (the uploaded handoff document lives outside the repository); quotations below are the lane's recorded copy.

## 2. Source paths and symbols to reuse — source paths and symbols to reuse

All paths are relative to the backend root at the frozen baseline; hashes computed at build time (a missing citation fails the build):

| Path | Role | sha256 @ baseline | Bytes |
|---|---|---|---|
| `contracts/f01/vectors/v1/verify-node.cjs` | accepted Node JCS/SHA verifier (v1) — reuse as acceptance tooling | `c9eebde25f1934b243ede531087a5651715a7357cf4b0451af9ec6caf09f793d` | 1111 |
| `contracts/f01/vectors/v2/verify-node.cjs` | accepted Node JCS/SHA verifier (v2) | `c9eebde25f1934b243ede531087a5651715a7357cf4b0451af9ec6caf09f793d` | 1111 |
| `contracts/f01/vectors/v2/vectors.json` | 54 accepted v3 vectors (accept/reject expectations) | `2574c4c2128c9a9427952db2538d91d8b5d438e3acfd7f95547439284e215848` | 88387 |
| `iot/adapters.py` | DisabledESP32Adapter posture F05 must prove unchanged without transport | `dfefcaa51872c7611a5f003ceff82968686eb92895f2dfe346d042c6ea5943d3` | 5183 |
| `iot/f01_contracts.py` | validator the acceptance gate exercises | `2798037d7aad2626723f629da272a2e69f1ff33de180b95a8661a8f9b0a58452` | 32912 |
| `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` | V4 §6.6 F05 scope + critical path | `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d` | 71112 |

## 3. Current code/assets at the R12 baseline

R12 acceptance assets that exist: the F01 vector suites + verifiers (re-run green by A4-03 at this baseline: v1 47/7, v2 51/3), the F01 validator, and disabled-adapter posture. There is no integrated IoT acceptance run (no transport, no durable ingestion) — F05 is PLANNED.

## 4. Accepted predecessors and evidence

F04 acceptance + transport review are the named predecessors (handoff: 'F05 integrated gate'). B4/F02-C/F03 acceptances feed the integrated surface F05 exercises.

## 5. Prerequisites and execution gate

Execution gate: after F04 and at the F05 integrated gate. Prerequisites: secure transport stub or broker candidate operating; durable ingestion + status worker accepted; command ledger accepted; all conformance vectors unchanged.

## 6. Boundaries and prohibitions

No acceptance execution in A4 (planning only). Do not mark target-client (ESP32/Flutter) interop tested without actual builds (handoff/V4 rule). No physical enablement. F05 must not weaken accepted vector expectations to pass.

## 7. Open decisions (owner/coordinator)

Coordinator: which stub/broker environment F05 runs against; whether clean-host runtime (A3 drafts) is the execution environment; evidence retention location.

## 8. Candidate data and contract changes (proposals only)

Candidate (proposal only): F05 acceptance checklist combining: F01 vector re-verification, ingestion disposition conformance (B4 vocabulary), freshness status correctness (F02-C), command reconciliation invariants (F03), transport negative security tests (F04), and restart/recovery drills. Any contract delta discovered goes through shared change requests.

## 9. Test obligations

Handoff 'Outputs now' (transcribed, F04/F05 row): conformance vectors, negative security tests (with F04). Concretely for F05: integrated positive/negative matrix across ingestion→status→command→transport; vector-suite re-run gates; deterministic-time full-suite execution on the combined SHA; no skipped/xfail-to-pass (handoff §verification discipline).

## 10. Evidence and definition of done

DoD: F05 gate record lists every executed case with SHA, environment, counts, exit codes; all prior-gate evidence re-verified unchanged; explicit pending marks for any unexercisable external dependency (never claimed tested).

## 11. Dependencies on other lanes/workstreams

Central integration owns the combined executable; A1/A2/A3 lane outputs are inputs when accepted; external teams' actual builds stay pending-marked until sources exist.

## 12. Risks and failure modes

Acceptance theater (passing without the integrated surface — mitigation: checklist anchored to prior-gate artifacts); vector drift (mitigation: hash-pinned suites); environment drift (mitigation: clean-host re-run per V4 §9 discipline).

## 13. Distinctions from similarly named or related work

F05 != G06 (G06 is the six-journey application-facing acceptance; F05 is the IoT-stack gate); F05 != M5 (release readiness); F05 != per-component acceptance (B1/B2/B3.1/F01 were accepted per their bounded components, not at an integrated surface). Gate history, corrected: S3 at R12 is PARTIAL (A1 active, not finally accepted); the isolated A2 disease candidate is accepted and frozen (accepted executable 71a9df1fabd70e75d938c0ddedcd270b30f7605c, frozen evidence HEAD 73075c2952d1fc4d42a82735e09a883f5443d150) but is NOT integrated into the immutable R12 baseline — integrated S4 remains pending; the A3 lane is accepted and frozen in preparation (accepted executable 697f140e8cdc3cb4715f5704aedce6ba84b636c0, frozen evidence HEAD 2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4) — that is preparatory runtime verification only, not baseline integration; integrated runtime verification remains pending; S5 is unaccepted; its recorded prerequisites (V4 §6.1 gate table: S3 irrigation moisture/method, calibrated flow, Rule4, simulation, dose/state, ventilation and dual-window/weather/position contracts; S4 disease model and image preprocessing contracts, active crop/version routing, label/confidence scale, selective fusion, Rule5 guidance) precede S5 acceptance, and S5 acceptance precedes owner authorization for B4; B4 is a proposed in-process ingestion service and A4 authorizes no B4 production or simulation ingress.

## 14. Status vocabulary and non-commitment

Package status: PLANNED. Evidence status of THIS document: source-grounded crosswalk at `d57dfd05`; no execution evidence exists or is claimed. Preparation artifacts (A4-01 inventory, A4-02/A4-03 packages, A4-04 GUI fixtures) are REFERENCE_OFFLINE_ONLY / FIXTURE_ONLY inputs, never acceptance evidence for this package. Nothing here commits any lane, gate, owner or timeline; the central coordinator and owner decide execution. PHYSICAL_ACTUATION=NOT_AUTHORIZED; MERGE=NOT_AUTHORIZED.
