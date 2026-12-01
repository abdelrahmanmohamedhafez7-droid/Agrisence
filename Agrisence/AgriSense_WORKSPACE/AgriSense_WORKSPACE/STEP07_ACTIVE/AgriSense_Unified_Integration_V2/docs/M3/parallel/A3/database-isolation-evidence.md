# A3 — Database Isolation Evidence

Required variable: **`AGRISENSE_DB_PATH`** (present, non-empty).
Forbidden variable: **`AGRISENCE_DB_PATH`** (entirely absent, including when empty).
Assignment variable: **`A3_LANE_PROCESS_DIR`** — allocated by the trusted wrapper only.

The baseline constructs its `GreenhouseStore` during import of `api.app` and otherwise
falls back to `data/agrisense_state.sqlite3`. A3 never intentionally creates, opens for
mutation, deletes or modifies that default database; its absence is asserted with
symlink-aware `lstat` before and after every application-capable execution.

---

## 1. The boundary, and what it actually is

```
a3_run.py  (trusted wrapper, trusted process)
   ├─ interpreter + backend identity
   ├─ rejects caller-supplied DB/assignment variables
   ├─ validates the trusted assignment parent-root        (Q3)
   ├─ mkdtemp child of that root → the process assignment
   ├─ sanitised environment (HOME/XDG/caches/TMPDIR/PYTHONPATH/YOLO/CUDA/threads)
   ├─ child: a3_pytest_plugin.py | a3_bootstrap.guarded_main(...)
   │     ├─ installs the import tripwire          ← first A3 statement
   │     ├─ tripwire hits? → PRE_GATE_IMPORT_DETECTED (before anything else)
   │     ├─ a3_db_guard.preimport_gate()          ← stdlib-only, no app import
   │     ├─ application import happens ONLY now
   │     └─ writes the mandatory post-state record (app/store/PRAGMA attestation)
   └─ parent re-reads and re-validates the post-state, independent of the child
         missing / malformed / incomplete / failing → nonzero **even if child = 0**
```

### Q2 — the boundary in R1 (startup suppression, not inspection)

CP01 *inspected* the startup state after ordinary Python startup had already run `site`.
R1 **prevents** startup customisation instead. Every application-capable process —
pytest, driver scripts, the server grandchild and the inference import-order probes — is
started as:

```
python -E -s -S -B a3_launch.py --mode <pytest|script|server> -- …
```

* `-S` — `site` never runs: no `sitecustomize`, no `usercustomize`, no `.pth` processing,
  no site-packages, no user site. Nothing of ours, and nothing injected, executes first.
* `-E` — every `PYTHON*` variable is inert, including `PYTHONPATH` (so an injected
  directory cannot shadow `api`) and `PYTHONSTARTUP`.
* `-B` — no bytecode writes (`PYTHONDONTWRITEBYTECODE` would be ignored under `-E`).
* The wrapper itself refuses to run unsuppressed: `LAUNCH_NOT_SUPPRESSED`, exit 3.

The launcher then initialises the runtime *explicitly*: it asserts the flags, verifies the
venv by canonical path, hashes **every** `.pth` against the pinned byte baseline
(`a3_pth_baseline.json`) before anything may execute it, activates only that verified
directory, constrains `sys.path`, installs the tripwire and runs the gate **before the
backend root is added to `sys.path`** — so application roots are not importable at all
until validation has passed.

Recorded deviation, stated openly: under no-site startup CPython 3.12 does not detect the
virtualenv, so `sys.prefix` is the base runtime (`…/runtime/python312`) rather than the
venv. The launcher derives site-packages explicitly and records both values
(`venv_detected_under_no_site: false`); the same interpreter and the same installed
packages are used. Because `-E` also makes `PYTHONHASHSEED` inert, R1 runs have hash
randomization active (CP01 used seed 0); this is recorded in the launch state.

### Q2 — why this is the real boundary and not a later one

The earliest point an A3 process controls is its own first statement: the pytest
plugin import (before collection) or the wrapper-injected bootstrap preamble. There is
no earlier hook available inside the process, and A3 does not claim one.

What is verified at that point:

* `site.ENABLE_USER_SITE` is `False` (the A3 venv disables user site by construction;
  the wrapper additionally sets `PYTHONNOUSERSITE=1`).
* `sitecustomize` and `usercustomize` are **not** loaded (and their injection through
  `PYTHONPATH` is a tested rejection).
