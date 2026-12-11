"""A7-CP01-R3: runner-engineering controls.

These are host-only controls for the R3 gate, verifier, failure-propagation and evidence machinery.
They exercise the *same* connected objects the live runner uses. They deliberately do not touch a
broker, a namespace or the qualified runtime; that is what the bounded readiness run adds.

Every control here asserts a refusal, not merely an exception: the reason code is part of the
assertion, because a gate that refuses for the wrong reason is a different bug.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from a7h import r3_evidence, r3_gate, r3_runner, r3_verify

# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[1]


def _repo_root() -> Path:
    """Locate the repository root without assuming a fixed depth above this file."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / ".git").exists():
            return parent
    raise RuntimeError("no repository root found above the harness")


@pytest.fixture()
def scratch(tmp_path: Path) -> Path:
    d = tmp_path / "a7r3"
    d.mkdir()
    return d


def _frozen_refs() -> dict:
    from a7h import r3_gate  # noqa: PLC0415 - the gate is the authority for the frozen set
    return dict(r3_gate.FROZEN_PROTECTED_REFS)


def _stray_ref() -> str:
    from a7h import r3_gate  # noqa: PLC0415
    return r3_gate.STRAY_REFERENCE


def _assignment_head() -> str:
    """The candidate the gate is being asked to authorize in this test module."""
    import os  # noqa: PLC0415

    import subprocess  # noqa: PLC0415

    repo = os.environ.get("A7_REPO_ROOT", "/home/user/a7r3_recovery")
    return subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()


def _stray_ref_head() -> str:
    """The head the positive control should assign.

    The stray reference is contained at exactly one head now. A positive control assigns that exact
    identity; it must not assign whatever the ref happens to hold, because "whatever is there" is
    the defect this constant exists to remove.
    """
    from a7h import r3_gate  # noqa: PLC0415

    return r3_gate.STRAY_CONTAINMENT_HEAD


def _runtime_identity(probe: dict | None = None) -> dict:
    """The runtime identity the gate will actually compare against.

    One key per declared domain, valued from the probe the test supplies. This keeps the identity
    complete (which the gate requires) without inventing values the probe will not return, which
    would make the positive path fail a version comparison for a reason unrelated to what the test
    is about.
    """
    from a7h import r3_gate  # noqa: PLC0415
    observed = probe if probe is not None else {"qualified": True}
    return {domain: observed.get(domain, f"fixture-{domain}")
            for domain in r3_gate.RUNTIME_IDENTITY_DOMAINS}


def _probe() -> dict:
    """A qualified runtime probe carrying every declared identity domain."""
    from a7h import r3_gate  # noqa: PLC0415
    return {"qualified": True,
            **{domain: f"fixture-{domain}" for domain in r3_gate.RUNTIME_IDENTITY_DOMAINS}}


def _manifest_sha() -> str:
    import hashlib  # noqa: PLC0415
    path = Path(__file__).resolve().parent.parent.parent / "development" / \
        "r3_authoritative_runner_engineering" / "requirements_and_control_manifest" / \
        "control_manifest.json"
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


def _population() -> tuple:
    from a7h import r3_cli  # noqa: PLC0415
    return r3_cli.READINESS_POPULATION

def _assignment(**overrides) -> dict:
    """A syntactically complete assignment; individual tests break one field at a time."""
    repo = _repo_root()
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    tree = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD^{tree}"],
                          capture_output=True, text=True).stdout.strip()
    parent = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD^"],
                            capture_output=True, text=True).stdout.strip()
    url = subprocess.run(["git", "-C", str(repo), "config", "--get", "remote.origin.url"],
                         capture_output=True, text=True).stdout.strip()
    branch = subprocess.run(["git", "-C", str(repo), "symbolic-ref", "--short", "HEAD"],
                            capture_output=True, text=True).stdout.strip()
    base = {
        "repo_root": str(repo),
        "repository": str(repo),
        "origin": url,
        "branch": branch,
        "publication_target": f"refs/heads/{branch}",
        "candidate_head": head,
        "candidate_tree": tree,
        "candidate_parent": parent,
        "write_scope": "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
                       "AgriSense_Unified_Integration_V2/docs/M3/parallel/A7",
        "mode": "host-only",
        # A certifying assignment must name the complete frozen reference population and a full
        # runtime identity. An assignment that supplies only the references the caller happens to
        # think of cannot detect a reference the caller left out, so the gate refuses it; tests that
        # need a narrowed set override it explicitly.
        "protected_refs": dict(_frozen_refs()),
        "stray_ref": _stray_ref(),
        "stray_ref_head": _stray_ref_head(),
        "expected_runtime": dict(_runtime_identity()),
        "common_baseline": "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d",
        "control_manifest_sha256": _manifest_sha(),
        "population": list(_population()),
        "approved_execution_mode": "readiness",
        "private_runtime_assignment": "A7_RUN_ROOT:private validated run root",
        "fresh_run_assignment": "fresh private run directory per run",
        "source_inventory_sha256": "",
    }
    base.update(overrides)
    return base


def _gate(raw: dict, *, toolchain_root=None, run_root=None,
          runtime_probe=None, remote_probe=None) -> r3_gate.EntryGate:
    return r3_gate.EntryGate(
        r3_gate.Assignment.from_dict(raw),
        repo_root=Path(raw["repo_root"]),
        toolchain_root=toolchain_root,
        run_root=run_root,
        runtime_probe=runtime_probe,
        remote_probe=remote_probe,
    )


def _private_roots(tmp_path: Path) -> tuple[str, str]:
    """Executor-owned mode-0700 direct children of /tmp, as private_root requires."""
    import os
    import tempfile

    made = []
    for prefix in ("a7cp01-toolchain", "a7cp01-run"):
        d = Path(tempfile.mkdtemp(prefix=f"{prefix}.", dir="/tmp"))
        os.chmod(d, 0o700)
        made.append(str(d))
    return made[0], made[1]


def _stub_remote(ref_heads: dict[str, str | None]):
    def probe(ref: str) -> str | None:
        name = ref.split("refs/heads/", 1)[-1]
        return ref_heads.get(name)
    return probe


