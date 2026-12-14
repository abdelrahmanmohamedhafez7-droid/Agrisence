# F04_ISSUANCE_06 — durable F03 issuance increment, partial qualification

Entry execution and Central both dc82a394f3ca7c42fd1f2b7170c94b1cf57bf830,
tree 5673c9083a41cc514e475c18ba8dc94bb53c2ff9, parent
3c859c57af4577b85be26472da75276ba3dd547f. Reused matching supplementary broker
and plugin; no rebuild or canonical P1 qualification.

Normal gateway issuance now owns one F03 IMMEDIATE transaction for authority read,
history validation, sequence selection, command/outbox submit and exact F01 content
binding. Both previously standalone transaction owners support a private explicit join
for this one orchestration; their default still refuses nested caller transactions.
No SQLite schema or historical record was migrated. The F03 lease still exclusively
owns its assignment; no network call occurs in the transaction. Owner admission and
owner stop binding remain separate owner transactions, not a distributed transaction.

The sequence is a durable high-water **derived from validated issued F03 content**,
scoped to simulation deployment, node and boot; a session alone does not reset it.
The gateway revalidates all matching-node history, content hash, F01 structure, scope,
command correspondence and issuance identity; duplicate sequence within a boot,
incomplete issuance or malformed history refuses rather than guessing. On atomic
failure the new F03 command, outbox entry, supersession and wire binding roll back.
Exact replay returns the existing command and wire identity only if complete and
current; no lost historical sequence or timestamp is invented. Legacy incomplete
history conservatively blocks new issuance for that node/deployment and replay of the
incomplete request. There is not yet a qualified administrative repair/invalidation
path. This scope relies on accepted exclusive ownership of one F03 assignment; it does
not prove global uniqueness if independently admitted assignments can address the same
device. Such cross-assignment authority requires separate qualification.

## Controls and limits

- The original blocker test node `test_gateway_restart_reuses_down_sequence_and_device_refuses_stop`
  now checks the stronger corrected behavior: persisted run sequence 1, reconstructed
  gateway stop sequence 2, and the unchanged durable receiver accepts the exact stop.
  The original failing-behavior receipt `junit-issued-sequence-restart-blocker.xml`
  remains untouched. This is a local receiver control, not normal MQTT stop delivery.
- ISS-01/02/03/04: bounded progression, gateway reconstruction, exact replay and
  conflicting request controls pass. ISS-05/06: injected failure at binding rolls
  back new F03 command/supersession; owner binding after committed F03 can be retried.
  No blanket crash-point campaign is claimed. ISS-07: legacy incomplete issue is
  blocked without replacement or rewriting. ISS-08: injected authority change inside
  transaction rolls back and current-authority replay is checked. ISS-09: valid
  existing sequence 100 leads to 101; malformed history is refused. ISS-10: same
  assignment has an exclusive live F03 lease; competing permitted consumers across
  independent assignments are **not qualified**. ISS-11: existing durable receiver
  replay/sequence checks preserved. ISS-12: reconstructed gateway's actual issued
  run/stop bytes accepted by the device local seam; no MQTT stop publication claim.
- `junit-durable-issuance-final.xml`: 405 unique identities, 403 passed, 2 skipped.
  The skips are F03 entry controls for an unreachable accepted F02-C source commit and
  unavailable qualified runtime; neither is counted as passed. Focus includes all
  six `test_f03*.py` modules, real broker controls, owner/gateway/device and historical
  digest controls; it is not complete F04/storage/pump/full-project qualification.
- High-water-removal and existing immutable-binding mutations each produce the intended
  single failure in their preserved receipts. Earlier failed initial runs remain.

## Still closed

The owner possible-send intent is not yet consumed at the actual pre-reservation
boundary, the final cross-owner/authority publication fence is not qualified, and both
stop-effect guards remain closed. Supervision, clock faults, MQTT reconnect/session/boot
recovery, owner observation/resolution, S/R full matrices, normal connected stop lifecycle,
independent measurement and exactly-one debit, OE03/OE10, compatibility, A5/A6 and full
regression remain open. The P4 wire contract has no proposed schema delta; embedded
behavior requires independent authentication, target and replay fencing, session/boot,
expiry and protective deadline qualification. No P1–P4 files were changed.
