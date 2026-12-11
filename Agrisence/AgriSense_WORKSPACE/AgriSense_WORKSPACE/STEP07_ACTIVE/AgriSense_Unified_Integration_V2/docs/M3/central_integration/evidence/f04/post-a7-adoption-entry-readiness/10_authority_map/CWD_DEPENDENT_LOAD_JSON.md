# 03 — the working-directory dependency in `rules/common.py::load_json()`

## The implementation

```python
rules/common.py:405
def load_json(file_path: str | Path) -> dict:
    """Load a JSON profile from the supplied path."""
    path = Path(file_path)
    if not path.is_absolute() and not path.exists():
        config_path = Path("config") / path
        if config_path.exists():
            path = config_path
    if not path.exists():
        raise FileNotFoundError(f"Profile file not found: {path}")
    ...
```

Both resolution attempts are **relative to the process working directory**:
`Path("profiles_dynamic_draft.json")` and `Path("config") / name`. There is no package-root
anchor and no `__file__`-relative fallback.

## Measured behaviour (not inferred)

With the process cwd set to two different directories, using the same service call:

```
cwd = /tmp
   -> decision status = blocked
      reasons = ["profile/assessment unavailable: Profile file not found: profiles_dynamic_draft.json"]

cwd = <active backend root>
   -> profile loads; the decision proceeds and fails, if at all, for its own domain reason
```

An important detail for F04: importing the package **does not** change cwd. `api.app` is
imported early in the harness, but `import` does not `chdir`. So an F04 harness that imports the
stack from `/tmp` will get a **silent `blocked`** with a reason that has nothing to do with
transport, authentication or authority. This is a fail-closed behaviour, so it is not dangerous —
but it is **silently misattributable**, which for a qualification harness is its own hazard: a
control could "pass" because it correctly reported a domain refusal that was actually a path bug.

## Canonical backend-root startup requirement

The supported invocation is to run with cwd set to the active backend root:

```
Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/
```

This is what the A3 wrapper does (`a3_run.py` runs the child with `cwd=BACKEND`), and it is why the
225-node F03 population does not hit this path issue: the wrapper guarantees the cwd. It is also
why the failure EP-01 first observed could be reproduced two different ways from `/tmp` and only one
way from the backend root.

## Classification

| Question | Answer |
|---|---|
| Is this an F04 entry blocker? | **No.** The canonical startup pins cwd; the A3 wrapper enforces it. |
| Is a bounded **startup control** appropriate? | **Yes, recommended.** An F04 harness should assert that the profile resolved, rather than inferring a domain refusal from an ambiguous `blocked`. |
| Is a **production correction** appropriate? | **Plausible, but out of scope and NOT performed.** Anchoring resolution to the package root (`Path(__file__).resolve().parents[1]`) would make the behaviour cwd-independent. That is a production path-resolution change and Central explicitly prohibited it here. |
| Any repository edit made? | **None.** `rules/common.py` is byte-identical to HEAD. |

## Exact proposed mechanism (for a later, separately-authorized change)

Two options, in order of preference:

1. **Startup assertion in the harness (no production change).** In the F04 harness, before any
   control runs, assert `load_json("profiles_dynamic_draft.json")` succeeds, and abort the run with
   `HARNESS_PROFILE_UNRESOLVED` if not. This converts a silent misattribution into a hard startup
   failure and costs no production risk.
2. **Production anchor (needs its own review).** Change the fallback to anchor on the module's
   package root before consulting cwd:

   ```python
   base = Path(__file__).resolve().parents[1]      # backend root
   for candidate in (path, base / path, Path("config") / path, base / "config" / path):
       if candidate.exists(): path = candidate; break
   ```

   Risk to assess: any caller that *deliberately* relies on cwd-relative profile resolution
   (a per-tenant override directory, for example). Search found none in `iot/`, `services/`,
   `rules/` or `tests/`, but that is a search result, not a proof of absence across all deployments.

**Recommendation:** take option 1 now (zero production risk, closes the misattribution hazard), and
queue option 2 as a normal reviewed change with its own controls.

## Path where it bites, restated for the record

The F03 failure EP-01 investigated had **two** independent causes, and this is the first:

* from any cwd other than the backend root → `blocked: profile unavailable` (this document);
* from the backend root → `blocked: last_transition_at is in the future` (the wall-clock defect that
  R1 actually corrected).
