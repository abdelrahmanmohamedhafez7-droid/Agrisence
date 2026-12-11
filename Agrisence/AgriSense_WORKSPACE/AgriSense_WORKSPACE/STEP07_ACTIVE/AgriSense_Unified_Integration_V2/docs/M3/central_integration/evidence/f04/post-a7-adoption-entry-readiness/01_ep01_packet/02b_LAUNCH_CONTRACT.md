# 02b — the launch contract, and how the wrapper resolution points were handled

## The contract (as documented by the repository, not invented here)

The committed docs and code require:

```
<python>  -E -s -S -B  scripts/f02_b3_2_runtime/parallel_a3/a3_run.py
          --mode pytest|script|bounded-r4 --label <L> --   <pytest args>
```

with `A3_ROOT=/home/user/agrisence-a3`, `AGRISENCE_RUNTIME_ROOT=$A3_ROOT/runtime`,
`TMPDIR=/tmp/a3-tmp`, and the child started through `a3_launch.py`. The launcher:

* resolves the runtime root and **refuses any symlinked or non-canonical root**
  (`LAUNCH_RUNTIME_UNSAFE`, exit 3);
* asserts the suppression flags and interpreter identity before any application import;
* creates a **fresh private assignment** through the creation gate and emits the isolation
  attestation (`cp01b-r4-a3-isolation-attestation-v1`, `allocator=A3_ONLY`, pid/ppid/db bound);
* writes a mandatory post-state to `$A3_ROOT/evidence/poststate/<run_id>.json` and re-validates it
  from the parent (handle release, no leaked fd, tripwire empty, DB continuity unchanged).

## Resolution points that had to be repointed, and only these

Several committed scripts hard-code the *development* environment, which does not exist here.
Each was repointed to the qualified runtime and the candidate copy, with the logic left untouched:

| Artifact | Hard-coded at entry | Repointed to |
|---|---|---|
| `probe_r1_r5_state.py` | `/home/user/V`, and `/home/user/V/tests` | candidate copy under `/tmp/cand` |
| `targeted_mutation_sweep.py` | `PY_BIN=/home/user/pr311/bin/python`, `V=/home/user/V` | qualified venv python, candidate copy |
| `f03 population` selection | JUnit selectors | same 4 test modules, resolved from the historical JUnit |

**Two constants were changed in each of those two scripts; nothing else.** The six mutant bodies,
the selectors, and every assertion are byte-identical to the committed versions (see
`f03/targeted_mutation_sweep.py` and `f03/targeted_mutation_result.txt`). This is a resolution
change, not a weakening: the mutants still have to be killed by the same tests.

## Where the run evidence lives

```
evidence/a06/a06_attempt1.log      LAUNCH_RUNTIME_UNSAFE (correct refusal — symlinked runtime)
evidence/a06/a06_attempt2.log      A06 PASS on the qualified runtime
evidence/f03/pytest_f03_population.log + junit_f03_population.xml   225 nodes
evidence/f03/pytest_f02_dependency.log + junit_f02_dependency.xml   785 nodes
evidence/f03/node_id_conservation.json
evidence/f03/targeted_mutation_sweep.py + targeted_mutation_result.txt
evidence/f03/r1_r5_durable_post_state_qualified.txt
evidence/f03/DEFECT_REPORT.md      the single failure, both causes, validated correction
evidence/f03/defect_*.py           the minimal discriminators that isolate the causes
```
