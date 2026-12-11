"""C03 controls at the real finalize() consumer.

Each control drives the production finalizer against a real package published at a disposable
fixture remote, and perturbs exactly one condition. The fixture remote is seeded from the checkout by
a local push; the real protected references are never written.

The discriminators Central names are each reachable only in a specific arrangement, and getting that
arrangement wrong is how a control ends up passing for the wrong reason. The notes record which
arrangement each control uses and why.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from a7h import g02b_finalize_controls as base

CONTROL_MANIFEST = (Path(__file__).resolve().parents[2] / "development"
                    / "r3_authoritative_runner_engineering"
                    / "requirements_and_control_manifest" / "control_manifest.json")
from a7h import r3_finalize as fin
from a7h import r3_gate


def _finalize(work, remote, run_dir, ident, **kw):
    """Call the real finalizer with the mandatory inputs its real callsite now supplies.

    The boundary, the pre-execution assignment and the expected inventory are no longer optional, and
    these controls pass them explicitly rather than relying on a default that does not exist.
    """
    inj = _injectables(work, run_dir, ident, kw.pop("boundary", None))
    return fin.finalize(
        run_dir=run_dir, evidence_dir=run_dir, repo=work, origin=str(remote),
        publication_target=kw.pop("target", "refs/heads/evidence"),
        expected_candidate=kw.pop("candidate", ident["candidate"]),
        expected_tree=kw.pop("tree", ident["tree"]),
        expected_run_id=ident["run_id"], expected_invocation_id=ident["invocation_id"],
        protected_refs=dict(r3_gate.FROZEN_PROTECTED_REFS),
        stray_containment_head=r3_gate.STRAY_CONTAINMENT_HEAD,
        expected_mode=ident["mode"],
        expected_parent=ident.get("parent"),
        expected_supervisor_invocation=ident.get("supervisor_invocation"),
        assignment=json.loads((run_dir / "assignment.json").read_text()),
        expected_boundary=inj["boundary"],
        independent_inventory_path=inj["inventory"],
        control_manifest_path=CONTROL_MANIFEST,
        assigned_control_ids=list(json.loads((run_dir / "assignment.json").read_text())
                                  ["assigned_population"]["control_ids"]),
        **kw)


def _injectables(work: Path, run_dir: Path, ident: dict, boundary):
    """The boundary and the inventory for this call, both about the package as it now stands."""
    import subprocess as sp
    if boundary is None:
        head = sp.run(["git", "rev-parse", "HEAD"], cwd=str(work),
                      capture_output=True, text=True).stdout.strip()
        boundary = (head, sp.run(["git", "rev-parse", f"{head}^{{tree}}"], cwd=str(work),
                                 capture_output=True, text=True).stdout.strip())
    inv = run_dir.parent.parent / f"inventory-{run_dir.name}.json"
    from a7h import g02_binding_controls as B  # noqa: PLC0415
    doc = B.inventory(run_dir, boundary[0], boundary[1], ident)
    inv.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    return {"boundary": boundary, "inventory": inv}


def _fresh_inputs(run_dir: Path, ident: dict, *, add_control: str | None = None):
    """Regenerate the assignment and the expected inventory for a package as it now stands.

    The template's own assignment names the template's run; a case that perturbs a package needs the
    records that describe *that* package. Both are produced here from the case's own committed bytes
    and the consumed control manifest, so nothing is inherited from a different execution.
    """
    from a7h import g02_supervisor as _sup
    asg_path = run_dir / "assignment.json"
    asg = json.loads(asg_path.read_text())
    if add_control:
        asg["assigned_population"]["control_ids"] = sorted(
            set(asg["assigned_population"]["control_ids"]) | {add_control})
        asg_path.write_text(json.dumps(asg, indent=2, sort_keys=True) + "\n")
    return asg


def _inventory_for(run_dir: Path, work: Path, boundary: str, tree: str, ident: dict,
                   dest: Path, *, drop: list[str] | None = None) -> Path:
    """The independently expected inventory for this package, at this boundary."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from a7h import g02_binding_controls as B  # noqa: PLC0415
    doc = B.inventory(run_dir, boundary, tree, ident, exclude=drop)
    dest.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    return dest


def _verdict(name, expected, codes, note=""):
    first = codes[0] if codes else None
    return {"control": name, "group": "C03", "expected_reason_code": expected,
            "actual_reason_codes": list(codes), "actual_reason_code": first,
            "refused": bool(codes), "failed_at_named_predicate": codes[:1] == [expected],
            "note": note}


