# G03 - Control crosswalk, dispositions, and the three populations

Checkpoint `A7_R3_FINITE_INTEGRATION_CLOSEOUT`. This is the principal deliverable of the
checkpoint: a disposition for each of the 43 named control ids, the corrected statement about
surviving journals, and three populations stated as exact ids.

Every count below is produced by a script in `harness/`, not typed here:

```
python3 harness/build_control_crosswalk.py   # 43 rows, derived dispositions
python3 harness/build_populations.py         # the three populations and their relations
```

## 1. The 43 uncontracted controls

`development/r3_authoritative_runner_engineering/requirements_and_control_manifest/control_manifest.json` declares **165** controls, of which
**43** declare neither `required_evidence_artifacts` nor `semantics`.

That property has one meaning and it is not `unexecuted`, `unverified` or `waived`: it is that the
control states no machine-checkable evidence contract, so no verifier can judge its PASS. The
dispositions below are derived from surviving records by `build_control_crosswalk.py`; none was
assigned by hand, and the five states are kept apart because collapsing them is how a gap vanishes.

| disposition | count |
| --- | --- |
| `NOT_EXECUTED_IN_SCOPE` | 41 |
| `EXECUTED_NOT_VERIFIED` | 2 |

### The 43 rows

Full records (all 25 fields each) are in `control_crosswalk.json`. The table below is the same
data at a glance; no row is omitted or merged.

| control id | family | disposition | records | verified | node exists |
| --- | --- | --- | --- | --- | --- |
| `A7-T02` | tls_and_mtls_profiles | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-T03` | tls_and_mtls_profiles | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-T04` | tls_and_mtls_profiles | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-T06` | tls_and_mtls_profiles | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-T07` | tls_and_mtls_profiles | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R2-A` | end_to_end_policy | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R2-C` | end_to_end_policy | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R2-E` | end_to_end_policy | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R2-F` | end_to_end_policy | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R2R1-G01` | residual_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R2R1-G02` | evidence_emission | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R2R1-G04` | residual_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R2R2-G02` | field_level_attribution | `EXECUTED_NOT_VERIFIED` | 9 | 0 | yes |
| `A7-R2R2-G04` | field_level_attribution | `EXECUTED_NOT_VERIFIED` | 9 | 0 | yes |
| `A7-R2-B:live` | end_to_end_policy | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R2R1-G03A` | residual_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R2R1-G03B` | residual_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R2R1-G03C` | residual_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R2R1-G04b` | residual_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R2R1-G04c` | evidence_emission | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R2-B:matrix` | end_to_end_policy | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R3R1-G05-LOG` | connected_runner_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R2-D:identity` | end_to_end_policy | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R3R1-G03-ROOT` | connected_runner_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R3R1-G07-BIND` | connected_runner_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R3R1-G07-DENY` | connected_runner_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R2-D:lifecycle` | end_to_end_policy | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R3R1-G04-CASES` | connected_runner_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R3R1-G04-RUNID` | connected_runner_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R1-G01-negative` | process_identity_discrepancy | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R1-G01-positive` | process_identity_discrepancy | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R3R1-G01-PREREQ` | connected_runner_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R3R1-G02-REFUSE` | connected_runner_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R3R1-G05-FAULTS` | connected_runner_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R3R1-G05-SINGLE` | connected_runner_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R3R1-G07-SHARED` | connected_runner_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R3R1-G02-SUBJECT` | connected_runner_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R3R1-G04-COMBINE` | connected_runner_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R3R1-G05-POSTCOND` | connected_runner_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R3R1-G02-ISOLATION` | connected_runner_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R3R1-G02-UNMEASURED` | connected_runner_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R3R1-G05-NULJOURNAL` | connected_runner_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |
| `A7-R3R1-G05-JOURNALDURABLE` | connected_runner_correction | `NOT_EXECUTED_IN_SCOPE` | 0 | 0 | yes |

### Why `NOT_EXECUTED_IN_SCOPE` is the honest disposition for 41 of them

Each of those 41 names a test node that **exists in the suite** and that no surviving evidence run
recorded. They are not missing tests and they are not waived. The manifest declares them without an
evidence contract, so even a run that executed them could not have their PASS judged, and the runs
that survive did not select them.

The two `EXECUTED_NOT_VERIFIED` rows are `A7-R2R2-G02` and `A7-R2R2-G04`. Their PASS records live in
`r2_r2_final_narrow_closure/focused_execution/`, which contains no semantic verifier and no run
summary. A PASS that no verifier accepted is exactly that: recorded, not verified. Records of the
same controls inside the eight `attempt_NN_failed` directories are **not** counted as results - an
attempt the repository records as failed is not a result for the control it carried.

## 2. The claim that no journals survive

**Corrected.** It is false. `N28` survives:

```
development/r3_r2_targeted_final_runner_closure/bounded_readiness/a7cp01-run.7JZe7yyS/boundaries/n28/journal.jsonl
```

`8` records, sha256 `e8df876270a677f0351346214dcf5e05b37de7dc82fc6c9d3b6d0bd37220fc05`. It is committed in the tree, not a
reconstruction, and it contains the boundary's own authority record including the validator and
schema digests it ran under.

In total **395** boundary journals survive:

| area | journals |
| --- | --- |
| `r3_r2_targeted_final_runner_closure` | 280 |
| `r3_authoritative_runner_engineering` | 106 |
| `r2_r2_final_narrow_closure` | 8 |
| `r3_r3_finite_residual_closure` | 1 |

Every one is listed with its size and sha256 in `surviving_journals.json`. The point of enumerating
all of them rather than citing N28 alone is that a single example invites the reading that the
others do not exist.

## 3. Three populations, three questions

None of these is a reduction of another, and in particular the 165-control authority is **not**
reduced by a run that selects fewer controls.

| population | count | established by |
| --- | --- | --- |
| `READINESS` | 56 | the accepted host-only run `development/r3_authoritative_runner_engineering/bounded_readiness/a7cp01-run.g01final` |
| `AUTHORITATIVE` | 165 | the control manifest |
| `RUNNER_ENGINEERING` | 20 | the runner's engineering suite |

All three are distinct: **True**.

* Readiness selects `['tests/test_20_r3_runner_engineering.py', 'tests/test_07_acl_preflight.py']`. Its 56 ids are identical
  to the 56 the semantic verifier adjudicated
  (`agrees_with_each_other`: True).
* 36 readiness controls are outside the runner-engineering
  population, and 0 runner-engineering controls are outside
  readiness: the engineering suite is not a subset of the readiness selection, and stating it as
  ids is what makes that visible.
* 109 controls are required by the authority and
  were **not** selected for host-only readiness. They remain required.

Exact ids for all three, plus the set differences, are in `populations.json`.

## 4. What this gate does not do

* It does not reduce the 165-control authority, and it records no control as nonmandatory.
* It does not claim the 41 `NOT_EXECUTED_IN_SCOPE` controls are satisfied. They are unexecuted in
  the available scope, and the disposition says so.
* It does not transfer host-only results to a qualified runtime.