* All visible `.pth` files are enumerated. The stock virtualenv file
  `distutils-precedence.pth` is recorded as a venv baseline; **any other executable
  `.pth`** and **any `.pth` that references an application root** is rejected.
  (This was a real finding: an earlier version of the guard rejected the stock venv
  file and therefore failed closed on every legitimate run. The allow-list is by exact
  filename, and the app-reference check still applies to it.)
* `PYTHONSTARTUP` / `PYTHONHOME` must be unset; `PYTHONPATH` must contain no protected
  destination.
* `sys.modules` must contain **no** application root at gate time, and the tripwire
  (installed first) records any attempted pre-gate import of `api`, `agrisense`,
  `services`, `component_registry`, `controllers`, `rules`, `models`, `config`,
  `data_collection`.

Causal proof, from the control suite:

| Control | Observed |
|---|---|
| `sitecustomize` injected on `PYTHONPATH` | exit 3, `STARTUP_BOUNDARY_UNSAFE` |
| executable `.pth` injected on `PYTHONPATH` | exit 3, `STARTUP_BOUNDARY_UNSAFE` |
| `PYTHONSTARTUP` set | exit 3, `STARTUP_BOUNDARY_UNSAFE` |
| `import api` before the gate | exit 3, `PRE_GATE_IMPORT_DETECTED`, `TRIPWIRE_HITS: ["api"]`, and **no database file created** |

### Q3 — the assignment parent-root itself is validated

Before any child directory is created or used, the parent-root must be: an existing
**real** directory (not a symlink), canonically identical to its own real path, owned
by the executing uid, and private (no group/other bits). Only then is a `mkdtemp`
child created and separately validated (real directory, same uid, `0700`, direct child
of the trusted root, canonical).

| Control | Observed |
|---|---|
| safe root + safe child (positive) | gate `PASS`, `root_check.mode=0o700` |
| root with `0777` | exit 3, `ASSIGNMENT_ROOT_PERMISSIONS_UNSAFE` |
| symlinked root | exit 3, `ASSIGNMENT_ROOT_UNSAFE` |
| root owned by another uid (safe isolated stand-in via `sudo chown` on a temp root) | exit 3, `ASSIGNMENT_ROOT_OWNERSHIP_UNSAFE` |
| missing root | exit 3, `ASSIGNMENT_ROOT_UNSAFE` |
| child directory is a symlink | exit 3, `ASSIGNMENT_UNSET_OR_INVALID` |
| assignment outside the trusted root | exit 3, `ASSIGNMENT_UNSET_OR_INVALID` |
| **sibling** process assignment used as the DB parent | exit 3, `DB_PATH_OUTSIDE_ASSIGNMENT` |

### Q1 — mandatory post-state enforcement (R1 schema)

R1 replaces the optional `payload.get(...)` lookups with a schema the parent re-derives
from the raw fields: `gate_pass is True`, `tripwire_hits == []`, the 11-key `startup`
block with every predicate false-where-required, `.pth` digests re-proven by the child and
matched against the baseline, `startup.launch.verdict == 'SUPPRESSED_OK'` with all three
flags true, and an explicit `mandatory_safety` block reading
`gate=PASS, tripwire=EMPTY, startup=PASS, launch=SUPPRESSED_OK`. Types are checked, the
attestation and the independent parent-side state checks are unchanged, and a plain script
launched through the gate that writes no post-state now gets one written by the launcher
(so it cannot be silently unrecorded while a driver's own richer record stays
authoritative).

The causal controls are listed in `r1-findings-resolution.md` §F02; all yield exit 5 where
a failure is required and 0 only when every predicate holds.

### Q1 — mandatory post-state enforcement (CP01 controls, retained)

| Control | Child status | Post-state | Overall |
|---|---|---|---|
| child exits 0 writing **no** post-state | 0 | `FAIL / POST_STATE_MISSING` | **5** |
| malformed post-state | 0 | `FAIL / POST_STATE_MALFORMED` | **5** |
| incomplete post-state | 0 | `FAIL / POST_STATE_INCOMPLETE` | **5** |
| well-formed but `matches: false` | 0 | `FAIL / APP_STORE_PRAGMA_MISMATCH` | **5** |
| child exits 7 with a valid post-state | 7 | `PASS` | **7** (not rescued) |
| real gate + real attestation + valid post-state | 0 | `PASS` | **0** |