def run_controls(template: Path, root: Path) -> list[dict[str, Any]]:
    ident = base._identity_from(template)
    _tpl_asg = json.loads((template / "assignment.json").read_text())
    ident["parent"] = _tpl_asg["candidate_parent"]
    ident["supervisor_invocation"] = _tpl_asg["supervisor_invocation_id"]
    # The template's own recorded exit, so the fixture observation describes the same execution.
    template_exit = json.loads(
        (template / "phase_a_outcome.json").read_text()).get("enclosing_exit")
    # Each case publishes to its own disposable remote, so the grant is set per case, always naming
    # that case's own literal. A single grant for the whole suite would not cover them.
    # The grant names the case's own fixture repository, and the case directory is declared as the
    # disposable root it is confined to. Isolation is then a decision about real paths rather than
    # about the spelling of a grant.
    def _set_grant(case_name):
        os.environ[fin.FIXTURE_AUTHORITY_ENV] = str(root / case_name / "fixture-origin.git")
        os.environ[fin.FIXTURE_ROOT_ENV] = str(root / case_name)
    out: list[dict[str, Any]] = []

    def build(case_name):
        case = root / case_name
        if case.exists():
            shutil.rmtree(case)
        case.mkdir(parents=True)
        remote = base.seed_fixture_remote(case)
        _set_grant(case_name)
        work = base.build_work_tree(case, template, ident["candidate"], ident["tree"])
        run_dir = (work / "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
                   "AgriSense_Unified_Integration_V2/docs/M3/parallel/A7/development/"
                   f"r3_authoritative_runner_engineering/bounded_readiness/{ident['run_id']}")
        run_dir.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(template, run_dir)
        if fin.PHASE_B_NAME not in base._manifest_names(run_dir):
            (run_dir / fin.PHASE_B_NAME).unlink(missing_ok=True)
        return case, remote, work, run_dir

    # ---- baseline: an unperturbed package must finalize ------------------------------
    case, remote, work, run_dir = build("C03-00-baseline")
    base.publish_evidence(work, ident["run_id"],
                          {q.name: q for q in run_dir.iterdir() if q.is_file()}, remote)
    r = _finalize(work, remote, run_dir, ident, external_observation=_external(ident, template_exit,
                                                  json.loads((run_dir / "assignment.json").read_text())))
    out.append({"control": "C03-00-baseline", "group": "C03", "expected_reason_code": None,
                "actual_reason_codes": r.get("reason_codes") or [],
                "actual_reason_code": (r.get("reason_codes") or [None])[0],
                "refused": not r.get("finalized"),
                "failed_at_named_predicate": bool(r.get("finalized")),
                "note": "positive control: the unperturbed package must finalize"})

    # ---- a required local file omitted from the manifest ----------------------------
    # Required membership no longer depends on the manifest alone, so the omission is made in the
    # place it can still be causal: the artifact is named by the mode, present on disk, and the
    # package's own manifest leaves it out. Both the manifest check and the inventory membership
    # check see a required name that the published population does not carry.
    case, remote, work, run_dir = build("C03-01-required-omitted-from-manifest")
    victim = "semantic_verifier.json"
    man = run_dir / "MANIFEST.sha256"
    kept = [ln for ln in man.read_text().splitlines() if not ln.split()[-1].endswith(victim)]
    man.write_text("\n".join(kept) + "\n")
    base.publish_evidence(work, ident["run_id"],
                          {q.name: q for q in run_dir.iterdir() if q.is_file()}, remote)
    r = _finalize(work, remote, run_dir, ident, external_observation=_external(ident, template_exit,
                                                  json.loads((run_dir / "assignment.json").read_text())))
    out.append(_verdict("C03-01-required-omitted-from-manifest", fin.R_REQUIRED_ARTIFACT_ABSENT,
                        r.get("reason_codes") or [],
                        "the file is present but the manifest omits it, so a manifest-defined "
                        "population would never compare it"))

    # ---- a required remote artifact genuinely absent --------------------------------
    case, remote, work, run_dir = build("C03-02-missing-remote-artifact")
    victim = "logger_summary.json"
    (run_dir / victim).unlink()
    base.publish_evidence(work, ident["run_id"],
                          {q.name: q for q in run_dir.iterdir() if q.is_file()}, remote)
    # The committed tree genuinely lacks the object; the local copy is restored so the local pass
    # succeeds and the absence is discovered where it is real - at the fetched comparison.
    shutil.copy2(template / victim, run_dir / victim)
    r = _finalize(work, remote, run_dir, ident, external_observation=_external(ident, template_exit,
                                                  json.loads((run_dir / "assignment.json").read_text())))
    out.append(_verdict("C03-02-missing-remote-artifact", fin.R_REMOTE_ARTIFACT_MISSING,
                        r.get("reason_codes") or [],
                        "the committed tree lacks an object the local package still has"))

    # ---- wrong remote SIZE ----------------------------------------------------------
    case, remote, work, run_dir = build("C03-03-wrong-remote-size")
    altered = (template / "screening.json").read_bytes() + b" "
    base.publish_evidence(work, ident["run_id"],
                          {q.name: q for q in run_dir.iterdir() if q.is_file()}, remote,
                          override={"screening.json": altered})
    shutil.copy2(template / "screening.json", run_dir / "screening.json")
    r = _finalize(work, remote, run_dir, ident, external_observation=_external(ident, template_exit,
                                                  json.loads((run_dir / "assignment.json").read_text())))
    codes = r.get("reason_codes") or []
    out.append({"control": "C03-03-wrong-remote-size", "group": "C03",
                "expected_reason_code": fin.R_REMOTE_ARTIFACT_SIZE,
                "actual_reason_codes": codes,
                "actual_reason_code": (fin.R_REMOTE_ARTIFACT_SIZE
                                       if fin.R_REMOTE_ARTIFACT_SIZE in codes
                                       else (codes[0] if codes else None)),
                "refused": bool(codes),
                "failed_at_named_predicate": fin.R_REMOTE_ARTIFACT_SIZE in codes,
                "note": "one byte string yields both a size and a digest, so the size predicate is "
                        "reported alongside the digest one"})

    # ---- wrong but VALID commit/tree boundary --------------------------------------
    case, remote, work, run_dir = build("C03-04-wrong-valid-boundary")
    first = base.publish_evidence(work, ident["run_id"],
                                  {q.name: q for q in run_dir.iterdir() if q.is_file()}, remote)
    env2 = {**os.environ, "GIT_AUTHOR_NAME": "f", "GIT_AUTHOR_EMAIL": "f@x",
            "GIT_COMMITTER_NAME": "f", "GIT_COMMITTER_EMAIL": "f@x"}
    extra = run_dir.parent / "EXTRA_EVIDENCE.txt"
    extra.write_text("a different valid published commit\n")
    subprocess.run(["git", "-C", str(work), "add", "-f", str(extra)], check=True, env=env2)
    subprocess.run(["git", "-C", str(work), "commit", "-q", "-m", "second valid commit"],
                   check=True, env=env2)
    subprocess.run(["git", "-C", str(work), "push", "-q", str(remote), "HEAD:refs/heads/evidence"],
                   check=True, env=env2)
    decoy = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(work),
                           capture_output=True, text=True).stdout.strip()
    decoy_tree = subprocess.run(["git", "rev-parse", f"{first}^{{tree}}"], cwd=str(work),
                                capture_output=True, text=True).stdout.strip()
    # The inventory describes the assigned boundary, so the substitute is a valid commit whose
    # declared tree belongs to a different commit entirely - and the expected population is about the
    # assigned subject, which the substitution contradicts.
    r = _finalize(work, remote, run_dir, ident, external_observation=_external(ident, template_exit,
                                                  json.loads((run_dir / "assignment.json").read_text())),
                  boundary=(decoy, decoy_tree))
    out.append(_verdict("C03-04-wrong-valid-boundary", fin.R_BOUNDARY_MISMATCH,
                        r.get("reason_codes") or [],
                        f"a real commit {decoy[:8]} with tree {decoy_tree[:8]} (which is {first[:8]}'s "
                        "tree) substituted for the declared boundary"))

    # ---- correct declared boundary while the branch has advanced -------------------
    case, remote, work, run_dir = build("C03-05-declared-boundary-with-later-head")
    first = base.publish_evidence(work, ident["run_id"],
                                  {q.name: q for q in run_dir.iterdir() if q.is_file()}, remote)
    first_tree = subprocess.run(["git", "rev-parse", f"{first}^{{tree}}"], cwd=str(work),
                                capture_output=True, text=True).stdout.strip()
    env = {**os.environ, "GIT_AUTHOR_NAME": "f", "GIT_AUTHOR_EMAIL": "f@x",
           "GIT_COMMITTER_NAME": "f", "GIT_COMMITTER_EMAIL": "f@x"}
    advance = run_dir.parent / "LATER_EVIDENCE.txt"
    advance.write_text("a later evidence commit on the same branch\n")
    subprocess.run(["git", "-C", str(work), "add", "-f", str(advance)], check=True, env=env)
    subprocess.run(["git", "-C", str(work), "commit", "-q", "-m", "later evidence"],
                   check=True, env=env)
    subprocess.run(["git", "-C", str(work), "push", "-q", str(remote),
                    "HEAD:refs/heads/evidence"], check=True, env=env)
    later = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(work),
                           capture_output=True, text=True).stdout.strip()
    r = _finalize(work, remote, run_dir, ident, external_observation=_external(ident, template_exit,
                                                  json.loads((run_dir / "assignment.json").read_text())),
                  boundary=(first, first_tree))
    out.append({"control": "C03-05-declared-boundary-with-later-head", "group": "C03",
                "expected_reason_code": None,
                "actual_reason_codes": r.get("reason_codes") or [],
                "actual_reason_code": (r.get("reason_codes") or [None])[0],
                "refused": not r.get("finalized"),
                "failed_at_named_predicate": bool(r.get("finalized")),
                "note": f"declared boundary {first[:8]} verified although the branch advanced to "
                        f"{later[:8]}"})

    return out


