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
import os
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
#: The protected-reference expectation is the frozen literal and nothing else: Phase B compares the
#: supplied map against ``r3_gate.FROZEN_PROTECTED_REFS`` by name and value and refuses any other
#: set, so an invented pair here would be refused for being invented rather than for being wrong.
#: The fixture origin is *seeded* with these heads; a control that wants a wrong reference moves it
#: in the fixture origin, which is the only place a fresh observation reads.
from a7h import r3_gate as _gate  # noqa: E402 - the frozen literal lives with the gate

REPO_ROOT = Path(subprocess.run(["git", "-C", str(HERE), "rev-parse", "--show-toplevel"],
                                capture_output=True, text=True, timeout=60).stdout.strip() or HERE)
PROTECTED: dict[str, str] = dict(_gate.FROZEN_PROTECTED_REFS)
STRAY = _gate.STRAY_CONTAINMENT_HEAD
STRAY_REF = "refs/heads/arena/2992a1da-agrisense"
#: The frozen commit and tree the artifacts are read at. Phase B refuses without it: a verification
#: that reads whatever the publication head happens to be verifies a moving subject.
BOUNDARY = (CANDIDATE_HEAD, CANDIDATE_TREE)
#: The fixture publication authority is a *local, disposable* repository. The isolation check
#: refuses any non-local transport and any path outside the assigned fixture root, so the literal is
#: resolved per control into the same temporary tree that holds the run.
FIXTURE_TARGET = "refs/heads/a7-s03-fixture"


def _fixture_authority(tmp: Path, *, moved: dict[str, str] | None = None) -> str:
    """Create the disposable origin this control's temporary tree declares, and grant it.

    The grant names exactly the repository just created; the real origin is never named, so the
    fixture mode cannot reach real publication or authoritative execution.
    """
    from a7h import r3_finalize  # noqa: PLC0415 - imported with the harness, as the controls do
    moved = dict(moved or {})
    root = tmp / "fixture-root"
    root.mkdir(parents=True, exist_ok=True)
    origin = root / "origin.git"
    origin.mkdir(parents=True, exist_ok=True)
    _git(origin, "init", "-q", "--bare")
    # The frozen references and the contained stray head, pushed from the local object store into
    # the disposable origin. Every push is verified to land: a seed that silently failed would make
    # the control's refusal a fixture defect wearing a reason code.
    for ref_name, sha in {**PROTECTED, STRAY_REF.removeprefix("refs/heads/"): STRAY}.items():
        if ref_name in moved:
            sha = moved[ref_name]
        rc, out = _git(REPO_ROOT, "push", "-q", str(origin), f"{sha}:refs/heads/{ref_name}")
        if rc != 0:
            raise RuntimeError(f"fixture seed failed for {ref_name}: {out.strip()}")
        rc, landed = _git(origin, "rev-parse", "--verify", f"refs/heads/{ref_name}")
        if rc != 0 or landed.strip() != sha:
            raise RuntimeError(f"fixture seed did not land for {ref_name}: {landed.strip()}")
    os.environ[r3_finalize.FIXTURE_AUTHORITY_ENV] = str(origin)
    os.environ[r3_finalize.FIXTURE_ROOT_ENV] = str(root)
    return str(origin)


