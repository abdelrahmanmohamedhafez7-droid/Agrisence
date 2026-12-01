# A2-R1 Database Incident Disposition (R2-A)

**Checkpoint:** A2-CP02-R2 · **Report:** `A2_R1_DB_INCIDENT` · **Date:** 2026-12-01 (UTC)
**Scope:** bounded read-only investigation of the R1-session accidental repository-default
database creation, disclosed by A2 during R1 and ordered re-examined by central review.
**Distinct from the CP01 historical incident** — different date, path, evidence set; CP01
`A2_ENV_002=DOCUMENTED_HISTORICAL_LIMITATION` / `INITIAL_DATABASE_FINGERPRINT=UNAVAILABLE` /
`PREEXISTING_DATABASE_IMPACT=NOT_FULLY_PROVABLE` are unchanged and not reopened.

This investigation ran BEFORE any mutation-capable application execution in R2 (the R2 runtime
is missing — see §9) and used only retained files and the retained session record. No database
was opened for application processing. No deletion, restoration, overwrite, migration, repair,
transfer or repository commit of database contents occurred.

---

## 1. Actual failed/precursor commands (from the retained R1 session record)

The incident occurred during R1 test invocations on 2026-11-30/12-01. Two failure modes were
observed and are recorded here exactly as retained in the session record; the original raw
probe logs were lost in the pause-time `/tmp` wipe (§8), so the session record is the surviving
primary source for the command text:

1. **Multi-line `export` form losing variables** (a previously documented tool quirk — the
   session's own error log already carried the lesson "multi-line `env` drops vars — use full
   `env KEY=VAL ...`"). Affected invocations of the shape:

   ```text
   export HOME=/home/user YOLO_AUTOINSTALL=False
   unset AGRISENCE_DB_PATH || true
   DBDIR=$(mktemp -d /tmp/agrisence-a2-cp02/db-...-XXXXXX)
   export AGRISENSE_DB_PATH="$DBDIR/state.sqlite3"     # intended correct var
   export PYTHONPATH="$B/pytest-plugin:$B"
   /tmp/agrisence-a2/run_a2.sh -m pytest -q tests_disease/test_parallel_s4_f03_inconclusive_partitions.py ...
   ```

   Observed effect: the child process sometimes did NOT receive `AGRISENSE_DB_PATH`, so
   `api/app.py:416` (`os.getenv("AGRISENSE_DB_PATH", <backend>/data/agrisense_state.sqlite3)`)
   resolved to the repository default path and `GreenhouseStore(...)` initialized it.

2. **Variable-name typo `AGRISENCE_DB_PATH` vs `AGRISENSE_DB_PATH`** (one-letter difference:
   AGRI-**CENCE** wrong vs AGRI-**SENSE** correct). Directly observed when the R1 lane-local
   guard rejected a run with the retained session-record message:

   ```text
   DB_GUARD_JSON={..., "failures": ["AGRISENCE_DB_PATH present (value length 54)",
   "AGRISENSE_DB_PATH not set"], "status": "FAIL", "wrong_var_unset": false, ...}
   Exit: DB_GUARD_FAIL: AGRISENCE_DB_PATH present (value length 54); AGRISENCE_DB_PATH not set
   ```

   (That specific failing-guard stdout lived in `/tmp/agrisence-a2-cp02/r1-focused-disease.log`
   before it was overwritten by the subsequent passing run — see §8 for its loss.)

**Causation basis:** NOT inferred from the guard implementation alone. Causation rests on
(a) the session-recorded command text above, (b) the session-recorded guard failure quoting
the wrong variable with the wrong-variable-unset flag false, and (c) R1's controlled culprit
bisect, which showed the default DB appearing only after F03/seams runs (the files that import
`api.app`) and not after runs that never import `api.app`. The bisect's raw probe logs were
also lost in the `/tmp` wipe; the bisect outcome is retained only in the session record.

## 2. Relevant effective environment (incident window)

- Correct variable: `AGRISENSE_DB_PATH` — intended absolute disposable path under
  `/tmp/agrisence-a2-cp02/db-*/state.sqlite3`; ABSENT in the affected child processes.
- Incorrect variable: `AGRISENCE_DB_PATH` — in the typo case SET (observed length 54); must be
  unset (never empty-string-set; the CP02 empty-string failure mode is separately retained in
  `evidence/raw/db-proof.log`, sha `863caaa0d4401ad471ead483531e3078b01bd6e9b00bb6801369eb9ac578560e`).
- Separate valid runtime variable: `AGRISENCE_RUNTIME_ROOT` — not implicated.
- Application import path: `api.app` module import executes
  `_db_path = Path(os.getenv("AGRISENSE_DB_PATH", str(BASE_DIR / "data" / "agrisense_state.sqlite3")))`
  then `store = GreenhouseStore(_db_path, ...)` — with the correct variable absent this
  CREATES/initializes the repository default database. This is the confirmed mechanism of
  `A2_R1_DB_01=CONFIRMED_PREIMPORT_GUARD_DEFECT`: the R1 guard collected failures but imported
  `api.app` first (guard ordering defect), and process env verification alone could not stop
  env-loss-before-execution.

## 3. Chronology (retained evidence)

| Time (UTC, 2026-11-30 → 12-01) | Event | Evidence status |
|---|---|---|
| ~23:01 | CP02 prospective DB proofs A/B (wrong-var empty-string failure preserved, then `env -u` success) | RETAINED: `evidence/raw/db-proof.log` (committed) |
| 23:18 | CP02 evidence commit `c250445`; R1 entry preflight recorded repository default DB **absent** | RETAINED: session record + git history |
| 23:42–23:47 | R1 F03/seams test runs under export-style invocations | raw logs lost (§8) |
| **23:47:13.353** | `data/agrisense_state.sqlite3` FIRST OBSERVED CREATED — 151552 bytes, 13 tables, 0 rows (schema-only fresh store) | session record (ls/stat output); file later destroyed in pause wipe |
| 23:55 | Culprit bisect: default DB created only by F03 and integration-seams runs (both import `api.app`); shelved repeatedly with `mv` | session record; raw probe logs lost |
| 00:00–00:03 | Probe with no env intentionally recreated it (run B); env-form runs; guard caught the `AGRISENCE_` typo | session record; guard-catch stdout lost (overwritten) |
| 00:15–00:19 | Guarded protected-before, final regression, protected-after: DB_GUARD PASS, default DB absent at every check | RETAINED: `r1-integrity-before/after.log`, `r1-full-regression.log` (committed; guard JSON shows `default_db_absent: true`) |
| 00:19–00:26 | Final post-checks: default DB + sidecars absent; evidence published as `85db2d6` | RETAINED: git history + `r1-runtime-identity.log` |
| Pause → 2026-12-01 08:49 | Sandbox reset: `/tmp/agrisence-a2/`, `/tmp/agrisence-a2-cp02/` originals (incl. shelved DBs), `/home/user/.cache/agrisence-a2` wiped; git history reset to baseline | observed at resume preflight |
| 08:49–08:52 | R2 resume: fetched remote `85db2d6`, verified 48 surviving files byte-identical to remote blobs, fast-forward recovery, backup written | session record + this run |

## 4. Correct and incorrect variable states

- **Correct (`AGRISENSE_DB_PATH`):** required SET, absolute, unique disposable directory,
  outside the repository. Was set in all guarded/proof/final runs whose logs are committed
  (guard JSON `db_path_env_set: true`); was ABSENT in the affected incident-window children.
- **Incorrect (`AGRISENCE_DB_PATH`):** must be UNSET (not present, not empty-string-set).
  Was observed SET once (typo case, length 54) and was the cause of that run's guard FAIL;
  was empty-string-set in the CP02 proof attempt (`db-proof.log`, preserved as a failed attempt).

## 5. Affected database, original and shelved locations

- **Affected database:** `<backend>/data/agrisense_state.sqlite3` (repository default path),
  151552 bytes at last observation; sidecars `-wal`/`-shm`/`-journal` were NEVER observed
  present at any check.
- **Original location:** `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/data/agrisense_state.sqlite3`.
- **Shelving operations (non-destructive `mv`, performed in-session):**
  `mv data/agrisense_state.sqlite3 /tmp/agrisence-a2-cp02/accidental-default-db-2347.sqlite3`
  → later re-shelved as `shelved-<epoch>.sqlite3`, `accidental-default-db-final.sqlite3`,
  `accidental-db-<epoch>.sqlite3` across the bisect cycles (each move followed a re-creation).
- **Exact shelved location (final):** `/tmp/agrisence-a2-cp02/accidental-db-<epoch>.sqlite3`
  (and earlier variants in the same directory) — **all destroyed by the pause-time `/tmp` wipe.**

## 6. Fingerprints

- Byte length: **151552** (retained from session `ls`/`stat` output; consistent at every
  observation).
- SHA-256: **UNAVAILABLE — never computed before the pause.** The shelved bytes are gone
  (§8); no hash may be invented. Recorded as an explicit evidence gap.

## 7. Was the database demonstrably newly generated? Pre-existing data risk?

- **Newly generated: YES, within observation.** The path was recorded absent at CP02 preflight
  AND at R1 entry; the file appeared at 23:47:13 with a fresh schema, 13 tables, and **0 rows**
  in every table (schema-only initialization, no data written at any observation).
- **Could potentially pre-existing owner data have been affected?** Within every observation
  window of this workspace, no file existed at the default path before the incident, and the
  incident file contained zero rows — so no pre-existing data at THAT path was observed to be
  modified. However the permanent historical limitation stands and is not reopened:
  `INITIAL_DATABASE_FINGERPRINT=UNAVAILABLE`, `PREEXISTING_DATABASE_IMPACT=NOT_FULLY_PROVABLE`
  (no fingerprint of any historical default database was ever capturable; other paths were
  never inspected beyond the default location).

## 8. Exact unavailable evidence (retrieval outcome at resume)

Retrieval was attempted by directory inventory on 2026-12-01 08:49–08:55 UTC. **Outcome: the
following do not exist anywhere under `/home/user` or `/tmp` (find over both trees):**

1. Shelved incident database files (all variants) — bytes and SHA-256 unrecoverable.
2. `/tmp/agrisence-a2-cp02/` original contents: `f04-run1/2/3.log`, `envform-check.log`,
   `culprit-*.log`, `s4-r1-focused.log`, `db-*.log` probe outputs, the overwritten
   guard-catch `r1-focused-disease.log` (pre-pass version), DBDIR probe directories.
3. `/tmp/agrisence-a2/run_a2.sh` (launcher, recorded sha
   `2a3517dc3a83304d0db5552134af5225d61b22a847156a47c96208f798397bca`) — gone; not recreated.
4. CP01 archives `AGRISENSE_A2_CP01_R2_R2_EVIDENCE.zip` (50812 B,
   `439e71a38b1d0bb685d6f5529c27ac9f3a69568afbc954df9a79a8f53fdb2f7f`) and
   `AGRISENSE_A2_CP01_EVIDENCE_FINALIZATION_SUPPLEMENT.zip` (19499 B,
   `0033778ecf0a45828b3302eafb1c4df5e78c0d1183c63125c280d14577aeba67`) — local copies gone;
   independently verified transferred copies exist outside the Arena runtime; NOT recreated,
   NOT retransmitted (per standing CP01 rule).
5. Runtime `/home/user/.cache/agrisence-a2/` (venv, freeze file, deps, pytest-plugin) and
   `/home/user/.agrisence-a2/` — gone (see §9).

**Retained equivalents:** all committed evidence under `docs/M3/parallel/A2/evidence/**`
(20 raw files + 2 JUnit + manifests), git history `d469dc0 → c250445 → 9988760 → 85db2d6`,
the R1 session record (this document's chronology), and the recovery backup of the 48
byte-identical workspace files at `/tmp/agrisence-a2-cp02/r2-recovery-backup/`.

## 9. Current protected-data risk and runtime status

- **Current protected-data risk: NONE observed.** Repository default database and sidecars are
  ABSENT as of the R2 resume preflight (verified); `data/` contains only `.gitkeep` and
  `AGRIDATA.xlsx` (protected workbook, untouched, sha recorded in the scientific manifest set
  where applicable). No process is running. No destructive mechanism is active. The shelved
  incident database no longer exists anywhere — nothing can be mutated, restored or transferred.
- **Runtime status:** `A2_R1_RUNTIME=MISSING_AFTER_PAUSE` — `/home/user/.cache/agrisence-a2`
  (Python 3.12.12 venv, freeze `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`,
  native deps, pytest-plugin), `/tmp/agrisence-a2/run_a2.sh`, and `/home/user/.agrisence-a2`
  are all gone. Per §17 of the R2 instruction this report stops affected execution; no rebuild
  or reinstall without separate authorization. The R1 guard-defect fix (R2-B) and F03
  correction (R2-C) require the runtime and are blocked pending that authorization.

## 10. Disposition

```text
A2_R1_DB_INCIDENT=DOCUMENTED_READ_ONLY_DISPOSITION_COMPLETE
INCIDENT_CAUSATION=ENV_LOSS_AND_VAR_TYPO_BEFORE_API_APP_IMPORT_VIA_DEFAULT_PATH
                   (session record + guard failure + controlled bisect; raw probe logs lost)
HISTORICAL_DATABASE_IMPACT=NOT_FULLY_PROVABLE (ENV-002 unchanged; no pre-existing data
                   observed at the default path in any window; incident file was
                   newly generated schema-only, 0 rows)
CURRENT_PROTECTED_DATA_RISK=NONE (default DB absent; shelved bytes destroyed in pause wipe;
                   no running process; no restoration attempted)
SHELVED_DATABASE_PRESERVATION=DESTROYED_BY_PAUSE_TMP_WIPE (bytes gone; sha never computed;
                   no recreation)
UNAVAILABLE_INCIDENT_EVIDENCE=shelved DB bytes+sha; original /tmp probe/guard logs;
                   launcher; CP01 local archive copies; runtime (all listed in §8)
```
