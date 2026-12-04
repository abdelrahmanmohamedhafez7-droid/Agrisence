# D03 — trusted time and deterministic ordering

## 1. The five time concepts, mapped to existing fields

No new timestamp column is proposed where an accepted one already answers the
question. Mapping, not duplication:

| Concept | Existing accepted carrier | Status |
|---|---|---|
| `DEVICE_REPORTED_TIMESTAMP` | `iot_observation.observed_at_utc` (normalized) + `observed_at_wire` (original text, preserved) | EXISTS_AND_ACCEPTED |
| `SERVER_DURABLE_RECEIPT_TIMESTAMP` | `iot_event.received_at_utc` / `iot_observation.received_at_utc` / `iot_heartbeat.received_at_utc` | EXISTS_AND_ACCEPTED |
| `WORKER_EVALUATION_TIMESTAMP` | `_CLOCK()` — same seam, injected at evaluation | EXISTS_AND_ACCEPTED (seam), new call site |
| `LAST_ELIGIBLE_OBSERVATION_TIMESTAMP` | derived: `max(received_at_utc)` over eligible observations | REQUIRES_NEW_IMPLEMENTATION (in projection) |
| `LAST_ELIGIBLE_RECEIPT_TIMESTAMP` | derived: `max(received_at_utc)` over accepted receipts for the node | REQUIRES_NEW_IMPLEMENTATION (in projection) |

The two `LAST_*` values are **projection outputs**, not new evidence columns. They are
materialised for read performance and for restart continuity, and they are always
re-derivable from the immutable tables — which is what makes recovery verifiable
rather than trusted.

## 2. Authority rules

1. **Liveness is measured only from `received_at_utc`.** The device clock never
   establishes liveness. A device with a broken clock is still `ONLINE` if its
   receipts are recent, because receipt time is server-owned.
2. **`observed_at_utc` orders measurements within a channel; it never establishes
   liveness.** It is device-reported and therefore untrusted for that purpose.
3. `_iso()` already refuses naive or non-UTC instants from the clock seam and raises
   `ProvisioningError` — a programming error is not silently repaired. Reused as-is.
4. No external clock guarantee is assumed. There is no NTP or monotonic-clock
   dependency in the design. `now()` is `datetime.now(timezone.utc)` behind the seam.

## 3. Deterministic ordering (the tie-break problem)

Sorting by a single timestamp is not deterministic when timestamps are equal, and
`received_at_utc` **can** be equal: the test clock returns a fixed instant, and two
frames accepted in one cycle can share it.

Proposed total order for "latest eligible observation" within `(node, channel)`:

```
1. received_at_utc            DESC   -- trusted receipt instant
2. observed_at_utc            DESC   -- device instant, then
3. boot_id                    DESC   -- boots are lexically unique per enrollment
4. sequence                   DESC   -- monotonic per boot per stream (B4 cursor enforces)
5. channel_id                 ASC    -- final total tiebreak, always distinct
```

`(node, boot_id, stream, sequence)` is the accepted replay identity and is unique
(`iot_stream_cursor` PK + `iot_event` unique). Adding `channel_id` makes the order
total: no two distinct observation rows can share all five keys, because
`iot_observation` PK is `(EV, channel_id)`.

Consequence: **ordering is deterministic and derived from accepted identities only.**
No new sequence column and no wall-clock dependence.

### Equal-timestamp disposition

Equal `received_at_utc` does not mean "conflict". It means the tie-break below it
decides, and the tie-break is total. Therefore:
- Equal receipt instants between different `(boot_id, sequence)` → ordered by the
  remaining keys; deterministic, no error.
- Equal `(boot_id, sequence)` cannot occur — it is the replay key and B4 refuses the
  second as duplicate/conflict.

## 4. Case disposition table

| Case | Disposition | Mechanism |
|---|---|---|
| Equal timestamps | Ordered by keys 2–5 | Total order above |
| Delayed observation (old `observed_at`, fresh receipt) | Eligible on receipt; may be `STALE` on evaluation | Freshness uses receipt age, not device age |
| Out-of-order delivery | Accepted only if the cursor permits; recorded `out_of_order` otherwise | B4 `iot_ingest_attempt.disposition`; projection ignores non-accepted |
| Duplicate delivery | **Never refreshes** | No new event row → no new `received_at_utc`. Structurally impossible to refresh. |
| Future source timestamp | Stored, never treated as current | Device instant is display-only; liveness unaffected. If it exceeds grace, flagged `CLOCK_INCONSISTENT` |
| Regressing device clock | Same as above: display-only | No liveness or ordering authority |
| Regressing trusted clock | Detected, fail closed | See §5 |
| Restart after elapsed downtime | Recompute from durable evidence | No in-memory state survives; projection is a pure function |
| Safe boundary comparison | `age > T` is strictly greater | Exactly-`T` is still fresh; documented and tested |
| Stale authority after receipt | Channel → `UNAVAILABLE`, node → `UNKNOWN` | Authority re-read per cycle, never cached |
| Competing worker evaluations | Later commit wins only if it is a valid projection | See D04 §4 lease/version rule |

## 5. Trusted-clock regression (the one genuinely new hazard)

The projection is `project(evidence, now, policy)`. If `now` moves backwards, a
previously `OFFLINE` subject could recompute to `ONLINE` without new evidence. That
is a status improvement without evidence and must not be silently accepted.

Rule: the projection stores `last_evaluation_at_utc` per subject. If
`now() < last_evaluation_at_utc - clock_regression_grace`, the cycle refuses to
improve any state: it writes `UNKNOWN` with `reason='TRUSTED_CLOCK_REGRESSION'` and
records the anomaly. A **degradation** (moving toward `OFFLINE`) remains permitted,
because refusing to degrade on a backwards clock would be the unsafe direction.

`clock_regression_grace` is a policy value (D08-D5). `FUTURE_GRACE_SECONDS = 60.0`
in `services/weather_provider.py:37` is the closest accepted precedent for a
skew-grace magnitude, but it governs a different domain and is cited as precedent
only, not adopted.

## 6. What is deliberately not done

- No monotonic counter persisted across restarts (would be a second clock).
- No wall-clock comparison against device time for liveness.
- No clamping of future device timestamps (clamping would fabricate evidence;
  the accepted weather code also refuses to clamp — `_FORECAST_PAST_GRACE_SECONDS`
  comment: *"clock-skew grace only; no clamping"*).
- No assumption that two evaluations of the same subject are serialised.

## 7. Policy decisions raised by D03

| ID | Question |
|---|---|
| D5 | `clock_regression_grace` magnitude and whether the anomaly is durable-only or also surfaced in the read contract |
| D6 | Whether `last_evaluation_at_utc` is per-subject (precise, larger) or per-cycle (compact, coarser) |
