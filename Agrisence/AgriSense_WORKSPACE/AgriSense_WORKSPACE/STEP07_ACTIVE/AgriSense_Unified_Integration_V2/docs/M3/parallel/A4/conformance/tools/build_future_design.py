#!/usr/bin/env python3
"""A4-05 future-design work-package builder — offline, stdlib-only, deterministic.

Generates `future-design/` : twelve downstream work packages (B4, F02-C, F03,
F04, F05, M3-G01..M3-G06, M5), each with the SAME fourteen sections, plus
`crosswalk.json` and `README.md`.

Source-grounding is enforced, not decorative: every cited path must exist in
the read-only baseline and its sha256/bytes are computed at build time into
each package's section 2 table and into crosswalk.json. A missing citation
fails the build. No executable production change is made anywhere; these are
design/test plans only (NO_DOWNSTREAM_IMPLEMENTATION).

Determinism: no timestamps inside outputs; identical inputs => identical bytes.

Run:  python3 build_future_design.py <a4_dir> <backend_root> [--check]
Exit: 0 = success, 1 = validation failure. --check re-verifies committed files
(section counts, hash-vs-disk, index completeness) without writing.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

BASELINE = "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d"
SECTION_TITLES = [
    "Purpose and scope",
    "Source paths and symbols to reuse",
    "Current code/assets at the R12 baseline",
    "Accepted predecessors and evidence",
    "Prerequisites and execution gate",
    "Boundaries and prohibitions",
    "Open decisions (owner/coordinator)",
    "Candidate data and contract changes (proposals only)",
    "Test obligations",
    "Evidence and definition of done",
    "Dependencies on other lanes/workstreams",
    "Risks and failure modes",
    "Distinctions from similarly named or related work",
    "Status vocabulary and non-commitment",
]

HANDOFF_A05_NOTE = ("Handoff-doc §A4-05 table text transcribed at A4-05 execution time (the uploaded handoff "
                    "document lives outside the repository); quotations below are the lane's recorded copy.")

# Each package: fixed sections 3-13 prose; sections 2 (citation table) and 14 are generated.
PACKAGES = [
    {
        "id": "WP-01", "slug": "b4-trusted-v3-ingestion",
        "title": "B4 — Trusted in-process f01-msg/3.0 telemetry/heartbeat atomic ingestion",
        "citations": [
            ("docs/M3/M3_F_F02_A_DURABLE_IOT_PERSISTENCE_DESIGN.md", "F02-A durable IoT persistence design (B4 blueprint)"),
            ("docs/M3/M3_F_F02_B1_BOUNDED_ACCEPTANCE.md", "B1 bounded acceptance (foundation predecessor)"),
            ("docs/M3/M3_F_F02_B2_BOUNDED_OWNER_ACCEPTANCE.md", "B2 bounded owner acceptance (registry/binding/session predecessor)"),
            ("docs/M3/M3_F_F02_B2_3_BOOT_SESSION_REPLAY_EVIDENCE.md", "B2.3 boot/session/replay evidence (replay semantics precedent)"),
            ("iot/f02_database.py", "durable database primitives (accepted B-layer code)"),
            ("iot/f02_managed_database.py", "managed database layer (accepted B-layer code)"),
            ("iot/f02_schema.py", "schema projection: iot_ingest_attempt dispositions, iot_event, iot_stream_cursor, iot_sequence_gap"),
            ("iot/f01_contracts.py", "accepted F01 structural validator (raw parse, deployment, version selection, digest)"),
            ("contracts/f01/vectors/v2/vectors.json", "accepted v3 vectors incl. duplicate_keys, new_session_same_content, underflow"),
            ("docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md", "V4 §6.2 B4 scope + critical path"),
        ],
        "s3": ("At R12 there is NO durable ingestion: A4-01 records B4 as a PLANNED trusted in-process ingestion "
               "SERVICE for isolated simulation (exact raw bytes, trusted server-owned simulation context, explicit "
               "f01-msg/3.0 selection, authorization before replay/dedup, durable atomic telemetry/heartbeat "
               "persistence, immutable evidence) — NOT an HTTP/network ingress surface, with no invented endpoint "
               "name or path. Accepted B1/B2/B3.1 primitives exist as bounded offline components "
               "(schema, registry, binding, boot/session, replay evidence). The F01 validator accepts structure "
               "only; it holds no cross-message ordering state (recorded A4-03 limitation)."),
        "s4": ("B1 bounded acceptance, B2 bounded owner acceptance (incl. B2.3 boot/session/replay closure), "
               "F01 Gate A owner acceptance of f01-msg/3.0 as reference, and S5 consolidated compatibility "
               "acceptance (S3+S4 integrated) are the predecessors named by the handoff gate column."),
        "s5": ("Execution gate (handoff): 'S5 accepted, owner authorizes B4'. S5 is currently UNACCEPTED. "
               "Recorded prerequisite direction (subjects per the V4 §6.1 gate table): S3 irrigation "
               "moisture/method, calibrated flow, Rule4, simulation, dose/state, ventilation and "
               "dual-window/weather/position contracts; S4 disease model and image preprocessing "
               "contracts, active crop/version routing, label/confidence scale, selective fusion, "
               "Rule5 guidance — these precede S5 acceptance; S5 "
               "acceptance precedes owner authorization for B4 execution (order: S3 → S4 → S5 → owner "
               "authorization → B4 execution). "
               "Prerequisites: S5 acceptance record; "
               "owner authorization for B4 execution; F02-A design reviewed as the B4 blueprint; accepted B1/B2 "
               "evidence re-verified against the integration candidate SHA."),
        "s6": ("No B4 implementation in the A4 lane (NO_DOWNSTREAM_IMPLEMENTATION). B4 does NOT authorize a "
               "production HTTP ingestion endpoint, a live network gateway, MQTT deployment, HTTPS deployment, "
               "real hardware control, or production credentials; F04 owns later continuous transport and gateway "
               "integration, subject to its dependency and security review requirements. No new production endpoint "
               "now. Do not redesign accepted B1/B2/B3.1 from scratch (handoff A4-05). No contract freeze from "
               "offline acceptance alone. No MQTT/transport claims (F04 owns those). Do not consume A1/A2/A3 "
               "moving heads."),
        "s7": ("Owner must authorize B4 start after S5. Final DB engine/hosting remains an outstanding owner "
               "decision (handoff: no engine chosen without owner; SQLite local simulation policy applies until "
               "then). Trusted publisher principal propagation is an F04/open decision that B4 must not assume."),
        "s8": ("Candidate (proposal only, via shared change requests — never implemented here): an in-process "
               "ingest service consuming F01-validated v3 content into iot_event/iot_ingest_attempt rows with "
               "disposition vocabulary accepted|duplicate|conflict|gap_quarantined|out_of_order|rejected "
               "(iot/f02_schema.py). No schema change is proposed by A4; B4 reuses the accepted projection."),
        "s9": ("Handoff 'Outputs now' (transcribed): raw-byte authorization / replay / dedup / atomicity / "
               "write-order / gap / commit-failure / concurrency / restart test cases and a contract checklist. "
               "Concretely: duplicate event_id under at-least-once retry; replay across boot_id boundaries; "
               "sequence gap quarantine (iot_sequence_gap first_missing/last_missing); commit-failure atomicity "
               "(no partial event+ingest rows); concurrent writer races; restart recovery from durable cursors; "
               "raw-byte authorization re-verified against iot/f01_contracts.py digest semantics; F01 vectors "
               "(duplicate_keys, new_session_same_content, underflow) reused as conformance inputs."),
        "s10": ("DoD: every s9 test case exists and passes on the integration candidate SHA with deterministic "
                "time/ids; dispositions match iot/f02_schema.py vocabulary; F01 vector expectations unchanged; "
                "evidence recorded with exact SHA and exit codes; no protected scientific hash drift."),
        "s11": ("A1 lane: shared versioned safety contract implementation (A4 documents/prepares fixtures only). "
                "Central integration: owns S5 acceptance and the combined executable B4 runs against. "
                "A3 lane: runtime drafts handed to the coordinator, never changed by A4."),
        "s12": ("Partial-commit corruption on crash (mitigation: transactional writes + restart tests); ordering "
                "enforcement silently diverging from A4-03 consumer discipline (mitigation: single disposition "
                "authority in schema); digest semantics drift if a second canonicalization is introduced "
                "(mitigation: reuse rfc8785/F01 validator only); scope leakage across farm/plot (mitigation: "
                "G01 tenant work stays separate; B4 keys on accepted scope columns)."),
        "s13": ("B4 (durable ingestion) is NOT F02-C (independent freshness/status worker on durable receipts — "
                "V4: 'Separate from G02 broader orchestration'), NOT B1/B2/B3.1 (accepted bounded predecessors "
                "B4 must not redesign), and NOT the R12 in-request cycle path (api/unified_workflow.py) which "
                "remains request-triggered until B4 lands. B4 remains a PROPOSED trusted in-process "
                "isolated-simulation v3 ingestion service/interface and does NOT authorize a production HTTP "
                "ingestion endpoint, a live network gateway, MQTT deployment, HTTPS deployment, real hardware "
                "control, or production credentials; A4 authorizes no B4 production or simulation ingress "
                "(gated on S5 acceptance + owner authorization, both pending; F04 owns later transport)."),
    },
    {
        "id": "WP-02", "slug": "f02-c-durable-freshness-recovery",
        "title": "F02-C — Independent durable freshness/recovery status",
        "citations": [
            ("iot/f02_database.py", "durable primitives F02-C builds on"),
            ("iot/f02_managed_database.py", "managed layer (leases/cursors reuse base)"),
            ("iot/f02_schema.py", "iot_stream_cursor, iot_observation, iot_sequence_gap tables"),
            ("docs/M3/M3_F_F02_A_DURABLE_IOT_PERSISTENCE_DESIGN.md", "F02-A design (F02-C blueprint section)"),
            ("docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md", "V4 §6.3 F02-C scope (status worker, deterministic time, offline != stopped)"),
            ("api/unified_workflow.py", "R12 request-path freshness precedent (cycle buffer/age rules; stale never screened as current)"),
        ],
        "s3": ("R12 has no independent status worker: freshness today is computed inside request-triggered paths "
               "(cycle buffer <6 readings / MAX_INPUT_AGE_SECONDS=600 discipline in api/unified_workflow.py and "
               "app.py handlers). No durable receipt-time vs source-clock separation exists at runtime; "
               "A4-01 lists F02-C status endpoints as PLANNED (no R12 surface)."),
        "s4": ("B4 acceptance is the named predecessor (handoff gate column). F02-A design review and accepted "
               "B-layer schema evidence are inputs."),
        "s5": ("Execution gate (handoff): 'B4 accepted'. Prerequisites: durable ingestion producing accepted "
               "receipts with server receipt times; review of scheduling/lease/outbox/clock policies BEFORE "
               "implementation (V4 §6.3 explicit)."),
        "s6": ("No worker/scheduler implementation in A4. No UI polling design (worker must be independent of "
               "user requests). No assumption that offline means pump stopped (V4 §6.3). No physical state "
               "claims. Do not merge F02-C into G02 orchestration (V4 keeps them separate)."),
        "s7": ("Owner decisions outstanding: final DB engine/hosting (affects lease durability), retention "
               "policy. Coordinator must confirm the lease/outbox policy review outcome before execution."),
        "s8": ("Candidate (proposal only): scoped status surface (device online/degraded/offline/unknown; "
               "per-channel freshness) computed by a worker over durable accepted receipts, distinguishing "
               "device-claimed state from server liveness; late data never overwrites newer eligible projection; "
               "duplicate never refreshes freshness (V4 §6.3)."),
        "s9": ("Handoff 'Outputs now' (transcribed): freshness/receipt/source clock, stale session, late/duplicate, "
               "leases/race/restart, offline != stopped test plan. Concretely: trusted receipt time vs source "
               "timestamp divergence; clock regression/future-dated claims; stale session/binding rejection; "
               "late-data no-overwrite; duplicate-no-refresh; lease expiry races; worker restart recovery; "
               "offline device with pump commanded (status must not claim stopped without evidence); "
               "deterministic time injection for all tests."),
        "s10": ("DoD: s9 plan fully specified with expected outcomes per case; worker runs without any UI/API "
                "polling; boundary + concurrency cases pass with deterministic clocks; scoped state exposed "
                "without cross-scope leakage; evidence on integration candidate SHA."),
        "s11": ("Depends on B4 (WP-01) receipts; central integration owns combined execution; A1 lane unaffected "
                "except that status projections must respect the shared versioned safety contract when it lands."),
        "s12": ("Lease split-brain (mitigation: single-writer lease tests); clock manipulation hiding staleness "
                "(mitigation: dual-clock columns + regression tests); offline misread as physical stop "
                "(mitigation: explicit unknown semantics); status storms (mitigation: per-scope cadence caps)."),
        "s13": ("F02-C != G02 (broader autonomous orchestration — V4: 'Separate from G02 broader orchestration'); "
                "F02-C != B4 (ingestion vs post-ingest status); F02-C != R12 request-path freshness (which stays "
                "as-is until F02-C is accepted)."),
    },
    {
        "id": "WP-03", "slug": "f03-command-ledger-outbox",
        "title": "F03 — Command ledger, transactional outbox, reconciliation",
        "citations": [
            ("services/pump_simulation.py", "accepted pump simulation service (reuse base, NOT command authority)"),
            ("services/vent_controller.py", "accepted vent controller (A/B identity, modern/legacy precedence precedent)"),
            ("iot/f01_contracts.py", "F01 command/ack/result structural validation (kind+direction binding)"),
            ("contracts/f01/vectors/v2/vectors.json", "vectors: command_pump, command_window_a/b, result*, ack*, run_result_for_stop, stop_result_for_run, result_pump_stop_unknown"),
            ("docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md", "V4 §6.4 F03 scope"),
            ("docs/M3/parallel/A4/packages/embedded/resource-ids.json", "A4-03 logical A/B resource ids + binding_revision matching discipline"),
        ],
        "s3": ("R12 pump/vent behavior lives in simulation services reached through REST routes "
               "(A4-01: 61 routes; pump-simulation/vent-simulation families IMPLEMENTED_AT_R12) with "
               "actuation disabled everywhere (physical actuation BLOCKED). There is NO command ledger, no "
               "transactional outbox, no ACK/result expiry, no reconciliation worker at R12 (A4-01 records "
               "F03 endpoints as PLANNED)."),
        "s4": ("F02 acceptance is the named predecessor, plus 'command design reviewed' (handoff gate column). "
               "F01 command/ack/result vector suite and the accepted simulation services are the reusable base."),
        "s5": ("Execution gate (handoff): 'F02 accepted and command design reviewed'. Prerequisites: durable "
               "ingestion (B4) for result/ack paths; reviewed command design distinguishing simulation commands "
               "from any future physical authority (Gate D NOT_VERIFIED)."),
        "s6": ("No ledger/outbox implementation in A4. No physical actuation claims (PHYSICAL_ACTUATION="
               "NOT_AUTHORIZED). Simulation envelopes must keep simulated:true / physical_pump_command:false / "
               "actuation_enabled:false discipline (A4-02/A4-03). No silent state transitions; unknown outcomes "
               "stay unknown until evidenced."),
        "s7": ("Owner/coordinator: command design review outcome; whether F03 precedes or parallels F04 "
               "transport work; expiry/stop semantics for unknown results (F01 vectors already encode "
               "result_pump_stop_unknown expectations)."),
        "s8": ("Candidate (proposal only): command ledger rows keyed (node_id, boot_id, binding_revision, "
               "resource_id, sequence) with transactional outbox for downstream delivery; ACK/result expiry "
               "policy; reconciliation worker resolving pending commands; idempotent replay per A4-03 "
               "gap-duplicate-replay semantics. Resource ids reuse the A4-03 logical A/B split."),
        "s9": ("Handoff 'Outputs now' (transcribed): command ledger/outbox/ACK/result/expiry/unknown stop, "
               "pump/A/B scoping, idempotence/recovery design delta. Concretely: command→ack→result happy path; "
               "missing ack (expiry); result after binding_revision change (conflict); duplicate command "
               "idempotence; stop-unknown reconciliation (run_result_for_stop / stop_result_for_run vectors); "
               "A/B cross-satisfaction impossibility (pump_a result never closes pump_b command); outbox "
               "atomicity with ledger commit; restart recovery of pending commands."),
        "s10": ("DoD: design delta documented against accepted simulation services (no duplicate controller "
                "architecture — handoff §S3 constraint); every s9 case specified with F01 vector or schema "
                "anchor; reconciliation invariants provable; no physical authority anywhere in the design."),
        "s11": ("A1 lane: shared versioned safety contract governs any future command authority semantics; "
                "A4 prepares fixtures only. Central integration: execution. F02-C: result/ack freshness inputs."),
        "s12": ("Split-brain outbox (mitigation: transactional commit tests); expiry racing with late results "
                "(mitigation: deterministic time + vector-anchored cases); A/B identity confusion (mitigation: "
                "resource-id-keyed matching tests); invented physical completion (mitigation: forbidden-claim "
                "scan like A4-03/A4-04 checkers)."),
        "s13": ("F03 != R12 pump/vent simulation REST services (ledger is durability+authority infrastructure, "
                "not a controller rewrite); F03 != F04 (ledger is in-process; transport delivery is F04); "
                "F03 != G02 (scheduler orchestration)."),
    },
    {
        "id": "WP-04", "slug": "f04-secure-transport",
        "title": "F04 — Secure continuous transport (MQTT candidate) integration",
        "citations": [
            ("iot/adapters.py", "DisabledESP32Adapter (R12 disabled-transport posture)"),
            ("docs/M3/M3_F_F01_E1_CONTRACT_FINALIZATION_DECISIONS.md", "E1 decisions: SQLite preserved, Mosquitto direction, TLS/ACL/individual credentials, publisher identity propagation"),
            ("docs/M3/M3_F_F01_E2_R1_FINAL_CONTRACT_EVIDENCE.md", "E2-R1 evidence (transport-adjacent contract state)"),
            ("iot/f01_contracts.py", "F01 message envelope the transport must carry verbatim"),
            ("docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md", "V4 §6.5 F04 scope"),
            ("contracts/f01/vectors/v2/vectors.json", "message-level vectors transport must not mutate"),
        ],
        "s3": ("R12 has NO broker, topics, TLS, ACL or credential provisioning; the only ESP32 adapter is "
               "DisabledESP32Adapter and physical actuation is BLOCKED (A4-01 blocked_capabilities). No secure "
               "transport exists; F04 endpoints/integration recorded PLANNED."),
        "s4": ("F03 acceptance + transport review are named prerequisites (handoff gate). E1 owner decisions "
               "(local-simulation architecture direction) are the accepted policy baseline."),
        "s5": ("Execution gate (handoff): 'F03 and transport review'. Prerequisites: broker candidate decision "
               "(Mosquitto only after verified publisher identity propagation, TLS and individual credentials — "
               "E1), trusted-principal model reviewed, no shared credentials."),
        "s6": ("No broker deployment, topic creation, or credential provisioning in A4. Do not claim actual MQTT "
               "topics/broker/HTTPS service exist unless independently verified (handoff A4-03 instruction). "
               "No wire-selected version downgrade (F01 rule). No physical actuation."),
        "s7": ("Owner decisions outstanding (handoff): MQTT gateway trusted principal; exact pins/power "
               "(hardware-adjacent, out of software scope); client/framework source. Coordinator must confirm "
               "the trusted-principal design before F04 execution."),
        "s8": ("Candidate (proposal only): principal propagation options with threat model (gateway-authenticated "
               "publisher vs per-device credentials), TLS/ACL layout, QoS1 + message expiry semantics, "
               "continuous main+camera stub interlocks. Transport carries F01 envelopes byte-faithful; "
               "canonicalization stays with the accepted JCS authorities (no second authority)."),
        "s9": ("Handoff 'Outputs now' (transcribed, F04/F05 row): secure MQTT principal propagation options and "
               "threat model, TLS/ACL, QoS1/expiry, continuous main+camera stub/interlocks. Concretely: negative "
               "security tests (unauthorized publisher rejected, revoked credential rejected, replayed message "
               "idempotent per F01 semantics), QoS1 duplicate tolerance, expiry behavior, stub interlock tests "
               "(camera stream cannot starve main telemetry), conformance vectors reused from F01 suites."),
        "s10": ("DoD: threat model reviewed and approved; every negative security test specified with expected "
                "rejection; stub interlocks proven in simulation; no real broker claimed; evidence records exact "
                "environment + SHAs."),
        "s11": ("F03 (WP-03) ledger feeds command delivery; A2 lane camera work interacts with the camera stub; "
                "external firmware team (ESP32) consumes whatever contract is accepted — A4 provides references "
                "only; central integration decides deployment."),
        "s12": ("Shared-credential shortcuts (mitigation: E1 per-credential policy + negative tests); downgrade "
                "negotiation smuggling (mitigation: F01 explicit-selection rule enforced at gateway); broker "
                "single point of failure for continuous streams (mitigation: QoS1 + stub interlocks); principal "
                "spoofing (mitigation: gateway-authenticated publisher binding)."),
        "s13": ("F04 != F01 contract work (accepted; F04 only transports it); F04 != F03 (ledger vs delivery); "
                "F04 != B4 (ingestion durability vs transport security); F04 != physical commissioning "
                "(M4-C owns hardware verification)."),
    },
    {
        "id": "WP-05", "slug": "f05-iot-integration-acceptance",
        "title": "F05 — IoT integration acceptance gate",
        "citations": [
            ("contracts/f01/vectors/v1/verify-node.cjs", "accepted Node JCS/SHA verifier (v1) — reuse as acceptance tooling"),
            ("contracts/f01/vectors/v2/verify-node.cjs", "accepted Node JCS/SHA verifier (v2)"),
            ("contracts/f01/vectors/v2/vectors.json", "54 accepted v3 vectors (accept/reject expectations)"),
            ("iot/adapters.py", "DisabledESP32Adapter posture F05 must prove unchanged without transport"),
            ("iot/f01_contracts.py", "validator the acceptance gate exercises"),
            ("docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md", "V4 §6.6 F05 scope + critical path"),
        ],
        "s3": ("R12 acceptance assets that exist: the F01 vector suites + verifiers (re-run green by A4-03 at "
               "this baseline: v1 47/7, v2 51/3), the F01 validator, and disabled-adapter posture. There is no "
               "integrated IoT acceptance run (no transport, no durable ingestion) — F05 is PLANNED."),
        "s4": ("F04 acceptance + transport review are the named predecessors (handoff: 'F05 integrated gate'). "
               "B4/F02-C/F03 acceptances feed the integrated surface F05 exercises."),
        "s5": ("Execution gate: after F04 and at the F05 integrated gate. Prerequisites: secure transport stub "
                "or broker candidate operating; durable ingestion + status worker accepted; command ledger "
                "accepted; all conformance vectors unchanged."),
        "s6": ("No acceptance execution in A4 (planning only). Do not mark target-client (ESP32/Flutter) "
                "interop tested without actual builds (handoff/V4 rule). No physical enablement. F05 must not "
                "weaken accepted vector expectations to pass."),
        "s7": ("Coordinator: which stub/broker environment F05 runs against; whether clean-host runtime "
               "(A3 drafts) is the execution environment; evidence retention location."),
        "s8": ("Candidate (proposal only): F05 acceptance checklist combining: F01 vector re-verification, "
               "ingestion disposition conformance (B4 vocabulary), freshness status correctness (F02-C), "
               "command reconciliation invariants (F03), transport negative security tests (F04), and "
               "restart/recovery drills. Any contract delta discovered goes through shared change requests."),
        "s9": ("Handoff 'Outputs now' (transcribed, F04/F05 row): conformance vectors, negative security tests "
               "(with F04). Concretely for F05: integrated positive/negative matrix across ingestion→status→"
               "command→transport; vector-suite re-run gates; deterministic-time full-suite execution on the "
               "combined SHA; no skipped/xfail-to-pass (handoff §verification discipline)."),
        "s10": ("DoD: F05 gate record lists every executed case with SHA, environment, counts, exit codes; "
                "all prior-gate evidence re-verified unchanged; explicit pending marks for any unexercisable "
                "external dependency (never claimed tested)."),
        "s11": ("Central integration owns the combined executable; A1/A2/A3 lane outputs are inputs when "
                "accepted; external teams' actual builds stay pending-marked until sources exist."),
        "s12": ("Acceptance theater (passing without the integrated surface — mitigation: checklist anchored to "
                "prior-gate artifacts); vector drift (mitigation: hash-pinned suites); environment drift "
                "(mitigation: clean-host re-run per V4 §9 discipline)."),
        "s13": ("F05 != G06 (G06 is the six-journey application-facing acceptance; F05 is the IoT-stack gate); "
                "F05 != M5 (release readiness); F05 != per-component acceptance (B1/B2/B3.1/F01 were accepted "
                "per their bounded components, not at an integrated surface). Gate history, corrected: S3 at R12 "
                "is PARTIAL (A1 active, not finally accepted); the isolated A2 disease candidate is accepted and "
                "frozen (accepted executable 71a9df1fabd70e75d938c0ddedcd270b30f7605c, frozen evidence HEAD "
                "73075c2952d1fc4d42a82735e09a883f5443d150) but is NOT integrated into the immutable R12 baseline "
                "— integrated S4 remains pending; the A3 lane is accepted and frozen in preparation (accepted "
                "executable 697f140e8cdc3cb4715f5704aedce6ba84b636c0, frozen evidence HEAD "
                "2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4) — that is preparatory runtime verification only, not "
                "baseline integration; integrated runtime verification remains pending; S5 is unaccepted; its "
                "recorded prerequisites (V4 §6.1 gate table: S3 irrigation moisture/method, calibrated flow, "
                "Rule4, simulation, dose/state, ventilation and dual-window/weather/position contracts; "
                "S4 disease model and image preprocessing contracts, active crop/version routing, "
                "label/confidence scale, selective fusion, Rule5 guidance) "
                "precede S5 acceptance, and S5 acceptance precedes owner authorization for B4; B4 is a "
                "proposed in-process ingestion service and A4 authorizes no B4 production or simulation ingress."),
    },
    {
        "id": "WP-06", "slug": "m3-g01-tenant-auth",
        "title": "M3-G01 — Users/roles/membership, tenant auth & authorization",
        "citations": [
            ("api/app.py", "R12 posture: no user/tenant auth; trusted-adapter HMAC token is the only trusted boundary (fail-closed 403)"),
            ("iot/f02_schema.py", "tenant_id/farm_key/plot_key scope columns (scope partitioning precedent, NOT auth)"),
            ("docs/M3/parallel/A4/packages/flutter/auth-tenant-limitations.md", "A4-02 recorded limitation: farm/plot are scope keys, not auth; G01 BLOCKED table"),
            ("docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md", "V4 §6.7 G01 row (scope + acceptance criteria)"),
            ("iot/f02_managed_database.py", "existing storage ownership/entities to expand (handoff G01 'Outputs now')"),
        ],
        "s3": ("R12 has NO users/roles/membership/tenant authentication. farm/plot are scope partition keys, "
               "not authentication (A4-02 auth-tenant-limitations). The trusted-adapter token "
               "(api/app.py HMAC, fail-closed) is the only trusted boundary. A4-01 records M3-G01 as PLANNED "
               "and production user/tenant auth as BLOCKED."),
        "s4": ("Accepted dependencies: B-layer storage primitives (iot/f02_*), F01 identity semantics. Design "
               "approval by owner/coordinator is the named gate condition."),
        "s5": ("Execution gate (handoff): 'accepted dependencies and design approval'. V4 G01 acceptance: "
               "nonempty migration, FK/unique/index/transaction constraints, tenant isolation incl. IDOR and "
               "revoked access, restore and downgrade protections, one state authority, no secrets. SQLite "
               "local simulation policy; NO unapproved PostgreSQL migration."),
        "s6": ("No engine chosen without owner (handoff G01 row). No auth implementation in A4. Do not infer "
               "deployment authentication from local request schemas (A4-01 rule). No secrets in repo. "
               "Do not treat R12's scope keys as an authorization model."),
        "s7": ("Owner decisions outstanding (handoff): final DB engine/hosting; branch/merge policy for the "
               "auth work; client/framework source (login UI ownership sits with the external Flutter team "
               "per V4 M4-B02)."),
        "s8": ("Candidate (proposal only): reviewed repository/storage layer expansion — users/roles/"
               "membership entities, farms/plots/crop sessions, device ownership, histories, migrations, "
               "backup/restore with downgrade protection. Migration/backup/restore design ALTERNATIVES must be "
               "presented for owner decision (handoff), not pre-chosen."),
        "s9": ("Handoff G01 'Outputs now' (transcribed): existing storage ownership and entities, tenant "
               "auth/IDOR, migration/backup/restore design alternatives and decisions. Concretely: IDOR test "
               "matrix (cross-tenant read/write attempts), revoked-access tests, restore+downgrade drills, "
               "migration nonempty-run tests, constraint violation tests, single-state-authority proof, "
               "secret-scanning of the design."),
        "s10": ("DoD: design alternatives documented with owner decision recorded; every s9 test specified; "
                "tenant isolation provable; no engine migration without explicit owner approval; evidence on "
                "integration candidate SHA."),
        "s11": ("A1 lane owns shared versioned safety contract implementation — G01 auth must compose with, "
                "not bypass, it. External Flutter team owns login UI (M4-B02). Central integration sequences "
                "G01 after dependencies."),
        "s12": ("Premature engine commitment (mitigation: alternatives-only design); IDOR regressions "
                "(mitigation: cross-tenant test matrix); secret leakage (mitigation: no-secrets acceptance "
                "criterion); scope/auth confusion (mitigation: A4-02 limitations doc as the recorded truth)."),
        "s13": ("IMPORTANT — future M3-G01 (V4 §6.7 tenant authentication gate) is DISTINCT from any "
                "'G01' label inside A1 lane's S3 acceptance records: those are A1-internal work-item numbers "
                "in a different lane's progress docs and carry no M3-gate meaning. A4 consumes no A1 moving "
                "head and makes no claim about A1's internal numbering. Also distinct: R12 farm/plot scope "
                "keys (partitioning, not auth) and the trusted-adapter token (device-boundary HMAC, not user "
                "auth)."),
    },
    {
        "id": "WP-07", "slug": "m3-g02-autonomous-scheduler",
        "title": "M3-G02 — Durable autonomous scheduler/workers",
        "citations": [
            ("api/unified_workflow.py", "R12 posture: request-triggered workflow only; no autonomous execution"),
            ("config/workflow_graph.json", "workflow graph the scheduler would drive (accepted graph, read-only)"),
            ("iot/f02_schema.py", "iot_stream_cursor/cadence-adjacent durable structures"),
            ("docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md", "V4 §6.7 G02 row + §6.3 'Separate from G02 broader orchestration'"),
            ("services/vent_controller.py", "climate-window day/night policy precedent (6<=h<18) a scheduler must respect"),
        ],
        "s3": ("R12 cannot run autonomous workflows: the backend executes only when requests trigger it "
               "(A4-01: M3-G02 PLANNED, 'Backend currently cannot run autonomous workflows without request "
               "triggers'). The workflow graph exists as accepted configuration; no scheduler/worker/broker "
               "exists."),
        "s4": ("Named prerequisite (handoff gate): 'actual durable contracts fixed' — i.e., B4/F02-C/F03 "
               "durability accepted first."),
        "s5": ("Execution gate (handoff): after actual durable contracts are fixed. V4 G02 acceptance: no "
               "manual Swagger/API polling or open Flutter needed; concurrent/duplicate jobs safe; scoped "
               "cadence; missing model/sensor isolates branch; worker health, deterministic tests and restart "
               "recovery."),
        "s6": ("No scheduler implementation in A4. No UI-polling design. Missing optional branches must "
               "isolate, not erase valid branches (J3/J6 discipline). No physical actuation from scheduled "
               "automation without the respective safety gates (Gate D NOT_VERIFIED)."),
        "s7": ("Coordinator: cadence policy owner sign-off; automation-mode semantics; interaction with F02-C "
               "worker boundaries (V4 keeps F02-C separate from G02)."),
        "s8": ("Candidate (proposal only): durable scheduler jobs for climate windows, soil/rules cycles, "
               "scoped monitoring, automation modes, capture jobs/status, with restart/reconcile, backoff and "
               "dedup — driving the accepted workflow graph without modifying it."),
        "s9": ("Handoff G02 'Outputs now' (transcribed): autonomous scheduler jobs, cadence/time/restart/"
               "backoff, dependency isolation, no UI polling. Concretely: concurrent duplicate job safety; "
               "cadence boundary tests; restart recovery mid-job; backoff storms; branch isolation when a "
               "model/sensor is missing; worker health exposure; deterministic-time full-run tests; proof no "
               "external poller is required for any journey."),
        "s10": ("DoD: scheduler plan covers every J1–J6 automation touchpoint; concurrency/restart cases "
                "specified; branch-isolation behavior matches workflow semantics; no polling dependency; "
                "evidence on integration SHA."),
        "s11": ("Depends on durable contracts (WP-01/02/03); A2 capture jobs feed G03 (WP-08); external "
                "clients must NOT be required to poll (V4 autonomy rule); central integration executes."),
        "s12": ("Job storms/duplication (mitigation: dedup + lease tests); cadence drift across restarts "
                "(mitigation: durable cursor anchoring); hidden physical effects from automation (mitigation: "
                "actuation-disabled posture unchanged until M4-C); graph mutation by scheduler (mitigation: "
                "graph stays read-only input)."),
        "s13": ("IMPORTANT — future M3-G02 (V4 §6.7 autonomous scheduler gate) is DISTINCT from any 'G02' "
                "label inside A1 lane's S3 records (A1-internal numbering, no M3 meaning; A4 consumes no A1 "
                "moving head). Also distinct: F02-C status worker (V4: 'Separate from G02 broader "
                "orchestration') and R12 request-triggered execution (stays until G02 lands)."),
    },
    {
        "id": "WP-08", "slug": "m3-g03-camera-inference-jobs",
        "title": "M3-G03 — Camera capture scheduling, durable storage, inference jobs",
        "citations": [
            ("agrisense/images.py", "existing image validation/preprocessing path (reuse base)"),
            ("api/app.py", "R12 synchronous multipart POST /api/v1/disease/predict (+ workflow /monitor image path)"),
            ("contracts/f01/vectors/v2/vectors.json", "image_upload/image_receipt/capture_* vectors (15 MiB bound, durable-receipt semantics)"),
            ("docs/M3/M3_F_F01_OWNER_BASELINE_ACCEPTANCE.md", "Gate A: JPEG receipt vs inference distinction preserved"),
            ("docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md", "V4 §6.7 G03 row"),
        ],
        "s3": ("R12 image path is synchronous multipart disease prediction + workflow monitor image branch "
               "(A4-01: M3-G03 PLANNED; image capture storage + async inference pipeline BLOCKED). F01 defines "
               "capture_request/capture_status/image_upload/image_receipt with the 15,728,640-byte bound and "
               "durable-receipt semantics. No capture scheduler, job queue, or protected image storage exists."),
        "s4": ("Named prerequisites (handoff gate): 'actual secure transport + reviewed storage' — F04 transport "
               "and B4/G01-class storage decisions. A2 lane owns the isolated disease implementation; its "
               "provisional interface changes require central review before update (handoff)."),
        "s5": ("Execution gate (handoff): after actual secure transport + reviewed storage. V4 G03 acceptance: "
               "JPEG size limit per F01 15 MiB, verify actual bytes/metadata/digest; duplicate upload dedup; "
               "invalid/wrong device/crop rejected; restart/retry; upload receipt != inference success; no "
               "invented image or diagnosis; storage retention/access review."),
        "s6": ("No capture transport implementation in A4 (no new camera capture transport — V4 S4 note). No "
                "invented diagnoses or automatic treatment. Receipt must never be presented as inference. "
                "No crop substitution (unsupported crop never receives another crop's model)."),
        "s7": ("Owner/coordinator: retention policy; storage engine decision (ties to G01 engine decision); "
                "A2 provisional-interface central review outcome; camera hardware specifics stay M4-C."),
        "s8": ("Candidate (proposal only): capture/job IDs; authenticated device/scope/time/crop binding; "
               "streamed JPEG size/type/quality checks; protected image storage with hash; durable receipt; "
               "independent inference job consuming receipts; Rule5 guidance linkage (synchronous at R12 via "
               "existing routes until G03 lands)."),
        "s9": ("Handoff G03 'Outputs now' (transcribed): camera capture/job IDs, ownership/storage retention/"
               "auth/digest, duplicate/lost receipt vs inference, real model/R5 test plan. Concretely: "
               "duplicate-upload dedup; lost-receipt retry; wrong-device/wrong-crop rejection; digest mismatch "
               "rejection; >15 MiB rejection; restart mid-job; receipt-vs-inference separation tests; real "
               "tomato/cucumber model + Rule5 boundary tests; corrupt/unsupported image propagation (invalid "
               "errors not hidden as model absence)."),
        "s10": ("DoD: every s9 case specified; receipt/inference distinction provable in UI+API surfaces; "
                "real-model tests use actual frozen artifacts (no invented inference); A2 central-review "
                "dependency tracked; evidence on integration SHA."),
        "s11": ("A2 lane: disease implementation (provisional interfaces need central review); F04: transport "
                "for camera streams; G01: storage/ownership; G02: capture job scheduling; external ESP32-CAM "
                "team: actual capture device (pending, never claimed)."),
        "s12": ("Receipt-as-diagnosis confusion (mitigation: explicit status separation tests); storage growth "
                "(mitigation: retention review); crop substitution bugs (mitigation: negative vectors); "
                "invented images (mitigation: real-bytes-only rule + digest checks)."),
        "s13": ("G03 != S4 (the isolated A2 disease candidate is accepted and frozen as separate candidate "
                "identities — accepted executable 71a9df1fabd70e75d938c0ddedcd270b30f7605c, frozen evidence HEAD "
                "73075c2952d1fc4d42a82735e09a883f5443d150 — but it is NOT integrated into the immutable R12 "
                "baseline and integrated S4 acceptance remains pending; G03 owns capture scheduling + "
                "durable jobs); G03 != F01 image vectors (accepted reference, reused not redefined); G03 != "
                "M4-C camera hardware verification (physical gate)."),
    },
    {
        "id": "WP-09", "slug": "m3-g04-faults-alerts",
        "title": "M3-G04 — Faults, incidents, alerts, notification delivery",
        "citations": [
            ("rules/rule4_dynamic.py", "R12's only alert-adjacent signal: result 'alert' flag (line 67-77 area)"),
            ("api/app.py", "R12 posture: NO alert routes exist (A4-01 evidence: zero alert endpoints)"),
            ("docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md", "V4 §6.7 G04 row (LED/buzzer/FCM semantics)"),
            ("docs/M3/parallel/A4/gui-prototype/README.md", "A4-04 alerts view: G04 PLANNED stated explicitly (fixture-only placeholder surface)"),
            ("iot/f02_schema.py", "disposition vocabulary an incidents ledger would align with"),
        ],
        "s3": ("R12 has NO alerting surface: zero alert routes in the A4-01 inventory; the only "
               "alert-adjacent signal is Rule4's result 'alert' boolean. Notification delivery is PLANNED "
               "(M3-G04). The A4-04 GUI alerts view exists as a fixture-only placeholder that says exactly "
               "this."),
        "s4": ("Named prerequisite (handoff gate): 'actual durable status and provider review' — F02-C durable "
               "status plus a reviewed notification provider decision."),
        "s5": ("Execution gate (handoff): after actual durable status and provider review. V4 G04 acceptance: "
               "low tank/no flow/unknown vent/offline/invalid reading/camera/model/disease failures covered; "
               "no alert storm; recovery requires evidence; provider failure visible. LED: red fault/unsafe, "
               "green only required-healthy/fresh, yellow 2s nonblocking AFTER durable upload receipt (not "
               "inference); buzzer critical/mute-not-resolution. Real external push only if configured and "
               "tested."),
        "s6": ("No provider integration, no FCM registration, no LED/buzzer firmware behavior in A4. No "
               "physical device behavior claims. Alert content must not fabricate measurements or diagnoses. "
               "FCM/provider choice stays conditional on owner review (handoff open decision)."),
        "s7": ("Owner decisions outstanding (handoff): retention/FCM/provider; notification delivery channels; "
               "severity taxonomy sign-off. Coordinator: dedup/ack/mute semantics review."),
        "s8": ("Candidate (proposal only): central faults/incidents model (severity, dedup, ack vs resolve), "
               "notification outbox with delivery retries, conditional FCM integration with registration/"
               "revocation, LED/buzzer INTENT records (execution belongs to firmware/M4-C, never here)."),
        "s9": ("Handoff G04 'Outputs now' (transcribed): faults/incidents/dedup/ack/mute/resolve/notification "
               "outbox, FCM conditional, LED/buzzer design/test cases. Concretely: alert-storm suppression "
               "tests; ack-vs-resolve state tests; recovery-without-evidence rejection; provider-failure "
               "visibility; dedup across sources; LED color-decision table tests (yellow gated on durable "
               "receipt, never on inference); buzzer critical/mute semantics; outbox retry ordering."),
        "s10": ("DoD: every s9 case specified; no alert storm under injected fault floods; provider failures "
                "visible not silent; LED/buzzer intents provably non-actuating in software; evidence on "
                "integration SHA."),
        "s11": ("F02-C: durable status feeds fault detection; G03: camera/model failure events; F03: command "
                "failure events; external push provider (owner decision); firmware team consumes intents only "
                "after M4-C review."),
        "s12": ("Alert storms drowning operators (mitigation: dedup/suppression tests); false recovery "
                "(mitigation: evidence-required resolution); provider lock-in (mitigation: outbox abstraction); "
                "intent-to-actuation confusion (mitigation: intents stay records; Gate D unchanged)."),
        "s13": ("G04 != the Rule4 'alert' boolean (an in-result flag, not an incident system); G04 != GUI "
                "alerts view (A4-04 placeholder states PLANNED); G04 != F02-C (status vs incident lifecycle)."),
    },
    {
        "id": "WP-10", "slug": "m3-g05-lifecycle-mod01-12",
        "title": "M3-G05 — Component lifecycle hardening (MOD-01..12 executable acceptance)",
        "citations": [
            ("component_registry.json", "existing protected component registry (digest-verified loading)"),
            ("agrisense/registry.py", "existing registry code (lifecycle locations to reuse)"),
            ("docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md", "V4 §4.2 MOD-01..12 table + §6.7 G05 row"),
            ("docs/M3/M3_F_F02_B3_1_BOUNDED_OWNER_ACCEPTANCE.md", "B3.1 replacement evidence precedent ('not yet G05 full system replacement acceptance')"),
            ("config/workflow_graph.json", "graph as a lifecycle-managed component (no mutation)"),
        ],
        "s3": ("R12 already enforces: protected original components + digest-verified loading; registry "
               "inspection routes (A4-01: /api/v1/components, models/registry, crops CRUD, reload "
               "IMPLEMENTED_AT_R12). B3.1 has bounded synthetic replacement evidence (V4 §4.2 note: fixture "
               "revision/profile substitution proven, 'not yet G05 full system replacement acceptance or "
               "physical commissioning'). Full MOD-01–12 executable acceptance is G05 PLANNED."),
        "s4": ("Named prerequisite (handoff gate): 'actual component/graph/profile/adapter integration' — S5 "
               "consolidated compatibility acceptance plus the eleven compatibility families/FC01–FC05, "
               "RT01–RT02 work (V4 critical path)."),
        "s5": ("Execution gate (handoff): after actual component/graph/profile/adapter integration. V4 G05 "
               "acceptance: MOD-01–12 executable evidence; replace and rollback actual version; independent "
               "optional removal; incompatible/cyclic changes rejected; audit/history intact; no physical "
               "operation; no new architecture or unreviewed code upload."),
        "s6": ("No new registry/controller/schema authority (handoff: no duplicate registry, controller, "
               "workflow engine, schema authority or shadow API). No untrusted code upload or activation "
               "(A4-04 GUI mirrors this). Compatible replacement must preserve the existing client envelope; "
               "incompatible dimensions/signatures/labels/safety semantics require reviewed version/adapter "
               "and no silent downgrade."),
        "s7": ("Coordinator: acceptance sequencing vs G06; which candidate replacements get executed "
               "first; owner: any protected-component change remains forbidden in lane work."),
        "s8": ("Candidate (proposal only): an executable acceptance PLAN mapping MOD-01..12 onto actual "
               "existing lifecycle locations (registry.py, component_registry.json, profiles, adapters), with "
               "safe add/replace/disable/remove/rollback procedures, rejection tests (incompatible/cyclic/"
               "digest/scope), history/snapshot preservation, and stable integration snapshots before/after "
               "compatible replacement (MOD-12)."),
        "s9": ("Handoff G05 'Outputs now' (transcribed): executable acceptance plan for MOD-01–12, actual "
               "existing lifecycle locations, safe add/replace/disable/remove/rollback, incompatible/cyclic/"
               "digest/scope rejection, history/snapshot. Concretely: wrong-digest/feature/class/shape/"
               "runtime rejection (MOD-01); active version+history unchanged on failure; cyclic-dependency "
               "rejection; scope/permission violations rejected; snapshot equality across compatible "
               "replacement (MOD-12); audit/history intact after rollback."),
        "s10": ("DoD: all twelve MOD rows mapped to executable cases at named code locations; rejection "
                "paths proven; no cascading changes to unrelated modules/clients (MOD discipline); no "
                "protected scientific hash drift; evidence on integration SHA."),
        "s11": ("A1: shared versioned safety contract participates as a lifecycle-managed component; A2: "
                "disease models are replaceable candidates; S5 acceptance is the integration precondition; "
                "external clients must not need changes for compatible replacements."),
        "s12": ("Silent downgrade smuggling (mitigation: envelope-preservation tests); cyclic dependency "
                "activation (mitigation: preflight rejection tests); history loss on rollback (mitigation: "
                "audit-integrity checks); registry drift (mitigation: digest-verified loading unchanged)."),
        "s13": ("G05 != B3.1 bounded synthetic replacement evidence (precedent, not the full gate); G05 != "
                "GUI registry view (A4-04 preview-only); G05 != M4-C physical commissioning (no physical "
                "operation in G05)."),
    },
    {
        "id": "WP-11", "slug": "m3-g06-six-journey-acceptance",
        "title": "M3-G06 — Six-journey integrated acceptance (J1–J6)",
        "citations": [
            ("config/workflow_graph.json", "accepted workflow graph driving J1–J6"),
            ("api/unified_workflow.py", "workflow evaluate/monitor handlers (J1–J6 execution path)"),
            ("docs/M3/parallel/A4/packages/flutter/journey-map.json", "A4-02 journey map (environment×scenario literals)"),
            ("docs/M3/parallel/A4/interface-inventory.json", "A4-01 route inventory (status per route)"),
            ("docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md", "V4 §6.7 G06 row + Gate SW definition (§ Gate SW)"),
        ],
        "s3": ("R12 executes all six journeys through request-triggered workflow routes (A4-01: workflow "
               "evaluate/monitor IMPLEMENTED_AT_R12; A4-02 fixtures cover J1–J6 positive + negatives; "
               "A4-04 GUI ships J1–J6 scenario presets). What does NOT exist: the integrated G06 acceptance "
               "run across the combined candidate (persistence, automation, camera jobs, alerts, GUI, "
               "external API contract) — G06 is PLANNED."),
        "s4": ("Named prerequisite (handoff): 'all corresponding prior gates' — S3/S4/S5, B4, F02-C, F03, "
               "F04, F05, G01–G05 as applicable. A4-02's 893-check fixture conformance and A4-04's GUI "
               "fixture checks are preparation evidence, NOT G06 acceptance."),
        "s5": ("Execution gate (handoff): all corresponding prior gates. V4 G06 acceptance: real inference "
               "where supported; positive/negative and degraded behavior; auth/scope; offline/restart; "
               "end-to-end simulated pump and both windows/camera/alerts; replacement/regression evidence; "
               "full suite. Actual Flutter and MCU tests deferred ONLY if sources unavailable and explicitly "
               "marked pending."),
        "s6": ("No G06 execution in A4. Fixture-only evidence must never be relabeled as integrated "
                "acceptance (handoff: no preparation label may conceal later-stage implementation). No "
                "claimed external-client interop without actual builds. No physical enablement."),
        "s7": ("Coordinator: combined-candidate SHA + environment for the acceptance run; evidence matrix "
                "location; owner: Gate SW declaration (separate from Gate FULL)."),
        "s8": ("Candidate (proposal only): the release evidence MATRIX itself — per-journey × per-category "
               "(positive/negative/degraded/restart/security) cells, each cell anchored to routes/fixtures/"
               "tests, with Gate SW vs Gate FULL separation and a staging/handoff checklist (V4 M5 5.03-5.05)."),
        "s9": ("Handoff G06/M5 'Outputs now' (transcribed): six-journey combined positive/negative/degraded/"
               "restart/security and release evidence matrix, Gate SW/FULL separation, staging/handoff "
               "checklist. Concretely: J1–J6 × {positive, negative, degraded, restart, security} matrix; "
               "A4-02 negative families (scope conflict, stale buffer, invalid boolean, auth denial, "
               "internal failure not disguised) reused as acceptance inputs; full-suite execution on the "
               "combined SHA with no skip/xfail-to-pass."),
        "s10": ("DoD: matrix complete with per-cell evidence (SHA, command, counts, exit codes); Gate SW "
                "declared only when the V4 Gate SW definition is fully met; pending external-client items "
                "explicitly marked; no preparation-label laundering."),
        "s11": ("Every prior WP is an input; A1/A2/A3 accepted outputs compose here; external Flutter/ESP32 "
                "teams' actual builds stay pending-marked until sources exist; central integration + owner "
                "own the acceptance declaration."),
        "s12": ("Premature Gate SW claims (mitigation: definition-anchored checklist); degraded-branch "
                "erasure regressions (mitigation: per-journey optional-branch tests); fixture/integrated "
                "evidence confusion (mitigation: explicit evidence-class columns)."),
        "s13": ("G06 != A4-02/A4-04 fixture conformance (preparation, offline); G06 != F05 (IoT-stack gate); "
                "G06 != M5 (release readiness) though the matrices abut; G06 != Gate FULL (physical "
                "integration stays separate per V4)."),
    },
    {
        "id": "WP-12", "slug": "m5-release-readiness",
        "title": "M5 — Release/deployment readiness (Gate SW boundary, staging, handoff)",
        "citations": [
            ("requirements.txt", "dependency lock baseline for reproducible install"),
            ("docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md", "V4 §8.2 M5 table (5.01–5.05) + Gate SW/FULL definitions"),
            ("docs/M3/parallel/A4/interface-inventory.json", "A4-01 inventory (release-surface truth per route)"),
            ("docs/M3/parallel/A4/gui-prototype/README.md", "A4-04 GUI limits (fixture-only; framework approval pending)"),
            ("api/app.py", "runtime entrypoint whose startup/clean-install must be proven"),
        ],
        "s3": ("R12 software state: the backend runs from the frozen baseline with accepted contracts and "
               "disabled actuation. No release packaging, clean-install proof, staging deployment, backup/"
               "restore drill, or runbook exists in-lane. M5 is PLANNED (A4-01: 'M5 release/deployment "
               "readiness' PLANNED, source V4 §8.2)."),
        "s4": ("Named prerequisite (handoff): 'all corresponding prior gates' — G01–G06 and the S/B/F chain "
               "accepted, Gate SW criteria defined in V4."),
        "s5": ("Execution gate: V4 §8.2 software portion (5.01 reproducible clean install + artifact hashes + "
               "full tests; 5.02 approved deployment + auth/TLS/ACL + secrets/provisioning + backup/restore + "
               "worker monitoring; 5.03 J1–J6 + simulated IoT + faults + replacement/rollback + GUI/REST "
               "contract tests; 5.04 runbook/evidence matrix; 5.05 exact candidate manifest + independent "
               "review + owner readiness decision). Gate FULL stays physical and separate."),
        "s6": ("No deployment, no secrets handling, no infrastructure changes in A4. No release/merge/tag "
               "declaration by any lane (owner-only). Physical Gate FULL items stay unclaimed. A3 runtime "
               "drafts are handed to the coordinator, never changed by A4."),
        "s7": ("Owner decisions outstanding (handoff): clean runtime environment; branch/merge policy; "
                "final DB engine/hosting (ties G01); retention/provider (ties G04); client/framework source "
                "(ties M4-B)."),
        "s8": ("Candidate (proposal only): the M5 evidence matrix + staging/handoff checklist (shared with "
               "G06 row) mapping 5.01–5.05 software rows to executable proof, with Gate SW/FULL separation "
               "and the exact integration-candidate manifest format (5.05)."),
        "s9": ("Handoff G06/M5 'Outputs now' (transcribed): release evidence matrix, Gate SW/FULL separation, "
               "staging/handoff checklist. Concretely: clean-install drill on an isolated host; pip-check + "
               "artifact hash freeze; full-suite execution records (commands, versions, counts, durations, "
               "exit codes, DB isolation per handoff §verification); backup/restore drill; worker "
               "restart/monitoring proof; runbook completeness review; 5.05 manifest + independent review "
               "packet."),
        "s10": ("DoD: every 5.0x software row has executable evidence or an explicit pending mark; Gate SW "
                "never conflated with Gate FULL; owner readiness decision recorded; no pre-freeze package "
                "claimed production-ready (handoff rule)."),
        "s11": ("All prior WPs feed M5; A3 runtime drafts hand off via coordinator; external teams' evidence "
                "stays pending-marked; central integration owns final manifest; owner owns release."),
        "s12": ("Environment drift between lanes (mitigation: clean-host re-run on final combined release); "
                "hidden skip/warning concealment (mitigation: full-suite disclosure rules); release/merge "
                "overreach (mitigation: owner-only declaration); secret exposure (mitigation: no-secrets "
                "criterion + scanning)."),
        "s13": ("M5 software portion != Gate FULL (physical integration, M4-C); M5 != G06 (G06 is the "
                "journey acceptance gate; M5 is release readiness that consumes it); M5 != A3 runtime drafts "
                "(handed off, not executed here)."),
    },
]


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build(a4: Path, backend: Path | None = None) -> int:
    out = a4 / "future-design"
    out.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    crosswalk = {"manifest": {
        "artifact": "future-design/crosswalk.json",
        "lane": "A4",
        "baseline": BASELINE,
        "generator": "conformance/tools/build_future_design.py",
        "sections_per_package": len(SECTION_TITLES),
        "packages": len(PACKAGES),
        "note": ("Design/test plans only. NO executable production change; execution gates owned by V4/owner. "
                 "Every citation hash computed from the clean read-only baseline at build time."),
    }, "packages": []}

    for pkg in PACKAGES:
        pid, slug, title = pkg["id"], pkg["slug"], pkg["title"]
        # validate + hash citations
        rows = []
        for rel, role in pkg["citations"]:
            p = backend / rel
            if not p.is_file():
                errors.append(f"{pid}: cited source missing: {rel}")
                continue
            rows.append((rel, role, sha256_file(p), p.stat().st_size))
        if not rows:
            errors.append(f"{pid}: no valid citations")
            continue

        lines = [f"# {pid} — {title}", ""]
        lines += [
            f"Status: PLANNED (future work package; design/test plan only) · Lane: A4 (preparation) · "
            f"Baseline: `{BASELINE}` (`parallel/integration-preparation`).",
            "",
            "> This is a downstream work package prepared by the A4 integration lane. It performs NO "
            "executable production change (NO_DOWNSTREAM_IMPLEMENTATION). Execution happens only at its "
            "named gate with owner/coordinator authorization. Contract status vocabulary: "
            "`IMPLEMENTED_AT_R12` / `REFERENCE_OFFLINE_ONLY` / `PLANNED` / `BLOCKED` / `FIXTURE_ONLY` "
            "(implementation vs evidence status always kept separate).",
            "",
        ]
        # Section 1
        lines += [f"## 1. {SECTION_TITLES[0]}", ""]
        first_sentence = pkg["s3"].split(". ")[0]
        lines += [f"{title.split(' — ')[0]} prepares the downstream stage named by V4 and the A4 handoff "
                  f"§A4-05 table. Scope of THIS package: an exact, source-grounded crosswalk (current assets, "
                  f"prerequisites, open decisions, candidate data/contracts, test obligations, DoD) so the "
                  f"future stage executes without re-discovery or re-design. {HANDOFF_A05_NOTE}", ""]
        # Section 2 (generated citation table)
        lines += [f"## 2. {SECTION_TITLES[0+1]} — source paths and symbols to reuse", "",
                  "All paths are relative to the backend root at the frozen baseline; hashes computed at "
                  "build time (a missing citation fails the build):", "",
                  "| Path | Role | sha256 @ baseline | Bytes |", "|---|---|---|---|"]
        for rel, role, h, n in rows:
            lines.append(f"| `{rel}` | {role} | `{h}` | {n} |")
        lines.append("")
        # Sections 3..13 from data
        data_keys = ["s3", "s4", "s5", "s6", "s7", "s8", "s9", "s10", "s11", "s12", "s13"]
        for i, key in enumerate(data_keys):
            sec_no = i + 3
            lines += [f"## {sec_no}. {SECTION_TITLES[sec_no - 1]}", "", pkg[key], ""]
        # Section 14 (generated)
        lines += [f"## 14. {SECTION_TITLES[13]}", "",
                  "Package status: PLANNED. Evidence status of THIS document: source-grounded crosswalk at "
                  f"`{BASELINE[:8]}`; no execution evidence exists or is claimed. Preparation artifacts "
                  "(A4-01 inventory, A4-02/A4-03 packages, A4-04 GUI fixtures) are REFERENCE_OFFLINE_ONLY / "
                  "FIXTURE_ONLY inputs, never acceptance evidence for this package. Nothing here commits any "
                  "lane, gate, owner or timeline; the central coordinator and owner decide execution. "
                  "PHYSICAL_ACTUATION=NOT_AUTHORIZED; MERGE=NOT_AUTHORIZED.", ""]
        text = "\n".join(lines)
        # structural self-check: exactly 14 top-level sections
        heads = re.findall(r"^## (\d+)\.", text, re.M)
        if heads != [str(i) for i in range(1, 15)]:
            errors.append(f"{pid}: section headers wrong: {heads}")
            continue
        (out / f"{pid}-{slug}.md").write_text(text, encoding="utf-8")
        crosswalk["packages"].append({
            "id": pid, "slug": slug, "title": title, "file": f"{pid}-{slug}.md",
            "sections": len(SECTION_TITLES),
            "citations": [{"path": rel, "role": role, "sha256": h, "bytes": n} for rel, role, h, n in rows],
            "execution_gate": pkg["s5"].split(". ")[0] + ".",
        })

    if errors:
        print("BUILD FAILED:", file=sys.stderr)
        for e in errors:
            print(" -", e, file=sys.stderr)
        return 1

    (out / "crosswalk.json").write_text(json.dumps(crosswalk, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # README index
    rl = ["# A4-05 Future-Design Work Packages (`future-design/`)", "",
          "Status: PLANNED · design/test plans only · **NO_DOWNSTREAM_IMPLEMENTATION** — no executable "
          f"production change is made by this directory. Baseline: `{BASELINE}`.", "",
          "Twelve downstream work packages, each with the same 14 sections, prepared from the A4 handoff "
          "§A4-05 table and V4 §4.2/§6/§8 (source-grounded; every citation hash-verified at build time by "
          "`conformance/tools/build_future_design.py`).", "",
          "| WP | Package | Execution gate (handoff) |", "|---|---|---|"]
    for pkg in PACKAGES:
        gate = pkg["s5"].split(". ")[0] + "."
        rl.append(f"| {pkg['id']} | [{pkg['title']}](./{pkg['id']}-{pkg['slug']}.md) | {gate} |")
    rl += ["",
           "## The 14 sections (identical in every package)", ""]
    rl += [f"{i+1}. {t}" for i, t in enumerate(SECTION_TITLES)]
    rl += ["",
           "## Naming distinction (required by the handoff)", "",
           "`M3-G01`..`M3-G06` in this directory are the **V4 §6.7 M3 milestone gates** (G01 tenant auth, "
           "G02 autonomous scheduler, G03 camera/inference, G04 faults/alerts, G05 lifecycle MOD-01–12, "
           "G06 six-journey acceptance). They are **distinct from any 'G01'/'G02' labels used inside A1 "
           "lane's S3 acceptance records** — those are A1-internal work-item numbers with no M3-gate "
           "meaning. A4 consumes no A1 moving head and asserts nothing about A1's internal numbering. "
           "See WP-06 §13 and WP-07 §13 for the per-package distinction notes.", "",
           "## Regeneration and check", "",
           "```bash",
           "python3 conformance/tools/build_future_design.py <a4_dir> <backend_root>        # rebuild (deterministic)",
           "python3 conformance/tools/build_future_design.py <a4_dir> <backend_root> --check # verify committed files",
           "```", ""]
    (out / "README.md").write_text("\n".join(rl), encoding="utf-8")

    print(f"OK future-design packages={len(PACKAGES)} sections={len(SECTION_TITLES)} "
          f"citations={sum(len(p['citations']) for p in crosswalk['packages'])}")
    return 0


def check(a4: Path, backend: Path) -> int:
    out = a4 / "future-design"
    problems: list[str] = []
    cw_path = out / "crosswalk.json"
    if not cw_path.is_file():
        print("CHECK FAILED: crosswalk.json missing", file=sys.stderr)
        return 1
    cw = json.loads(cw_path.read_text())
    if len(cw["packages"]) != 12:
        problems.append(f"package count {len(cw['packages'])} != 12")
    ids = {p["id"] for p in cw["packages"]}
    expected_ids = {"WP-01", "WP-02", "WP-03", "WP-04", "WP-05", "WP-06", "WP-07", "WP-08", "WP-09", "WP-10", "WP-11", "WP-12"}
    if ids != expected_ids:
        problems.append(f"package ids mismatch: {sorted(ids)}")
    for p in cw["packages"]:
        f = out / p["file"]
        if not f.is_file():
            problems.append(f"missing file {p['file']}")
            continue
        text = f.read_text()
        heads = re.findall(r"^## (\d+)\.", text, re.M)
        if heads != [str(i) for i in range(1, 15)]:
            problems.append(f"{p['id']}: section headers {heads}")
        if p["sections"] != 14:
            problems.append(f"{p['id']}: crosswalk sections {p['sections']} != 14")
        for c in p["citations"]:
            src = backend / c["path"]
            if not src.is_file():
                problems.append(f"{p['id']}: citation missing {c['path']}")
            elif hashlib.sha256(src.read_bytes()).hexdigest() != c["sha256"]:
                problems.append(f"{p['id']}: citation hash drift {c['path']}")
    readme = out / "README.md"
    if not readme.is_file():
        problems.append("README.md missing")
    else:
        rt = readme.read_text()
        for p in cw["packages"]:
            if p["id"] not in rt:
                problems.append(f"README index missing {p['id']}")
    if problems:
        print("CHECK FAILED:", file=sys.stderr)
        for x in problems:
            print(" -", x, file=sys.stderr)
        return 1
    print(f"CHECK OK packages={len(cw['packages'])} citations={sum(len(p['citations']) for p in cw['packages'])} (14 sections each, hashes verified)")
    return 0


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    if len(args) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    a4 = Path(args[0]).resolve()
    backend = Path(args[1]).resolve()
    if "--check" in argv[1:]:
        return check(a4, backend)
    return build(a4, backend)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
