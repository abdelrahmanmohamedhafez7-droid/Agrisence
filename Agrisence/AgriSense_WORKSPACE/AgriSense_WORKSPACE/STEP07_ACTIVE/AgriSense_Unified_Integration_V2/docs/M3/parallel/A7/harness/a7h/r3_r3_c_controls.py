"""Residual C refusal controls: Phase A completeness and Phase B verification.

Each control builds an isolated fixture - a throwaway git repository plus a run directory - and calls
the real ``r3_finalize.finalize``. Nothing here reimplements a check or asserts on a helper: the
finalizer's own reason codes are what is measured, and the finalizer's own ``_fetch_into_scratch``
pulls the evidence out of a local bare "remote" so the byte-level path really runs.

The local bare repository is a fixture, never a real remote reference: no remote ref is created,
moved or deleted by any of this.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve()
A7_ROOT = HERE.parents[2]
_GUESS = HERE.parents[10]
REPO_ROOT = Path(subprocess.run(["git", "-C", str(_GUESS), "rev-parse", "--show-toplevel"],
                                capture_output=True, text=True).stdout.strip() or _GUESS)

BASE = Path("/tmp/a7r3c")
#: The fixture repository is laid out at the same paths the finalizer recognises, so the finalizer's
#: own rules apply without being weakened for the test. Building the fixture somewhere else would
#: have needed the evidence roots relaxed, which is the sort of accommodation that hides defects.
SCOPE_REL = ("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
             "AgriSense_Unified_Integration_V2")
EVIDENCE_REL = (f"{SCOPE_REL}/docs/M3/parallel/A7/development/"
                "r3_r3_finite_residual_closure/residual_c_finalization/fixture_run")


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          check=True).stdout.strip()


def _build_fixture(root: Path) -> dict[str, Any]:
    """A disposable repository, a bare "remote" holding it, and a run directory with evidence."""
    if root.exists():
        shutil.rmtree(root)
    repo = root / "repo"
    remote = root / "remote.git"
    repo.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    for key, value in (("user.email", "a7@example.invalid"), ("user.name", "A7 fixture")):
        _git(repo, "config", key, value)
    (repo / SCOPE_REL).mkdir(parents=True, exist_ok=True)
    (repo / SCOPE_REL / "keep.txt").write_text("baseline\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "baseline")
    candidate = _git(repo, "rev-parse", "HEAD")
    candidate_tree = _git(repo, "rev-parse", "HEAD^{tree}")

    run_dir = repo / EVIDENCE_REL
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "artifact.json").write_text('{"ok": true}\n')
    (run_dir / "evidence.json").write_text('{"phase": "fixture"}\n')
    # Every artifact the host-only mode obliges a package to carry, as fixture stage records. Phase
    # B asks for their presence independently of the digest loop, so a package without them is
    # refused for incompleteness before the predicates these controls are about are reached.
    from a7h import r3_finalize  # noqa: PLC0415

    for name in r3_finalize.mode_required_artifacts("host-only"):
        if name.endswith(".json") and name not in (r3_finalize.PHASE_A_NAME,
                                                   r3_finalize.RUN_SUMMARY_NAME,
                                                   r3_finalize.TERMINAL_RECORD_NAME,
                                                   r3_finalize.TERMINAL_COMPLETION_NAME):
            (run_dir / name).write_text(json.dumps({"fixture": True, "stage_record": name,
                                                    "ok": True}, indent=2) + "\n")
        elif name == "collection.txt":
            (run_dir / name).write_text("tests/test_fixture.py::test_one\n")
    # The artifacts the *assigned* selected controls oblige the package to carry, measured from the
    # consumed control manifest over the host-only population the selector authority derives.
    from a7h import r3_cli  # noqa: PLC0415

    spec = r3_cli.selector_specification("host-only", manifest_path=r3_cli.CONTROL_MANIFEST_PATH)
    selected = r3_finalize.selected_control_artifacts(
        manifest_path=r3_cli.CONTROL_MANIFEST_PATH,
        assigned_control_ids=sorted(spec["control_to_selector"]))
    for rel in selected["selected_control_artifact_population"]:
        target = run_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_text(json.dumps({"fixture": True, "selected_control_artifact": rel},
                                         indent=2) + "\n")
    # Host-only is the one mode this fixture can honestly represent: it has no adapter, broker or
    # namespace, and Phase B derives the mandatory stage population from the mode it is told.
    summary = {
        "mode": "host-only", "run_id": run_dir.name, "candidate": candidate,
        "candidate_tree": candidate_tree, "candidate_parent": _git(repo, "rev-parse", "HEAD^")
        if _git(repo, "rev-list", "--count", "HEAD") != "1" else candidate,
        "population": list(spec["selectors"]) if "selectors" in spec else ["node"] * 3,
        "executed_controls": sorted(spec["control_to_selector"]),
        "certified": False, "certification_reason": "fixture",
        # A real run summary always carries these; Phase A refuses a record that cannot state them.
        "invocation_id": f"{run_dir.name}-producer-0",
        "enclosing_exit": 0,
        "mandatory_stage_outcomes": {
            stage: {"attempted": True, "ok": True, "reason": "OK", "exit_code": 0}
            for stage in ("ENTRY_GATE", "TEST_COLLECTION", "TEST_PRODUCER", "SEMANTIC_VERIFIER",
                          "EVIDENCE_SCREENING", "EVIDENCE_COPY", "MANIFEST_COMPLETENESS")
        },
        "protected_reference_disposition": {"checked": 0, "all_verified": True},
        "stray_containment_disposition": {"expected": "", "verified": True},
    }
    (run_dir / "run_summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    record = r3_finalize.write_phase_a(run_dir, summary=summary, verification={"fixture": True},
                                       why="fixture phase A")
    # Phase B refuses unconditionally without a pre-execution assignment, its pinned digest, an
    # external termination observation attesting that digest, and the digest-bound terminal
    # records. The fixture writes honest, self-consistent ones *before* the manifest so the manifest
    # lists them; the predicates these controls are about are all behind those gates.
    pins = _phase_b_records(run_dir, summary, record, spec=spec)
    # The manifest describes the run directory, which is the unit Phase B verifies.
    _rewrite_manifest(run_dir)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "evidence")
    # The evidence boundary is the commit that actually carries the published artifacts. Phase B
    # reads the manifest and the artifacts at this commit, not at the local working head.
    boundary = _git(repo, "rev-parse", "HEAD")
    boundary_tree = _git(repo, "rev-parse", "HEAD^{tree}")
    required = list(dict.fromkeys(list(r3_finalize.mode_required_artifacts("host-only"))
                                  + ["assignment.json", r3_finalize.EXTERNAL_OBSERVATION_NAME]
                                  + list(selected["selected_control_artifact_population"])))
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    _git(repo, "remote", "add", "fixture", str(remote))
    _git(repo, "push", "-q", "fixture", "main:refs/heads/evidence")
    # The frozen protected references and the contained stray head, seeded from the local object
    # store into the disposable remote. Phase B observes them fresh from the origin it was granted;
    # a fixture origin without them would refuse for a reason that is not the control's.
    from a7h import r3_gate  # noqa: PLC0415
    for ref_name, sha in {**r3_gate.FROZEN_PROTECTED_REFS,
                          "arena/2992a1da-agrisense": r3_gate.STRAY_CONTAINMENT_HEAD}.items():
        _git(REPO_ROOT, "push", "-q", str(remote), f"{sha}:refs/heads/{ref_name}")
        landed = _git(remote, "rev-parse", "--verify", f"refs/heads/{ref_name}")
        if landed != sha:
            raise RuntimeError(f"fixture seed did not land for {ref_name}: {landed}")
    fixture = {"repo": repo, "remote": remote, "run_dir": run_dir, "candidate": candidate,
               "candidate_tree": candidate_tree, "boundary": boundary,
               "boundary_tree": boundary_tree, "pins": pins, "required": required}
    _publish_inventory(fixture)
    return fixture


def _publish_inventory(fixture: dict[str, Any]) -> None:
    """Publish the independent expected inventory for the package at the current boundary.

    Rows are measured from the files as they stand, exactly as an independent party would measure
    them, and the document is committed on top of the boundary as its own pinned commit. Phase B
    fetches it from the authenticated object store at that commit and compares the package against
    it; the pins are refreshed so the finalizer is always told about *this* inventory.
    """
    import hashlib  # noqa: PLC0415

    repo, run_dir = fixture["repo"], fixture["run_dir"]
    inventory_name = "INVENTORY.json"
    rows = []
    for path in sorted(run_dir.rglob("*")):
        if path.is_file() and path.name != inventory_name:
            rel = path.relative_to(run_dir).as_posix()
            rows.append({"path": rel, "repo_relative_path": f"{EVIDENCE_REL}/{rel}",
                         "byte_size": path.stat().st_size,
                         "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                         "required": rel in fixture["required"],
                         "self_referential": rel == "MANIFEST.sha256"})
    inventory = {"schema": "a7-independent-expected-inventory/1",
                 "inventory_class": "INDEPENDENT_EXPECTED",
                 "run_id": run_dir.name, "execution_candidate": fixture["candidate"],
                 "evidence_boundary": {"commit": fixture["boundary"],
                                       "tree": fixture["boundary_tree"]},
                 "evidence_root_repo_relative": EVIDENCE_REL,
                 "required_artifact_names": list(fixture["required"]),
                 "required_count": len(fixture["required"]),
                 "artifact_count": len(rows), "artifacts": rows,
                 "derived_from_fetched_remote": False}
    inventory_path = run_dir / inventory_name
    inventory_path.write_text(json.dumps(inventory, indent=2, sort_keys=True) + "\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "inventory")
    fixture["pins"].update({
        "independent_inventory_path": inventory_path,
        "expected_inventory_sha256": hashlib.sha256(inventory_path.read_bytes()).hexdigest(),
        "expected_inventory_commit": _git(repo, "rev-parse", "HEAD"),
        "expected_inventory_tree": _git(repo, "rev-parse", "HEAD^{tree}"),
        "expected_inventory_repo_relpath": f"{EVIDENCE_REL}/{inventory_name}",
    })
    _git(repo, "push", "-q", "fixture", "main:refs/heads/evidence")


def _phase_b_records(run_dir: Path, summary: dict[str, Any], record: dict[str, Any], *,
                     spec: dict[str, Any]) -> dict[str, Any]:
    """Assignment, external observation and terminal records for the fixture run.

    Each is written the way the real producer writes it and bound the way Phase B reads it: the
    assignment fixes the identities the summary carries, the observation echoes the assignment and
    attests the digest of the bytes actually on disk, and the terminal records bind to the Phase A
    record and to the summary bytes beside it. The committed-artifact row is a labelled synthetic
    success, because Phase B's exit binding permits neither a failed row with a zero exit nor a
    nonzero exit with successful Phase A stages; nothing here certifies and nothing is published
    beyond the disposable remote.
    """
    import hashlib  # noqa: PLC0415

    from a7h import g02_supervisor, r3_cli, r3_finalize  # noqa: PLC0415

    invocation = str(summary["invocation_id"])
    command = [sys.executable, "-m", "a7h.r3_cli", "--mode", str(summary["mode"])]
    boundary = {"cwd": str(HERE.parent), "run_root": str(run_dir)}
    assignment = {
        "schema": g02_supervisor.ASSIGNMENT_SCHEMA,
        "assignment_class": "INDEPENDENT_PREEXECUTION",
        "assigned_by": "a7h.r3_r3_c_controls (fixture parent, before the record was judged)",
        "derived_from_observation": False, "derived_from_phase_a": False,
        "candidate_head": summary["candidate"], "candidate_tree": summary["candidate_tree"],
        "candidate_parent": summary["candidate_parent"], "run_id": summary["run_id"],
        "invocation_id": invocation, "producer_invocation_id": invocation,
        "supervisor_invocation_id": f"{summary['run_id']}-supervisor-0",
        "mode": str(summary["mode"]), "command": command, "execution_boundary": boundary,
        # The population is measured from the selector authority over the consumed control
        # manifest, exactly as the real supervisor measures it; Phase B re-derives it and compares.
        "assigned_population": {
            "control_count": spec["control_count"], "selector_count": spec["selector_count"],
            "module_membership": list(spec["module_membership"]),
            "control_ids": sorted(spec["control_to_selector"]),
            "control_to_selector": dict(spec["control_to_selector"]),
            "consumed_manifest_sha256": spec["manifest_sha256"],
            "consumed_manifest_path": str(r3_cli.CONTROL_MANIFEST_PATH),
            "source": "a7h.r3_cli.selector_specification for host-only over the consumed manifest"},
        "assignment_path": str(run_dir / "assignment.json"),
        "assigned_utc": g02_supervisor._utc(),
    }
    assignment_path = g02_supervisor.write_assignment(assignment, run_dir / "assignment.json")
    raw = assignment_path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    observation = {
        "schema": g02_supervisor.OBSERVATION_SCHEMA, "observation_class": "EXTERNAL",
        "observed_by": "a7h.r3_r3_c_controls (fixture parent)",
        "derived_from_producer_ledger": False, "derived_from_child_self_report": False,
        "actual_termination": {"returncode": 0, "signalled": False, "signal": None,
                               "succeeded": True, "reaped": True},
        "assignment": dict(assignment), "assignment_path": assignment["assignment_path"],
        "assignment_sha256_before_spawn": digest,
        "command": command, "execution_boundary": boundary,
    }
    g02_supervisor.write_observation(observation, run_dir / r3_finalize.EXTERNAL_OBSERVATION_NAME)
    summary_bytes = (run_dir / r3_finalize.RUN_SUMMARY_NAME).read_bytes()
    binding = {
        "phase_a_outcome_digest": record.get("outcome_digest"),
        "run_summary_digest": record.get("run_summary_digest"),
        "summary_sha256": hashlib.sha256(summary_bytes).hexdigest(),
        "candidate": record.get("candidate"), "candidate_tree": record.get("candidate_tree"),
        "run_id": record.get("run_id"), "invocation_id": record.get("invocation_id"),
        "mode": record.get("mode"),
    }
    ok_row = {"attempted": True, "ok": True, "reason": "OK", "exit_code": 0}
    pending = {"attempted": False, "ok": False, "pending": True, "reason": "NOT_YET_MEASURED"}
    terminal = {"EVIDENCE_COPY": dict(ok_row), "EVIDENCE_SCREENING": dict(ok_row),
                "MANIFEST_COMPLETENESS": dict(pending),
                "COMMITTED_ARTIFACT_VERIFICATION": dict(pending),
                "ENCLOSING_PROCESS": dict(pending), "binding": binding}
    terminal_path = run_dir / r3_finalize.TERMINAL_RECORD_NAME
    terminal_path.write_text(json.dumps(terminal, indent=2, sort_keys=True) + "\n")
    completion = {
        "MANIFEST_COMPLETENESS": dict(ok_row),
        "COMMITTED_ARTIFACT_VERIFICATION": {**ok_row, "synthetic_fixture_record": True,
                                            "note": "fixture; nothing here certifies"},
        "ENCLOSING_PROCESS": dict(ok_row),
        "terminal_record_sha256": hashlib.sha256(terminal_path.read_bytes()).hexdigest(),
        "binding": binding,
    }
    (run_dir / r3_finalize.TERMINAL_COMPLETION_NAME).write_text(
        json.dumps(completion, indent=2, sort_keys=True) + "\n")
    return {"assignment": assignment, "assignment_raw_bytes": raw,
            "expected_assignment_sha256": digest, "external_observation": observation,
            "expected_parent": summary["candidate_parent"],
            "expected_supervisor_invocation": assignment["supervisor_invocation_id"],
            "expected_mode": str(summary["mode"]),
            "control_manifest_path": Path(r3_cli.CONTROL_MANIFEST_PATH),
            "assigned_control_ids": sorted(spec["control_to_selector"]),
            "assigned_selector_mapping": dict(spec["control_to_selector"])}


def _finalize(fixture: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    from a7h import r3_finalize, r3_gate  # noqa: PLC0415

    # The publication authority is fixed for the real repository. A disposable fixture is only
    # permitted when it explicitly grants its own local origin and declares its own root, and the
    # isolation of that grant is verified before any Git operation runs.
    os.environ[r3_finalize.FIXTURE_AUTHORITY_ENV] = str(fixture["remote"])
    os.environ[r3_finalize.FIXTURE_ROOT_ENV] = str(fixture["repo"].parent)
    kwargs = {
        "run_dir": fixture["run_dir"],
        "evidence_dir": fixture["run_dir"],
        "repo": fixture["repo"],
        "origin": str(fixture["remote"]),
        "publication_target": "refs/heads/evidence",
        "expected_candidate": fixture["candidate"],
        "expected_tree": fixture["candidate_tree"],
        "expected_run_id": fixture["run_dir"].name,
        "expected_invocation_id": f"{fixture['run_dir'].name}-producer-0",
        # Phase B must read the artifacts at an independently established boundary, never at
        # whatever the publication head happens to hold.
        "expected_boundary": (fixture["boundary"], fixture["boundary_tree"]),
        # The frozen literal, which is the only expectation Phase B accepts; the fixture remote was
        # seeded with exactly these heads so the fresh observation can agree.
        "protected_refs": dict(r3_gate.FROZEN_PROTECTED_REFS),
        "stray_containment_head": r3_gate.STRAY_CONTAINMENT_HEAD,
        **fixture["pins"],
    }
    kwargs.update(overrides)
    return r3_finalize.finalize(**kwargs)


def _control(control_id: str, mutate: Callable[[dict[str, Any]], None],
             expected_reason: str | None) -> dict[str, Any]:
    fixture = _build_fixture(BASE / control_id.replace("/", "_"))
    mutate(fixture) if mutate is not None else None
    result = _finalize(fixture)
    reasons = result.get("reason_codes") or []
    if expected_reason is None:
        ok = bool(result.get("finalized")) and not reasons
    else:
        ok = (not result.get("finalized")) and expected_reason in reasons
    return {
        "CONTROL_ID": control_id,
        "STAGE": "finalization",
        "EXPECTED_REASON": expected_reason or "FINALIZED",
        "OBSERVED_REASONS": reasons,
        "REFUSED": ok,
        "FINALIZED": result.get("finalized"),
        "OBSERVATIONS": {k: v for k, v in result.items()
                         if k in ("phase_a_problems", "manifest_error", "local_mismatch",
                                  "remote_missing", "remote_digest_mismatch", "artifact_count",
                                  "phase_a_observations", "candidate_tree")},
    }


def _edit_phase_a(fixture: dict[str, Any], fn: Callable[[dict[str, Any]], None]) -> None:
    run_dir = fixture["run_dir"]
    doc = json.loads((run_dir / "phase_a_outcome.json").read_text())
    fn(doc)
    from a7h import r3_finalize  # noqa: PLC0415 - recompute the integrity digest after the edit

    doc["outcome_digest"] = r3_finalize.phase_a_digest(doc)
    (run_dir / "phase_a_outcome.json").write_text(json.dumps(doc, indent=2) + "\n")
    _rebind_terminal(run_dir)


def _rebind_terminal(run_dir: Path) -> None:
    """Rewrite the terminal records' binding to the Phase A record now on disk.

    The controls that edit Phase A perturb exactly one predicate - a field of the record. The
    terminal binding is a *different* predicate (it detects a substituted record), so the fixture
    rebinds it after the edit; otherwise every Phase A control would refuse at the binding and the
    named predicate would never be exercised.
    """
    import hashlib  # noqa: PLC0415

    from a7h import r3_finalize  # noqa: PLC0415

    phase_a = json.loads((run_dir / r3_finalize.PHASE_A_NAME).read_text())
    summary_bytes = (run_dir / r3_finalize.RUN_SUMMARY_NAME).read_bytes()
    binding = {
        "phase_a_outcome_digest": phase_a.get("outcome_digest"),
        "run_summary_digest": phase_a.get("run_summary_digest"),
        "summary_sha256": hashlib.sha256(summary_bytes).hexdigest(),
        "candidate": phase_a.get("candidate"), "candidate_tree": phase_a.get("candidate_tree"),
        "run_id": phase_a.get("run_id"), "invocation_id": phase_a.get("invocation_id"),
        "mode": phase_a.get("mode"),
    }
    terminal_path = run_dir / r3_finalize.TERMINAL_RECORD_NAME
    terminal = json.loads(terminal_path.read_text())
    terminal["binding"] = binding
    terminal_path.write_text(json.dumps(terminal, indent=2, sort_keys=True) + "\n")
    completion_path = run_dir / r3_finalize.TERMINAL_COMPLETION_NAME
    completion = json.loads(completion_path.read_text())
    completion["binding"] = binding
    completion["terminal_record_sha256"] = hashlib.sha256(terminal_path.read_bytes()).hexdigest()
    completion_path.write_text(json.dumps(completion, indent=2, sort_keys=True) + "\n")
    _rewrite_manifest(run_dir)


def _rewrite_manifest(run_dir: Path) -> None:
    """Regenerate the fixture manifest over the files now present, in the fixture's own format."""
    import hashlib  # noqa: PLC0415

    rows = []
    for path in sorted(run_dir.rglob("*")):
        if path.is_file() and path.name != "MANIFEST.sha256":
            data = path.read_bytes()
            rows.append(f"{hashlib.sha256(data).hexdigest()}  {len(data)}  "
                        f"{path.relative_to(run_dir).as_posix()}")
    (run_dir / "MANIFEST.sha256").write_text("\n".join(rows) + "\n")


