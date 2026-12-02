# CP01-A evidence index

This is the only post-source tracked evidence destination. The source candidate
and CP00 preservation were committed independently before these files.

## Identity and verification records

- `entry-gate.txt`: mandatory CP01-A entry and immutable-ref verification.
- `source-candidate-identity.txt`, `source-integration-summary.json`: independent
  CP00/source commit identities, exact 12+12 payload and execution exclusions.
- `payload-*.json`: exact staged, committed and post-recovery payload bytes,
  blobs, modes, counts and ownership checks.
- `protected-*.json`, `scientific-*.txt`: 126 protected-path and 26 scientific
  artifact checks before/after integration and after recovery, plus metadata-only
  default DB/sidecar absence.
- `commands/`: actual materialization, verified-download, build-tool, runtime
  build, dependency-preflight and static S3-handoff command/procedure records.

## Runtime records

`runtime/` contains the full byte-identical 2,987,362-byte build log, archive
fetch/install logs, all 11 verified archive hashes, build-tool freeze, actual
interpreter/native hashes, linkage, 123-entry before/after freezes, `pip check`,
`.pth` and startup observations, isolated dependency/in-memory SQLite preflight,
and host limitations. No runtime itself is tracked.

`recovery-diagnostics.md` explains the two preserved verification-invocation
corrections. Neither was a native/package build failure or integrated test.

The rebuilt base/venv executable SHA-256 is
`a3f18ede5c06a53eaee9386a5a921bd2e49efefeb5b55a79f3ba2f6396030a75`.
It is a new identity requiring bounded Central approval, not historical binary
equivalence or portable-deployment/final approval.

## CP01-B handoff

- `CP01-B-HANDOFF.md`: authorization boundary and scope.
- `CP01-B-handoff-commands.sh`: literal future commands, authorization-gated;
  shell syntax checked only in CP01-A.
- `a3-control-boundary-review.md`: Q1–Q3 preservation and actual negative-control
  subprocess/tamper boundaries.
- `test-count-reconciliation.json`: targets, exclusions, overlap and skip identity.
- `s3-proof-handoff.json`: original 49-suite/3,795-case proof manifest, exact
  nodes/groups/conditions/source identities/numerical authority and 13 original
  pure-function source hashes.
- `cp01b_pure_proof_check.py`: future AST-selected reuse of original pure proof
  functions; statically compiled only, not executed in CP01-A.

No integrated test result, application import, inference, serving, application DB
operation, original strict audit, integrated S4 acceptance or new strict marker is
claimed.

## Original bytes, redactions and omissions

`ORIGINAL_SHA256SUMS` covers 52 copied source-evidence files; all 52 matched their
original bytes after copying. `SCREENING.txt`, this index and the checksum files
are CP01-A generated metadata. `SANITIZATION_REQUIRED=NO`; there are no redacted
copies and no modified content is labeled a byte-identical original.

Important original log identities include:

- `runtime/runtime-build.log`: `849a58187c0f73d019d5accf08c6640ad09e590b87f98a82a276f2f67d5b72dc`;
- `runtime/archive-fetch.log`: `6f22ae4f9ca33ffc6bee8eabc71692d0aea1629b855e34560012bf828fb41baa`;
- `runtime/build-tools-install.log`: `606bb7c18464c61b5df1ec8d1f118b0c7c3403f3b40628beb518d8360b18b7f6`.

Omissions are limited to unsafe/binary or redundant material:

1. The private runtime/build-tools trees, downloaded source archives, package
   wheels/caches, native/model binaries and runtime-generated HOME/cache contents
   are not committed. Their required identities/provenance are represented by
   verified hashes, freezes, commands and logs.
2. No generated database is present or committed. CP01-A performed no application
   DB operation; only isolated in-memory SQLite preflight was allowed and used.
3. Duplicate runtime `runtime-preflight-freeze.txt` is omitted because it is
   byte-identical to the published 123-entry freeze with SHA-256
   `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`.
4. External intermediate console duplicates (`payload-*.log`,
   `protected-*.log`, static-handoff console output and similar command wrappers)
   are omitted where the corresponding complete JSON/text result and command
   procedure are published. CP00 discovery remains independently preserved under
   `../cp00-r1/`; it is not duplicated here.
5. No credential, secret environment value, owner-private dataset, protected DB
   content or historical owner data was identified for publication or omitted as
   a sanitization substitute.

`PUBLISHED_SHA256SUMS` covers every published CP01-A file except itself.
