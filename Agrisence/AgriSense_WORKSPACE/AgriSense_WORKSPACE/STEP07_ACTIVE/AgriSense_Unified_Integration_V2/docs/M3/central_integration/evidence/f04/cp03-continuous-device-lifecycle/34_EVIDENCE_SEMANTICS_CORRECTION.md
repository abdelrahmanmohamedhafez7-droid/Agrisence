# CP03 — final evidence semantics correction (S01–S04)

`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

**Entry** `d732b27e42819315a2185c88aaca8580555cede6` / tree `ab936a0f7e22508a51cc64367651c2754bd7532e`

Central was right on all four findings. This records what changed, what genuinely
cannot change without a protected-interface amendment, and the one control that was
passing for the wrong reason.

---

## S01 — pump evidence must describe execution

### What was there
```python
delivered_ml         = record['reservation_ml']              # authorization as water
flow_ml_per_min      = reservation_ml / (elapsed/60)          # quotient of a reservation
execution_duration_s = t_end - sent_at                        # send-to-result as run time
```

### Why each was wrong
A **reservation is an authorization**, not water that moved. And `t_end - sent_at`
spans network delay, command waiting, device scheduling and result-reporting delay. It
is an elapsed wall interval, not a measured pump-running interval. Synthetic provenance
described the *fixture*; it never licensed the *substitution*.

### What replaced it
The confirmation block now performs no substitution and returns
`axis='execution_evidence_unavailable'`, `domain_outcome='unconfirmed'`, with
`delivered_ml=None`, `execution_duration_s=None`, and the reservation preserved as a
reservation. The operation stops at `awaiting_confirmation` — the furthest state its
actual evidence supports — and stays resumable.

### The precise downstream dependency (D1)
The frozen F01 result contract **can** carry execution evidence:
`PumpResultEvidence.delivered_ml`, `flow_ml_per_min`, `execution_duration_s` all exist
and are validated (`_finite_measure(..., positive=True)`).

The accepted F03 durable owner **drops them**. `ResultEvidenceIdentity` and
`_result_payload` retain only source / quality / reported_state / provenance / synthetic.
So at reconciliation time the coordinator genuinely holds no execution evidence, and no
arithmetic on the reservation recovers it.

**Minimal proposed amendment (NOT implemented — §6 forbids it):** add
`delivered_ml`, `flow_ml_per_min`, `execution_duration_s` to
`iot/f03_contracts.ResultEvidenceIdentity`, carry them into `iot/f03_inbox._result_payload`,
and populate them in `iot/f03_connected` from `body.evidence`. Additive and optional;
no existing field changes. Until then, CP03 reports unconfirmed rather than fabricating.

## S02 — desired window state is not reported state

### What was there
```python
reported = command.parameters['desired_state']      # the INSTRUCTION
quality  = binding.get('reported_quality') or 'ok'  # a default that manufactured 'ok'
```

### Why it was the worst of the four
Desired state is an **authorization**. Reported state is **evidence**. Pairing an
instruction with a manufactured `ok` produced a **confirmed synthetic position for the
one case that matters most**: a device that reported the opposite of its instruction.
Desired OPEN + reported CLOSED became "confirmed OPEN, quality ok", and the
contradiction was recorded nowhere.

### What replaced it
Reported position, quality, timestamp and provenance all come from the admitted result.
Five refusals replace the substitution: `reported_state_unsupported`,
`no_reported_position`, `reported_position_unknown`,
`reported_state_contradicts_desired`, `reported_quality_insufficient`. Each preserves
the actual state as unconfirmed. Window A and Window B remain independently bound and
independently judged.

**D1 also touches this lane:** the accepted F03 owner reads `body.reported_state`, while
the frozen F01 contract carries it at `body.evidence.reported_state` (verified by
direct inspection: `reported_state` is **ABSENT** on `CommandResultV3`, present as
`evidence.reported_state`). The durable payload therefore stores `reported_state: null`,
and the connected window lane honestly stops at `result_pending`. The pure projection is
exercised separately (see below).

## S03 — durable receipt authority

### What was there
`reconcile_on_receipt(command, kind, outcome, observed_at)` trusted `outcome` and
`observed_at`. Several controls called it directly with a constructed `outcome='completed'`
and confirmed an operation the device said nothing about. **A caller supplied the fact.**

### What replaced it
The signature still accepts `outcome`/`observed_at`, but only as **claims to be checked**.
Authoritative values now resolve from the APPLIED row in the accepted F03 owner
(`_admitted_receipt`, read-only, `applied=1`). Refusals:

| Refusal | Meaning |
|---|---|
| `no_admitted_durable_receipt` | no applied receipt — a summary cannot authorize a transition |
| `receipt_payload_unreadable` | the durable payload cannot be parsed |
| `receipt_command_mismatch` | the receipt names a different command |
| `summary_contradicts_durable_receipt` | the caller disagrees with the device |
| `summary_contradicts_durable_instant` | the caller disagrees about the instant |

The **live** path (`iot/f04_gateway.py`) no longer forwards a body summary at all, so
live and restart processing share one evidence semantics. No second ledger, no second
receipt authority; `applied=0` rows (`recorded_historical`) can never advance the domain.

## S04 — receipt counters

`receipts_processed` / `receipts_newly_durable` added on the receipt side, mirroring the
ingress separation. `_classify_receipt` now takes the inbox's own `duplicate` verdict
(`applied.outcome == 'duplicate'`), so an `IDENTICAL_REPLAY` advances `receipts_processed`
and leaves `receipts_newly_durable` alone. `receipts_acknowledged` /
`receipts_recorded` are unchanged for continuity.

## The control that was passing for the wrong reason

My first S02 controls drove the **connected** path and passed — including against a
fully reverted defect. The cause: D1 makes the connected lane stop at `result_pending`
before the reported-state logic is reached, so the control never exercised the predicate
it claimed to prove.

Detected by mutation, not by reading. The connected controls now assert the D1 truth
(`result_pending`), and the S02 predicate is proven by an **explicit isolated component
test** of the pure projection, which Central permits. Against the restored original
defect, `S02_P1` and `S02_P2` fail; `S02_P3` (the positive) passes either way, as a
positive must.

## Results

| Run | Result |
|---|---|
| S01 causal controls (5) | **passed** |
| S02 projection controls (4) | **passed** |
| S03 causal controls (5) | **passed** |
| S04 causal control (1) | **passed** |
| `tests/test_f04_domain_reconciliation.py` full | **28 passed** in 595.84 s |

## Mutation results

| # | Mutation | Controls killed |
|---|---|---|
| M1 | `delivered_ml = reservation_ml` | `S01_1` |
| M2 | original desired-state substitution restored exactly | `S02_P1`, `S02_P2` |
| M3 | durable-receipt requirement removed (`if False`) | `S03_7` |
| M4 | receipt duplicate signal removed | `S04_9` |

Every mutation was applied to the real source, the controls run, and the file restored
byte-identically (`diff -q` clean) before the next.
