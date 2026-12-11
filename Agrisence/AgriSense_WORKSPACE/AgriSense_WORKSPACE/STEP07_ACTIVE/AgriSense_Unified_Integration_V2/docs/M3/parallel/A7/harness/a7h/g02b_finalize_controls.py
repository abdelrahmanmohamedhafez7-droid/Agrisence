"""G2-B controls that exercise ``finalize()`` itself.

The earlier G2-B controls called the observation helpers directly. That proves the helpers classify
inputs; it does not prove the finalizer refuses. These controls drive the real ``finalize()`` with a
real package and perturb exactly one thing per control.

The remote is a local bare repository seeded by pushing the real protected refs into it. Nothing on
the network moves: the fixture is a copy, built by a local push from the checkout, and the protected
refs themselves are never written to. Each control then perturbs only the *evidence* it publishes,
so the refusal cannot be attributed to an incidental reference mismatch.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from a7h import r3_finalize as fin
from a7h import r3_gate

REPO = Path("/home/user/Agrisence")


def _git(*args: str, cwd: Path | None = None, env: dict | None = None) -> str:
    proc = subprocess.run(["git", *args], cwd=str(cwd or REPO), capture_output=True, text=True,
                          env=env)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {proc.stderr.strip()[:300]}")
    return proc.stdout.strip()


def seed_fixture_remote(root: Path) -> Path:
    """A bare repo carrying the real protected refs, plus a branch to publish evidence to."""
    bare = root / "fixture-origin.git"
    _git("init", "--bare", "-q", str(bare))
    # The checkout is shallow and the fixture is disposable and local; it may accept a shallow push.
    # No real reference is touched and nothing leaves the machine.
    _git("config", "receive.shallowUpdate", "true", cwd=bare)
    # Copy the protected refs at their frozen heads. This is a local push of objects already held by
    # the checkout; it moves no remote reference.
    for name, sha in r3_gate.FROZEN_PROTECTED_REFS.items():
        _git("push", "-q", str(bare), f"{sha}:refs/heads/{name}")
    stray = r3_gate.STRAY_CONTAINMENT_HEAD
    try:
        _git("push", "-q", str(bare), f"{stray}:refs/heads/arena/2992a1da-agrisense")
    except RuntimeError:
        pass  # the stray commit may not be present locally; its absence is reported, not hidden
    return bare


def build_work_tree(root: Path, template: Path, candidate: str, tree: str) -> Path:
    """A clean checkout of the candidate, into which evidence will be committed."""
    work = root / "work"
    _git("clone", "-q", "--no-hardlinks", str(REPO), str(work))
    _git("checkout", "-q", "--detach", candidate, cwd=work)
    return work


def publish_evidence(work: Path, run_id: str, files: dict[str, Path], remote: Path,
                     override: dict[str, bytes] | None = None) -> str:
    """Commit the package into the fixture work tree and push it to the fixture remote."""
    target = (work / "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
              "AgriSense_Unified_Integration_V2/docs/M3/parallel/A7/development/"
              f"r3_authoritative_runner_engineering/bounded_readiness/{run_id}")
    # Files already in place are left alone: the fixture mutates the package in the work tree, so
    # copying it onto itself is not a publish.
    for name, src in files.items():
        dst = target / name
        if dst.exists() and dst.resolve() == Path(src).resolve():
            continue
        shutil.copy2(src, dst)
    # An override writes in the work tree only. The package the finalizer reads locally stays exactly
    # as the manifest describes it, so the *published* object is what differs -- which is the only way
    # to reach the remote digest predicate instead of tripping the local one first.
    for name, blob in (override or {}).items():
        (target / name).write_bytes(blob)
    env = {**os.environ, "GIT_AUTHOR_NAME": "fixture", "GIT_AUTHOR_EMAIL": "f@x",
           "GIT_COMMITTER_NAME": "fixture", "GIT_COMMITTER_EMAIL": "f@x"}
    _git("add", "-f", str(target.relative_to(work)), cwd=work, env=env)
    _git("commit", "-q", "-m", f"evidence {run_id}", cwd=work, env=env)
    sha = _git("rev-parse", "HEAD", cwd=work)
    _git("push", "-q", str(remote), "HEAD:refs/heads/evidence", cwd=work, env=env)
    return sha


def _identity_from(run_dir: Path) -> dict[str, str]:
    pa = json.loads((run_dir / "phase_a_outcome.json").read_text())
    return {"candidate": pa["candidate"], "tree": pa["candidate_tree"],
            "run_id": pa["run_id"], "invocation_id": pa["invocation_id"], "mode": pa["mode"]}


def _package_files(run_dir: Path) -> dict[str, Path]:
    """The published package, exactly as the manifest describes it.

    Phase B's own record is excluded only when it is absent from the manifest -- a manifest that lists
    it and a directory that does not hold it is an inconsistent package, and the fixture must not
    invent a package the production path would never produce.
    """
    listed = _manifest_names(run_dir)
    files = {p.name: p for p in run_dir.iterdir() if p.is_file()}
    return {k: v for k, v in files.items() if k in listed} if listed else files


def _manifest_names(run_dir: Path) -> set[str]:
    man = run_dir / "MANIFEST.sha256"
    if not man.is_file():
        return set()
    names = set()
    for line in man.read_text().splitlines():
        if line.strip():
            parts = line.split("  ", 2)
            if len(parts) == 3:
                names.add(parts[2].strip())
    return names


def _finalize(work: Path, remote: Path, run_dir: Path, ident: dict, *, target="refs/heads/evidence",
              expected_candidate=None, expected_run=None, expected_invocation=None,
              expected_mode=None, assigned_target=None) -> dict[str, Any]:
    return fin.finalize(
        run_dir=run_dir, evidence_dir=run_dir, repo=work, origin=str(remote),
        publication_target=target,
        expected_candidate=expected_candidate or ident["candidate"],
        expected_tree=ident["tree"],
        expected_run_id=expected_run or ident["run_id"],
        expected_invocation_id=expected_invocation or ident["invocation_id"],
        protected_refs=dict(r3_gate.FROZEN_PROTECTED_REFS),
        stray_containment_head=r3_gate.STRAY_CONTAINMENT_HEAD,
        expected_mode=expected_mode if expected_mode is not None else ident["mode"],
        assigned_origin=str(remote),
        assigned_publication_target=assigned_target)


def run_controls(template: Path, root: Path) -> list[dict[str, Any]]:
    ident = _identity_from(template)
    files = _package_files(template)
    out: list[dict[str, Any]] = []

    def control(name, expected, mutate=None, expect_args=None, note="", publish_override=None):
        case = root / name
        if case.exists():
            shutil.rmtree(case)
        case.mkdir(parents=True)
        remote = seed_fixture_remote(case)
        work = build_work_tree(case, template, ident["candidate"], ident["tree"])
        # The evidence directory must live *inside* the work tree, exactly as it does in production:
        # the finalizer resolves it relative to the repository to locate the published objects.
        run_dir = (work / "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
                   "AgriSense_Unified_Integration_V2/docs/M3/parallel/A7/development/"
                   f"r3_authoritative_runner_engineering/bounded_readiness/{ident['run_id']}")
        run_dir.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(template, run_dir)
        # Phase B's own record is not part of a package being finalized; the canonical template's
        # manifest does not list it, so it is dropped to keep directory and manifest consistent.
        if fin.PHASE_B_NAME not in _manifest_names(run_dir):
            (run_dir / fin.PHASE_B_NAME).unlink(missing_ok=True)
        # Mutate *before* publishing, and publish from the mutated directory. Reading the files from
        # the template instead copied the originals over the mutation, which made every perturbation
        # silently disappear and the control "pass" as a clean finalization.
        if mutate:
            mutate(run_dir, {p.name: p for p in run_dir.iterdir() if p.is_file()})
        # Publish from a staging copy, and let the finalizer read the pristine package elsewhere.
        # One directory cannot be both "what was published" and "what is claimed locally": altering it
        # for the published side would also alter the local side, so the local digest check would fire
        # and the remote check would never be reached.
        staged = case / "staged"
        shutil.copytree(run_dir, staged)
        publish_from = {q.name: q for q in staged.iterdir() if q.is_file()}
        publish_evidence(work, ident["run_id"], publish_from, remote, override=publish_override)
        if publish_override:
            # The commit now carries the altered bytes. Restore the working copy to the pristine
            # package so the local digest check passes and the *remote* one is what refuses -- which
            # is the only arrangement that reaches the remote predicate at all.
            for fname in publish_override:
                shutil.copy2(template / fname, run_dir / fname)
        args = expect_args or {}
        result = _finalize(work, remote, run_dir, ident, **args)
        codes = result.get("reason_codes") or []
        out.append({"control": name, "group": "G2-B", "expected_reason_code": expected,
                    "actual_reason_codes": codes,
                    "actual_reason_code": codes[0] if codes else None,
                    "refused": bool(codes),
                    "failed_at_named_predicate": (codes[:1] == [expected]),
                    "note": note})
        return result

    # baseline: the unperturbed fixture must finalize, or nothing below means anything
    base = control("G2B-F00-baseline", None)
    # ...and the baseline result is only a control if it actually succeeded
    out[-1]["failed_at_named_predicate"] = bool(base.get("finalized"))
    out[-1]["note"] = f"positive control: finalized={base.get('finalized')}"

    control("G2B-F01-wrong-publication-target", fin.R_TARGET_NOT_FIXED,
            expect_args={"target": "refs/heads/not-the-assigned-ref",
                         "assigned_target": "refs/heads/evidence"},
            note="publishes somewhere other than the assignment names")

    def drop_required(run_dir, lf):
        # Remove the artifact *and* its manifest line, so the refusal is about required coverage
        # rather than about an unexplained digest mismatch.
        victim = "semantic_verifier.json"  # a mandatory host-only stage result
        (run_dir / victim).unlink(missing_ok=True)
        lf.pop(victim, None)
        man = run_dir / "MANIFEST.sha256"
        if man.is_file():
            kept = [ln for ln in man.read_text().splitlines()
                    if ln.strip() and not ln.split()[-1].endswith(victim)]
            man.write_text("\n".join(kept) + "\n")
        return lf

    control("G2B-F02-missing-required-artifact", fin.R_REQUIRED_ARTIFACT_ABSENT,
            mutate=drop_required, note="a mandatory stage's result is absent from the package")

    altered = (template / "screening.json").read_bytes() + b"\n"
    control("G2B-F03-altered-committed-artifact", fin.R_REMOTE_ARTIFACT_DIGEST,
            publish_override={"screening.json": altered},
            note="the published object differs from the manifest; the local package is untouched")

    def alter_summary(run_dir, lf):
        p = run_dir / "run_summary.json"
        d = json.loads(p.read_text())
        d["mode"] = "host-only"  # unchanged value: only whitespace below differs
        p.write_text(json.dumps(d, indent=2, sort_keys=True) + "\n\n")
        return lf

    control("G2B-F04-altered-immutable-summary", fin.R_PHASE_A_INCOMPLETE,
            mutate=alter_summary,
            note="the summary bytes no longer recompute to the digest Phase A stated")

    control("G2B-F05-wrong-candidate", fin.R_EXPECTED_IDENTITY_MISMATCH,
            expect_args={"expected_candidate": "0" * 40},
            note="a different candidate than the record names")
    control("G2B-F06-wrong-run", fin.R_EXPECTED_IDENTITY_MISMATCH,
            expect_args={"expected_run": "a7cp01-run.not-this-one"},
            note="a different run id than the record names")
    control("G2B-F07-wrong-invocation", fin.R_EXPECTED_IDENTITY_MISMATCH,
            expect_args={"expected_invocation": "not-this-invocation"},
            note="a different invocation than the record names")

    def drop_enclosing(run_dir, lf):
        # ENCLOSING_PROCESS is mandatory for the mode, so removing it is *also* a coverage failure.
        # That is fine: the control is that the record is refused, and the named predicate is
        # checked separately by F09, which keeps every field present and only contradicts the value.
        p = run_dir / "phase_a_outcome.json"
        d = json.loads(p.read_text())
        d.pop("enclosing_exit", None)
        if isinstance(d.get("mandatory_stage_outcomes"), dict):
            d["mandatory_stage_outcomes"].pop("ENCLOSING_PROCESS", None)
        d["outcome_digest"] = fin.phase_a_digest(d)
        p.write_text(json.dumps(d, indent=2, sort_keys=True) + "\n")
        return lf

    control("G2B-F08-missing-enclosing-outcome", fin.R_EXIT_UNBOUND,
            mutate=drop_enclosing,
            note="the supervisor's own exit is absent from the record")

    def contradict_enclosing(run_dir, lf):
        p = run_dir / "phase_a_outcome.json"
        d = json.loads(p.read_text())
        # technical stages all succeeded in this record, so exit 0 is claimed where 1 was observed
        d["enclosing_exit"] = 0
        d["outcome_digest"] = fin.phase_a_digest(d)
        p.write_text(json.dumps(d, indent=2, sort_keys=True) + "\n")
        return lf

    # F10: the artifact boundary. The evidence directory must resolve *inside* the repository, because
    # the published objects are located relative to it. A package outside the tree has no boundary to
    # publish into, and the predicate that says so is R_MANIFEST_ABSENT at the relative-path step.
    def outside_tree():
        case = root / "G2B-F10-wrong-artifact-boundary"
        if case.exists():
            shutil.rmtree(case)
        case.mkdir(parents=True)
        remote = seed_fixture_remote(case)
        work = build_work_tree(case, template, ident["candidate"], ident["tree"])
        # The real package, published normally...
        inside = (work / "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
                  "AgriSense_Unified_Integration_V2/docs/M3/parallel/A7/development/"
                  f"r3_authoritative_runner_engineering/bounded_readiness/{ident['run_id']}")
        inside.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(template, inside)
        if fin.PHASE_B_NAME not in _manifest_names(inside):
            (inside / fin.PHASE_B_NAME).unlink(missing_ok=True)
        publish_evidence(work, ident["run_id"],
                         {q.name: q for q in inside.iterdir() if q.is_file()}, remote)
        # ...and claimed from a directory that is not inside the repository at all.
        stray = case / "outside-package"
        shutil.copytree(inside, stray)
        result = _finalize(work, remote, stray, ident)
        codes = result.get("reason_codes") or []
        return {"control": "G2B-F10-wrong-artifact-boundary", "group": "G2-B",
                "expected_reason_code": fin.R_MANIFEST_ABSENT,
                "actual_reason_codes": codes,
                "actual_reason_code": codes[0] if codes else None,
                "refused": bool(codes),
                "failed_at_named_predicate": codes[:1] == [fin.R_MANIFEST_ABSENT],
                "note": "a package claimed from outside the repository has no artifact boundary"}

    out.append(outside_tree())

    control("G2B-F09-contradictory-enclosing-outcome", fin.R_EXIT_UNBOUND,
            mutate=contradict_enclosing,
            note="a zero exit claimed for a run whose own stage failed")

    return out


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    root = Path(a.root)
    root.mkdir(parents=True, exist_ok=True)
    controls = run_controls(Path(a.template), root)
    doc = {"schema": "a7-g02b-finalize-controls/1",
           "evidence_class": "DETERMINISTIC FIXTURE",
           "exercises": "a7h.r3_finalize.finalize() with a real package",
           "fixture_remote": ("local bare repo seeded with the real protected refs by a local push; "
                              "no network reference was moved"),
           "controls": controls,
           "passed": sum(1 for c in controls if c["failed_at_named_predicate"]),
           "total": len(controls),
           "failed": [c["control"] for c in controls if not c["failed_at_named_predicate"]]}
    Path(a.out).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    for c in controls:
        print(f"{'PASS' if c['failed_at_named_predicate'] else 'FAIL'} {c['control']:42s} "
              f"expected={c['expected_reason_code']} actual={c['actual_reason_code']}")
    print(f"\n{c['passed'] if False else doc['passed']}/{doc['total']} passed")
    return 0 if doc["passed"] == doc["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
