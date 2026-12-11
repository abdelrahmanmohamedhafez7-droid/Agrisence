"""G2 final binding A: assign the execution before spawning it, and observe how it terminated.

This is the entry the connected sequence uses. It does not reimplement the runner: it spawns the
reviewed entry point exactly as an operator would, waits for it to be reaped, and writes the external
termination observation beside the run.

Two records are produced, and the difference between them is the whole point of this module:

  * ``assignment.json`` -- what this run *will be*, written durably before the child exists. It names
    the candidate head/tree/parent, the run, both invocations, the mode, the exact command line, the
    execution boundary, the exact selected population and (A7-R5) the run-bound additive result
    location. Nothing in it depends on the exit or on anything the child produces.
  * ``external_termination_observation.json`` -- what actually happened, written only after the child
    is reaped.

The assignment is the authority Phase B compares against. Reconstructing it later from the
observation would make the check self-satisfying: a record that derives its expectation from the
thing it is judging can always agree with it.

A7-R5 (B2). The original entry built ``python -m a7h.r3_cli --mode host-only`` from a derived
assignment and could not carry an explicit one, so the authoritative campaign was dispatched outside
it and its package never received either record. The explicit modes (``readiness``,
``authoritative``, ``rehearsal``) are now accepted here: the owner-issued (or engineering) assignment
is loaded and shape-checked, the candidate is measured before the spawn and compared with it, the
population is measured from the selector authority and compared with the assignment's, the child is
``bash run_a7_r3.sh --<mode> <assignment>`` - the single reviewed entry point - and after the reap
the two records are placed into the screened package by an explicit, recorded packaging sequence
(``g02_supervisor.package_after_reap``). The derived host-only path is preserved unchanged.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from a7h import g02_supervisor as sup
from a7h import r3_gate


def _refuse(reason: str, **extra) -> int:
    print(json.dumps({"assigned": False, "dispatched": False, "reason": reason, **extra},
                     indent=2, default=str))
    return 65


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="a7h.g02_run")
    ap.add_argument("--run-root", help="required for host-only; for explicit modes it must equal "
                                       "the assignment's fresh_run_assignment when given")
    ap.add_argument("--run-id", help="required for host-only; for explicit modes it must equal the "
                                     "assignment's run_id when given")
    ap.add_argument("--supervisor-invocation", required=True)
    # The assignment is deliberately kept *outside* the run root. The runner refuses a run root that
    # is not empty, so an assignment written inside it would make the run impossible; and a document
    # that shares a directory with the evidence it describes is harder to point at as a separate
    # durable object. Its own committed path is the whole point.
    ap.add_argument("--assignment-path", required=True)
    ap.add_argument("--mode", default="host-only", choices=("host-only", *r3_gate.EXPLICIT_ASSIGNMENT_MODES))
    ap.add_argument("--assignment", help="the explicit r3_gate assignment document (owner-issued for "
                                         "authoritative; engineering-prepared for readiness/rehearsal)")
    a = ap.parse_args(argv)

    harness = Path(__file__).resolve().parents[1]
    explicit = a.mode in r3_gate.EXPLICIT_ASSIGNMENT_MODES

    # ------------------------------------------------------------------ the subject to spawn
    owner_assignment: dict | None = None
    owner_assignment_path: Path | None = None
    gate_assignment: r3_gate.Assignment | None = None
    if explicit:
        if not a.assignment:
            return _refuse("EXPLICIT_ASSIGNMENT_REQUIRED", mode=a.mode,
                           detail="readiness, authoritative and rehearsal execution require the "
                                  "explicit assignment document; nothing is derived from the checkout")
        owner_assignment_path = Path(a.assignment).resolve()
        if not owner_assignment_path.is_file():
            return _refuse("ASSIGNMENT_FILE_NOT_FOUND", assignment=str(owner_assignment_path))
        try:
            owner_assignment = json.loads(owner_assignment_path.read_text(encoding="utf-8"))
            gate_assignment = r3_gate.Assignment.from_dict(owner_assignment)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            return _refuse("ASSIGNMENT_NOT_ACCEPTED", detail=f"{type(exc).__name__}: {exc}")
        if gate_assignment.mode != a.mode:
            return _refuse("ASSIGNMENT_MODE_MISMATCH", assignment_mode=gate_assignment.mode,
                           requested_mode=a.mode)
        if a.mode == "rehearsal" and os.environ.get("A7_CENTRAL_R4_AUTHORIZATION"):
            return _refuse("REHEARSAL_MUST_NOT_SEE_AN_AUTHORIZATION_RECORD", mode=a.mode)
        run_id = gate_assignment.run_id
        run_root = Path(gate_assignment.fresh_run_assignment)
        repo = Path(gate_assignment.repository)
        if a.run_id and a.run_id != run_id:
            return _refuse("RUN_ID_DISAGREES_WITH_ASSIGNMENT", given=a.run_id, assigned=run_id)
        if a.run_root and Path(a.run_root) != run_root:
            return _refuse("RUN_ROOT_DISAGREES_WITH_ASSIGNMENT", given=a.run_root,
                           assigned=str(run_root))
        env_repo = os.environ.get("A7_REPO_ROOT")
        if env_repo and Path(env_repo) != repo:
            return _refuse("REPOSITORY_DISAGREES_WITH_ASSIGNMENT", environment=env_repo,
                           assigned=str(repo))
    else:
        if not a.run_root or not a.run_id:
            return _refuse("HOST_ONLY_REQUIRES_RUN_ROOT_AND_RUN_ID")
        run_id = a.run_id
        run_root = Path(a.run_root)
        repo = Path(os.environ.get("A7_REPO_ROOT") or "/home/user/Agrisence")

    # ------------------------------------------------------------------ freshness, no overwrite
    # An assignment that already exists is never silently replaced: re-writing one after an exit is
    # known would let a later document wear an earlier date.
    assignment_path = Path(a.assignment_path)
    if assignment_path.exists():
        return _refuse("ASSIGNMENT_ALREADY_EXISTS", assignment_path=str(assignment_path),
                       detail="an assignment already exists at this path; a new execution needs its "
                              "own, so a preserved one cannot be overwritten")
    # A run root that is not empty is not a fresh run. Refusing rather than clearing keeps this from
    # silently destroying historical evidence - the caller must use a unique path.
    if run_root.exists() and any(run_root.iterdir()):
        return _refuse("RUN_ROOT_NOT_EMPTY", run_root=str(run_root),
                       detail="the runner requires an empty run root; existing data is never "
                              "overwritten and a preserved package is never reused")
    from . import r3_cli  # noqa: PLC0415 - same package, imported for the selector authority
    evidence_target = r3_cli.EVIDENCE_ROOT / "bounded_readiness" / run_id
    if evidence_target.exists():
        return _refuse("EVIDENCE_TARGET_ALREADY_EXISTS", evidence_target=str(evidence_target),
                       detail="a package for this run id already exists; a run id is dispatched once")
    if (run_root / sup.OBSERVATION_NAME).exists():
        return _refuse("OBSERVATION_ALREADY_EXISTS", run_root=str(run_root))
    if not run_root.exists():
        # The runner's private-root validation requires an existing, executor-owned, mode-0700,
        # empty directory that is a direct child of /tmp; it is created here to that shape and the
        # child validates it again before writing anything.
        run_root.mkdir(mode=0o700)

    # ------------------------------------------------------------------ bind before spawn
    # Assigned before execution, from the checkout as it stands. These are the identities the
    # observation will carry, and they are not read back out of the child's own output.
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(repo), *args],
                              capture_output=True, text=True).stdout.strip()

    measured = {"candidate_head": git("rev-parse", "HEAD"),
                "candidate_tree": git("rev-parse", "HEAD^{tree}"),
                "candidate_parent": git("rev-parse", "HEAD^")}
    if explicit:
        assert gate_assignment is not None and owner_assignment is not None
        expected = {"candidate_head": gate_assignment.candidate_head,
                    "candidate_tree": gate_assignment.candidate_tree,
                    "candidate_parent": gate_assignment.candidate_parent}
        if measured != expected:
            return _refuse("CHECKOUT_IS_NOT_THE_ASSIGNED_CANDIDATE", measured=measured,
                           assigned=expected)
        manifest_path = Path(owner_assignment.get("control_manifest_path")
                             or r3_cli.CONTROL_MANIFEST_PATH)
    else:
        manifest_path = r3_cli.CONTROL_MANIFEST_PATH
    if not manifest_path.is_file():
        return _refuse("CONTROL_MANIFEST_ABSENT", manifest=str(manifest_path))

    # The exact population is *measured* from the selector authority, not declared here. A run that
    # named its own population could name one it happens to satisfy; this one names the controls the
    # mode's declaring modules actually contribute in the consumed manifest.
    try:
        spec = r3_cli.selector_specification(a.mode, manifest_path=manifest_path)
    except ValueError as exc:
        return _refuse("POPULATION_NOT_DERIVABLE", detail=str(exc))
    population_sha256 = r3_cli.population_digest(tuple(spec["selectors"]))
    if explicit:
        assert owner_assignment is not None
        assigned_population = list(owner_assignment.get("population") or [])
        if assigned_population != list(spec["selectors"]):
            return _refuse("ASSIGNED_POPULATION_IS_NOT_THE_MODE_SELECTOR_POPULATION",
                           assigned_count=len(assigned_population),
                           measured_count=len(spec["selectors"]))
        declared_digest = owner_assignment.get("population_sha256")
        if declared_digest and declared_digest != population_sha256:
            return _refuse("ASSIGNED_POPULATION_DIGEST_MISMATCH", assigned=declared_digest,
                           measured=population_sha256)
        if spec["manifest_sha256"] != owner_assignment.get("control_manifest_sha256"):
            return _refuse("ASSIGNED_MANIFEST_DIGEST_MISMATCH",
                           assigned=owner_assignment.get("control_manifest_sha256"),
                           measured=spec["manifest_sha256"])

    # Authoritative only: the owner authorization is verified *read-only* before the spawn. Nothing is
    # consumed here and nothing is dispatched on this result; the child re-evaluates the same record
    # on the real path. A refusal here means no child is ever started.
    authorization_preflight = None
    if a.mode == "authoritative":
        assert gate_assignment is not None
        allowed, code, _detail = r3_cli._authoritative_authorized(
            assignment=gate_assignment, manifest_path=manifest_path)
        authorization_preflight = {"record_accepted": bool(allowed), "reason_code": code,
                                   "evaluated_by": "a7h.r3_cli._authoritative_authorized (read-only, "
                                                   "parent process, before spawn)"}
        if not allowed:
            return _refuse("AUTHORIZATION_NOT_ESTABLISHED_BEFORE_SPAWN", reason_code=code,
                           detail="no child is started without an accepted owner authorization")

    if explicit:
        entry = harness / "run_a7_r3.sh"
        argv = ["bash", str(entry), f"--{a.mode}", str(owner_assignment_path)]
    else:
        argv = [sys.executable, "-m", "a7h.r3_cli", "--mode", a.mode]

    # The run-bound additive result location (A7-R5 B1), derived from the subject's evidence
    # directory by the same function the finalizer and its writer use. Fixed here, before the run
    # exists, so the finalizer later compares against an assignment that predates the result.
    from . import r3_finalize  # noqa: PLC0415
    try:
        evidence_rel = evidence_target.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        evidence_rel = ""
    additive_rel = r3_finalize.assigned_result_rel(evidence_rel)
    inventory_rel = r3_finalize.assigned_inventory_rel(evidence_rel)

    assignment = {
        "schema": sup.ASSIGNMENT_SCHEMA,
        "assignment_class": "INDEPENDENT_PREEXECUTION",
        "assigned_by": "a7h.g02_run.main (parent process, before spawn)",
        "derived_from_observation": False,
        "derived_from_phase_a": False,
        **measured,
        "run_id": run_id,
        # The keys the verifier compares by. The producer invocation is the identity the run record
        # carries; the supervisor invocation is recorded separately, because it is a *different*
        # process and conflating the two would make the supervisor's identity unverifiable.
        "invocation_id": f"{run_id}-producer-1",
        "producer_invocation_id": f"{run_id}-producer-1",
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
            "population_sha256": population_sha256,
            "consumed_manifest_sha256": spec["manifest_sha256"],
            "consumed_manifest_path": str(manifest_path),
            "source": ("a7h.r3_cli.selector_specification for this mode over the consumed "
                       "control manifest; measured, not declared"),
        },
        "repository": str(repo),
        "evidence_root_repo_relative": evidence_rel,
        "additive_result": {
            "repo_relative_path": additive_rel,
            "outside_evidence_directory": bool(additive_rel) and not additive_rel.startswith(
                evidence_rel + "/"),
            "assigned_by": "a7h.g02_run.main (parent process, before spawn)",
            "derivation": "a7h.r3_finalize.assigned_result_rel(evidence_root_repo_relative)",
        },
        "expected_inventory": {"repo_relative_path": inventory_rel,
                               "derivation": "a7h.r3_finalize.assigned_inventory_rel"},
        "assignment_path": str(assignment_path),
        "assigned_utc": sup._utc(),
    }
    if explicit:
        assert owner_assignment is not None and owner_assignment_path is not None
        assignment["explicit_assignment"] = {
            "path": str(owner_assignment_path),
            "sha256": hashlib.sha256(owner_assignment_path.read_bytes()).hexdigest(),
            "schema": owner_assignment.get("schema"),
            "toolchain_root": gate_assignment.private_runtime_assignment,
            "approved_execution_mode": gate_assignment.approved_execution_mode,
        }
    if authorization_preflight is not None:
        assignment["authorization_preflight"] = authorization_preflight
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
           "A7_HARNESS_ROOT": str(harness),
           "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": f"{harness}:{os.environ.get('A7_PYLIB', '/tmp/a7pylib')}"}
    if explicit:
        assert gate_assignment is not None
        env["A7_TOOLCHAIN_ROOT"] = gate_assignment.private_runtime_assignment
        env.setdefault("A7_PYLIB", str(Path(gate_assignment.private_runtime_assignment) / "pylib"))
        env["PYTHONPATH"] = f"{harness}:{env['A7_PYLIB']}"
    if a.mode == "rehearsal":
        env.pop("A7_CENTRAL_R4_AUTHORIZATION", None)

    observation = sup.supervise(
        argv=argv,
        cwd=harness, env=env, run_root=run_root, assignment=assignment,
        assignment_sha256=assignment_sha256)

    # The observation is written only now, after the child is gone, and the package receives both
    # records through the explicit post-reap sequence.
    packaging = sup.package_after_reap(
        run_root=run_root, evidence_target=evidence_target, repo=repo,
        assignment_path=assignment_path, assignment_sha256=assignment_sha256,
        observation=observation, run_id=run_id, supervisor_invocation=a.supervisor_invocation)

    print(json.dumps({
        "supervisor_invocation": a.supervisor_invocation,
        "mode": a.mode,
        "run_root": str(run_root),
        "observed_returncode": observation["actual_termination"]["returncode"],
        "signalled": observation["actual_termination"]["signalled"],
        "reaped": observation["actual_termination"]["reaped"],
        "observation_path": str(run_root / sup.OBSERVATION_NAME),
        "assignment_path": str(assignment_path),
        "assignment_sha256_before_spawn": assignment_sha256,
        "post_reap_packaging": packaging,
        "assignment": assignment,
        "runner_stdout_tail": (observation.get("_stdout") or "").strip().splitlines()[-6:],
    }, indent=2, default=str))
    return 0 if packaging.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
