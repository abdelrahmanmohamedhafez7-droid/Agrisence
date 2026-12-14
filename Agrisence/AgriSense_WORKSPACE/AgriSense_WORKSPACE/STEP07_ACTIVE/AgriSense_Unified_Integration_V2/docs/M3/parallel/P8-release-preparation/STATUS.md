# P8 CP01-R1 — Bounded validator correction and publication candidate

**Directive / checkpoint:** 02 / `P8_CP01_R1`
**Disposition before publication:** `P8_CP01_R1_VALIDATED_PENDING_PUBLICATION`
**Execution ref:** `refs/heads/arena/21be6054-agrisence`
**Official P8 ref:** `refs/heads/parallel/p8-m5-release-preparation` @ `3649cc69e16ecd49d80ca08a0bf806738a1f888f`
**CP02:** unauthorized. **CP01 formal acceptance:** not granted.

## R1 corrections

The preserved CP01 candidate was independently snapshotted at `evidence/P8-CP01-R1/pre_r1_candidate_snapshot.tar` with a per-file SHA256/size index. All seven transferred-omission logs were found in the surviving workspace and matched their supplied exact byte lengths and SHA256 values. The active-root `.gitignore` rule `*.log` explained their omission; no ignore rules were changed.

`validate_inventory.py` now requires a trusted expected repository name and numeric ID as independent function inputs, verifies both against inventory metadata, and the production CLI uses fixed authorized constants for this repository (ID `1465939392`). Synthetic tests explicitly bind `synthetic/P8` / ID 1. Production inventory validation also requires exactly M5-01 through M5-05. Test record IDs and node IDs are syntax-checked and independently required to be unique; empty/malformed node IDs reject. Local Git object consistency is not authenticated remote repository ownership evidence.

## Validation and boundaries

R1 evidence is isolated under `evidence/P8-CP01-R1/`. It records interpreter/commands, the collected node IDs, console output, JUnit, direct causal mutation results, and complete immutable-source validation. The prior 110-source catalog is retained. No shared/backend source, P1–P4 lane, dependency, or protected ref was changed. No full backend regression, native runtime recovery, production service, model inference, physical actuation, or CP02 work was performed.

The initial CP01 receipt's worktree-cleanliness and entry namespace-absence values remain explicitly **UNVERIFIED** due contradictory recorded fields. The immutable base tree was queried independently: all three exact P8 write prefixes were absent at base `3649cc69e16ecd49d80ca08a0bf806738a1f888f`; this establishes base-tree absence only, not historical local worktree cleanliness.

The original Dec 11 master handoff is still unavailable and supplied SHA256 remains unverified. M5 descriptions are attributed only to Directive 01.

## Publication gate

Publication is authorized by Directive 02 only after all R1 tests, source-object validation, final path/secret/manifest audits, staging closure, and coherent commit checks pass. The prior push dry-run was not publication. No official P8 ref advancement, merge, CP02, production deployment, native recovery, or physical actuation is authorized.
