# GC-S14 ledger — finite G01 closure on `arena/92fe256e-agrisense`

Entry: `6a150aba9785e3aa1fd44cc9c70ef40d5562b1e8` / tree
`0908b8e002287f7e19c374f37811167fd057c0dd`, branched from `cf6ec596`.
Publication: `e3bb2078` (CP01) → `0b5a15ff` (CP02) → this commit (CP03), all on the execution
branch, fast-forward from the entry commit.

## Runtime

| key | value |
| --- | --- |
| `RUNTIME_IDENTITY` | `/home/user/p1s10-runtime/venv/bin/python`, CPython 3.12.12 |
| `RUNTIME_FINGERPRINT_BEFORE` | 73,340 entries / `53f551c5b8673a3fa3c2aea95e6089912c1af8853985277fa2f3f12b467bba35` |
| `RUNTIME_FINGERPRINT_AFTER` | 73,340 entries / `53f551c5b8673a3fa3c2aea95e6089912c1af8853985277fa2f3f12b467bba35` |
| `RUNTIME_MODIFIED` | NO |
| `A06_FINAL_RESULT` | 10 passed / 0 failed / 0 errors / 0 skipped (runtime-identity entry + N01–N08 binder controls) |

## Connected device end-to-end (§3)

| key | value |
| --- | --- |
| `DEVICE_G01_TRANSPORT` | real Mosquitto 2.0.23 over mutual TLS, loopback, device certificate `d1`/`device-one` |
| `DEVICE_G01_AUTHENTICATION` | `MqttTransport.receive` → `BrokerVerifier.verify` single-use attestation; publisher identity from the broker's own journal, not from the payload |
| `DEVICE_G01_AUTHORIZATION` | `services.g01.connected_ingress.authorize_delivery` → `device_authority.admit_authenticated_principal` (ownership binding, F03 live authority, credential + binding revision, declared farm/plot) |
| `DEVICE_G01_CONSUMER` | `iot.f02_b23_executor.SimulationExecutor.submit_ingest` — the accepted durable F02 boundary; nothing new consumes |
| `DEVICE_G01_EFFECT` | committed row in the authoritative F02 store + durable receipt; counts read back through a managed lease |
| `DEVICE_G01_PROVENANCE` | topic, tenant/node, `tls_peer_subject`, principal, `credential_id`, `authority_revision`, `binding_revision`, farm/plot, `verifier_attestation_id`, `wired_bytes_sha256` |
| `DEVICE_G01_POSITIVE` | 1 real delivery ⇒ 1 attestation redemption ⇒ 1 effect (no double consumption) |
| `DEVICE_G01_NEGATIVES` | revoked binding (`authorization`), unenrolled identity (`authorization`), verifier/G01 scope disagreement (`authorization`/`enrollment`), stale binding revision (`authorization`), replayed attestation (`authorization`, "already been redeemed"), payload identity spoofing (`consumer`, `not_authorized`), unsupported capability (`consumer`, `not_authorized`) — each with zero protected mutation |
| `DEVICE_G01_NATIVE_RESULT` | 11 passed / 0 failed / 0 errors / 0 skipped |
| `DEVICE_G01_SECOND_PATH` | NONE — no probe, no second consumer, no second authority, no manual insert |

## Device authority on the managed boundary (§4)

| key | value |
| --- | --- |
| `DEVICE_AUTHORITY_READS_MANAGED` | `live_authority`, `binding_for`, `binding_for_principal` all open via `read_connection` → `ManagedSqliteOpener` |
| `DEVICE_AUTHORITY_NEW_AUTHORITY` | NONE (accepted opener + admission only) |
| `DEVICE_AUTHORITY_LIFETIME_EXCLUSION` | a default read holds the admission; a maintenance lease over the same allocation is refused `operations_in_flight` while it is open and granted after it closes |
| `DEVICE_AUTHORITY_CROSS_PROCESS_EXCLUSION` | default reads from an independent thread during a maintenance interval are refused `maintenance_in_progress` |
| `DEVICE_AUTHORITY_RECONCILER` | the reads are reconciler-visible (`g01-device-binding-principal` quality `ok`) |

## A6 (§4)

| key | value |
| --- | --- |
| `A6_ACCEPTED_POPULATION` | 11 operations / 9 roots / 2 children — conserved exactly, control asserts 11/9/2 |
| `A6_EXTENSION` | `g01-a6-device-reads`: 3 operations / 3 roots / 0 children, separate campaign so the accepted verdict is not re-defined |
| `A6_EXTENSION_OBSERVED` | observations 3 = expected 3, failures 0, on the production default path (no `connection=`, no query supplied) |
| `A6_EXTENSION_NEGATIVES` | no grant for a transport identity ⇒ `None` from `binding_for_principal` while the other reads answer; no live F03 authority ⇒ `DeviceAuthorityRefused`, never fabricated |
| `A6_CLASS_A` | every normal/maintenance open that a live call path performs; instrumentation at the real open, no invented SQLite open |
| `A6_CLASS_B` | `verify_journal_snapshots`, `_file_sha256`/manifest, `_assert_membership`, campaign fixture copies, backup/restore artifact describe (`_normalize_artifact`/`_describe_artifact`) — file-level, exact paths in `../s14-cp02/README.md` |
| `A6_MAINTENANCE_OWNED` | online snapshot and restore-from-journal opens are A-in-maintenance (exclusive per accepted D02), observed through the recovery operation |
| `A6_G01_G17_LEDGER` | see the per-row table below |
| `A6_VERDICT` | conserved machinery (`qualify_campaign`), independent plan declared before execution, parent/child conservation, failed-open accounting intact |

### A6 G01..G17 — per-requirement disposition (conserved, updated only where S14 observed something)

