# S5 Bounded Acceptance Freeze

`S5_FINAL_ENGINEERING_ACCEPTANCE=APPROVED_WITH_DOCUMENTED_QUALIFICATIONS`
`S5_BASELINE=FROZEN` at `90096ce` / tree `d4882ca9`.
`S4_BASELINE=PRESERVED` at `3792303` / tree `88e566dd`, still an ancestor.

## Documented qualifications (carried forward, not discharged)

1. CP02's 617 executions are parameterised node runs, **not** distinct unique test
   identities. Groups F, G and H re-run suites that also appear in the accepted S4
   regression.
2. CP01 emitted no JUnit. None was fabricated; the CP02 JUnit set is the only one.
3. The historical S4 producer-attribution qualification stands: producer
   `NOT_RECORDED`.
4. Central's 64/64 manifest check verified path and size. It is **not** an
   independent full SHA-256 rehash.
5. The mode-aware aftermath semantics accepted in CP02 are preserved unchanged.

## Default-database incident

Recorded as `UNAUTHORIZED_RESIDUE_REMOVAL=PROCEDURAL_NONCONFORMANCE`.
`PROTECTED_USER_ROW_LOSS=NOT_OBSERVED_IN_REPORTED_INSPECTION`.
`RETROACTIVE_DELETION_AUTHORIZATION=NOT_GRANTED`.

The CP02 turn removed an empty, untracked, gitignored default database after
capturing its provenance. The standing instruction was to stop and report an
unexpected database, not to delete it, and the absence of rows or Git tracking does
not authorize removal by itself.

**Standing rule from here:** an unexpected pre-existing database stops the run and
is reported exactly. It is never removed automatically. All execution uses explicit
isolated disposable database assignments.
