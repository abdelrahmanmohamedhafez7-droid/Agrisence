"""G2-C01: an actual parent process that observes the runner terminate.

The defect this exists to remove is a provenance one. The runner computed
``runner.enclosing_exit()`` from its own stage ledger, wrote it into the summary as ``enclosing_exit``,
and the finalizer consumed that value while reporting ``derived_from_producer_ledger: False``. The
claim and the source disagreed. A process cannot report its own exit status: at the moment it would
have to state "I exited N", it has not exited yet, and all it can honestly say is what it intends.

So the observation is made by the parent. ``supervise()`` spawns the runner as a real subprocess, waits
for it to actually terminate, and only then records ``returncode``. That value is the kernel's report of
a process that no longer exists -- not a prediction and not a ledger-derived summary.

Four things are kept strictly separate, because collapsing any two of them is how the original defect
arose:

  * ``proposed_internal``  -- what the runner computed for itself, inside the child.
  * ``producer_result``    -- what the child wrote about its own execution (its Phase A record).
  * ``external_termination`` -- what this parent observed, after the child was gone.
  * ``finalizer_result``   -- what Phase B later decided. Never predicted here.

The external record is written after termination and is never inserted into the immutable summary that
the child has already hashed. Rewriting a published preimage to include a later observation would make
the digest describe a document that did not exist when it was signed.
"""

from __future__ import annotations

import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

OBSERVATION_SCHEMA = "a7-external-termination-observation/1"
OBSERVATION_NAME = "external_termination_observation.json"


def _utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def supervise(*, argv: list[str], cwd: Path, env: dict[str, str], run_root: Path,
              assignment: dict[str, str]) -> dict[str, Any]:
    """Run ``argv`` as a child and record how it actually terminated.

    ``assignment`` carries the identities that were *assigned before* execution. They are recorded
    here, beside the observation, so the observation cannot be re-pointed at a different run
    afterwards: the caller does not get to choose the binding after seeing the exit.
    """
    started = _utc()
    monotonic_start = time.monotonic()
    proc = subprocess.Popen(argv, cwd=str(cwd), env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    # The child is now the only entity that can speak for its own exit, and it is the one entity that
    # cannot. Everything below this line runs after it is gone.
    stdout, stderr = proc.communicate()
    returncode = proc.returncode
    terminated = _utc()
    duration = round(time.monotonic() - monotonic_start, 3)

    # ``wait()`` returning is the actual proof of termination: the kernel has reaped the process and
    # its exit status is no longer a guess. A signal-terminated child reports a negative returncode,
    # which is a distinct outcome from an ordinary nonzero exit and must not be flattened into one.
    signalled = returncode < 0
    observation = {
        "schema": OBSERVATION_SCHEMA,
        "observation_class": "EXTERNAL",
        "observed_by": "a7h.g02_supervisor.supervise (parent process)",
        "derived_from_producer_ledger": False,
        "derived_from_child_self_report": False,
        # -- the actual observation -------------------------------------------------
        "actual_termination": {
            "returncode": returncode,
            "signalled": signalled,
            "signal": (-returncode) if signalled else None,
            "succeeded": returncode == 0,
            "started_utc": started,
            "terminated_utc": terminated,
            "duration_seconds": duration,
            "reaped": True,
        },
        # -- the binding, fixed before the exit was known ----------------------------
        "assignment": dict(assignment),
        "command": list(argv),
        "execution_boundary": {"cwd": str(cwd), "run_root": str(run_root)},
        "runner_stdout_sha256": _sha256_text(stdout or ""),
        "runner_stderr_sha256": _sha256_text(stderr or ""),
        "runner_stdout_bytes": len((stdout or "").encode("utf-8")),
    }
    # Kept for the caller, and written only after termination.
    observation["_stdout"] = stdout or ""
    observation["_stderr"] = stderr or ""
    return observation


def write_observation(observation: dict[str, Any], target: Path) -> Path:
    """Persist the external observation beside the run, not inside its hashed summary."""
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {k: v for k, v in observation.items() if not k.startswith("_")}
    target.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return target


def verify_observation(observation: dict[str, Any], *, expected: dict[str, str],
                       phase_a: dict[str, Any],
                       technical_successful: bool) -> dict[str, Any]:
    """Judge an external observation against the record it is supposed to describe.

    This is the consumer side, and it is deliberately unforgiving about provenance: an observation
    that says it came from the child, or from the ledger, is not an external observation no matter
    what its ``returncode`` claims.
    """
    problems: list[str] = []
    if observation.get("observation_class") != "EXTERNAL":
        problems.append("OBSERVATION_IS_NOT_EXTERNAL")
    if observation.get("derived_from_producer_ledger") is not False:
        problems.append("OBSERVATION_DERIVED_FROM_LEDGER")
    if observation.get("derived_from_child_self_report") is not False:
        problems.append("OBSERVATION_DERIVED_FROM_CHILD_SELF_REPORT")
    term = observation.get("actual_termination") or {}
    if term.get("reaped") is not True:
        problems.append("TERMINATION_NOT_OBSERVED")
    exit_value = term.get("returncode")
    if not isinstance(exit_value, int):
        problems.append("TERMINATION_STATUS_ABSENT")

    assigned = observation.get("assignment") or {}
    identity_problems = {k: {"expected": v, "observed": assigned.get(k)}
                         for k, v in expected.items() if assigned.get(k) != v}

    # The observed exit must agree with the technical outcome the record describes. A record whose
    # technical stages all succeeded belongs to a process that exited zero; one with a failed stage
    # belongs to a process that exited nonzero. Disagreement means the observation describes a
    # different execution than the record does.
    contradiction = None
    if isinstance(exit_value, int) and not problems:
        expected_zero = bool(technical_successful)
        contradiction = (exit_value == 0) != expected_zero

    # The child's own self-report may differ from the observation; that is the *point* of having an
    # observer, and the record notes both rather than choosing the flattering one.
    internal = phase_a.get("enclosing_exit")
    return {
        "problems": problems,
        "identity_problems": identity_problems,
        "observed_exit": exit_value,
        "internal_proposed_exit": internal,
        "agrees_with_internal": (exit_value == internal) if isinstance(exit_value, int) else None,
        "contradicts_technical_outcome": contradiction,
        "acceptable": (not problems and not identity_problems and contradiction is False),
    }
