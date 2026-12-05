# F04_ENTRY_CONSUMER_GATE — correspondence

Finite pre-F04 entry gate closing the three narrow consumer predicates Central named. F03's
measured component baseline is frozen and was not re-architected. F04 transport was not
implemented.

## P1 — an actual owned consumer, not after-the-fact detection

Central's reading of the previous control was correct: it inserted a row through a raw
writable connection and checked that a LATER admission noticed a changed fingerprint. That is
after-the-fact integrity evidence. It does not show a raw connection being refused as a
connected capability *before* effect, and it is not what P1 asked for.

`require_live_owned_handle()` now proves liveness rather than inspecting attributes. A caller
can construct an object exposing `assignment`, `_lock`, `_closed` and `conn` that mimics a
handle exactly — `test_P1_impostor_handle_without_the_lease_is_refused` builds one. What a
caller cannot fake is the kernel refusing the flock, so the guard re-opens the assignment's
lock file and tries to take it. If the lease is still held the probe is refused, which is the
evidence that the original holder is alive. Separate descriptors in one process do not share
flock ownership, so this discriminates inside a single process as well as across processes —
measured before building the guard, not assumed.

Guarded boundaries: `submit_connected`, `bind_issued_wire`, `admit_connected_receipt`,
`prepare_pump_request`, and the adapter's `send`, `stop_correlated_operation`,
`cancel_prepared_operation`.

Refusals proven before effect, with the domain operation count unchanged:

| control | what it proves |
|---|---|
| `test_P1_raw_connection_refused_before_domain_effect` | a raw connection is refused at the consumer, not merely detected later |
| `test_P1_closed_handle_refused_before_domain_effect` | a released handle is not a capability |
| `test_P1_foreign_assignment_handle_refused` | a live handle for another assignment cannot vouch for this one |
| `test_P1_impostor_handle_without_the_lease_is_refused` | the guard decides on the lease, not on object shape |

The isolated fixture lane keeps its bare `provision()` connection and stays exempt. Four A03
controls that bind a real issued wire message are connected operations and moved to a
connected-lane fixture; a fixture flag cannot reach a connected ledger.

## P2 — authoritative preparation and run-correlated stop

`mark_prepared_command_linked` records the consuming command (added previously). What remained
was that `submit_connected` bound without requiring the prepared authority, and that a
connected fallback could create an operation.

`_send_stop` previously built a `DomainLink` straight from caller-named
`stop_operation_id`/`stop_operation_version`. Any same-scope operation the caller named would
have been stopped. The target must now equal the **persisted domain link of the original run
command** — same operation id, same resource key, same creation event, resolved — so a
caller-supplied target that the authorised run never created is refused.

Replay ordering was also wrong: the version veto sat *before* the event reconciliation. Once a
stop is applied the version moves, so replaying the same stop with its original recorded
version was rejected as stale — reporting an error for a transition that genuinely happened.
Reconciliation now runs first and resolves the committed event, while a stale **new**
transition is still refused by the veto that follows.

Verified: operation count unchanged, one stop event, `delivered_ml == 0`, no second
transition on replay, and the operation version unmoved by the replay.

## P3 — explicit abandonment or expiry, then conservation

Central correctly noted that the previous eligibility test used `NOW` for both preparation and
reconciliation and had no expiry predicate — it accepted the cancellation but proved nothing
about expiry.

Eligibility now requires positive authorisation: either a recorded `record_abandonment` or an
assigned expiry that has actually passed. Absence of a command is **no longer** abandonment.
The expiry used is the accepted service's existing 300 s `command_created` timeout, not an
invented threshold; no new production threshold was introduced.

- `test_P3_fresh_preparation_without_abandonment_cannot_be_cancelled` — a fresh,
  unexpired preparation is refused and its status is unchanged.
- `test_P3_explicit_abandonment_authorises_cancellation` — a recorded decision authorises it.
- `test_P3_cancel_replay_and_reopen_preserve_uncertainty` — repeat and reopen conserve.

R1 measured (`r1_r5_durable_post_state.txt`): `reserved_dose_ml` 150→150 (retained history),
`reservation_ml` 150→0 (the live hold *is* released), `delivered_ml` 0→0,
`uncertain_ml` 0→150. Identical after repeat cancel and after reopen. Uncertain volume is not
returned to budget and not counted as delivery.

## Not claimed

Qualified runtime (absent; A06 skipped, reported as a skip). Full connected lifecycle
(PENDING). F04 authorization (Central retains it). Protection against privileged or
non-cooperating writers. Cross-store atomicity — the local linkage is atomic, the two stores
are not.
