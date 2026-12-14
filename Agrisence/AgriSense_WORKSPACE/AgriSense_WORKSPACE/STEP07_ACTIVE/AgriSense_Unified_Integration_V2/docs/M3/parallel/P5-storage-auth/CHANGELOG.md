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

## CP02 entry — targeted CP01 correction (`P5_CP02_AUTHORIZATION_AND_MEMBERSHIP_CORE`, docs-only increment)

**Entry head:** `b4d1a0c6fbc6d946f7c30d6d2e39a6be7f272dd4` (tree `4f9c1c4d…`)
**Tested executable commit (unchanged):** `1f196c7a6ac7d980f8934e506a9821d0319b3702`

Triggered by `CP01_REQUIREMENT_MAPPING = CORRECTION_REQUIRED` (Directive 02 §4).

### Added

- `authority/P5_CONTROL_BASELINE_V1.json` — restored P5-T01..T12 exact titles
  (authoritative), seven requirement dimensions, A6 pins, authorization flags.
- `authority/DIRECTIVE_02.md` — durable Directive 02 operating record.
- `authority/CHECKPOINT_RESUME.md` — resume note.
- `CP01_CORRECTION_REPORT.md` — what was wrong, restored mapping, withdrawn
  claims, JUnit filename reconciliation, unavailable raw receipts.
- `evidence/CP01/07_junit-cp01-harness.alias.txt` — explicit JUnit alias pointer.

### Changed (docs-only; historical evidence not rewritten)

- `REQUIREMENT_MATRIX.json` / `.csv` — restored exact control titles; seven
  separated dimensions per requirement; auxiliary IDs `P5-A01..P5-A07`; `T08`
  and `T12` `EXISTING_VERIFIED` withdrawn to `EXISTING_PARTIAL`; status
  vocabulary drops `EXISTING_VERIFIED`, adds `BOUNDED_CANDIDATE_PARTIAL`.
- `STATUS.md` / `STATUS.json` — correction result recorded; CP02 in progress.
- `evidence/CP01/test-summary.json` — additive `filename_alias` note
  (`junit-cp01-harness.xml` → `07_junit-cp01-harness.xml`); counts unchanged.
- `README.md`, `RECOVERY.md`, `PATH_ALLOWLIST.md`, `HANDOFF_MANIFEST.json`
  refreshed for the correction increment and authority files.

### Withdrawn

- Reconstructed CP01 control titles (non-authoritative).
- `P5-T08` / `P5-T12` `EXISTING_VERIFIED` claims.

### Not changed

- CP01 executable commits `60a9b16d` → `1f196c7a`; executable tree `4d15ae2c`.
- CP01 evidence files 00–17 content (except additive alias note); no shared
  source, config, or other-lane change; no force push or history rewrite.
