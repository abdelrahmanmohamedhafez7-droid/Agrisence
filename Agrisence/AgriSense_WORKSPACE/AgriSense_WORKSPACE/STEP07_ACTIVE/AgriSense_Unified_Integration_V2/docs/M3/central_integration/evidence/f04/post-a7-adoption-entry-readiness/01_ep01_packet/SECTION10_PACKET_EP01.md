# SECTION 10 — EP-01 checkpoint recommendation

`CENTRAL_POST_A7_ADOPTION_AND_F04_ENTRY_READINESS`

## Disposition

**Everything in the F03 `F04_ENTRY_CONSUMER_GATE` gate is now verified on the qualified runtime.**
Its two open predicates were exactly the ones flagged in its own `02_REMAINING_BLOCKERS.md`:

1. *Qualified runtime ABSENT* → **resolved**: built from the canonical procedure, every pin
   reproduced, and **A06 now PASSES** on it (`a06_attempt2`), where it had correctly skipped.
2. *Full exact-candidate affected-population regression DEFERRED* → **executed**: 225 F03 nodes
   (node set conserved exactly) and 785 F02 dependency nodes, on the qualified runtime, with 6/6
   mutants killed and 17/17 artifacts verified byte-identical.

One node fails and is reported as failing: `test_B_partial_window_failure_is_conserved`. It is a
**test-environment** defect with two proven, independently demonstrated mechanisms, and a validated
one-line correction. No source was edited, no tolerance changed, no skip fabricated.

## Recommendation

**F04 bounded implementation may begin** against the frozen F01/F02/F03 surfaces, under the
allowlist in `07`, with the transport adapter abstracted so that broker work (P5) is separable.

F04 must **not** yet:
* create any branch or merge any A7 lineage (A7's tree predates F02-C/F03 and would delete them);
* implement a schema migration (the candidate refuses, deliberately, and that posture is required);
* claim broker-authenticated end-to-end delivery (needs P5 + G1–G10).

## Arithmetic (additive only; historical values never restated)

| population | value | status |
|---|---|---|
| F03 collection this session | 225 = 224 passed + **1 known test-env failure** | new run, qualified runtime, candidate bytes |
| F03 collection historical | 225 = 224 passed + 1 named env skip | historical, preserved, **not relabelled** |
| node-ID conservation | 0 missing, 0 added | re-verified |
| F02 dependency subset | **785 passed** | re-executed, identical node set |
| targeted mutants | **6/6 killed** | re-executed on the qualified runtime |
| artifact inventory | **17/17 byte-identical** | re-verified at this commit |
| prior measured F03 baseline | 215 | historical, preserved, 0 IDs lost |

## The single failure, in one line

`_init_window` initialises at `datetime.now()` while the control dispatches at the frozen
`NOW = 2026-12-06T00:00:00Z`; `last_transition_at` is therefore in the future and
`services/vent_controller.py:465` correctly refuses. It passed historically only because that run
happened on 2026-12-05.

Correction (validated, not applied): anchor `_init_window` to `NOW - 10 min`.

Secondary predicate discovered (production code, review required, not changed):
`rules/common.py:load_json()` resolves `profiles_dynamic_draft.json` against the **process cwd**, so
any harness importing the services from another directory gets a silent domain `blocked`.

## Artifact index

| artifact | what it shows |
|---|---|
| `ENTRY_IDENTITY.txt` | local HEAD / tree / parent / branch / worktree / root |
| `REMOTE_REF_INVENTORY_at_entry.txt` | 26 refs; 9 frozen refs MATCH, 0 delta |
| `02_environment_preflight.txt` | host, toolchain, network, missing runtimes, no owner DB |
| `03_runtime_qualification.md` | recovery, every pinned identity reproduced, linkage |
| `04_a7_immutable_reuse_map.md` | five A7 objects resolved; reuse classified; F01 pins MATCH |
| `05_authority_map.md` | F02 authority entry point; F03 lifecycle ownership; gate reconciliation |
| `06_entry_execution_matrix.md` | the control matrix and node-set conservation |
| `07_f04_allowlist_and_causal_tests.md` | allowlist, schema posture, G1–G10, the two predicates |
| `08_parallel_packages.md` | P1–P5, safe to run concurrently |
| `09_blockers_vs_predicates.md` | real entry blockers vs implementation-stage predicates |
| `10_artifact_crosscheck.json` | 17/17 byte-identical at this commit |
| `a06/a06_attempt2.log` | A06 PASS |
| `f03/pytest_f03_population.log` + `junit_f03_population.xml` | 225 nodes on the qualified runtime |
| `f03/pytest_f02_dependency.log` + `junit_f02_dependency.xml` | 785 nodes |
| `f03/node_id_conservation.json` | 225↔225 / 785↔785 |
| `f03/targeted_mutation_result.txt` | 6/6 killed |
| `f03/r1_r5_durable_post_state_qualified.txt` | reserved 150→0, delivered 0, uncertain 150 |
| `f03/DEFECT_REPORT.md` | the failure, both causes, validated correction |
| `repro/` + `f03/defect_*.py` | every discriminator used |

## Exit identity

```
repo        abdelrahmanmohamedhafez7-droid/Agrisence
branch      arena/803721a2-agrisense
HEAD        a3d19838a21d3171170545d561fcf727a41a894f
tree        2b6bf1563c80b6a903e3032d729acbf7ef87dbe2
parent      0b3c9bb5d05ae89ba8761d81ac19ae703a7485aa
worktree    clean at entry and clean at exit; zero repository files modified
branch ops  none — no commit, no push, no merge, no branch creation
runtime     /home/user/agrisence-a3/runtime  CPython 3.12.12 / SQLite 3.50.4
            (access path via RUNPATH; the A3 launcher itself resolves the real directory)
```

No credentials, no owner data, no consumed A7 authorization material, and no database of the
owner's was created, read or copied. All evidence lives outside the worktree under
`/home/user/central-f04-entry/`.
