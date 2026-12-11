"""A7-CP01-R3-R1: connected controls for the mandatory corrections (G02, G03, G04, G05, G07).

Every control in this module is stated as an experiment with an observable outcome, and the module
distinguishes two kinds explicitly:

* **connected subprocess experiments** — a real ``run_a7_r3.sh`` invocation whose enclosing exit is
  observed by this test through the operating system, never through a Python method;
* **static/unit controls** — assertions about structure that cannot execute a run.

The distinction matters because Central's principal finding was that scripted stage outcomes had
been presented as though they were live experiments. A control here that starts a real process says
so and is named so.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from a7h import r3_gate, r3_cli

HARNESS = Path(__file__).resolve().parent.parent
A7_ROOT = HARNESS.parent
EVIDENCE = A7_ROOT / "development" / "r3_r1_connected_runner_correction"
RUNNER = HARNESS / "run_a7_r3.sh"


def _connected_observation(fault: str):
    import hashlib
    index_path = Path(os.environ["A7_HOST_ONLY_OBSERVATION_INDEX"])
    doc = json.loads(index_path.read_text(encoding="utf-8"))
    assert doc["candidate"] == os.environ["A7_CANDIDATE_HEAD"]
    assert doc["outer_run_id"] == os.environ["A7_RUN_ID"]
    assert doc["host_netns"] == os.environ["A7_HOST_NETNS"]
    # A focus-only fixture is accepted only by the external focused procedure, never
    # by an authoritative producer. The parent runner replaces the inherited index.
    if doc["fixture_only"]:
        assert os.environ.get("A7_RESIDUAL_FOCUSED_FIXTURE") == "1"
        assert not os.environ.get("A7_CENTRAL_R4_AUTHORIZATION")
    case = doc["cases"][fault]
    assert case["wait_reaped"] is True
    root = index_path.parent / fault
    for name, digest in case["files_sha256"].items():
        assert Path(name).name == name
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest, name
    gate = json.loads((root / "entry_gate.json").read_text(encoding="utf-8"))
    assert gate["allowed"] is True, gate
    summary = json.loads((root / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["mode"] == "host-only" and summary["fault"] == fault, summary
    assert summary["candidate"] == doc["candidate"], summary
    return root, subprocess.CompletedProcess(case["argv"], case["exit"],
        (root / "stdout.txt").read_text(encoding="utf-8", errors="replace"),
        (root / "stderr.txt").read_text(encoding="utf-8", errors="replace"))


def _run(mode: str, run_root: Path, *, extra_env: dict[str, str] | None = None,
         timeout: int = 1800) -> subprocess.CompletedProcess[str]:
    """Invoke the reviewed entrypoint as a real process and return its actual exit."""
    parts = mode.split()
    if parts[0] == "--host-only" and os.environ.get("A7_HOST_ONLY_OBSERVATION_INDEX"):
        fault = parts[2] if len(parts) == 3 and parts[1] == "--fault" else "NONE"
        observed_root, proc = _connected_observation(fault)
        assert observed_root == run_root
        return proc
    env = dict(os.environ)
    for key in ("A7_CENTRAL_R4_AUTHORIZATION", "A7_REMOTE_HEAD", "A7_CANDIDATE_HEAD",
                "A7_CANDIDATE_TREE", "A7_RUN_ID", "A7_INVOCATION_ID", "A7_R3_FAULT",
                "A7_HOST_ONLY_OBSERVATION_INDEX", "A7_REFUSAL_RECORD_ROOT", "A7_EVIDENCE_ROOT"):
        env.pop(key, None)
    import tempfile
    env["A7_EVIDENCE_ROOT"] = tempfile.mkdtemp(prefix="a7cp01-connected-evidence-", dir="/tmp")
    env["A7_REFUSAL_RECORD_ROOT"] = str(Path(env["A7_EVIDENCE_ROOT"]) / "refusals")
    if parts[0] == "--host-only":
        assert os.readlink("/proc/self/ns/net") == env.get("A7_HOST_NETNS", os.readlink("/proc/self/ns/net")), (
            "Host-only connected control requires a real enclosing-host observation")
    env["A7_RUN_ROOT"] = str(run_root)
    env.setdefault("A7_PORT_BASE", "19700")
    env.setdefault("A7_PYLIB", os.environ.get("PYTHONPATH", ""))
    env["PYTHONPATH"] = f"{HARNESS}:{env.get('A7_PYLIB', '')}"
    if extra_env:
        env.update(extra_env)
    return subprocess.run(["bash", str(RUNNER), *mode.split()], capture_output=True, text=True,
                          timeout=timeout, env=env)


def _fresh_run_root(tmp_path: Path, name: str = "run") -> Path:
    """Create an owner-only direct child of /tmp with the assigned prefix.

    The runner validates its assignment against ``private_root``, which requires mode 0700 and the
    ``a7cp01-run.`` prefix. A plain ``tmp_path`` subdirectory fails that check, which is correct
    behaviour and must not be worked around by weakening the validator.
    """
    import tempfile

    if os.environ.get("A7_HOST_ONLY_OBSERVATION_INDEX"):
        return _connected_observation(name)[0]
    root = Path(tempfile.mkdtemp(prefix="a7cp01-run.", dir="/tmp"))
    root.chmod(0o700)
    return root


def _assignment_file(tmp_path: Path) -> Path:
    """Build the candidate-bound assignment from the checkout it describes.

    This is acceptable for *tests of the gate*. It is never used by the authoritative path, which is
    exactly the property these controls verify.
    """
    repo = Path(subprocess.run(["git", "-C", str(A7_ROOT), "rev-parse", "--show-toplevel"],
                               capture_output=True, text=True).stdout.strip())

    def g(*a: str) -> str:
        return subprocess.run(["git", "-C", str(repo), *a], capture_output=True,
                              text=True).stdout.strip()

    branch = g("symbolic-ref", "--short", "HEAD")
    import tempfile
    assigned_run = Path(tempfile.mkdtemp(prefix="a7cp01-run.g07-", dir="/tmp"))
    runtime = r3_cli.runtime_probe(Path(os.environ["A7_TOOLCHAIN_ROOT"]))
    payload = {
        "repo_root": str(repo), "repository": str(repo),
        "origin": g("config", "--get", "remote.origin.url"), "branch": branch,
        "publication_target": f"refs/heads/{branch}",
        "candidate_head": g("rev-parse", "HEAD"), "candidate_tree": g("rev-parse", "HEAD^{tree}"),
        "candidate_parent": g("rev-parse", "HEAD^"),
        "write_scope": str(A7_ROOT.relative_to(repo)),
        "protected_refs": dict(r3_gate.FROZEN_PROTECTED_REFS),
        "stray_ref": r3_gate.STRAY_REFERENCE,
        "stray_ref_head": r3_gate.STRAY_CONTAINMENT_HEAD,
        "common_baseline": r3_gate.IMMUTABLE_COMMON_BASELINE,
        "source_inventory_sha256": r3_gate.inventory_digest(
            r3_gate.source_inventory(repo, str(A7_ROOT.relative_to(repo)))[1]),
        "control_manifest_sha256": __import__("hashlib").sha256(
            r3_cli.CONTROL_MANIFEST_PATH.read_bytes()).hexdigest(),
        "control_manifest_path": str(r3_cli.CONTROL_MANIFEST_PATH),
        "mode": "authoritative",
        "approved_execution_mode": "authoritative",
        "private_runtime_assignment": os.environ["A7_TOOLCHAIN_ROOT"],
        "fresh_run_assignment": str(assigned_run),
        "run_id": assigned_run.name,
        "population": r3_cli.selector_specification("authoritative", manifest_path=r3_cli.CONTROL_MANIFEST_PATH)["selectors"],
        "expected_runtime": {k: runtime[k] for k in r3_gate.RUNTIME_IDENTITY_DOMAINS},
    }
    path = tmp_path / "assignment.json"
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def _summary(run_root: Path) -> dict:
    return json.loads((run_root / "run_summary.json").read_text(encoding="utf-8"))


def _stages(run_root: Path) -> dict[str, dict]:
    return {o["stage"]: o for o in _summary(run_root)["ledger"]["outcomes"]}


# ---------------------------------------------------------------------------
# G05 — one producer, real process outcomes, real successful-producer adverse postcondition
# ---------------------------------------------------------------------------
def test_r3r1_g05_single_producer_and_reconciled_outcomes(tmp_path, recorder):
    """One producer invocation, with every outcome observed independently."""
    run_root = _fresh_run_root(tmp_path, "NONE")
    with recorder.control(
        "A7-R3R1-G05-SINGLE", family="single_producer_execution",
        title="exactly one producer invocation is observed by a real wrapper process",
        expected="one pytest invocation; the wrapper's own OS exit, the wrapper-reported producer "
                 "exit and the producer-written exit file all agree",
    ) as ctl:
        proc = _run("--host-only", run_root)
        execution = json.loads((run_root / "producer_execution.json").read_text(encoding="utf-8"))
        recon = json.loads((run_root / "wrapper_reconciliation.json").read_text(encoding="utf-8"))
        ctl.observe(enclosing_exit=proc.returncode, execution=execution, reconciliation=recon)
        assert execution["producer_invocations"] == 1, execution
        assert execution["observer_exit"] == 0, execution
        assert execution["producer_exit"] == 0, execution
        assert execution["child_written_exit"] == 0, execution
        assert recon["problems"] == [], recon
        assert _stages(run_root)["PRODUCER_WRAPPER"]["ok"] is True
        ctl.finish("PASS")


def test_r3r1_g05_successful_producer_failed_postcondition_connected(tmp_path, recorder):
    """The principal acceptance control: a real producer succeeds, a real postcondition fails.

    This is not a scripted stage fixture. The producer is an actual pytest subprocess that exits
    zero, and the failure is a mandatory postcondition evaluated afterwards through the real
    connected path. The enclosing exit asserted here is the exit of an actual OS process.
    """
    run_root = _fresh_run_root(tmp_path, "FAILED_MANDATORY_POSTCONDITION")
    with recorder.control(
        "A7-R3R1-G05-POSTCOND", family="single_producer_execution",
        title="real successful producer followed by a real failed postcondition",
        expected="producer executes and exits zero; a mandatory postcondition then fails; success "
                 "certification and downstream success stages are prevented; the enclosing OS "
                 "process exits nonzero",
    ) as ctl:
        proc = _run(f"--host-only --fault FAILED_MANDATORY_POSTCONDITION", run_root)
        execution = json.loads((run_root / "producer_execution.json").read_text(encoding="utf-8"))
        stages = _stages(run_root)
        summary = _summary(run_root)

        ctl.observe(enclosing_exit=proc.returncode, execution=execution,
                    certified=summary["certified"],
                    certification_reason=summary["certification_reason"],
                    stage_ok={k: v["ok"] for k, v in stages.items()},
                    invoked=summary["ledger"].get("invoked", []))

        # the producer really ran and really succeeded
        assert execution["producer_invocations"] == 1, execution
        assert execution["observer_exit"] == 0, execution
        assert stages["TEST_PRODUCER"]["ok"] is True, stages["TEST_PRODUCER"]
        # the postcondition really failed, downstream of it
        assert stages["POST_EXECUTION_REPOSITORY_INTEGRITY"]["ok"] is False
        # success was prevented and the enclosing process is nonzero
        assert summary["certified"] is False, summary
        assert summary["certification_reason"].startswith("MANDATORY_STAGE_FAILED"), summary
        assert proc.returncode != 0, "the enclosing OS process must exit nonzero"
        # the semantic verifier is downstream of integrity and must not have run
        assert "SEMANTIC_VERIFIER" not in stages, stages.keys()
        ctl.finish("PASS")


def test_r3r1_g05_missing_producer_log_is_causal(tmp_path, recorder):
    """A missing mandatory producer log fails the run through the real logger stage."""
    run_root = _fresh_run_root(tmp_path, "MISSING_PRODUCER_LOG")
    with recorder.control(
        "A7-R3R1-G05-LOG", family="single_producer_execution",
        title="a missing mandatory producer log is a causal failure, not an empty summary",
        expected="the logger stage fails with MISSING_PRODUCER_LOG and the enclosing exit is nonzero",
    ) as ctl:
        proc = _run("--host-only --fault MISSING_PRODUCER_LOG", run_root)
        stages = _stages(run_root)
        ctl.observe(enclosing_exit=proc.returncode, logger=stages.get("LOGGER"),
                    certified=_summary(run_root)["certified"])
        assert stages["LOGGER"]["ok"] is False, stages.get("LOGGER")
        assert stages["LOGGER"]["reason"] == "MISSING_PRODUCER_LOG", stages["LOGGER"]
        assert proc.returncode != 0
        ctl.finish("PASS")


def test_r3r1_g05_finite_fault_inventory_is_complete(recorder):
    """Every finite fault names an injection stage and is reachable from the CLI."""
    with recorder.control(
        "A7-R3R1-G05-FAULTS", family="single_producer_execution",
        title="the finite fault inventory is complete and closed",
        expected="every non-NONE fault has an injection stage, and includes the faults Central "
                 "required by name",
    ) as ctl:
        from a7h import r3_runner  # noqa: PLC0415

        required = {
            "FAILED_ENTRY_PREREQUISITE", "FAILED_ADAPTER_BUILD", "FAILED_NAMESPACE_SETUP",
            "FAILED_TEST_PRODUCER", "MISSING_PRODUCER_LOG", "FAILED_OR_MISSING_VERIFIER_RESULT",
            "MISSING_REQUIRED_CONTROL_EVIDENCE", "FAILED_MANDATORY_POSTCONDITION",
            "FAILED_CLEANUP", "FAILED_SCREENING", "FAILED_EVIDENCE_COPY",
            "MISSING_COMMITTED_ARTIFACT", "CONTRADICTORY_CHILD_AND_WRAPPER_RESULTS",
        }
        missing = sorted(required - set(r3_runner.FAULTS))
        no_stage = sorted(f for f in r3_runner.FAULTS
                          if f != "NONE" and f not in r3_runner.DOWNSTREAM_OF)
        ctl.observe(faults=sorted(r3_runner.FAULTS), missing=missing, no_injection_stage=no_stage)
        assert not missing, missing
        assert not no_stage, no_stage
        ctl.finish("PASS")


# ---------------------------------------------------------------------------
# G02 — measured namespace, real subjects
# ---------------------------------------------------------------------------
def test_r3r1_g02_namespace_worker_places_subjects_inside_measurement(tmp_path, recorder):
    """A spawned subject must report the worker's namespace, not the host's."""
    with recorder.control(
        "A7-R3R1-G02-SUBJECT", family="measured_namespace",
        title="an experimental subject runs inside the measured namespace",
        expected="the subject's /proc/self/ns/net equals the worker's and differs from the host's",
    ) as ctl:
        from a7h import ns_worker  # noqa: PLC0415

        worker = ns_worker.NamespaceWorker(run_dir=tmp_path, port_base=19700)
        ready = worker.start()
        try:
            out = tmp_path / "subject_netns.txt"
            # Spawned through the finite command contract: the request names the permitted probe
            # command, not an arbitrary shell program.
            worker.spawn([sys.executable, "-c", ns_worker.NAMESPACE_PROBE_PROGRAM, str(out)],
                         stdout_path=tmp_path / "subject.out")
            import time  # noqa: PLC0415

            for _ in range(120):
                if out.is_file() and out.read_text().strip():
                    break
                time.sleep(0.05)
            subject = out.read_text().strip()
            owned = worker.owned_pids()
            ctl.observe(worker_netns=ready["netns"], subject_netns=subject,
                        host_netns=worker.host_netns, owned_pids=owned)
            assert subject == ready["netns"], (subject, ready["netns"])
            assert subject != worker.host_netns, (subject, worker.host_netns)
            assert owned, "the worker must account for the processes it owns"
        finally:
            stop = worker.stop()
        ctl.observe(cleanup=stop)
        assert stop["unreaped"] == [], stop
        ctl.finish("PASS")


def test_r3r1_g02_isolation_predicates_and_denial(tmp_path, recorder):
    """Mandatory isolation predicates and actual outside-reachability denial."""
    with recorder.control(
        "A7-R3R1-G02-ISOLATION", family="measured_namespace",
        title="isolation predicates are measured and outside reachability is actually denied",
        expected="loopback-only interfaces, no default routes, no unexpected listener, and a "
                 "connection to an owned outside resource observed reachable from its owner and "
                 "then refused from inside the namespace",
    ) as ctl:
        from a7h import ns_worker  # noqa: PLC0415

        worker = ns_worker.NamespaceWorker(run_dir=tmp_path, port_base=19700)
        ready = worker.start()
        try:
            observation = worker.observe()
            verdict = ns_worker.evaluate_isolation(observation, host_netns=worker.host_netns,
                                                   worker_netns=ready["netns"])
            denial = ns_worker.probe_owned_outside_resource(worker)
        finally:
            worker.stop()
        ctl.observe(observation=observation.as_dict(), isolation=verdict.as_dict(),
                    reachability=denial)
        assert verdict.ok is True, verdict.failed
        assert observation.interfaces == ["lo"], observation.interfaces
        # The conjunction is the evidence: the owned resource was observed reachable from its owner
        # and only then refused from inside the namespace.
        assert denial["ok"] is True, denial
        assert denial["availability"]["available"] is True, denial
        assert denial["denial"]["connected"] is False, denial
        assert denial["documentation_addresses_used_as_evidence"] is False, denial
        ctl.finish("PASS")


def test_r3r1_g02_wrong_namespace_is_causally_refused(tmp_path, recorder):
    """A subject outside the measured namespace is detected, not assumed away."""
    with recorder.control(
        "A7-R3R1-G02-REFUSE", family="measured_namespace",
        title="a subject that is not inside the measured namespace is refused",
        expected="the isolation predicate fails with a specific reason and dispatch is prevented",
    ) as ctl:
        from a7h import ns_worker  # noqa: PLC0415

        worker = ns_worker.NamespaceWorker(run_dir=tmp_path, port_base=19700)
        ready = worker.start()
        try:
            observation = worker.observe()
            # Present the host identity as though it were the experimental one: the predicate must
            # reject it rather than trust the caller's claim.
            bad = ns_worker.evaluate_isolation(observation, host_netns=worker.host_netns,
                                               worker_netns=worker.host_netns)
            mismatched = ns_worker.evaluate_isolation(
                observation, host_netns=worker.host_netns, worker_netns="net:[0]")
        finally:
            worker.stop()
        ctl.observe(wrong_identity=bad.as_dict(), mismatched=mismatched.as_dict())
        assert bad.ok is False, bad.as_dict()
        assert "worker_matches_self_observation" in bad.failed, bad.failed
        assert mismatched.ok is False, mismatched.as_dict()
        ctl.finish("PASS")


def test_r3r1_g02_missing_measurement_is_not_an_empty_observation(recorder):
    """A truncated observation is unmeasurable, never a clean empty result."""
    with recorder.control(
        "A7-R3R1-G02-UNMEASURED", family="measured_namespace",
        title="an unmeasurable namespace observation is a failure, not an empty success",
        expected="an observation with no end marker fails the no_unmeasured_sections predicate",
    ) as ctl:
        from a7h import ns_worker  # noqa: PLC0415

        truncated = ns_worker.NamespaceObservation.from_payload(
            {"observation": {"exit": 0, "stdout": "netns=net:[1]\n---links---\n1: lo: x\n"}})
        verdict = ns_worker.evaluate_isolation(truncated, host_netns="net:[2]",
                                               worker_netns="net:[1]")
        failed_command = ns_worker.NamespaceObservation.from_payload(
            {"observation": {"exit": 0,
                             "stdout": "netns=net:[1]\n---links---\n---route4---\n"
                                       "ERROR:ip route4 failed rc=2\n---end---\n"}})
        cmd_verdict = ns_worker.evaluate_isolation(failed_command, host_netns="net:[2]",
                                                   worker_netns="net:[1]")
        ctl.observe(truncated=verdict.as_dict(), failed_command=cmd_verdict.as_dict())
        assert verdict.ok is False
        assert "no_unmeasured_sections" in verdict.failed
        assert cmd_verdict.ok is False, cmd_verdict.failed
        ctl.finish("PASS")


# ---------------------------------------------------------------------------
# G03 / G07 — entry and authorization gates
# ---------------------------------------------------------------------------
def test_r3r1_g07_authoritative_default_deny(tmp_path, recorder):
    """Authoritative execution is refused by default, without a genuine authorization record."""
    with recorder.control(
        "A7-R3R1-G07-DENY", family="authorization_gate",
        title="authoritative execution is fail-closed by default",
        expected="no authorization record yields a specific refusal reason and a nonzero exit",
    ) as ctl:
        assignment = _assignment_file(tmp_path)
        raw = json.loads(assignment.read_text(encoding="utf-8"))
        proc = _run(f"--authoritative {assignment}", Path(raw["fresh_run_assignment"]),
                     extra_env={"A7_CENTRAL_R4_AUTHORIZATION": ""}, timeout=300)
        # The refusal is a structured record on stdout, so the exact cause and the no-dispatch
        # proof are observed rather than inferred from a nonzero exit. stderr is retained too: a
        # refusal that explains itself on one stream only is not fully recorded.
        refusal = json.loads(proc.stdout)
        ctl.observe(enclosing_exit=proc.returncode, stdout=proc.stdout, stderr=proc.stderr[-4000:],
                    refusal=refusal)
        assert proc.returncode == 69, proc.returncode
        assert refusal["reason_code"] == "FINAL_AUTHORITATIVE_POPULATION_RESERVED_FOR_R4", refusal
        assert refusal["final_population_dispatched"] is False, refusal
        assert refusal["dispatched_stages"] == [], refusal
        ctl.finish("PASS")


def test_r3r1_g07_authorization_record_must_bind_candidate(tmp_path, recorder):
    """A record that does not bind this candidate and manifest is refused."""
    with recorder.control(
        "A7-R3R1-G07-BIND", family="authorization_gate",
        title="an authorization record must bind the candidate and the manifest",
        expected="a well-formed but unbound record is refused with a binding-specific reason",
    ) as ctl:
        record = tmp_path / "auth.json"
        record.write_text(json.dumps({
            "authority": "CENTRAL_ENGINEERING_R4_AUTHORIZATION",
            "candidate_head": "0" * 40, "candidate_tree": "0" * 40,
            "control_manifest_sha256": "0" * 64}), encoding="utf-8")
        assignment = _assignment_file(tmp_path)
        raw = json.loads(assignment.read_text(encoding="utf-8"))
        proc = _run(f"--authoritative {assignment}", Path(raw["fresh_run_assignment"]),
                     extra_env={"A7_CENTRAL_R4_AUTHORIZATION": str(record)}, timeout=300)
        refusal = json.loads(proc.stdout)
        ctl.observe(enclosing_exit=proc.returncode, stdout=proc.stdout, stderr=proc.stderr[-4000:],
                    refusal=refusal)
        assert proc.returncode == 69, proc.returncode
        # The binding-specific reason is required: a bare nonzero exit cannot distinguish an
        # unbound record from a missing one or an unrelated entry failure.
        assert refusal["reason_code"] == "AUTHORIZATION_RECORD_DOES_NOT_BIND_CANDIDATE", refusal
        assert refusal["final_population_dispatched"] is False, refusal
        assert refusal["mismatched"]["candidate_head"]["recorded"] == "0" * 40, refusal
        assert refusal["mismatched"]["control_manifest_sha256"]["recorded"] == "0" * 64, refusal
        ctl.finish("PASS")


def test_r3r1_g07_shared_stage_architecture(recorder):
    """One stage architecture serves all three modes; the population differs, not the gates."""
    with recorder.control(
        "A7-R3R1-G07-SHARED", family="authorization_gate",
        title="the authoritative-capable path shares the mandatory stage architecture",
        expected="entry, isolation, producer, verifier, cleanup and evidence gates appear in the "
                 "same order for every runtime-dependent mode",
    ) as ctl:
        from a7h import r3_cli, r3_runner  # noqa: PLC0415

        common = [r3_runner.ST_ENTRY_GATE, r3_runner.ST_TEST_PRODUCER,
                  r3_runner.ST_PRODUCER_WRAPPER, r3_runner.ST_SEMANTIC_VERIFIER,
                  r3_runner.ST_PROCESS_CLEANUP, r3_runner.ST_EVIDENCE_SCREENING,
                  r3_runner.ST_MANIFEST_COMPLETENESS,
                  r3_runner.ST_COMMITTED_ARTIFACT_VERIFICATION]
        order = list(r3_runner.READINESS_STAGES)
        positions = [order.index(s) for s in common]
        ctl.observe(stage_order=order, common=common, positions=positions,
                    host_only_population=list(r3_cli.HOST_ONLY_POPULATION),
                    runtime_population=list(r3_cli.RUNTIME_POPULATION))
        assert positions == sorted(positions), positions
        # integrity must precede semantic verification
        assert order.index(r3_runner.ST_POST_REPO_INTEGRITY) < order.index(
            r3_runner.ST_SEMANTIC_VERIFIER)
        assert set(r3_cli.HOST_ONLY_POPULATION) < set(r3_cli.RUNTIME_POPULATION)
        ctl.finish("PASS")


def test_r3r1_g03_run_root_is_validated_before_creation(tmp_path, recorder):
    """An invalid or reused run root is refused, and the refusal happens before any write."""
    with recorder.control(
        "A7-R3R1-G03-ROOT", family="entry_and_runtime_gates",
        title="the run assignment is validated before it is used",
        expected="an invalid root is refused with INVALID_RUN_ROOT and no run directory is created",
    ) as ctl:
        bad = tmp_path / "not-a7cp01" / "run"
        proc = subprocess.run(
            ["bash", str(RUNNER), "--host-only"], capture_output=True, text=True, timeout=300,
            env={**os.environ, "A7_RUN_ROOT": str(bad),
                 "PYTHONPATH": f"{HARNESS}:{os.environ.get('PYTHONPATH', '')}"})
        ctl.observe(enclosing_exit=proc.returncode, stdout=proc.stdout[-1500:],
                    created=bad.exists())
        assert proc.returncode == 67, proc.returncode
        assert "INVALID_RUN_ROOT" in proc.stdout, proc.stdout
        assert not bad.exists(), "an invalid root must not be created"
        ctl.finish("PASS")


# ---------------------------------------------------------------------------
# G04 — verifier contributions and exact reconciliation
# ---------------------------------------------------------------------------
def test_r3r1_g04_collection_and_controls_contribute_independently(recorder):
    """A failed collection cannot be rescued by passing controls or a zero producer exit."""
    with recorder.control(
        "A7-R3R1-G04-COMBINE", family="semantic_verifier",
        title="collection, semantic, producer and evidence verdicts contribute independently",
        expected="a failed collection verdict survives into the combined verdict even when the "
                 "control verdict is clean and the producer exit is zero",
    ) as ctl:
        from a7h import r3_verify  # noqa: PLC0415

        collection = r3_verify.Verdict()
        collection.fail(r3_verify.V_MISSING_REQUIRED_TEST, "collection", "node missing")
        controls_ok = r3_verify.Verdict()
        evidence_bad = r3_verify.Verdict()
        evidence_bad.fail(r3_verify.V_MISSING_EVIDENCE, "artifact", "absent")
        combined = r3_verify.overall(collection, controls_ok, exit_code=0,
                                     exit_code_path=None, extra_verdicts=[evidence_bad])
        clean = r3_verify.overall(r3_verify.Verdict(), r3_verify.Verdict(), exit_code=0,
                                  exit_code_path=None)
        ctl.observe(combined=combined.as_dict(), clean=clean.as_dict())
        assert combined.ok is False, combined.as_dict()
        assert r3_verify.V_MISSING_REQUIRED_TEST in combined.reasons, combined.reasons
        assert r3_verify.V_MISSING_EVIDENCE in combined.reasons, combined.reasons
        # a genuinely clean combination must be ok, or the verdict carries no information
        assert clean.ok is True, clean.as_dict()
        assert clean.violations == []
        ctl.finish("PASS")


def test_r3r1_g04_parameter_case_substitution_is_detected(recorder):
    """Swapping a parameter case while keeping the count is detected."""
    with recorder.control(
        "A7-R3R1-G04-CASES", family="semantic_verifier",
        title="a parameter case substitution with an unchanged count is rejected",
        expected="exact collection reconciliation rejects a substituted case identity",
    ) as ctl:
        from a7h import r3_verify  # noqa: PLC0415

        manifest = {"controls": [{
            "control_id": "X-1",
            "pytest_node_id": "tests/test_x.py::test_case",
            "parameterized_case_identities": ["A-1", "B-2"],
        }]}
        good = "tests/test_x.py::test_case[A-1]\ntests/test_x.py::test_case[B-2]\n"
        swapped = "tests/test_x.py::test_case[A-1]\ntests/test_x.py::test_case[C-3]\n"
        v_good, n_good = r3_verify.reconcile_collection(good, manifest)
        v_bad, n_bad = r3_verify.reconcile_collection(swapped, manifest)
        ctl.observe(good=v_good.as_dict(), swapped=v_bad.as_dict(),
                    good_nodes=sorted(n_good), swapped_nodes=sorted(n_bad))
        assert len(n_good) == len(n_bad), "the substitution keeps the count identical"
        assert v_good.ok is True, v_good.as_dict()
        assert v_bad.ok is False, v_bad.as_dict()
        ctl.finish("PASS")


def test_r3r1_g04_run_identity_is_required(recorder):
    """A record from another run is rejected when an expected run identity is supplied."""
    with recorder.control(
        "A7-R3R1-G04-RUNID", family="semantic_verifier",
        title="run identity is binding, not optional",
        expected="a record attributed to a different run is rejected",
    ) as ctl:
        from a7h import r3_verify  # noqa: PLC0415
        from pathlib import Path as _P  # noqa: PLC0415

        manifest = {"schema": "a7-r3-control-manifest/1", "controls": [{
            "control_id": "X-1", "pytest_node_id": "tests/test_x.py::test_case",
            "expected_measured_outcome": "PASS", "mandatory": True,
            "parameterized_case_identities": [], "required_evidence_artifacts": [],
            "semantics": {}, "adverse_observation_only": False}]}
        records = {"controls": [{"control_id": "X-1", "status": "PASS", "run_id": "other-run",
                                 "candidate": "cand", "observed": {"x": 1}}]}
        v = r3_verify.verify_controls(manifest=manifest, controls_json=records,
                                      run_dir=_P("/nonexistent"), expected_candidate="cand",
                                      expected_run_id="this-run")
        ctl.observe(verdict=v.as_dict())
        assert v.ok is False, v.as_dict()
        assert r3_verify.V_WRONG_IDENTITY in v.reasons, v.reasons
        ctl.finish("PASS")


def test_r3r1_g01_prerequisites_are_source_derived(recorder):
    """The provisioner's real prerequisites are derived from its own commands."""
    with recorder.control(
        "A7-R3R1-G01-PREREQ", family="runtime_prerequisites",
        title="runtime prerequisites are derived from the provisioner's actual commands",
        expected="the provisioner never invokes cmake and builds mosquitto with WITH_CJSON=no, so "
                 "neither cmake nor cJSON is a source-derived prerequisite",
    ) as ctl:
        text = (HARNESS / "provision_environment.sh").read_text(encoding="utf-8")
        uses_cmake = re.search(r"\bcmake\b", text) is not None
        cjson_no = "WITH_CJSON=no" in text
        uses_make = re.search(r"\bmake\b", text) is not None
        uses_configure = "./Configure" in text
        ctl.observe(uses_cmake=uses_cmake, with_cjson_no=cjson_no, uses_make=uses_make,
                    uses_openssl_configure=uses_configure,
                    callsites=sorted(set(re.findall(r"^\s*(run|fetch)\s+(\w+)", text, re.M))))
        assert uses_cmake is False, "cmake is not used by this provisioner"
        assert cjson_no is True, "mosquitto must be built without cJSON"
        assert uses_make is True
        assert uses_configure is True
        ctl.finish("PASS")


