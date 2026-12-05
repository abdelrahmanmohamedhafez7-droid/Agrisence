"""G2 final binding A: assign the execution before spawning it, and observe how it terminated.

This is the entry the connected sequence uses. It does not reimplement the runner: it spawns
``python -m a7h.r3_cli --mode host-only`` exactly as an operator would, waits for it to be reaped, and
writes the external termination observation beside the run.

Two records are produced, and the difference between them is the whole point of this module:

  * ``assignment.json`` -- what this run *will be*, written durably to the run root before the child
    exists. It names the candidate head/tree/parent, the run, both invocations, the mode, the exact
    command line, the execution boundary and the exact selected population. Nothing in it depends on
    the exit or on anything the child produces.
  * ``external_termination_observation.json`` -- what actually happened, written only after the child
    is reaped.

The assignment is the authority Phase B compares against. Reconstructing it later from the
observation would make the check self-satisfying: a record that derives its expectation from the
thing it is judging can always agree with it.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from a7h import g02_supervisor as sup


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="a7h.g02_run")
    ap.add_argument("--run-root", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--supervisor-invocation", required=True)
    # The assignment is deliberately kept *outside* the run root. The runner refuses a run root that
    # is not empty, so an assignment written inside it would make the run impossible; and a document
    # that shares a directory with the evidence it describes is harder to point at as a separate
    # durable object. Its own committed path is the whole point.
    ap.add_argument("--assignment-path", required=True)
    ap.add_argument("--mode", default="host-only")
    a = ap.parse_args(argv)

    harness = Path(__file__).resolve().parents[1]
    repo = Path(os.environ.get("A7_REPO_ROOT") or "/home/user/Agrisence")
    run_root = Path(a.run_root)

    # The assignment lives outside the run root (see the argument's comment). An assignment that
    # already exists is never silently replaced: re-writing one after an exit is known would let a
    # later document wear an earlier date.
    assignment_path = Path(a.assignment_path)
    if assignment_path.exists():
        print(json.dumps({"assigned": False,
                          "reason": "ASSIGNMENT_ALREADY_EXISTS",
                          "assignment_path": str(assignment_path),
                          "detail": ("an assignment already exists at this path; a new execution "
                                     "needs its own, so a preserved one cannot be overwritten")},
                         indent=2))
        return 65
    # A run root that is not empty is not a fresh run. Refusing rather than clearing keeps this from
    # silently destroying historical evidence - the caller must use a unique path.
    if run_root.exists() and any(run_root.iterdir()):
        print(json.dumps({"assigned": False,
                          "reason": "RUN_ROOT_NOT_EMPTY",
                          "run_root": str(run_root),
                          "detail": ("the runner requires an empty run root; existing data is never "
                                     "overwritten and a preserved package is never reused")},
                         indent=2))
        return 65
    run_root.mkdir(parents=True, exist_ok=True)

    # Assigned before execution, from the checkout as it stands. These are the identities the
    # observation will carry, and they are not read back out of the child's own output.
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(repo), *args],
                              capture_output=True, text=True).stdout.strip()

    # The exact population is *measured* from the selector authority, not declared here. A run that
    # named its own population could name one it happens to satisfy; this one names the controls the
    # mode's declaring modules actually contribute in the consumed manifest.
    from . import r3_cli  # noqa: PLC0415 - same package, imported for the selector authority
    manifest_path = r3_cli.CONTROL_MANIFEST_PATH
    spec = r3_cli.selector_specification(a.mode, manifest_path=manifest_path)

    argv = [sys.executable, "-m", "a7h.r3_cli", "--mode", a.mode]
    assignment = {
        "schema": sup.ASSIGNMENT_SCHEMA,
        "assignment_class": "INDEPENDENT_PREEXECUTION",
        "assigned_by": "a7h.g02_run.main (parent process, before spawn)",
        "derived_from_observation": False,
        "derived_from_phase_a": False,
        "candidate_head": git("rev-parse", "HEAD"),
        "candidate_tree": git("rev-parse", "HEAD^{tree}"),
        "candidate_parent": git("rev-parse", "HEAD^"),
        "run_id": a.run_id,
        # The keys the verifier compares by. The producer invocation is the identity the run record
        # carries; the supervisor invocation is recorded separately, because it is a *different*
        # process and conflating the two would make the supervisor's identity unverifiable.
        "invocation_id": f"{a.run_id}-producer-1",
        "producer_invocation_id": f"{a.run_id}-producer-1",
        "supervisor_invocation_id": a.supervisor_invocation,
        "mode": a.mode,
        "command": list(argv),
        "execution_boundary": {"cwd": str(harness), "run_root": str(run_root)},
        "assigned_population": {
            "control_count": spec["control_count"],
            "selector_count": spec["selector_count"],
            "module_membership": list(spec["module_membership"]),
            "control_ids": sorted(spec["control_to_selector"]),
            "control_to_selector": dict(spec["control_to_selector"]),
            "consumed_manifest_sha256": spec["manifest_sha256"],
            "consumed_manifest_path": str(manifest_path),
            "source": ("a7h.r3_cli.selector_specification for this mode over the consumed "
                       "control manifest; measured, not declared"),
        },
        "assignment_path": str(assignment_path),
        "assigned_utc": sup._utc(),
    }
    # Written to disk *now*, before the child exists. From here on the assignment is an immutable
    # fact rather than an intention: the observation below cannot retroactively change it, and Phase B
    # can compare the run against a document that predates the run.
    sup.write_assignment(assignment, assignment_path)
    # Fixed now, over the bytes just written and before the child exists. The observation carries it,
    # so the published assignment can be checked against a value that predates the run.
    assignment_sha256 = hashlib.sha256(assignment_path.read_bytes()).hexdigest()

    env = {**os.environ,
           "A7_REPO_ROOT": str(repo),
           "A7_RUN_ROOT": str(run_root),
           "A7_INVOCATION_ID": assignment["invocation_id"],
           "A7_ASSIGNMENT_PATH": str(assignment_path),
           "PYTHONPATH": f"{harness}:{os.environ.get('A7_PYLIB', '/tmp/a7pylib')}"}

    observation = sup.supervise(
        argv=argv,
        cwd=harness, env=env, run_root=run_root, assignment=assignment,
        assignment_sha256=assignment_sha256)

    # The observation is written only now, after the child is gone.
    target = run_root / sup.OBSERVATION_NAME
    sup.write_observation(observation, target)

    print(json.dumps({
        "supervisor_invocation": a.supervisor_invocation,
        "run_root": str(run_root),
        "observed_returncode": observation["actual_termination"]["returncode"],
        "signalled": observation["actual_termination"]["signalled"],
        "reaped": observation["actual_termination"]["reaped"],
        "observation_path": str(target),
        "assignment_path": str(assignment_path),
        "assignment_sha256_before_spawn": assignment_sha256,
        "assignment": assignment,
        "runner_stdout_tail": (observation.get("_stdout") or "").strip().splitlines()[-6:],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