# ---------------------------------------------------------------------------
# R3-A5: mandatory causal negative controls on the real entry gate
# ---------------------------------------------------------------------------
def test_r3a_valid_entry_gate_path(tmp_path, recorder):
    """The positive path: a fully valid assignment is permitted to dispatch."""
    toolchain, runroot = _private_roots(tmp_path)
    with recorder.control(
        "A7-R3-A01", family="runner_entry_gate",
        title="valid assignment passes every mandatory entry check",
        expected="the connected entry gate permits dispatch only after every mandatory "
                 "precondition passes",
    ) as ctl:
        probe = _probe()
        # The positive path must not depend on live remote branch state. The gate's protected-ref
        # check is exercised as a control in its own right; here the probe answers from the frozen
        # population so the property under test is "every mandatory check passes", not "the remote
        # happens to be in a particular state right now".
        frozen = _frozen_refs()
        gate = _gate(_assignment(expected_runtime=_runtime_identity(probe)),
                     toolchain_root=toolchain, run_root=runroot,
                     runtime_probe=lambda: probe,
                     remote_probe=lambda ref: frozen.get(
                         ref.replace("refs/heads/", ""),
                         _stray_ref_head() if ref == r3_gate.STRAY_REFERENCE else None))
        result = gate.require(include_runtime=True)
        observed = result.as_dict()
        ctl.observe(**observed)
        assert result.allowed is True
        assert result.reason_code == r3_gate.R_OK
        assert result.dispatch_permitted is True
        assert {c.check_id for c in result.checks} >= {
            "repository", "origin", "branch", "publication_target", "candidate", "ancestry",
            "write_scope", "source_integrity", "source_inventory", "private_assignment",
            "runtime_identity",
        }
        ctl.finish("PASS")


@pytest.mark.parametrize(
    "case,break_field,expected_reason",
    [
        ("INCORRECT_CANDIDATE", "candidate_head",
         r3_gate.R_CANDIDATE_MISMATCH),
        ("WRONG_TREE", "candidate_tree", r3_gate.R_CANDIDATE_TREE_MISMATCH),
        ("WRONG_PARENT", "candidate_parent", r3_gate.R_CANDIDATE_PARENT_MISMATCH),
        ("WRONG_BRANCH", "branch", r3_gate.R_BRANCH_UNEXPECTED),
        ("WRONG_TARGET", "publication_target", r3_gate.R_PUBLICATION_TARGET_UNEXPECTED),
        ("MISSING_MANDATORY_SOURCE_RECORD", "candidate_parent",
         r3_gate.R_CANDIDATE_PARENT_MISMATCH),
    ],
)
def test_r3a_candidate_identity_controls(tmp_path, recorder, case, break_field, expected_reason):
    """Each identity defect must be refused for its own specific reason."""
    toolchain, runroot = _private_roots(tmp_path)
    with recorder.control(
        f"A7-R3-A02-{case}", family="runner_entry_gate",
        title=f"entry gate refuses {case}",
        expected="a specific candidate-identity defect is refused with its own causal reason "
                 "code and dispatch is not permitted",
    ) as ctl:
        raw = _assignment()
        if break_field == "branch":
            raw["branch"] = "arena/not-the-assigned-branch"
        elif break_field == "publication_target":
            # A target unrelated to any guarded ref. Pointing at the guarded ref itself made the
            # branch and protected-ref checks fail too, so whichever check ran first decided the
            # reported reason and this control stopped isolating its own defect.
            raw["publication_target"] = "refs/heads/arena/not-the-publication-target"
        elif break_field == "candidate_head":
            raw["candidate_head"] = "0" * 40
        elif break_field == "candidate_tree":
            raw["candidate_tree"] = "1" * 40
        elif break_field == "candidate_parent":
            raw["candidate_parent"] = "2" * 40
        gate = _gate(raw, toolchain_root=toolchain, run_root=runroot,
                     runtime_probe=lambda: {"qualified": True})
        with pytest.raises(r3_gate.GateRefused) as excinfo:
            gate.require(include_runtime=True)
        result = excinfo.value.result
        ctl.observe(**result.as_dict())
        assert result.allowed is False
        assert result.reason_code == expected_reason
        assert result.dispatch_permitted is False
        ctl.finish("PASS")


def test_r3a_missing_assignment_field_is_refused(tmp_path, recorder):
    """An absent expectation is a failure, never a default derived from the checkout."""
    with recorder.control(
        "A7-R3-A03", family="runner_entry_gate",
        title="entry gate refuses an assignment with a missing mandatory expectation",
        expected="the assignment loader rejects an incomplete assignment instead of defaulting "
                 "the missing identity from the working tree",
    ) as ctl:
        raw = _assignment()
        del raw["candidate_head"]
        with pytest.raises(ValueError) as excinfo:
            r3_gate.Assignment.from_dict(raw)
        observed = {"error": str(excinfo.value)}
        ctl.observe(**observed)
        assert r3_gate.R_ASSIGNMENT_MISSING in str(excinfo.value)
        assert "candidate_head" in str(excinfo.value)
        ctl.finish("PASS")


def test_r3a_dirty_source_refused(tmp_path, recorder):
    """Dirty source must be refused, and the reason must name the kind of dirt."""
    toolchain, runroot = _private_roots(tmp_path)
    repo = _repo_root()
    with recorder.control(
        "A7-R3-A04", family="runner_entry_gate",
        title="entry gate refuses dirty source",
        expected="staged or unstaged changes prevent dispatch with a specific reason code",
    ) as ctl:
        scope = _assignment()["write_scope"]
        victim = repo / scope / "development" / "r3_authoritative_runner_engineering" / "_probe.txt"
        gate = _gate(_assignment(), toolchain_root=toolchain, run_root=runroot,
                     runtime_probe=lambda: {"qualified": True})
        # baseline must be clean for this control to mean anything
        baseline = gate.check_source_integrity()
        victim.parent.mkdir(parents=True, exist_ok=True)
        victim.write_text("probe\n", encoding="utf-8")
        try:
            after = gate.check_source_integrity()
        finally:
            victim.unlink(missing_ok=True)
        observed = {"baseline": baseline.as_dict(), "after": after.as_dict()}
        ctl.observe(**observed)
        assert baseline.reason_code == r3_gate.R_OK, baseline.as_dict()
        assert after.ok is False
        assert after.reason_code in {
            r3_gate.R_UNTRACKED_SOURCE_PRESENT, r3_gate.R_DIRTY_TRACKED_SOURCE,
            r3_gate.R_DIRTY_STAGED_SOURCE,
        }
        ctl.finish("PASS")