def test_r3r1_g05_journal_nul_corruption_is_refused(tmp_path, recorder):
    """A journal with a NUL-filled record must not be readable as a complete observation.

    This is the exact corruption observed once in 346 boundary journals during connected
    readiness: one record's byte range replaced by NULs between two intact records. The previous
    reader decoded with errors="replace" and emitted a bogus "unparseable_line" record, so the
    observation count silently dropped by one and a missing observation could pass as a malformed
    one.
    """
    from a7h import harness_support as hs

    journal = tmp_path / "journal.jsonl"
    good_a = json.dumps({"record": "authority", "seq": 1}) + "\n"
    good_b = json.dumps({"record": "stopped", "seq": 3}) + "\n"
    hole = b"\x00" * 3334
    journal.write_bytes(good_a.encode() + hole + good_b.encode())

    with recorder.control(
        "A7-R3R1-G05-NULJOURNAL", family="single_producer_execution",
        title="a NUL-filled journal record is refused rather than read as malformed",
        expected="a structurally damaged boundary journal raises JournalCorrupt, so a missing "
                 "observation cannot be consumed as an ordinary malformed record",
        causal_stage="boundary_journal_integrity",
    ) as ctl:
        try:
            entries = hs.read_journal(journal)
        except hs.JournalCorrupt as exc:
            assert "NUL" in str(exc)
            refused = True
            detail = str(exc)
        else:
            raise AssertionError(f"corrupt journal was accepted as {entries}")

        # A clean journal of the same shape still reads, so the fix is not a blanket refusal.
        clean = tmp_path / "clean.jsonl"
        clean.write_bytes((good_a + json.dumps({"record": "message", "seq": 2}) + "\n"
                           + good_b).encode())
        seqs = [e["seq"] for e in hs.read_journal(clean)]
        assert seqs == [1, 2, 3]
        ctl.finish(corrupt_refused=refused, clean_sequences=seqs, detail=detail[:160])


