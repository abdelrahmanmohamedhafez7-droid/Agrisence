# CP01-B-R2 blocked-evidence index

Disposition: **BLOCKED_UNCHANGED_NATIVE_IDENTITY_BEFORE_APPLICATION_EXECUTION**.
The fresh exact checkout and all repository/static/archive gates passed. One
bounded runtime build exited 0, but rebuilt `libGL.so.1` and `libGLX.so.0` do not
match mandatory unchanged hashes. The conditional interpreter/libcrypto policy
was not and cannot be used to waive those mismatches. No application-capable
authority was created and no application test, A3 control, inference, fresh S3
proof, generator check, full regression, or application DB operation ran.

- `CENTRAL-INTEGRATION-CP01-B-R2-coordination-packet.md`: durable blocked packet.
- `execution-status.json`: explicit zero-execution and authorization accounting.
- `conditional-approval-evaluation.json`: all 12 conditional requirements and stop.
- `measured-build-identity.json`: measured-only, rejected candidate identity.
- `environment/`, `repository/`: initial environment, fresh checkout, ancestry,
  payload/protected/scientific/checksum and frozen-reference evidence.
- `runtime/`: exact 11 source-archive identities, reviewed build provenance,
  build result/tail/log digest, native mismatch and post-failure state. The
  build-time preflight/freeze is retained only as build output, not accepted R2
  reentry evidence. No binaries, archives, models or runtime files are included.
- `commands/`, `orchestration/`: exact private scripts, hashes, syntax checks and
  the failed hash-inventory attempt. Application scripts were not dispatched.
- `verifier/`: fixture-only semantic preflight and five causal rejection outputs;
  no JUnit/XML proof files are republished and no fresh proof is claimed.
- `ORIGINAL_SHA256SUMS` and `PUBLISHED_SHA256SUMS`: screened content identities;
  each excludes both manifests and `SCREENING.txt`.
- `SCREENING.txt`: file-type/content restrictions and execution accounting.

A valid native runtime and explicit coordination are required before any further
attempt. Integrated S4 acceptance is not self-authorized; S5 and merge are not
started or authorized.