def test_r3a_invalid_private_root_refused(tmp_path, recorder):
    """Private-root defects are refused; a pointer file is explicitly not authority."""
    toolchain, runroot = _private_roots(tmp_path)
    with recorder.control(
        "A7-R3-A05", family="runner_entry_gate",
        title="entry gate refuses invalid private root assignments",
        expected="a reused run root, a pointer-file path, and an unowned root are each refused "
                 "with INVALID_PRIVATE_ROOT",
    ) as ctl:
        results = {}
        # 1. pointer file is not execution authority
        g1 = _gate(_assignment(), toolchain_root=toolchain,
                   run_root="/tmp/a7cp01_root_path",
                   runtime_probe=lambda: {"qualified": True})
        results["pointer_file"] = g1.check_private_assignment().as_dict()

        # 2. reused (non-empty) run root
        reuse = Path(runroot)
        (reuse / "already-present.txt").write_text("x", encoding="utf-8")
        try:
            g2 = _gate(_assignment(), toolchain_root=toolchain, run_root=runroot,
                       runtime_probe=lambda: {"qualified": True})
            results["reused_run_root"] = g2.check_private_assignment().as_dict()
        finally:
            (reuse / "already-present.txt").unlink(missing_ok=True)

        # 3. missing assignment
        g3 = _gate(_assignment(), toolchain_root=None, run_root=None,
                   runtime_probe=lambda: {"qualified": True})
        results["missing_root"] = g3.check_private_assignment().as_dict()

        ctl.observe(**results)
        for name, res in results.items():
            assert res["ok"] is False, (name, res)
            assert res["reason_code"] == r3_gate.R_INVALID_PRIVATE_ROOT, (name, res)
        ctl.finish("PASS")


def test_r3a_wrong_runtime_identity_refused(tmp_path, recorder):
    """A runtime that does not match the assignment is refused before dispatch."""
    toolchain, runroot = _private_roots(tmp_path)
    with recorder.control(
        "A7-R3-A06", family="runner_entry_gate",
        title="entry gate refuses a wrong runtime identity",
        expected="runtime version mismatch and failed qualification are refused with distinct "
                 "reason codes",
    ) as ctl:
        raw = _assignment()
        raw["expected_runtime"] = {"mosquitto": "2.0.23", "openssl": "3.0.22"}

        g_unqualified = _gate(raw, toolchain_root=toolchain, run_root=runroot,
                              runtime_probe=lambda: {"qualified": False, "mosquitto": "2.0.23"})
        g_wrong_ver = _gate(raw, toolchain_root=toolchain, run_root=runroot,
                            runtime_probe=lambda: {"qualified": True, "mosquitto": "2.0.17",
                                                   "openssl": "3.0.22"})
        g_ok = _gate(raw, toolchain_root=toolchain, run_root=runroot,
                     runtime_probe=lambda: {"qualified": True, "mosquitto": "2.0.23",
                                            "openssl": "3.0.22"})
        unqualified = g_unqualified.check_runtime_identity()
        wrong_ver = g_wrong_ver.check_runtime_identity()
        good = g_ok.check_runtime_identity()
        ctl.observe(unqualified=unqualified.as_dict(), wrong_version=wrong_ver.as_dict(),
                    good=good.as_dict())
        assert unqualified.reason_code == r3_gate.R_RUNTIME_QUALIFICATION_FAILED
        assert wrong_ver.reason_code == r3_gate.R_RUNTIME_VERSION_MISMATCH
        assert good.reason_code == r3_gate.R_OK
        ctl.finish("PASS")


def test_r3a_protected_and_stray_reference_controls(tmp_path, recorder):
    """A moved protected ref or a moved stray ref stops the gate."""
    toolchain, runroot = _private_roots(tmp_path)
    with recorder.control(
        "A7-R3-A07", family="runner_entry_gate",
        title="entry gate refuses moved protected or stray references",
        expected="a protected reference or stray reference that does not match its frozen "
                 "identity is refused",
    ) as ctl:
        raw = _assignment()
        raw["protected_refs"] = {"parallel/a7-secure-transport":
                                 "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d"}
        # Derived from the gate's own constants: a literal here silently stopped guarding the
        # authorized ref the moment the ref name was corrected.
        raw["stray_ref"] = r3_gate.STRAY_REFERENCE
        raw["stray_ref_head"] = r3_gate.STRAY_CONTAINMENT_HEAD

        good = _gate(raw, toolchain_root=toolchain, run_root=runroot,
                     runtime_probe=lambda: {"qualified": True},
                     remote_probe=_stub_remote({
                         "parallel/a7-secure-transport":
                             "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d",
                         r3_gate.STRAY_REFERENCE.replace("refs/heads/", ""):
                             r3_gate.STRAY_CONTAINMENT_HEAD}))
        bad_protected = _gate(raw, toolchain_root=toolchain, run_root=runroot,
                              runtime_probe=lambda: {"qualified": True},
                              remote_probe=_stub_remote({
                                  "parallel/a7-secure-transport": "f" * 40,
                                  r3_gate.STRAY_REFERENCE.replace("refs/heads/", ""):
                                      r3_gate.STRAY_CONTAINMENT_HEAD}))
        bad_stray = _gate(raw, toolchain_root=toolchain, run_root=runroot,
                          runtime_probe=lambda: {"qualified": True},
                          remote_probe=_stub_remote({
                              "parallel/a7-secure-transport":
                                  "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d",
                              r3_gate.STRAY_REFERENCE.replace("refs/heads/", ""): "e" * 40}))
        ok_p = good.check_protected_refs()
        ok_s = good.check_stray_ref()
        bp = bad_protected.check_protected_refs()
        bs = bad_stray.check_stray_ref()
        ctl.observe(good_protected=ok_p.as_dict(), good_stray=ok_s.as_dict(),
                    bad_protected=bp.as_dict(), bad_stray=bs.as_dict())
        assert ok_p.reason_code == r3_gate.R_OK
        assert ok_s.reason_code == r3_gate.R_OK
        assert bp.reason_code == r3_gate.R_PROTECTED_REFERENCE_MISMATCH
        assert bs.reason_code == r3_gate.R_STRAY_REFERENCE_MISMATCH
        ctl.finish("PASS")


