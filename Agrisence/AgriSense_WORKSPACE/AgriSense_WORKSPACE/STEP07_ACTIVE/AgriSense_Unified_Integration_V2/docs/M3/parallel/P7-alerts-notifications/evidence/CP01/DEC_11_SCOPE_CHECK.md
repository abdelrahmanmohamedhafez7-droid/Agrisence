# Dec 11 scope/checksum verification — R1 correction

**Original CP01 check date:** 2026-12-14 UTC
**R1 verification date:** 2026-12-14 UTC
**Supplied SHA-256:** `3013e429f08edce9bbd54e3af6df6c496fab397c91abd821700dc06fe8219904`

## Preserved historical failed-search record

The original CP01 search attempt remains part of the history and is not erased:

1. The supplied digest was compared with the active-root master-plan candidates and inspected repository/ref evidence; it was not found there.
2. An exact repository search for the checksum and Dec 11 terms found no match.
3. The Google Drive exact full-text query for the checksum returned `total_count=0`, `incomplete_search=false`.
4. Drive name searches for the supplied P7/directive/master/G04 naming terms found no matching P7 Dec 11 directive; a broad P7-name query returned unrelated A7 P0 source-review artifacts, which were not used as authority.

Those were accurate results for the sources mounted and indexed at that time. They are now **historical**, not the current source disposition.

## Subsequent local-source verification

The user-supplied file is now mounted at:

`/tmp/arena-coding-uploads/AGRISENSE_NEW_CENTRAL_MASTER_HANDOFF_20261211.md`

Independent local re-read verified **235,553 bytes** and SHA-256:

`3013e429f08edce9bbd54e3af6df6c496fab397c91abd821700dc06fe8219904`

No full copy of the master handoff is added to the repository. Only the relevant G04 scope, provenance, exact checksum, and verification classification are recorded here and in the R1 crosswalk.

## Reviewed G04 scope

The supplied source's G04 requirements at source line **426** specify central faults/incidents/alerts, severity and deduplication, ACK versus resolution/mute, notification outbox/retries, conditional FCM only when authorized/configured, registration/revocation, per-node LED/buzzer intents, and the cases low tank, no flow, unknown window, offline, invalid sensor, model, camera, and disease. They require visible provider failures, evidence-based recovery, and no physical-alarm certification from simulation.

At source line **436**, workers must be independent of app clients; scope and scheduled identity must be durable; per-device/model unavailability must not collapse into one global health flag; optional camera failure must not disable independent valid irrigation/ventilation; missing climate must not authorize synthetic values or block unrelated valid R4; red/unsafe, green only for required healthy/fresh evidence, yellow only after durable upload receipt and nonblocking, critical buzzer/mute separate from resolution; queued notification is not provider delivery; offline does not mean the pump stopped; fault messages describe measured symptoms rather than guessed causes; physical commands remain out of scope until M4-C.

These are requirements and future acceptance boundaries, **not proof that P7 G04 is implemented or accepted**. P2 G04 contracts remain mock-only proposals; P4 G04/indicator material remains proposed/pending; independent Central acceptance remains pending.

## Current disposition

`DEC_11_SCOPE=VERIFIED_BY_SUPPLIED_LOCAL_SOURCE`
`CHECKSUM_MATCH=YES`
`RELEVANT_G04_SCOPE_REVIEWED=LINES_426_AND_436`
`EXTRA_SCOPE_INFERRED=NO`
`G04_OR_LANE_ACCEPTANCE=NOT_CLAIMED`

The failed repository/Drive searches remain recorded above. Their initial `UNVERIFIED` conclusion is superseded by the verified local source, not retroactively rewritten as a successful search. See `../R1/R1_SOURCE_COVERAGE_MATRIX.md` for the bounded source-family and acceptance crosswalk.
