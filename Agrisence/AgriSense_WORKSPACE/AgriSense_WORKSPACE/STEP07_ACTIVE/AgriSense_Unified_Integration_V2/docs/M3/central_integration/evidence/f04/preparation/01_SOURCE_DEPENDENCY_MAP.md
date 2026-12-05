# F04 preparation — source and dependency map

Documentation only. `F04_EXECUTABLE_IMPLEMENTATION=NOT_AUTHORIZED`; nothing here is code,
and no A7 source is imported, merged or referenced by path. This maps what F04 would consume
to what already exists, so the implementation checkpoint starts from a measured inventory
rather than a search.

## Authority and device surfaces F04 would consume

| Capability | Existing component | Status | Dependency |
|---|---|---|---|
| F01 v3 message authority | `iot/f01_contracts.py`, `iot/f03_wire.py` | FROZEN, structural validation accepted | Canonical wire digest; exact-key result bodies |
| F02 device registry and session | `iot/f02_ingest.py`, `iot/f02_b23_executor.py`, `iot/f02_b23_validation.py` | FROZEN (B4 blobs `8d42790c` / `0e5c803f` / `2b903ade`) | Registry lookup by device; bounded executor |
| F02 measurement | `iot/f02c_read.py` (`bd49046c`) | FROZEN, accepted R5 `fee52a1a` | Read projection only |
| F03 correlation | `iot/f03_ledger.py`, `f03_outbox.py`, `f03_inbox.py`, `f03_connected.py`, `f03_domain.py`, `f03_reconciliation.py`, `f03_schema.py` | ACCEPTED_BOUNDED at this closeout | Command identity, wire binding, domain link |
| A7 handoff | *not present in this repository* | DEFERRED | Blocks anything requiring A7; no import attempted |

## Isolation and integration checkpoints

1. **Database ownership.** F03 owns `f03_*` objects and is the only writer of them. The
   domain services own their own tables. F04 must not introduce a second database ownership
   framework; the C02 closeout established the assignment discipline it must reuse.
2. **Correlation.** `f03_domain_link` is the durable correlation. Any F04 path that crosses
   the domain boundary must record intent before the call and resolution after it, and must
   tolerate a restart in between — the exact shape `reconcile(resolve_links=...)` handles.
3. **Uncertainty.** `DOMAIN_OUTCOME_UNKNOWN` is not retryable. F04 inherits this and must not
   add a path that converts an unknown outcome into a retry.
4. **Authority.** Current authority is durable and resolved from the ledger, never supplied
   by the caller. F04 must not accept a caller-supplied authority dictionary.

## Residual reuse from A5 / A6

* A6's worker qualification is preserved and is not re-run to inflate counts.
  `ACTUAL_WORKER_ENTRY_REFUSAL=OWNERSHIP_GATE` stands: the worker entry is refused by the
  ownership gate, and `B23_SPECIFIC_NEGATIVE_CAUSE` is not established by that probe.
* The isolated fixture path in `f03_inbox` (unbound commands correlating on the local digest)
  is accepted and must stay. It is unreachable from the connected boundary, which refuses an
  unbound command first.

## What F04 would need that does not exist

* An A7 handoff surface. Absent; no substitute is proposed, because inventing one here would
  be implementing F04.
* A production schema migration path. F03 schema version 4 refuses an older database rather
  than migrating it, deliberately. F04 must decide whether it inherits refusal or introduces
  a migration, and that decision is not made here.