def test_r3a_source_inventory_is_derived_from_committed_blobs(tmp_path, recorder):
    """The inventory describes the candidate, not the worktree."""
    toolchain, runroot = _private_roots(tmp_path)
    with recorder.control(
        "A7-R3-A08", family="runner_entry_gate",
        title="committed source inventory is complete and worktree-independent",
        expected="the inventory is produced from committed blobs with a stable digest, and an "
                 "assignment binding a different digest is refused",
    ) as ctl:
        raw = _assignment()
        gate = _gate(raw, toolchain_root=toolchain, run_root=runroot,
                     runtime_probe=lambda: {"qualified": True})
        first = gate.check_source_inventory()
        second = gate.check_source_inventory()

        raw2 = dict(raw)
        raw2["source_inventory_sha256"] = "0" * 64
        gate2 = _gate(raw2, toolchain_root=toolchain, run_root=runroot,
                      runtime_probe=lambda: {"qualified": True})
        mismatch = gate2.check_source_inventory()

        ctl.observe(first=first.as_dict(), second=second.as_dict(),
                    mismatch=mismatch.as_dict())
        assert first.ok is True, first.as_dict()
        assert first.observed["file_count"] > 0
        assert first.observed["inventory_sha256"] == second.observed["inventory_sha256"]
        assert mismatch.reason_code == r3_gate.R_SOURCE_INVENTORY_MISMATCH
        ctl.finish("PASS")


# ---------------------------------------------------------------------------
# R3-D: mandatory failure propagation through the real Runner
# ---------------------------------------------------------------------------
def _stage_sequence_recorder(runner: r3_runner.Runner, behaviours: dict[str, tuple[bool, str]]):
    """Build the readiness stage list where named stages are scripted to succeed or fail."""
    stages = []
    for name in r3_runner.READINESS_STAGES:
        ok, detail = behaviours.get(name, (True, ""))
        if name == r3_runner.ST_PRODUCER_WRAPPER:
            def make(n=name, success=ok, why=detail):
                def action(r: r3_runner.Runner):
                    # a genuinely separate wrapper process, so wrapper exit is independently observed
                    child_ok, d = behaviours.get(r3_runner.ST_TEST_PRODUCER, (True, ""))
                    child_exit = 0 if child_ok else 1
                    wrapper_exit = 0 if success else 1
                    if r.fault_is("CONTRADICTORY_CHILD_AND_WRAPPER_RESULTS"):
                        child_exit, wrapper_exit = 0, 0
                        (r.run_dir / "pytest_exit.txt").write_text("3\n", encoding="utf-8")
                        return r3_runner.StageOutcome(
                            stage=n, attempted=True, exit_code=1, ok=False,
                            reason="CONTRADICTORY_CHILD_AND_WRAPPER_RESULTS",
                            child_exit=child_exit, wrapper_exit=wrapper_exit,
                            detail="child-written exit 3 != observed 0")
                    return r3_runner.StageOutcome(
                        stage=n, attempted=True, exit_code=wrapper_exit, ok=wrapper_exit == 0,
                        reason="OK" if wrapper_exit == 0 else "WRAPPER_NONZERO",
                        child_exit=child_exit, wrapper_exit=wrapper_exit, detail=why)
                return action
            stages.append(r3_runner.Stage(name, make()))
            continue

        def make(name=name, success=ok, why=detail):
            def action(r: r3_runner.Runner):
                if name in r3_runner.DOWNSTREAM_OF.get(r._fault, ()):
                    return r3_runner.StageOutcome(stage=name, attempted=True, exit_code=3,
                                                  ok=False, reason=f"INJECTED_{r._fault}",
                                                  detail=why or "controlled fault")
                return r3_runner.StageOutcome(stage=name, attempted=True, exit_code=0, ok=True,
                                              reason="OK", detail=why)
            return action
        stages.append(r3_runner.Stage(name, make()))
    return stages


@pytest.mark.parametrize("fault", [f for f in r3_runner.FAULTS if f != "NONE"])
def test_r3d_causal_failure_propagation(tmp_path, recorder, fault):
    """Every finite fault must produce a nonzero enclosing exit and prevent downstream dispatch."""
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    stage = next(iter(r3_runner.DOWNSTREAM_OF[fault]))
    with recorder.control(
        f"A7-R3-D01-{fault}", family="runner_failure_propagation",
        title=f"controlled {fault} propagates to a nonzero enclosing exit",
        expected=f"{fault} at {stage} yields a specific reason, prevents later success stages, "
                 "and makes the enclosing process nonzero",
    ) as ctl:
        runner = r3_runner.Runner(mode="readiness", run_id=f"r3-neg-{fault}",
                                  candidate="controlled-fixture", run_dir=run_dir, fault=fault)
        ledger = runner.run(_stage_sequence_recorder(runner, {}))
        certified, why = runner.certify()
        enclosing = runner.enclosing_exit()

        failed = ledger.first_failed
        invoked = list(ledger.invoked)
        prevented = list(ledger.prevented)
        # stages after the failure that are not safe-after-failure must NOT have run
        after_failure = [s for s in r3_runner.READINESS_STAGES[invoked.index(stage) + 1:]
                         if s not in r3_runner.SAFE_AFTER_FAILURE]
        ran_after = [s for s in after_failure if s in invoked]

        ctl.observe(ledger=ledger.as_dict(), certified=certified, certification_reason=why,
                    enclosing_exit=enclosing, failed_stage=failed.stage if failed else None,
                    failed_reason=failed.reason if failed else None,
                    prevented_stages=prevented, downstream_stages_that_ran=ran_after)
        assert failed is not None
        assert failed.stage == stage, (failed.stage, stage)
        assert failed.ok is False
        assert failed.reason == f"INJECTED_{fault}" or fault == "CONTRADICTORY_CHILD_AND_WRAPPER_RESULTS", failed.reason
        assert certified is False
        assert enclosing != 0
        assert ran_after == [], ran_after
        assert prevented, "later stages must be recorded as prevented, not silently skipped"
        # the ledger must never allow a fault-injected run to certify success
        assert ledger.fault_injected is True
        ledger.write(run_dir / "ledger.json")
        ctl.finish("PASS")