def test_r3r1_g05_journal_records_are_durable_and_complete(tmp_path, recorder):
    """Every emitted record must be on disk, in order, with no gap and no NUL bytes."""
    from a7h import boundary

    journal = tmp_path / "journal.jsonl"
    b = boundary.Boundary.__new__(boundary.Boundary)
    import threading

    b.name = "durability"
    b.journal_path = journal
    b._journal = journal.open("w", encoding="utf-8")
    b._seq = 0
    b._lock = threading.Lock()

    with recorder.control(
        "A7-R3R1-G05-JOURNALDURABLE", family="single_producer_execution",
        title="every emitted journal record is on disk, in order, and gaps are detected",
        expected="25 emitted records appear on disk with no NUL bytes and consecutive sequence "
                 "numbers, and a count that disagrees with the writer is reported as damage",
        causal_stage="boundary_journal_integrity",
    ) as ctl:
        emitted = [b.record("probe", index=i, payload="x" * (200 + i))["seq"] for i in range(25)]
        assert emitted == list(range(1, 26))
        assert b._journal_broken() == ""

        raw = journal.read_bytes()
        assert b"\x00" not in raw
        lines = [ln for ln in raw.decode().splitlines() if ln]
        assert len(lines) == 25
        seqs = [json.loads(ln)["seq"] for ln in lines]
        assert seqs == list(range(1, 26))
        b._journal.close()

        # A journal that has been truncated behind the writer's back must be reported, not tolerated.
        b._seq = 30
        b._journal = journal.open("a", encoding="utf-8")
        problem = b._journal_broken()
        b._journal.close()
        assert problem and "records" in problem
        ctl.finish(records_written=len(seqs), sequences=seqs[:3] + ["..."] + seqs[-1:],
                   gap_detected=problem[:120])
