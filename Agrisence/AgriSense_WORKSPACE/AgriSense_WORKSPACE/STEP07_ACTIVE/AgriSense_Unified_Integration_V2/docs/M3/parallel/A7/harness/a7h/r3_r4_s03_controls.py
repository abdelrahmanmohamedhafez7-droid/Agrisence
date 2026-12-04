"""A7-CP01-R3-R4 S03 controls: one coherent connected Phase A/B sequence.

Three connected defects were named:

  1. ``_phase_a_stage()`` supplied a three-key stub to ``write_phase_a``, so the record could never
     carry the mandatory stage outcomes it was supposed to bind.
  2. A second, contradictory Phase A construction existed after ``runner.run(stages)``: it rebuilt
     the record from a different summary, overwrote the one the package had already captured, and
     was invisible to the copy stage that ran before it.
  3. The Phase A builder set ``phase_b_authorized=True`` unconditionally, so a run whose mandatory
     stage had failed still produced a record Phase B read as permission.

These controls drive the real ``_phase_a_stage`` through the real ``r3_runner.Runner`` and the real
``r3_finalize.finalize``. Phase B's git and publication checks are satisfied by a disposable
repository prepared for it; the controls that matter here are identity, eligibility and summary
integrity, and those are all reached before publication is consulted.

Run:  python3 -m a7h.r3_r4_s03_controls <output.json>
Exit: 0 only when every control records OK.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
if str(HERE.parent) not in sys.path:
    sys.path.insert(0, str(HERE.parent))

CANDIDATE_HEAD = "37cdf1f36078445e413ce0e4f85083f4f00fb9ad"
CANDIDATE_TREE = "d283f5f9381b62924ad5ef4d3e6aee437d66a58e"
CANDIDATE_PARENT = "d2177da0b2cceceb37955cce70084fee246dc939"
RUN_ID = "a7cp01-run.S03CONTROL"
INVOCATION_ID = f"{RUN_ID}-producer-0"
PROTECTED = {"arena/test-a": "a" * 40, "arena/test-b": "b" * 40}
STRAY = "515f0fbefed8ac73712fab764aeb4423a0e54f83"


class Controls:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def run(self, name: str, fn: Callable[[], Any], *, classification: str) -> None:
        try:
            self.rows.append({"control": name, "ok": True, "observed": fn(),
                              "classification": classification})
        except AssertionError as exc:
            self.rows.append({"control": name, "ok": False, "observed": {"assertion": str(exc)},
                              "classification": classification})
        except Exception as exc:  # recorded, never hidden
            self.rows.append({"control": name, "ok": False,
                              "observed": {"error": f"{type(exc).__name__}: {exc}"},
                              "classification": classification})

    def summary(self) -> dict[str, Any]:
        failed = [r["control"] for r in self.rows if not r["ok"]]
        return {"schema": "a7-r3-r4-s03-controls/1",
                "executed_candidate": {"head": CANDIDATE_HEAD, "tree": CANDIDATE_TREE,
                                       "parent": CANDIDATE_PARENT},
                "controls": self.rows, "total": len(self.rows),
                "passed": len(self.rows) - len(failed), "failed": failed, "ok": not failed}


def _summary(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "mode": "host-only", "run_id": RUN_ID, "invocation_id": INVOCATION_ID,
        "candidate": CANDIDATE_HEAD, "candidate_tree": CANDIDATE_TREE,
        "candidate_parent": CANDIDATE_PARENT, "fault": "NONE",
        "certified": False, "authoritative": False,
        "population": ["tests/test_s03_fixture.py"], "executed_controls": ["A7-N91"],
        "mandatory_stage_outcomes": {
            "ENTRY_GATE": {"attempted": True, "ok": True, "reason": "OK", "exit_code": 0},
            "PRODUCER_EXECUTION": {"attempted": True, "ok": True, "reason": "OK", "exit_code": 0},
            "SEMANTIC_VERIFIER": {"attempted": True, "ok": True, "reason": "OK", "exit_code": 0},
        },
        "protected_reference_disposition": {"checked": len(PROTECTED), "all_verified": True},
        "stray_containment_disposition": {"expected": STRAY, "verified": True},
    }
    base.update(over)
    return base


def _git(repo: Path, *args: str) -> tuple[int, str]:
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          timeout=180)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def _finalizer_repo(tmp: Path) -> Path:
    """A disposable repository, clean and at a commit, for Phase B's git predicates.

    The run directory lives *outside* it, so the fixtures' own artifacts do not appear as a dirty
    worktree. Phase B is not being tested on its git predicates here; it is being tested on identity,
    eligibility and summary integrity, all of which it reaches before publication.
    """
    repo = tmp / "repo"
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q", ".")
    _git(repo, "config", "user.name", "A7 Control")
    _git(repo, "config", "user.email", "a7-control@example.invalid")
    (repo / "file.txt").write_text("fixture\n", encoding="utf-8")
    _git(repo, "add", "file.txt")
    _git(repo, "commit", "-q", "-m", "fixture")
    return repo


def main() -> int:
    from a7h import r3_cli, r3_finalize, r3_runner  # noqa: PLC0415

    c = Controls()

    # ------------------------------------------------------------- 1. single construction, valid
    def c1_valid_phase_a_then_finalization() -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="a7-s03-valid-") as name:
            run_dir = Path(name)
            summary = _summary()
            runner = r3_runner.Runner(mode="host-only", run_id=RUN_ID,
                                      candidate=CANDIDATE_HEAD, run_dir=run_dir)
            runner.context["summary"] = summary
            runner.context["verifier"] = {"final": {"ok": True, "reason": "OK"}}
            runner.context["gate"] = {"protected_refs": {"checked": len(PROTECTED)},
                                      "stray_ref": {"expected": STRAY, "verified": True}}
            # The real mandatory stages must actually be in the ledger: the stage records what ran,
            # and the fixture must not hand it a summary claiming more than the ledger shows.
            def _ok(stage: str):
                return lambda r: r3_runner.StageOutcome(
                    stage=stage, attempted=True, exit_code=0, ok=True, reason="OK")
            for stage_name in ("ENTRY_GATE", "PRODUCER_EXECUTION", "SEMANTIC_VERIFIER"):
                runner.run_stage(r3_runner.Stage(stage_name, _ok(stage_name)))
            runner.run_stage(r3_cli._phase_a_stage(run_dir))
            record = json.loads((run_dir / r3_finalize.PHASE_A_NAME).read_text(encoding="utf-8"))
            # Exactly one Phase A file, written once, with nothing contradicting it.
            files = sorted(p.name for p in run_dir.iterdir() if p.is_file())
            assert files.count(r3_finalize.PHASE_A_NAME) == 1, files
            assert record["phase_b_authorized"] is True, record["phase_b_eligibility"]
            assert record["run_id"] == RUN_ID, record
            assert record["invocation_id"] == summary.get("invocation_id"), record.get("invocation_id")
            assert record["candidate_tree"] == CANDIDATE_TREE, record
            assert record["mandatory_stage_outcomes"], record
            assert record["phase_a_disposition"] == "EXECUTED_NOT_CERTIFIED", record
            # The summary on disk is the one the record digested.
            recomputed = hashlib.sha256((run_dir / r3_finalize.RUN_SUMMARY_NAME).read_bytes()).hexdigest()
            assert recomputed == record["run_summary_digest"], (recomputed, record["run_summary_digest"])
            return {"phase_a_files": 1, "eligibility": record["phase_b_eligibility"]["eligible"],
                    "stages_bound": sorted(record["mandatory_stage_outcomes"]),
                    "summary_bytes_match_digest": True,
                    "disposition": record["phase_a_disposition"]}

    c.run("S03-1-VALID_PHASE_A", c1_valid_phase_a_then_finalization,
          classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

    # ------------------------------------------------------------- 2. one construction site
    def c2_exactly_one_construction() -> dict[str, Any]:
        src = (HERE / "r3_cli.py").read_text(encoding="utf-8")
        calls = src.count("r3_finalize.write_phase_a(")
        assert calls == 2, f"expected two call sites (stage + final refresh), found {calls}"
        # The removed duplicate: a summary literal rebuilt after runner.run(stages).
        assert "certified_by_producer = certified" not in src, \
            "the post-run duplicate Phase A construction is still present"
        assert src.count("phase_a = r3_finalize.write_phase_a(") == 1, \
            "there is not exactly one refresh site"
        return {"write_phase_a_call_sites": calls,
                "post_run_duplicate_removed": True,
                "stage_site": 1, "refresh_site": 1}

    c.run("S03-2-EXACTLY_ONE_CONSTRUCTION", c2_exactly_one_construction,
          classification="STATIC_SOURCE_INSPECTION")

    # ------------------------------------------------------------- 3. failed stage blocks eligibility
    def c3_failed_stage_prevents_eligibility() -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="a7-s03-failed-") as name:
            repo = _finalizer_repo(Path(name))
            run_dir = Path(name) / "run"
            run_dir.mkdir()
            summary = _summary(mandatory_stage_outcomes={
                "ENTRY_GATE": {"attempted": True, "ok": True, "reason": "OK", "exit_code": 0},
                "PRODUCER_EXECUTION": {"attempted": True, "ok": True, "reason": "OK",
                                       "exit_code": 0},
                "SEMANTIC_VERIFIER": {"attempted": True, "ok": False,
                                      "reason": "WRONG_EXECUTION_IDENTITY", "exit_code": 1},
            })
            runner = r3_runner.Runner(mode="host-only", run_id=RUN_ID,
                                      candidate=CANDIDATE_HEAD, run_dir=run_dir)
            runner.context["summary"] = summary
            # Phase A is written even when a stage failed: the record is the evidence that it failed.
            record = r3_finalize.write_phase_a(
                run_dir, summary=summary,
                verification={"final": {"ok": False, "reason": "WRONG_EXECUTION_IDENTITY"}},
                why="mandatory stage failed: SEMANTIC_VERIFIER")
            (run_dir / r3_finalize.RUN_SUMMARY_NAME).write_text(
                r3_finalize.summary_preimage(summary)["text"], encoding="utf-8")
            # Phase B must refuse the resulting record rather than treating it as permission.
            result = r3_finalize.finalize(
                run_dir=run_dir, evidence_dir=run_dir, repo=repo, origin="x",
                publication_target="refs/heads/test", expected_candidate=CANDIDATE_HEAD,
                expected_tree=CANDIDATE_TREE, expected_run_id=RUN_ID,
                expected_invocation_id=summary.get("invocation_id") or INVOCATION_ID,
                protected_refs=PROTECTED, stray_containment_head=STRAY,
                observed_protected_refs=dict(PROTECTED), observed_stray_head=STRAY)
        assert record["phase_b_authorized"] is False, record["phase_b_eligibility"]
        assert record["phase_b_eligibility"]["unsuccessful_stages"] == ["SEMANTIC_VERIFIER"], record
        assert record["phase_a_disposition"] == "EXECUTED_MANDATORY_STAGE_FAILED", record
        assert r3_finalize.R_PHASE_B_NOT_ELIGIBLE in result["reason_codes"], result["reason_codes"]
        assert result["finalized"] is False, result
        return {"phase_b_authorized": False,
                "unsuccessful_stages": record["phase_b_eligibility"]["unsuccessful_stages"],
                "finalizer_reason": result["reason_codes"],
                "eligibility_recomputed": result.get("eligibility_recomputed", {}).get("eligible")}

    c.run("S03-3-FAILED_STAGE_PREVENTS_ELIGIBILITY", c3_failed_stage_prevents_eligibility,
          classification="BOUNDED_SYNTHETIC_FINALIZATION")

    # ------------------------------------------------------------- 4. missing expected identities
    def c4_missing_expected_identity() -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="a7-s03-missing-") as name:
            repo = _finalizer_repo(Path(name))
            run_dir = Path(name) / "run"
            run_dir.mkdir()
            summary = _summary()
            record = r3_finalize.write_phase_a(
                run_dir, summary=summary,
                verification={"final": {"ok": True, "reason": "OK"}}, why="control")
            (run_dir / r3_finalize.RUN_SUMMARY_NAME).write_text(
                r3_finalize.summary_preimage(summary)["text"], encoding="utf-8")
            cases: dict[str, Any] = {}
            for drop in ("expected_tree", "expected_run_id", "expected_invocation_id"):
                kwargs = {"expected_tree": CANDIDATE_TREE, "expected_run_id": RUN_ID,
                          "expected_invocation_id": record["invocation_id"]}
                kwargs[drop] = None
                res = r3_finalize.finalize(
                    run_dir=run_dir, evidence_dir=run_dir, repo=repo, origin="x",
                    publication_target="refs/heads/test", expected_candidate=CANDIDATE_HEAD,
                    protected_refs=PROTECTED, stray_containment_head=STRAY,
                    observed_protected_refs=dict(PROTECTED), observed_stray_head=STRAY, **kwargs)
                assert r3_finalize.R_EXPECTED_IDENTITY_MISSING in res["reason_codes"], (drop, res)
                assert res["finalized"] is False, (drop, res)
                cases[drop] = res["missing_expected_identities"]
        return {"refused_fields": sorted(cases),
                "reason": r3_finalize.R_EXPECTED_IDENTITY_MISSING,
                "candidate_head_checked_separately": True}

    c.run("S03-4-MISSING_EXPECTED_IDENTITY", c4_missing_expected_identity,
          classification="BOUNDED_SYNTHETIC_FINALIZATION")

    # ------------------------------------------------------------- 5. contradictory expected identity
    def c5_contradictory_expected_identity() -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="a7-s03-contra-") as name:
            repo = _finalizer_repo(Path(name))
            run_dir = Path(name) / "run"
            run_dir.mkdir()
            summary = _summary()
            record = r3_finalize.write_phase_a(
                run_dir, summary=summary,
                verification={"final": {"ok": True, "reason": "OK"}}, why="control")
            (run_dir / r3_finalize.RUN_SUMMARY_NAME).write_text(
                r3_finalize.summary_preimage(summary)["text"], encoding="utf-8")
            # Every expectation present, one of them wrong.
            res = r3_finalize.finalize(
                run_dir=run_dir, evidence_dir=run_dir, repo=repo, origin="x",
                publication_target="refs/heads/test", expected_candidate=CANDIDATE_HEAD,
                expected_tree=CANDIDATE_TREE, expected_run_id=RUN_ID,
                expected_invocation_id=f"{RUN_ID}-producer-9",
                protected_refs=PROTECTED, stray_containment_head=STRAY,
                observed_protected_refs=dict(PROTECTED), observed_stray_head=STRAY)
        assert r3_finalize.R_EXPECTED_IDENTITY_MISMATCH in res["reason_codes"], res["reason_codes"]
        assert res["finalized"] is False, res
        problems = res["identity_problems"]
        assert problems == [{"field": "invocation_id",
                             "expected": f"{RUN_ID}-producer-9",
                             "actual": record["invocation_id"]}], problems
        return {"reason": r3_finalize.R_EXPECTED_IDENTITY_MISMATCH,
                "problems": problems, "refused": True}

    c.run("S03-5-CONTRADICTORY_EXPECTED_IDENTITY", c5_contradictory_expected_identity,
          classification="BOUNDED_SYNTHETIC_FINALIZATION")

    # ------------------------------------------------------------- 6. altered summary bytes
    def c6_altered_summary_after_hashing() -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="a7-s03-alter-") as name:
            repo = _finalizer_repo(Path(name))
            run_dir = Path(name) / "run"
            run_dir.mkdir()
            summary = _summary()
            record = r3_finalize.write_phase_a(
                run_dir, summary=summary,
                verification={"final": {"ok": True, "reason": "OK"}}, why="control")
            path = run_dir / r3_finalize.RUN_SUMMARY_NAME
            text = r3_finalize.summary_preimage(summary)["text"]
            path.write_text(text, encoding="utf-8")
            assert hashlib.sha256(path.read_bytes()).hexdigest() == record["run_summary_digest"]
            # One extra field, written after the digest was taken.
            tampered = json.loads(text)
            tampered["certified"] = True
            path.write_text(json.dumps(tampered, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            res = r3_finalize.finalize(
                run_dir=run_dir, evidence_dir=run_dir, repo=repo, origin="x",
                publication_target="refs/heads/test", expected_candidate=CANDIDATE_HEAD,
                expected_tree=CANDIDATE_TREE, expected_run_id=RUN_ID,
                expected_invocation_id=record["invocation_id"],
                protected_refs=PROTECTED, stray_containment_head=STRAY,
                observed_protected_refs=dict(PROTECTED), observed_stray_head=STRAY)
        assert res["finalized"] is False, res
        # The digest check inside the completeness rule catches it first, which is the correct
        # order: the record is refused as incomplete *because* its digest does not describe the
        # summary bytes. The dedicated 2c comparison is the second, independent line of defence.
        assert "PHASE_A_RECORD_INCOMPLETE" in res["reason_codes"], res["reason_codes"]
        assert "PHASE_A_SUMMARY_DIGEST_NOT_THE_SUMMARY_BYTES" in res["phase_a_problems"], res
        stated = res["phase_a_observations"]["stated_digest"]
        recomputed = res["phase_a_observations"]["recomputed"]
        assert stated != recomputed, (stated, recomputed)
        return {"reason": res["reason_codes"],
                "problem": res["phase_a_problems"],
                "stated": stated[:16], "recomputed": recomputed[:16],
                "refused": True}

    c.run("S03-6-ALTERED_SUMMARY_BYTES", c6_altered_summary_after_hashing,
          classification="BOUNDED_SYNTHETIC_FINALIZATION")

    # ------------------------------------------------------------- 7. wrong protected reference
    def c7_wrong_protected_reference() -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="a7-s03-pref-") as name:
            repo = _finalizer_repo(Path(name))
            run_dir = Path(name) / "run"
            run_dir.mkdir()
            summary = _summary()
            record = r3_finalize.write_phase_a(
                run_dir, summary=summary,
                verification={"final": {"ok": True, "reason": "OK"}}, why="control")
            (run_dir / r3_finalize.RUN_SUMMARY_NAME).write_text(
                r3_finalize.summary_preimage(summary)["text"], encoding="utf-8")
            observed = dict(PROTECTED)
            observed["arena/test-a"] = "c" * 40
            res = r3_finalize.finalize(
                run_dir=run_dir, evidence_dir=run_dir, repo=repo, origin="x",
                publication_target="refs/heads/test", expected_candidate=CANDIDATE_HEAD,
                expected_tree=CANDIDATE_TREE, expected_run_id=RUN_ID,
                expected_invocation_id=record["invocation_id"],
                protected_refs=PROTECTED, stray_containment_head=STRAY,
                observed_protected_refs=observed, observed_stray_head=STRAY)
        assert r3_finalize.R_PROTECTED_REFERENCE_UNVERIFIED in res["reason_codes"], res
        assert res["finalized"] is False, res
        mismatched = res["protected_reference_disposition"]["mismatched"]
        assert list(mismatched) == ["arena/test-a"], mismatched
        return {"reason": r3_finalize.R_PROTECTED_REFERENCE_UNVERIFIED,
                "mismatched": list(mismatched), "refused": True}

    c.run("S03-7-WRONG_PROTECTED_REFERENCE", c7_wrong_protected_reference,
          classification="BOUNDED_SYNTHETIC_FINALIZATION")

    # ------------------------------------------------------------- 8. wrong stray containment
    def c8_wrong_stray_containment() -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="a7-s03-stray-") as name:
            repo = _finalizer_repo(Path(name))
            run_dir = Path(name) / "run"
            run_dir.mkdir()
            summary = _summary()
            record = r3_finalize.write_phase_a(
                run_dir, summary=summary,
                verification={"final": {"ok": True, "reason": "OK"}}, why="control")
            (run_dir / r3_finalize.RUN_SUMMARY_NAME).write_text(
                r3_finalize.summary_preimage(summary)["text"], encoding="utf-8")
            res = r3_finalize.finalize(
                run_dir=run_dir, evidence_dir=run_dir, repo=repo, origin="x",
                publication_target="refs/heads/test", expected_candidate=CANDIDATE_HEAD,
                expected_tree=CANDIDATE_TREE, expected_run_id=RUN_ID,
                expected_invocation_id=record["invocation_id"],
                protected_refs=PROTECTED, stray_containment_head=STRAY,
                observed_protected_refs=dict(PROTECTED),
                observed_stray_head="0" * 40)
        assert r3_finalize.R_STRAY_CONTAINMENT_UNVERIFIED in res["reason_codes"], res
        assert res["finalized"] is False, res
        return {"reason": r3_finalize.R_STRAY_CONTAINMENT_UNVERIFIED,
                "verified": res["stray_containment_disposition"]["verified"], "refused": True}

    c.run("S03-8-WRONG_STRAY_CONTAINMENT", c8_wrong_stray_containment,
          classification="BOUNDED_SYNTHETIC_FINALIZATION")

    # ------------------------------------------------------------- 9. preimage is one definition
    def c9_single_preimage_definition() -> dict[str, Any]:
        """The writer and the digest use one serializer, so the digest describes real bytes."""
        summary = _summary()
        pre = r3_finalize.summary_preimage(summary)
        again = r3_finalize.summary_preimage(summary)
        assert pre["text"] == again["text"], "the preimage is not deterministic"
        assert hashlib.sha256(pre["text"].encode()).hexdigest() == pre["sha256"], pre
        assert pre["algorithm"] == r3_finalize.RUN_SUMMARY_PREIMAGE_ALGORITHM, pre["algorithm"]
        src = (HERE / "r3_cli.py").read_text(encoding="utf-8")
        # The run publishes exactly what was digested, not an independent json.dumps.
        assert 'r3_finalize.summary_preimage(summary)["text"]' in src, \
            "the run writes a summary that is not the preimage it digested"
        return {"deterministic": True, "algorithm": pre["algorithm"],
                "bytes": pre["bytes"], "writer_uses_preimage": True}

    c.run("S03-9-SINGLE_PREIMAGE_DEFINITION", c9_single_preimage_definition,
          classification="STATIC_SOURCE_INSPECTION")

    summary = c.summary()
    text = json.dumps(summary, indent=2) + "\n"
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
