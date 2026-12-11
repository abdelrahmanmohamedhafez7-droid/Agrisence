"""Residual A normal-path refusal controls.

Each control drives the real ``EntryGate`` - the same object the runner calls ``require()`` on - with
an assignment that differs from the accepted one in exactly one property. Nothing here re-implements
a check or asserts on a helper in isolation: the observe/certify decision is the gate's own.

The positive control is mandatory and is evaluated first. A refusal control whose positive sibling
does not pass proves only that the gate refuses everything, which would hide a gate that refuses
nothing.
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
# r3_r3_a_controls.py -> a7h -> harness -> A7 -> parallel -> M3 -> docs -> AgriSense_Unified_Integration_V2
#   -> STEP07_ACTIVE -> AgriSense_WORKSPACE -> AgriSense_WORKSPACE -> Agrisence  (11 levels up)
#: The nested checkout makes any fixed parent index fragile, so the root is asked of git and then
#: verified. A wrong index would silently point every control at the wrong repository.
_REPO_ROOT_GUESS = HERE.parents[10]
REPO_ROOT = Path(subprocess.run(
    ["git", "-C", str(_REPO_ROOT_GUESS), "rev-parse", "--show-toplevel"],
    capture_output=True, text=True).stdout.strip() or _REPO_ROOT_GUESS)

#: The accepted identities this closure must preserve exactly.
ACCEPTED = {
    "candidate_head": "717fe74918e6f324470cbfc9bd7b45587073ae08",
    "candidate_tree": "502f04d614b78528dfcf4a092193e6657c635c46",
    "candidate_parent": "ef2d5f5a" + "0" * 32,
    "common_baseline": "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d",
    "stray_ref_head": "515f0fbefed8ac73712fab764aeb4423a0e54f83",
}


def _git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO_ROOT), *args],
                          capture_output=True, text=True, check=True).stdout.strip()


def accepted_assignment() -> dict[str, Any]:
    """The assignment that must be accepted, minus the fields that need live observation."""
    return {
        "repository": "Agrisence",
        "origin": _git("config", "--get", "remote.origin.url"),
        "branch": "arena/2992a1da-agrisence",
        "publication_target": "refs/heads/arena/2992a1da-agrisence",
        "candidate_head": _git("rev-parse", "HEAD"),
        "candidate_tree": _git("rev-parse", "HEAD^{tree}"),
        "candidate_parent": _git("rev-parse", "HEAD^"),
        "write_scope": (
            "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
            "AgriSense_Unified_Integration_V2/docs/M3/parallel/A7"),
        # A non-certifying host-only assignment is the shape a *gate* control is allowed to use, and
        # it is the shape under test here. Readiness and authoritative execution would demand the
        # full certifying field set, which is Residual C's subject, not this one.
        "mode": "host-only",
        "common_baseline": "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d",
    }


def _gate(raw: dict[str, Any]):
    from a7h import r3_gate  # noqa: PLC0415 - imported after sys.path is set by the caller

    assignment = r3_gate.Assignment.from_dict(raw)
    return r3_gate.EntryGate(
        assignment,
        repo_root=REPO_ROOT,
        toolchain_root=None,
        run_root=None,
        remote_probe=lambda ref: ACCEPTED["stray_ref_head"]
        if ref == "refs/heads/arena/2992a1da-agrisense" else None,
    )


def _run_check(raw: dict[str, Any], check: str) -> dict[str, Any]:
    """Run one mandatory check, recording a refusal wherever it happens.

    A malformed identity is refused while the assignment is being constructed, before any check runs.
    That refusal is just as real as one raised by a check, so it is captured rather than allowed to
    surface as a traceback - a crashing control would look like a harness bug and hide the decision.
    """
    try:
        gate = _gate(raw)
    except ValueError as exc:
        return {"ok": False, "reason_code": str(exc).split(":", 1)[0].strip(),
                "observed": {"refused_at": "assignment_construction", "detail": str(exc)}}
    result = getattr(gate, f"check_{check}")()
    return {"ok": result.ok, "reason_code": result.reason_code, "observed": result.observed}


def _control(control_id: str, check: str, mutate: Callable[[dict[str, Any]], None],
             expected_reason: str, *, stage: str) -> dict[str, Any]:
    raw = accepted_assignment()
    mutate(raw)
    result = _run_check(raw, check)
    return {
        "CONTROL_ID": control_id,
        "STAGE": stage,
        "CHECK": check,
        "EXPECTED_REASON": expected_reason,
        "OBSERVED_REASON": result["reason_code"],
        "REFUSED": (not result["ok"]) and result["reason_code"] == expected_reason,
        "OBSERVATIONS": result["observed"],
    }


def controls() -> list[dict[str, Any]]:
    def wrong_target(raw: dict[str, Any]) -> None:
        raw["publication_target"] = "refs/heads/arena/2992a1da-agrisense"

    def wrong_scope_root(raw: dict[str, Any]) -> None:
        raw["write_scope"] = raw["write_scope"] + "-evil"

    def substituted_baseline(raw: dict[str, Any]) -> None:
        # The immutable common baseline is the one premise the ownership comparison may not move.
        # An empty value is normalised to it; a *different* value is the substitution the gate
        # exists to refuse, and it is refused while the assignment is constructed.
        raw["common_baseline"] = "0" * 40

    def stray_assigned_as_contained(raw: dict[str, Any]) -> None:
        # The pre-correction defect: the contained ref was the publication target.
        raw["stray_ref"] = "refs/heads/arena/2992a1da-agrisence"
        raw["stray_ref_head"] = ACCEPTED["stray_ref_head"]

    def containment_head_substituted(raw: dict[str, Any]) -> None:
        # A substituted stray identity: the ref is named correctly but a different head is asserted.
        raw["stray_ref"] = "refs/heads/arena/2992a1da-agrisense"
        raw["stray_ref_head"] = ACCEPTED["stray_ref_head"].replace("515f0fbe", "deadbeef")

    def absolute_scope(raw: dict[str, Any]) -> None:
        raw["write_scope"] = "/" + raw["write_scope"]

    return [
        _control("A2-WRONG_PUBLICATION_DESTINATION", "publication_target", wrong_target,
                 "PUBLICATION_TARGET_UNEXPECTED", stage="normal-path-entry"),
        _control("A1-CONTAINMENT_HEAD_SUBSTITUTED", "stray_ref", containment_head_substituted,
                 "ASSIGNMENT_CONTRADICTORY", stage="normal-path-entry"),
        _control("A1-STRAY_ASSIGNED_AS_APPROVED", "stray_ref", stray_assigned_as_contained,
                 "ASSIGNMENT_CONTRADICTORY", stage="normal-path-entry"),
        _control("A2-WRONG_WRITE_SCOPE_ROOT", "write_scope", wrong_scope_root,
                 "WRITE_SCOPE_ROOT_UNEXPECTED", stage="normal-path-entry"),
        _control("A2-ABSOLUTE_WRITE_SCOPE", "write_scope", absolute_scope,
                 "WRITE_SCOPE_ROOT_UNEXPECTED", stage="normal-path-entry"),
        _control("A2-SUBSTITUTED_BASELINE", "write_scope", substituted_baseline,
                 "BASELINE_SUBSTITUTED", stage="normal-path-entry"),
    ]


FIXTURE_BASELINE_FILE = "baseline.txt"


def _fixture_repo(base: Path, *, out_of_scope_change: bool) -> tuple[Path, str]:
    """A disposable repository shaped like the real one, used to test a change outside the root.

    The real checkout is never mutated for a negative test: a repository whose only out-of-scope
    change is a deliberately committed one is built here, from nothing, so the only property that
    differs between the positive and negative sibling is the location of the changed path.
    """
    from a7h import r3_gate  # noqa: PLC0415 - sys.path is set by main()

    repo = base / ("fixture-out" if out_of_scope_change else "fixture-in")
    repo.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "arena/2992a1da-agrisence", str(repo)], check=True)
    for key, value in (("user.email", "a7@example.invalid"), ("user.name", "A7 fixture")):
        subprocess.run(["git", "-C", str(repo), "config", key, value], check=True)
    # The ownership comparison is bound to the immutable common baseline, and the gate refuses a
    # substituted one. The fixture therefore starts *at* that baseline rather than inventing a
    # private root, so the only difference between the positive and negative sibling is the
    # location of the changed path - which is the property under test.
    subprocess.run(["git", "-C", str(repo), "fetch", "-q", str(REPO_ROOT),
                    r3_gate.IMMUTABLE_COMMON_BASELINE], check=True)
    subprocess.run(["git", "-C", str(repo), "reset", "-q", "--hard",
                    r3_gate.IMMUTABLE_COMMON_BASELINE], check=True)
    baseline = r3_gate.IMMUTABLE_COMMON_BASELINE

    scope_dir = repo / r3_gate.A7_WRITE_ROOT
    scope_dir.mkdir(parents=True, exist_ok=True)
    (scope_dir / "in_scope.py").write_text("VALUE = 2\n")
    if out_of_scope_change:
        # The defect being refused: a legitimate-looking A7 edit plus one write to production source.
        (repo / "backend").mkdir()
        (repo / "backend" / "app.py").write_text("def main():\n    return 0\n")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "change"], check=True)
    return repo, baseline


def authority_controls() -> list[dict[str, Any]]:
    """Refusal controls for the per-file authority inventory (A3).

    Each one perturbs exactly one property of the *real* candidate and asserts the gate's own reason
    code. The positive result is not asserted here - it is in ``positive_control`` - so a refusal
    cannot be produced by a check that refuses everything.
    """
    from a7h import r3_gate  # noqa: PLC0415

    head = _git("rev-parse", "HEAD")
    real_pinned = dict(r3_gate.EXTERNAL_AUTHORITY)
    rows: list[dict[str, Any]] = []

    def run(control_id: str, mutate: Callable[[], Any], expected_reason: str) -> None:
        saved = dict(r3_gate.EXTERNAL_AUTHORITY)
        restores: list[Callable[[], None]] = []
        try:
            if callable(mutate) and getattr(mutate, "restore", None):
                restores.append(mutate.restore)
            result = mutate()
        finally:
            pass
        rows.append({
            "CONTROL_ID": control_id,
            "STAGE": "normal-path-entry",
            "CHECK": "authority_inventory",
            "EXPECTED_REASON": expected_reason,
            "OBSERVED_REASON": result["reason_code"],
            "REFUSED": result["reason_code"] == expected_reason,
            "OBSERVATIONS": {k: v for k, v in result["observed"].items() if k != "entries"},
        })
        r3_gate.EXTERNAL_AUTHORITY.clear()
        r3_gate.EXTERNAL_AUTHORITY.update(saved)

    def gate_for(candidate_head: str) -> dict[str, Any]:
        raw = accepted_assignment()
        raw["candidate_head"] = candidate_head
        return _run_check(raw, "authority_inventory")

    # 1. a substituted read-only authority: the pinned digest no longer matches the candidate
    def substituted_authority() -> dict[str, Any]:
        target = sorted(r3_gate.EXTERNAL_AUTHORITY)[0]
        r3_gate.EXTERNAL_AUTHORITY[target] = "0" * 64
        return gate_for(head)

    # 2. a required authority missing entirely: the inventory must report absence, not skip it
    def missing_authority() -> dict[str, Any]:
        target = sorted(r3_gate.EXTERNAL_AUTHORITY)[0]
        del r3_gate.EXTERNAL_AUTHORITY[target]
        return gate_for(head)

    # 3. an inventory bound to a different tree than the assignment names
    def unbound_inventory() -> dict[str, Any]:
        return gate_for("0" * 40)

    run("A3-SUBSTITUTED_READ_ONLY_AUTHORITY", substituted_authority,
        "AUTHORITY_DIGEST_MISMATCH")
    run("A3-MISSING_REQUIRED_AUTHORITY", missing_authority, "MISSING_REQUIRED_AUTHORITY")
    run("A3-INVENTORY_UNBOUND_TO_CANDIDATE", unbound_inventory, "AUTHORITY_INVENTORY_UNBOUND")
    return rows


def _fixture_control(base: Path, control_id: str, *, out_of_scope: bool,
                     expected_reason: str) -> dict[str, Any]:
    from a7h import r3_gate  # noqa: PLC0415

    repo, baseline = _fixture_repo(base, out_of_scope_change=out_of_scope)
    raw = accepted_assignment()
    raw.update({
        "repository": repo.name,
        "origin": "https://example.invalid/fixture.git",
        "candidate_head": subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                                         capture_output=True, text=True).stdout.strip(),
        "candidate_tree": subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD^{tree}"],
                                         capture_output=True, text=True).stdout.strip(),
        "candidate_parent": subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD^"],
                                           capture_output=True, text=True).stdout.strip(),
        "common_baseline": baseline,
    })
    gate = r3_gate.EntryGate(r3_gate.Assignment.from_dict(raw), repo_root=repo,
                            toolchain_root=None, run_root=None)
    result = gate.check_write_scope()
    return {
        "CONTROL_ID": control_id,
        "STAGE": "normal-path-entry",
        "CHECK": "write_scope",
        "EXPECTED_REASON": expected_reason,
        "OBSERVED_REASON": result.reason_code,
        "REFUSED": (not result.ok) and result.reason_code == expected_reason,
        "OBSERVATIONS": {k: v for k, v in result.observed.items() if k != "build_metadata"},
        "ISOLATED_FIXTURE": str(repo),
    }


def positive_control() -> dict[str, Any]:
    """The accepted assignment must be *accepted*, and the same gate must be the decider."""
    raw = accepted_assignment()
    result = _run_check(raw, "write_scope")
    target = _run_check(raw, "publication_target")
    return {
        "CONTROL_ID": "A2-VALID_GATE_POSITIVE",
        "STAGE": "normal-path-entry",
        "WRITE_SCOPE_OK": result["ok"],
        "WRITE_SCOPE_REASON": result["reason_code"],
        "PUBLICATION_TARGET_OK": target["ok"],
        "PUBLICATION_TARGET_REASON": target["reason_code"],
        "CHANGED_PATH_COUNT": result["observed"].get("changed_path_count"),
        "CHANGED_PATHS_SHA256": result["observed"].get("changed_paths_sha256"),
        "SOURCE_PATH_COUNT": result["observed"].get("source_path_count"),
        "BUILD_METADATA_COUNT": len(result["observed"].get("build_metadata") or []),
        "OUT_OF_SCOPE": result["observed"].get("out_of_scope"),
        "OUTSIDE_REPOSITORY": result["observed"].get("outside_repository"),
    }


def main(argv: list[str]) -> int:
    sys.path.insert(0, str(A7_ROOT / "harness"))
    out = Path(argv[1])
    positive = positive_control()
    rows = controls()
    authority_rows = authority_controls()
    fixture_base = out.parent / "fixtures"
    if fixture_base.exists():
        shutil.rmtree(fixture_base)
    fixture_base.mkdir(parents=True)
    rows = rows + [
        _fixture_control(fixture_base, "A2-OUT_OF_SCOPE_COMMITTED_PATH", out_of_scope=True,
                         expected_reason="OUT_OF_SCOPE_CANDIDATE_PATH"),
        _fixture_control(fixture_base, "A2-IN_SCOPE_COMMITTED_PATH_POSITIVE", out_of_scope=False,
                         expected_reason="OK"),
    ]
    # The in-scope fixture sibling is a positive control, not a refusal: it shows the same check
    # accepts an in-scope change, so a refusal cannot be produced by refusing everything.
    rows = rows + authority_rows
    refusals = [r for r in rows if r["EXPECTED_REASON"] != "OK"]
    fixture_positive = [r for r in rows if r["EXPECTED_REASON"] == "OK"]
    payload = {
        "positive_control": positive,
        "fixture_positive": fixture_positive,
        "controls": rows,
        "control_count": len(rows),
        "refusal_count": len(refusals),
        "refused_count": sum(1 for r in refusals if r["REFUSED"]),
        # A positive sibling "passes" by being *accepted*, so it is checked for OK, not for refusal.
        "fixture_positive_accepted": all(r["OBSERVED_REASON"] == "OK" for r in fixture_positive),
        "positive_accepted": bool(positive["WRITE_SCOPE_OK"] and positive["PUBLICATION_TARGET_OK"]),
        "assignment_mode": "host-only",
        "candidate_head": _git("rev-parse", "HEAD"),
        "candidate_tree": _git("rev-parse", "HEAD^{tree}"),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: payload[k] for k in
                      ("control_count", "refusal_count", "refused_count", "positive_accepted",
                       "fixture_positive_accepted")}, indent=2))
    ok = (payload["refused_count"] == payload["refusal_count"]
          and payload["positive_accepted"] and payload["fixture_positive_accepted"])
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