def _external(ident: dict, exit_code: int, assignment: dict | None = None) -> dict:
    """An external observation consistent with the template record's actual technical outcome.

    The template carries one failed technical stage -- committed-artifact verification, which cannot
    succeed before publication -- so the process genuinely exited nonzero. A fixture claiming exit 0
    would be a *contradictory* observation, and the consumer is right to refuse it. The exit is taken
    from the record rather than invented.

    The binding is copied from the run's own pre-execution assignment when one is supplied. An
    observation the parent never wrote cannot be re-pointed at a different execution, so its identity
    block has to agree with the assignment in every field the consumer compares - parent, both
    invocation identities, mode, command and boundary included. Supplying a partial block would make
    the observation the thing that fails, which is not what any of these controls is about.
    """
    binding = dict((assignment or {}).get("assigned_population") and {} or {})
    if assignment is None:
        binding = {"candidate_head": ident["candidate"], "candidate_tree": ident["tree"],
                   "run_id": ident["run_id"], "invocation_id": ident["invocation_id"]}
        command, boundary = ["fixture"], {"cwd": "fixture", "run_root": "fixture"}
    else:
        binding = {k: assignment[k] for k in
                   ("candidate_head", "candidate_tree", "candidate_parent", "run_id",
                    "invocation_id", "producer_invocation_id", "supervisor_invocation_id", "mode")}
        command = list(assignment.get("command") or [])
        boundary = dict(assignment.get("execution_boundary") or {})
    return {"schema": "a7-external-termination-observation/1",
            "observation_class": "EXTERNAL",
            "observed_by": "a7h.g02_supervisor.supervise (parent process)",
            "derived_from_producer_ledger": False,
            "derived_from_child_self_report": False,
            "actual_termination": {"returncode": exit_code, "signalled": False, "signal": None,
                                   "succeeded": exit_code == 0, "started_utc": "fixture",
                                   "terminated_utc": "fixture", "duration_seconds": 0.0,
                                   "reaped": True},
            "assignment": binding,
            "command": command,
            "execution_boundary": boundary}


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    root = Path(a.root); root.mkdir(parents=True, exist_ok=True)
    # This suite drives real finalize() against disposable repositories, so it must hold an explicit
    # fixture grant. Without one the fixed authority correctly refuses the fixture origin -- which is
    # itself the C02 guarantee, and the reason the grant has to be stated rather than assumed.
    os.environ[fin.FIXTURE_AUTHORITY_ENV] = str(root / "C03-00-baseline" / "fixture-origin.git")
    controls = run_controls(Path(a.template), root)
    doc = {"schema": "a7-g02-c03-controls/1", "evidence_class": "DETERMINISTIC FIXTURE",
           "controls": controls,
           "passed": sum(1 for c in controls if c["failed_at_named_predicate"]),
           "total": len(controls),
           "failed": [c["control"] for c in controls if not c["failed_at_named_predicate"]]}
    Path(a.out).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    for c in controls:
        print(f"{'PASS' if c['failed_at_named_predicate'] else 'FAIL'} {c['control']:44s} "
              f"expected={c['expected_reason_code']} actual={c['actual_reason_code']}")
    print(f"\n{doc['passed']}/{doc['total']} passed")
    return 0 if doc["passed"] == doc["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
