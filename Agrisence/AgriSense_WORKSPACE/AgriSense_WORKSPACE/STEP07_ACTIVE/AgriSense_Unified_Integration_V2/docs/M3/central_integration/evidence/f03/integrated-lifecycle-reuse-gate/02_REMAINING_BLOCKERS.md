# Remaining blockers and bound of this gate

## What this gate establishes

The accepted F03 components now operate through ONE supported simulation lifecycle boundary on
a normal command-consuming path: submit → claim → reserve → dispatch → accepted service effect,
for both `pump_run` and `pump_stop`, over an ownership-verified ledger, with a durable
preparation identity per service operation.

## What remains PENDING (not defects in this gate)

1. **Full connected lifecycle — PENDING.** This gate bounds one lifecycle boundary in
   simulation. It does not establish device transport, restart recovery across the full
   boundary set, or operation beyond the simulation adapter.
2. **Qualified runtime — ABSENT.** All results here are from the development runtime
   (CPython 3.11.2 / SQLite 3.40.1). Nothing is labelled qualified. The canonical runtime
   (CPython 3.12.12 / SQLite 3.50.4) is not present in this sandbox, so the named A06 runtime
   control SKIPPED by design and is reported as a skip, never a pass.
3. **F04 — NOT authorized.** No F04 work was performed. F04's standing obligations (R3 real
   F02 authority, A5 wrapper fail-closed, A6 strict reconciliation, immutable A7 handoff)
   remain untouched obligations; A4 P12 belongs to later general lanes.
4. **Protected service change — none required.** No blocker of the form "cannot be supported
   without a protected service change" was encountered. Every guard was implemented in F03's
   own modules; `services/` and the accepted F01/F02 sources are unchanged.

## Explicit non-claims

- No protection against privileged or non-cooperating writers.
- No claim that cancellation returns volume to available budget.
- No physical delivery is inferred from uncertain volume.
- No periodic reaper, no deletion, no threshold invented for residue eligibility.
- The isolated fixture path remains isolated and carries no connected capability.

## Disclosed historical conditions (not re-run, not restated)

- 2007 pre-existing collection failures elsewhere in the repository remain as previously
  disclosed. A broad `-k f02` collection shows 78 historical collection errors in unrelated
  files; these are **collection errors counted separately**, not test failures, and the F02
  dependency subset was executed by explicit file list as before.
- Historical JUnit/evidence for prior checkpoints was not modified; the population growth is
  recorded additively in `node_id_conservation.txt`.