def _recommit(fixture: dict[str, Any], *paths: str) -> None:
    """Commit the perturbation as the new evidence boundary and republish the inventory above it.

    Phase B reads the manifest and the artifacts at the *pinned boundary*, never at the publication
    head, so a perturbation committed above the boundary would be invisible to it - correctly. The
    control therefore moves the boundary to the perturbed commit; ``paths`` restricts what that
    commit carries when a control needs the boundary tree and the working copy to disagree.
    """
    repo = fixture["repo"]
    if paths:
        _git(repo, "add", "--", *paths)
    else:
        _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "fixture edit")
    fixture["boundary"] = _git(repo, "rev-parse", "HEAD")
    fixture["boundary_tree"] = _git(repo, "rev-parse", "HEAD^{tree}")
    _publish_inventory(fixture)


def controls() -> list[dict[str, Any]]:
    def drop_field(field: str) -> Callable[[dict[str, Any]], None]:
        def apply(fixture: dict[str, Any]) -> None:
            _edit_phase_a(fixture, lambda doc: doc.pop(field, None))
            _recommit(fixture)
        return apply

    def null_tree(fixture: dict[str, Any]) -> None:
        # The exact defect Central named in the accepted record.
        def apply(doc: dict[str, Any]) -> None:
            doc["candidate_tree"] = None
        _edit_phase_a(fixture, apply)
        _recommit(fixture)

    def stale_summary_digest(fixture: dict[str, Any]) -> None:
        _edit_phase_a(fixture, lambda doc: doc.__setitem__("run_summary_digest", "0" * 64))
        _recommit(fixture)

    def unstated_preimage(fixture: dict[str, Any]) -> None:
        _edit_phase_a(fixture, lambda doc: doc.pop("run_summary_sha256_preimage_algorithm", None))
        _recommit(fixture)

    def claims_certification(fixture: dict[str, Any]) -> None:
        _edit_phase_a(fixture, lambda doc: doc.__setitem__("certified", True))
        _recommit(fixture)

    def duplicate_manifest_row(fixture: dict[str, Any]) -> None:
        path = fixture["run_dir"] / "MANIFEST.sha256"
        lines = path.read_text().splitlines()
        path.write_text("\n".join(lines + [lines[0]]) + "\n")
        _recommit(fixture)

    def malformed_manifest_row(fixture: dict[str, Any]) -> None:
        path = fixture["run_dir"] / "MANIFEST.sha256"
        path.write_text(path.read_text() + "not-a-digest  3  whatever.txt\n")
        _recommit(fixture)

    def byte_count_mismatch(fixture: dict[str, Any]) -> None:
        path = fixture["run_dir"] / "MANIFEST.sha256"
        lines = [ln for ln in path.read_text().splitlines() if ln.strip()]
        sha, size, rel = lines[0].split("  ", 2)
        lines[0] = f"{sha}  {int(size) + 1}  {rel}"
        path.write_text("\n".join(lines) + "\n")
        _recommit(fixture)

    def artifact_altered_locally(fixture: dict[str, Any]) -> None:
        # The file is changed but the manifest is not: the local digest check must catch it.
        (fixture["run_dir"] / "artifact.json").write_text('{"ok": false}\n')

    def remote_content_differs(fixture: dict[str, Any]) -> None:
        """Local and manifest agree with each other, and both disagree with what was published.

        This is the case only a byte-level fetch can detect. Presence of the path in the fetched tree
        would pass; reading the fetched *bytes* and hashing them is what fails. The remote is left at
        the previous commit while local HEAD carries the altered artifact, so nothing about the local
        evidence looks wrong.
        """
        import hashlib  # noqa: PLC0415

        run_dir = fixture["run_dir"]
        previous = _git(fixture["repo"], "rev-parse", "HEAD")
        # Same byte count, different bytes: the finalizer decides size before digest, and this
        # control is about the digest of the published object, not its length.
        original = (run_dir / "artifact.json").read_bytes()
        (run_dir / "artifact.json").write_text('{"ok": nope}\n')
        data = (run_dir / "artifact.json").read_bytes()
        assert len(data) == len(original) and data != original
        manifest = run_dir / "MANIFEST.sha256"
        out = []
        for ln in manifest.read_text().splitlines():
            if not ln.strip():
                continue
            sha, size, rel = ln.split("  ", 2)
            if rel == "artifact.json":
                out.append(f"{hashlib.sha256(data).hexdigest()}  {len(data)}  {rel}")
            else:
                out.append(ln)
        manifest.write_text("\n".join(out) + "\n")
        # Only the manifest enters the boundary commit: the published tree still holds the original
        # artifact bytes while the manifest, the local copy and the inventory all describe the
        # altered ones. The evidence root tolerates the dirty artifact; the fetched bytes do not.
        _recommit(fixture, str((run_dir / "MANIFEST.sha256").relative_to(fixture["repo"])))
        assert _git(fixture["repo"], "rev-parse", f"{fixture['boundary']}^") == previous

    return [
        _control("C3-VALID_FIXTURE_FINALIZES", None, None),
        _control("C3-NULL_CANDIDATE_TREE", null_tree, "PHASE_A_RECORD_INCOMPLETE"),
        _control("C3-MISSING_RUN_SUMMARY_DIGEST", drop_field("run_summary_digest"),
                 "PHASE_A_RECORD_INCOMPLETE"),
        _control("C3-MISSING_PREIMAGE_ALGORITHM", unstated_preimage, "PHASE_A_RECORD_INCOMPLETE"),
        _control("C3-STALE_SUMMARY_DIGEST", stale_summary_digest, "PHASE_A_RECORD_INCOMPLETE"),
        _control("C3-MISSING_CANDIDATE_PARENT", drop_field("candidate_parent"),
                 "PHASE_A_RECORD_INCOMPLETE"),
        _control("C3-PHASE_A_CLAIMS_CERTIFICATION", claims_certification,
                 "PHASE_A_DOES_NOT_REQUEST_FINALIZATION"),
        _control("C3-DUPLICATE_MANIFEST_ROW", duplicate_manifest_row,
                 "EVIDENCE_MANIFEST_MALFORMED"),
        _control("C3-MALFORMED_MANIFEST_ROW", malformed_manifest_row,
                 "EVIDENCE_MANIFEST_MALFORMED"),
        # A declared byte count that disagrees with the file is an *evidence* failure, not a
        # formatting one: the manifest is well formed, the artifact is not the one it describes.
        _control("C3-MANIFEST_BYTE_COUNT_MISMATCH", byte_count_mismatch,
                 "LOCAL_ARTIFACT_DIGEST_MISMATCH"),
        _control("C3-LOCAL_ARTIFACT_ALTERED", artifact_altered_locally,
                 "LOCAL_ARTIFACT_DIGEST_MISMATCH"),
        _control("C3-PUBLISHED_BYTES_DIFFER", remote_content_differs,
                 "FETCHED_REMOTE_ARTIFACT_DIGEST_MISMATCH"),
    ]


def main(argv: list[str]) -> int:
    sys.path.insert(0, str(A7_ROOT / "harness"))
    out = Path(argv[1])
    rows = controls()
    clean = [r for r in rows if r["EXPECTED_REASON"] == "FINALIZED"]
    refusals = [r for r in rows if r["EXPECTED_REASON"] != "FINALIZED"]
    payload = {
        "control_count": len(rows),
        "refusal_count": len(refusals),
        "refused_count": sum(1 for r in refusals if r["REFUSED"]),
        "positive_finalized": all(r["REFUSED"] for r in clean),
        "isolated": True,
        "controls": rows,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: payload[k] for k in ("control_count", "refusal_count", "refused_count",
                                              "positive_finalized")}, indent=2))
    return 0 if payload["refused_count"] == len(refusals) and payload["positive_finalized"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