| id | requirement | disposition after S14 |
| --- | --- | --- |
| G01-USERS | users & human authentication | unchanged: accepted G01 identity/owner bootstrap; S14 did not touch human auth |
| G02-MEMBERSHIP | tenant membership | **G02 residual, still open** — not implemented in S14 |
| G03-ROLES | role & permission semantics | unchanged (`scope≠role` conflict remains Central's to compose) |
| G04-FARM-OWNERSHIP | farm ownership | unchanged; farm scope now also bound into the device delivery provenance |
| G05-PLOT-SCOPE | plot ownership & farm association | unchanged; plot scope carried as `None`/declared and checked by the device admission |
| G06-CROP-SESSION | crop sessions & historical identity | unchanged; not in S14 scope |
| G07-DEVICE-ENROLLMENT | device ownership & enrollment | **strengthened**: ownership grant, device identity, credential revision and binding revision proven on a real broker delivery, refusals for unenrolled/revoked/stale |
| G08-AUTHN-AUTHZ | authentication vs authorization separation | **strengthened**: transport authentication (broker journal + single-use attestation) is separate from G01 authorization; the scope-disagreement negative proves they cannot be conflated |
| G09-REVOCATION | membership & device revocation | **strengthened**: a revoked binding refuses at `authorization` with zero protected mutation on the real path |
| G10-IRRIGATION-HISTORY | irrigation history preservation | unchanged (existing, reusable) |
| G11-VENT-HISTORY | ventilation history preservation | unchanged (existing, reusable) |
| G12-MIGRATION-VERSION | migration & schema versioning | unchanged: D01 historical representation compatibility stays accepted |
| G13-BACKUP-RESTORE | backup, restoration, retention | unchanged: source/artifact observed; writers remain class B with recorded rationale |
| G14-TRANSACTIONS | transaction boundaries & concurrency | unchanged: accepted D02 cross-process locking; S14 adds no lock authority and does not repeat D02 |
| G15-AUDIT-HISTORY | audit & historical preservation | unchanged |
| G16-STORAGE-ENGINE | storage authority & engine | unchanged: owner decision still required |
| G17-API-SCOPE | actual API scope/auth behaviour | **strengthened**: the out-of-binding channel negative proves topic/principal scope is enforced at the real ingress, not documented as a trust gap |

## A5, S06, R25

| key | value |
| --- | --- |
| `A5_R1_Q02_G01_APPLICABILITY` | `ACCEPTED_WRAPPER_REUSE_IN_G01=NOT_APPLICABLE_FOR_CURRENT_VERIFIED_CALLPATHS` — conserved; A5 not reopened; no new wrapper; the device path reaches the durable boundary in-process |
| `S06_ACCEPTED_EVIDENCE` | conserved unchanged (classes C/E/F dispositions are not re-litigated in S14) |
| `R25_G01_DISPOSITION` | device binding and connected device path now closed with native causal evidence; storage migration unchanged |
| `R25_G02_RESIDUAL` | **OPEN** — G02 not started; no unmet G01 safety/authority requirement was moved into G02 |

## B07_R14 (§6)

| key | value |
| --- | --- |
| `B07_R14_FILE` | `iot/f03_owned_recovery.py` |
| `B07_R14_BLOB_AT_CF6EC596` | `9d115738dcdefa9bc3e3ec987d22053591b03d43` |
| `B07_R14_BLOB_AT_HEAD` | `9d115738dcdefa9bc3e3ec987d22053591b03d43` (identical) |
| `B07_R14_SHA256` | `482900578de4a998b60c6a1159b84c9dc511f44feb26de2c3024cdbcbcb72759` |
| `B07_R14_CALL_SITE` | line 3467, `verify_coupled_review_signature`: fixed `openssl pkeyutl -verify -pubin -rawin` argv, three memfds via `pass_fds`, `capture_output=True`, `check=False`, `timeout=10`, no shell, no caller-selected command, non-zero exit ⇒ `RecoveryRefused` |
| `B07_R14_CONTROL` | `tests/test_f03_b07_matrix.py` pins the exact call site (not an occurrence count): **17 passed** |
| `B07_R14_DIAGNOSTIC` | `../s14-cp02/b07_invocation_diagnostic.json`: valid signature exit 0, wrong signature exit 1, wrong payload exit 1, `fails_closed=true` |
| `B07_R14_GLOBAL_EXEMPTION` | NONE — the exception names one file and now one exact invocation |
| `B07_R14_LIVE_CONTROLS` | `test_f04_d50_actual_review.py` 3 failed / 2 passed and `test_f04_d52_durable_coupled_recovery.py` 7 failed: **PRE-EXISTING** (identical counts at `cf6ec596`, `6a150aba`, HEAD; supervised gateway never reaches `BROKER_SUBSCRIPTIONS_READY`). Not counted as passes, not hidden. |
| `B07_R14_REOPENED` | NO |

## Return terms

```
G01_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW
TERM1_ACCEPTED=FALSE
GATE_SW_ACCEPTED=FALSE
GATE_FULL_ACCEPTED=FALSE
PHYSICAL_ENABLEMENT=FALSE
G01_INTEGRATED_QUALIFICATION=TRUE_WITHIN_THE_S14_SCOPE
G01_CANDIDATE_READY_FOR_CENTRAL_REVIEW=TRUE
G01_FINAL_AFFECTED_NATIVE_RESULT=326 passed / 8 skipped (G01) + 11 passed (device E2E) + 10 passed (A06) + 17 passed (B07_R14)
MERGE=NOT_PERFORMED
FORCE_PUSH=NOT_PERFORMED
DEPLOYMENT=NOT_PERFORMED
PHYSICAL_ACTUATION=NOT_PERFORMED
NEW_PARALLEL_LANES=NONE
```
