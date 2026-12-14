# Operation evidence semantic separation — partial, fail closed

Entry 020c6df. Existing v1/v2/v3 receipt payloads, digests, identities, inbox storage
and F01/F02 contracts are unchanged. A v3 operation-evidence row's historical
`outcome=completed` remains a storage compatibility placeholder, but `_receipt_verdict`
returns no device outcome for that discriminator. Live selection maps wire kind
`operation_evidence` to the durable `result` row and filters by evidence_kind; ordinary
result selection excludes measurements. Restart uses the same selector and discriminator.
Only applied rows are considered. An admitted measurement remains explicitly
`measurement_unqualified` and cannot confirm or advance the domain until owner-backed
version and conflict/qualification rules are implemented. No physical completion is
inferred. The bookkeeping placeholder is still written by F03 for legacy replay;
this is not the full requested admission correction.

`junit-operation-evidence-failclosed.xml`: OE01 actual authenticated MQTT/trusted
runtime admission plus restart selector, and legacy/window identity OE12: 2 passed. The
OE01 fixture volume is reservation-derived; this is NOT independent measurement proof.
`junit-operation-evidence-historical-conflicts.xml` preserves actual failures in OE03
and OE10: those old tests expect confirmation from a measurement without the missing
qualification; they were not deleted or weakened. This deliberately conservative
checkpoint blocks their prior confirmation rather than manufacturing an outcome. Final
functional closure must replace the missing real qualification/owner-version/conflict
path, prove real simulator lifecycle and restore substantive confirmation coverage.
No full regression has run. Tested source was the worktree on 020c6df.
