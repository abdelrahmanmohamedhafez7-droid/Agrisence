#!/usr/bin/env python3
"""Exercise Phase B against an isolated fixture repository.

Phase B decides whether a run may be called finalized. Its negative controls have to be run
against a repository it does not control, or the control is only proving that the live
repository happens to be in the state the test assumed. This script builds a throwaway origin
and checkout under a temporary directory, constructs a genuinely valid package there, and then
runs Phase B once positively and once per injected defect.

Nothing here touches the A7 repository, its refs, or its evidence. Every scenario runs against
objects created inside the temporary directory and destroyed with it.

Usage:  python3 verify_phase_b_fixture.py [--json]
Exit:   0 if the positive finalizes and every negative refuses for its own reason; 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from a7h import r3_finalize as F  # noqa: E402
from a7h import r3_finalize_stage_outputs as OUTPUTS  # noqa: E402
from a7h import r3_gate  # noqa: E402


def _git(*args: str, cwd: pathlib.Path | None = None) -> str:
    proc = subprocess.run(["git", *args], cwd=str(cwd) if cwd else None,
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {proc.stderr.strip()}")
    return proc.stdout.strip()


def build_fixture(root: pathlib.Path) -> dict:
    origin = root / "origin.git"
    work = root / "work"
    subprocess.run(["git", "init", "--bare", "-q", str(origin)], check=True)
    work.mkdir()
    _git("init", "-q", cwd=work)
    _git("config", "user.email", "a7@example.invalid", cwd=work)
    _git("config", "user.name", "A7 fixture", cwd=work)
    (work / "src").mkdir()
    (work / "src" / "a.txt").write_text("baseline\n")
    _git("add", "-A", cwd=work)
    _git("commit", "-q", "-m", "baseline", cwd=work)
    candidate = _git("rev-parse", "HEAD", cwd=work)
    tree = _git("rev-parse", "HEAD^{tree}", cwd=work)
    _git("remote", "add", "origin", str(origin), cwd=work)
    _git("push", "-q", "origin", "HEAD:refs/heads/agent", cwd=work)

    mode = "host-only"
    run_dir = work / "evidence" / "run1"
    run_dir.mkdir(parents=True)
    summary = {
        "mode": mode, "run_id": "run1", "invocation_id": "inv-1",
        "candidate": candidate, "candidate_tree": tree, "candidate_parent": candidate,
        "population": ["tests/t.py"], "executed_controls": ["A7-T-01"],
        "protected_reference_disposition": {"checked": len(r3_gate.FROZEN_PROTECTED_REFS)},
        "stray_containment_disposition": {"contained": True},
        "enclosing_exit": 0,
        "mandatory_stage_outcomes": {
            s: {"attempted": True, "ok": True, "reason": "OK", "exit_code": 0}
            for s in F.mandatory_stages_for(mode)},
        "certified": False,
        "certification_reason": "MANDATORY_STAGE_FAILED:COMMITTED_ARTIFACT_VERIFICATION",
    }
    frozen = F.summary_preimage(summary)["text"].encode("utf-8")
    F.write_phase_a(run_dir, summary=json.loads(frozen),
                    verification={"final": {"ok": True, "reason": "OK"}},
                    summary_bytes=frozen, why="fixture")
    for name in F.mode_required_artifacts(mode):
        path = run_dir / name
        if not path.is_file():
            path.write_text('{"fixture": true}\n')
    F._read_manifest  # the same row format the harness writes
    rows = []
    import hashlib
    for path in sorted(run_dir.rglob("*")):
        if path.is_file() and path.name != "MANIFEST.sha256":
            rows.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  "
                        f"{path.stat().st_size}  {path.relative_to(run_dir).as_posix()}")
    (run_dir / "MANIFEST.sha256").write_text("\n".join(rows) + "\n")
    _git("add", "-A", cwd=work)
    _git("commit", "-q", "-m", "evidence run1", cwd=work)
    _git("push", "-q", "origin", "HEAD:refs/heads/agent", cwd=work)
    return {"origin": str(origin), "work": work, "run_dir": run_dir,
            "candidate": candidate, "tree": tree, "mode": mode}


def base_kwargs(ctx: dict) -> dict:
    return dict(
        run_dir=ctx["run_dir"], evidence_dir=ctx["run_dir"], repo=ctx["work"],
        origin=ctx["origin"], publication_target="refs/heads/agent",
        expected_candidate=ctx["candidate"], expected_tree=ctx["tree"],
        expected_run_id="run1", expected_invocation_id="inv-1",
        protected_refs=dict(r3_gate.FROZEN_PROTECTED_REFS),
        stray_containment_head=r3_gate.STRAY_CONTAINMENT_HEAD,
        observed_protected_refs=dict(r3_gate.FROZEN_PROTECTED_REFS),
        observed_stray_head=r3_gate.STRAY_CONTAINMENT_HEAD,
        expected_mode=ctx["mode"], assigned_origin=ctx["origin"],
        assigned_publication_target="refs/heads/agent")


def _rewrite_record(run_dir: pathlib.Path, mutate) -> None:
    """Edit the Phase A record and re-digest it, so the intended check is the one that refuses."""
    path = run_dir / F.PHASE_A_NAME
    record = json.loads(path.read_text())
    record.pop("outcome_digest", None)
    mutate(record)
    record["outcome_digest"] = F.phase_a_digest(record)
    path.write_text(json.dumps(record, indent=2) + "\n")


def _rebuild_manifest(run_dir: pathlib.Path) -> None:
    import hashlib
    rows = []
    for path in sorted(run_dir.rglob("*")):
        if path.is_file() and path.name != "MANIFEST.sha256":
            rows.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  "
                        f"{path.stat().st_size}  {path.relative_to(run_dir).as_posix()}")
    (run_dir / "MANIFEST.sha256").write_text("\n".join(rows) + "\n")


NEGATIVES = [
    ("origin_not_the_assigned_origin", "PUBLICATION_ORIGIN_IS_NOT_THE_ASSIGNED_ORIGIN",
     lambda kw, rd: kw.update(origin="/nonexistent/origin")),
    ("target_not_the_assigned_ref", "PUBLICATION_TARGET_IS_NOT_THE_ASSIGNED_REF",
     lambda kw, rd: kw.update(publication_target="refs/heads/a-different-branch")),
    ("protected_refs_narrowed", "PROTECTED_REFERENCE_UNVERIFIED",
     lambda kw, rd: kw.update(protected_refs={
         "parallel/a7-secure-transport": r3_gate.FROZEN_PROTECTED_REFS["parallel/a7-secure-transport"]})),
    ("protected_ref_value_changed", "PROTECTED_REFERENCE_UNVERIFIED",
     lambda kw, rd: kw.update(protected_refs={k: ("0" * 40 if k == "parallel/a7-secure-transport" else v)
                                              for k, v in r3_gate.FROZEN_PROTECTED_REFS.items()})),
    ("stray_head_readopted", "STRAY_CONTAINMENT_UNVERIFIED",
     lambda kw, rd: kw.update(stray_containment_head="1cabc3467dbad731953261027defbb72712413ab")),
    ("candidate_tree_is_not_the_commit", "EXPECTED_IDENTITY_MISMATCH",
     lambda kw, rd: kw.update(expected_tree="1" * 40)),
    ("mode_is_not_defined", "MODE_HAS_NO_MANDATORY_POPULATION",
     lambda kw, rd: _rewrite_record(rd, lambda d: d.__setitem__("mode", "connected"))),
    ("enclosing_exit_not_bound", "ENCLOSING_EXIT_NOT_BOUND_TO_PHASE_A",
     lambda kw, rd: _rewrite_record(rd, lambda d: d.__setitem__("enclosing_exit", 1))),
    ("mandatory_artifact_absent_digests_valid", "MANDATORY_ARTIFACT_ABSENT_FROM_PACKAGE",
     lambda kw, rd: ((rd / "screening.json").unlink(), _rebuild_manifest(rd))),
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    results = []
    root = pathlib.Path(tempfile.mkdtemp(prefix="a7-phaseb-fixture-"))
    try:
        ctx = build_fixture(root)
        clean_record = (ctx["run_dir"] / F.PHASE_A_NAME).read_bytes()
        clean_manifest = (ctx["run_dir"] / "MANIFEST.sha256").read_bytes()

        pos = F.finalize(**base_kwargs(ctx))
        results.append({"scenario": "valid_package_and_publication",
                        "expected": "finalized",
                        "observed": "finalized" if pos.get("finalized") else "refused",
                        "reason_codes": pos.get("reason_codes"),
                        "pass": pos.get("finalized") is True and pos.get("reason_codes") == []})

        for name, expected, apply_defect in NEGATIVES:
            (ctx["run_dir"] / F.PHASE_A_NAME).write_bytes(clean_record)
            (ctx["run_dir"] / "MANIFEST.sha256").write_bytes(clean_manifest)
            kw = base_kwargs(ctx)
            apply_defect(kw, ctx["run_dir"])
            got = F.finalize(**kw)
            codes = got.get("reason_codes") or []
            results.append({"scenario": name, "expected": expected,
                            "observed": codes[0] if codes else "FINALIZED",
                            "reason_codes": codes,
                            "pass": got.get("finalized") is False and expected in codes})
    finally:
        shutil.rmtree(root, ignore_errors=True)

    ok = all(r["pass"] for r in results)
    if args.json:
        print(json.dumps({"controls": len(results), "passed": sum(r["pass"] for r in results),
                          "results": results}, indent=2))
    else:
        for r in results:
            print(("PASS " if r["pass"] else "FAIL ") + f"{r['scenario']}: {r['observed']}")
        print(f"\n{sum(r['pass'] for r in results)}/{len(results)} controls behaved as required")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
