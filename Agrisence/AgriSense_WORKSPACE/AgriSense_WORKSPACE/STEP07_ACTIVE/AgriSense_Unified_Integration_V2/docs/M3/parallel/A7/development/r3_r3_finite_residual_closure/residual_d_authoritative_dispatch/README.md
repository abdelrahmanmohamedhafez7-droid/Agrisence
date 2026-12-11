# Residual D - the future authorized path must reach the shared execution machinery

## What was wrong

`if args.mode == "authoritative"` ended in `return 69` on every path. An authorized assignment could
therefore never reach the stages that actually execute a population: the branch was dead, and the
only observable behaviour was a refusal. A control that checks "the refusal is well formed and names
the reason" passes exactly when the path is dead, which is why the defect survived.

## What now holds

The refusal is written inside `if not authorized:` and returns 69 only there. Past that guard the
code falls through to the *same* stage machinery a readiness run uses - `_stages` already assembled
both modes from one list - so authorization changes what happens, rather than only what is printed.

Authorization is decided by a candidate-bound record and live preconditions, never by a caller-set
boolean. `A7_R4_AUTHORIZED` remains a precondition that is *not satisfied*; no setting of it is
honoured. What the code can and cannot do is unchanged and still documented: it can verify that a
record binds this HEAD, tree and manifest digest; it cannot verify that the record was signed by an
authority that does not exist, and it cannot resist an executor who rewrites the implementation.

## One shared population specification

`population_for()` derives the population from the control manifest for every mode that executes one.
Readiness and authoritative runs therefore dispatch the same set, and a manifest that declares no
modules is refused (`DECLARED_POPULATION_EMPTY`) instead of executing nothing and reporting success.

The previous `RUNTIME_POPULATION` module list - the same list whose 99-node shape was the readiness
population - is retained only so older callers keep working. It is no longer the specification, and
the module docstring says so; a hand-written list silently stops covering a module added to the
manifest.

## The exact proposed R4 invocation

Returned by `--describe-authoritative-scope`, never executed:

```
argv : [<python>, "-m", "a7h.r3_cli", "--mode", "authoritative"]
cwd  : <repository>/harness
env  : A7_REPO_ROOT, A7_TOOLCHAIN_ROOT, A7_RUN_ROOT, A7_AUTHORITATIVE_AUTHORIZATION, A7_R4_AUTHORIZED
```

with a 21-module population derived from the committed manifest (`control_manifest_sha256` bound in
the same record), and `"executed": false`.

## Evidence in this directory

`d_authorized_dispatch_controls.json` - 8 controls, all passing:

| Control | What it establishes |
| --- | --- |
| D1-SHARED_POPULATION_SPECIFICATION | readiness and authoritative derive an identical population from the manifest |
| D1-EMPTY_POPULATION_REFUSED | an empty declared population is refused, not silently executed |
| D1-RUNTIME_POPULATION_IS_LEGACY | the old constant is marked historical and the dispatch path uses the shared spec |
| D3-REFUSAL_IS_CONDITIONAL | the refusal is written by a branch, not by the path itself |
| D3-AUTHORIZED_PATH_CONTINUES | past the guard the path falls through instead of terminating |
| D3-SHARED_STAGE_MACHINERY | authorized and readiness runs assemble the same stages |
| D4-NO_CALLER_BOOLEAN | no flag decides authorization |
| D5-PROPOSAL_IS_EXACT_AND_INERT | the proposal names the full invocation and runs nothing |

`RESIDUAL_D_CLOSURE.json` - the closure record, including the exact proposed invocation.

## Qualification

R4 remains **not authorized**. Nothing in this residual executed an authoritative population, and the
proposal is a description of what an authorized run would do, not evidence that one happened.
