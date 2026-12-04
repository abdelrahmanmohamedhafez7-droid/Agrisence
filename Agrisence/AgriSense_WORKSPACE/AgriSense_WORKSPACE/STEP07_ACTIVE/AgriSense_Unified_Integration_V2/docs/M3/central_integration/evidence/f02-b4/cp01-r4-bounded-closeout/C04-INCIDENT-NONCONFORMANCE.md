# C04 — Incident nonconformance record

**Status: RECORDED (additive). No accepted R2/R3 correction is rewritten.**

This record exists because R3 produced a genuine nonconformance: a default
database was created during a verification run. The R3 record already contains
its root cause; this entry adds the R4 view — what it means for the R4
instruments, and what remains unremediated after the R4 closeout.

## Incident identity (unchanged from R3)

| Field | Value |
| --- | --- |
| Preserved bytes | `/home/user/agrisence-incident-store/default-db-20261204T201704Z.sqlite3` |
| Record | `cp01-r3-final-verification/incidents/default-db-occurrence.json` |
| Root cause | bare `pytest` / `--collect-only` without an assigned `AGRISENSE_DB_PATH` creates the default DB |
| Status | bytes preserved verbatim; not published, not relocated, not deleted |

The instruction to preserve rather than delete residue is honoured: the incident
bytes are still on disk exactly as produced.

## What R4 changed about the *class* of occurrence

R4 does not modify the incident record. It removes the standing invitation to
repeat it by making the accepted launcher the only execution path used here, and
by verifying that the launch boundary actually enforces the assignment:

- `A3_POST_GATE_CREATION` proves the DB is created **after** the guard and
  **before** the application import, at `mode 0o600`, at an absent path.
- The parent independently refuses if
  `data/agrisense_state.sqlite3` or any sidecar appears
  (`APPLICATION_DEFAULT_DB_PRESENT`), so a default DB cannot silently accompany
  an otherwise passing run.
- `validate_post_state` refuses symlinked or escaping assignment content.

All four R4 executions and both C02 negative controls ran through this path. No
default database was produced in R4.

## The residual nonconformance — new in R4

R4 measured a second, distinct nonconformance while qualifying C01: an
**attested-but-empty** database is accepted as success.

When a child deletes the assigned DB during the workload, the exit-time
attestation reconnects through `store._connect()` and the file is recreated at
the same inode with `size = 0`. The post-state predicate `state.sqlite3 in
entries` is satisfied by the path, so the run reports `PASS / overall 0`. Full
measurements are in `C01-PROCESS-BOUND-ATTESTATION.md`.

This is recorded as a nonconformance because the instrument is authorized to do
it — the defect is in accepted Central authority, not in this checkpoint's
sources — and because it is the same failure *shape* as the original incident:
a green run whose database does not contain the work it claims.

Declared limits, retained from R2:

- A real SQLite `COMMIT` refusal is distinct from a disk failure and remains
  distinct here; nothing in this record reclassifies one as the other.
- No crash or power-loss durability guarantee is claimed anywhere in R4.

## Not claimed

- Not claimed: that the default-DB class is impossible for other callers. Only
  the R4 execution path was audited.
- Not claimed: that the incident had no other contributing cause. R3's root
  cause is carried forward, not re-derived.
- Not claimed: that the residual gap is acceptable. It is reported as open.
