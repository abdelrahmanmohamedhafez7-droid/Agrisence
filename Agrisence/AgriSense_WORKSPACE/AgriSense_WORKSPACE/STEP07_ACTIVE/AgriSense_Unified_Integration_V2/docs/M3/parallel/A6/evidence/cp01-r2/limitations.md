# A6-CP01-R2 Residual Limitations

- Runtime is CPython 3.11.2 / SQLite 3.40.1 through isolated
  `/usr/bin/python3 -I -S -B`. It is not the accepted production reference
  CPython 3.12.12 / SQLite 3.50.4 and is not claimed equivalent.
- All fixtures are nonempty synthetic state derived from pinned source DDL.
  No real owner data was accessed; no production application module or
  production storage service was imported or executed.
- No protected database file existed. Protected checks used lstat metadata and
  ancestor-directory metadata only. No protected content was opened, hashed,
  copied, relocated, deleted, or repaired.
- The subprocess interruption experiment terminates before commit and lets the
  OS close the connection. It is not physical power-loss, kernel-crash,
  storage-device failure, or durability certification.
- The private-root/protected-path model validates literal and canonical paths,
  ownership, restrictive modes, trusted parents, symlink/dangling/hardlink
  aliases, sidecar identities, assignment identity, and exact cleanup
  authority. It does not claim universal filesystem race resistance or
  production sandbox security.
- The audit-hook boundary is CPython's `sqlite3.connect` and
  `sqlite3.connect/handle` events in the runner and instrumented child
  processes. Wrapper/test-local JSONL and explicit in-memory/pre-SQLite
  populations are correlated but are not the sole census. It does not claim
  coverage of arbitrary native SQLite clients outside the A6 process model.
- The R01-D synthetic selftest seam is confined to disposable repositories and
  evidence destinations under `/tmp/a6-post-final-*`, requires an explicit
  opt-in environment variable plus matching token/config, and requires the
  CLI repository/evidence paths to equal the config. It is not an
  authoritative-run bypass and was unset for the final authoritative run.
- Authorization remains ISOLATED_AUTHORIZATION_FEASIBILITY for human/service
  management operations over synthetic authoritative state. It does not
  verify device credentials, establish production sessions, or prove
  production device authentication.
- Exact resource/grant-purpose controls use source-shaped synthetic bindings
  and grants. They do not send device commands, prove physical operation
  success, or authorize physical actuation.
- Standalone two-connection SQLite tests do not establish equivalence to the
  production ManagedSimulation lease, commit-uncertainty handling, or an
  integrated cross-domain coordinator.
- The shadow schema and marker are PROPOSED. Structural validation compares
  finite metadata and normalized declared DDL. It does not freeze a
  production G01 schema contract.
- Production G01, production authentication, production migration, engine
  change, deployment, F05 acceptance, merge, and physical actuation remain
  dependency-gated and unauthorized.

## Explicit dependency gates

```
TRUSTED_TRANSPORT_PRINCIPAL_PROPAGATION=DEPENDENCY_GATED
PRODUCTION_CREDENTIAL_VALIDATION=DEPENDENCY_GATED
PRODUCTION_DEVICE_ENROLLMENT=DEPENDENCY_GATED
PRODUCTION_SESSION_BINDING=DEPENDENCY_GATED
PRODUCTION_AUTHORIZATION_TO_WRITE_TRANSACTION_CONSISTENCY=DEPENDENCY_GATED
PRODUCTION_RUNTIME_EQUIVALENCE=NOT_CLAIMED
```
