# P3-04-R2-R1 — Operational export reconciliation

The operational block is checked against the page that renders each domain,
not against a separate summary invented for the export.

## Irrigation

The stopped fixture exports its six-step lifecycle
(`desired → authorized → acknowledged → running → stop_requested → confirmed`),
the correlated stop command `cmd-irr-0003-stop`, `correlated: true`, and the
confirmed delivered volume `882 mL` with `uncertainMl: 0`. Zero uncertainty is
preserved as zero, not converted to null. The duplicate-acknowledgement fixture
exports `duplicateAcks: 2` while its delivered volume remains `null`; repeated
acknowledgements are not treated as additional water. The expired fixture keeps
`deliveredMl: null` and `uncertainMl: null`.

## Ventilation A/B

Each window is exported independently with its own id, state, outcome,
operation id, desired state and position. `a_fault_b_nominal` exports
`["fault", "success"]`; `both_unavailable` exports `["unknown", "unknown"]`.
No aggregate success flag is emitted, and the export does not turn a partial
failure into a combined verdict.

## Camera

The camera block carries the eight stage identifiers in pipeline order:
`identity`, `heartbeat`, `capture_request`, `capture_status`, `upload`,
`image_received`, `inference`, `diagnosis`. Each stage has a label, value and
explicit `available` flag. `imageReceivedNoDiagnosis` exports the image receipt
while `diagnosisPresent` stays false and inference reports `not_requested`.
`nonImageBuffer` exports buffer kind `non-image-buffer`; the image-received stage
is unavailable and no diagnosis is fabricated.

## Alerts and timeline

`operational.alertBundle` now distinguishes three counts:

- `recordCount` — the full selected scenario bundle;
- `filteredRecordCount` — records matching the active source/severity/
  lifecycle/resource/event-type filters;
- `timelineRecordCount` — records in the timeline, which intentionally shows
  the full selected bundle rather than a filtered subset.

`records` remains the full bundle, and `filters` records the active selections.
This avoids claiming that the timeline was filtered when the renderer does not
filter it, while still exposing the visible filtered count. The alert page's
duplicate summary continues to use the same `summariseAlertRecords()` helper.
