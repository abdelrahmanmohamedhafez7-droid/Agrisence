# F02-B4 — Source-Derived Readiness Record

**Checkpoint:** `CENTRAL_S5_CP02_FINAL_COMPATIBILITY_AND_B4_READINESS`
**Status:** `READY_FOR_ISOLATED_IMPLEMENTATION` (production source **not** implemented)

## §1 Scope correction (C05)

The Master Engineering Plan §6.2 scopes F02-B4 to **trusted in-process isolated
simulation v3 telemetry/heartbeat ingress**. It is explicitly *not* production
network ingress, operation evidence, commands or image upload.

The absence of implemented real sensor ingress is therefore **not** a prerequisite
blocking B4. Implementing bounded durable ingress *is* the B4 task. Any record that
treats missing network ingress as a circular blocker is wrong and is corrected here.

Four distinct readiness concepts must not be conflated:

| Concept | State |
|---|---|
| Readiness to **implement** isolated F02-B4 | `READY` — see §7 |
| **Acceptance** of isolated F02-B4 | `NOT_YET_IMPLEMENTED` |
| **Production deployment** readiness | `NOT_ESTABLISHED` |
| **Physical hardware** readiness | `NOT_ESTABLISHED` |

## §2 Existing reusable source (measured, not presumed)

4,778 lines across 14 committed modules. Inventory with per-module SHA-256:
`existing-reusable-source-inventory.json`.

| Module | Lines | Role for B4 |
|---|---|---|
| `iot/f01_contracts.py` | 671 | Strict raw-byte validation, JSON/JCS/digest, `f01-msg/3.0` selection |
| `iot/f02_schema.py` | 388 | IoT schema, version ownership, all table constraints |
| `iot/f02_database.py` | 409 | Provisioning, exclusive creation, private files, fingerprinting |
| `iot/f02_managed_database.py` | 218 | `ManagedSimulation` — the managed coordinator with commit/rollback |
| `iot/f02_b23_executor.py` | 192 | `SimulationExecutor`, `ResultHandle` — serialized execution |
| `iot/f02_b23_validation.py` | 181 | B2·3 validation helpers |
| `iot/f02_registry.py` | 403 | Deployment/principal/credential/node registry, binding revisions, channel grants, audit |
| `iot/f02_registry_extension.py` | 84 | Registry extension |
| `iot/f02_sessions.py` | 218 | `ReplayState`, `validate_replay`, `SessionAuthority`, `Sessions`, boot tombstones |
| `iot/f02_measurement_context.py` | 734 | Typed measurement and profile snapshot contracts |
| `iot/sensor_profile_catalog.py` | 870 | Sensor/profile catalogue |
| `iot/contracts.py` | 98 | Carrier contracts |
| `iot/adapters.py` | 117 | Ingest adapter surface (**not** a durable ingress) |
| `iot/f02_b1_preflight.py` | 195 | Preflight / private sandbox guard |

### §2a The schema already carries the B4 tables

`iot_event`, `iot_ingest_attempt`, `iot_sequence_gap`, `iot_stream_cursor`,
`iot_observation`, `iot_heartbeat` all exist with constraints. The **storage
substrate is present**; what is absent is the transactional *accept* path that
writes them atomically under authorization. This is a materially smaller delta
than "no persistence exists".

`EVENT_KEY = boot_id + stream + sequence` already defines the replay key shape.

## §3 Approved decision register (evidence-backed)

| # | Decision | Evidence |
|---|---|---|
| D1 | Protocol `f01-msg/3.0` selected explicitly, never wire-selected or downgraded | Plan §6.2; `f01_contracts.py` |
| D2 | Strict raw JSON/JCS/SHA-256 verification before interpretation | Plan §6.2; `f01_contracts.py` |
| D3 | Kinds limited to telemetry/heartbeat; legacy versions stay separate compatibility paths | Plan §6.2 |
| D4 | Serialized transaction via managed coordinator, `BEGIN IMMEDIATE` where required | Plan §6.2; `f02_managed_database.py` |
| D5 | Re-read all mutable authorization state inside the transaction | Plan §6.2 |
| D6 | Non-enumerating external rejection; no scope enumeration | Plan §6.2 |
| D7 | Replay key (deployment/node/boot/stream/sequence) + event ID + content digest | Plan §6.2; `EVENT_KEY` in `f02_schema.py` |
| D8 | Exact authorized duplicate returns original durable receipt, **no freshness refresh** | Plan §6.2 |
| D9 | Conflicting digest/ID, ID reused under another key, old sequence → reject | Plan §6.2 |
| D10 | New sequence above cursor records gaps and accepts atomically | Plan §6.2 |
| D11 | Safe integer exhaustion; no wrap; no silent replay-state reset | Plan §6.2; `MAX_SAFE` in `f02_schema.py` |
| D12 | Never partially accept a frame; durable receipt only after commit | Plan §6.2 |
| D13 | Typed register tuples, switch pairs, counter intervals need reviewed representation; no generic numeric substitute | Plan §6.2; `f02_measurement_context.py` |
| D14 | B3.1 synthetic evidence is not physical authority | Accepted B3.1 closure |
| D15 | No power-loss durability claim without actual tests | Plan §6.2 |
| D16 | Rule2 `active=rule2_comprehensive_v3`, `rollback=rule2_comprehensive_v2` | `config/core_component_registry.json` |

