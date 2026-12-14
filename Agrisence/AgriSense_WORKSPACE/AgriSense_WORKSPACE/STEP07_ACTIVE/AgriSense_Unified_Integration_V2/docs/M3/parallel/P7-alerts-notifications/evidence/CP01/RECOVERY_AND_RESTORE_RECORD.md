# CP01 recovery and restore record

**Checkpoint:** P7 G04 CP01, 2026-12-14 UTC
**Execution branch:** `arena/f1a30657-agrisence`
**Initial base:** `3649cc69e16ecd49d80ca08a0bf806738a1f888f`

## Causal-mutant restore

The only temporary source mutation was in `scripts/parallel/p7_alerts_notifications/adapter.py`, changing the candidate digest expression to append the literal `b"|P7-CP01-CAUSAL-MUTANT"`. The mutation driver recorded and verified:

- Original source SHA-256: `3eb90d1ff577ab876171b43838984d0b505b07a2078b93c8b22220aa3ce561bc`.
- Temporary mutant source SHA-256: `dad4fd9c0724f6d3d042c828cd6219ece17adf5fe3508adaec5b63bc4e9f4c5d`.
- Restored source SHA-256: `3eb90d1ff577ab876171b43838984d0b505b07a2078b93c8b22220aa3ce561bc`.
- `RESTORE_BYTE_IDENTITY=TRUE`; intended causal assertion failure `TRUE`; restore target pass `TRUE`; mutation driver exit `0`.
- The final 22-node dedicated suite was rerun after restoration and passed with 0 failures/errors/skips, exit `0`.

`mutation-probe.log`, `mutation-baseline.junit.xml`, `mutation-mutant.junit.xml`, and `mutation-restored.junit.xml` preserve the exact commands, node ID, assertion traceback, counts, and exit codes.

## Resource and protected-state recovery

- The adapter suite is pure and uses no database, filesystem fixture, broker, route, provider, hardware, or shared mutable test resource; no cleanup/recovery action was needed for such resources.
- No project dependency, system library, or canonical runtime was installed/rebuilt. No server, test watcher, or background process was started.
- No production database, migration, protected branch, official P7 ref, or other lane source was written. Official refs are separately compared in `PROTECTED_REFS_BEFORE.txt` and `PROTECTED_REFS_AFTER.txt`.
- Local history retrieval changed only Git's shallow-history metadata/object availability; the worktree and refs were not changed by fetch/deepen/unshallow. No reset, rebase, clean, force-push, or remote ref update was used.
- The mutation was restored through `finally` and compared byte-for-byte before the post-restore target and full suite. No owner data was discarded or rewritten.

## Remaining recovery/acceptance state

There is no recovery procedure for an actual alert lifecycle because CP01 creates no persisted alert state. Durable dedupe, ordering, recovery evidence, status transitions, authority, and delivery remain absent/pending and must be designed only after the exact accepted scope is available. Independent Central review is the required next control; CP02 must not start before it.