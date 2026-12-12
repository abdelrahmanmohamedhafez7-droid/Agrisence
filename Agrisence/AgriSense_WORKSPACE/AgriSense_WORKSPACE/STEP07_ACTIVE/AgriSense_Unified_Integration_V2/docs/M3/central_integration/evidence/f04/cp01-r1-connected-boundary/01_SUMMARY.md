# F04 CP01-R1 — Connected Boundary Closure

**Checkpoint:** `F04_CP01_R1_CONNECTED_BOUNDARY_CLOSURE`
**Entry HEAD:** `fcc42192bd6a291032ddeac97f4ae6f3f3d84ae5`
**Entry tree:** `d33baa8e0acad0667e239ba907f72341c34b9e9a`
**Entry parent:** `73b7c6c1057342af83225b1844b0c3e0cb0b1123`
**Disposition:** `F04_CP01_R1_CONNECTED_BOUNDARY_ACCEPTANCE_CANDIDATE`

---

## 1. Central was right on all three findings

Every finding was **reproduced against pristine CP01 before any correction**. The
reproduction probes are committed beside this document and their output is unedited.

### C1 — a principal with no authority could acknowledge another device's command

CP01 `admit_receipt()` derived the transport principal and **discarded the result**. It
then called `f03_connected.admit_connected_receipt`, which verifies the *message*
against the F03 ledger's authority but never establishes who is speaking.

`C1_REPRODUCTION.json` shows the exact failure:

```
impostor_f02_authority_for_node_n : "REFUSED: synthetic authority unavailable"
C1_N1_foreign_principal.outcome    : "acknowledged"
durable_receipts_before            : 0
durable_receipts_after             : 1
durable_inbox_rows                 : [["cmd-cb231802…", "ack", 1]]
IMPOSTOR_FIRST_created_durable_row : true
```

The impostor is a genuinely enrolled identity — just on a **different node**. F02 refuses
them all authority over node `n`. They nonetheless created an `applied=1` durable inbox
row for node `n`'s command. That is a real authorization bypass, not a formality.

### C2 — caller bytes reached the transport with no durable gate at all

`C2_REPRODUCTION.json`:

```
gateway_ledger_conn             : null
forged_bytes_reached_transport  : true
bytes_sent                      : '{"arbitrary":"bytes-never-issued"}'
topic_sent                      : "agrisense/down/attacker-chosen"
gateway_reported                : "dispatched"
f03_outbox_dispatch_called      : false
C2_BYPASS_CONFIRMED             : true
```

No ledger, no claim, no command, no wire binding — and the gateway reported `dispatched`.

### C3 — a static preflight helper and permissive outcome handling

The preflight existed but nothing bound it to a gateway instance, and
`_classify_ingress_outcome` accepted anything that was not literally `rejected`,
reporting `receipt: None` for a missing receipt.

### C4 — the A5/A6 attribution was wrong

CP01 cited `tests/test_f02_b3_2_s3_r18_a06.py` as proof of the seven A6 strict
reconciliation predicates. Central inspected that file and found pump-runtime authority,
representability and concurrent-policy controls. **Central is correct.** The corrected map
is in `C4_A5_A6_CORRECTED_MAP.md`, where the reconciliation predicates are marked
`OPEN_BLOCKING_APPLICABLE_REUSE` rather than being claimed.

---

## 2. What was changed

Two existing files, two new files. `iot/f04_transport.py` is byte-identical to its pin
`1a7bb7a5160de9d2f0fa895ab029bd0fd352464f`.

| Path | Change |
|---|---|
| `iot/f04_gateway.py` | C1 receipt authority, C2 durable dispatch, C3 startup + outcomes |
| `tests/test_f04_causal_controls.py` | M6 rewritten: the bypass signature no longer exists |
| `tests/test_f04_connected_lifecycle.py` | **new** — 25 C1/C2/C3 controls |

### C1 — receipt authority now uses the real F02 boundary

`_revalidate_receipt_authority` calls only the supported entry point:

```
SimulationExecutor.authorize_session(principal, session_id, claimed_node=…)
  -> Sessions.authorize_session  (owner thread, own managed transaction)
     validates extension + boundary + replay, resolves
     node -> active credential -> active node -> tenant -> deployment -> active binding
     -> active session -> credential version + binding revision
  -> SessionAuthority
```

The returned snapshot must then agree, field by field, with the ledger's expectation for
the command **and** with the F01 message. No private transaction helper is called through an
unowned connection; no authorization SQL is written.

**Cross-store linearization — stated honestly.** F02 and F03 are distinct stores with no
shared transaction. The guarantee is therefore *detectability*, not atomicity: an F02
snapshot is taken before F03 consumption and again after, and the receipt is refused unless
both agree. When they disagree the response says so explicitly:

```
superseded_by_concurrent_change: true
authority_linearization: "f02_moved_during_f03_consumption"
applied_before_detection: <what F03 recorded before the change was detected>
```

The caller is told the two stores disagreed rather than being told the ACK succeeded.

### C2 — dispatch goes through the real outbox

The bypass signature is **gone**; the old call shape cannot be expressed. The only path is:

```
Gateway.claim_next  -> f03_outbox.claim_next
Gateway.dispatch_claimed(claim, owner_token=…)
  -> f03_outbox.dispatch
       -> _reserve_for_send: clock, ownership, attempt state, already-reserved,
          disposition, issued-wire binding + payload hash, current authority, expiry
       -> adapter.send  (our _OutboxTransportAdapter)
```

The adapter transmits the **persisted** issued wire, re-reads it, and refuses if absent or
inconsistent. Failure mapping keeps the distinction that matters:

| Transport behaviour | Adapter raises | Outbox treats as | Retry |
|---|---|---|---|
| `outcome='refused'` | `DispatchFailure` | ABANDONED / TRANSPORT_REFUSED | **eligible** |
| raised exception (unknown) | `DispatchInterrupted` | stays CLAIMED, possibly-sent | **never automatic** |
| indeterminate outcome | `DispatchInterrupted` | stays CLAIMED | **never automatic** |

A transport refusal is reported as `verdict_class: transport`; a domain gate stays `domain`.

### C3 — startup and outcome strictness bound to the execution boundary

The preflight now runs at **gateway construction**, not as an optional static helper. The
backend root is derived from the module's own location, never from cwd — cwd is the value
the preflight compares *against*. Ingress outcomes are classified strictly: `accepted` and
`duplicate` require a complete `DurableReceipt`; anything else is refused with
`ingress_outcome_unknown`, `accepted_outcome_without_receipt` or `receipt_incomplete`.

The required receipt fields are the **frozen** `DurableReceipt` fields and no more. An
earlier draft of this guard required `session_id`, which the contract does not carry; that
was an invented field and was removed rather than enforced.

---

## 3. Test population

| Population | Collected | Passed | Failed | Error | Skipped | xfail | Exit |
|---|---|---|---|---|---|---|---|
| F04 CP01-R1 (5 modules) | 98 | 98 | 0 | 0 | 0 | 0 | 0 |
| F03 full regression | 225 | 225 | 0 | 0 | 0 | 0 | 0 |
| F02 affected (ingest + A06) | 53 | 53 | 0 | 0 | 0 | 0 | 0 |

All through the A3 wrapper, `A3_WRAPPER_FINAL: PASS` on each.

**Historical node conservation: 73 → 73.** Per-module at the candidate:

```
test_f04_transport            34   (unchanged)
test_f04_authority            14   (unchanged)
test_f04_gateway              14   (unchanged)
test_f04_causal_controls      11   (unchanged; M6 rewritten in place)
                              73  historical
test_f04_connected_lifecycle  25   (new)
                              98  total
```

No historical node was removed, skipped, renamed or weakened.

## 4. Mutations

**16 applied, 16 killed, 0 survived.** The 8 CP01 mutants re-executed against the corrected
gateway, plus 8 new mutants for the guards this checkpoint introduced:
receipt authority, F02 current revalidation, claim validation, issued-wire binding,
unknown/non-retry, startup enforcement, post-consumption recheck, topic correspondence.

Three mutants **survived the first pass** and exposed genuine gaps rather than being
declared killed:

- **M6** (claim-shape guard) — no control exercised a non-Claim object.
- **R4** (adapter digest check) — the outbox already refuses tampered bytes at
  `ISSUED_WIRE_BINDING_INCONSISTENT`, so the adapter's defence-in-depth was untested.
- **R7** (post-consumption equality) — C1-N6 already refuses via the *post* snapshot alone,
  so the *comparison* between snapshots was never isolated.

Each was closed by adding a control that isolates the specific property:
`test_C2_N1b`, `test_C2_N3b`/`test_C2_N3c`, and `test_C1_N6b`. All 16 then died.

## 5. Schema

No new persistent object, no migration, no schema constant touched. F03 ledger remains at
version 9. The gateway still owns no database.

## 6. Ventilation

Unchanged and not touched. The CP01 finding stands: day/night targets differ, night-time
cooling demand can legitimately exist, no blanket nighttime ban is inferred. The unresolved
agronomic policy question and the inaccurate historical docstring reference are preserved as
carried items. No production ventilation code, scientific threshold or existing test was
modified.

## 7. What this checkpoint does not claim

- CP02 broker implementation — not started, not authorized
- A6_INT_01 reconciliation — `OPEN_BLOCKING_APPLICABLE_REUSE`, not closed
- A5 lane Central acceptance — PENDING
- B23-specific negative cause — not established
- Test-node conservation as connection-population conservation — not claimed
- F04 overall acceptance, broker delivery, physical readiness, production security
