# A4 reconciliation — R2, partial with material corrections

Immutable A4 final: `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9`.
Current source subject: `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`.
Exact paths/blobs and artifact-level classifications: `CP01_R2_A4_ARTIFACT_CLASSIFICATION.json`.

## Material differences verified against actual source

- `resource-ids.json`: **SUPERSEDED_BY_BASE**. A4 proposes pump_a/pump_b, pulse_count and vent position_degrees. The intended BOM has one R385 pump and two SG90 windows; F01 resources are scoped `v1:[farm,plot]` and `vent_v1:[farm,plot,"a"|"b"]`. v2/v3 command parameters are authorized_runtime_s / empty stop / desired_state, not arbitrary degrees or pulse_count. ACK is not completion.
- `f01-semantic-map.md`: **REUSABLE_WITH_DOCUMENTED_ADAPTATION** for non-equivalence safety guidance only. Literal rows contain unit V for pulse flow, suggest a dedicated PPFD sensor not in BOM, use accepted ACK and degraded/failed quality, servo position fields and A/B pump resources not accepted by F01. Actual wire quality is ok/good/fault/stale/unknown; ACK status received/rejected. Additional simulated/physical flags are not allowed inside strict F01 command body.
- `gap-duplicate-replay-semantics.md`: **SUPERSEDED_BY_BASE** for current ingress. B4 owns durable ordering, accepts higher sequences with gaps recorded, and detects event_id reuse under another key for environment/node even across boots. Do not copy A4's schema-projection gap_quarantined or cross-boot duplicate policy as current implementation.
- `f01-reference-verification.md` / reference driver: **REUSABLE_WITH_DOCUMENTED_ADAPTATION**. Keep JCS/content digest/excluded session semantics and offline qualification. Runner executed unchanged via exact immutable source, with --no-evidence so no A4 files changed. The runner hardcodes historical baseline text: R2 wrapper records the actual base validator SHA separately.
- `contract-coverage.json`: **REUSABLE_WITH_DOCUMENTED_ADAPTATION** as navigation only, not verified firmware coverage. Full per-entry reconciliation remains open.
- Integration report and two interface inventories: **HISTORICAL_EVIDENCE_ONLY**. A4 says STATIC_INVENTORY_ONLY, no live endpoint or interoperability proof. Full route/fixture crosswalk remains open.
- A4 strict tooling addendum: **HISTORICAL_EVIDENCE_ONLY**. Preserve its default/configured-tooling distinction and malformed interpreter identity output; it cannot establish current runtime identity.

## New bounded reference execution

Exit 0: 108 vector expectations matched; 69 SHA and canonical-string exact matches; 9 negative probes rejected as expected; 0 total failures. See `CP01_R2_A4_REFERENCE_RESULTS.json`. This is not the full historical A4 campaign, C/C++ conformance, device interoperability or production qualification. Original failure narrative preserved in `CP01_R2_PRIOR_NARRATIVE_RECORDS.json` and Git history.

## Remaining

Finish all embedded package and conformance fixture source review, full inventory/status reconciliation and applicability classification for still-unreviewed paths. Do not mark CP01 complete or advance CP02. No A7 campaign/authority reuse occurred.


## R3 additive reconciliation
R3 exact artifact discovery and unfinished per-entry review: CP01_R3_A4_FINAL_CROSSWALK.json. R2 classifications are preserved, not promoted to complete reconciliation.
