# TTL01 fail-closed incremental evidence

Entry 88f758a / tree 5d23d21. Source modified: f04_mqtt_adapter.py,
f04_transport.py, f04_gateway.py; consuming controls test_f04_ttl01.py,
test_f04_transport.py, test_f04_connected_lifecycle.py. See pre-edit allowlist 51.
Supplementary Python 3.11.2, Mosquitto 2.0.23 and trusted plugin survived; no install,
rebuild, preview, physical actuation, F01/F02 or database schema change.

* TTL-T01: real mutual-TLS broker subscriber observed MQTT5 expiry 499–500 seconds
  after a 600-second frame aged 100 seconds; non-retained and absolute expiry retained.
* TTL-T02: injected property constructor failure, publish-call spy zero, broker device
  subscriber received nothing. The dedicated pre-publish exception reaches outbox as
  definite failure; a generic TransportRefused remains indeterminate.
* TTL-T03: missing command expiry, expired absolute expiry and >2^32-1 expiry refused.
  Remaining time is recomputed at dispatch, never raised above frame lifetime. Rounding
  down avoids extending authorization; under one second is refused, not rounded up.
* TTL-T04: MQTT 3.1.1 rejects required expiry before publish.
* TTL-T05: in-memory fallback mutation was killed by T02; see expected failed receipt.
  Legitimate non-command no-expiry behavior has a positive broker test.

`junit-ttl01-batch-a-final-focused.xml`: 79 passed, 0 failed/skipped. The earlier
`junit-ttl01-batch-a-focused.xml` records two genuine failures: a subscription race
(fixed by waiting for SUBACK) and C2_P's historical bare-content equality (corrected
to compare canonical wrapper constructed from durable session/content/digest, and
validated with normal F01). The original C2_P node remains. The existing sub-second
node is retained but its old ceil assertion was corrected to refuse unsafe lifetime
extension. The intervening rerun has 78 passed; do not add overlapping populations.
`junit-ttl01-uncertainty.xml` documents the dedicated exception distinction.

TTL-specific controls are bounded development evidence, not final regression or full
SC01 closure. Code candidate was the pre-commit worktree; this checkpoint freezes it.
