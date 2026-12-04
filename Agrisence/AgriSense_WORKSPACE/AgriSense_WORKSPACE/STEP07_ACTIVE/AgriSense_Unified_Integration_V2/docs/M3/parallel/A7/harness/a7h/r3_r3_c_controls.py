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
    summary = {
        "mode": "readiness", "run_id": run_dir.name, "candidate": candidate,
        "candidate_tree": candidate_tree, "candidate_parent": _git(repo, "rev-parse", "HEAD^")
        if _git(repo, "rev-list", "--count", "HEAD") != "1" else candidate,
        "population": ["node"] * 3, "executed_controls": ["A7-FIXTURE"],
        "certified": False, "certification_reason": "fixture",
    }
    (run_dir / "run_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    from a7h import r3_finalize  # noqa: PLC0415

    r3_finalize.write_phase_a(run_dir, summary=summary, verification={"fixture": True},
                              why="fixture phase A")
    # The manifest describes the run directory, which is the unit Phase B verifies.
    rows = []
    for path in sorted(run_dir.rglob("*")):
        if path.is_file():
            import hashlib  # noqa: PLC0415

            data = path.read_bytes()
            rows.append(f"{hashlib.sha256(data).hexdigest()}  {len(data)}  "
                        f"{path.relative_to(run_dir).as_posix()}")
    (run_dir / "MANIFEST.sha256").write_text("\n".join(rows) + "\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "evidence")
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    _git(repo, "remote", "add", "fixture", str(remote))
    _git(repo, "push", "-q", "fixture", "main:refs/heads/evidence")
    return {"repo": repo, "remote": remote, "run_dir": run_dir, "candidate": candidate,
            "candidate_tree": candidate_tree}


def _finalize(fixture: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    from a7h import r3_finalize  # noqa: PLC0415

    kwargs = {
        "run_dir": fixture["run_dir"],
        "evidence_dir": fixture["run_dir"],
        "repo": fixture["repo"],
        "origin": str(fixture["remote"]),
        "publication_target": "refs/heads/evidence",
        "expected_candidate": fixture["candidate"],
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


def _recommit(fixture: dict[str, Any]) -> None:
    _git(fixture["repo"], "add", "-A")
    _git(fixture["repo"], "commit", "-q", "-m", "fixture edit")
    _git(fixture["repo"], "push", "-q", "fixture", "main:refs/heads/evidence")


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
        (run_dir / "artifact.json").write_text('{"ok": false}\n')
        data = (run_dir / "artifact.json").read_bytes()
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
        _recommit(fixture)
        # Publish the *older* commit: the published tree still holds the original bytes.
        _git(fixture["repo"], "push", "-q", "--force", "fixture",
             f"{previous}:refs/heads/evidence")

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