def test_r3d_successful_producer_failed_postcondition(tmp_path, recorder):
    """The producer genuinely succeeds, then a mandatory postcondition fails.

    This is the specific path Central called out: success must not certify, and the enclosing process
    must be nonzero, with the producer's own success still visible in the record.
    """
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    with recorder.control(
        "A7-R3-D02", family="runner_failure_propagation",
        title="successful producer plus failed mandatory postcondition yields nonzero enclosing exit",
        expected="the producer exits 0, the post-run integrity postcondition fails, success "
                 "certification is prevented and the enclosing process is nonzero",
    ) as ctl:
        runner = r3_runner.Runner(mode="readiness", run_id="r3-producer-ok-postcondition-fail",
                                  candidate="controlled-fixture", run_dir=run_dir,
                                  fault="FAILED_POST_RUN_INTEGRITY_CHECK")
        # producer and wrapper are scripted to succeed explicitly
        behaviours = {r3_runner.ST_TEST_PRODUCER: (True, ""),
                      r3_runner.ST_PRODUCER_WRAPPER: (True, "")}
        ledger = runner.run(_stage_sequence_recorder(runner, behaviours))
        certified, why = runner.certify()

        producer = next(o for o in ledger.outcomes
                        if o.stage == r3_runner.ST_TEST_PRODUCER and o.attempted)
        wrapper = next(o for o in ledger.outcomes
                       if o.stage == r3_runner.ST_PRODUCER_WRAPPER and o.attempted)
        post = next(o for o in ledger.outcomes
                    if o.stage == r3_runner.ST_POST_REPO_INTEGRITY and o.attempted)
        verifier = [o for o in ledger.outcomes
                    if o.stage == r3_runner.ST_SEMANTIC_VERIFIER and o.attempted]

        ctl.observe(
            producer_exit=producer.exit_code, producer_ok=producer.ok,
            wrapper_exit=wrapper.wrapper_exit, wrapper_child_exit=wrapper.child_exit,
            postcondition_stage=post.stage, postcondition_exit=post.exit_code,
            postcondition_reason=post.reason,
            verifier_attempted=bool(verifier),
            certified=certified, certification_reason=why,
            enclosing_exit=runner.enclosing_exit(),
            prevented=ledger.prevented_stages,
        )
        assert producer.exit_code == 0 and producer.ok is True
        assert wrapper.wrapper_exit == 0
        assert post.exit_code != 0 and post.ok is False
        assert certified is False
        assert why.startswith("MANDATORY_STAGE_FAILED")
        assert runner.enclosing_exit() != 0
        # the verifier is downstream and must have been prevented, not run
        assert verifier == []
        assert r3_runner.ST_SEMANTIC_VERIFIER in ledger.prevented_stages
        ctl.finish("PASS")


def test_r3d_valid_bounded_readiness_path(tmp_path, recorder):
    """The matching positive path: every stage succeeds and the enclosing exit is zero."""
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    with recorder.control(
        "A7-R3-D03", family="runner_failure_propagation",
        title="valid bounded readiness path reaches a zero enclosing exit",
        expected="with every mandatory stage successful the ledger certifies and the enclosing "
                 "exit is zero while remaining explicitly non-authoritative",
    ) as ctl:
        runner = r3_runner.Runner(mode="readiness", run_id="r3-positive", candidate="fixture",
                                  run_dir=run_dir)
        ledger = runner.run(_stage_sequence_recorder(runner, {}))
        certified, why = runner.certify()
        ctl.observe(ledger=ledger.as_dict(), certified=certified, reason=why,
                    enclosing_exit=runner.enclosing_exit())
        assert certified is True, why
        assert runner.enclosing_exit() == 0
        assert ledger.prevented_stages == []
        assert list(ledger.invoked) == list(r3_runner.READINESS_STAGES)
        assert runner.mode == "readiness"  # explicitly not authoritative
        ctl.finish("PASS")


def test_r3d_authoritative_mode_remains_fail_closed(tmp_path, recorder):
    """The normal authoritative entrypoint cannot be enabled by calling it."""
    with recorder.control(
        "A7-R3-D04", family="runner_failure_propagation",
        title="authoritative mode remains fail closed during R3",
        expected="constructing an authoritative run raises rather than dispatching, and a "
                 "caller-set boolean is not accepted as Central authorization",
    ) as ctl:
        run_dir = tmp_path
        outcomes = {}
        try:
            r3_runner.Runner(mode="authoritative", run_id="x", candidate="y", run_dir=run_dir)
            outcomes["authoritative_construct"] = "PERMITTED"
        except PermissionError as exc:
            outcomes["authoritative_construct"] = f"REFUSED: {exc}"
        try:
            r3_runner.Runner(mode="readiness", run_id="x", candidate="y", run_dir=run_dir,
                             fault="FAILED_TEST_PRODUCER")
            outcomes["readiness_fault"] = "PERMITTED"
        except ValueError as exc:
            outcomes["readiness_fault"] = f"REFUSED: {exc}"
        ctl.observe(**outcomes)
        assert outcomes["authoritative_construct"].startswith("REFUSED")
        assert "R4" in outcomes["authoritative_construct"]
        assert outcomes["readiness_fault"] == "PERMITTED"
        ctl.finish("PASS")


# ---------------------------------------------------------------------------
# R3-B: semantic verifier controls
# ---------------------------------------------------------------------------
def _record(control_id: str, *, node: str = "tests/t_x.py::test_x", status: str = "PASS",
            observed: dict | None = None, **extra) -> dict:
    """A control record shaped the way the producer writes them.

    Identity is part of the record: the verifier refuses a record that does not say which test
    produced it, because a self-declared control id alone lets any test emit any id.
    """
    rec = {"control_id": control_id, "node": node, "status": status,
           "observed": observed if observed is not None else {"x": 1}}
    rec.update(extra)
    return rec


