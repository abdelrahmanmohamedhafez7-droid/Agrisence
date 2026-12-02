# WP-01 — B4 — Trusted in-process f01-msg/3.0 telemetry/heartbeat atomic ingestion

Status: PLANNED (future work package; design/test plan only) · Lane: A4 (preparation) · Baseline: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (`parallel/integration-preparation`).

> This is a downstream work package prepared by the A4 integration lane. It performs NO executable production change (NO_DOWNSTREAM_IMPLEMENTATION). Execution happens only at its named gate with owner/coordinator authorization. Contract status vocabulary: `IMPLEMENTED_AT_R12` / `REFERENCE_OFFLINE_ONLY` / `PLANNED` / `BLOCKED` / `FIXTURE_ONLY` (implementation vs evidence status always kept separate).

## 1. Purpose and scope

B4 prepares the downstream stage named by V4 and the A4 handoff §A4-05 table. Scope of THIS package: an exact, source-grounded crosswalk (current assets, prerequisites, open decisions, candidate data/contracts, test obligations, DoD) so the future stage executes without re-discovery or re-design. Handoff-doc §A4-05 table text transcribed at A4-05 execution time (the uploaded handoff document lives outside the repository); quotations below are the lane's recorded copy.

## 2. Source paths and symbols to reuse — source paths and symbols to reuse

All paths are relative to the backend root at the frozen baseline; hashes computed at build time (a missing citation fails the build):

| Path | Role | sha256 @ baseline | Bytes |
|---|---|---|---|
| `docs/M3/M3_F_F02_A_DURABLE_IOT_PERSISTENCE_DESIGN.md` | F02-A durable IoT persistence design (B4 blueprint) | `d4f385de94ddc56579177d7f06c840235ab43a4e22e78ac2b410e7656151e4b3` | 43589 |
| `docs/M3/M3_F_F02_B1_BOUNDED_ACCEPTANCE.md` | B1 bounded acceptance (foundation predecessor) | `0a31d6836b248fbe6193bf282b7459031a44d125ea64aba2eb510e4927e02d79` | 1064 |
| `docs/M3/M3_F_F02_B2_BOUNDED_OWNER_ACCEPTANCE.md` | B2 bounded owner acceptance (registry/binding/session predecessor) | `ac7eeb047c65bdecaf2dd8a226b258d36109691d857d656905fcfad03ab338f0` | 963 |
| `docs/M3/M3_F_F02_B2_3_BOOT_SESSION_REPLAY_EVIDENCE.md` | B2.3 boot/session/replay evidence (replay semantics precedent) | `06439a18905c185fc0eac50bb16204e5b33d805741032cf45975af90b3f664c5` | 9847 |
| `iot/f02_database.py` | durable database primitives (accepted B-layer code) | `17f5556fa6464618e683d8e467a1caca8a234d9c2235ba3f811c6c4626ed8fc7` | 19157 |
| `iot/f02_managed_database.py` | managed database layer (accepted B-layer code) | `fc2a639362a6f11c30588dbc0bb4cbdd5556aa1aaa8753252aa06ff5936f8d1f` | 10999 |
| `iot/f02_schema.py` | schema projection: iot_ingest_attempt dispositions, iot_event, iot_stream_cursor, iot_sequence_gap | `527def199f1aa4b752b7955be7fe8842f213b80b3e322f847a70320047ef97c3` | 28547 |
| `iot/f01_contracts.py` | accepted F01 structural validator (raw parse, deployment, version selection, digest) | `2798037d7aad2626723f629da272a2e69f1ff33de180b95a8661a8f9b0a58452` | 32912 |
| `contracts/f01/vectors/v2/vectors.json` | accepted v3 vectors incl. duplicate_keys, new_session_same_content, underflow | `2574c4c2128c9a9427952db2538d91d8b5d438e3acfd7f95547439284e215848` | 88387 |
| `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` | V4 §6.2 B4 scope + critical path | `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d` | 71112 |

## 3. Current code/assets at the R12 baseline

At R12 there is NO durable ingestion: A4-01 records B4 as a PLANNED trusted in-process ingestion SERVICE for isolated simulation (exact raw bytes, trusted server-owned simulation context, explicit f01-msg/3.0 selection, authorization before replay/dedup, durable atomic telemetry/heartbeat persistence, immutable evidence) — NOT an HTTP/network ingress surface, with no invented endpoint name or path. Accepted B1/B2/B3.1 primitives exist as bounded offline components (schema, registry, binding, boot/session, replay evidence). The F01 validator accepts structure only; it holds no cross-message ordering state (recorded A4-03 limitation).

## 4. Accepted predecessors and evidence

B1 bounded acceptance, B2 bounded owner acceptance (incl. B2.3 boot/session/replay closure), F01 Gate A owner acceptance of f01-msg/3.0 as reference, and S5 consolidated compatibility acceptance (S3+S4 integrated) are the predecessors named by the handoff gate column.

## 5. Prerequisites and execution gate

