# Checkpoint Resume — P5 / G01

Durable resume note for the P5 storage/auth lane. Read this first after any
session boundary.

## Identity

| Item | Value |
|---|---|
| Repository | `abdelrahmanmohamedhafez7-droid/Agrisence` |
| Lane / Group | P5 / G01 |
| Official ref | `parallel/p5-g01-storage-auth` |
| Execution ref | `arena/f5cabea4-agrisence` |
| Initial base | `3649cc69e16ecd49d80ca08a0bf806738a1f888f` |
| ACTIVE_ROOT | `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2` |
| Write fence | `docs/M3/parallel/P5-storage-auth/**`, `scripts/parallel/p5_storage_auth/**`, `tests/parallel/p5_storage_auth/**` |

## Authoritative control baseline

`docs/M3/parallel/P5-storage-auth/authority/P5_CONTROL_BASELINE_V1.json`
(restored P5-T01..T12 titles — verbatim, not reinterpretable).

The Directive 02 operating record is `authority/DIRECTIVE_02.md`. Directive 01
verbatim text was **not recovered** and is not fabricated.

## CP01 (published)

- Official = execution = `b4d1a0c6` (tree `4f9c1c4d`, parent `f1331c63`).
- Tested executable: `1f196c7a` (tree `4d15ae2c`); later commits docs-only.
- Evidence: `evidence/CP01/`.
- CP01 executable evidence: `ACCEPTED_BOUNDED_SYNTHETIC`.
- CP01 requirement mapping: `CORRECTION_REQUIRED` (wrong titles + insufficient
  T08/T12).

## CP02 (this checkpoint)

Checkpoint `P5_CP02_AUTHORIZATION_AND_MEMBERSHIP_CORE` is authorized
conditionally on the targeted CP01 correction. See `STATUS.md` and
`STATUS.json` for live status.

## Standing rules at every commit

1. Only write inside the write fence.
2. Never commit mutated shared source; mutants only on `/tmp` copies.
3. Never claim production authentication or mark full controls PASS from
   synthetic evidence.
4. Manifest must be regenerated after every docs edit and must not include its
   own final commit SHA.
5. `evidence/**/00_commands.log` is gitignored → `git add -f` when touched.
6. Publication: guarded non-force fast-forward with expected-old check +
   authenticated readback of both refs.