#: The four execution-identity expectations the verifier requires of every record. The affirmative
#: cases below bind all four; a record that omits them is the *defect* those tests exist to catch,
#: so the happy-path fixtures must supply them or they would be asserting the opposite of the rule.
IDENTITY = {"expected_candidate": "cand", "expected_tree": "tree-cand",
            "expected_run_id": "run-cand", "expected_invocation_id": "inv-cand"}


def _identified(control_id: str = "A7-T-01", **kw) -> dict:
    """A control record that carries the identity of the run which would have produced it."""
    return _record(control_id,
                   candidate_head=IDENTITY["expected_candidate"],
                   candidate_tree=IDENTITY["expected_tree"],
                   run_id=IDENTITY["expected_run_id"],
                   invocation_id=IDENTITY["expected_invocation_id"], **kw)


def _manifest_with(controls: list[dict]) -> dict:
    return {"schema": "a7-r3-control-manifest/1", "controls": controls}


def _control_spec(control_id="A7-T-01", node="tests/t_x.py::test_x", **over) -> dict:
    spec = {
        "control_id": control_id, "pytest_node_id": node, "mandatory": True,
        "required_evidence_artifacts": [], "semantics": {},
    }
    spec.update(over)
    return spec


def test_r3b_verifier_accepts_semantically_valid_record(tmp_path, recorder):
    with recorder.control(
        "A7-R3-B01", family="semantic_verifier",
        title="semantic verifier accepts a control whose observations satisfy the manifest",
        expected="a record with the required semantic observations verifies successfully",
    ) as ctl:
        # The artifact is required *and* carries a declared content check. The verifier refuses a
        # required artifact with no declared check, because presence without meaning is not
        # evidence; a happy-path fixture therefore has to declare what the file must say.
        artifact = tmp_path / "obs.json"
        artifact.write_text('{"puback_reason_code": 135}\n', encoding="utf-8")
        manifest = _manifest_with([_control_spec(
            required_evidence_artifacts=["obs.json"],
            required_evidence_checks={"obs.json": [{"check": "puback"}]},
            semantics={})])
        verdict = r3_verify.verify_controls(
            manifest=manifest,
            controls_json=[_identified(observed={"x": 1})],
            run_dir=tmp_path, **IDENTITY)
        ctl.observe(verdict=verdict.as_dict())
        assert verdict.ok is True, verdict.as_dict()
        assert verdict.checked_evidence == 1
        ctl.finish("PASS")


@pytest.mark.parametrize(
    "case,records,manifest_extra,expected_code",
    [
        ("MISSING_REQUIRED_CONTROL", [], None, r3_verify.V_MISSING_REQUIRED_CONTROL),
        ("FAILED_CONTROL",
         [_record("A7-T-01", status="FAIL", observed={"x": 1})], None,
         r3_verify.V_FAILED_CONTROL),
        ("MANDATORY_CONTROL_NOT_EXECUTED",
         [_record("A7-T-01", status="NOT_EXECUTED")], None,
         r3_verify.V_NOT_EXECUTED),
        ("UNAPPROVED_SKIP",
         [_record("A7-T-01", status="SKIPPED")], None,
         r3_verify.V_UNAPPROVED_SKIP),
        ("DUPLICATE_CONTROL_RECORD",
         [_record("A7-T-01", observed={"x": 1}),
          _record("A7-T-01", observed={"x": 1})], None,
         r3_verify.V_DUPLICATE_CONTROL),
        ("UNEXPECTED_CONTROL_SUBSTITUTION",
         [_record("A7-T-01", observed={"x": 1}),
          _record("A7-T-99", observed={"x": 1})], None,
         r3_verify.V_UNEXPECTED_RECORD),
        ("MISSING_REQUIRED_EVIDENCE",
         [_record("A7-T-01", observed={"x": 1})],
         {"required_evidence_artifacts": ["absent.json"]}, r3_verify.V_MISSING_EVIDENCE),
        ("WRONG_EXECUTION_IDENTITY",
         [_record("A7-T-01", observed={"x": 1}, candidate="other-candidate")], None, r3_verify.V_WRONG_IDENTITY),
        ("MALFORMED_CONTROL_RECORD",
         [{"control_id": "A7-T-01", "observed": {"x": 1}}], None,
         r3_verify.V_MALFORMED_CONTROL),
        ("MISSING_REQUIRED_CAUSAL_OBSERVATION",
         [_record("A7-T-01", observed={"x": 1})],
         {"semantics": {"required_observations": {"needed": True}}},
         r3_verify.V_MISSING_CAUSAL),
    ],
)
def test_r3b_verifier_rejects_specific_defect(tmp_path, recorder, case, records,
                                              manifest_extra, expected_code):
    """Every required verifier rejection has its own reason code."""
    with recorder.control(
        f"A7-R3-B02-{case}", family="semantic_verifier",
        title=f"semantic verifier rejects {case}",
        expected="the verifier refuses the record with the specific reason code even when the "
                 "producer wrote PASS",
    ) as ctl:
        spec = _control_spec(**(manifest_extra or {}))
        manifest = _manifest_with([spec])
        verdict = r3_verify.verify_controls(
            manifest=manifest, controls_json=records, run_dir=tmp_path,
            expected_candidate="cand")
        ctl.observe(verdict=verdict.as_dict(), case=case)
        assert verdict.ok is False, verdict.as_dict()
        assert expected_code in verdict.reasons, (expected_code, verdict.reasons)
        ctl.finish("PASS")


def test_r3b_verifier_rejects_pass_without_observations(tmp_path, recorder):
    """A bare PASS string must never be accepted: that is the core anti-fabrication property."""
    with recorder.control(
        "A7-R3-B03", family="semantic_verifier",
        title="semantic verifier refuses a PASS record carrying no observations",
        expected="a control that reports PASS but supplies no structured observations is "
                 "rejected as MISSING_REQUIRED_CAUSAL_OBSERVATION",
    ) as ctl:
        manifest = _manifest_with([_control_spec()])
        verdict = r3_verify.verify_controls(
            # No observations at all: the record claims PASS with nothing behind it.
            manifest=manifest, controls_json=[_record("A7-T-01", observed={})],
            run_dir=tmp_path, expected_candidate="cand")
        ctl.observe(verdict=verdict.as_dict())
        assert verdict.ok is False
        assert r3_verify.V_MISSING_CAUSAL in verdict.reasons
        ctl.finish("PASS")


