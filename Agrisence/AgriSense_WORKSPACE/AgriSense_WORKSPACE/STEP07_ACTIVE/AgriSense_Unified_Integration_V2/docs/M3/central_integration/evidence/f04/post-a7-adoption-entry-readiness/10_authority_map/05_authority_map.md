# 05 — authority and responsibility map (measured against the candidate source)

Candidate source `c3beeee0` (tree `42d09764`), identical to the evidence-only HEAD `a3d19838` on
`iot/` and `tests/`. Nothing below is proposed F04 code; it records where each authority already
lives so F04 cannot accidentally create a second one.

## 5.1 F02 — who owns durable identity

| Concern | Owner today | Mechanism (verified in source) |
|---|---|---|
| Device identity | `iot/f02_ingest.py` (`8d42790c`) | registry row keyed by `device_id`; no wire claim accepted as identity |
| Credential | `iot/f02_ingest.py` | `iot_credential_ref` row; lifecycle `active/…`; version pinned |
| Boot | `iot/f02_b23_executor.py` (`0e5c803f`) | `iot_boot` row scoped to node/device; replay-bounded |
| Session | `iot/f02_b23_executor.py` | `iot_session` row opened at admission, proven live |
| Binding revision | `iot/f02_b23_validation.py` (`2b903ade`) | `iot_binding_revision`; monotonic; stale revision refuses |
| Tenant / deployment | `iot/f02_b23_validation.py` | tenant row + deployment row, both resolved server-side |
| Scope / capability | `iot/f02_b23_validation.py` | capability/scope rows joined in one transaction |

**The single load-bearing rule** (read from `iot/f02_ingest.py::_load_authority`): principal and
credential version are bound by joining `iot_credential_ref` → session → boot → binding → node →
tenant → deployment **in one transaction**, all rows required `active`, and the result is an
opaque `not_authorized` on any failure. No caller-supplied authority dictionary is ever accepted;
`admit_owned()` refuses a `FIXTURE`-provenance principal. F04 must resolve every transport principal
through this function, not around it.

## 5.2 F03 — the lifecycle, and where each boundary is

```
preparation ─► admission ─► submission ─► issued-wire binding ─► outbox ─► dispatch
     ─► ACK/result ─► durable correlation ─► recovery / uncertainty
```

| Stage | Owner | Durable object | Non-negotiable property |
|---|---|---|---|
| Preparation | `iot/f03_prepare.py` | preparation row | abandonment via `record_abandonment` or **300 s expiry**, never a timer sweep |
| Admission | `iot/f03_connected.py::admit_connected_receipt` | receipt row | FIXTURE provenance refused at the connected boundary |
| Submission | `iot/f03_connected.py::submit_connected` | command row | identity from authority, never from payload |
| Issued-wire binding | `iot/f03_connected.py::bind_issued_wire` | binding row | binds the **issued** bytes, so replay cannot re-bind |
| Outbox | `iot/f03_outbox.py` (`4b8340b9`) | outbox row + reason | `TRANSPORT_REFUSED` is a *transport* verdict; a domain refusal must not masquerade as one (see 06) |
| Dispatch | `iot/f03_outbox.py` | dispatch attempt | monotonically versioned |
| ACK / result | `iot/f03_inbox.py` | inbox row | unbound command correlates on local digest in the **isolated fixture path only**; unreachable from the connected boundary |
| Durable correlation | `iot/f03_domain.py` (`1a7dddb`) | `f03_domain_link` | intent recorded **before** the domain call, resolution after; survives restart |
| Recovery / uncertainty | `iot/f03_reconciliation.py` | reconciliation row | `DOMAIN_OUTCOME_UNKNOWN` is **not retryable** |

**Stop semantics that must be preserved exactly** (from `iot/f03_domain.py`): the stop target is
the **persisted `f03_domain_link` id / resource key / creation event**, not the caller's target
string — a caller may name the *run* command id and the link resolves the original operation.
Replay reconciliation runs **before** the version veto (mutant M5 proves the ordering is
load-bearing). Abandonment is gated on `abandoned_at is None and not expired` (mutant M6).

**Live-handle discipline** (from `iot/f03_schema.py:467 require_live_owned_handle`): writes require
an owned, live, non-forked handle — an `flock` lease probe plus an `id(conn)` registry check
(mutants M1/M2). F04 must open the database through the same coordinator; a plain `sqlite3.connect`
will be refused, correctly.

## 5.3 What is contractually frozen versus merely implemented

| Object | Frozen at | Evidence |
|---|---|---|
| F01 v3 schema | `5d3e43e9…4648` | `04_f01_pin_check.json` — matches HEAD |
| F01 vectors v2 | `2574c4c2…5848` | matches HEAD |
| F01 validator | `2798037d…8452` | matches HEAD; blob `33b3d633` since `35ad78c8` |
| F02-C read | `fee52a1a` / blob `bd49046c` | A06 control asserts this at run time |
| F03 schema version | **9** (from 8 at the historical candidate closeout) | `iot/f03_contracts.py:53` |
| Control population | **225** nodes | historical 225, this run 225 |

## 5.4 The two reuse gates, reconciled

**`A5_R1_Q02`** — *CORRECTED_AND_VERIFIED*. The original R1 comparison was tautological
(`candidate_source_adoption.py:348` compared a hash with itself); the corrective run replaced it
with a real comparison over 74 sources → 5 ADOPTED + 1 ADDED (`tests/_deterministic_clock.py`),
74 → 3796 generated cases, positives Q02-P1…P3 **PASS**, negatives N1…N5 **correctly rejected**,
binding blob `28e25d1d` / adoption `02707fd6`. Central acceptance of that lane is `PENDING`, but
the *reuse predicate* it exists to answer — "is the adopted source the one that ran?" — is
**answered: yes**, and is re-verified today at the byte level (`git diff c3beeee0 HEAD -- iot tests`
is empty, and the F01/F02-C pins above match). **Not an F04 entry blocker.**

**`A6_INT_01`** — *closure evidence accepted, residual carried forward*. `ACTUAL_WORKER_ENTRY_REFUSAL=OWNERSHIP_GATE`
stands, and `B23_SPECIFIC_NEGATIVE_CAUSE` is explicitly **not established** by that probe. A6 also
established the runtime-qualification control that this packet executes for real (`A06` now
**PASS**, not skipped). The residual is a *negative-cause* question about the worker entry, which
does not gate F04's gateway work. **Not an F04 entry blocker; carried as a residual.**

Both gates are therefore **reconciled as reuse-qualified, with their residuals explicitly carried
forward rather than closed**.

## 5.5 Non-origination rules F04 inherits

1. F04 may not originate a durable identity, credential, session, boot or binding revision — it
   resolves them from F02.
2. F04 may not create an F03 command except through preparation → admission → submission; it may
   not write `f03_*` tables directly (the live-handle + ownership discipline would refuse it anyway).
3. F04 may not treat a transport ACK as a domain result, and may not convert
   `DOMAIN_OUTCOME_UNKNOWN` into a retry.
4. F04 may not present a caller-supplied authority, scope, tenant or deployment.