## §4 Unresolved owner decisions (must be resolved before implementation)

These are **not guessed** here:

1. **Initial-sequence policy** for a first-ever frame on a stream — accept as
   sequence 1, accept any first sequence, or require an explicit boot-handshake.
   Plan defers to "accepted design"; the design text does not fix it.
2. **Gap record granularity** — one row per missing range, or per missing sequence
   with a range column. Affects `iot_sequence_gap` shape only, not authority.
3. **Trusted receipt clock source** for the receipt timestamp — server wall clock
   at commit, or a monotonic anchor plus wall clock. Affects D8/D12 semantics.
4. **Duplicate receipt return shape** — byte-identical original receipt versus a
   normalized reconstruction. Plan says "original durable receipt"; the wire shape
   is unspecified.
5. **Counter-interval representation** in durable observation rows — which reviewed
   encoding satisfies D13 without inventing numeric semantics.

None of these blocks *writing* the ingress skeleton; all five block *acceptance*.

## §5 Required implementation delta

| Area | Delta |
|---|---|
| `iot/f02_ingest.py` **(new)** | The B4-A…E accept path: protocol selection, raw verification, authorization re-read, replay decision, atomic persistence, receipt |
| `iot/f02_schema.py` | Only if D2/D3 above require a column; otherwise **unchanged** |
| `iot/f02_registry.py` | Read-only consumption of existing queries; no new authority |
| `iot/f02_sessions.py` | Read-only consumption of replay/cursor state |
| Production API | **No change** — B4 is not exposed as an HTTP endpoint |

No SQLite guard, scientific model, threshold, schema migration or historical proof
artifact is touched.

## §6 Proposed test population (new, bounded)

- Protocol: explicit selection, wrong/wire-claimed version, downgrade attempt.
- Raw bytes: JCS canonicalization, digest mismatch, malformed JSON, oversize.
- Kinds: telemetry/heartbeat accepted; command/operation/image rejected.
- Authorization: cross-tenant, cross-environment, cross-node, cross-session,
  mixed binding revision, revoked credential, stale boot, missing channel grant.
- Replay: first frame, in-order, gap, exact duplicate (no refresh), conflicting
  digest, reused ID under another key, old sequence, max-sequence exhaustion.
- Atomicity: rollback injected at each material write boundary; commit failure;
  concurrent writers; concurrent revocation/supersession.
- Restart: duplicate after restart, lost response after successful commit.
- Conservation: historical domain records preserved; no partial frame.

## §7 Acceptance gates (before F02-C)

1. Every §6 group executes with real observed exits.
2. All five §4 decisions resolved and recorded.
3. No partial-frame acceptance demonstrated by injected failure at each boundary.
4. Duplicate never refreshes receipt time — measured, not asserted.
5. Historical records preserved — measured by before/after identity.
6. Rule2 active/rollback unchanged; no physical authority promoted.

## §8 Dependencies on later checkpoints

| Later checkpoint | Relationship |
|---|---|
| F02-C freshness worker | **Consumes** B4 durable receipts. B4 must not implement freshness. |
| F03 command ledger | Independent of B4; shares registry/session authority only. |
| F04 secure transport | Where A7 final acceptance becomes material. **Not** a B4 prerequisite. |
| F05 IoT gate | Consumes B4 evidence. |

## §9 Proposed checkpoint

`F02_B4_ISOLATED_INGRESS_IMPLEMENTATION` — single new module `iot/f02_ingest.py`
plus one new test suite, no production API wiring, no schema migration unless a §4
decision forces one.

## §10 Handoff category correction (C10)

The CP01 "A4/A5/A6/A7 dependency matrix" described **scratch tests** named A4–A7.
Those are not the independently frozen parallel engineering lanes. The real lanes:

| Lane | Identifier | Consumed by B4? |
|---|---|---|
| A4 | `A4_FULL_OFFLINE_RUNNER_QUALIFICATION` | **No** — offline runner qualification is a separate deliverable; carried to its own later reuse checkpoint |
| A5 | `A5_R1_Q02_REUSABLE_WRAPPER_FAIL_CLOSED_REQUIRED_BEFORE_REUSE` | **No** — Q02 wrapper reuse gate; carried forward |
| A6 | `A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE` | **No** — strict reconciliation before reuse; carried forward |
| A7 | `parallel/a7-secure-transport` | **Not now** — material only at F04 secure transport |

Acceptance of these independent preparation lanes does **not** authorize production
implementation. The moving A7 branch is not consumed.
