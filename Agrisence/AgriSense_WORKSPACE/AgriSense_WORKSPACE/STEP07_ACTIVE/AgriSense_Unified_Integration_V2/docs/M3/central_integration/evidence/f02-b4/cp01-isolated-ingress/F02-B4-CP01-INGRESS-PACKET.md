# F02-B4 CP01 — Isolated Ingress Implementation

**CHECKPOINT** `F02_B4_CP01_ISOLATED_INGRESS_IMPLEMENTATION`
**STATUS** `READY_FOR_CENTRAL_B4_REVIEW`

## 1. Identity

| Field | Value |
|---|---|
| `ENTRY_HEAD` | `90096ce7b8fd88ccf14003c6a526ff1327125b3a` |
| `ENTRY_TREE` | `d4882ca93f5374037570f589285c1652d5946df0` |
| `S5_FROZEN_BASELINE` | `90096ce` / `d4882ca9` — frozen, unchanged, still an ancestor |
| `FROZEN_S4_BASELINE` | `3792303` / `88e566dd` — preserved |
| `EXECUTED_CANDIDATE_HEAD` | `1206f4e47bcd76ca518be4d2d76d830977f7cb2f` |
| `EXECUTED_CANDIDATE_TREE` | `4487095d7a7e3f898c1d17f50a19edb2ae78a11b` |

## 2. Runtime revalidation

| Requirement | Expected | Measured |
|---|---|---|
| CPython | 3.12.12 | 3.12.12 |
| SQLite | 3.50.4 | 3.50.4 |
| OpenSSL | 3.0.20 | 3.0.20 |
| Package freeze entries | 123 | 123 |
| Package freeze SHA-256 | `75d305cf…97e61f7a1ed339597` | match |
| Build-tools freeze SHA-256 | `60a5bf7f…d6ec8dd2` | match (`a3-runtime/evidence/build-tools-freeze.txt`) |
| Native manifest | 9 files | **9/9 verified**, 0 mismatched, 0 missing |

`ADDITIONAL_RUNTIME_RECONSTRUCTIONS=0`. The existing runtime was reused after
revalidation; nothing was rebuilt.

## 3. Default-database incident disposition

`DEFAULT_DATABASE_INCIDENT_DISPOSITION=UNAUTHORIZED_RESIDUE_REMOVAL_PROCEDURAL_NONCONFORMANCE`

`PROTECTED_USER_ROW_LOSS=NOT_OBSERVED_IN_REPORTED_INSPECTION`,
`RETROACTIVE_DELETION_AUTHORIZATION=NOT_GRANTED`.

Recorded in `s5/bounded-freeze/`. No deletion was repeated in this checkpoint. The
new suite inspects the default path and asserts only that ingress does not create
it; it never removes anything, and any unexpected pre-existing database stops the
run rather than being cleaned.

## 4. Owner decisions as implemented

| Decision | Implementation |
|---|---|
| **B4-D01** initial sequence | First sequence accepted anywhere in `[0, 9007199254740991]`. A positive first sequence records `0 .. seq-1`. A missing cursor raises `sequence_rejected` — corruption, not an empty stream. No boot/session is inferred from telemetry. |
| **B4-D02** gap granularity | One `iot_sequence_gap` row per contiguous interval via `first_missing`/`last_missing`/`detected_by_sequence`/`detected_at_utc`. Never one row per sequence. |
| **B4-D03** receipt clock | Trusted receipt instant captured **once**, inside the transaction, only after authorization. Source `sent_at` and per-reading `observed_at` are stored separately in their own wire columns. The incoming message cannot supply receipt time. No F02-C freshness threshold. |
| **B4-D04** duplicate receipt | Stable receipt derived from persisted identity plus the original receipt time. An exact authorized duplicate returns the original fields unchanged; only `disposition` reports the duplicate. Semantic equality is asserted, not transport byte equality (no wire contract approved). |
| **B4-D05** typed representation | Exact raw bytes preserved in `raw_utf8` independently of `content_sha256`. No fabricated derived quantity: readings persist with `normalization_status` of `raw_only` or `unsupported` and NULL normalized value/unit. No new tuple encoding, no counter-interval reconstruction. |

## 5. Implementation delta

| Path | Change |
|---|---|
| `iot/f02_ingest.py` | **New**, 612 lines — the bounded B4-A…F transactional accept path |
| `tests/test_f02_b4_ingest.py` | **New**, 41 controls |
| `iot/f02_b23_executor.py` | **Unchanged** |
| `iot/f02_managed_database.py` | **Unchanged** |
| `iot/f02_sessions.py` | **Unchanged** |
| `iot/f02_schema.py` | **Unchanged** — `SCHEMA_VERSION_UNCHANGED=TRUE` |