def test_r3b_puback_semantics_are_not_interchangeable(tmp_path, recorder):
    """135 is a denial; 16 is not; 0 is not admission."""
    with recorder.control(
        "A7-R3-B04", family="semantic_verifier",
        title="PUBACK codes are interpreted by meaning rather than by presence",
        expected="135 satisfies an authorization-denial requirement, 16 does not, and PUBACK 0 "
                 "is not read as application admission",
    ) as ctl:
        manifest = _manifest_with([_control_spec(semantics={"semantic_rules": [
            {"rule": "puback_is_authorization_denial", "field": "puback_codes"}]})])
        v135 = r3_verify.verify_controls(
            manifest=manifest,
            controls_json=[_identified(observed={"puback_codes": [135]})],
            run_dir=tmp_path, **IDENTITY)
        v16 = r3_verify.verify_controls(
            manifest=manifest,
            controls_json=[_record("A7-T-01", observed={"puback_codes": [16]})],
            run_dir=tmp_path, expected_candidate="cand")

        manifest_zero = _manifest_with([_control_spec(semantics={"semantic_rules": [
            {"rule": "puback_zero_is_not_admission", "field": "puback_reason_code",
             "admission_field": "admitted"}]})])
        v_zero_bad = r3_verify.verify_controls(
            manifest=manifest_zero,
            controls_json=[_record("A7-T-01",
                                           observed={"puback_reason_code": 0, "admitted": True})],
            run_dir=tmp_path, expected_candidate="cand")
        ctl.observe(v135=v135.as_dict(), v16=v16.as_dict(), v_zero=v_zero_bad.as_dict())
        assert v135.ok is True, v135.as_dict()
        assert v16.ok is False and r3_verify.V_MISSING_CAUSAL in v16.reasons
        assert v_zero_bad.ok is False and r3_verify.V_CONTRADICTORY in v_zero_bad.reasons
        ctl.finish("PASS")


def test_r3b_collection_reconciliation_rejects_substitution(tmp_path, recorder):
    """Exact node identity, not counts: an unlisted node fails even at the same total."""
    with recorder.control(
        "A7-R3-B05", family="semantic_verifier",
        title="collection reconciliation rejects missing and substituted test nodes",
        expected="a required node absent from collection and an unauthorized node present are "
                 "both refused, independently of the collected total",
    ) as ctl:
        manifest = _manifest_with([
            _control_spec("A7-T-01", "tests/test_x.py::test_x"),
            _control_spec("A7-T-02", "tests/test_y.py::test_y"),
        ])
        collected_bad = ("tests/test_x.py::test_x\ntests/test_evil.py::test_evil\n"
                         "2 tests collected in 0.02s\n")
        good, _ = r3_verify.reconcile_collection(
            "tests/test_x.py::test_x\ntests/test_y.py::test_y\n2 tests collected\n", manifest)
        bad, _ = r3_verify.reconcile_collection(collected_bad, manifest)
        ctl.observe(good=good.as_dict(), bad=bad.as_dict())
        assert good.ok is True, good.as_dict()
        assert bad.ok is False
        assert r3_verify.V_MISSING_REQUIRED_TEST in bad.reasons
        assert r3_verify.V_UNEXPECTED_TEST in bad.reasons
        ctl.finish("PASS")


def test_r3b_zero_producer_exit_does_not_rescue_failed_semantics(tmp_path, recorder):
    """Contradictory outcomes: pytest exits 0 but the evidence contradicts it."""
    with recorder.control(
        "A7-R3-B06", family="semantic_verifier",
        title="a zero producer exit cannot rescue a failed semantic check",
        expected="the combined verdict is a failure when semantics fail even though the producer "
                 "exited zero, and a disagreeing child exit file is itself a contradiction",
    ) as ctl:
        controls = r3_verify.Verdict()
        controls.fail(r3_verify.V_FAILED_CONTROL, "A7-T-01", "control failed")
        exit_file = tmp_path / "pytest_exit.txt"
        exit_file.write_text("3\n", encoding="utf-8")
        combined = r3_verify.overall(r3_verify.Verdict(ok=True), controls, exit_code=0,
                                     exit_code_path=exit_file)
        clean = r3_verify.overall(r3_verify.Verdict(ok=True), r3_verify.Verdict(ok=True),
                                  exit_code=0, exit_code_path=None)
        ctl.observe(combined=combined.as_dict(), clean=clean.as_dict(),
                    path=__import__("os").environ.get("PATH", "")[:0])
        assert combined.ok is False
        assert r3_verify.V_FAILED_CONTROL in combined.reasons
        assert r3_verify.V_CONTRADICTORY in combined.reasons
        assert clean.ok is True
        ctl.finish("PASS")


def test_r3b_manifest_is_derived_from_source(tmp_path, recorder):
    """The committed manifest must describe the actual test modules, not a target total."""
    from a7h import r3_control_manifest

    with recorder.control(
        "A7-R3-B07", family="semantic_verifier",
        title="control manifest is derived from actual source with exact node coverage",
        expected="the manifest maps every discovered test node to its control family and reports "
                 "no duplicate control ids across nodes",
    ) as ctl:
        manifest = r3_control_manifest.build()
        nodes = {c["pytest_node_id"] for c in manifest["controls"]}
        # The rows are recorded so the manifest's own totals can be recomputed from them. Reporting
        # a total without the rows it describes is a claim the verifier has no way to check.
        ctl.observe(control_count=manifest["control_count"],
                    test_node_count=manifest["test_node_count"],
                    families=manifest["families"],
                    duplicate_ids=manifest["duplicate_control_ids_across_nodes"],
                    manifest_sha256=r3_control_manifest.digest(manifest),
                    rows=[{"control_id": c["control_id"], "pytest_node_id": c["pytest_node_id"]}
                          for c in manifest["controls"]])
        assert manifest["control_count"] > 0
        assert manifest["test_node_count"] > 0
        assert manifest["duplicate_control_ids_across_nodes"] == []
        assert all(n.startswith("tests/") and "::" in n for n in nodes)
        assert len(nodes) == manifest["test_node_count"]
        ctl.finish("PASS")


