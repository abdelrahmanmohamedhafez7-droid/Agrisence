# A01 — event-specific telemetry authority

**Requirement:** `EVENT_SPECIFIC_TELEMETRY_AUTHORITY`
**Status:** `PASS`
**Insertion point:** `iot/f02c_repository.py::eligible_node_liveness_evidence`
**Control file:** `tests/test_f02c_r4_acceptance.py` (4 tests, prefix `test_A01_`)

## The defect

R3/C established that a telemetry event is only admissible while the authority that
admitted it still holds, and it implemented that as a **subject-level** gate:

```sql
SELECT COUNT(*) FROM iot_channel_revision ch
JOIN iot_channel_grant g ON (...)
JOIN iot_plot p ON (...)
WHERE ch.mode=? AND ... AND ch.node_id=? AND ch.binding_revision=?
  AND ch.status='enabled' AND g.status='active' AND p.status='active'
```

That query is scoped to the **node**, not to the candidate event. It asks "is *some*
channel under this node currently granted?" — and the receipt rows that the function then
selects from carried no channel identity at all:

```sql
SELECT received_at_utc, event_id, boot_id, stream, sequence, ...
```

Two consequences follow, and they compound:

1. **Authorization leaked across channels.** An unrelated channel that is still granted
   satisfies the gate for *every* candidate. A node whose telemetry evidence came only
   from a channel whose grant was withdrawn kept reporting `ONLINE`, because some other
   channel on the same node happened to be authorized.
2. **Selection happened after the gate, not per event.** Because the pooled receipts had
   no channel identity, the newest receipt could belong to a withdrawn channel while an
   older, still-authorized receipt existed. The function could neither prefer the
   authorized one nor fall back to it.

## The correction

Authority is now resolved **per candidate event, before any selection**, against that
event's *own* originating observations.

The link is exact and comes from the schema, not from a timestamp: `iot_observation` is
keyed `(mode, environment, node_id, boot_id, stream, sequence, channel_id)`, so the
observations belonging to an event are recovered by that key tuple. The event's `event_id`
is not repeated on the observation — the key tuple *is* the link.

The predicate applied to each originating channel is copied from the frozen B4 ingress
(`f02_ingest._channel_scope`), not invented:

- channel `status='enabled'`
- an `active` `telemetry_channel` grant on the **same** binding revision
- an `active` plot in the channel's **own** `tenant/farm/plot` scope

**Multi-observation rule.** A telemetry event may carry several channel readings in one
frame. The event is admissible while **at least one** of its own observations still
satisfies the ingress predicate. It is *not* admissible merely because some other channel
on the node is granted — that was the defect — and it is *not* refused because a
co-reported channel was withdrawn, because the frozen ingress admitted each reading
separately. An event with no observation carries no telemetry authority to resolve and is
inadmissible.

Resource scope is preserved: the gate is evaluated per originating channel in that
channel's own plot, so no channel can authorize a resource in another plot.

## Discriminating control

The control uses **two real enrolled channels under one disposable simulation
assignment**: `temp` and `humid`, each with its own `iot_channel_revision`, its own
`telemetry_channel` grant row, and its own plot scope. Evidence arrives only through the
accepted B4 ingress. A one-channel test cannot express this defect, which is why the
required control demands two.

Withdrawal is applied as a direct `UPDATE iot_channel_grant SET status='revoked'` for the
one channel. This is deliberate: the registry verb
`transition_capability(kind='channel_grant', …)` additionally invalidates the active
session, which withdraws *all* evidence and destroys exactly the discrimination under
test. The direct row mutation changes one channel's authority and nothing else.

| Test | What it proves |
|---|---|
| `test_A01_two_real_channels_with_independent_grants` | the fixture is genuinely two separate authorities |
| `test_A01_withdrawn_grant_removes_that_channels_event_only` | withdraw `temp`; `humid` stays active; an **already materialized** projection must stop presenting `temp` as `FRESH`, with no value disclosed |
| `test_A01_newest_event_leads_and_selection_happens_after_authority` | `temp` newer, `humid` older; withdraw `temp` → the node falls back to `humid` and recovers `ONLINE` through a genuinely eligible event |
| `test_A01_revoking_both_channels_removes_liveness` | negative control on the authorizer itself: no granted channel, no liveness |

### Measured discrimination

```
corrected code          : 4 passed
pre-correction code     : 2 failed, 2 passed
                          test_A01_newest_event_leads_and_selection_happens_after_authority
                          test_A01_revoking_both_channels_removes_liveness
```

The decisive failure is `test_A01_revoking_both_channels_removes_liveness` reporting
`('ONLINE', 'RECENT_ACCEPTED_EVIDENCE')` against the original code — the subject-level gate
kept liveness alive on an unrelated channel's grant, which is precisely the defect.

## What this correction does not do

- It does not change the frozen B4 ingress. The predicate is *read from* it; the ingress
  file is byte-identical (`8d42790ced6b202bf4705d02aaa2d951c66239d1`).
- It does not widen resource scope: the per-channel gate is evaluated in the channel's own
  plot, and selecting a fallback event cannot promote it to another plot.
- It introduces no production threshold, no calibration parameter and no physical
  semantics.
