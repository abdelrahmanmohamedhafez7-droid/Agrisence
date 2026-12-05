# A7 Gate 1 — Connected Integration Micro-Closeout

Checkpoint: `A7_GATE_1_CONNECTED_MICRO_CLOSEOUT`
Scope executed: M01–M06 plus one connected deterministic acceptance witness.

Gate 1 was previously accepted on 43 contracts. Central accepted that source progress and
identified the remaining defects as *connected integration contradictions* — components that
were individually correct and did not fit together. This checkpoint therefore measured through
the normal entrypoint, not through helpers.

## Entry and recovery

The prior workspace did not survive. `/home/user/a7r6` and `/tmp/a7env` were both absent, and
the surviving `/home/user/Agrisence` checkout held only the immutable baseline `d57dfd05` with
one untracked directory that predates this increment (it contains no `r3_*` modules at all and
is an earlier reconstruction leftover). It was preserved untouched and not normalized.

Recovery was a fresh isolated clone at the authenticated remote identity. Entry verified:

```
ENTRY_HEAD    7a8209e7552c7aacf62d9d2648832c4c213d9123
ENTRY_TREE    9ebbb1aaf092214bfc3c9d53761fcf7441794c7f
ENTRY_PARENT  07e5b9fed649e258a3352feae16a94193f629593
```

All three matched the assignment exactly, as did all seven protected references and the stray
containment `515f0fbe`. PR #7 remains open and unmerged.

Environment did not survive either. Recovered host-only dependencies at the versions pinned by
the durable recovery reference: `pytest 8.3.4`, `jsonschema 4.23.0`, `paho-mqtt 2.1.0`,
`rfc8785 0.1.4`, Python 3.11.2. OpenSSL is 3.0.20 (not the qualified 3.0.22) and mosquitto is
absent, so **no qualified live transport verification was performed or claimed**.

## M01 — exact selector consumption in the normal verifier

The normal verifier selected manifest controls with

```python
expected_nodes = {n for n in declared_nodes if any(n.startswith(p + "::") for p in population)}
```

which assumes `population` holds module paths. Since F06 the entrypoint passes complete
selectors, so for an exact selector the predicate compares a node against itself plus `"::"` —
never true. **Measured on the real entrypoint population: 0 controls selected where 56 should
be.** The verifier was handed an empty contract set, which verifies successfully and proves
nothing.

`ExactPopulation` is now the single authority consumed by mode selection, authorization,
dispatch, collection reconciliation, manifest-control selection and semantic verification.
Selection is exact node-and-case membership; controls are never dropped when one executable test
carries several, and the multiplicity is recorded.

