# GC-S15 ledger — operational ingress and finite G01 closure

Entry `45e70046c4460952bd7f6f6f251dc90d43b3675e` / tree
`8fc166902829516dbc612a934d18bb08a6da8fdc`.
Runtime `53f551c5b8673a3fa3c2aea95e6089912c1af8853985277fa2f3f12b467bba35`, 73,340 entries,
before and after; unmodified.

## §3 operational integration

| key | value |
| --- | --- |
| `OPERATIONAL_GATEWAY_G01_INTEGRATION` | INSTALLED at `iot/f04_supervised_gateway.run` via `Gateway(ingress_authorizer=<G01 gate>)`; the gate is `services.g01.connected_ingress.authorize_delivery` |
| `AUTOMATIC_BROKER_DELIVERY_TO_PERSISTED_EFFECT` | PROVEN: publish → running supervised gateway (`ContinuousRuntime` → `Gateway.ingest`) → G01 authorization → `SimulationExecutor.submit_ingest` → committed `iot_observation` row + `accepted` `iot_ingest_attempt` |
| `AUTHORIZATION_BYPASS_REFUSED` | PROVEN: the operational entry installs the gate unconditionally and refuses `g01_authorization=False` at startup (process never reaches readiness, exits non-zero) |
| `IN_FLIGHT_AUTHORITY_TRANSITION` | PROVEN twice on the running process: binding revocation refuses the next delivery with zero mutation and stays alive; advancing the live authority to binding revision 2 makes the outstanding grant stale (refusal), and re-granting at revision 2 restores admission without a restart |
| `CONNECTED_NEGATIVE_CONTROLS` | revocation (above), superseded binding revision, out-of-scope topic, spoofed node payload, replayed frame (one effect, not two), unenrolled publisher identity — each with no durable mutation and an immediately following admitted control frame |
| `SINGLE_DERIVATION` | the gate derives once (that is the attestation redemption); the gateway never derives when a gate is installed, so a second redemption (replay) is unreachable |
| `MESSAGE_BINDING` | `admit_authenticated_principal(..., delivery=)` now presents the delivery to the verifier, so the forwarded-path attestation's byte and topic binding is actually checked |
| `SECOND_AUTHORITY` | NONE — no new transport, registry, scheduler, backend or decision engine; F02 executor and F03 ledger unchanged |

## §4 gateway readiness

| key | value |
| --- | --- |
| `D50_D52_ORIGINAL_FAILURE_COUNT` | 13 (D50 3, D52 10) |
| `GATEWAY_READINESS_ROOT_CAUSE` | `ModuleNotFoundError: No module named 'test_f04_d52_durable_coupled_recovery'` in the contained child: the trusted domain factory lives in a test module that pytest put on the *parent's* `sys.path`, which a subprocess does not inherit. Classification: incorrect qualification invocation/environment. Not a startup-configuration defect, not an operational gateway defect. |
| `GATEWAY_READINESS_MASKING` | second, independent defect: on that failure path the child could not finish `AdmittedLedger.close` (stuck in `f03_schema._ledger_fingerprint`), so the original traceback was never printed and the child neither exited nor reported. Diagnosability only; `iot/f03_schema.py` not modified. |
| `GATEWAY_READINESS_CORRECTION` | `tests/conftest.py` publishes the test-module import path to contained children (`tests/` added to `PYTHONPATH`), with the reason inline. No timeout increase, no skip, no assertion change, no gateway change. |
| `D50_FINAL_RESULT` | 5 passed / 0 failed / 0 errors / 0 skipped |
| `D52_FINAL_RESULT` | 10 passed / 0 failed / 0 errors / 0 skipped |
| `B07_FINAL_RESULT` | 17 passed |
| `HISTORICAL_FAILING_EVIDENCE` | preserved unmodified at `../s14-cp02/junit-b07-signature-native.xml` |
| `D52_WORLD_CHANGE` | disclosed: `test_d52_confirmed_history_and_nonzero_f02_wal_checkpoint` drives the operational gateway with real device telemetry, so its world now carries a real G01 ownership grant (F03 live authority naming the transport principal + Owner grant). No assertion weakened; its subject (non-empty F02 WAL checkpointing) unchanged |

## §5 A6 coverage

| key | value |
| --- | --- |
| `A6_ACTUAL_APPLICABLE_COVERAGE` | conserved: 11 operations / 9 roots / 2 children, plus the GC-S14 device-read extension (3 / 3 / 0). No population was rewritten. |
| `A6_NEW_OPENS_FROM_INGRESS` | the operational gate performs the *same* accepted device-tier reads (`g01-device-live-authority`, `g01-device-binding-for`, `g01-device-binding-principal`) through `ManagedSqliteOpener` on every delivery — no new operation ids and no new open kinds; within the contained process the read takes the shared admission (`LOCK_SH`) and no maintenance interval can be held concurrently |
| `A6_INT_01` | unchanged (accepted S13 machinery; not reopened) |
| `A6_INT_01_STATUS` | `IMPLEMENTED_CANDIDATE` / `HOST_TESTED_NOT_NATIVE_QUALIFIED` — unchanged, not claimed as native-qualified |
| `A6_G02_RESIDUALS` | `G02-MEMBERSHIP` remains the only outstanding family-level residual in the A6 ledger; nothing from G01 was moved into it |

