# CP02 integration prerequisites and explicit non-claims

**Checkpoint:** `P7_CP02_FAULT_AND_INCIDENT_LIFECYCLE`
**Status:** CP02 candidate is isolated; independent CP02 acceptance is a separate pending gate.

This record lists dependencies that the CP02 candidate does not satisfy. The SQLite fixture and synthetic policy catalog are evidence for local lifecycle behavior only; they do not close any production, shared-integration, or lane acceptance gate.

## Before any production/source integration

1. **Producer contracts and provenance:** source owners must approve exact producer schema/ref/version and delivery/receipt semantics for tank/water-source, pump-result/no-flow, ventilation window/position, camera capture, inference/diagnosis, and any other G04 inputs. CP02's `fixture.*` records and `p7-cp02-fixture/1` are not producers. Reuse accepted source event/state labels only; no caller label or source proposal is authentication, verified physical evidence, measured behavior, or approved inference.
2. **Trusted identity/scope:** independently accepted production P5/G01 principal/membership/tenant authority, the applicable F02 device/session/binding authority, and any F03 resolved-scope admission/consumer integration are prerequisites. R1's `synthetic_scope_context` and CP02 actor/scope fixtures are test-only. A separate production authorization and non-disclosing read/interaction contract is absent.
3. **G04 policy authority:** an owner-approved, versioned trigger taxonomy, resource/fault correlation model, dedup/storm policy, severity and escalation semantics, recipient/tenant policy, source precedence, ordering behavior, and recovery-evidence eligibility/schema are required. CP02 `S1`/`S2`, fixture mappings, synthetic recovery rule, and synthetic 60-second recovery evidence bound are not production policy or freshness thresholds.
4. **Recovery evidence:** actual recovery requires an eligible, source-backed, independently validated, correctly scoped, ordered, policy-approved evidence contract. CP02's `p7-cp02-synthetic-recovery-evidence/1` is a fixture assertion only. Silence, elapsed time, offline status, missing telemetry, command ACK, ACK/read/mute, or a user interaction must never become recovery evidence.
5. **Time/freshness authority:** source observation, receipt, processing, and trusted simulation times require separate production ownership and validated source-clock/order rules. No production freshness threshold is accepted here. CP02 only uses explicitly supplied synthetic simulation time for fixture order and one synthetic recovery-age rejection bound.

## Before persistence/service integration

- CP02 SQLite uses one explicitly supplied local file path, a schema version, WAL/FULL settings, `BEGIN IMMEDIATE`, uniqueness constraints, and append-only evidence/audit/interaction triggers. Its C14-C16 tests do not qualify production storage, encryption, backup, migration, retention, privacy, availability, multi-host coordination, or operational recovery.
- A future accepted storage owner must define durable schema/upgrade ownership, encryption/key management, retention/deletion/audit policy, backup/restore, failure modes, isolation, concurrency limits, monitoring, and service lifecycle. Do not copy the candidate SQLite file into a shared or production database.
- CP02 has no route, HTTP schema, worker, scheduler, queue, or outbox. CP03 remains unauthorized and owns any future durable notification outbox/retry/backoff/restart behavior. No provider request, delivery receipt, actual delivery, or user notification was performed.

## Before user-facing/physical/integrated behavior

- CP04 remains unauthorized. User-facing acknowledge/read/mute, recipient discovery, revocation, preferences, notification rendering, per-node indicator color, buzzer, durable camera receipt, and P4/G04 reconciliation require independent accepted contracts. CP02 interactions are inert append-only simulation history.
- CP05 remains unauthorized and has not run. It will require separately authorized final integrated regression after applicable upstream interface, storage, identity, outbox, and notification acceptance gates.
- No canonical runtime, integrated service/provider behavior, real inference, MQTT interoperability, hardware, physical measurement, physical command, actuation, live notification delivery, merge, PR, Central integration, or production operation was performed or qualified.
- Independent Central CP02 review must occur after candidate qualification/publication. Until it accepts, keep official `refs/heads/parallel/p7-g04-alerts-notifications` at accepted CP01 head `09c9a5cc4441e54886e920a12a42e2679e54b733`.

## Directive 06 finite-correction boundary

CP02-R1 adds exact fixture mapping/version/provenance checks, a separate synthetic source-clock identity, a fixture-only timestamp consistency gate, five-dimension consumer-read/aggregate filters, scoped interaction identity, and a completed synthetic inference fixture that is distinct from camera receipt or missing inference. These corrections do not supply any missing production prerequisite above. The complete bounded execution and mutation bundle is under `R1/execution/` and `R1/mutations/`; no source owner has approved the synthetic mappings, clock rules, inference input, actor fixture, tenant authority, or recovery policy. Independent Central CP02-R1 review remains pending.

## Candidate result interpretation

Every CP02 control and every P7-T01–T13 link reports only a named local test or causal mutation on this bounded candidate. `PASS` means that test assertion passed; it is not full control, source-owner approval, production acceptance, integrated behavior, or P7/G04 lane acceptance. See `CP02_P7_T01_T13_CROSSWALK.md` and the actual Directive 06 execution bundle in `R1/execution/` and `R1/mutations/`.
