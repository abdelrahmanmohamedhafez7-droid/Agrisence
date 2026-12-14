# CP01 sanitized logical outputs (derived from 08_cp01_results.json)

All identifiers below are synthetic (`p5-*` family). No credentials, tokens, keys, passwords or real data appear.

`ok` = **True**, checkpoint = `P5_CP01`, classification = `SYNTHETIC_BOUNDED_AUTHORITY_VERIFICATION`.

## Runtime

- python: 3.11.2 (main, Apr  8 2026, 01:58:00) [GCC 12.2.0]
- sqlite: 3.40.1
- platform: Linux-6.1.158+-x86_64-with-glibc2.36

## Explicitly NOT claimed

- `P5_T01_AUTHENTICATED_PERMITTED_USER`
- `PRODUCTION_AUTHENTICATION`
- `PRODUCTION_AUTHORIZATION`
- `PRODUCTION_IDENTITY_STORE`
- `PRODUCTION_MIGRATION`
- `G01_INTEGRATED_ACCEPTANCE`

## F02 — managed synthetic principal/session authority (positive)

- boot: node_id=`p5-node`, old_boot=`None`, new_boot=`p5-boot-1`, new_session=`p5-session-1`, credential_version=1, binding_revision=1, authorized_by=`simulation-harness-admin`
- authority: node_id=`p5-node`, session_id=`p5-session-1`, credential_version=1, binding_revision=1, boot_id=`p5-boot-1`, replay_telemetry=None, replay_heartbeat=None
- replay_state: node_id=`p5-node`, boot_id=`p5-boot-1`, telemetry=None, heartbeat=None
- audit actor: `synthetic-principal:p5-principal`
- audit actions (ordered): `tenant_created`, `plot_registered`, `node_enrolled`, `credential_registered`, `credential_transition`, `binding_activated`, `node_transition`, `boot_started`

## F02 — denials (each must refuse and leave logical state unchanged)

| case | exception | refused | state_unchanged | detail |
|---|---|---|---|---|
| unknown_principal | ProvisioningError | True | True | synthetic authority unavailable |
| wrong_credential_version | ProvisioningError | True | True | synthetic authority unavailable |
| wrong_environment | ProvisioningError | True | True | synthetic authority unavailable |
| claimed_node_mismatch | ProvisioningError | True | True | synthetic authority unavailable |
| missing_administrator_authorization | ProvisioningError | True | True | trusted administrator boot authorization required |
| wrong_authorization_type | ProvisioningError | True | True | trusted administrator boot authorization required |
| forged_administrator_actor | ProvisioningError | True | True | unknown simulation administrator |
| unknown_session | ProvisioningError | True | True | session authority unavailable |
| non_principal_context | ProvisioningError | True | True | synthetic authority unavailable |

## F02 — bounded revocation observation (NOT a P5-T05 claim)

- session state after revocation: `revoked`
- invalidation audit rows: 1
- authorize refused (before restart): True (ProvisioningError)
- authorize refused (after lease close/reopen): True (ProvisioningError)
- reconnect refused (after lease close/reopen): True (ProvisioningError)

## F03 — caller-authority admission + command ledger (positive)

- admission note: `admitted in-process; G01 owns authentication and F02-C owns authority resolution`
- admitted scope: `('simulation', 'sim', 'p5-tenant', 'p5-farm', 'p5-plot')`
- outcome: `recorded`, disposition: `AUTHORIZED`, provenance: `fixture`
- intent: `pump_run`, resource_key: `v1:["p5-farm","p5-plot"]`
- ledger rows: 1, outbox intents: 1

## F03 — denials (each must refuse with ledger digest unchanged)

| case | exception | refused | state_unchanged | detail |
|---|---|---|---|---|
| credential_shaped_token | AdmissionRefused | True | True | credential-shaped field(s) refused at the F03 boundary: ['token']; F03 does not authenticate callers (G01 does) |
| credential_shaped_password | AdmissionRefused | True | True | credential-shaped field(s) refused at the F03 boundary: ['password']; F03 does not authenticate callers (G01 does) |
| unresolved_raw_tenant | AdmissionRefused | True | True | unresolved-authority field(s) refused: F03 accepts resolved scope only, got ['raw_tenant'] |
| malformed_scope_dict | AdmissionRefused | True | True | F03 requires an already-resolved LedgerScope; it does not resolve credentials or derive scope from a caller |
| missing_authorization | AdmissionRefused | True | True | the only authorisation kind available in CP02 is an explicit simulation fixture; no connected authority type exists |
| wrong_authorization_type | AdmissionRefused | True | True | the only authorisation kind available in CP02 is an explicit simulation fixture; no connected authority type exists |
| unresolved_claim_field | AdmissionRefused | True | True | unresolved-authority field(s) refused: F03 accepts resolved scope only, got ['claim'] |
| cross_scope_resource | F03ScopeError | True | True | F03ScopeError: the resource does not belong to the resolved scope |

## Causal control (disposable /tmp copy; mutant never committed)

- target: `iot/f02_sessions.py`
- original anchor: `if len(rows)!=1 or (claimed_node is not None and claimed_node!=rows[0][0]):`
- mutant anchor: `if len(rows)!=1:  # CP01 causal mutant: claimed-node comparison neutralised`
- mutated paths: ['iot/f02_sessions.py']; mutant_committed=False
- pristine exit: 0 → stdout `CAUSAL_DENIAL_DETECTED=YES`
- mutant exit: 1 → stdout `CAUSAL_DENIAL_DETECTED=NO`
- rebuilt exit: 0 → stdout `CAUSAL_DENIAL_DETECTED=YES`
- rebuilt matches pristine: True

