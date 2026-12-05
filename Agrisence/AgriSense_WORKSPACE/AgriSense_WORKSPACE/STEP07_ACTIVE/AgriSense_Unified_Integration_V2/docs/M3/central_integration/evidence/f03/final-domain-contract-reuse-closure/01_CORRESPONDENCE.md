# F03 final domain contract and reuse closure — correspondence

Entry `fc2ed7d91799c5da77c92ded48be2b08fc67c45e`, tree `ba6854bd94a4ce2709b913aa876700723eafda0e`,
parent `08a6824dabbe4a5124dc006dcd78afc222b2d8d2`.

This checkpoint implemented the concrete B1–B3 interfaces Central decided on, plus the two
consuming-boundary defects Central found in E01 and E02. It did not create another F03 design
package and did not restart accepted work.

## Arithmetic correction (additive, historical JUnit untouched)

Central is right and the prior packet was wrong. Actual entry composition is
**40 + 17 + 68 + 58 = 183 collected** (182 passed, 1 skipped), not 40 + 17 + 67 + 58 = 182.
The 68 is `test_f03_cp03_entry.py` (67 passed + 1 skipped), and the nine new nodes were in the
connected file. Verified at entry: `--collect-only` reports 40 / 17 / 68 / 58. The historical
JUnit was not rewritten and no population was re-run to correct the arithmetic.

## F01 — the lock existed; admission never took it

Central's three findings were each reproduced before any change:

| Finding | Measurement |
| --- | --- |
| `admit()` never acquires `ownership_lock` | read the source; the lock was only ever entered by the control itself |
| the concurrency control proves nothing about admission | it nested `ownership_lock()` inside `ownership_lock()` |
| fingerprint hashes counts, not row content | same-count rewrites of **issued wire bytes**, **authority session** and **outbox state** were all measured **undetected** |

**What changed.**

- `_ledger_fingerprint` is now a **total typed digest**: every `f03_*` table, every row,
  every column, length-prefixed and storage-class-tagged (`N`/`B`/`I`/`F`/`X`/`S`), rows
  ordered by their own full content so reinsertion order cannot masquerade as tampering, with
  DDL digested last. `str()`-of-JSON was the earlier defect: it collapsed `1` and `'1'`.
- `admit_owned()` is the **supported connected entry point**. It acquires the exclusive
  cooperating lock (the accepted F02 preflight primitive, unmodified) via `ExitStack`, keeps
  it through inspection, write-configuration and the caller's whole use, and releases only in
  `AdmittedLedger.close()` after a verified transaction boundary.
- `AdmittedLedger` publishes the fingerprint on clean close. An **open transaction at close is
  UNCERTAIN**: it is rolled back, the record is written as `interrupted` with a NULL
  fingerprint, and the assignment requires reviewed recovery. Repinning there would convert
  uncertainty into a trusted baseline.
- `_ownership_record` no longer collapses *missing* and *malformed* into `{}`. A corrupt
  record raises `OwnershipRecordError`; a missing one is accepted **only** as trusted initial
  provisioning.
- `admit()` (fixture/isolated path) no longer writes an `active` ownership record. That write
  from a path holding no lock is how a record could claim ownership nothing protected.

**Not claimed:** protection against a privileged writer or a same-UID process that ignores
the lock. The same-count control *injects* tampering with a writable handle precisely to show
that admission **detects** it afterwards, not that it prevents it.

Legitimate writes are not mistaken for tampering: a clean release re-fingerprints the holder's
own work, and the control that performs a real write then reopens passes.

## F02 — bind was not bind-once

`bind_issued_wire` checked `row[0] != wire_sha` and then executed an **unconditional** UPDATE
of `wire_session_id`, `wire_credential_id`, `wire_device_id`, `wire_issuer_node` and
`wire_authority_revision`. Because the session lives in the **wrapper** rather than the
canonical content, a same-content frame under a replacement session keeps `wire_sha` and
silently rewrote the issuance identity.