Refusal codes added: `VERIFIER_POPULATION_DISAGREEMENT` (supplied population is not the
authority's), `SELECTED_IDENTITY_NOT_DECLARED`, `CONTROL_BINDING_OUTSIDE_POPULATION`,
`EMPTY_REQUIRED_POPULATION`.

## M05 — a real defect found by mutation, not by reading

While exercising M01-B, a hostile mutation of the **actual** emitted record set passed when it
should have refused. Investigation found a genuine connected contradiction:

**50 of 56 records for bare-node controls carried a `parameter_case`** — but the manifest
declares `parameter_case=None` for all 165, and a bare node runs one function with no case.
`ControlRecorder._bind_identity` filled the case at *persist* time from a module-global that had
already advanced to whichever test last had a callspec. `node` had always been captured at
record creation; the case now is too.

The verifier gap was closed with it: the case was compared only when the manifest declared one,
so a bare-node record claiming a case it never ran was never checked in either direction.

The first form of that new rule over-refused (it treated "no explicit `parameter_case`" as "bare
node", rejecting 35 legitimately parameterized controls). The expected case is now derived from
the node identity. Measured against real records: pre-fix run REFUSED with 15 genuine
fabrications, post-fix run ACCEPTED with 0.

## M02 — exact authorization

```
host-only      56 selectors / 56 controls
readiness      99 selectors / 99 controls
authoritative 165 selectors / 165 controls
```

These are intended exact populations, not measured collection. Refused: substituted parameter
case (cardinality *and* module membership unchanged), required selector removed, unauthorized
selector added, and an in-scope selector replaced by a declared-but-out-of-scope one.

Permuting two set members was tried first and **authorized** — correctly, because a permutation
is identity-preserving. It is recorded as a documented non-proof rather than a passing control.

## M03 — TLS emitter-to-contract attribution

All five TLS/mTLS emitters declared `causal_stage="tls"` while their contracts require five
distinct rejection stages. Each emitter now names the stage its own contract names;
`A7-T01`/`A7-T05` are positive controls with no declared rejection stage, so their observation
stage is preserved rather than erased. The strict comparison is unchanged and nothing was waived.

## M04 — historical expiry emitter

`causal_isolation_achieved` was derived from presence alone, although both the expiring and the
comparison publish share one retained topic — so the late observation cannot distinguish expiry
from retained-value overwrite. The emitter now records `causal_isolation_achieved=False` with
`SAME_TOPIC_OVERWRITE_CONFOUNDING` and `CAUSAL_BROKER_EXPIRY_NOT_ESTABLISHED_BY_THIS_EXPERIMENT`.
Measured presence/absence/timing/payload observations are untouched. The ESTABLISHED branch was
removed, not guarded. Causal authority stays with the separately accepted corrected experiment
under its own identity; no corrected live experiment was repeated.

## M05-A — causal-reason enforcement

25 controls declare `expected_causal_reason_where_required`:

```
enforced by a rule naming the reason          12
enforced by the declared-stage comparison     13
residual uncovered                             0
```

No redesign was needed — an existing typed predicate already enforces every declaration.

## M05-B — exact case attribution

`case_substitution_detected` verified the reason *code* but never the identities the refusal
named, so `MISSING_REQUIRED_TEST` naming an unrelated case passed. The rule now derives the exact
set difference from the two collections the record publishes and requires the reported missing
and unexpected identities to be exactly those sets.

## M06 — corrected artifact-count reporting

```
NEW_SOURCE_DERIVED_CONTRACTS              43
NEW_EXTERNAL_ARTIFACT_REQUIRED             7
NEW_STRUCTURED_RECORD_SUFFICIENT          36
PREEXISTING_ARTIFACT_BEARING_CONTROL  A7-N28
TOTAL_ARTIFACT_BEARING_CONTROLS            8
```

7 + 36 = 43. The eighth is the preexisting N28 requirement. The earlier "8 + 36" did not
partition 43; that was a reporting error, corrected with no new transport experiment.

## Connected acceptance witness

Executed against the exact committed candidate, after committing:

```
EXECUTED_CANDIDATE_HEAD    eea2e505fb21eae2dde5fbf79817208d096db404
EXECUTED_CANDIDATE_TREE    dd245bb901502b354d7ed2a0a8692f4df5a52e86
EXECUTED_CANDIDATE_PARENT  e9c0361b7d63bcca9ce7b8c58918568f084c23d2
```

Traversal: committed manifest → exact authorized selector population → actual dispatch → actual
collection → actual emitted records → exact identity reconciliation → normal semantic and
artifact verifier → actual measured verdict.

```
stages passing                    11 / 12
COMMITTED_MANIFEST                MATCH (165 controls)
EXACT_DISPATCH_NODE_SELECTION     56
ACTUAL_COLLECTION                 56
EXACT_MANIFEST_CONTROL_SELECTION  56
FOUR_IDENTITY_BINDING             bound, read_back_from_control_records=false
NORMAL_SEMANTIC_VERDICT           ok=true, 56 controls checked
COMMITTED_ARTIFACT_VERIFICATION   ok=true, 63 artifacts
```

The twelfth stage is the expected commit-then-verify handoff: the run refuses to certify
evidence that is not yet committed, then `--verify-committed` passes on the committed tree.

`ACTUAL_COLLECTION` is a post-dispatch measurement and is reported as measured. Dispatch success
is never read as a measurement of what was collected.

## Regression

| Suite | Result |
|---|---|
| `r3_g1_contract_controls` | 86/86, 43 contracts |
| `r3_r4_s05_controls` | 8/8 |
| `r3_r3_d_controls` | 8/8 |
| `tests/test_20_r3_runner_engineering.py` | 55 passed |

Two contract-fixture builder gaps appeared when M04/M05 tightened their contracts. Both were
fixture defects — the builders emitted records the contracts correctly reject — and were fixed in
the builders, not by weakening a contract.

## Defects found beyond the assignment

1. **Bare-node records carried fabricated parameter cases (50 of 56).** Affected
   `harness_support.py` and the verifier's case comparison. This is the most consequential
   finding: it means previously accepted real runs contained identity attributions the records
   could not support.
2. **The case comparison only worked in one direction** and compared against an explicit
   `parameter_case` field that the consumed manifest never populates.
3. **A `NameError` shipped inside the verifier stage** from my own M01 edit and surfaced as a
   stage crash rather than a verdict. Caught only by running the real entrypoint; committed
   separately with its cause stated.

## Publication

All source changes are confined to `docs/M3/parallel/A7/**`. No control removed, downgraded or
reclassified; no contract weakened to obtain a pass; no generated artifact added outside the A7
root; no PR operation; no force-push; no protected reference modified.

Evidence screening passed before commit (0 findings). `EVIDENCE_MANIFEST.json` verifies all 29
artifacts from freshly read committed Git objects and excludes itself so the boundary stays
finite and non-self-referential.

## Remaining limitations

- **Qualified live transport verification remains pending.** OpenSSL 3.0.20 ≠ 3.0.22, mosquitto
  absent. No TLS, broker or mTLS control was executed this checkpoint. The M03 diagnostics were
  corrected from source and contract; they were not re-derived by a live run.
- The M04 fixtures are labelled synthetic: the historical live journal is absent from this
  clone, and no live broker execution is claimed for those verdicts.
- Phase A/B were not modified. Gate 2 and Gate 3 were not started; authoritative R4 was not run.
