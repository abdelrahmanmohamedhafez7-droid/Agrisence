# P5 — CHANGELOG

## CP01 — `P5_CP01_SOURCE_AND_CONTRACT_INVENTORY` (bounded synthetic-only)

**Entry:** `parallel/p5-g01-storage-auth` @ `3649cc69e16ecd49d80ca08a0bf806738a1f888f`
**Tested executable commit:** `1f196c7a6ac7d980f8934e506a9821d0319b3702` (tree `4d15ae2c2a83c8b6ead77a16c93fca7e1e8fe415`)

### Executable commits (local, execution branch)

1. `60a9b16d50a97a115a59bf569219d7dcaa09caeb` (tree `6794a3fb6d10ef7cf489187bc990fe7b4e5925a3`) —
   first executable candidate: CP01 harness package + tests.
2. `1f196c7a6ac7d980f8934e506a9821d0319b3702` (tree `4d15ae2c2a83c8b6ead77a16c93fca7e1e8fe415`) —
   resolve git root for causal subject extraction (adds `_git_root` in `run_cp01.py` and the
   test's `git rev-parse --show-toplevel`). **This is the final tested executable commit.**

### Added — harness (`scripts/parallel/p5_storage_auth/`)

- `__init__.py` — package docstring (bounded synthetic-only harness).
- `cp01_fixture.py` — private `/tmp` sandbox builder through accepted primitives + `logical_state_digest`.
- `cp01_f02_authority.py` — positive, 9 denial cases, bounded revocation observation.
- `cp01_f03_admission.py` — positive, 8 denial cases, ledger digest.
- `cp01_causal.py` — disposable `/tmp` mutant causal control (mutant never committed).
- `run_cp01.py` — CLI runner (`--repo-root/--output/--skip-causal`).

### Added — tests (`tests/parallel/p5_storage_auth/`)

- `conftest.py`, `test_cp01_f02_authority.py`, `test_cp01_f03_admission.py`,
  `test_cp01_causal_control.py`.

### Results

- Harness: **23 collected / 23 passed** (`evidence/CP01/06_test-results.txt`).
- Runner: `ok=true`; F02 denials 9/9; F03 denials 8/8; causal pristine YES / mutant NO / rebuilt YES.

### Added — packet documents (`docs/M3/parallel/P5-storage-auth/`)

- `STATUS.md`, `STATUS.json`
- `GOVERNING_SOURCE_INVENTORY.md`
- `SOURCE_INVENTORY.md`
- `REQUIREMENT_MATRIX.json`, `REQUIREMENT_MATRIX.csv`
- `INTERFACE_REGISTER.md` (`p5-interface-register/0.1.0-draft`, lane-reviewed draft only)
- `P2_DISCREPANCY_REGISTER.md`
- `PATH_ALLOWLIST.md`
- `PATCH_PROPOSALS.md` (unapplied only)
- `HANDOFF_MANIFEST.json`
- `CHANGELOG.md`, `README.md`, `RECOVERY.md`
- `evidence/CP01/**` (evidence files 00–14, junit XMLs, sanitized logical outputs, causal record)

### Not changed

- No file outside the P5 allowlist was modified. No shared source, migration, conftest, CI or
  dependency change. No production authn/authz or identity store. No merge/force-push.
- A6, A5, `A6_INT_01`, and historical A6_INT_01 residuals are untouched.

### Known limitations / disclosures

- The verbatim Directive 01 text was not persisted; `P5-T01..T12` titles/obligations in
  `REQUIREMENT_MATRIX` are a reconstruction grounded in source (only P5-T01 and P5-T05 are quoted
  verbatim by name in the harness). See `REQUIREMENT_MATRIX.json` `provenance_note`.
- Development runtime is Debian 12 / CPython 3.11.2 / SQLite 3.40.1 / OpenSSL 3.0.20 in a
  disposable `/tmp/p5venv`; it is **not** the historical P1 qualified runtime and not claimed as such.