Execution gate (handoff): 'S5 accepted, owner authorizes B4'. S5 is currently UNACCEPTED. Recorded prerequisite direction (subjects per the V4 §6.1 gate table): S3 irrigation moisture/method, calibrated flow, Rule4, simulation, dose/state, ventilation and dual-window/weather/position contracts; S4 disease model and image preprocessing contracts, active crop/version routing, label/confidence scale, selective fusion, Rule5 guidance — these precede S5 acceptance; S5 acceptance precedes owner authorization for B4 execution (order: S3 → S4 → S5 → owner authorization → B4 execution). Prerequisites: S5 acceptance record; owner authorization for B4 execution; F02-A design reviewed as the B4 blueprint; accepted B1/B2 evidence re-verified against the integration candidate SHA.

## 6. Boundaries and prohibitions

No B4 implementation in the A4 lane (NO_DOWNSTREAM_IMPLEMENTATION). B4 does NOT authorize a production HTTP ingestion endpoint, a live network gateway, MQTT deployment, HTTPS deployment, real hardware control, or production credentials; F04 owns later continuous transport and gateway integration, subject to its dependency and security review requirements. No new production endpoint now. Do not redesign accepted B1/B2/B3.1 from scratch (handoff A4-05). No contract freeze from offline acceptance alone. No MQTT/transport claims (F04 owns those). Do not consume A1/A2/A3 moving heads.

## 7. Open decisions (owner/coordinator)

Owner must authorize B4 start after S5. Final DB engine/hosting remains an outstanding owner decision (handoff: no engine chosen without owner; SQLite local simulation policy applies until then). Trusted publisher principal propagation is an F04/open decision that B4 must not assume.

## 8. Candidate data and contract changes (proposals only)

Candidate (proposal only, via shared change requests — never implemented here): an in-process ingest service consuming F01-validated v3 content into iot_event/iot_ingest_attempt rows with disposition vocabulary accepted|duplicate|conflict|gap_quarantined|out_of_order|rejected (iot/f02_schema.py). No schema change is proposed by A4; B4 reuses the accepted projection.

## 9. Test obligations

Handoff 'Outputs now' (transcribed): raw-byte authorization / replay / dedup / atomicity / write-order / gap / commit-failure / concurrency / restart test cases and a contract checklist. Concretely: duplicate event_id under at-least-once retry; replay across boot_id boundaries; sequence gap quarantine (iot_sequence_gap first_missing/last_missing); commit-failure atomicity (no partial event+ingest rows); concurrent writer races; restart recovery from durable cursors; raw-byte authorization re-verified against iot/f01_contracts.py digest semantics; F01 vectors (duplicate_keys, new_session_same_content, underflow) reused as conformance inputs.

## 10. Evidence and definition of done

DoD: every s9 test case exists and passes on the integration candidate SHA with deterministic time/ids; dispositions match iot/f02_schema.py vocabulary; F01 vector expectations unchanged; evidence recorded with exact SHA and exit codes; no protected scientific hash drift.

## 11. Dependencies on other lanes/workstreams

A1 lane: shared versioned safety contract implementation (A4 documents/prepares fixtures only). Central integration: owns S5 acceptance and the combined executable B4 runs against. A3 lane: runtime drafts handed to the coordinator, never changed by A4.

## 12. Risks and failure modes

Partial-commit corruption on crash (mitigation: transactional writes + restart tests); ordering enforcement silently diverging from A4-03 consumer discipline (mitigation: single disposition authority in schema); digest semantics drift if a second canonicalization is introduced (mitigation: reuse rfc8785/F01 validator only); scope leakage across farm/plot (mitigation: G01 tenant work stays separate; B4 keys on accepted scope columns).

## 13. Distinctions from similarly named or related work

B4 (durable ingestion) is NOT F02-C (independent freshness/status worker on durable receipts — V4: 'Separate from G02 broader orchestration'), NOT B1/B2/B3.1 (accepted bounded predecessors B4 must not redesign), and NOT the R12 in-request cycle path (api/unified_workflow.py) which remains request-triggered until B4 lands. B4 remains a PROPOSED trusted in-process isolated-simulation v3 ingestion service/interface and does NOT authorize a production HTTP ingestion endpoint, a live network gateway, MQTT deployment, HTTPS deployment, real hardware control, or production credentials; A4 authorizes no B4 production or simulation ingress (gated on S5 acceptance + owner authorization, both pending; F04 owns later transport).

## 14. Status vocabulary and non-commitment

Package status: PLANNED. Evidence status of THIS document: source-grounded crosswalk at `d57dfd05`; no execution evidence exists or is claimed. Preparation artifacts (A4-01 inventory, A4-02/A4-03 packages, A4-04 GUI fixtures) are REFERENCE_OFFLINE_ONLY / FIXTURE_ONLY inputs, never acceptance evidence for this package. Nothing here commits any lane, gate, owner or timeline; the central coordinator and owner decide execution. PHYSICAL_ACTUATION=NOT_AUTHORIZED; MERGE=NOT_AUTHORIZED.
