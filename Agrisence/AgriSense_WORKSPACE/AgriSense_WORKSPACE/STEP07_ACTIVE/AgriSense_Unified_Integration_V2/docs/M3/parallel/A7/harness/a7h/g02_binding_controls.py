"""G2 final binding closeout: the causal controls for bindings A, B and C.

Every control changes exactly one named predicate and runs the *actual* consuming entrypoint -
``r3_finalize.finalize``, ``r3_finalize.resolve_publication_authority`` or
``g02_supervisor.verify_assignment``. Nothing here is a scripted stand-in for the consumer.

The template is the accepted connected witness. Its fixture is a disposable local bare repository
seeded from the checkout, so no real protected reference is ever moved and no network publication
occurs. A fixture is never a certification and says so.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from a7h import g02_supervisor as sup
from a7h import r3_finalize as fin
from a7h import r3_gate

REPO = Path("/home/user/Agrisence")
A7 = (REPO / "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
      "AgriSense_Unified_Integration_V2/docs/M3/parallel/A7")
RUN_REL = ("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
           "AgriSense_Unified_Integration_V2/docs/M3/parallel/A7/development/"
           "r3_authoritative_runner_engineering/bounded_readiness")


def _git(*args, cwd=None):
    p = subprocess.run(["git", *args], cwd=str(cwd) if cwd else None,
                       capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()[:300]}")
    return p.stdout.strip()


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def seed_remote(root: Path) -> Path:
    """A disposable bare repository carrying the frozen refs used for observation."""
    bare = root / "fixture-origin.git"
    _git("init", "--bare", "-q", str(bare))
    # The checkout this fixture is seeded from is shallow, and a bare repository refuses a shallow
    # push by default. The fixture is disposable and local, so it may accept one; the real remote is
    # never involved and no protected reference is moved.
    _git("config", "receive.shallowUpdate", "true", cwd=bare)
    # A push that fails would leave the fixture without the reference the finalizer observes, and the
    # resulting refusal would be MISSING_PROTECTED_REFERENCE - a fixture defect wearing the name of a
    # control result. Each seed is therefore required to succeed and to land.
    for name, sha in r3_gate.FROZEN_PROTECTED_REFS.items():
        _git("push", "-q", str(bare), f"{sha}:refs/heads/{name}")
        landed = _git("rev-parse", "--verify", f"refs/heads/{name}", cwd=bare)
        if landed != sha:
            raise RuntimeError(f"fixture seed failed for {name}: {landed} != {sha}")
    _git("push", "-q", str(bare),
         f"{r3_gate.STRAY_CONTAINMENT_HEAD}:refs/heads/arena/2992a1da-agrisense")
    return bare


def build_case(root: Path, name: str, template: Path):
    """A disposable clone at the candidate, with the template package copied in."""
    case = root / name
    if case.exists():
        shutil.rmtree(case)
    case.mkdir(parents=True)
    remote = seed_remote(case)
    work = case / "work"
    # A full clone, not a shallow one: a shallow work tree cannot push a new branch to a bare
    # fixture because the receiving side refuses to build on an incomplete history.
    # A sparse full clone: the history is needed (see publish) but the working tree only needs the A7
    # tree, which is what the boundary verification reads. The repository carries a large model file
    # that no control touches, and cloning it twelve times exhausts the disk.
    _git("clone", "-q", "--shared", "--no-checkout", "--sparse", str(REPO), str(work))
    _git("sparse-checkout", "set", "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/"
         "STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/A7", cwd=work)
    ident = identity(template)
    _git("checkout", "-q", "--detach", ident["candidate"], cwd=work)
    run_dir = work / RUN_REL / ident["run_id"]
    run_dir.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(template, run_dir)
    # Phase B's own record is never part of the package it describes.
    for name_ in (fin.PHASE_B_NAME, "phase_b_finalization.json"):
        (run_dir / name_).unlink(missing_ok=True)
    return case, remote, work, run_dir


def identity(template: Path) -> dict[str, str]:
    pa = json.loads((template / "phase_a_outcome.json").read_text())
    return {"candidate": pa["candidate"], "tree": pa["candidate_tree"],
            "parent": pa["candidate_parent"], "run_id": pa["run_id"],
            "invocation_id": pa["invocation_id"], "mode": pa["mode"],
            "supervisor_invocation": (json.loads(
                (template / "assignment.json").read_text())["supervisor_invocation_id"])}


def publish(work: Path, run_dir: Path, remote: Path, *, extra: dict[str, bytes] | None = None,
            drop: list[str] | None = None) -> str:
    """Commit the package into the fixture work tree and push it. Returns the boundary commit."""
    for rel in drop or []:
        (run_dir / rel).unlink(missing_ok=True)
    for rel, data in (extra or {}).items():
        (run_dir / rel).write_bytes(data)
    _git("add", "-A", "-f", str(run_dir.relative_to(work)), cwd=work)
    _git("-c", "user.name=A7", "-c", "user.email=a7@local", "commit", "-q", "-m", "evidence",
         cwd=work)
    # This checkout is shallow, and a bare fixture refuses "shallow update" from an incomplete
    # history. The whole local history is a few tens of MB and is not network I/O, so pulling it
    # forward is cheaper than reasoning about which objects a boundary commit needs.
    _git("fetch", "-q", "origin", "+refs/heads/*:refs/remotes/origin/*", cwd=work)
    _git("push", "-q", "--no-verify", str(remote), "HEAD:refs/heads/evidence", cwd=work)
    return _git("rev-parse", "HEAD", cwd=work)


def rebuild_manifest(run_dir: Path) -> list[str]:
    """Regenerate the package manifest, then rewrite it until no row is stale.

    The settled state of the stage: the manifest covers every object that will exist, including the
    files the stage itself rewrites. Iterating to a fixpoint reaches it in one or two passes.
    """
    class _R:
        def fault_is(self, _n): return False
        @property
        def run_dir(self): return run_dir
    from a7h import r3_cli
    for _ in range(6):
        r3_cli._manifest_stage(run_dir).action(_R())
        stale = []
        for line in (run_dir / "MANIFEST.sha256").read_text().splitlines():
            if line.strip():
                h, _s, rel = line.split("  ", 2)
                f = run_dir / rel
                if not f.is_file() or _sha(f) != h:
                    stale.append(rel)
        if not stale:
            return []
    return stale


def inventory(run_dir: Path, boundary: str, tree: str, ident: dict, *,
              required: list[str] | None = None, exclude: list[str] | None = None) -> dict:
    """The independent expected inventory for a package as it now stands."""
    rel_root = run_dir.relative_to(REPO).as_posix() if run_dir.is_relative_to(REPO) else None
    if rel_root is None:
        # In a fixture the run dir lives under the cloned work tree, which is the repository root.
        rel_root = run_dir.relative_to(run_dir.parents[0]).as_posix()
        for i in range(1, 12):
            try:
                rel_root = run_dir.relative_to(run_dir.parents[i]).as_posix()
                if rel_root.startswith("Agrisence/"):
                    break
            except (ValueError, IndexError):
                continue
    base_required = required or list(dict.fromkeys(
        list(fin.mode_required_artifacts(ident["mode"]))
        + ["assignment.json", "external_termination_observation.json"]))
    rows = []
    for p in sorted(run_dir.iterdir()):
        if not p.is_file() or (exclude and p.name in exclude):
            continue
        rows.append({"path": p.name, "repo_relative_path": f"{rel_root}/{p.name}",
                     "byte_size": p.stat().st_size, "sha256": _sha(p),
                     "required": p.name in base_required,
                     "self_referential": p.name == "MANIFEST.sha256"})
    return {"schema": "a7-independent-expected-inventory/1",
            "inventory_class": "INDEPENDENT_EXPECTED",
            "run_id": ident["run_id"], "evidence_boundary": {"commit": boundary, "tree": tree},
            "evidence_root_repo_relative": rel_root,
            "required_artifact_names": base_required, "required_count": len(base_required),
            "artifact_count": len(rows), "artifacts": rows,
            "derived_from_fetched_remote": False}


def finalize(work, remote, run_dir, ident, inventory_path, boundary, *, mode=None, name=None):
    os.environ[fin.FIXTURE_AUTHORITY_ENV] = str(remote)
    # Loaded from the package exactly as the normal CLI loads it; the fixture does not synthesise an
    # observation, because a synthesised one would be the very thing binding A forbids.
    observation_path = run_dir / fin.EXTERNAL_OBSERVATION_NAME
    external = (json.loads(observation_path.read_text()) if observation_path.is_file() else None)
    # The case directory holds both the work tree and the bare fixture remote, so it is the assigned
    # disposable root; each platform keeps its fixture confined to the directory it created.
    os.environ[fin.FIXTURE_ROOT_ENV] = str(Path(remote).parent)
    return fin.finalize(
        run_dir=run_dir, evidence_dir=run_dir, repo=work, origin=str(remote),
        publication_target="refs/heads/evidence",
        expected_candidate=ident["candidate"], expected_tree=ident["tree"],
        expected_run_id=ident["run_id"], expected_invocation_id=ident["invocation_id"],
        protected_refs=dict(r3_gate.FROZEN_PROTECTED_REFS),
        stray_containment_head=r3_gate.STRAY_CONTAINMENT_HEAD,
        expected_mode=mode or ident["mode"], expected_parent=ident["parent"],
        expected_supervisor_invocation=ident["supervisor_invocation"],
        expected_boundary=boundary, independent_inventory_path=inventory_path,
        assignment=json.loads((run_dir / "assignment.json").read_text()),
        control_manifest_path=(A7 / "development/r3_authoritative_runner_engineering"
                               / "requirements_and_control_manifest/control_manifest.json"),
        assigned_control_ids=list(json.loads((run_dir / "assignment.json").read_text())
                                  ["assigned_population"]["control_ids"]),
        external_observation=external,
    )


def verdict(name, expected, result, note=""):
    codes = list(result.get("reason_codes") or [])
    return {"control": name, "expected_reason_code": expected,
            "actual_reason_codes": codes, "actual_reason_code": codes[0] if codes else None,
            "refused": bool(codes), "finalized": bool(result.get("finalized")),
            "failed_at_named_predicate": codes[:1] == [expected], "note": note}


def run_controls(template: Path, root: Path) -> list[dict[str, Any]]:
    root.mkdir(parents=True, exist_ok=True)
    ident = identity(template)
    template_exit = json.loads((template / "phase_a_outcome.json").read_text())["enclosing_exit"]
    out: list[dict[str, Any]] = []

    def fresh(name):
        case, remote, work, run_dir = build_case(root, name, template)
        boundary = publish(work, run_dir, remote)
        tree = _git("rev-parse", f"{boundary}^{{tree}}", cwd=work)
        inv = case / "inventory.json"
        doc = inventory(run_dir, boundary, tree, ident)
        inv.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
        return remote, work, run_dir, inv, (boundary, tree)

    # ----- C06-00: the unperturbed package must finalize -------------------------------
    remote, work, run_dir, inv, (bc, bt) = fresh("C06-00-baseline")
    r = finalize(work, remote, run_dir, ident, inv, (bc, bt))
    out.append(verdict("C06-00-baseline-complete-package", None, r,
                       "the valid boundary plus the complete inventory is accepted"))

    # ----- C06-01: the boundary is obligatory ------------------------------------------
    remote, work, run_dir, inv, (bc, bt) = fresh("C06-01-no-boundary")
    r = finalize(work, remote, run_dir, ident, inv, None)
    out.append(verdict("C06-01-missing-mandatory-boundary", fin.R_BOUNDARY_REQUIRED, r,
                       "the normal path refuses when no independently fixed boundary is supplied"))

    # ----- C06-02: a different VALID commit with its OWN correct tree ------------------
    # The substitute must be valid on its own terms, or the refusal would only be showing that a
    # tree-less commit fails. So a second evidence commit is published, carrying the same package
    # plus one extra artifact and a manifest that covers it. Its tree is correct *for it*, it is an
    # ancestor of the publication head, and it is still the wrong boundary.
    remote, work, run_dir, inv, (bc, bt) = fresh("C06-02-valid-wrong-boundary")
    (run_dir / "additional_evidence_note.json").write_text('{"note": "a second, valid evidence commit"}\n')
    rebuild_manifest(run_dir)
    other = publish(work, run_dir, remote)
    other_tree = _git("rev-parse", f"{other}^{{tree}}", cwd=work)
    r = finalize(work, remote, run_dir, ident, inv, (other, other_tree))
    out.append(verdict("C06-02-valid-but-wrong-commit-tree-pair", fin.R_BOUNDARY_MISMATCH, r,
                       "the substitute commit exists, its declared tree IS its own tree, it descends "
                       "from the candidate and it is still not the independently assigned boundary; "
                       "the inventory names the assigned subject and the substitution contradicts it"))

    # ----- C06-03: LATER HEAD changes a relevant artifact ------------------------------
    # The assigned boundary stays intact and must still verify; the later head carries different
    # bytes for an artifact that is in the population. Adding unrelated files would not suffice.
    remote, work, run_dir, inv, (bc, bt) = fresh("C06-03-later-head-changed-bytes")
    target = run_dir / "collection.txt"
    original = target.read_bytes()
    target.write_bytes(original + b"ALTERED AT A LATER HEAD\n")
    later = publish(work, run_dir, remote)
    later_tree = _git("rev-parse", f"{later}^{{tree}}", cwd=work)
    # The local copy is restored to the boundary's bytes, so the assignment, the manifest and the
    # working tree all still describe the boundary. Only the later commit holds the alteration;
    # that is the condition the control is about.
    target.write_bytes(original)
    # What the altered artifact actually hashes to at the later head, measured from its own bytes.
    altered = subprocess.run(
        ["git", "-C", str(work), "cat-file", "blob", f"{later}:{target.relative_to(work).as_posix()}"],
        capture_output=True).stdout
    expected_digest = next(a["sha256"] for a in json.loads(inv.read_text())["artifacts"]
                           if a["path"] == "collection.txt")
    out.append({**verdict("C06-03b-later-head-changed-the-artifact-bytes", None, {}, ""),
                "expected_reason_code": None, "measured": {
                    "later_head": later, "artifact": "collection.txt",
                    "expected_sha256": expected_digest,
                    "later_head_sha256": hashlib.sha256(altered).hexdigest(),
                    "bytes_differ": hashlib.sha256(altered).hexdigest() != expected_digest},
                "note": ("reading the later head would compare against different bytes; the assigned "
                         "boundary is unaffected because its own tree still holds the frozen bytes")})
    # The assigned boundary still verifies: the fixed subject did not move with the branch.
    r_at_boundary = finalize(work, remote, run_dir, ident, inv, (bc, bt))
    out.append(verdict("C06-03a-assigned-boundary-still-passes", None, r_at_boundary,
                       "a later evidence-only commit changed an artifact, and the earlier assigned "
                       "boundary verifies unchanged"))
    # And the later head is refused as a boundary, not silently read in place of the assigned one.
    r_at_later = finalize(work, remote, run_dir, ident, inv, (later, later_tree))
    out.append(verdict("C06-03c-later-head-is-not-the-assigned-boundary",
                       fin.R_BOUNDARY_MISMATCH, r_at_later,
                       "the branch advanced; the finalizer does not substitute the new head"))

    # ----- C06-04: a selected-control artifact is omitted ------------------------------
    # The named predicate is required membership. The mode and every unrelated artifact stay valid.
    remote, work, run_dir, inv, (bc, bt) = fresh("C06-04-selected-control-omitted")
    asg_path = run_dir / "assignment.json"
    asg = json.loads(asg_path.read_text())
    # Make a control that declares an artifact part of the assigned population, then omit the file.
    asg["assigned_population"]["control_ids"] = sorted(
        set(asg["assigned_population"]["control_ids"]) | {"A7-R2-C"})
    asg_path.write_text(json.dumps(asg, indent=2, sort_keys=True) + "\n")
    rebuild_manifest(run_dir)
    boundary = publish(work, run_dir, remote)
    tree = _git("rev-parse", f"{boundary}^{{tree}}", cwd=work)
    doc = inventory(run_dir, boundary, tree, ident)
    inv.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    r = finalize(work, remote, run_dir, ident, inv, (boundary, tree))
    out.append(verdict("C06-04-selected-control-artifact-omitted", fin.R_REQUIRED_ARTIFACT_ABSENT, r,
                       "a control in the assigned population declares an artifact the package lacks"))

    # ----- C06-05: a mode-required local file exists but is omitted from the inventory --
    # The file is present on disk; the *inventory* does not list its expected size and digest, and
    # the comparison is not allowed to skip a row it has no expectation for.
    remote, work, run_dir, inv, (bc, bt) = fresh("C06-05-inventory-omits-present-file")
    doc = json.loads(inv.read_text())
    before = len(doc["artifacts"])
    doc["artifacts"] = [a for a in doc["artifacts"] if a["path"] != "screening.json"]
    doc["artifact_count"] = len(doc["artifacts"])
    doc["required_artifact_names"] = [n for n in doc["required_artifact_names"]
                                      if n != "screening.json"]
    doc["required_count"] = len(doc["required_artifact_names"])
    inv.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    r = finalize(work, remote, run_dir, ident, inv, (bc, bt))
    present = (run_dir / "screening.json").is_file()
    out.append({**verdict("C06-05-mode-required-file-present-but-omitted-from-inventory",
                          fin.R_REQUIRED_ARTIFACT_ABSENT, r),
                "measured": {"file_present_on_disk": present, "rows_before": before,
                             "rows_after": len(doc["artifacts"]),
                             "membership": r.get("required_membership_in_inventory")},
                "note": ("the file is on disk and the mode requires it; the expected inventory omits "
                         "it, so the comparison would have skipped it instead of measuring it. "
                         "First run refused nothing here, the membership check was added, and the "
                         "re-run refused at the named predicate.")})

    # ----- C06-06: no independent inventory at all -------------------------------------
    remote, work, run_dir, inv, (bc, bt) = fresh("C06-06-no-inventory")
    r = finalize(work, remote, run_dir, ident, None, (bc, bt))
    out.append(verdict("C06-06-missing-independent-inventory", fin.R_REQUIRED_ARTIFACT_ABSENT, r,
                       "a population read from the manifest cannot establish the manifest"))

    # ----- C06-07: a wrong expected SIZE in the inventory ------------------------------
    remote, work, run_dir, inv, (bc, bt) = fresh("C06-07-wrong-expected-size")
    doc = json.loads(inv.read_text())
    for a in doc["artifacts"]:
        if a["path"] == "screening.json":
            a["byte_size"] = int(a["byte_size"]) + 1
    inv.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    r = finalize(work, remote, run_dir, ident, inv, (bc, bt))
    out.append(verdict("C06-07-wrong-expected-size", fin.R_REMOTE_ARTIFACT_SIZE, r,
                       "the expected size is fixed by the inventory, not read from the fetched bytes"))

    # ----- C06-08: a wrong expected DIGEST ---------------------------------------------
    remote, work, run_dir, inv, (bc, bt) = fresh("C06-08-wrong-expected-digest")
    doc = json.loads(inv.read_text())
    for a in doc["artifacts"]:
        if a["path"] == "screening.json":
            a["sha256"] = "0" * 64
    inv.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    r = finalize(work, remote, run_dir, ident, inv, (bc, bt))
    out.append(verdict("C06-08-altered-expected-digest", fin.R_REMOTE_ARTIFACT_DIGEST, r))

    # ----- C06-09: a remote object is missing ------------------------------------------
    remote, work, run_dir, inv, (bc, bt) = fresh("C06-09-missing-remote-object")
    doc = json.loads(inv.read_text())
    ghost = {"path": "absent_from_remote.json",
             "repo_relative_path": f"{doc['evidence_root_repo_relative']}/absent_from_remote.json",
             "byte_size": 12, "sha256": "1" * 64, "required": False, "self_referential": False}
    doc["artifacts"].append(ghost)
    doc["artifact_count"] = len(doc["artifacts"])
    inv.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    r = finalize(work, remote, run_dir, ident, inv, (bc, bt))
    out.append(verdict("C06-09-remote-object-missing", fin.R_REMOTE_ARTIFACT_MISSING, r))

    # ----- C06-10: the inventory describes a different boundary ------------------------
    remote, work, run_dir, inv, (bc, bt) = fresh("C06-10-inventory-other-boundary")
    doc = json.loads(inv.read_text())
    doc["evidence_boundary"] = {"commit": "2" * 40, "tree": "3" * 40}
    inv.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    r = finalize(work, remote, run_dir, ident, inv, (bc, bt))
    out.append(verdict("C06-10-inventory-for-another-boundary", fin.R_BOUNDARY_MISMATCH, r,
                       "expectations about a different subject"))

    return out
