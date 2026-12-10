"""A7-R5 focused self-tests for the unified lifecycle contract (B1-B5).

These are harness self-tests, deliberately outside ``tests/`` so they are never part of a control
population: they test the harness's own seams, not the product. Run with::

    PYTHONPATH=<harness>:<pylib> python -m pytest selftests -q
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from a7h import g02_supervisor, r3_cli, r3_finalize, r3_gate, r3_runner

EVR = r3_finalize.AUTHORITATIVE_EVIDENCE_REL
RUN = "a7cp01-run.R5-selftest-0000"
RUN_REL = f"{EVR}/{RUN}"
RESULT_REL = (f"{r3_finalize.ADDITIVE_RESULT_ROOT_REL}/{RUN}/{r3_finalize.ADDITIVE_RESULT_NAME}")


# --- B1: run-bound additive output assignment ---------------------------------------------------

def test_historical_subject_keeps_its_literal_path():
    assert r3_finalize.assigned_result_rel(r3_finalize.HISTORICAL_RUN_REL) == r3_finalize.CLOSEOUT_RESULT_REL
    assert r3_finalize.assigned_inventory_rel(r3_finalize.HISTORICAL_RUN_REL) == r3_finalize.HISTORICAL_INVENTORY_REL


def test_new_subject_gets_canonical_run_bound_path_outside_its_evidence_dir():
    got = r3_finalize.assigned_result_rel(RUN_REL)
    assert got == RESULT_REL
    assert not got.startswith(RUN_REL + "/")
    inv = r3_finalize.assigned_inventory_rel(RUN_REL)
    assert inv == RESULT_REL.rsplit("/", 1)[0] + "/EXPECTED_INVENTORY.json"


@pytest.mark.parametrize("rel", [
    "", "x/y", EVR, EVR + "/", EVR + "/../evil", EVR + "/a7cp01-run.x/nested",
    EVR + "/not-a-run-id", EVR + "/a7cp01-run.", EVR + "/a7cp01-run.a/../b",
    EVR.rsplit("/", 1)[0] + "/elsewhere/a7cp01-run.x",
])
def test_everything_else_is_unassigned(rel):
    assert r3_finalize.assigned_result_rel(rel) is None
    assert r3_finalize.assigned_inventory_rel(rel) is None


def test_output_path_writer_enforces_the_derivation(tmp_path):
    repo = tmp_path / "repo"
    run_dir = repo / RUN_REL
    run_dir.mkdir(parents=True)
    expected = repo / RESULT_REL
    # unprepared parent -> refused
    with pytest.raises(ValueError):
        r3_finalize._phase_b_output_path(run_dir, repo=repo, output_path=str(expected))
    expected.parent.mkdir(parents=True)
    assert r3_finalize._phase_b_output_path(run_dir, repo=repo, output_path=str(expected)) == expected
    # any other supplied path, including one inside the evidence dir, is refused
    for alt in (run_dir / "ACTUAL_FINALIZER_RESULT.json", repo / "ACTUAL_FINALIZER_RESULT.json",
                expected.parent / "other.json"):
        with pytest.raises(ValueError):
            r3_finalize._phase_b_output_path(run_dir, repo=repo, output_path=str(alt))
    # a subject outside the evidence root has no assignment at all
    other = repo / "Agrisence" / "elsewhere" / RUN
    other.mkdir(parents=True)
    with pytest.raises(ValueError, match="no additive output assignment"):
        r3_finalize._phase_b_output_path(other, repo=repo, output_path=str(expected))
    # the write is exclusive: a second write to the same assigned path is refused
    r3_finalize.write_phase_b(run_dir, {"x": 1}, repo=repo, output_path=str(expected))
    with pytest.raises(ValueError):
        r3_finalize.write_phase_b(run_dir, {"x": 2}, repo=repo, output_path=str(expected))


# --- rehearsal mode -----------------------------------------------------------------------------

def test_rehearsal_is_an_explicit_mode_with_the_authoritative_population():
    assert "rehearsal" in r3_gate.EXPLICIT_ASSIGNMENT_MODES
    assert "rehearsal" in r3_cli.RUNTIME_STAGE_MODES and "rehearsal" in r3_cli.MODES
    mp = r3_cli.CONTROL_MANIFEST_PATH
    a = r3_cli.selector_specification("authoritative", manifest_path=mp)
    r = r3_cli.selector_specification("rehearsal", manifest_path=mp)
    assert a["selectors"] == r["selectors"] and len(r["selectors"]) == 165
    assert (r3_cli.population_digest(tuple(r["selectors"]))
            == "efd4222b17280cf726156c4b07794e5361508c0d4a0711a20be6b13b00a1de7f")
    assert r3_finalize.mandatory_stages_for("rehearsal") == r3_finalize.mandatory_stages_for("authoritative")


def test_rehearsal_never_constructs_an_authoritative_runner():
    # The runner's authoritative construction is sealed; a rehearsal is an ordinary explicit runner.
    with pytest.raises(PermissionError):
        r3_runner.Runner(mode="authoritative", run_id=RUN, candidate="0" * 40, run_dir=Path("/tmp/x"))
    runner = r3_runner.Runner(mode="rehearsal", run_id=RUN, candidate="0" * 40, run_dir=Path("/tmp/x"))
    assert runner.mode == "rehearsal" and runner.candidate_tree == ""


def test_run_script_refuses_rehearsal_with_an_authorization_in_the_environment(tmp_path):
    harness = Path(r3_cli.HARNESS)
    asg = tmp_path / "a.json"
    asg.write_text("{}")
    env = {**os.environ, "A7_CENTRAL_R4_AUTHORIZATION": str(tmp_path / "auth.json")}
    proc = subprocess.run(["bash", str(harness / "run_a7_r3.sh"), "--rehearsal", str(asg)],
                          capture_output=True, text=True, env=env, cwd=str(harness))
    assert proc.returncode == 64 and "authorization record" in proc.stderr
    proc = subprocess.run(["bash", str(harness / "run_a7_r3.sh"), "--rehearsal"],
                          capture_output=True, text=True, env=dict(os.environ), cwd=str(harness))
    assert proc.returncode == 64


def test_direct_cli_refuses_rehearsal_with_an_authorization_visible_before_any_write(tmp_path):
    """Issue A: the third entry point refuses what the shell wrapper and supervisor refuse.

    Causal: the assignment is otherwise valid for the direct CLI (correct mode) and a fresh private
    run root is assigned; with a non-authorization sentinel visible the CLI must refuse *before*
    reading the assignment or touching the run root, so the root stays empty and no producer runs.
    """
    asg = tmp_path / "a.json"
    asg.write_text(json.dumps({"mode": "rehearsal"}))
    run_root = tmp_path / "run"
    run_root.mkdir(mode=0o700)
    env = {**os.environ, "PYTHONPATH": str(r3_cli.HARNESS), "A7_RUN_ROOT": str(run_root),
           "A7_CENTRAL_R4_AUTHORIZATION": str(tmp_path / "not-an-authorization.sentinel")}
    proc = subprocess.run([sys.executable, "-m", "a7h.r3_cli", "--mode", "rehearsal",
                           "--assignment", str(asg)], capture_output=True, text=True, env=env)
    assert proc.returncode == 65
    record = json.loads(proc.stdout)
    assert record["reason_code"] == "REHEARSAL_MUST_NOT_SEE_AN_AUTHORIZATION_RECORD"
    assert record["final_population_dispatched"] is False
    assert list(run_root.iterdir()) == []
    # The same environment without the record proceeds past the guard to the next predicate.
    env.pop("A7_CENTRAL_R4_AUTHORIZATION")
    proc = subprocess.run([sys.executable, "-m", "a7h.r3_cli", "--mode", "rehearsal",
                           "--assignment", str(asg)], capture_output=True, text=True, env=env)
    assert "REHEARSAL_MUST_NOT_SEE_AN_AUTHORIZATION_RECORD" not in proc.stdout + proc.stderr


def test_cli_refuses_an_assignment_whose_mode_disagrees_with_the_flag(tmp_path):
    asg = tmp_path / "a.json"
    asg.write_text(json.dumps({"mode": "readiness"}))
    proc = subprocess.run([sys.executable, "-m", "a7h.r3_cli", "--mode", "rehearsal",
                           "--assignment", str(asg)], capture_output=True, text=True,
                          env={**os.environ, "PYTHONPATH": str(r3_cli.HARNESS)})
    assert proc.returncode == 65 and "ASSIGNMENT_MODE_MISMATCH" in proc.stderr


# --- B4: one required-name derivation -------------------------------------------------------------

def test_required_names_include_controls_json_and_packaging_record_for_supervised_strict_subjects():
    names = r3_finalize.required_artifact_names("rehearsal", strict=True, supervised_packaging=True)
    for n in ("controls.json", "assignment.json", r3_finalize.EXTERNAL_OBSERVATION_NAME,
              "adapter_build.json", "post_reap_packaging.json", "MANIFEST.sha256"):
        assert n in names
    assert len(set(names)) == len(names)
    loose = r3_finalize.required_artifact_names("host-only", strict=False, supervised_packaging=False)
    assert "controls.json" not in loose and "post_reap_packaging.json" not in loose
    assert tuple(loose) == tuple(r3_finalize.mode_required_artifacts("host-only"))


# --- B2: post-reap packaging --------------------------------------------------------------------

def _fake_observation(stdout: str, stderr: str, assignment_sha: str) -> dict:
    return {"schema": g02_supervisor.OBSERVATION_SCHEMA,
            "actual_termination": {"returncode": 1, "signalled": False, "reaped": True},
            "assignment_sha256_before_spawn": assignment_sha,
            "runner_stdout_sha256": hashlib.sha256(stdout.encode()).hexdigest(),
            "runner_stderr_sha256": hashlib.sha256(stderr.encode()).hexdigest(),
            "_stdout": stdout, "_stderr": stderr}


def test_package_after_reap_adds_exactly_four_records_and_regenerates_the_manifest(tmp_path):
    run_root = tmp_path / "run"
    run_root.mkdir()
    pkg = tmp_path / "evidence" / RUN
    pkg.mkdir(parents=True)
    (pkg / "phase_a_outcome.json").write_text("{}\n")
    (pkg / "controls.json").write_text("{}\n")
    r3_cli.write_package_manifest(pkg)
    before = hashlib.sha256((pkg / "MANIFEST.sha256").read_bytes()).hexdigest()
    phase_a_before = hashlib.sha256((pkg / "phase_a_outcome.json").read_bytes()).hexdigest()
    asg = tmp_path / "assignment.json"
    asg.write_text(json.dumps({"run_id": RUN}) + "\n")
    asg_sha = hashlib.sha256(asg.read_bytes()).hexdigest()
    obs = _fake_observation("out\n", "", asg_sha)
    report = g02_supervisor.package_after_reap(
        run_root=run_root, evidence_target=pkg, repo=tmp_path, assignment_path=asg,
        assignment_sha256=asg_sha, observation=obs, run_id=RUN, supervisor_invocation=RUN + "-s")
    assert report["ok"] and report["packaged"], report
    assert {r["name"] for r in report["added"]} == {
        "assignment.json", g02_supervisor.OBSERVATION_NAME,
        g02_supervisor.CHILD_STDOUT_NAME, g02_supervisor.CHILD_STDERR_NAME}
    assert report["manifest_sha256_before"] == before and report["manifest_sha256_after"] != before
    assert hashlib.sha256((pkg / "phase_a_outcome.json").read_bytes()).hexdigest() == phase_a_before
    rec = json.loads((pkg / g02_supervisor.PACKAGING_NAME).read_text())
    assert rec["schema"] == g02_supervisor.PACKAGING_SCHEMA and rec["packaged_by_child"] is False
    assert rec["manifest_sha256_before"] == before
    listed = {ln.split("  ", 2)[2] for ln in (pkg / "MANIFEST.sha256").read_text().splitlines()}
    assert g02_supervisor.PACKAGING_NAME in listed and "assignment.json" in listed
    assert "MANIFEST.sha256" not in listed
    # a second packaging of the same subject is refused rather than overwriting anything
    again = g02_supervisor.package_after_reap(
        run_root=run_root, evidence_target=pkg, repo=tmp_path, assignment_path=asg,
        assignment_sha256=asg_sha, observation=obs, run_id=RUN, supervisor_invocation=RUN + "-s")
    assert not again["ok"] and again["error"].startswith("REFUSED_TO_OVERWRITE")


def test_package_after_reap_refuses_an_assignment_that_changed_after_spawn(tmp_path):
    run_root = tmp_path / "run"
    run_root.mkdir()
    asg = tmp_path / "assignment.json"
    asg.write_text("{}\n")
    obs = _fake_observation("", "", "0" * 64)
    report = g02_supervisor.package_after_reap(
        run_root=run_root, evidence_target=tmp_path / "nope", repo=tmp_path, assignment_path=asg,
        assignment_sha256="0" * 64, observation=obs, run_id=RUN, supervisor_invocation="s")
    assert report["error"] == "ASSIGNMENT_BYTES_CHANGED_SINCE_SPAWN" and not list(run_root.iterdir())


# --- g02_run explicit-mode refusals happen before any spawn -------------------------------------

def test_g02_run_refuses_explicit_mode_without_an_assignment(tmp_path, capsys):
    from a7h import g02_run
    rc = g02_run.main(["--supervisor-invocation", "s", "--assignment-path",
                       str(tmp_path / "a.json"), "--mode", "rehearsal"])
    assert rc == 65
    out = json.loads(capsys.readouterr().out)
    assert out["reason"] == "EXPLICIT_ASSIGNMENT_REQUIRED" and out["dispatched"] is False
    assert not (tmp_path / "a.json").exists()


def test_g02_run_refuses_rehearsal_when_an_authorization_is_visible(tmp_path, capsys, monkeypatch):
    from a7h import g02_run
    asg = tmp_path / "owner.json"
    asg.write_text(json.dumps({"mode": "rehearsal"}))
    monkeypatch.setenv("A7_CENTRAL_R4_AUTHORIZATION", str(tmp_path / "auth.json"))
    rc = g02_run.main(["--supervisor-invocation", "s", "--assignment-path", str(tmp_path / "a.json"),
                       "--mode", "rehearsal", "--assignment", str(asg)])
    assert rc == 65
    out = json.loads(capsys.readouterr().out)
    # The malformed assignment is refused first (shape), which is still before any spawn and
    # before any file is written.
    assert out["reason"] in ("ASSIGNMENT_NOT_ACCEPTED", "REHEARSAL_MUST_NOT_SEE_AN_AUTHORIZATION_RECORD")
    assert not (tmp_path / "a.json").exists()


# --- finalizer: rehearsal under real authority never certifies -----------------------------------

def test_reason_code_exists_and_is_distinct():
    assert r3_finalize.R_REHEARSAL_NEVER_CERTIFIES == "REHEARSAL_MODE_CANNOT_BE_CERTIFIED_UNDER_REAL_AUTHORITY"
    codes = {getattr(r3_finalize, n) for n in dir(r3_finalize) if n.startswith("R_")}
    assert len(codes) == len([n for n in dir(r3_finalize) if n.startswith("R_")])


# --- Issue B (acceptance): real certification names an authoritative execution only ------------------

_AUTHORITATIVE_PRESPAWN = {
    "mode": "authoritative",
    "explicit_assignment": {"approved_execution_mode": "authoritative"},
    "authorization_preflight": {"record_accepted": True, "reason_code": "AUTHORIZED"},
}


@pytest.mark.parametrize("phase_a_mode, assigned_mode, expected_mode, assignment", [
    ("host-only", "host-only", "host-only", {"mode": "host-only"}),
    ("readiness", "readiness", "readiness", {"mode": "readiness",
                                             "explicit_assignment": {"approved_execution_mode": "readiness"}}),
    ("rehearsal", "rehearsal", "rehearsal", {"mode": "rehearsal",
                                             "explicit_assignment": {"approved_execution_mode": "rehearsal"}}),
    # a caller pin alone cannot promote a readiness execution
    ("readiness", "readiness", "authoritative", {"mode": "readiness",
                                                 "explicit_assignment": {"approved_execution_mode": "readiness"}}),
    # an authoritative-looking record without the parent's pre-spawn authorization preflight
    ("authoritative", "authoritative", "authoritative",
     {"mode": "authoritative", "explicit_assignment": {"approved_execution_mode": "authoritative"}}),
    # a preflight that recorded a refusal
    ("authoritative", "authoritative", "authoritative",
     {**_AUTHORITATIVE_PRESPAWN, "authorization_preflight": {"record_accepted": False}}),
    # the owner assignment approved a different mode than the one executed
    ("authoritative", "authoritative", "authoritative",
     {**_AUTHORITATIVE_PRESPAWN, "explicit_assignment": {"approved_execution_mode": "rehearsal"}}),
])
def test_non_authoritative_execution_is_never_certified_under_real_authority(
        phase_a_mode, assigned_mode, expected_mode, assignment):
    decision = r3_finalize.authoritative_execution_provenance(
        phase_a_mode=phase_a_mode, assigned_mode=assigned_mode, expected_mode=expected_mode,
        assignment=assignment)
    assert decision["executed_authoritative"] is False


def test_authoritative_execution_with_authentic_prespawn_records_is_certifiable():
    decision = r3_finalize.authoritative_execution_provenance(
        phase_a_mode="authoritative", assigned_mode="authoritative", expected_mode="authoritative",
        assignment=_AUTHORITATIVE_PRESPAWN)
    assert decision["executed_authoritative"] is True


def test_real_certification_decision_site_consumes_the_provenance_and_keeps_the_historical_path():
    """The decision is wired at the single place that sets ``certified``; the historical subject
    (host-only, separately assigned) is exempt by the ``historical`` flag, not by mode."""
    import inspect
    src = inspect.getsource(r3_finalize._finalize_impl)
    i = src.index('result["finalized"] = True')
    tail = src[i:i + 2600]
    assert 'if mode_of_authority == "real" and not historical:' in tail
    assert 'authoritative_execution_provenance(' in tail
    assert 'R_NON_AUTHORITATIVE_NEVER_CERTIFIES' in tail
    assert tail.index("not historical") < tail.index('result["certified"] = True')
    assert r3_finalize.R_NON_AUTHORITATIVE_NEVER_CERTIFIES != r3_finalize.R_REHEARSAL_NEVER_CERTIFIES
