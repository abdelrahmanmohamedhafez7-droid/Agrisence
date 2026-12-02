# CP01-B blocked-run evidence index

Disposition: **BLOCKED_RUNTIME_IDENTITY_BEFORE_APPLICATION_EXECUTION**. No A3
control, application test, S3 proof case, inference, or application DB operation
was executed. This is not integrated S4 acceptance.

- `CENTRAL-INTEGRATION-CP01-B-coordination-packet.md`: durable decision packet.
- `execution-status.json`: explicit executed/not-executed accounting.
- `commands/`: exact private corrected scripts; the application-stage script and
  composed verifier are prepared/static-checked only, not executed.
- `reentry/`: initial anomaly, exact worktree comparison/ref recovery, failed
  private assertions, absent-runtime diagnosis, and final native-hash stop.
- `static/`: passing 24-source, 126-protected, 26-scientific/S3-static and
  immutable CP00/CP01-A checksum records.
- `runtime/`: exact command/archive identities, build result, native mismatch,
  and metadata-only 123-package comparison. No binaries or runtime archives.
- `orchestration/`: syntax/static and forbidden-operation checks.
- `ORIGINAL_SHA256SUMS` and `PUBLISHED_SHA256SUMS`: external/staged and committed
  byte identities (each excludes the manifest itself).
- `SCREENING.txt`: publication restrictions and screening outcome.

Central must restore the original approved native runtime identities or explicitly
approve the recorded rebuilt candidate before any application-capable execution.
Stop before S5.