Parent-side independent checks also run on every invocation: the repository default
database **and** its `-wal`/`-shm`/`-journal` sidecars must be absent; the assignment
directory must contain **only** `state.sqlite3` and optional sidecars; no entry may be
a symlink or resolve outside the assignment.

---

## 2. In-process attestation (actual application, not a stub)

For every application-capable run the child records, after importing the real
`api.app`:

```
env_db_path      = $AGRISENSE_DB_PATH
app_db_path      = api.app._db_path
store_db_path    = api.app.store.db_path
pragma_main      = PRAGMA database_list on store._connect()  → main
matches          = all four identical
```

Observed for the full regression run `bbd21358…`:

```
env = app = store = pragma_main = /home/user/agrisence-a3/db-assignments/a3-bbd21358-u5fe2lel/state.sqlite3
matches = true
```

`PRAGMA database_list` returns `[[0, "main", "<that path>"]]` — one database, the
assigned one, no `temp` or attached database.

---

## 3. A/B independent process isolation

Two independent wrapper invocations of the same guarded child:

```
A: /home/user/agrisence-a3/db-assignments/a3-…/state.sqlite3   exit 0
B: /home/user/agrisence-a3/db-assignments/a3-…/state.sqlite3   exit 0
distinct assignment directories, distinct database files
```

No database is ever shared implicitly. Ordinary invocations always receive a fresh,
empty assignment.

---

## 4. What the guard refuses (full partition list, all exercised)

* missing `AGRISENSE_DB_PATH`
* `AGRISENCE_DB_PATH` present — including **present and empty**
* both variables present (conflict)
* relative or non-canonical (`/.`) database path
* missing assignment; assignment not a direct child of the trusted root
* sibling process assignment
* protected destination prefix (`/home/user/.cache/agrisence-*`,
  `/home/user/.agrisence-*`, `/tmp/agrisence-*`)
* any path inside the repository/checkout
* the application default `data/agrisense_state.sqlite3`
* dangling target or sidecar symlinks; pre-existing target or sidecars
* unsafe parent-root (permissions / ownership / symlink / missing)
* symlinked assignment or symlinked parent alias
* startup/import injection (sitecustomize, `.pth`, `PYTHONSTARTUP`, user site)
* pre-gate application import
* app/store/PRAGMA disagreement
* caller-supplied database state at the wrapper
* non-A3 interpreter

---

## 5. The single controlled-restart allowance

Restart verification needs to reopen the *same* disposable database. That is the only
case in which a pre-existing target is accepted, and it is bounded:

1. Only `a3_serve.py` phase 2 sets `A3_CONTROLLED_RESTART=allow-existing-target`.
2. The wrapper **refuses** that variable from a caller (it is in the reserved set), so
   it cannot be injected from outside the trusted boundary.
3. The child gate additionally requires a single-use token at
   `<A3_ROOT>/tmp/restart-tokens/<assignment-name>` whose contents are **exactly this
   database path**; without it the gate returns `CONTROLLED_RESTART_NOT_AUTHORISED`.
4. Even with a valid token, the target and any sidecars must be regular files owned by
   the executing uid (no symlinks), and the assignment directory must contain nothing
   else.
5. The token is deleted immediately after the second phase; the token directory was
   verified empty afterwards.

Ordinary invocations never use this path and still receive a fresh empty assignment.

---

## 6. Default-database and sidecar state

Checked before and after the whole A3 execution (see `evidence/integrity-before.txt`
and `evidence/integrity-after.txt`):

```
ABSENT data/agrisense_state.sqlite3
ABSENT data/agrisense_state.sqlite3-wal
ABSENT data/agrisense_state.sqlite3-shm
ABSENT data/agrisense_state.sqlite3-journal
```

Also verified absent in this sandbox, i.e. A3 shares no writable state with other lanes:
`/home/user/.cache/agrisence-b32`, `/home/user/.cache/agrisence-f02`,
`/home/user/.cache/agrisence-a2`, `/home/user/.cache/agrisense-cp05`,
`/home/user/.agrisence-a2`, `/tmp/agrisence-a2`, `/tmp/agrisence-a2-cp02`.

Where those historical paths are unreachable by construction, A3 evidences the
**isolation boundary** (their absence plus the deny-by-default prefixes) rather than
claiming to have inspected unavailable external fingerprints.
