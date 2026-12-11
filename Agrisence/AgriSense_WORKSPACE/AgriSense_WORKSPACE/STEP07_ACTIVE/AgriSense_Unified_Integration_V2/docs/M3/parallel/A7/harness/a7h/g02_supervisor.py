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

``assignment.json`` is the fifth thing, and it is written *before* the child exists. Without it the
only durable record of what the run was supposed to be would be inside the observation that reports
what happened - so a run could never be checked against anything but itself. ``verify_assignment`` is
the consumer: it judges a run against a document that predates it.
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

#: The pre-execution assignment. Its schema is distinct from the observation's on purpose: the two
#: records have opposite temporal relationships to the run, and a reader that could confuse them
#: would defeat the reason the assignment exists.
ASSIGNMENT_SCHEMA = "a7-preexecution-assignment/1"
ASSIGNMENT_NAME = "assignment.json"


def _utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def supervise(*, argv: list[str], cwd: Path, env: dict[str, str], run_root: Path,
              assignment: dict[str, str],
              assignment_sha256: str | None = None) -> dict[str, Any]:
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
        # This is a *copy* of the identities the assignment already fixed on disk. It is carried so
        # the observation is self-describing, never so it can serve as the assignment.
        "assignment": dict(assignment),
        "assignment_path": assignment.get("assignment_path"),
        # The digest of the exact bytes of the assignment file as they stood *before the child was
        # spawned*. This is what makes the published assignment provable: the observation attests to
        # a document that already existed, and re-hashing the published copy must reproduce this
        # value. Without it, a reader has only the file's word for its own age.
        "assignment_sha256_before_spawn": assignment_sha256,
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