## §7/§5 requirement ledger

| requirement | disposition | evidence |
| --- | --- | --- |
| G01-USERS | unchanged (accepted human bootstrap/session) | `tests/g01/test_identity_authorization.py`, `test_login_and_bootstrap.py` |
| G02-MEMBERSHIP | **G02 residual, open** | not implemented in S15 |
| G03-ROLES | unchanged (`scope≠role` composition still Central's) | accepted S13 disposition |
| G04-FARM-OWNERSHIP | unchanged; farm scope carried into the operational delivery provenance | operational positive control |
| G05-PLOT-SCOPE | unchanged; plot scope is checked by the gate's declared-vs-authoritative comparison | gate + S14 negative controls |
| G06-CROP-SESSION | unchanged, out of scope | `test_crop_sessions.py` |
| G07-DEVICE-ENROLLMENT | **operational**: enrollment, ownership, credential and revision proven on a supervised-gateway delivery; unenrolled publisher refused | CP01 operational controls |
| G08-AUTHN-AUTHZ | **operational**: transport authentication (broker journal + single-use attestation) and G01 authorization are separate and ordered | gate design + `junit-operational-native.xml` |
| G09-REVOCATION | **operational**: revocation while work is in flight refuses with zero mutation and is honoured without restart | `test_a_revoked_binding_…` |
| G10-IRRIGATION-HISTORY | unchanged (existing/store-level) | accepted |
| G11-VENT-HISTORY | unchanged | accepted |
| G12-MIGRATION-VERSION | unchanged (D01 historical compatibility conserved) | accepted |
| G13-BACKUP-RESTORE | unchanged: writers remain file-level class B with recorded rationale | `../s14-cp02/README.md` |
| G14-TRANSACTIONS | unchanged: accepted D02 allocation-wide exclusion; S15 adds no lock authority and does not repeat D02 | accepted |
| G15-AUDIT-HISTORY | unchanged | accepted |
| G16-STORAGE-ENGINE | unchanged; owner engine decision still required | accepted |
| G17-API-SCOPE | **operational**: node-topic scope and payload identity enforced at the running gateway | `test_out_of_scope_topic_and_spoofed_node_…` |
| `R25_G01_DISPOSITION` | device binding, connected ingress **and the operational ingress path** closed with native causal evidence; storage migration unchanged | CP01/CP02/CP03 |
| `R25_G02_RESIDUAL` | **OPEN** — G02 not started; no unmet G01 safety/authority requirement moved into G02 | this table |
| A5 (`A5_R1_Q02`) | conserved: `NOT_APPLICABLE_FOR_CURRENT_VERIFIED_CALLPATHS`; no wrapper added; the operational path needs none | accepted |
| S06 | conserved unchanged | accepted |

## §6 qualification

| key | value |
| --- | --- |
| `A06_FINAL_RESULT` | 10 passed / 0 failed / 0 errors / 0 skipped |
| `G01_FINAL_NATIVE_RESULT` | `tests/g01` **341 passed / 0 failed / 0 errors / 0 skipped** (the eight previously skipped broker-dependent controls now execute because the broker is configured) |
| `G01_OPERATIONAL_NATIVE_RESULT` | 7 passed / 0 / 0 / 0 |
| `G01_D50_D52_NATIVE_RESULT` | 15 passed / 0 / 0 / 0 |
| `G01_B07_NATIVE_RESULT` | 17 passed |
| `F04_AFFECTED_CONSUMERS` | `test_f04_gateway`, `test_f04_continuous_runtime`, `test_f04_causal_controls`, `test_f04_broker_to_f02_chain`, `test_f04_authority`, `test_f04_connected_lifecycle` → 86 passed; `test_f04_connected_authority`, `test_f04_domain_reconciliation`, `test_f04_lifecycle_corrections`, `test_f04_main_node`, `test_f04_network_recovery`, `test_f04_a5_a6_discharge`, `test_f04_durable_issuance` → 106 passed; `test_f04_d43_supervised_prototype`, `test_f04_d53_supervised_sender_qualification`, `test_f04_d54_real_session_loss` → 25 passed |
| `RUNTIME_FINGERPRINT_BEFORE` | 73,340 / `53f551c5b8673a3fa3c2aea95e6089912c1af8853985277fa2f3f12b467bba35` |
| `RUNTIME_FINGERPRINT_AFTER` | 73,340 / `53f551c5b8673a3fa3c2aea95e6089912c1af8853985277fa2f3f12b467bba35` |
| `RUNTIME_UNMODIFIED` | TRUE |

## Return terms

```
G01_INTEGRATED_QUALIFICATION=TRUE_WITHIN_THE_S15_SCOPE
G01_CANDIDATE_READY_FOR_CENTRAL_REVIEW=TRUE
G01_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW
TERM1_ACCEPTED=FALSE
GATE_SW_ACCEPTED=FALSE
GATE_FULL_ACCEPTED=FALSE
PHYSICAL_ENABLEMENT=FALSE
MERGE=NOT_PERFORMED   FORCE_PUSH=NOT_PERFORMED
DEPLOYMENT=NOT_PERFORMED   PHYSICAL_ACTUATION=NOT_PERFORMED
NEW_PARALLEL_LANES=NONE
```
