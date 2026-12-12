# P3-03C — Alerts and event timeline

**Recorded:** 2026-12-12

## Scenarios

`ALERT_FIXTURES` now exposes five bundles:

- `sequence` — intent, feedback, acknowledgement, duplicate and resolution
  records for `alert-00021`, plus fault, expired and unknown/offline records.
- `reconnection` — a reconnect record and an alert that stays acknowledged.
- `reboot` — a reboot record and an acknowledgement that becomes
  `unknown_offline` rather than silently resetting.
- `partialFailure` — partial delivery feedback followed by `unknown_offline`.
- `unknownDelivery` — an outcome that is unknown, not delivered and not failed.

## Filters

The page provides source (synthetic vs reported), severity and lifecycle
filters. Filtering narrows the rendered records only; the scenario label
identifies the synthetic bundle and is never presented as a backend query.

## Separation

Intent, feedback, acknowledgement and resolution remain distinct lifecycle
states. Duplicate records share an alert id and are marked duplicate rather
than merged into a new alert. The delivery boundary table states that no
notification is attempted, that acknowledgement is not resolution, and that
unknown/offline is never converted to zero or resolved.

## Executed

```
$ node --test tests/operational.test.mjs
# tests 7   # pass 7   # fail 0
```

The test asserts the five bundles, full lifecycle coverage in the sequence
bundle, the partial-failure and reboot behaviours, and the presence of the
three filters.

## Limit

The timeline is a view of synthetic operation records; no authoritative global
ordering or durable incident store is claimed.
