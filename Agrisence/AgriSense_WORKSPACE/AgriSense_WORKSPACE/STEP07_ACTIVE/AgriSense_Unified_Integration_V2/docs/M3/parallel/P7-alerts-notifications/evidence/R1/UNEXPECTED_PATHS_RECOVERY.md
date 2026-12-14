# Recovery record — unexpected out-of-allowlist paths

**Checkpoint:** CP01-R1 recovery, 2026-12-14 UTC. These exact paths appeared as untracked workspace artifacts; neither was indexed or staged, and both are outside the authorized P7 write roots. They are not part of the candidate or recovery payload. Before removal, their exact bytes and metadata were preserved here.

| Workspace-relative path | Type/mode | Size | SHA-256 | Exact bytes |
|---|---:|---:|---|---|
| `.../STATUS.md` | regular file, `100644` | 3 | `ab5df625bc76dbd4e163bed2dd888df828f90159bb93556525c31821b6541d46` | UTF-8 `...` (`2e2e2e`) |
| `...R1_SOURCE_COVERAGE_MATRIX.md` | regular file, `100644` | 3 | `ab5df625bc76dbd4e163bed2dd888df828f90159bb93556525c31821b6541d46` | UTF-8 `...` (`2e2e2e`) |

The `...` directory contained only `STATUS.md`. Both paths were confirmed untracked by `git status --porcelain=v2`; no owner content beyond the three literal dots was present. The bytes and SHA-256 values are retained above. Only after this record was written and verified were the two accidental files unlinked and the now-empty `...` directory removed. No other path outside the authorized roots was changed.
