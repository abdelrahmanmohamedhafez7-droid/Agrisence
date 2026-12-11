"""Residual D controls: the future authorized path must reach the shared execution machinery.

The defect: an authorized assignment reached a branch that returned 69 unconditionally, so no amount
of authorization could ever have produced an execution. A check that the refusal is well-formed does
not detect that - it is satisfied precisely when the path is dead.

These controls therefore compare what the authorized path *would* do against what the readiness path
actually does, using the source's own functions:

  * the population a readiness run dispatches and the population an authoritative run would dispatch
    must come from one shared specification;
  * the stage list an authorized run assembles must be the same machinery, not a separate stub;
  * the proposal must name an exact invocation, and must not execute it;
  * no caller-set boolean may decide authorization.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve()
A7_ROOT = HERE.parents[2]
_GUESS = HERE.parents[10]
REPO_ROOT = Path(subprocess.run(["git", "-C", str(_GUESS), "rev-parse", "--show-toplevel"],
                                capture_output=True, text=True).stdout.strip() or _GUESS)
CLI = A7_ROOT / "harness" / "a7h" / "r3_cli.py"


def _source() -> str:
    return CLI.read_text(encoding="utf-8")


def _function_block(name: str) -> str:
    """The source text of one top-level function."""
    tree = ast.parse(_source())
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            lines = _source().splitlines()
            return "\n".join(lines[node.lineno - 1:node.end_lineno])
    raise KeyError(name)


def _control(control_id: str, passed: bool, observed: dict[str, Any],
             detail: str = "") -> dict[str, Any]:
    return {"CONTROL_ID": control_id, "STAGE": "authorized-dispatch", "PASSED": bool(passed),
            "OBSERVATIONS": observed, "DETAIL": detail}


def controls() -> list[dict[str, Any]]:
    sys.path.insert(0, str(A7_ROOT / "harness"))
    from a7h import r3_cli  # noqa: PLC0415

    rows: list[dict[str, Any]] = []

    # The committed authoritative control manifest, selected by its declared schema rather than by
    # whichever path sorts first: an unrelated manifest with a different shape is not the population.
    manifest_path = None
    for candidate in sorted((A7_ROOT / "development").rglob("control_manifest.json")):
        try:
            if json.loads(candidate.read_text()).get("schema") == "a7-r3-control-manifest/1":
                manifest_path = candidate
                break
        except Exception:
            continue

    # 1. one shared population specification, and it is the manifest's, not a hand-written list.
    shared = sorted(r3_cli.population_for(
        "authoritative", manifest_path=manifest_path or Path("/nonexistent"),
        host_only=r3_cli.HOST_ONLY_POPULATION)) if manifest_path else None
    readiness = sorted(r3_cli.population_for(
        "readiness", manifest_path=manifest_path, host_only=r3_cli.HOST_ONLY_POPULATION)
    ) if manifest_path else None
    # The predicate used to be ``shared == readiness``: "readiness and authoritative dispatch must
    # derive the same population". That asserted a *defect*. Readiness is the bounded path and its
    # recorded evidence is a 7-module population; authoritative is the manifest-wide one. Requiring
    # equality forced ``population_for("readiness")`` to return every declared module, so the two paths
    # dispatched identically while the bounded run's evidence described something narrower. The
    # requirement is not that the sets match: it is that both come from one specification, that each
    # mode yields the population its name declares, and that bounded really is bounded.
    host_only = sorted(r3_cli.population_for("host-only", manifest_path=manifest_path,
                                            host_only=r3_cli.HOST_ONLY_POPULATION)
                       ) if manifest_path else None
    # ``cli_src`` is built normally in section 7; it is computed here as well because this control
    # reads it first. Using it before its assignment was a NameError waiting for the branch to run.
    _cli_text = _source()
    # F06 replaced the direct ``population_for(args.mode, ...)`` dispatch with the selector route:
    # the population is still the one specification, but what is *dispatched* is now the exact
    # selector list derived from it, so this control accepts either call site and requires that the
    # single specification function exists.
    one_source = (("population_for(args.mode" in _cli_text
                   or "selector_dispatch_arguments(" in _cli_text)
                  and "def population_for(" in _cli_text)
    bounded = (readiness is not None and shared is not None
               and set(readiness) < set(shared)
               and set(host_only or []) < set(readiness))
    rows.append(_control(
        "D1-SHARED_POPULATION_SPECIFICATION",
        bool(one_source and bounded),
        {"authoritative": shared, "readiness": readiness, "host_only": host_only,
         "single_deriving_function": one_source,
         "readiness_strictly_bounded_by_authoritative": bool(
             readiness is not None and shared is not None and set(readiness) < set(shared)),
         "host_only_strictly_bounded_by_readiness": bool(
             host_only and readiness is not None and set(host_only) < set(readiness)),
         "manifest": str(manifest_path) if manifest_path else None},
        "both modes must derive their population from one specification, and each must dispatch the "
        "population its name declares rather than the full manifest"))

    # 2. an empty declared population is refused rather than silently executing nothing.
    try:
        r3_cli.population_for("authoritative", manifest_path=Path("/nonexistent/manifest.json"),
                              host_only=r3_cli.HOST_ONLY_POPULATION)
        empty_refused, empty_observed = False, "accepted an empty declared population"
    except ValueError as exc:
        # The refusal must *name* why nothing may be dispatched. The authoritative mode is derived
        # from the manifest, so an unreadable manifest is refused as such; the empty-population case
        # keeps its own reason. Both are refusals and neither silently dispatches nothing.
        empty_refused = ("DECLARED_POPULATION_EMPTY" in str(exc)
                         or "AUTHORITATIVE_POPULATION_REQUIRES_MANIFEST" in str(exc))
        empty_observed = str(exc)
    rows.append(_control("D1-EMPTY_POPULATION_REFUSED", empty_refused,
                         {"observed": empty_observed}))

    # 3. the authorized path must not return 69 unconditionally: the refusal must be conditional on
    #    the authorization decision, and the authorized branch must not return at all.
    block = _function_block("main")
    refusal_at = block.find("authoritative_refusal.")
    guard = block.find("if not authorized:")
    rows.append(_control(
        "D3-REFUSAL_IS_CONDITIONAL",
        refusal_at != -1 and guard != -1 and guard < refusal_at,
        {"refusal_written_at": refusal_at, "guard_at": guard},
        "the authoritative refusal must be written by a branch, not by the path itself"))

    after_guard = block[guard:] if guard != -1 else ""
    unconditional = re.search(r"if not authorized:\s*\n(?:\s+.*\n)*?\s+return 69", after_guard)
    continues = "return 69" in after_guard and "continue into the shared machinery" in after_guard
    rows.append(_control(
        "D3-AUTHORIZED_PATH_CONTINUES",
        bool(unconditional) and continues,
        {"refusal_branch_found": bool(unconditional), "documented_continuation": continues},
        "past the guard the path must fall through, not terminate"))

    # 4. the authorized path assembles the same stage machinery as a readiness run.
    stages_src = _function_block("_stages")
    same_machinery = ('mode in ("readiness", "authoritative")' in stages_src
                      and "_producer_stage" in stages_src and "_gate_stage" in stages_src)
    rows.append(_control(
        "D3-SHARED_STAGE_MACHINERY", same_machinery,
        {"conditional_on_mode": 'mode in ("readiness", "authoritative")' in stages_src,
         "producer_stage_present": "_producer_stage" in stages_src}))

    # 5. authorization is not decided by a caller-supplied boolean.
    authorized_src = _function_block("_authoritative_authorized")
    caller_boolean = bool(re.search(r"args\.|sys\.argv|requested_by_caller", authorized_src))
    rows.append(_control(
        "D4-NO_CALLER_BOOLEAN", not caller_boolean,
        {"caller_supplied_boolean_found": caller_boolean},
        "authorization must come from a record bound to the candidate, never from a flag"))

    # 6. the proposal names an exact invocation and is never executed.
    proposal_src = _function_block("proposed_authoritative_invocation")
    # A bare token search counted a read-only ``git rev-parse`` - used to locate the repository the
    # proposal names - as "the proposal executes a run". That is not what the control is about: it
    # requires that the proposal never *dispatches* the runner or the suite. Only those count, and the
    # subprocess call that resolves the repository root is excluded by its own argv.
    dispatched = re.findall(r"subprocess\.(?:run|Popen|call|check_output)\(([^)]*)",
                            proposal_src, re.S)
    runs = any(not ("rev-parse" in a and "--show-toplevel" in a) for a in dispatched)
    runs = runs or any(tok in proposal_src for tok in ("os.system", "os.execv", "os.spawn"))
    names = all(tok in proposal_src for tok in
                ("PROPOSED_INVOCATION", "argv", "cwd", "env", "population_modules"))
    rows.append(_control(
        "D5-PROPOSAL_IS_EXACT_AND_INERT", names and not runs,
        {"names_full_invocation": names, "executes_anything": runs},
        "the proposal must be the exact command and must not run it"))

    # 7. the readiness population is no longer the source of truth for a dispatching run.
    # Comments are re-wrapped by formatters, so the phrase is matched with comment markers and line
    # breaks removed. Matching it verbatim made this control fail on wrapping rather than on content.
    cli_src = " ".join(line.lstrip("#: ").strip() for line in _source().splitlines())
    # The constant must still be marked as *declaring membership* rather than being what dispatches;
    # the wording was corrected in F06 so the historical phrase is no longer the marker. Both the
    # declaration and the dispatch route are read, so the control still checks the real claim.
    legacy_marked = ("declaring membership" in cli_src
                     or "what a run dispatches" in cli_src)
    dispatch_uses_shared = ("population_for(args.mode" in cli_src
                            or "selector_dispatch_arguments(" in cli_src)
    rows.append(_control(
        "D1-RUNTIME_POPULATION_IS_LEGACY", legacy_marked and dispatch_uses_shared,
        {"legacy_constant_marked": legacy_marked, "dispatch_uses_shared_spec": dispatch_uses_shared}))
    return rows


def main(argv: list[str]) -> int:
    out = Path(argv[1])
    rows = controls()
    payload = {
        "control_count": len(rows),
        "passed_count": sum(1 for r in rows if r["PASSED"]),
        "controls": rows,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: payload[k] for k in ("control_count", "passed_count")}, indent=2))
    return 0 if payload["passed_count"] == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
