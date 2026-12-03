# F04 correction — standalone startup safety restored

## What was wrong

The candidate at `91ff1cf` moved configuration resolution into `pytest_configure`
for **both** modes. That removed the rejected `__getattr__` deferral, but it also
removed the original standalone import-time protection: in genuine standalone use
the SQLite guard was no longer installed before the application import, and the
environment was no longer validated at the safe boundary.

## What the correction does

`pytest_db_isolation.py` now has two startup paths with distinct boundaries.

**Standalone** — when `AGRISENSE_R4_ISOLATION_ACTIVE` is not `1` — runs at module
import, exactly as the original did:

1. `validate_environment()`
2. `install_sqlite_open_guard(_CONFIG)`
3. import `api.app`
4. `verify_store_binding(...)`
5. `write_isolation_report(...)` (exclusive, `O_EXCL`)

Nothing is deferred. An unsafe standalone configuration aborts during `-p` plugin
loading, before any test module is collected.

**Composed** — when the A3 launcher is present — adopts the launcher's
already-measured configuration, but only after this same process proves, in order:

- `a3_bootstrap._state['gate_passed'] is True` (this process really ran the gate);
- the measured gate report is a complete report with an `A3_DB_GUARD` of `PASS`
  and a `startup` block, not a reduced stub;
- `validate_a3_assignment(pre_import=False)` re-measures the assignment;
- the A3 report exists, is not a symlink, is `A3_ONLY`, belongs to this `pid`/`ppid`,
  carries this `A3_RUN_ID`, names this assignment and attests the audit hook;
- the live store still agrees with the assigned database.

Hook ordering is **verified at run time** in `_verified_hook_order()` rather than
assumed from plugin registration order: `a3_pytest_plugin` must be importable, its
`A3_REUSE_REASON` must already be set (proving its `pytest_configure` has run), and
the Central audit hook must be installed.

If composed authority cannot be established the module **raises**. It does not fall
back into a standalone application import, because importing the application
outside the launcher's guard is the unsafe act the guard exists to prevent.

## Preserved unchanged

- `a3_db_guard.py` git blob `12de0e0131c164354c3cb945f14add7907bc9cb0` — verified
  byte-identical after the edit.
- The exclusive report lifecycle, the grandchild helper origin, and the intended
  subprocess boundary.

## Host-only controls actually executed

These ran on the host interpreter (Python 3.11.2) before any runtime existed.
They exercise the plugin's own control flow; they are **not** a substitute for the
in-runtime isolation nodes, which require the qualified runtime.

| # | Control | Observed |
|---|---|---|
| 1 | Standalone import with no `AGRISENSE_DB_PATH` and no isolation env | exit `1`, `DatabaseIsolationError: AGRISENSE_DB_PATH is required before application import` — raised **at import**, before any application code |
| 2 | Composed requested (`AGRISENSE_R4_ISOLATION_ACTIVE=1`) with no A3 bootstrap | import succeeds with `_STARTUP_STATE is None` (no standalone fallback); `pytest_configure` raises `RuntimeError: composed isolation requested but a3_pytest_plugin is not loaded` |
| 3 | Source-order proof via AST of `_start_standalone` | calls in order `validate_environment` → `install_sqlite_open_guard` → `verify_store_binding` → `write_isolation_report`; import-time standalone branch present |
| 4 | Standalone with a database path but missing assignment/root/report/TMPDIR | exit `1`, fail-closed `DatabaseIsolationError`, no silent acceptance |

`F04_SOURCE_CORRECTION=COMMITTED_UNVERIFIED_IN_RUNTIME` — the seven original
isolation nodes have **not** been re-executed against this source, because the
qualified runtime they require was destroyed by re-provisioning. They run after
reconstruction.
