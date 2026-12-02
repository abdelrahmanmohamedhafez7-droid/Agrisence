# A6-CP01-R1 Residual Limitations

- Runtime is CPython 3.11.2 / SQLite 3.40.1. It is not the accepted
  production reference CPython 3.12.12 / SQLite 3.50.4 and is not claimed
  equivalent.
- All fixtures are nonempty synthetic state derived from pinned source DDL.
  No real owner data was accessed; no production application module or
  production storage service was imported or executed.
- The subprocess interruption experiment terminates before commit and lets
  the OS close the connection. It is not physical power-loss, kernel-crash,
  storage-device failure, or durability certification.
- The private-root model validates literal/canonical paths, ownership,
  restrictive modes, trusted parents, symlink/dangling/hardlink aliases,
  sidecar identities, and containment. It does not claim universal filesystem
  race resistance or production sandbox security.
- Authorization is ISOLATED_AUTHORIZATION_FEASIBILITY for human/service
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
- CP01 historical evidence is preserved byte-for-byte. Its narrative count of
  14 authorization tests was inaccurate; actual CP01 had 15 authorization,
  24 storage, and 6 isolation/ownership tests. R1 has 34 authorization, 35
  storage, and 30 isolation/ownership tests (99 total).
- Production G01, production authentication, production migration, engine
  change, deployment, F05 acceptance, and physical actuation remain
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
