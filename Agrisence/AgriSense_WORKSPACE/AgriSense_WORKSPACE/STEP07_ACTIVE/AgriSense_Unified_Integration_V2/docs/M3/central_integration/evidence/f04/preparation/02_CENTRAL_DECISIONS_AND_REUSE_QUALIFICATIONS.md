# F04 preparation — Central decisions and reuse qualifications (additive)

Additive to `01_SOURCE_DEPENDENCY_MAP.md`. Nothing above is retracted; this records the
decision Central made and corrects a conflation in the earlier map.

## Decided

`F04_SCHEMA_POSTURE=REFUSE_INCOMPATIBLE_SCHEMA_NO_AUTOMATIC_MIGRATION`

For the first isolated F04 integration checkpoint: fresh, explicitly assigned simulation
ledgers only. F03 already does this (schema v5 refuses an older database rather than
migrating). Any **real** persistent database migration requires separately reviewed backup,
versioned migration, rollback and acceptance authority. This is a design decision and not
permission to implement F04.

## Correction: these are three separate residuals, not one

The earlier map listed "A5/A6 residual reuse" as if it were a single item, and attributed A6
as F02-C worker evidence. It is not. They are distinct, with distinct applicability:

| Residual | What it is | Applies to |
|---|---|---|
| `A5_R1_Q02_REUSABLE_WRAPPER_FAIL_CLOSED_REQUIRED_BEFORE_REUSE` | The reusable wrapper is not
yet fail-closed; reuse is blocked until it is | **F04** (before any reuse of that wrapper) |
| `A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE` | Strict reconciliation is a precondition of
reuse, not an optional step | **F04** integration checkpoint |
| `A4 P12 offline-runner qualification` | The offline runner's own qualification record |
| **G01/G02** — not solved here; it belongs to the deferred general lanes |

A6's worker evidence is the F02-C worker qualification and is preserved as such; it is **not**
the same thing as `A6_INT_01`. Conflating them would let an F04 checkpoint claim A6
reconciliation evidence it never produced.

## What F04 inherits, unchanged

* F01 v3 message authority and its structural validation.
* F02 registry/session authority — F03's connected boundary resolves authority from the
  durable relation and never from a caller-supplied record. F03's local fixture registration
  is **not** general F02 authority; real transport integration must revalidate against F02.
* The F03 connected admitted command/receipt boundary, including:
  the issued wire message persisted as exact canonical bytes plus digest, the dispatch gate
  (binding + current authority before any adapter invocation), and `DOMAIN_OUTCOME_UNKNOWN`
  being non-retryable.
* Durable correlation: `f03_domain_link` intent-before-call, resolution-after-call, and
  `reconcile(resolve_links=...)` bound to the command's deterministic event identity.

## Preserved observation

`ACTUAL_WORKER_ENTRY_REFUSAL=OWNERSHIP_GATE`
`B23_SPECIFIC_NEGATIVE_CAUSE=NOT_ESTABLISHED_BY_THAT_PROBE`

Both stand, unchanged and unreinterpreted.

## Still absent

* An A7 handoff surface, pending independently accepted Gate 2, Gate 3 and qualified
  transport results. No import, no merge, no path dependency on its moving branch.
* Production migration machinery — deliberately refused above rather than stubbed.

F04_EXECUTABLE_CHANGES=0. F04_IMPLEMENTATION=NOT_AUTHORIZED.
