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
from a7h import r3_finalize as fin
from a7h import r3_gate


def _finalize(work, remote, run_dir, ident, **kw):
    return fin.finalize(
        run_dir=run_dir, evidence_dir=run_dir, repo=work, origin=str(remote),
        publication_target=kw.pop("target", "refs/heads/evidence"),
        expected_candidate=kw.pop("candidate", ident["candidate"]),
        expected_tree=kw.pop("tree", ident["tree"]),
        expected_run_id=ident["run_id"], expected_invocation_id=ident["invocation_id"],
        protected_refs=dict(r3_gate.FROZEN_PROTECTED_REFS),
        stray_containment_head=r3_gate.STRAY_CONTAINMENT_HEAD,
        expected_mode=ident["mode"],
        **kw)


def _verdict(name, expected, codes, note=""):
    first = codes[0] if codes else None
    return {"control": name, "group": "C03", "expected_reason_code": expected,
            "actual_reason_codes": list(codes), "actual_reason_code": first,
            "refused": bool(codes), "failed_at_named_predicate": codes[:1] == [expected],
            "note": note}


def run_controls(template: Path, root: Path) -> list[dict[str, Any]]:
    ident = base._identity_from(template)
    # The template's own recorded exit, so the fixture observation describes the same execution.
    template_exit = json.loads(
        (template / "phase_a_outcome.json").read_text()).get("enclosing_exit")
    # Each case publishes to its own disposable remote, so the grant is set per case, always naming
    # that case's own literal. A single grant for the whole suite would not cover them.
    _set_grant = lambda case_name: os.environ.__setitem__(
        fin.FIXTURE_AUTHORITY_ENV, str(root / case_name / "fixture-origin.git"))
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
    obs = _external(ident, template_exit)
    ident_with_obs = dict(ident)
    base.publish_evidence(work, ident["run_id"],
                          {q.name: q for q in run_dir.iterdir() if q.is_file()}, remote)
    r = _finalize(work, remote, run_dir, ident_with_obs, external_observation=obs)
    out.append({"control": "C03-00-baseline", "group": "C03", "expected_reason_code": None,
                "actual_reason_codes": r.get("reason_codes") or [],
                "actual_reason_code": (r.get("reason_codes") or [None])[0],
                "refused": not r.get("finalized"),
                "failed_at_named_predicate": bool(r.get("finalized")),
                "note": "positive control: the unperturbed package must finalize"})

    # ---- a required local file omitted from the manifest ----------------------------
    case, remote, work, run_dir = build("C03-01-required-omitted-from-manifest")
    victim = "semantic_verifier.json"
    man = run_dir / "MANIFEST.sha256"
    kept = [ln for ln in man.read_text().splitlines() if not ln.split()[-1].endswith(victim)]
    man.write_text("\n".join(kept) + "\n")
    base.publish_evidence(work, ident["run_id"],
                          {q.name: q for q in run_dir.iterdir() if q.is_file()}, remote)
    r = _finalize(work, remote, run_dir, ident, external_observation=obs)
    out.append(_verdict("C03-01-required-omitted-from-manifest", fin.R_REQUIRED_ARTIFACT_ABSENT,
                        r.get("reason_codes") or [],
                        "the file is present but the manifest omits it, so a manifest-defined "
                        "population would never compare it"))

    # ---- a required remote artifact genuinely absent --------------------------------
    case, remote, work, run_dir = build("C03-02-missing-remote-artifact")
    # The finalizer reads the manifest from the package directory and the objects from the fetched
    # commit, and for a fixture both live in the same tree. So the deletion is committed first and the
    # local file is restored afterwards: the committed tree then genuinely lacks an object that the
    # manifest -- which is restored with it -- still names. Evidence paths are exempt from the dirty
    # check, which is what makes this arrangement expressible at all.
    victim = "logger_summary.json"
    (run_dir / victim).unlink()
    base.publish_evidence(work, ident["run_id"],
                          {q.name: q for q in run_dir.iterdir() if q.is_file()}, remote)
    shutil.copy2(template / victim, run_dir / victim)
    r = _finalize(work, remote, run_dir, ident, external_observation=obs)
    out.append(_verdict("C03-02-missing-remote-artifact", fin.R_REMOTE_ARTIFACT_MISSING,
                        r.get("reason_codes") or [],
                        "the committed tree lacks an object the manifest still names; the local "
                        "package is complete, so the absence is found at the remote comparison"))

    # ---- wrong remote SIZE with a correct digest impossible, so size alone ----------
    # Size and digest come from one byte string, so a size mismatch necessarily implies a digest
    # mismatch too. That is a property of the object, not a weakness of the check. The control
    # therefore asserts the size predicate is *reported*, and records that both fire.
    case, remote, work, run_dir = build("C03-03-wrong-remote-size")
    altered = (template / "screening.json").read_bytes() + b" "
    base.publish_evidence(work, ident["run_id"],
                          {q.name: q for q in run_dir.iterdir() if q.is_file()}, remote,
                          override={"screening.json": altered})
    # The commit carries the altered bytes; the local working copy is restored to the pristine
    # package so the local digest pass succeeds and the *remote* size predicate is reached.
    shutil.copy2(template / "screening.json", run_dir / "screening.json")
    r = _finalize(work, remote, run_dir, ident, external_observation=obs)
    codes = r.get("reason_codes") or []
    out.append({"control": "C03-03-wrong-remote-size", "group": "C03",
                "expected_reason_code": fin.R_REMOTE_ARTIFACT_SIZE,
                "actual_reason_codes": codes,
                "actual_reason_code": fin.R_REMOTE_ARTIFACT_SIZE if fin.R_REMOTE_ARTIFACT_SIZE in codes
                else (codes[0] if codes else None),
                "refused": bool(codes),
                "failed_at_named_predicate": fin.R_REMOTE_ARTIFACT_SIZE in codes,
                "note": "the artifact grew by one byte locally and was published altered; the size "
                        "predicate is reported alongside the digest one, because one byte string "
                        "yields both"})

    # ---- wrong but VALID commit/tree boundary --------------------------------------
    # The package is valid and published. A different real commit of this repository is offered as
    # the immutable evidence boundary. It exists and is reachable, so "not found" is not the answer:
    # the declared tree does not match, which is the named predicate.
    case, remote, work, run_dir = build("C03-04-wrong-valid-boundary")
    first = base.publish_evidence(work, ident["run_id"],
                                  {q.name: q for q in run_dir.iterdir() if q.is_file()}, remote)
    # A second, genuinely different published commit: the same package plus one extra evidence file.
    # It is a valid commit, it is reachable from the branch, and its tree is not the declared
    # boundary's tree. That is precisely the substitution the predicate must refuse.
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
    # The *declared* tree is taken from the earlier commit. The decoy commit exists at the remote and
    # is reachable, but it does not carry that tree -- so the refusal cannot be "the object is
    # missing", only "this is not the boundary that was declared".
    decoy_tree = subprocess.run(["git", "rev-parse", f"{first}^{{tree}}"], cwd=str(work),
                                capture_output=True, text=True).stdout.strip()
    r = _finalize(work, remote, run_dir, ident, external_observation=obs,
                  expected_boundary=(decoy, decoy_tree))
    out.append(_verdict("C03-04-wrong-valid-boundary", fin.R_BOUNDARY_MISMATCH,
                        r.get("reason_codes") or [],
                        f"a real commit {decoy[:8]} with a valid tree {decoy_tree[:8]} substituted "
                        "for the declared boundary"))

    # ---- correct declared boundary while the branch has advanced -------------------
    # The declared boundary is the publication commit; the branch then moves on with further evidence.
    # The earlier boundary must keep verifying: it is the boundary that was fixed, not HEAD.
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
    r = _finalize(work, remote, run_dir, ident, external_observation=obs,
                  expected_boundary=(first, first_tree))
    out.append({"control": "C03-05-declared-boundary-with-later-head", "group": "C03",
                "expected_reason_code": None,
                "actual_reason_codes": r.get("reason_codes") or [],
                "actual_reason_code": (r.get("reason_codes") or [None])[0],
                "refused": not r.get("finalized"),
                "failed_at_named_predicate": bool(r.get("finalized")),
                "note": f"declared boundary {first[:8]} verified although the branch advanced to "
                        f"{r.get('remote_head', '')[:8]}"})
    return out


def _external(ident: dict, exit_code: int) -> dict:
    """An external observation consistent with the template record's actual technical outcome.

    The template (g02ship) has one failed technical stage -- committed-artifact verification, which
    cannot succeed before publication -- so the process genuinely exited nonzero. A fixture claiming
    exit 0 for it would be a *contradictory* observation, and the consumer is right to refuse it.
    The exit is therefore taken from the record rather than invented.
    """
    return {"schema": "a7-external-termination-observation/1",
            "observation_class": "EXTERNAL",
            "observed_by": "a7h.g02_supervisor.supervise (parent process)",
            "derived_from_producer_ledger": False,
            "derived_from_child_self_report": False,
            "actual_termination": {"returncode": exit_code, "signalled": False, "signal": None,
                                   "succeeded": exit_code == 0, "started_utc": "fixture",
                                   "terminated_utc": "fixture", "duration_seconds": 0.0,
                                   "reaped": True},
            "assignment": {"candidate_head": ident["candidate"],
                           "candidate_tree": ident["tree"],
                           "run_id": ident["run_id"],
                           "invocation_id": ident["invocation_id"]},
            "command": ["fixture"], "execution_boundary": {"cwd": "fixture", "run_root": "fixture"}}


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
