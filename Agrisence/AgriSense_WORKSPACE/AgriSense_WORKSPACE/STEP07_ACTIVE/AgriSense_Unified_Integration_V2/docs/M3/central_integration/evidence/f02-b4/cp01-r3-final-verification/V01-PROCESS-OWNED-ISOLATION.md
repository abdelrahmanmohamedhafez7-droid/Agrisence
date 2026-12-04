# CP01-R3 — V01 actual process-owned database isolation

**CHECKPOINT** `F02_B4_CP01_R3_FINAL_VERIFICATION`

## 1. Central's finding, accepted

R2's guard assigned `AGRISENSE_DB_PATH` with `os.environ[...]` **inside its own
process**. A child process cannot modify a parent shell's environment, and a
separately launched pytest process does not inherit an assignment made in a
sibling process. Additionally, R2's committed assignment named a
`r2-assignment-*` database while its transcripts named
`/tmp/evidence-assign/state.sqlite3`, so the two records did not demonstrate that
the tested process used the assigned database.

Both objections are correct. R2 did not establish complete isolation from that
disconnected evidence, and the packet should not have implied it did.

## 2. What replaces it

`recovery/r3_launch.py` assigns the environment **in the child** and then reads the
attestation back **from that child**, so the record is produced by the process that
actually executed rather than by a detached script describing it.

Sequence:

1. Fail-closed pre-check — symlink-aware absence of the default database **and**
   its `-wal`/`-shm`/`-journal` sidecars. Present ⇒ refuse to execute, preserve.
2. Fresh private `0o700` run directory under `/tmp` with a fresh dispatch token
   (never reused, never disclosed): database, `PYTHONPYCACHEPREFIX`, `TMPDIR`.
3. Child probe — a separate process that reports **its own** `pid`, `cwd`,
   `AGRISENSE_DB_PATH`, the resolved `api.app._db_path`, whether the store is bound
   to the assignment, and the SQLite PRAGMAs.
4. pytest runs in that same child environment.
5. Absence re-checked after execution; the assigned database's creation is
   recorded as evidence that the child actually used it.

Symlink-aware checks use `os.path.lexists`, so a dangling symlink at the default
path is still treated as present residue and is **never** deleted.

## 3. Measured attestation (surviving runtime)

```text
status                                     EXECUTED
assignment_mode                            0o700
assigned_database                          /tmp/r3-run-*/state.sqlite3
assigned_database_distinct_from_default    true
child pid                                  63962
child cwd                                  <backend root>
child AGRISENSE_DB_PATH == assignment      true
application_db_path                        /tmp/r3-run-*/state.sqlite3
store_bound_to_assignment                  true
default DB absent before collection        true
default DB absent after execution          true
assigned database created by child         true
pytest exit                                0
```

The decisive line is `application_db_path == assigned_database`: the running
application would bind to the exact database the launcher created, and it did
create it.

## 4. Required items and where they are satisfied

| Central requirement | Satisfied by |
|---|---|
| exact independently measured run assignment | `assignment_root`, `run_token_sha256`, fresh per run |
| private fresh process-owned database and cache paths | `0o700` run dir; `PYTHONPYCACHEPREFIX`, `TMPDIR` inside it |
| actual child environment identity | child-reported `pid`, `cwd`, env value |
| correct `AGRISENSE_DB_PATH` | child reports the value and it equals the assignment |
| forbidden misspelled application variable absent | probed explicitly in the child |
| resolved application/store/SQLite PRAGMA identity | `application_db_path`, `store_bound_to_assignment`, `PRAGMA` values |
| symlink-aware default DB and sidecar checks | `os.path.lexists` before and after |
| absence before collection and after execution | recorded both sides |
| actual child process identity and invocation binding | child `pid`, `cwd`, and the full `invocation` vector |
| preserve and fail closed on unexpected default database | `STOPPED_UNEXPECTED_DEFAULT_DATABASE`, residue untouched |

## 5. What is deliberately not done

- No second competing production database guard was introduced. `api/app.py` and
  the in-repository guard are untouched; this is a **lane-local execution helper**
  that supplies the environment the accepted application already understands.
- No residue is deleted on any path.
- R2's loss of the earlier residue through environment loss remains a qualified
  loss of live bytes and is not restated as preservation.

## 6. Note on the A3 composed launcher

Central directs that the accepted Central composed A3 launcher be used for
authoritative execution rather than replacing it. The canonical
`scripts/f02_b3_2_runtime/` materials are used unmodified for the runtime build and
its preflight. This helper supplies only the **database assignment and child
attestation** that the R2 record lacked; it does not substitute for the canonical
build or its preflight gate, both of which still run and must pass.
