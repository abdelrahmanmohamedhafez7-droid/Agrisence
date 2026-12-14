# P8 CP01 exact path boundary

All paths are relative to `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/`.

## Authorized writes

- `docs/M3/parallel/P8-release-preparation/**`
- `scripts/parallel/p8_release_preparation/**`
- `tests/parallel/p8_release_preparation/**`

The actual entry tree was checked before creating files; all three namespaced paths were absent. `SOURCE_INVENTORY.json` declares the exact allowlist, protected scope, and complete CP01-R1 proposed file set, including preserved pre-R1 candidate snapshot and separate R1 execution evidence. The executable validator rejects absolute paths, traversal, protected prefixes, and paths outside this allowlist.

## Protected read-only scope

No source changes are made to `iot/**`, `services/**`, `api/**`, storage/migration/scheduler modules, registries, shared tests, root requirements/CI/deployment, `docs/M3/central_integration/**`, other parallel lanes, P5/P6/P7 work, or existing A1–A7 / P1–P4 evidence. The source records bind protected files to immutable Git commit/tree/blob/mode/SHA256 identities.

This increment contains no shared changes or unapplied patch proposal: CP01 is an inventory/verifier-only change. Any later shared-source need must be returned as an exact unapplied proposal for Central review.
