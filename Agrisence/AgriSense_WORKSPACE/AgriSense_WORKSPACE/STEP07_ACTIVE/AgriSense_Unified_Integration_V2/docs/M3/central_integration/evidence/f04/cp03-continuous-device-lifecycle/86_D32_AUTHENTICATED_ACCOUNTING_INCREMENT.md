# D32: authenticated historical measurement accounting — partial increment

This is a **simulation-only, bounded increment**, not final CP03 qualification or
physical delivery. Entry commit was `a8d424c7df8c4bb0cdabffafff4d89ef7877d310`
(tree `9390184b356cf262eef3812965d10aed3f30b6f4`). P1–P4, F01 and F02 are
unchanged. No production deployment, hardware actuation or canonical runtime
qualification is claimed.

## Actual connected path

At the F02-leased gateway admission boundary, the existing verified broker
mapping must explicitly enroll a server-owned `SyntheticMeasurementSource`.
The source checks the exact receiver journal, independently provisioned flow,
operation/RUN/STOP lineage, lifecycle and bytes; a device credential or a
self-rehashed payload alone is not sensor authority. An immutable owner-store
supplement binds the historical F03 receipt, raw frame, credentials, source,
measurement, original RUN and authenticated observed STOP. The owner consumer
revalidates the F03 receipt and issuance, STOP admission/consumption and D30
provenance, before using the **existing** pump confirmation transition. Legacy,
direct F03 and interrupted rows do not gain authority by replay. F03 and owner
writes are separate transactions: missing provenance fails closed, not a claim
of cross-database atomicity.

`junit-d32-accounting-identities.xml` captures one actual broker execution:

- operation `sim-f03-4e4813a9f6804f606e7c40c72e2afede`;
  RUN `cmd-fc781a6a073f4399a175363c06b28df4`; STOP
  `cmd-6c7f2aa1139f47a48787c8639f7cae26`.
- Committed receiver times `2026-12-14T14:21:02.123456Z` to
  `2026-12-14T14:21:09.123456Z`; trusted controlled-clock interval 7 seconds.
  Separately configured 1200 mL/min synthetic flow yields 140 mL. The separately
  accepted 120 mL/min, 14 mL model control is **not** this accounting execution.
- Measurement receipt
  `result:c8b3694b9bcfae4612a84174751630080007f8a2ee41574c6bfc0c841f4b7f79`;
  confirmation event `f04-authenticated-measurement:` followed by that receipt ID.
  Accounted delta 140 mL, one confirmation event, STOP authorization resolved.
- Original RUN stays `SUPERSEDED`; its measurement remains F03 historical
  `applied=0`. MQTT duplicate and repeated reconciliation did not debit again.
  Conflicting payload did not change the established debit. Incomplete provenance,
  wrong credential/source/version, late failure, short duration and excess-volume
  cases did not confirm. Five-second minimum and owner checks remain unchanged.

This is not a physical measurement, not a claim that STOP is physically effective,
and not full exactly-once qualification under every failure or deployment.

## Test evidence on this increment

- `junit-d32-increment-final-subject.xml`: 208 passed, no skips.
- `junit-d32-transport-final-subject.xml`: 10 passed, no skips, same executable;
  do not combine counts without deduplicating test identities. The actual MQTT
  acceptance/interruption tests here are RUN controls, not a complete R06 STOP
  lost-PUBACK qualification.
- `junit-d32-accounting-identities.xml`: 6 passed; includes exact historical
  OE03 and OE10 nodes and logs the synthetic identifiers above. Their D31 failed
  receipts remain preserved. Replacement fixtures use actual broker/receiver,
  not reservation-derived delivery or manually advanced owner state.
- `junit-d32-mutation-source-verification.xml` and
  `junit-d32-mutation-consumer-credential.xml`: each expected failing assertion
  killed its respective predicate mutation. These are mutation outcomes, not
  passing tests. `junit-d32-measurement-forgery-reproduction.xml` records the
  earlier reproduced forgery before the source-binding fix.
- `junit-d32-oe-other-diagnostic.xml`: OE04, OE07, OE09, OE11 **fail** using
  historical direct-F03/reservation fixtures and the result path. They remain
  unresolved; production authority was not relaxed. Prior diagnostic XMLs reflect
  earlier subjects, not this candidate.
- A combined OE/network/restart diagnostic timed out at 240 seconds after
  printing failures; a separate domain suite timed out at 180 seconds. Neither
  produced a complete JUnit or qualifies as a pass. Focused reproduction above
  identifies four failures; no inference is made about unexecuted nodes.

Recovery after qualified measurement provenance before confirmation and after
confirmation before authorization resolution was tested with owner and gateway
reconstruction, no outbox changes and no repeat debit. A durable scheduling hint
now survives worker reconstruction, advances after processing, and was tested with
repeated reopen, wraparound, interruption, and an actual owned F03 reopen. It is
not authority, is not included in F03's own fingerprint, and cannot turn a receipt
into evidence. The query can still scan/sort historical populations and per-command
receipt processing is not bounded by `limit`; consequently **bounded-work and
restart fairness under the full applicable restart/concurrency model remain open**.
No expiry-only uncertainty release was implemented.

## Outstanding verdicts and blockers

OE03/OE10 are bounded passes, not overall OE closure. Wrong operation/newer run,
source integrity/migration/fault isolation, lost PUBACK/QoS, R06–R08 especially
actual uncertain STOP, and substantive crash/recovery coverage still require full
qualification. The complete R01–R08, S01–S07, ISS-01–12, DEV-F01–F14,
OWNER-T01–T10, STOP-01–08 and INFLIGHT-01–12 matrices are **not passed**. Likewise
v1/v2/v3 receipt compatibility, A5/A6, SC01–SC05/TTL01, all 382 historical
identities and the deterministic frozen-candidate shards are **not fully
qualified**. Prior wide-run failures remain to be individually resolved. Canonical
runtime remains open; no mandatory skipped test is counted as passed.

P2 shared contract delta: none. P4 wire contract delta: none; STOP parameters
remain `{}`. No new P4 behavioral requirement is asserted by this simulation
increment. Central alone handles promotion; an incremental commit/patch is not the
same artifact as Central's previously reviewed cumulative export.