`ACTUAL_SOURCE_REUSE` — the ingress consumes `f01_contracts.validate_message`,
`ManagedSimulation._owned_connection/_commit/_rollback`, `Registry`,
`Sessions`, `validate_boundary`, `validate_extension`, `validate_replay` and the
six existing B4 tables. No second persistence system and no competing allocator
were introduced; `_private_sandbox` from B1 remains the only sandbox gate.

The minimum typed executor integration turned out **not** to be required: the
ingress drives the existing lease on its owning thread, and the exclusive startup
lock plus `_owned_connection` already serialise admission. `_check_request_bounds`
and the executor dispatch population were therefore left untouched rather than
modified speculatively.

## 6. Two real defects found by the controls

Both were found by the tests, not by inspection, and both are recorded because
they are the kind of thing that passes silently otherwise.

1. **Authorization ignored the trusted principal.** The first implementation
   resolved session/boot/credential/binding state but never bound the *principal*,
   so a caller presenting an unknown principal while riding an active session was
   **accepted**. The credential reference is now bound to the trusted
   `principal_ref` and `credential_version` inside the transaction; both negative
   cases now return `not_authorized`.

2. **A business refusal escaped the lease boundary.** Refusals originally raised
   through the `ManagedSimulation` context. The lease deliberately treats any
   escaping exception as uncertain ownership and fails closed, which left an
   active marker and made the database unreopenable. Refusals now return a bounded
   outcome, so a rejected frame leaves the runtime cleanly published and
   restartable while still writing its trusted attempt record.

## 7. Executed evidence

| Group | Collected | Passed | Failed | Skipped | Post-state |
|---|---|---|---|---|---|
| B4 ingress (`test_f02_b4_ingest.py`) | 41 | **41** | 0 | 0 | PASS |
| Directly affected B1/B2/B2.3 regression | 255 | **255** | 0 | 0 | PASS |
| B3.1/B3.2 neighbours (dev control) | 39 | **39** | 0 | 0 | n/a |

`ACTUAL_PROCESS_EXITS` — child exit 0, wrapper exit 0, overall 0 for both
authoritative groups. Run IDs `8b12159bbecf…` (ingress) and `e874cd632b45…`
(regression). JUnit case counts equal the transcripts exactly (41 and 255).

Both authoritative groups ran through `recover.py case` → the committed A3 wrapper
with same-process bootstrap, under fresh candidate-bound authority.

Coverage against the mandated population: protocol v3 selection, wrong/downgraded
version (×3), duplicate keys, malformed JSON, digest mismatch, oversize, unsupported
kind, raw-byte preservation; valid telemetry and heartbeat, cross-environment,
three foreign principals, stale session, superseded binding, mixed-plot frame,
no-disclosure-before-authorization; initial zero, initial positive gap, in-order,
new gap, exact duplicate, duplicate time preservation, conflicting digest,
conflicting ID, ID reuse under another key, old sequence, missing cursor via
corruption path, max sequence, no wrap, boot tombstone, authorized reconnect;
atomic persistence, refusal conservation, injected mid-write failure, injected
commit failure, clean restart duplicate, clean close, serialized concurrent
duplicates, concurrent conflict, exclusive-lease refusal, revocation supersession,
nonempty domain conservation, default-database non-creation.

## 8. Schema and protected state

`SCHEMA_VERSION_UNCHANGED=TRUE` — no migration, no new column, no new table, no
trigger. `PROTECTED_STATE_INTEGRITY=PASS` — no production API route, legacy
adapter, scientific model, calibration datum, threshold, historical proof document,
F01 contract or SQLite guard was modified.
`SCIENTIFIC_ARTIFACT_INTEGRITY=PASS`.
`ACTUAL_NONEMPTY_DOMAIN_CONSERVATION=PASS` — eleven identity/history tables
conserved exactly across accepted ingress.

## 9. Unresolved recovery requirements

- **Uncertain-ownership recovery is not implemented**, by design. An injected
  commit failure or mid-write failure leaves an active/uncertain marker and the
  lease refuses to reopen. This is the accepted fail-closed policy; a reviewed
  recovery design is required before any automatic re-entry, and none is claimed.
- **Exact crash-recovery semantics** (process death mid-commit) are not claimed;
  no power-loss durability claim is made.
- Rejected-attempt logging is bounded to the trusted internal attempt row; no new
  retention, quota or rate-limit policy was invented.

## 10. Downstream

`F02_C_READINESS=BLOCKED_PENDING_B4_ACCEPTANCE` — F02-C consumes durable receipt
semantics that Central has not yet accepted. F03/F04/F05 remain
`NOT_STARTED`. The readiness record's earlier claim that F03 is independently
authorized is **withdrawn**: F03 depends on the accepted F02 sequence.
`RT02=OPEN_SEPARATE_QUALIFICATION`, `A7_FINAL_ACCEPTANCE=PENDING`,
A4/A5/A6 deliverables preserved and not consumed.

Isolated B4 is **not** promoted to network, hardware or deployment readiness.

## 11. Status

`STATUS=READY_FOR_CENTRAL_B4_REVIEW`
