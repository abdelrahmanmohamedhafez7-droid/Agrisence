# A7 R3 — Gate 1 Finite Semantic Closeout

Checkpoint: `A7_R3_DELIVERABLE_GATED_SOURCE_CLOSURE`
Gate: 1 — `MANDATORY_CONTRACT_IMPLEMENTATION`
Status: **corrections F01–F06 applied to the real generator and the consumed manifest**

Gate 1 itself was accepted earlier at 43/43. This bundle records the closeout of six
defects that a review of that acceptance found: the acceptance was correct for the
contracts it measured, and these six were what it did not measure. Every correction
landed in the generator (`r3_control_manifest.py`) and the consumed manifest, not in a
crosswalk beside them.

`TOTAL` is unchanged at 165. Nothing was removed, downgraded, reclassified, made
optional, or given an approximate dependency. No control's required evidence was
relaxed.

## Corrections

| # | Defect | Correction |
|---|---|---|
| F01 | A contract could be satisfied by a record that merely *existed*; the operator string was matched loosely, so a substituted value passed. | Typed, strict matching with `case_substitution_detected`; the spelling in the record must be the spelling the contract names. |
| F02 | A matched duration was accepted regardless of whether it had expired, and a negative observation was accepted without the sign being checked. | `expiry_qualification_preserved` and `exit_is_strictly_nonzero_integer`, plus `observed_minimum`. A–E audited the prose rules down from 3 to 0 and the unenforced rules from 7 to 0. |
| F03 | The verifier could be made to accept a hostile record. | Proven by hostile mutation, not by inspection: the real emitting test was run and 10 hostile variants were all refused through `verify_controls`. |
| F04 | Evidence was checked for shape rather than attributed to the control that must have produced it. | B: T04/T06/T07 pinned to their exact OpenSSL diagnostics, each forbidding the others'. C: all 43 contracts declare `EXTERNAL_ARTIFACT_REQUIRED` (8) or `STRUCTURED_RECORD_SUFFICIENT` (36); unreviewed 0. |
| F05 | Rules were stated in prose that nothing enforced. | Enforced in `r3_verify`, with the contract-level rules mirrored in `r3_g1_contract_controls`. |
| F06 | What a run executed was decided by pytest collection at run time, so the identity of the executed node was not fixed in advance. | Dispatch bound to the exact committed selectors (node + parameter case) per mode, with refusal on disagreement. |

## F06: what runs is now a committed decision

Seven commitments must be derivable and must agree. `ACTUAL_COLLECTION` is the
exception and is treated as one: it is a post-dispatch *measurement*, so it is recorded
as `NOT_MEASURED_HERE` and never asserted as computed agreement. Dispatch success is
not a measurement of what was collected.

```
mode            AGREEMENT  selectors  modules  expected  shared  dedupe
host-only       True             56        2        56       0       0
readiness       True             99        7        99       0       0
authoritative   True            165       21       165       0       0
```

Refusal code when the selector specification and the dispatch differ:
`SELECTOR_POPULATION_DISAGREEMENT`, reported with the three commitments it compares.

Two defects were found while measuring this and are recorded because they were real:

- `authoritative` selected **99** controls because it was fed the legacy 7-module
  `RUNTIME_POPULATION`. A hand-written population tuple is a population defect, not a
  cosmetic one. It now derives every module from the manifest.
- The host-only branch computed its population through a different route than the
  execution branch, so one mode could mean two things depending on which branch ran.

## F04-B: attribution is the specific diagnostic, not the presence of a failure

Taken from the surviving real broker records, not invented:

```
A7-T06  error:0A0000C7:SSL routines::peer did not return a certificate
A7-T07  error:0A000086:SSL routines::certificate verify failed
A7-T04  error:0A00010B:SSL routines::wrong version number
```

Each contract now forbids the other two controls' diagnostics, so a swapped
attribution cannot satisfy either contract.

## F04-C: enforcement proved by substitution

The first trials refused — but on a later stage, while the evidence check contributed
nothing. `_lookup` split observed keys on `.` unconditionally, so the literal key
`cases.current_live` was unreachable and every artifact check silently passed. It now
tries the longest literal key first. After that fix:

```
NO ARTIFACT    -> MISSING_REQUIRED_EVIDENCE
EMPTY JOURNAL  -> EVIDENCE_CONTENT_UNSATISFIED
WRONG RECORDS  -> EVIDENCE_CONTENT_UNSATISFIED
```

One reason each. A refusal for the right reason and a refusal for the wrong reason are
indistinguishable if only `not verdict.ok` is checked, so these were read by code.

## Regression status

All measured from a clean tree, after committing, so that `DIRTY_TRACKED_SOURCE` cannot
stand in for a behavioural pass:

| Suite | Result |
|---|---|
| `r3_g1_contract_controls` | 86/86, 43 contracts checked |
| `r3_r4_s05_controls` | 8/8 |
| `r3_r3_d_controls` | 8/8 |
| `tests/test_20_r3_runner_engineering.py` | 55 passed |

Three of these failed after the F04/F06 edits and were corrected because the controls
themselves asserted the defect:

- `S05-4` required `readiness == authoritative == declared`. Readiness is the bounded
  path; requiring it to select every declared module asserted the dispatch bug. It also
  compared sorted lists with `<`, which is lexicographic, not a subset test.
- `D1-SHARED_POPULATION_SPECIFICATION` and `D1-RUNTIME_POPULATION_IS_LEGACY` looked for
  the retired `population_for(args.mode` call site instead of the selector route that
  replaced it.
- `D1-EMPTY_POPULATION_REFUSED` accepts either named refusal, because the authoritative
  mode is manifest-derived and refuses an unreadable manifest under its own reason.

No contract was changed to satisfy a test, and no control was weakened to obtain a pass.

## Manifest identity

```
control_count                 165
test_node_count               165
controls_without_contract       0
manifest_sha256  7545b5aec350f8ae33fd6212ff6b11aa50e0ecf0baba5e4e89241d1898d2610b
committed == generated       true

semantic_contract_strength   LEGACY_TABLE 101
                             PREDICATE_AND_OBSERVATION 43
                             DERIVED_OBSERVATION 21

evidence_applicability       EXTERNAL_ARTIFACT_REQUIRED 8
                             STRUCTURED_RECORD_SUFFICIENT 36
                             NOT_REVIEWED_HERE 121
```

`NOT_REVIEWED_HERE` is the 121 controls outside the 43 contract-bearing set. It is
recorded as a state, not as a pass.

## What this bundle does not claim

- TLS and broker controls were **not** executed. The runtime is OpenSSL 3.0.20, not the
  qualified 3.0.22, and mosquitto is absent. The F04-B diagnostics above come from
  surviving records of earlier real runs; they were not re-derived by a transport
  experiment this checkpoint, and none was repeated.
- `ACTUAL_COLLECTION` is not measured. Nothing here should be read as evidence of what
  a run collected.
- Cases are reported in both figures: 165 controls and 20 bare nodes, with definitions
  as previously recorded. No aggregate padding.

## Artifacts

- `contract_falsifiability_controls.json` — 86/86 over 43 contracts
- `MANIFEST_AND_SELECTOR_IDENTITY.json` — the seven commitments per mode
- `r3_r4_s05_controls.json` — 8/8
- `r3_r3_d_controls.json` — 8/8
