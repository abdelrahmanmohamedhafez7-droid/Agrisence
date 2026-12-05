"""G2-C04: run the normal runner under an independent supervisor and record how it terminated.

This is the entry the connected sequence uses. It does not reimplement the runner: it spawns
``python -m a7h.r3_cli --mode host-only`` exactly as an operator would, waits for it to be reaped, and
writes the external termination observation beside the run.

The identities (run, producer invocation, supervisor invocation) are assigned *before* the child is
started, so the observation cannot be re-pointed at a different execution after the exit is known.
"""

from __future__ import annotations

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
    ap.add_argument("--mode", default="host-only")
    a = ap.parse_args(argv)

    harness = Path(__file__).resolve().parents[1]
    repo = Path(os.environ.get("A7_REPO_ROOT") or "/home/user/Agrisence")
    run_root = Path(a.run_root)

    # Assigned before execution, from the checkout as it stands. These are the identities the
    # observation will carry, and they are not read back out of the child's own output.
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(repo), *args],
                              capture_output=True, text=True).stdout.strip()

    assignment = {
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
    }

    env = {**os.environ,
           "A7_REPO_ROOT": str(repo),
           "A7_RUN_ROOT": str(run_root),
           "A7_INVOCATION_ID": assignment["invocation_id"],
           "PYTHONPATH": f"{harness}:{os.environ.get('A7_PYLIB', '/tmp/a7pylib')}"}

    observation = sup.supervise(
        argv=[sys.executable, "-m", "a7h.r3_cli", "--mode", a.mode],
        cwd=harness, env=env, run_root=run_root, assignment=assignment)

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
        "assignment": assignment,
        "runner_stdout_tail": (observation.get("_stdout") or "").strip().splitlines()[-6:],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