PACKAGING_SCHEMA = "a7-post-reap-packaging/1"
PACKAGING_NAME = "post_reap_packaging.json"
CHILD_STDOUT_NAME = "supervisor_child_stdout.txt"
CHILD_STDERR_NAME = "supervisor_child_stderr.txt"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _place(target: Path, data: bytes) -> dict[str, Any]:
    """Create ``target`` exclusively with ``data``. An existing file is a refusal, never overwritten."""
    fd = os.open(str(target), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
    return {"name": target.name, "sha256": _sha256_bytes(data), "bytes": len(data)}


def package_after_reap(*, run_root: Path, evidence_target: Path, repo: Path,
                       assignment_path: Path, assignment_sha256: str,
                       observation: dict[str, Any], run_id: str,
                       supervisor_invocation: str) -> dict[str, Any]:
    """The explicit post-reap packaging sequence (A7-R5 B2).

    After the child is reaped - and only then - the supervising parent places into the run root and
    into the child's screened package exactly four objects: the external termination observation,
    a byte-identical copy of the pre-execution assignment (its digest was fixed before the spawn and
    is re-verified here), and the child's captured stdout and stderr. It then screens the package,
    records what it did in ``post_reap_packaging.json`` (naming the manifest it is about to replace
    and the exact bytes it added), and regenerates ``MANIFEST.sha256`` with the runner's own writer.

    Nothing already in the package is modified: every placement is an exclusive create, Phase A's
    digests are untouched, and the manifest replacement is stated in a record that the new manifest
    lists. A package the child never produced receives nothing; the records then stay in the run
    root and the result says so.
    """
    sequence: list[str] = []
    report: dict[str, Any] = {"ok": False, "run_root": str(run_root),
                              "evidence_target": str(evidence_target), "sequence": sequence}
    observation_payload = (json.dumps({k: v for k, v in observation.items()
                                       if not k.startswith("_")}, indent=2, sort_keys=True)
                           + "\n").encode("utf-8")
    assignment_bytes = assignment_path.read_bytes()
    if _sha256_bytes(assignment_bytes) != assignment_sha256:
        report["error"] = "ASSIGNMENT_BYTES_CHANGED_SINCE_SPAWN"
        return report
    stdout_bytes = (observation.get("_stdout") or "").encode("utf-8")
    stderr_bytes = (observation.get("_stderr") or "").encode("utf-8")
    if (_sha256_bytes(stdout_bytes) != observation.get("runner_stdout_sha256")
            or _sha256_bytes(stderr_bytes) != observation.get("runner_stderr_sha256")):
        report["error"] = "CHILD_STREAMS_DO_NOT_MATCH_THE_OBSERVATION"
        return report
    placements = ((OBSERVATION_NAME, observation_payload, "observation_written"),
                  (ASSIGNMENT_NAME, assignment_bytes, "assignment_copied"),
                  (CHILD_STDOUT_NAME, stdout_bytes, "child_stdout_written"),
                  (CHILD_STDERR_NAME, stderr_bytes, "child_stderr_written"))
    try:
        run_root.mkdir(parents=True, exist_ok=True)
        for name, data, step in placements:
            _place(run_root / name, data)
            sequence.append(step)
        report["run_root_records"] = {name: _sha256_bytes(data) for name, data, _ in placements}
        if not evidence_target.is_dir():
            report["packaged"] = False
            report["note"] = ("the child produced no package; the records stay in the run root and "
                              "no manifest was regenerated")
            report["ok"] = True
            return report
        from . import r3_cli, r3_evidence  # noqa: PLC0415 - same package
        manifest_path = evidence_target / r3_evidence.MANIFEST_SELF_NAME
        manifest_before = (_sha256_bytes(manifest_path.read_bytes()) if manifest_path.is_file()
                           else None)
        added = []
        for name, data, _step in placements:
            added.append(_place(evidence_target / name, data))
        sequence.append("records_placed_in_package")
        screening = r3_evidence.screen_tree(evidence_target).as_dict()
        sequence.append("screened")
        record = {
            "schema": PACKAGING_SCHEMA,
            "run_id": run_id,
            "supervisor_invocation_id": supervisor_invocation,
            "packaged_by": "a7h.g02_supervisor.package_after_reap (parent process, after reap)",
            "packaged_by_child": False,
            "manifest_sha256_before": manifest_before,
            "added": added,
            "screening": {"ok": screening.get("ok"),
                          "reason_codes": screening.get("reason_codes"),
                          "checks": screening.get("checks")},
            "phase_a_digests_untouched": True,
            "sequence": list(sequence) + ["packaging_recorded", "manifest_regenerated"],
            "recorded_utc": _utc(),
        }
        record_bytes = (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8")
        _place(run_root / PACKAGING_NAME, record_bytes)
        _place(evidence_target / PACKAGING_NAME, record_bytes)
        sequence.append("packaging_recorded")
        r3_cli.write_package_manifest(evidence_target)
        sequence.append("manifest_regenerated")
        entries, parsed = r3_evidence.parse_manifest(manifest_path.read_text(encoding="utf-8"))
        verification = r3_evidence.verify_manifest(
            repo=repo, evidence_root=evidence_target, entries=entries,
            require_staged=False, require_committed=False).as_dict()
        report.update({
            "packaged": True,
            "manifest_sha256_before": manifest_before,
            "manifest_sha256_after": _sha256_bytes(manifest_path.read_bytes()),
            "added": added,
            "screening_ok": screening.get("ok"),
            "screening_reason_codes": screening.get("reason_codes"),
            "manifest_verification_ok": bool(parsed.ok and verification.get("ok")),
            "manifest_entries": len(entries),
            "packaging_record_sha256": _sha256_bytes(record_bytes),
        })
        report["ok"] = bool(screening.get("ok") and parsed.ok and verification.get("ok"))
        if not report["ok"]:
            report["error"] = "PACKAGE_NOT_CLEAN_AFTER_PACKAGING"
        return report
    except FileExistsError as exc:
        report["error"] = f"REFUSED_TO_OVERWRITE: {exc.filename}"
        return report
    except OSError as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        return report


def write_observation(observation: dict[str, Any], target: Path) -> Path:
    """Persist the external observation beside the run, not inside its hashed summary."""
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {k: v for k, v in observation.items() if not k.startswith("_")}
    target.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return target


def write_assignment(assignment: dict[str, Any], target: Path) -> Path:
    """Persist the assignment durably, before the child is spawned.

    Writes to a temporary name and then renames, so a crash during assignment cannot leave a partial
    document that a later reader would treat as the authority for a run that did happen.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(assignment, indent=2, sort_keys=True) + "\n"
    scratch = target.with_suffix(".json.partial")
    scratch.write_text(payload, encoding="utf-8")
    os.replace(scratch, target)
    return target


def load_assignment(path: Path) -> dict[str, Any] | None:
    """Read an assignment, or None when it is absent or unreadable.

    Absence is returned rather than raised: the caller decides whether a missing assignment is a
    refusal, and it always is on the real path.
    """
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def verify_assignment(assignment: dict[str, Any] | None, *, expected: dict[str, str],
                      observation: dict[str, Any] | None = None,
                      phase_a: dict[str, Any] | None = None) -> dict[str, Any]:
    """Judge a run against an assignment that was written before the run existed.

    ``expected`` carries the identities the *caller* of Phase B fixed independently - the candidate,
    tree, parent, run, both invocations and mode. The assignment must agree with all of them, must
    describe itself as a pre-execution record, and must be the same document the observation was
    launched under. Any disagreement is a refusal, not a preference: an assignment that can be
    re-pointed after the exit is known is not an assignment.
    """
    problems: list[str] = []

    if not assignment:
        return {"problems": ["ASSIGNMENT_MISSING"], "identity_problems": {},
                "acceptable": False, "checked_fields": []}

    if assignment.get("schema") != ASSIGNMENT_SCHEMA:
        problems.append("ASSIGNMENT_SCHEMA_UNRECOGNISED")
    if assignment.get("assignment_class") != "INDEPENDENT_PREEXECUTION":
        problems.append("ASSIGNMENT_IS_NOT_PREEXECUTION")
    # An assignment derived from the observation or from Phase A is a later record wearing an earlier
    # date. Both flags exist so that claim is checkable rather than assumed.
    if assignment.get("derived_from_observation") is not False:
        problems.append("ASSIGNMENT_DERIVED_FROM_OBSERVATION")
    if assignment.get("derived_from_phase_a") is not False:
        problems.append("ASSIGNMENT_DERIVED_FROM_PHASE_A")

    # Every identity the caller fixed must be present here. A field the assignment omits is a field
    # nobody assigned, so it is reported as missing rather than skipped.
    identity_problems: dict[str, dict[str, Any]] = {}
    for field, want in expected.items():
        got = assignment.get(field)
        if got != want:
            identity_problems[field] = {"expected": want, "assigned": got}

    # The exact population is part of the assignment, not a property read off the package later.
    population = assignment.get("assigned_population") or {}
    if not population.get("control_ids"):
        problems.append("ASSIGNMENT_HAS_NO_POPULATION")
    if not population.get("consumed_manifest_sha256"):
        problems.append("ASSIGNMENT_HAS_NO_CONSUMED_MANIFEST")
    if not assignment.get("command"):
        problems.append("ASSIGNMENT_HAS_NO_COMMAND")
    boundary = assignment.get("execution_boundary") or {}
    if not boundary.get("cwd") or not boundary.get("run_root"):
        problems.append("ASSIGNMENT_HAS_NO_EXECUTION_BOUNDARY")

    # The observation was spawned with this assignment. Comparing the two is what ties the document
    # that predates the run to the process that actually ran: an observation carrying different
    # identities describes a different execution.
    observation_problems: dict[str, dict[str, Any]] = {}
    if observation is not None:
        carried = observation.get("assignment") or {}
        for field in ("candidate_head", "candidate_tree", "candidate_parent", "run_id",
                      "invocation_id", "producer_invocation_id", "supervisor_invocation_id",
                      "mode"):
            if carried.get(field) != assignment.get(field):
                observation_problems[field] = {"assignment": assignment.get(field),
                                               "observation": carried.get(field)}
        if (observation.get("command") or []) != (assignment.get("command") or []):
            observation_problems["command"] = {"assignment": assignment.get("command"),
                                               "observation": observation.get("command")}
        if (observation.get("execution_boundary") or {}) != boundary:
            observation_problems["execution_boundary"] = {
                "assignment": boundary, "observation": observation.get("execution_boundary")}

    # Phase A must describe the run the assignment named, if a record is supplied.
    phase_a_problems: dict[str, dict[str, Any]] = {}
    if phase_a is not None:
        for field, key in (("candidate", "candidate_head"),
                           ("candidate_tree", "candidate_tree"),
                           ("run_id", "run_id"),
                           ("invocation_id", "producer_invocation_id"),
                           ("mode", "mode")):
            if phase_a.get(field) != assignment.get(key):
                phase_a_problems[field] = {"assignment": assignment.get(key),
                                           "record": phase_a.get(field)}

    return {
        "problems": problems,
        "identity_problems": identity_problems,
        "observation_problems": observation_problems,
        "phase_a_problems": phase_a_problems,
        "checked_fields": sorted(expected),
        "assignment_path": assignment.get("assignment_path"),
        "assigned_utc": assignment.get("assigned_utc"),
        "population_control_count": len(population.get("control_ids") or []),
        "consumed_manifest_sha256": population.get("consumed_manifest_sha256"),
        "acceptable": not problems and not identity_problems and not observation_problems
        and not phase_a_problems,
    }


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
    # ``isinstance(True, int)`` is True in Python, so a boolean returncode passed every previous
    # check: the observation could say ``true`` and be read as exit 1. The type test has to exclude
    # bool explicitly, and the other three fields have to be tested at all - only ``reaped`` was.
    if isinstance(exit_value, bool) or not isinstance(exit_value, int):
        problems.append("TERMINATION_STATUS_ABSENT")
    for field in ("reaped", "signalled", "succeeded"):
        if not isinstance(term.get(field), bool):
            problems.append(f"TERMINATION_FIELD_NOT_BOOLEAN:{field}")
    # The three fields describe one event, so they have to agree with each other and with the code.
    if isinstance(exit_value, int) and not isinstance(exit_value, bool):
        signalled = term.get("signalled")
        succeeded = term.get("succeeded")
        code_signal = term.get("signal")
        if signalled is False:
            # A normal exit has no signal number, and a nonzero code is not a signal.
            if code_signal is not None:
                problems.append("TERMINATION_SIGNAL_PRESENT_WITHOUT_SIGNAL_FLAG")
            if exit_value < 0:
                problems.append("TERMINATION_NEGATIVE_CODE_WITHOUT_SIGNAL_FLAG")
        elif signalled is True:
            # A signalled process reports a negative returncode and a positive signal number, and it
            # cannot have succeeded.
            if isinstance(code_signal, bool) or not isinstance(code_signal, int) or code_signal <= 0:
                problems.append("TERMINATION_SIGNAL_VALUE_INVALID")
            if exit_value >= 0:
                problems.append("TERMINATION_SIGNAL_WITHOUT_NEGATIVE_CODE")
            if succeeded is True:
                problems.append("TERMINATION_SIGNALLED_BUT_SUCCEEDED")
        if isinstance(succeeded, bool) and not isinstance(exit_value, bool):
            if succeeded != (exit_value == 0):
                problems.append("TERMINATION_SUCCEEDED_DISAGREES_WITH_CODE")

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
