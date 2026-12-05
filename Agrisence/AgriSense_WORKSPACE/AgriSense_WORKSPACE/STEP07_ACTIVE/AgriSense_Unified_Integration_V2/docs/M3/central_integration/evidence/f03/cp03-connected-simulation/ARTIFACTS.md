# Artifacts — CP03 connected simulation

Full SHA-256 digests, as required at this boundary. (The prior `ARTIFACTS.md` used truncated
16-hex values; that form is superseded and is not reproduced here.)

Paths are exact and repository-relative.

## Artifacts

| SHA-256 | Path |
|---|---|
| `b9c32872fad6c748fb80730c23055024cac5a2bbc031d4b79482e8c5b54b7829` | `docs/M3/central_integration/evidence/f03/cp03-connected-simulation/09_SECTION_20_PACKET.md` |
| `0f2ff8a6a2afe57b0aa3ce55349fb9f70aebe5d5656d0d6a36d0ba3dea45c14a` | `docs/M3/central_integration/evidence/f03/cp03-connected-simulation/10_CP03_COORDINATION_PACKET.md` |
| `c381f341909f3dc0431e3f6f6ec967c8b396d505660a2025c6f12ca9164c9d51` | `docs/M3/central_integration/evidence/f03/cp03-connected-simulation/PUBLISHED_CANDIDATE.txt` |
| `bb10b22252cba43281207cd7b222ef703fdab3eba10a452f71fc510d88df9d27` | `docs/M3/central_integration/evidence/f03/cp03-connected-simulation/a06_worker_qualification.json` |
| `88ed19d96f6ead3d62b1e30f903f955249de6316a7030e1b7830572a0ac20c3b` | `docs/M3/central_integration/evidence/f03/cp03-connected-simulation/junit_f02c_regression.xml` |
| `031dff574a3fd8065052483e83f2e01e4f2c065b79bc088a6c6243d3c452544c` | `docs/M3/central_integration/evidence/f03/cp03-connected-simulation/junit_f03_cp03_connected.xml` |
| `51204f4190032992bb3b6cb6e2afef71cbe576cd20cf57ccc07d080a5a5bde91` | `docs/M3/central_integration/evidence/f03/cp03-connected-simulation/package_b_mutation_sweep.py` |
| `936f7a6010ddd51e3219a9c20d4626a5f1f75fbe99dcc2efaaec7ef229aefd98` | `docs/M3/central_integration/evidence/f03/cp03-connected-simulation/pytest_f02c_regression.txt` |
| `b1ab0c5a0e0da72c21e4dbe9997ff33417c33884c5906ab4373b253a031421ce` | `docs/M3/central_integration/evidence/f03/cp03-connected-simulation/pytest_f03_cp03_connected.txt` |

This `ARTIFACTS.md` is not listed inside itself (a file cannot contain its own digest).

## Execution utility

`docs/M3/central_integration/evidence/f03/cp03-entry-qualification/a06_worker_reuse.py`

Published in `f9c6bc79a80b`, i.e. **before** the attributed execution recorded above, so the
utility that produced the evidence is the committed utility rather than a working-tree edit.

## Manifests and logs

`junit_*.xml` and `pytest_*.txt` are committed so the pass counts are re-derivable without
re-running. `package_b_mutation_sweep.py` is the sweep as executed, with its anchors asserted
rather than silently skipped.

## Digests of the source candidate

    EXECUTED_CANDIDATE_HEAD=2387550af712290da7a56f9072648022bc4e86a7
    EXECUTED_CANDIDATE_TREE=64a52d868cba7d6367a7423dd353b6437a3bc4c3

The candidate was published and remote-verified before the attributed run; the run was made
on a clean tree at that head.

## Verification result

Every digest above was recomputed from the committed bytes in the working tree:

    FULL_COMMITTED_ARTIFACT_VERIFICATION=PASS   8_OF_8_IDENTICAL

The packet defers this to this file rather than asserting it inline, because the packet's own
digest is one of the eight and a document cannot certify itself.

## Correction to the packet

The first published version of `09_SECTION_20_PACKET.md` stated the new entry controls as
39. The measured value is **28** (entry population 40 -> 68), and 97 + 28 + 11 = 136. The
packet now carries the measured value and a per-file composition table, and all 97 Package A
node identities were checked by name against the current collection: 0 missing.

The digest above is for the corrected packet. The superseded digest
`e1cf6e77...dd9724` refers to a file that no longer exists at this path.

`10_CP03_COORDINATION_PACKET.md` is the single end-to-end CP03 account spanning the accepted
Package A boundary and Package B. The two earlier packets remain in place as their own
attributed records; the coordination packet does not relabel their measurements.