def _phase_b_records(run_dir: Path, summary: dict[str, Any], record: dict[str, Any], *,
                     assigned_invocation: str | None = None) -> dict[str, Any]:
    """The three records Phase B demands of every package, written for a bounded fixture.

    Phase B refuses unconditionally without a pre-execution assignment, its independently pinned
    digest, an external termination observation attesting that digest, and the digest-bound
    terminal records. These controls are about the predicates *behind* those gates, so the fixture
    supplies honest, self-consistent records: the assignment names the fixture identities, the
    observation echoes the assignment and attests the bytes actually written, and the terminal
    records bind to the Phase A record and the summary bytes beside it. Nothing is published and
    nothing certifies; the one synthetic row is labelled as such where it is written.
    Returns the keyword arguments the finalizer needs to consume them.
    """
    from a7h import g02_supervisor, r3_finalize  # noqa: PLC0415
    invocation = assigned_invocation or str(summary.get("invocation_id") or INVOCATION_ID)
    command = [sys.executable, "-m", "a7h.r3_cli", "--mode", str(summary["mode"])]
    boundary = {"cwd": str(HERE), "run_root": str(run_dir)}
    assignment = {
        "schema": g02_supervisor.ASSIGNMENT_SCHEMA,
        "assignment_class": "INDEPENDENT_PREEXECUTION",
        "assigned_by": "a7h.r3_r4_s03_controls (bounded fixture, before the record was judged)",
        "derived_from_observation": False, "derived_from_phase_a": False,
        "candidate_head": CANDIDATE_HEAD, "candidate_tree": CANDIDATE_TREE,
        "candidate_parent": CANDIDATE_PARENT, "run_id": RUN_ID,
        "invocation_id": invocation, "producer_invocation_id": invocation,
        "supervisor_invocation_id": f"{RUN_ID}-supervisor-0",
        "mode": str(summary["mode"]), "command": command, "execution_boundary": boundary,
        "assigned_population": {
            "control_ids": list(summary.get("executed_controls") or ["A7-N91"]),
            "consumed_manifest_sha256": hashlib.sha256(b"fixture-manifest").hexdigest(),
            "source": "bounded fixture population; never a certifying population"},
        "assignment_path": str(run_dir / "assignment.json"),
        "assigned_utc": g02_supervisor._utc(),
    }
    assignment_path = g02_supervisor.write_assignment(assignment, run_dir / "assignment.json")
    raw = assignment_path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    observation = {
        "schema": g02_supervisor.OBSERVATION_SCHEMA, "observation_class": "EXTERNAL",
        "observed_by": "a7h.r3_r4_s03_controls (bounded fixture parent)",
        "derived_from_producer_ledger": False, "derived_from_child_self_report": False,
        "actual_termination": {"returncode": int(summary.get("enclosing_exit", 0)),
                               "signalled": False, "signal": None,
                               "succeeded": int(summary.get("enclosing_exit", 0)) == 0,
                               "reaped": True},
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
    terminal_path.write_text(json.dumps(terminal, indent=2, sort_keys=True) + "\n",
                             encoding="utf-8")
    completion = {
        "MANIFEST_COMPLETENESS": dict(ok_row),
        # Recorded as a success *only* because the exit binding demands it: Phase B requires a
        # zero exit when Phase A's technical stages all succeeded, and a nonzero exit when any
        # recorded stage - this one included - failed. A fixture that honestly recorded "nothing
        # is committed" could satisfy neither, so the row is a labelled synthetic record and the
        # controls that consume it all refuse at a predicate reached before committed-artifact
        # verification is ever consulted.
        "COMMITTED_ARTIFACT_VERIFICATION": {
            "attempted": True, "ok": True, "reason": "OK", "exit_code": 0,
            "synthetic_fixture_record": True,
            "note": "bounded fixture; no object is committed and nothing here certifies"},
        "ENCLOSING_PROCESS": {**ok_row, "exit_code": int(summary.get("enclosing_exit", 0))},
        "terminal_record_sha256": hashlib.sha256(terminal_path.read_bytes()).hexdigest(),
        "binding": binding,
    }
    (run_dir / r3_finalize.TERMINAL_COMPLETION_NAME).write_text(
        json.dumps(completion, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"assignment": assignment, "assignment_raw_bytes": raw,
            "expected_assignment_sha256": digest, "external_observation": observation,
            "expected_parent": CANDIDATE_PARENT,
            "expected_supervisor_invocation": assignment["supervisor_invocation_id"]}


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
        # The runner's own exit is a mandatory Phase A field: a record that cannot state it is
        # refused as incomplete. A real summary always carries it, so the fixture must too.
        "enclosing_exit": 0,
        "certified": False, "authoritative": False,
        "population": ["tests/test_s03_fixture.py"], "executed_controls": ["A7-N91"],
        # Every stage Phase A had run when this record is written. A mandatory stage the record
        # omits is a stage Phase B cannot see, so the fixture carries the whole host-only sequence
        # the writer had already executed.
        "mandatory_stage_outcomes": {
            stage: {"attempted": True, "ok": True, "reason": "OK", "exit_code": 0}
            for stage in ("ENTRY_GATE", "TEST_COLLECTION", "TEST_PRODUCER",
                          "EVIDENCE_SCREENING", "EVIDENCE_COPY", "MANIFEST_COMPLETENESS",
                          "PRODUCER_EXECUTION", "SEMANTIC_VERIFIER")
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
            # The host-only sequence as the runner defines it, not a subset: Phase A's
            # ``mandatory_stage_outcomes`` is rebuilt from the ledger, so a stage the fixture does
            # not actually run is a stage the record cannot claim.
            for stage_name in ("ENTRY_GATE", "TEST_COLLECTION", "TEST_PRODUCER",
                               "SEMANTIC_VERIFIER", "EVIDENCE_SCREENING", "EVIDENCE_COPY",
                               "MANIFEST_COMPLETENESS"):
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
            origin = _fixture_authority(Path(name))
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
            # The boundary and the assignment authority are established *before* the run's own
            # records are judged, so a failure in the run is never mistaken for a fixture-setup
            # problem and the refusal the control asserts is the one that actually fired.
            pins = _phase_b_records(run_dir, summary, record)
            result = r3_finalize.finalize(
                run_dir=run_dir, evidence_dir=run_dir, repo=repo, origin=origin,
                publication_target=FIXTURE_TARGET, expected_candidate=CANDIDATE_HEAD,
                expected_tree=CANDIDATE_TREE, expected_run_id=RUN_ID,
                expected_invocation_id=summary.get("invocation_id") or INVOCATION_ID,
                expected_boundary=BOUNDARY,
                protected_refs=PROTECTED, stray_containment_head=STRAY, **pins)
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
            origin = _fixture_authority(Path(name))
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
                    run_dir=run_dir, evidence_dir=run_dir, repo=repo, origin=origin,
                    publication_target=FIXTURE_TARGET, expected_candidate=CANDIDATE_HEAD, expected_boundary=BOUNDARY,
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
            origin = _fixture_authority(Path(name))
            run_dir = Path(name) / "run"
            run_dir.mkdir()
            summary = _summary()
            record = r3_finalize.write_phase_a(
                run_dir, summary=summary,
                verification={"final": {"ok": True, "reason": "OK"}}, why="control")
            (run_dir / r3_finalize.RUN_SUMMARY_NAME).write_text(
                r3_finalize.summary_preimage(summary)["text"], encoding="utf-8")
            # Every expectation present, one of them wrong. The assignment is the independent
            # authority that fixed ``producer-9`` before the run; the record the run produced says
            # ``producer-0``. Phase B judges the assignment against the record *before* it compares
            # the caller's expectations field by field, so the contradiction is caught where the
            # three parties - assignment, observation, record - are first put side by side.
            contradictory = f"{RUN_ID}-producer-9"
            pins = _phase_b_records(run_dir, summary, record, assigned_invocation=contradictory)
            res = r3_finalize.finalize(
                run_dir=run_dir, evidence_dir=run_dir, repo=repo, origin=origin,
                publication_target=FIXTURE_TARGET, expected_candidate=CANDIDATE_HEAD,
                expected_tree=CANDIDATE_TREE, expected_run_id=RUN_ID,
                expected_invocation_id=contradictory, expected_boundary=BOUNDARY,
                protected_refs=PROTECTED, stray_containment_head=STRAY, **pins)
        assert r3_finalize.R_ASSIGNMENT_MISMATCH in res["reason_codes"], res["reason_codes"]
        assert res["finalized"] is False, res
        judgement = res["assignment_judgement"]
        # The caller's expectation and the assignment agree with each other; it is the *record*
        # that names a different invocation, and that is the only disagreement reported.
        assert judgement["identity_problems"] == {}, judgement["identity_problems"]
        assert judgement["observation_problems"] == {}, judgement["observation_problems"]
        assert judgement["phase_a_problems"] == {
            "invocation_id": {"assignment": contradictory,
                              "record": record["invocation_id"]}}, judgement["phase_a_problems"]
        return {"reason": r3_finalize.R_ASSIGNMENT_MISMATCH,
                "problems": judgement["phase_a_problems"], "refused": True,
                "judged_before_caller_expectations": True}

    c.run("S03-5-CONTRADICTORY_EXPECTED_IDENTITY", c5_contradictory_expected_identity,
          classification="BOUNDED_SYNTHETIC_FINALIZATION")

    # ------------------------------------------------------------- 6. altered summary bytes
    def c6_altered_summary_after_hashing() -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="a7-s03-alter-") as name:
            repo = _finalizer_repo(Path(name))
            origin = _fixture_authority(Path(name))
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
            # The terminal records are written over the bytes now on disk, so they bind cleanly and
            # the refusal is the digest comparison the control is about, not a binding error.
            pins = _phase_b_records(run_dir, summary, record)
            res = r3_finalize.finalize(
                run_dir=run_dir, evidence_dir=run_dir, repo=repo, origin=origin,
                publication_target=FIXTURE_TARGET, expected_candidate=CANDIDATE_HEAD,
                expected_tree=CANDIDATE_TREE, expected_run_id=RUN_ID,
                expected_invocation_id=record["invocation_id"], expected_boundary=BOUNDARY,
                protected_refs=PROTECTED, stray_containment_head=STRAY, **pins)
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
            # One frozen reference sits at a different, real commit in the fixture origin. The
            # caller supplies no observation of its own: Phase B asks the origin itself, and the
            # origin answers with the wrong head. A caller-supplied map could only have contradicted
            # the fresh observation (REFERENCE_OBSERVATION_FORGED), never replaced it.
            wrong_name = sorted(PROTECTED)[0]
            wrong_head = STRAY  # a real commit in the object store, and not the frozen head
            assert wrong_head != PROTECTED[wrong_name], "the moved head must differ from the frozen one"
            origin = _fixture_authority(Path(name), moved={wrong_name: wrong_head})
            run_dir = Path(name) / "run"
            run_dir.mkdir()
            summary = _summary()
            record = r3_finalize.write_phase_a(
                run_dir, summary=summary,
                verification={"final": {"ok": True, "reason": "OK"}}, why="control")
            (run_dir / r3_finalize.RUN_SUMMARY_NAME).write_text(
                r3_finalize.summary_preimage(summary)["text"], encoding="utf-8")
            pins = _phase_b_records(run_dir, summary, record)
            res = r3_finalize.finalize(
                run_dir=run_dir, evidence_dir=run_dir, repo=repo, origin=origin,
                publication_target=FIXTURE_TARGET, expected_candidate=CANDIDATE_HEAD,
                expected_tree=CANDIDATE_TREE, expected_run_id=RUN_ID,
                expected_invocation_id=record["invocation_id"], expected_boundary=BOUNDARY,
                protected_refs=PROTECTED, stray_containment_head=STRAY, **pins)
        assert r3_finalize.R_PROTECTED_REFERENCE_UNVERIFIED in res["reason_codes"], res
        assert res["finalized"] is False, res
        disposition = res["protected_reference_disposition"]
        mismatched = disposition["mismatched"]
        assert list(mismatched) == [wrong_name], mismatched
        assert mismatched[wrong_name] == {"expected": PROTECTED[wrong_name],
                                          "observed": wrong_head}, mismatched
        assert disposition["source"] == "fresh authenticated observation of the remote", disposition
        assert disposition["caller_supplied_values_are_authoritative"] is False, disposition
        return {"reason": r3_finalize.R_PROTECTED_REFERENCE_UNVERIFIED,
                "mismatched": list(mismatched), "observed_from": disposition["source"],
                "refused": True}

    c.run("S03-7-WRONG_PROTECTED_REFERENCE", c7_wrong_protected_reference,
          classification="BOUNDED_SYNTHETIC_FINALIZATION")

    # ------------------------------------------------------------- 8. wrong stray containment
    def c8_wrong_stray_containment() -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="a7-s03-stray-") as name:
            repo = _finalizer_repo(Path(name))
            # The stray reference is not contained: in the fixture origin it sits at a different,
            # real commit. The expected containment head is the frozen literal and cannot be
            # re-adopted; only the fresh observation of the origin decides, and it says "moved".
            stray_name = STRAY_REF.removeprefix("refs/heads/")
            moved_to = sorted(PROTECTED.values())[0]
            assert moved_to != STRAY, "the moved stray head must differ from the containment head"
            origin = _fixture_authority(Path(name), moved={stray_name: moved_to})
            run_dir = Path(name) / "run"
            run_dir.mkdir()
            summary = _summary()
            record = r3_finalize.write_phase_a(
                run_dir, summary=summary,
                verification={"final": {"ok": True, "reason": "OK"}}, why="control")
            (run_dir / r3_finalize.RUN_SUMMARY_NAME).write_text(
                r3_finalize.summary_preimage(summary)["text"], encoding="utf-8")
            pins = _phase_b_records(run_dir, summary, record)
            res = r3_finalize.finalize(
                run_dir=run_dir, evidence_dir=run_dir, repo=repo, origin=origin,
                publication_target=FIXTURE_TARGET, expected_candidate=CANDIDATE_HEAD,
                expected_tree=CANDIDATE_TREE, expected_run_id=RUN_ID,
                expected_invocation_id=record["invocation_id"], expected_boundary=BOUNDARY,
                protected_refs=PROTECTED, stray_containment_head=STRAY, **pins)
        assert r3_finalize.R_STRAY_CONTAINMENT_UNVERIFIED in res["reason_codes"], res
        assert res["finalized"] is False, res
        disposition = res["stray_containment_disposition"]
        assert disposition["verified"] is False, disposition
        assert disposition["observed"] == moved_to, disposition
        assert disposition["expected"] == STRAY, disposition
        # Every protected reference verified first: the refusal is about the stray ref alone.
        assert res["protected_reference_disposition"]["all_verified"] is True, res
        return {"reason": r3_finalize.R_STRAY_CONTAINMENT_UNVERIFIED,
                "verified": disposition["verified"], "observed": disposition["observed"],
                "expected": disposition["expected"], "refused": True}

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
