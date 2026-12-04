# B4 final acceptance and source freeze — additive record

Central Engineering final decision, recorded here without modifying any historical
R1–R6 evidence.

## Decision

```
B4_FINAL_ACCEPTANCE=APPROVED_WITHIN_BOUNDED_SIMULATION_SCOPE
B4_SOURCE_ENGINEERING=COMPLETE
B4_STATUS=ACCEPTED_CLOSED
B4_SOURCE_STATUS=FROZEN

GENERAL_B4_REIMPLEMENTATION=NOT_REQUIRED
ADDITIONAL_B4_CORRECTION_CYCLE=NOT_REQUIRED

NEXT_MILESTONE=F02_C
NEXT_CHECKPOINT=F02_C_CP01_DESIGN_AND_CONTRACT_REVIEW
```

## Accepted candidate identities

```
ACCEPTED_B4_EXECUTABLE_CANDIDATE=4cf42f52c40ac531b6a1232947673a7c0c67e20b
ACCEPTED_B4_EXECUTABLE_TREE=07e6ba19a6ba4b61900f21d840adfce813ecee43
MICRO_CLOSEOUT_INCREMENT_COMMITS=3
MICRO_CLOSEOUT_INCREMENT_BEHIND=0
EXECUTABLE_CHANGES_AFTER_TESTED_CANDIDATE=0
```

## Central's independently established values

```
B4_FINAL_JUNIT=110_PASS
ADDITIONAL_REGRESSION_JUNIT=140_PASS
JUNIT_FAILURES=0
JUNIT_ERRORS=0
JUNIT_SKIPS=0
A3_CONTROL_SUITE=121_OF_121_PASS
PROTECTED_REFERENCES=10_OF_10_IDENTICAL
B4_SOURCE_BLOBS=EXACT_MATCH
```

## Source freeze (verified at the F02-C entry identity)

Measured from Git objects, not from filesystem hashes:

| Path | Git blob |
|---|---|
| `iot/f02_ingest.py` | `8d42790ced6b202bf4705d02aaa2d951c66239d1` |
| `iot/f02_b23_executor.py` | `0e5c803facfc721f442f9ce03438d8a3cf6f5197` |

Both match the accepted identities. `git status` over `iot/` is empty; no commit in
this checkpoint touches either file.

## Preserved — not reopened

Typed executor ownership · sealed raw-byte submission · F01 validation · authority
revalidation · durable event identity · duplicate and conflict handling · stream
cursors and sequence gaps · observation and heartbeat persistence · profile
applicability · transaction rollback and COMMIT refusal · restart and lost-response
recovery · immutable original receipts · original execution classifications.

## Retained qualifications (carried into F02-C, Section 5)

1. Live server execution and live server lifecycle verification were **not**
   demonstrated by the micro-closeout.
2. The isolated copy+sidecar established the observed WAL-only committed-data case
   only; it does **not** establish coherent copying under arbitrary concurrent writes.
3. The final positive B4 execution was a bounded pytest run with real
   initialization-boundary agreement and a successful retained-object continuity record.
4. Script-mode attestation waiver must never substitute for required application or
   real SQLite PRAGMA evidence; synthetic declarations are not measured observations.
5. Valid-replacement refusal does not independently prove every missing or
   contradictory handshake case.

These are bounded downstream qualifications. They do not reopen B4 and they do not
create a further shared-tooling corrective checkpoint.

## Historical evidence

The R1–R6 evidence directories are unmodified by this checkpoint. No file under
`cp01-isolated-ingress/`, `cp01-r1-correction/`, `cp01-r2-qualified-verification/`,
`cp01-r3-final-verification/`, `cp01-r4-bounded-closeout/`,
`cp01-r5-shared-post-state-closeout/` or `cp01-r6-*` is touched by any commit here.