Now: inside the transaction the existing snapshot is read and compared. Same digest and same
issuance identity is an **exact replay** and a no-op; a different digest, different canonical
bytes, or a different issuance identity is **refused without modification**. A legitimately
new authorization is a NEW command request, never a rewrite of an issued one.

Verified: after the refused rebind the snapshot tuple is byte-identical to before
(`('session-1','cred-1','dev-1','n',1)`), and dispatch still refuses with zero adapter calls
and zero domain operations.

## F03-A — preparation before issuance

The blocking constraint was real and Central's decision was the right shape: `_require_parameters`
demands `authorized_runtime_s` **at submission**, so preparation must happen *before the command
exists*, keyed on the stable **request** identity rather than the command.

- New table `f03_preparation_intent` (schema v7) records the intent, committed **before** any
  domain effect.
- `prepare_pump_request` → `create_operation` → read `authorized_runtime_s` back from the
  service's own persisted record via `get()`. The value on the wire is the domain's, and no
  caller supplies it.
- Dispatch **consumes** the prepared operation (`_prepared_result`); it no longer creates a
  second one. The exact-correspondence check now also covers the prepared path.
- Restart between domain-create and linking resolves the SAME operation: `operation_id` is
  `sim-{event_id}` and `create_operation` is idempotent on identical replay, so the correlation
  survives without F03 maintaining a second identity.

No duplicate decision engine, no Rule 4 copy, no fabricated rows, no new canonicalizer.

## F03-B — connected stop, by explicit domain target

`STOP_CONNECTED_UNSUPPORTED` was correct when the command's `op-*` identity could not name a
`sim-f03-*` operation. The durable domain link supplies it, which was the missing interface.

`stop_correlated_operation` refuses an unresolved link, a foreign resource, a stale version,
and only then calls the accepted `transition(...)` with the link's operation identity and the
operation's **current** version. It never calls `create_operation` and never selects "the
active operation on this resource".

Measured: `simulated_running` → `awaiting_confirmation`, operation count unchanged,
`delivered_ml` still 0. A replayed stop is reconciled by reading the service's own durable
events **before** transitioning, so a replay produces one transition, not two — F03 keeps no
counter of its own. The historical `STOP_CONNECTED_UNSUPPORTED` evidence remains under its
original candidate; this result is added beside it, not over it.

## F03-C — prepared residue

`cancel_prepared_operation` uses the accepted `cancel` transition, and only from
`command_created` / `command_acknowledged`. A possibly-started operation is **refused**, so
uncertainty is preserved rather than converted into a false claim of disposal. Assertions
record what the service actually does: the reservation is **not** zeroed by cancel, and
`delivered_ml` stays 0. No SQL deletion, no ledger manipulation, no water-accounting reset.
`RUNTIME_AUTHORITY_MISMATCH` remains outside `SAFE_RETRY_REASONS` (asserted).

## Reused domain APIs

`PumpSimulation.create_operation`, `.get`, `.list_operations`, `.transition` — all pre-existing
and unmodified. No protected service source was touched.

## Population

| Population | Result |
| --- | --- |
| F03 (40 + 17 + 68 + 75) | **199 passed, 1 skipped** (200 collected) |
| Entry nodes preserved | **183/183, 0 missing** |
| New nodes | 17, all in `test_f03_cp03_connected.py` |
| F02 dependency subset | **785 passed**, unchanged |
| Mutations | **7/7 killed**, no collection error counted as a kill |
| F02-C 192 / domain 161 | not re-run — no such source changed; prior results conserved |

The single skip is the runtime-identity control, skipped by name. A skip is not a pass.

## Disclosures

- **Module inventory control changed.** `test_B07_R14` pins the exact `iot/f03_*.py` set, so a
  new module cannot join silently. `f03_prepare.py` is registered there with the reason
  recorded. The control was *not* weakened — the set is still pinned exactly.
- **Schema version 6 → 7** for `f03_preparation_intent`. Additive DDL; no production migration.
- **The 2007-failure / 25-collection-error blanket-suite figure stands as disclosed and is
  still not proven entirely pre-existing.** The earlier 10-fail/76-pass stash comparison covers
  only its measured two-file subset. Not repaired here; out of scope.
