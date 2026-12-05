# D05 — Replay, expiry and recovery

**Status:** `DESIGN_ONLY`

---

## 1. Expiry is binding, not advisory

`Command.expires_at` already exists in the accepted F01 contract. F03 gives it teeth:

**Rule: an expired command cannot become executable on reconnect.**

This is the specific failure the rule excludes, and it is the *natural* consequence of a
correct-looking design: a device disconnects with a command queued, reconnects an hour
later, the broker redelivers, and the command executes. The window was authorized for a
world that no longer exists — the tank may be empty, the window may be blocked, the
credential may have rotated.

Therefore:

1. Expiry is evaluated **at dispatch**, against the *server's* clock, immediately before
   handing the command to the transport. Not at authorization. Not at enqueue. Not by the
   device.
2. Expiry is evaluated **again at the device**, by comparing `expires_at` to its own clock —
   defence in depth, because a device that has been offline may hold a queue the server
   believes it drained.
3. An expired command transitions to `EXPIRED` in the ledger and **never** to `AUTHORIZED`
   a second time. There is no "extend" — a renewed intent is a new `command_id`.
4. **No executable retained messages.** V4 §6.5 requires this of the transport; F03 requires
   it of the ledger. A command is either currently dispatched or it is not queued at all.
   The outbox is a server-side intent log, never a device-side queue that survives expiry.

The asymmetry that makes rule 4 achievable: the outbox records *that we intend to send*,
not *a message waiting to be received*. A command whose expiry passed while the device was
away is `ABANDONED` with a recorded reason.

---

## 2. Replay is bounded by identity, not by time

Three distinct things are called "replay" and they must not be conflated:

| Kind | Meaning | F03 position |
|---|---|---|
| **Transport redelivery** | QoS1 delivered the same bytes twice | expected; absorbed by `f03_operation_inbox` PK |
| **Malicious replay** | an old valid command re-injected later | refused by expiry; `command_sha256` binds the payload |
| **Operational retry** | we chose to re-dispatch | allowed, new `attempt_no`, same `command_id` |

Only the third is an F03 decision. The first is the transport's behaviour and is absorbed;
the second is rejected; the third is recorded.

---

## 3. The three guarantees, kept separate

V4 §6.4 and Central both require that these not be merged into an "exactly once" claim.
They are three different promises about three different layers:

**(a) At-least-once delivery** — the transport. We retry until we observe a receipt or
exhaust our attempts. Duplicates are therefore possible by construction.

**(b) Idempotent processing** — F03's ledger. A duplicate receipt hits
`f03_operation_inbox`'s primary key and is discarded without re-applying. Applying the same
receipt twice has the same effect as applying it once.

**(c) Physical outcome** — **not a delivery property at all.** Whether the window actually
moved is established by qualified independent evidence (D03 §4), and may be `UNKNOWN`
indefinitely.

**No exactly-once claim is made anywhere**, and none should be inferred:

- The transport cannot promise it without a transactional broker, which is not available
  or authorized.
- The ledger can promise at-most-once *effect* of processing, which is what idempotency
  buys, but it cannot promise the *effect happened*.
- The physical layer can promise nothing on its own. A servo may be stalled; a pump may be
  cavitating. Only evidence decides, and evidence may be absent.

The honest composite statement is: **at-least-once delivery, at-most-once processing
effect, eventual-and-possibly-never physical resolution.**

---

## 4. Restart at each boundary

The design must be correct if the process dies at any of these points. The table states
what is durable, what is lost, and what start-up does.

| # | Crash point | Durable state | Lost | Start-up action |
|---|---|---|---|---|
| 1 | after domain operation created, before ledger row | domain operation | ledger record | **detect orphan**; do not invent authorization |
| 2 | after ledger row, before outbox row | ledger `AUTHORIZED` | dispatch intent | create the intent (safe: recording is idempotent) |
| 3 | after outbox `PENDING`→`CLAIMED`, before send | `CLAIMED` | confirmation | if `claimed_at` is stale, re-claim; if expired, `ABANDONED` |
| 4 | after send, before `SENT` | `CLAIMED` | whether it left | treat as **possibly sent**; retry is safe *only* because the device dedups `command_id` |
| 5 | after `SENT`, before any ACK | `SENT` | receipt | await; expiry still applies; `UNKNOWN` if none arrives |
| 6 | after ACK received, before inbox commit | `SENT` | the ACK | transport redelivers, or `UNKNOWN` |
| 7 | after inbox commit, before ledger update | inbox `applied=0` | ledger advance | re-apply from the inbox row (idempotent) |
| 8 | after ledger advance, before outbox cleanup | `ACKNOWLEDGED` | cleanup | cleanup is not correctness-critical; sweep on start |

Two properties this table is designed to demonstrate:

- **No state requires inferring something that was never written.** Every recovery decision
  reads a durable row. There is no "probably sent" reconstructed from a log line.
- **Every recovery is idempotent.** Repeating any start-up action is safe, which is what
  makes a crash-*during*-recovery survivable without a separate recovery-of-recovery.

Point 4 deserves emphasis: it is exactly where a naive design sends twice and a physical
effect occurs twice. F03's answer is not "the transport is reliable" — it is that the
device must deduplicate on `command_id`, and the ledger must record the attempt so a
double-send is *visible* rather than silent.

---

## 5. Conflicting command

A command for the same operation arriving while another is in flight is a conflict, not a
queue:

- The newer `operation_version` supersedes. The older command is `EXPIRED` with reason
  `SUPERSEDED` — **not** cancelled, because cancellation is a decision and supersession is
  an ordering fact.
- A command with the same `operation_version` but a different `command_sha256` is a
  contradiction. It is refused and recorded; it is not reconciled by picking one.

## 6. Broker outage

The outbox is server-side, so an outage is a period during which nothing is dispatched,
not a period during which messages accumulate unexpired. On reconnect, expired intents are
abandoned **before** any attempt to dispatch, so a recovery burst cannot deliver stale
commands. Ordering matters here: abandon-then-dispatch, never the reverse.
