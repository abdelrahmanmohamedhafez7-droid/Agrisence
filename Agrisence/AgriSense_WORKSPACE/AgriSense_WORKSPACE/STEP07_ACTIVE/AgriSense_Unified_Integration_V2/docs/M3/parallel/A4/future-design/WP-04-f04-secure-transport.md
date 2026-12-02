# WP-04 — F04 — Secure continuous transport (MQTT candidate) integration

Status: PLANNED (future work package; design/test plan only) · Lane: A4 (preparation) · Baseline: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (`parallel/integration-preparation`).

> This is a downstream work package prepared by the A4 integration lane. It performs NO executable production change (NO_DOWNSTREAM_IMPLEMENTATION). Execution happens only at its named gate with owner/coordinator authorization. Contract status vocabulary: `IMPLEMENTED_AT_R12` / `REFERENCE_OFFLINE_ONLY` / `PLANNED` / `BLOCKED` / `FIXTURE_ONLY` (implementation vs evidence status always kept separate).

## 1. Purpose and scope

F04 prepares the downstream stage named by V4 and the A4 handoff §A4-05 table. Scope of THIS package: an exact, source-grounded crosswalk (current assets, prerequisites, open decisions, candidate data/contracts, test obligations, DoD) so the future stage executes without re-discovery or re-design. Handoff-doc §A4-05 table text transcribed at A4-05 execution time (the uploaded handoff document lives outside the repository); quotations below are the lane's recorded copy.

## 2. Source paths and symbols to reuse — source paths and symbols to reuse

All paths are relative to the backend root at the frozen baseline; hashes computed at build time (a missing citation fails the build):

| Path | Role | sha256 @ baseline | Bytes |
|---|---|---|---|
| `iot/adapters.py` | DisabledESP32Adapter (R12 disabled-transport posture) | `dfefcaa51872c7611a5f003ceff82968686eb92895f2dfe346d042c6ea5943d3` | 5183 |
| `docs/M3/M3_F_F01_E1_CONTRACT_FINALIZATION_DECISIONS.md` | E1 decisions: SQLite preserved, Mosquitto direction, TLS/ACL/individual credentials, publisher identity propagation | `eb4239e79b7aaf8f1dadd299dadbbea73704d2703b4c899b00905c2c96bc7bf7` | 21648 |
| `docs/M3/M3_F_F01_E2_R1_FINAL_CONTRACT_EVIDENCE.md` | E2-R1 evidence (transport-adjacent contract state) | `6c68808bdddb471887f41d33abf346794349328e8407e21fef36e8a53c30cb93` | 23111 |
| `iot/f01_contracts.py` | F01 message envelope the transport must carry verbatim | `2798037d7aad2626723f629da272a2e69f1ff33de180b95a8661a8f9b0a58452` | 32912 |
| `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` | V4 §6.5 F04 scope | `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d` | 71112 |
| `contracts/f01/vectors/v2/vectors.json` | message-level vectors transport must not mutate | `2574c4c2128c9a9427952db2538d91d8b5d438e3acfd7f95547439284e215848` | 88387 |

## 3. Current code/assets at the R12 baseline

R12 has NO broker, topics, TLS, ACL or credential provisioning; the only ESP32 adapter is DisabledESP32Adapter and physical actuation is BLOCKED (A4-01 blocked_capabilities). No secure transport exists; F04 endpoints/integration recorded PLANNED.

## 4. Accepted predecessors and evidence

F03 acceptance + transport review are named prerequisites (handoff gate). E1 owner decisions (local-simulation architecture direction) are the accepted policy baseline.

## 5. Prerequisites and execution gate

Execution gate (handoff): 'F03 and transport review'. Prerequisites: broker candidate decision (Mosquitto only after verified publisher identity propagation, TLS and individual credentials — E1), trusted-principal model reviewed, no shared credentials.

## 6. Boundaries and prohibitions

No broker deployment, topic creation, or credential provisioning in A4. Do not claim actual MQTT topics/broker/HTTPS service exist unless independently verified (handoff A4-03 instruction). No wire-selected version downgrade (F01 rule). No physical actuation.

## 7. Open decisions (owner/coordinator)

Owner decisions outstanding (handoff): MQTT gateway trusted principal; exact pins/power (hardware-adjacent, out of software scope); client/framework source. Coordinator must confirm the trusted-principal design before F04 execution.

## 8. Candidate data and contract changes (proposals only)

Candidate (proposal only): principal propagation options with threat model (gateway-authenticated publisher vs per-device credentials), TLS/ACL layout, QoS1 + message expiry semantics, continuous main+camera stub interlocks. Transport carries F01 envelopes byte-faithful; canonicalization stays with the accepted JCS authorities (no second authority).

## 9. Test obligations

Handoff 'Outputs now' (transcribed, F04/F05 row): secure MQTT principal propagation options and threat model, TLS/ACL, QoS1/expiry, continuous main+camera stub/interlocks. Concretely: negative security tests (unauthorized publisher rejected, revoked credential rejected, replayed message idempotent per F01 semantics), QoS1 duplicate tolerance, expiry behavior, stub interlock tests (camera stream cannot starve main telemetry), conformance vectors reused from F01 suites.

## 10. Evidence and definition of done

DoD: threat model reviewed and approved; every negative security test specified with expected rejection; stub interlocks proven in simulation; no real broker claimed; evidence records exact environment + SHAs.

## 11. Dependencies on other lanes/workstreams

F03 (WP-03) ledger feeds command delivery; A2 lane camera work interacts with the camera stub; external firmware team (ESP32) consumes whatever contract is accepted — A4 provides references only; central integration decides deployment.

## 12. Risks and failure modes

Shared-credential shortcuts (mitigation: E1 per-credential policy + negative tests); downgrade negotiation smuggling (mitigation: F01 explicit-selection rule enforced at gateway); broker single point of failure for continuous streams (mitigation: QoS1 + stub interlocks); principal spoofing (mitigation: gateway-authenticated publisher binding).

## 13. Distinctions from similarly named or related work

F04 != F01 contract work (accepted; F04 only transports it); F04 != F03 (ledger vs delivery); F04 != B4 (ingestion durability vs transport security); F04 != physical commissioning (M4-C owns hardware verification).

## 14. Status vocabulary and non-commitment

Package status: PLANNED. Evidence status of THIS document: source-grounded crosswalk at `d57dfd05`; no execution evidence exists or is claimed. Preparation artifacts (A4-01 inventory, A4-02/A4-03 packages, A4-04 GUI fixtures) are REFERENCE_OFFLINE_ONLY / FIXTURE_ONLY inputs, never acceptance evidence for this package. Nothing here commits any lane, gate, owner or timeline; the central coordinator and owner decide execution. PHYSICAL_ACTUATION=NOT_AUTHORIZED; MERGE=NOT_AUTHORIZED.
