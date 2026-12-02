# CP01-B-R1 blocked material-failure evidence

`CENTRAL_CP01_B_R1=BLOCKED`: the local HEAD/index anomaly recurred and the
explicitly approved rebuilt runtime root was absent. No reset or rebuild was
performed. No runtime reentry, A3 controls, application tests, S3 proofs, model
inference or application DB operations occurred.

- `runtime/`: explicit Central approval record, expected identities, and published
  archive-manifest comparison. Actual local runtime files were unavailable.
- `repository/`: non-destructive 3,180-blob comparison, static identity checks,
  frozen refs, immutable fetches, and confirmation of no local recovery operation.
- `failed-attempts/`: retained read-only diagnostic failures and corrections.
- `commands/`: exact private surviving-state and staging scripts.
- `publication-method.md`: temporary-index-only publication boundary.
- `execution-status.json`: explicit not-run accounting.
- `ORIGINAL_SHA256SUMS` / `PUBLISHED_SHA256SUMS`: byte identities, excluding the
  manifests and `SCREENING.txt` itself.

The actual remote commit/tree and manifest-completeness verdict are returned in
the postpublication closeout. Integrated S4 acceptance is not established.