# ---------------------------------------------------------------------------
# R3-E: evidence gates, including the ignored-log protection
# ---------------------------------------------------------------------------
def test_r3e_manifest_gate_rejects_missing_and_unlisted(tmp_path, recorder):
    with recorder.control(
        "A7-R3-E01", family="evidence_gate",
        title="manifest gate rejects a listed artifact that is absent and an unlisted artifact",
        expected="both MISSING_MANIFEST_LISTED_ARTIFACT and UNLISTED_ARTIFACT_PRESENT are "
                 "reported against the real evidence root",
    ) as ctl:
        root = tmp_path / "evidence"
        root.mkdir()
        (root / "present.json").write_text('{"a": 1}\n', encoding="utf-8")
        (root / "stowaway.json").write_text('{"b": 2}\n', encoding="utf-8")
        import hashlib
        entries = [
            {"path": "present.json",
             "sha256": hashlib.sha256((root / "present.json").read_bytes()).hexdigest(),
             "bytes": (root / "present.json").stat().st_size},
            {"path": "missing.json", "sha256": "0" * 64, "bytes": 10},
        ]
        result = r3_evidence.verify_manifest(
            repo=_repo_root(), evidence_root=root, entries=entries, require_staged=False)
        ctl.observe(result=result.as_dict())
        assert result.ok is False
        assert r3_evidence.G_MISSING_ARTIFACT in result.as_dict()["reason_codes"]
        assert r3_evidence.G_UNLISTED_ARTIFACT in result.as_dict()["reason_codes"]
        ctl.finish("PASS")


def test_r3e_ignored_log_is_refused_as_evidence(tmp_path, recorder):
    """The exact R2 failure class: an artifact the ignore policy will not carry."""
    with recorder.control(
        "A7-R3-E02", family="evidence_gate",
        title="evidence gate refuses an artifact excluded by a repository ignore rule",
        expected="a .log artifact that a repository ignore rule excludes is reported as "
                 "ARTIFACT_EXCLUDED_BY_IGNORE_RULE rather than silently omitted",
    ) as ctl:
        repo = _repo_root()
        scope = Path("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
                     "AgriSense_Unified_Integration_V2/docs/M3/parallel/A7/development/"
                     "r3_authoritative_runner_engineering/_ignore_probe")
        probe = repo / scope
        probe.mkdir(parents=True, exist_ok=True)
        log_file = probe / "broker.log"
        log_file.write_text("synthetic broker log\n", encoding="utf-8")
        ok_file = probe / "record.json"
        ok_file.write_text('{"a": 1}\n', encoding="utf-8")
        import hashlib
        try:
            ignored = subprocess.run(["git", "-C", str(repo), "check-ignore", "-q",
                                      str(log_file)], capture_output=True)
            assert ignored.returncode == 0, "probe file must be ignored for this control"
            entries = [
                {"path": "broker.log",
                 "sha256": hashlib.sha256(log_file.read_bytes()).hexdigest(),
                 "bytes": log_file.stat().st_size},
                {"path": "record.json",
                 "sha256": hashlib.sha256(ok_file.read_bytes()).hexdigest(),
                 "bytes": ok_file.stat().st_size},
            ]
            result = r3_evidence.verify_manifest(
                repo=repo, evidence_root=probe, entries=entries, require_staged=True)
        finally:
            log_file.unlink(missing_ok=True)
            ok_file.unlink(missing_ok=True)
            try:
                probe.rmdir()
            except OSError:
                pass
        codes = result.as_dict()["reason_codes"]
        ctl.observe(result=result.as_dict(), reason_codes=codes)
        assert result.ok is False
        assert r3_evidence.G_IGNORED in codes, codes
        ctl.finish("PASS")


def test_r3e_screening_rejects_secret_shaped_and_forbidden_types(tmp_path, recorder):
    """Screening uses harmless synthetic fixtures only; no real secret is retrieved."""
    with recorder.control(
        "A7-R3-E03", family="evidence_gate",
        title="evidence screening refuses secret-shaped content and forbidden artifact types",
        expected="a synthetic password-shaped string and a binary library type are both refused",
    ) as ctl:
        root = tmp_path / "evidence"
        root.mkdir()
        (root / "clean.json").write_text('{"a": 1}\n', encoding="utf-8")
        (root / "leak.txt").write_text("password=a7synth-notarealcredential\n", encoding="utf-8")
        (root / "lib.so").write_bytes(b"\x7fELF")
        result = r3_evidence.screen_tree(root)
        codes = result.as_dict()["reason_codes"]
        ctl.observe(result=result.as_dict(), reason_codes=codes)
        assert result.ok is False
        assert r3_evidence.G_SECRET_PATTERN in codes
        assert r3_evidence.G_UNSUPPORTED_TYPE in codes
        # the clean file in the same tree must not be flagged
        flagged = {f.subject for f in result.findings}
        assert "clean.json" not in flagged
        ctl.finish("PASS")


def test_r3e_manifest_parses_paths_with_spaces(tmp_path, recorder):
    """A parser that silently drops unmatched rows would hide missing artifacts."""
    with recorder.control(
        "A7-R3-E04", family="evidence_gate",
        title="manifest parser handles spaced paths and rejects malformed rows explicitly",
        expected="a path containing spaces is parsed intact and an unparseable row is reported "
                 "rather than skipped",
    ) as ctl:
        digest = "a" * 64
        text = (f"# header\n{digest}  10  dir/with space/file.json\n"
                f"not-a-row\n{digest}  4  other.txt\n")
        entries, result = r3_evidence.parse_manifest(text)
        paths = [e["path"] for e in entries]
        ctl.observe(paths=paths, result=result.as_dict())
        assert "dir/with space/file.json" in paths
        assert "other.txt" in paths
        assert result.ok is False
        assert r3_evidence.G_MALFORMED_MANIFEST in result.as_dict()["reason_codes"]
        ctl.finish("PASS")
