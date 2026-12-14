# P8 CP02 exact write boundary

All paths are relative to `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/`.

## Authorized namespaces

- `docs/M3/parallel/P8-release-preparation/**`
- `scripts/parallel/p8_release_preparation/**`
- `tests/parallel/p8_release_preparation/**`

CP02 remains strictly inside these three namespaces. The candidate manifest and `SOURCE_INVENTORY.json#proposed_write_paths` enumerate the complete write set; production inventory validation continues to reject absolute paths, traversal, protected paths and anything outside this exact allowlist.

## Protected read-only scope

No application/backend source, API, service, IOT, storage, migration, scheduler, model/registry, shared tests, root requirements, configuration, CI, deployment, P1 recovery source, other lane tree, central integration path or protected ref is changed. Pinned source is read from immutable Git objects. No package installation, system-library substitution, native recovery, service start, secret lookup, database action, external connection, staging, deployment, merge or physical actuation is performed.

The historical CP01 accepted candidate/manifest remains preserved under `evidence/P8-CP01/`. CP02 is a new bounded preparation candidate and does not advance official P8. Independent Central review is pending.
