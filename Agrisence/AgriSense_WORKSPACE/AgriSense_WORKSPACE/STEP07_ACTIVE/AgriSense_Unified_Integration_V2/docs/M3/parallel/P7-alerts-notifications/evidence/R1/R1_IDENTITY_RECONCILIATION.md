# CP01 identity conflict — preserved and reconciled for Directive 04

Before R1 regeneration, the historical CP01 identity envelope disagreed about the payload Git tree:

- `evidence/CP01/EXECUTABLE_IDENTITY_CP01_ORIGINAL.txt` recorded `HANDOFF_PAYLOAD_GIT_TREE_EXCLUDING_IDENTITY_ENVELOPE=36a94bfeff3f0e4084012771b5cdaa9e2df09cae`.
- CP01 `PUBLISHED_IDENTITIES_CP01_ORIGINAL.txt` and `HANDOFF_MANIFEST_CP01_ORIGINAL.json` recorded `859db2cee14469788788e1276c2513f72b3aa043`.
- The original manifest SHA-256 was `51e5fd30fe891a56101a720012ce5610ca4c04edd28be66e53c2efaf5a7a8967`; its docs-only identity was `f1678ffcf2b1f93b602219124e23a52031ed008ddda21266ef42b96c40709349`.

The original CP01 manifest, executable identity, published identity, and manifest SHA sidecar were copied byte-for-byte to `evidence/CP01/*_CP01_ORIGINAL.*` before active records were regenerated. CP01 logs/JUnit remain at their original paths and their six expected identities were checked in `CP01_HISTORICAL_LOG_IDENTITY_CHECK.txt`.

## Current identity method

The active Directive 04 identity envelope is generated from the exact staged candidate index. Its payload-tree method copies that index to a temporary index, removes exactly the four identity-envelope paths recorded in `HANDOFF_MANIFEST.json`, and runs `git write-tree`. The manifest, executable identity, and published identity record the same resulting payload tree. The scripts and tests subtree trees are independently resolved from that same staged index. The manifest sidecar hashes the exact manifest bytes; the manifest does not self-hash.

The manifest lists each staged candidate file with path, size, SHA-256, Git blob, and mode. Independent final verification checks each recorded file against both worktree bytes and the staged Git blob, then checks the docs-only identity, scripts/tests subtree identities, payload tree, sidecar, candidate path allowlist, and recovery exports. The fresh 45/45 test outputs and runtime/dependency/cause records are manifested; the exact F01 and F02-C source Git blobs remain their pinned original blobs. The active identity report is therefore tied to the **bounded CP01-R1 suite that actually passed**, not the earlier dependency-blocked attempt.

## Preserved recovery exports

`evidence/R1/R1_RECOVERY_EXPORT.patch` is the original prequalification recovery sidecar. It remains byte-identical at 537,018 bytes, SHA-256 `c3a72514efc55ed55335dacfe360d4a26f36489cb9e11bb7557d1a8ce56d701b`, and independently reconstructs prequalification staged tree `c075f14ec80ddc2c239918bc29abceec63604fed` from entry `3649cc69e16ecd49d80ca08a0bf806738a1f888f`. Its three original trailing-whitespace warnings are preserved verbatim.

A separately named final-qualification recovery patch is generated from the final staged diff and checked to reconstruct that final candidate tree from the same entry. Both patch sidecars are kept outside the candidate index and the manifest; neither is modified into the other.

## Scope of this record

Identity consistency and the final 45-node dedicated suite pass are not P7-T full-control acceptance, canonical-runtime qualification, Central integration, production readiness, physical qualification, or independent approval. Independent Central final CP01 review remains pending; CP02 remains unauthorized. The exact next action is `INDEPENDENT_CENTRAL_FINAL_CP01_REVIEW`.
