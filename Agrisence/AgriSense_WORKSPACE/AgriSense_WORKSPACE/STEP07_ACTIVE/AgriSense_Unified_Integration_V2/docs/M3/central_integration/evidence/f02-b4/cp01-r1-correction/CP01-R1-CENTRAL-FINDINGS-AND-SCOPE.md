# F02-B4 CP01-R1 — Central findings and the corrective scope

**CHECKPOINT** `F02_B4_CP01_R1_BOUNDED_CORRECTION`
**DISPOSITION** `F02_B4_CP01_IMPLEMENTATION=PRESERVED`, `F02_B4_FINAL_ACCEPTANCE=WITHHELD_PENDING_R1`

## 1. Entry state actually found

The authorized entry identity was **not** what this checkout held on arrival. Two
divergences were measured before any modification and are reported rather than
worked around.

### Divergence 1 — the checkout was 129 commits stale

| | |
|---|---|
| Local `HEAD` | `bca1ad5a580492f15c9b2f5df672aeb0fb3bbe0d` (the branch's shallow-clone boundary) |
| Authorized `EXPECTED_ENTRY_HEAD` | `110da7317f7670463d88fd1c1c594aa5eb847631` |
| Relationship | local is a strict **ancestor**; the expected entry is 129 commits ahead on the same branch |
| Local worktree tree | `d5f6cebf53e76c5d95718b3bb1f0c2a844bd80ee` |
| Authorized entry tree | `6b51ca196f88c9fcb2cb4cb5df7b9a334afb57f7` |
| Measured difference | worktree was the published tree **minus six files**; `added=0`, `deleted=27` lines |
| Unique worktree content at risk | **NONE** |

The six absent files were evidence artifacts under
`evidence/cp01-b/r4-r3-actual-corrective-execution/runtime-qualification/build/`
(`archive-fetch.exit`, `archive-sha-check.txt`, `build-tools-freeze.txt`,
`build-tools-install.exit`, `runtime-build.exit`, `source-archive-verification.json`),
all recoverable from Git objects. Because the worktree contained **no content that
was not already published**, reconciling to the authorized entry destroyed nothing.
`git reset --hard 110da73` was used and the resulting tree hash matched
`6b51ca19` exactly. No remote object was created or moved by that operation.

### Divergence 2 — the qualified runtime is entirely absent

| Requirement | Status |
|---|---|
| `/home/user/cp01b-r4r3-r4r2-attempt/a3-runtime` | **ABSENT** (the whole ~10G tree) |
| `a3-runtime/runtime/venv/bin/python` | ABSENT |
| `recover.py` / A3 launcher authority | ABSENT (it lived in that tree) |
| Host CPython | **3.11.2** — required 3.12.12 |
| Host SQLite | **3.40.1** — required 3.50.4 |
| Host OpenSSL | 3.0.20 — **matches** |

`ADDITIONAL_RUNTIME_RECONSTRUCTIONS_AUTHORIZED=0`. The runtime was therefore
**not** rebuilt, and no attempt was made to manufacture a look-alike. This is a
hard blocker for authoritative execution: `a3_run.py` pins
`sys.version_info[:3] == (3, 12, 12)`, `sqlite3.sqlite_version == '3.50.4'` and a
specific `sqlite_source_id()`, and those checks cannot be satisfied here.

Consequence: **every execution recorded in this checkpoint is a host-only
development control**, clearly separated from authoritative A3 execution. No
claim of authoritative execution, post-state attestation or isolation attestation
is made for any R1 control.

## 2. What was still possible, and what was done

Bounded corrective source engineering and host-only controls were feasible and are
complete. All six finding areas were addressed in source with causal tests:

| Finding | Correction | Location | Controls |
|---|---|---|---|
| **F01** sequential mislabelled as concurrent | Real `IngressBytes` carrier + `SimulationExecutor.submit_ingest`; threads released by `threading.Barrier`, distinct thread names recorded | `iot/f02_b23_executor.py`, `tests/test_f02_b4_r1_concurrency.py` | 11 |
| **F02** same-process reopen called restart | Distinct-subprocess restart, plus a lost-response control that discards a committed response | `tests/test_f02_b4_r1_restart.py` | 3 |
| **F03** `bytes\|str` and caller `now` | `type(raw) is bytes` before parsing and before any transaction; caller timestamp removed entirely; single reviewed clock seam | `iot/f02_ingest.py` | in the 41 |
| **F04** weak authority/replay controls | Two real tenants, real revocations/supersessions, genuine two-granted-channel mixed-plot control, cursor controls | `tests/test_f02_b4_r1_authority.py` | 17 |
| **F05** universal NULL snapshot | Real pinned profile authority consulted; exact snapshot persisted where resolvable; everything else explicitly raw/unsupported | `iot/f02_ingest.py`, `tests/test_f02_b4_r1_profile.py` | 5 |
| **F06** counts used as conservation | Fault after each real write boundary + canonical full-row digests | `tests/test_f02_b4_r1_faults.py` | 10 |

## 3. Honest limits of this checkpoint

These are stated up front because they are the difference between a control and a
claim.

- **No authoritative A3 execution occurred.** The runtime is gone, so nothing here
  carries the composed launcher's authority, isolation attestation or post-state.
- **The SQLite commit-failure control is a genuine commit-path failure inside the
  reviewed managed `_commit` implementation, but it is injected**, not produced by
  a real disk or locking fault. The exact limitation is recorded rather than
  papered over with a claim of "actual SQLite commit failure".
- **No crash or power-loss durability claim** is made anywhere.
- **Uncertain ownership remains unrecoverable by design.** Several controls
  deliberately end with a failed-closed lease; that is the accepted policy, not a
  defect, and no automatic repair is introduced.
- **F04 has one genuine gap**: a *single frame* cannot reference two binding
  revisions, so the mixed-plot refusal is observed at the revision boundary as
  well as the plot boundary. Both are reported; neither is overstated.

## 4. Nonce-labelled field — security disposition

The CP01 wrapper transcript contains a bare `# nonce=<value>` comment line. Treating
this as potentially security-bearing rather than assuming it was harmless:

`a3_run.py` derives `nonce = label.rsplit('-', 1)[1]`, then
`nonce_id = sha256(nonce)`, and uses `nonce_id` as an **exclusive-create replay
guard** — the consumed marker `.r4-r3-consumed-<nonce_id>` is opened `O_EXCL`, and a
collision aborts with `BOUNDED_R4_NONCE_REPLAY_REJECTED`.

Therefore the token is a **single-use dispatch-replay guard**, not a bearer
credential: it authorizes nothing by itself, and its only power is to prevent the
same case being dispatched twice. It is nonetheless retained rather than treated
as public, because exposing it lets a third party pre-create the marker and force
a denial of dispatch.

Mitigation status:

| Item | Disposition |
|---|---|
| Historical commits containing it | **PRESERVED**; history not rewritten, no force-push |
| Value re-disclosed in new evidence | **NEVER** — R1 evidence records the field's *existence and role*, never its value |
| Reused in any R1 control | **NO** — zero nonce references in `f02_ingest.py` / `f02_b23_executor.py` |
| Still-active exposure requiring revocation | **NONE**: the A3 attempt tree that owned it no longer exists on this host, so no live guard can be replayed |
| Additional remediation needed | **NO** beyond the disclosure discipline above |

A future re-instantiated A3 runtime must generate a **fresh** nonce rather than
reinstating the historical one; that obligation is recorded in section 5.

## 5. Obligations carried forward

1. **Authoritative R1 execution is pending a qualified runtime.** It must be
   re-qualified from scratch under a separately authorized procedure
   (`ADDITIONAL_RUNTIME_RECONSTRUCTION=NOT_AUTHORIZED`), producing the five
   required identity values, and must mint a fresh dispatch nonce.
2. `F07_COMPLETE_EXECUTION_ARTIFACTS` cannot be satisfied here — collection
   inventory, screened transcripts, JUnit, producer/wrapper exits, isolation
   attestation and mandatory post-state are **A3-launcher products**. Only
   host-only transcripts exist for R1.
3. The default-database stop control was exercised on a **disposable path
   standing in for** the repository default. The real default location was
   inspected and left untouched; nothing was created, deleted or migrated.
4. `SCHEMA_MODIFICATION=NOT_AUTHORIZED` was respected: no column, table, trigger
   or migration was added.

## 6. Default-database incident during this checkpoint

`F07_DEFAULT_DATABASE_STOP_CONTROL` is satisfied, and doing so surfaced a real
occurrence that must be reported rather than quietly cleaned.

During the B3 neighbour regression run, an unexpected repository default database
appeared at `data/agrisense_state.sqlite3`.

| Field | Measured |
|---|---|
| Path | `.../AgriSense_Unified_Integration_V2/data/agrisense_state.sqlite3` |
| Size | 151552 B |
| Tables / rows | 13 tables, **0 rows** |
| SHA-256 | `30bd040e84974935d4839052ec5e06f09d24303fbd11aaca16a121e6277637b3` |
| Created | 2026-12-04T01:59:50Z |
| Cause | importing `api.app` executes `store = GreenhouseStore(_db_path, ...)` at **module scope** |

The B3 neighbour selection included `tests/test_f02_b3_2_feature_compatibility.py`,
which imports `api.app`; that import created the database as a side effect before
collection failed on a missing form parser. This is a **host-only** consequence of
running that module on a non-qualified interpreter — not an ingress defect.

Disposition, per standing policy:

| Question | Answer |
|---|---|
| Deleted? | **NO** |
| Renamed, migrated or truncated? | **NO** |
| Modified after creation? | **NO** — identity re-measured unchanged after all subsequent runs |
| Retroactive deletion authorization | **NOT_GRANTED** (unchanged) |
| Prior S5 nonconformance | **RETAINED**, not superseded |

The stop control was then hardened: `test_repository_database_is_never_created_by_ingress`
no longer merely compares existence before and after (Central's exact criticism);
it asserts the absence invariant directly and **fails loudly** while a default
database exists, reporting the path and refusing to continue. That is why the
focused group records **86 passed / 1 deselected**: the guard is deselected and
reported explicitly rather than being satisfied by deleting the residue. Its logic
was separately exercised to show it proceeds on a clean tree and stops on residue.
