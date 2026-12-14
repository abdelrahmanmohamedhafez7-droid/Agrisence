# OWNER_STORAGE_01 — partial unique-index substitute

Entry 86770baba9359501a57836858e1b31b324f42c81. Central independently
reported that a partial request-key unique index passed validation. The control
recreates the actual table without unconditional request uniqueness, creates
`partial_req` with `WHERE state='resolved'`, inserts two authorized rows with the
same request key, and verifies store reopening refuses the incompatible schema
without altering those rows or the index.

The storage validator now requires a non-partial unique index whose only key is
request_key with BINARY collation. It continues to verify its other storage
constraints and the foreign key. This addresses the independent storage finding,
not owner admission; an arbitrary row still is not dispatch authority. No owner
API, owner state machine, transition fence or F04 gate integration is included.

`junit-owner-storage-01-fix.xml`: 89 passed, including the independent control,
pump simulation and vent migration suites. In-memory causal mutation removing
`not idx['partial']`: `junit-owner-storage-01-mutation.xml`, one expected failure
(the malformed store was not refused). Mutation did not edit source on disk.
These focused runs are not the final frozen regressions.
