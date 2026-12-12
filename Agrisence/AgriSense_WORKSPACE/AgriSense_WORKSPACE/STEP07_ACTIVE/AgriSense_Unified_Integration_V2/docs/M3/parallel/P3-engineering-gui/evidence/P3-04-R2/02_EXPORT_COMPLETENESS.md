# P3-04-R2 — Export completeness verification

## Single snapshot

`buildViewState()` remains the only current-view contract
(`agrisense.view-state/v1`). Pages render from it, fixture matching reads it and
`buildExportPayload()` serialises it; JSON and CSV are produced from the same
payload, so parity is structural rather than a separate reimplementation.

## Sensor projection (fifteen-channel vocabulary)

Each record carries: channel, label, unit, effective value, baseline value,
override-applied flag, quality/status, provenance, synthetic marker, timestamp,
freshness, note. Records are emitted only for channels the selected scenario
actually carries; `vocabularySize` reports 15 and `presentChannels` lists what is
present, so absence is never filled with a fabricated value. Local overrides
are exposed twice: the compatibility `overrides` list (`channel`/`value`) and
`localOverrides` (`baselineValue`/`effectiveValue`), keeping baseline and
effective values distinguishable.

## Irrigation

`history` projects every displayed lifecycle step (`at`, `state`, `detail`);
`stopCorrelation` projects `commandId`, `correlated` and `detail`; `duplicateAcks`
is preserved; `blockedReason` is preserved. Water accounting keeps
`reservedMl`, `deliveredMl` and `uncertainMl` distinct, including `null`.

## Camera

`stageHistory` projects the eight closed stages (identity, heartbeat,
capture_request, capture_status, upload, image_received, inference, diagnosis)
with label, value and availability. `diagnosisPresent` remains false whenever no
diagnosis exists; a buffer kind is reported as recorded and never decoded.

## Alerts

`operational.alertBundle` records the selected variant, the complete record set
for that bundle, distinct incident ids, distinct lifecycle states, lifecycle
transitions, repeated records and the active filters. `events` remains the top-level
projection consumed by the existing export contract.

## Verified test coverage

`tests/export.test.mjs` (21 tests) now covers: nominal fifteen-channel export,
missing/stale/invalid/conflicting readings, effective local override with
baseline retained, irrigation history/stop correlation/duplicate acks,
eight-stage camera history, alert bundle and filters, JSON/CSV leaf parity,
formula protection and reset re-export. Negative controls confirm that a
missing reading is not coerced to zero and that an override does not mutate the
baseline.
