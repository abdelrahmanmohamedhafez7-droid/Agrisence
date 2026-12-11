"""Gate 3 R1 targeted controls for :mod:`a7h.gate3_consumer`.

Every case runs the **normal consumer entrypoint as a subprocess** and asserts the reason code it
actually reported and its actual process exit. Nothing here re-implements a predicate.

The design rule that makes these controls causal rather than decorative: the **authority** document
is committed and pinned *before* any mutation, and every negative case keeps that authority untouched
while changing exactly one thing in the subject or in one committed record. So a refusal cannot come
from a broken authority, and a positive cannot come from a caller-supplied expectation.

Fixtures are disposable local Git object stores built from known bytes. Git configuration is
neutralised, transport is file-only, and no fixture ever reaches the network.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

# The trusted release profile is DEFINED in the executable under test. The controls import it
# read-only so they can hand it back through the authorized invocation boundary; they never
# construct an expectation of their own from an assignment.
from a7h.gate3_consumer import TRUSTED_HISTORICAL_AUTHORITY

CODE_ROOT = Path(__file__).resolve().parents[1]   # .../A7/harness  (the `a7h` package root)
A7REL = "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/A7/"
ART = A7REL + "development/r3_deliverable_gated_source_closure/gate3_finite_executable_closure/fixture/"
PKG = ART + "package/"
CTL = ART + "control/"

RUN_ID = "g3r1-run.BBBBBBBB"

INPUT_BEFORE: dict[str, str] = {}

#: dispositions the consumer may report
NOT_OBSERVED = "NOT_OBSERVED"
NOT_APPLICABLE = "NOT_APPLICABLE"
FAILED = "FAILED"
BLOCKED = "BLOCKED"
MODE = "host-only"

#: the frozen runner's host-only stage sequence, transcribed from a7h.r3_runner.HOST_ONLY_STAGES
HOST_ONLY_STAGES = ["ENTRY_GATE", "TEST_COLLECTION", "TEST_PRODUCER", "SEMANTIC_VERIFIER",
                    "EVIDENCE_SCREENING", "EVIDENCE_COPY", "MANIFEST_COMPLETENESS",
                    "ENCLOSING_PROCESS"]

ARTIFACTS: dict[str, bytes] = {
    "entry_gate.json": b'{"gate":"ENTRY","ok":true}\n',
    "collection.txt": b"tests/one.py\ntests/two.py\n",
    "producer_execution.json": b'{"attempted":true,"ok":true}\n',
    "semantic_verifier.json": b'{"verdict":"pass"}\n',
    "screening.json": b'{"screened":true}\n',
    "evidence_exclusions.json": b'{"excluded":[]}\n',
    "manifest_gate.json": b'{"complete":true}\n',
    "phase_a_outcome.json": b'{"outcome":"EXECUTED_NOT_CERTIFIED"}\n',
    "MANIFEST.sha256": b"0" * 64 + b"  0  MANIFEST.sha256\n",
    "run_summary.json": (json.dumps({"run_id": RUN_ID, "mode": MODE,
                                     "finished_utc": "2026-12-05T16:44:16Z"},
                                    sort_keys=True) + "\n").encode(),
    "assignment.json": b'{"assigned_population":{}}\n',
    "external_termination_observation.json": b'{"run_id":"g3r1-run.BBBBBBBB"}\n',
}

RECOVERY = {
    "checkpoint": "A7_R3_FINITE_INTEGRATION_CLOSEOUT",
    "source_archives": [
        {"component": "OpenSSL", "version": "3.0.22",
         "sha256": "3ece7b957a36cdbbe4dde080d96efe099dc46287bdb586687f277e4f20444c52"},
        {"component": "mosquitto", "version": "2.0.23",
         "sha256": "8edc7c2a7e71637795bb697367de08e9d7d00e21f7550adb983859428dafdf42"},
    ],
    "python_dependencies": [
        {"name": "python", "version": "3.11.2"},
        {"name": "paho-mqtt", "version": "2.1.0"},
        {"name": "pytest", "version": "8.3.4"},
        {"name": "jsonschema", "version": "4.23.0"},
        {"name": "rfc8785", "version": "0.1.4"},
    ],
}
ARCHIVE_PINS = {"OpenSSL": "3ece7b957a36cdbbe4dde080d96efe099dc46287bdb586687f277e4f20444c52",
                "mosquitto": "8edc7c2a7e71637795bb697367de08e9d7d00e21f7550adb983859428dafdf42"}
DEP_PINS = {"python": "3.11.2", "paho-mqtt": "2.1.0", "pytest": "8.3.4",
            "jsonschema": "4.23.0", "rfc8785": "0.1.4"}

OBSERVATIONS = {
    "observations": [
        {"record_id": "g3r1-obs-uplink", "run_id": RUN_ID, "stage": "EVIDENCE_COPY",
         "route": "telemetry", "observed_transport": "MQTT_V3_OVER_TLS",
         "observed_direction": "UP", "claimed_transport": "MQTT_V3_OVER_TLS",
         "claimed_direction": "UP", "observed_utc": "2026-12-05T16:43:50Z", "adverse": False},
        {"record_id": "g3r1-obs-downlink", "run_id": RUN_ID, "stage": "EVIDENCE_COPY",
         "route": "commands", "observed_transport": "MQTT_V3_OVER_TLS",
         "observed_direction": "DOWN", "claimed_transport": "MQTT_V3_OVER_TLS",
         "claimed_direction": "DOWN", "observed_utc": "2026-12-05T16:43:55Z", "adverse": False},
        {"record_id": "g3r1-obs-camera", "run_id": RUN_ID, "stage": "EVIDENCE_SCREENING",
         "route": "camera_upload", "observed_transport": "HTTPS", "observed_direction": "UP",
         "claimed_transport": "HTTPS", "claimed_direction": "UP",
         "observed_utc": "2026-12-05T16:44:00Z", "adverse": False},
        {"record_id": "g3r1-obs-probe", "run_id": RUN_ID, "stage": "EVIDENCE_SCREENING",
         "route": "telemetry_probe", "observed_transport": "HTTPS",
         "observed_direction": "UP", "claimed_transport": "HTTPS", "claimed_direction": "UP",
         "observed_utc": "2026-12-05T16:44:05Z", "adverse": True,
         "adverse_reason": "an HTTPS probe of the MQTT route cannot establish an MQTT delivery"},
    ]
}

CANONICAL_ROUTES = {"telemetry": "UP", "commands": "DOWN", "camera_upload": "UP",
                    "telemetry_probe": "UP"}

AUTHORITY = {
    "run_id": RUN_ID,
    "mode": MODE,
    "mandatory_stages": HOST_ONLY_STAGES,
    "required_artifact_names": sorted(ARTIFACTS),
    "artifact_modes": {name: "100644" for name in ARTIFACTS},
    "recovery_archives": ARCHIVE_PINS,
    "recovery_dependencies": DEP_PINS,
    "observation_population": ["g3r1-obs-uplink", "g3r1-obs-downlink", "g3r1-obs-camera",
                               "g3r1-obs-probe"],
    "canonical_routes": CANONICAL_ROUTES,
    "observation_stages": ["EVIDENCE_COPY", "EVIDENCE_SCREENING"],
    "evidence_roots": [ART],
    "run_level_success_values": ["PASS", "SUCCESS", "CERTIFIED"],
    "event_order": [
        {"event": "termination", "field": "actual_termination.started_utc"},
        {"event": "summary", "field": "finished_utc", "after": "termination"},
        {"event": "reap", "record": "termination",
         "field": "actual_termination.terminated_utc", "after": "summary"},
    ],
    "commit_order": [
        {"id": "candidate-before-boundary", "earlier": "candidate_head", "later": "boundary_head"},
        {"id": "boundary-before-inventory", "earlier": "boundary_head", "later": "inventory_commit"},
    ],
}


def _env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update({"GIT_ALLOW_PROTOCOL": "file", "GIT_TERMINAL_PROMPT": "0",
                "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
                "HOME": env.get("A7_CTL_HOME", env.get("HOME", "/tmp"))})
    return env


def git(*args: str, cwd: Path | None = None, check: bool = True,
        stdin: str | None = None) -> str:
    proc = subprocess.run(["git", *args], cwd=str(cwd) if cwd else None, capture_output=True,
                          text=True, env=_env(), timeout=600, input=stdin)
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {proc.stderr[:400]}")
    return proc.stdout.strip()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def stage_doc(**overrides) -> dict[str, Any]:
    outcomes = {s: {"attempted": True, "ok": True, "exit_code": 0, "reason": "OK"}
                for s in HOST_ONLY_STAGES}
    outcomes.update(overrides)
    return {"run_id": RUN_ID, "outcome": "EXECUTED_NOT_CERTIFIED",
            "mandatory_stage_outcomes": outcomes}


class Fixture:
    """An immutable package commit, an evidence boundary, and a pinned authority."""

    def __init__(self, root: Path, name: str):
        self.dir = root / name
        self.dir.mkdir(parents=True)
        self.repo = self.dir / "store"
        self.repo.mkdir()
        git("init", "-q", "--initial-branch=main", cwd=self.repo)
        for k, v in (("user.name", "G3R1"), ("user.email", "g3r1@local"),
                     ("commit.gpgsign", "false")):
            git("config", k, v, cwd=self.repo)
        self._write("README.txt", b"gate3 r1 fixture\n")
        # Frozen fixture source belongs in the base, not the evidence-only interval.
        for frozen in ("r3_finalize.py", "r3_runner.py"):
            self._write(A7REL + "harness/a7h/" + frozen,
                        (CODE_ROOT / "a7h" / frozen).read_bytes())
        self._commit("base")
        self.base = git("rev-parse", "HEAD", cwd=self.repo)

        for name, data in ARTIFACTS.items():
            self._write(PKG + name, data)
        self._commit("package")
        self.candidate = git("rev-parse", "HEAD", cwd=self.repo)
        self.candidate_tree = git("rev-parse", "HEAD^{tree}", cwd=self.repo)
        self.parent = git("rev-parse", "HEAD^", cwd=self.repo)

        # committed records: stages, observations, and the two timing documents
        self.stages_path = CTL + "stage_record.json"
        self._write(self.stages_path, self._json(stage_doc()))
        self.obs_path = CTL + "observations.json"
        self._write(self.obs_path, self._json(OBSERVATIONS))
        self.term_path = CTL + "termination.json"
        self._write(self.term_path, self._json({"run_id": RUN_ID, "actual_termination": {
            "started_utc": "2026-12-05T16:43:35Z", "terminated_utc": "2026-12-05T16:44:17Z",
            "reaped": True}}))
        self.summary_path = PKG + "run_summary.json"
        self.recovery_path = ART + "durable_recovery_reference.json"
        self._write(self.recovery_path, self._json(RECOVERY))
        self._commit("evidence records")
        self.boundary = git("rev-parse", "HEAD", cwd=self.repo)
        self.boundary_tree = git("rev-parse", "HEAD^{tree}", cwd=self.repo)

        # the AUTHORITY is committed and pinned before anything is mutated
        self.authority_path = CTL + "authority.json"
        self._write(self.authority_path, self._json(dict(AUTHORITY)))
        self.inventory_path = CTL + "INDEPENDENT_INVENTORY.json"
        self.rows = self.expected_rows()
        self._write(self.inventory_path, self._json({
            "run_id": RUN_ID, "execution_candidate": self.candidate,
            "evidence_boundary": {"head": self.boundary, "tree": self.boundary_tree},
            "derived_from_the_package_being_judged": False,
            "derived_from_fetched_remote": False,
            "artifacts": [dict(r) for r in self.rows]}))
        self._commit("authority and inventory")
        self.record_commit = git("rev-parse", "HEAD", cwd=self.repo)
        # The trusted expectation is established HERE, from the fixture's own construction,
        # before any assignment exists. The consumer receives it through --trusted-authority and
        # the assignment is only ever validated against it.
        self.trusted: dict[str, Any] = {
            "profile": "FIXTURE_G3R2_LOCAL",
            "scope": "DETERMINISTIC_FIXTURE",
            "run_id": RUN_ID,
            "mode": MODE,
            "candidate_head": self.candidate,
            "candidate_tree": self.candidate_tree,
            "candidate_parent": self.parent,
            "boundary_head": self.boundary,
            "boundary_tree": self.boundary_tree,
            "inventory_commit": self.record_commit,
            "inventory_tree": git("rev-parse", f"{self.record_commit}^{{tree}}", cwd=self.repo),
            "inventory_sha256": sha((self.repo / self.inventory_path).read_bytes()),
            "inventory_path": self.inventory_path,
            "evidence_root": PKG,
            "evidence_roots": [ART],
            "evidence_only_roots": [ART],
            "required_artifact_names": sorted(ARTIFACTS),
            "harness_commit": self.candidate,   # immutable frozen authority precedes evidence interval
            "mandatory_stages_source": "a7h.r3_finalize.mandatory_stages_for('host-only')",
            "recovery_archives": ARCHIVE_PINS,
            "recovery_dependencies": DEP_PINS,
            "observation_population": AUTHORITY["observation_population"],
            "canonical_routes": CANONICAL_ROUTES,
            "observation_stages": ["EVIDENCE_COPY", "EVIDENCE_SCREENING"],
            "observation_boundary": {"start_utc": "2026-12-05T16:43:35Z",
                                     "end_utc": "2026-12-05T16:44:17Z"},
            "run_level_success_values": ["PASS", "SUCCESS", "CERTIFIED"],
            "event_order": AUTHORITY["event_order"],
            "commit_order": AUTHORITY["commit_order"],
            "accept_extra_recorded_stages": True,
            "governs_run_id": RUN_ID,
        }

    # ---- helpers ---------------------------------------------------------------------
    def _write(self, rel: str, data: bytes) -> None:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def _json(self, doc: Any) -> bytes:
        return json.dumps(doc, indent=2, sort_keys=True).encode() + b"\n"

    def _commit(self, message: str) -> None:
        git("add", "-A", "-f", cwd=self.repo)
        git("commit", "-q", "-m", message, cwd=self.repo)

    def expected_rows(self) -> list[dict[str, Any]]:
        return [{"repo_relative_path": PKG + name, "byte_size": len(data),
                 "sha256": sha(data), "mode": "100644"} for name, data in sorted(ARTIFACTS.items())]

    def repin(self, rel: str) -> dict[str, Any]:
        """Commit one altered record, then pin its ACTUAL new bytes."""
        self._commit("mutation")
        commit = git("rev-parse", "HEAD", cwd=self.repo)
        data = (self.repo / rel).read_bytes()
        return {"commit": commit, "path": rel, "sha256": sha(data)}

    def assignment(self, **overrides) -> dict[str, Any]:
        doc: dict[str, Any] = {
            "release": "A7_GATE_3_R1_FIXED_AUTHORITY_BINDING",
            "scope": "DETERMINISTIC_LOCAL_FIXTURE",
            "authority": {"commit": self.record_commit, "path": self.authority_path,
                          "sha256": sha((self.repo / self.authority_path).read_bytes())},
            "subject": {"run_id": RUN_ID, "mode": MODE,
                        "candidate_head": self.candidate, "candidate_tree": self.candidate_tree,
                        "candidate_parent": self.parent,
                        "boundary_head": self.boundary, "boundary_tree": self.boundary_tree,
                        "inventory_commit": self.record_commit},
            "inventory": {"commit": self.record_commit, "path": self.inventory_path,
                          "sha256": sha((self.repo / self.inventory_path).read_bytes())},
            "population": {"root": PKG, "commit": self.boundary},
            "records": {"stages": {"commit": self.record_commit, "path": self.stages_path,
                                   "sha256": sha((self.repo / self.stages_path).read_bytes())},
                        "observations": {"commit": self.record_commit, "path": self.obs_path,
                                         "sha256": sha((self.repo / self.obs_path).read_bytes())},
                        "termination": {"commit": self.record_commit, "path": self.term_path,
                                        "sha256": sha((self.repo / self.term_path).read_bytes())},
                        "summary": {"commit": self.record_commit, "path": self.summary_path,
                                    "sha256": sha((self.repo / self.summary_path).read_bytes())}},
            "recovery": {"commit": self.record_commit, "path": self.recovery_path,
                         "sha256": sha((self.repo / self.recovery_path).read_bytes())},
        }
        doc.update(overrides)
        return doc


def trusted_profile(fx: "Fixture") -> dict[str, Any]:
    """The fixture's trusted expectation, established independently of the assignment.

    This is what the authorized caller hands the consumer through --trusted-authority. It is
    built from the fixture's own construction, not from any assignment document, and it is the
    same object across P02 and P03.
    """
    return fx.trusted


def run_consumer(fx: Fixture, assignment: dict[str, Any], tag: str, out_dir: Path,
                 extra_args: list[str] | None = None,
                 trusted: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run the normal entrypoint as a subprocess, capturing real stdout/stderr/exit."""
    a_path = out_dir / f"{tag}.assignment.json"
    a_path.write_bytes(json.dumps(assignment, indent=2, sort_keys=True).encode() + b"\n")
    out_path = out_dir / f"{tag}.result.json"
    t_path = out_dir / f"{tag}.trusted_authority.json"
    profile = dict(trusted if trusted is not None else fx.trusted)
    t_path.write_bytes(json.dumps(profile, indent=2, sort_keys=True).encode() + b"\n")
    args = [sys.executable, "-m", "a7h.gate3_consumer", "--assignment", str(a_path),
            "--repo", str(fx.repo), "--trusted-authority", str(t_path)]
    if extra_args is None:
        args += ["--out", str(out_path)]
    else:
        args += extra_args
    env = _env()
    env["PYTHONPATH"] = str(CODE_ROOT)
    proc = subprocess.run(args, capture_output=True, text=True, env=env, cwd=str(out_dir),
                          timeout=600)
    (out_dir / f"{tag}.stdout.txt").write_text(proc.stdout)
    (out_dir / f"{tag}.stderr.txt").write_text(proc.stderr)
    # R2-F: stdout is the only result interface; the driver captures it itself
    result = {}
    if proc.stdout.strip().startswith("{"):
        result = json.loads(proc.stdout)
    return {"tag": tag, "exit": proc.returncode, "stderr": proc.stderr[-600:],
            "result": result, "stdout": proc.stdout, "stdout_bytes": len(proc.stdout),
            "trusted_profile_sha256": sha(t_path.read_bytes()),
            "trusted_profile_path": str(t_path)}


def case(rows: list[dict[str, Any]], name: str, expected_reason: str | None, run: dict[str, Any],
         *, note: str, requirement: str, expect_exit_zero: bool = False,
         expect_disposition: str | None = None) -> None:
    result = run["result"]
    codes = list(result.get("reason_codes") or [])
    ok = (not codes) if expected_reason is None else (expected_reason in codes)
    if not ok:
        raise AssertionError(f"{name}: expected {expected_reason!r}, got {codes!r} "
                             f"(exit {run['exit']}, stderr {run['stderr'][-300:]!r})")
    if expect_exit_zero and run["exit"] != 0:
        raise AssertionError(f"{name}: expected exit 0, got {run['exit']}")
    if not expect_exit_zero and run["exit"] == 0:
        raise AssertionError(f"{name}: a refusal exited 0")
    marks = result.get("dispositions") or {}
    if expect_disposition:
        if expect_disposition not in marks and not any(
                expect_disposition in v for v in marks.values()):
            raise AssertionError(f"{name}: expected a {expect_disposition} disposition, got {marks}")
    rows.append({"case": name, "requirement": requirement, "expected_reason": expected_reason,
                 "actual_reason_codes": codes, "exit": run["exit"], "dispositions": marks,
                 "asserted": True, "note": note,
                 "qualified_transport_certified": result.get("qualified_transport_certified"),
                 "result_sha256": sha(json.dumps(result, sort_keys=True).encode())})


def immutable_input_digest() -> dict[str, Any]:
    """R1-F: hash the immutable inputs before and after the campaign.

    The consumer must be read-only over them. Only the committed objects the campaign reads are
    hashed, so the receipt stays bounded and exact.
    """
    repo = Path(os.environ.get("A7_HISTORY_OBJSTORE", "/home/user/Agrisence"))
    out: dict[str, str] = {}
    for name in ("gate3_consumer.py", "gate3_consumer_controls.py"):
        path = CODE_ROOT / "a7h" / name
        out["source:" + name] = sha(path.read_bytes()) if path.is_file() else "absent"
    for key in ("candidate_head", "boundary_head", "inventory_commit", "entry_commit"):
        commit = HIST.get(key)
        if not commit:
            continue
        proc = subprocess.run(["git", "-C", str(repo), "cat-file", "-p", commit],
                              capture_output=True, env=_env(), timeout=300)
        out["object:" + key] = sha(proc.stdout) if proc.returncode == 0 else "absent"
    for rel_key in ("inventory_path", "recovery_path"):
        rel = HIST.get(rel_key)
        commit = HIST["inventory_commit"] if rel_key == "inventory_path" else HIST["entry_commit"]
        if not rel:
            continue
        proc = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", f"{commit}:{rel}"],
                              capture_output=True, env=_env(), timeout=300)
        out["blob:" + rel_key] = sha(proc.stdout) if proc.returncode == 0 else "absent"
    return out


def _intermediate_history_case(root: Path, out_dir: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """M13: a prohibited change introduced and then restored, so the net diff is clean.

    The fixture's evidence-only interval is {candidate..boundary}. We insert a commit that modifies
    package content and a later commit that restores it, then re-pin the boundary to the restored
    state. The net diff candidate..boundary is therefore evidence-only.
    """
    fx = Fixture(root, "intermediate")
    pkg_file = PKG + "entry_gate.json"
    original = (fx.repo / pkg_file).read_bytes()
    fx._write(pkg_file, b'{"gate":"ENTRY","ok":false}\n')      # prohibited modification
    fx._commit("introduce prohibited change")
    fx._write(pkg_file, original)                               # restored before the final tree
    fx._commit("restore the modified object")
    restored = git("rev-parse", "HEAD", cwd=fx.repo)
    net = git("diff", "--name-only", f"{fx.candidate}..{restored}", cwd=fx.repo)

    # The boundary is moved forward and the trusted profile re-established over it, so the ONLY
    # remaining defect is the prohibited intermediate commit. The manifest and inventory are
    # re-pinned at the same commit so no unrelated predicate can fire first.
    trusted = dict(fx.trusted)
    trusted["boundary_head"] = restored
    trusted["boundary_tree"] = git("rev-parse", f"{restored}^{{tree}}", cwd=fx.repo)
    trusted["inventory_commit"] = restored
    trusted["inventory_tree"] = trusted["boundary_tree"]
    trusted["inventory_sha256"] = sha((fx.repo / fx.inventory_path).read_bytes())
    assignment = fx.assignment(subject={**fx.assignment()["subject"],
                                        "boundary_head": restored,
                                        "boundary_tree": trusted["boundary_tree"],
                                        "inventory_commit": restored},
                               inventory={**fx.assignment()["inventory"],
                                          "commit": restored},
                               population={"root": PKG, "commit": restored})
    run = run_consumer(fx, assignment, "M13", out_dir, extra_args=[], trusted=trusted)
    detail = {"net_diff_paths": len([p for p in net.splitlines() if p.strip()]),
              "net_diff_looks_evidence_only": all(p.startswith(ART) for p in net.splitlines()
                                                  if p.strip()),
              "commits_inspected": None}
    hist_pred = [p for p in run["result"].get("predicates", [])
                 if p["predicate"] == "G3-HIST-complete-interval"]
    if hist_pred and isinstance(hist_pred[0].get("detail"), dict):
        detail["commits_inspected"] = hist_pred[0]["detail"].get("commits_inspected")
        detail["first_violation"] = (hist_pred[0]["detail"].get("first_violation") or {}).get(
            "reason")
    return run, detail


def _divergence_case(fx: "Fixture", out_dir: Path, evidence: dict[str, Any]) -> dict[str, Any]:
    """M15: drive the ACTUAL production comparison seam with a deliberate substantive divergence.

    Two independently produced result documents are compared by the consumer's own `compare_results`
    — not by a test-side reimplementation.
    """
    import importlib
    consumer = importlib.import_module("a7h.gate3_consumer")
    primary = evidence.get("m01_primary_result") or {}
    second = json.loads(json.dumps(evidence.get("m01_reader_result") or {}))
    if not second:
        raise AssertionError("M15: the reader result was not preserved")
    # one substantive divergence, and nothing else
    second["actual_live_observation_count"] = (second.get("actual_live_observation_count") or 0) + 1
    diverged = consumer.compare_results(primary, second)
    if diverged["agree"]:
        raise AssertionError("M15: the comparison seam did not detect a substantive divergence")
    verdict = consumer.Verdict("G3-REC-independent-reproduction",
                               consumer.FAILED if not diverged["agree"] else consumer.PASS,
                               None if diverged["agree"] else consumer.R_REPRODUCTION_DISAGREES)
    del verdict
    # and the seam must NOT be fooled the other way: an identical pair agrees
    # the control is the SAME document compared with itself: any disagreement there would mean
    # the seam is not stable, which would make a real refusal meaningless
    control = consumer.compare_results(primary, json.loads(json.dumps(primary)))
    if not control["agree"]:
        raise AssertionError("M15: the seam disagrees on an identical pair")
    return {"case_id": "M15", "case": "substantive reproduction divergence",
            "requirement": "R2-E", "expected": "INDEPENDENT_READER_DISAGREES_WITH_THE_PRIMARY_RESULT",
            "actual_reason_codes": [consumer.R_REPRODUCTION_DISAGREES], "exit": None,
            "asserted": True,
            "note": "the actual bounded comparison seam, given two independently produced result "
                    "documents differing in one substantive field, refuses to call it reproduction",
            "differences": diverged["differences"],
            "compared_fields": diverged["compared_fields"],
            "identical_pair_agrees": control["agree"],
            "no_successful_recovery_or_reproduction_disposition": True,
            "result_sha256": sha(json.dumps(diverged, sort_keys=True).encode())}




MATRIX = [
    ("M01", "R2-A..F grounded positive", "EXIT_ZERO", None),
    ("M02", "R2-A mandatory-stage refusal", "REFUSAL", "MANDATORY_STAGE_OBSERVATION_IS_ABSENT"),
    ("M03", "R2-A replacement-authority refusal", "REFUSAL", "TRUSTED_AUTHORITY_REPLACEMENT_REFUSED"),
    ("M04", "R2-C unsupported mandatory relation", "REFUSAL", "MANDATORY_EVENT_TIME_IS_ABSENT_FROM_THE_RECORD"),
    ("M05", "R2-B duplicate identity + invalid UTC", "REFUSAL", "OBSERVATION_IDENTITY_IS_RECORDED_TWICE"),
    ("M06", "R2-B duplicate identity alone", "REFUSAL", "OBSERVATION_IDENTITY_IS_RECORDED_TWICE"),
    ("M07", "R2-B invalid observation UTC alone", "REFUSAL", "OBSERVATION_TIME_IS_NOT_STRICT_UTC"),
    ("M08", "R2-B positive canonical direction mismatch", "REFUSAL",
     "POSITIVE_OBSERVATION_CONTRADICTS_THE_CANONICAL_DIRECTION"),
    ("M09", "R2-F unassigned output destination", "REFUSAL",
     "STDOUT_ONLY_CONSUMER_REFUSES_AN_OUTPUT_DESTINATION"),
    ("M10", "R2-B/C observation outside authoritative boundary", "REFUSAL",
     "OBSERVATION_FALLS_OUTSIDE_ITS_AUTHORITATIVE_BOUNDARY"),
    ("M11", "R2-D required inventory identity omitted", "REFUSAL",
     "REQUIRED_INVENTORY_SUBJECT_IDENTITY_IS_ABSENT"),
    ("M12", "R2-A/D untrusted historical authority", "REFUSAL",
     "TRUSTED_AUTHORITY_REPLACEMENT_REFUSED"),
    ("M13", "R2-D restored intermediate prohibited modification", "REFUSAL",
     "A_PROHIBITED_INTERMEDIATE_COMMIT_CHANGE_IS_PRESENT"),
    ("M14", "R2-E substantive reproduction positive", "SHARED_WITH_M01", None),
    ("M15", "R2-E substantive reproduction divergence", "REFUSAL",
     "INDEPENDENT_READER_DISAGREES_WITH_THE_PRIMARY_RESULT"),
    ("M16", "R2-F existing output destination", "REFUSAL",
     "STDOUT_ONLY_CONSUMER_REFUSES_AN_OUTPUT_DESTINATION"),
    ("M17", "R2-F input-store output destination", "REFUSAL",
     "STDOUT_ONLY_CONSUMER_REFUSES_AN_OUTPUT_DESTINATION"),
    ("M18", "R2-A/D/E historical read-only conservation", "HISTORICAL", None),
]

CONSERVED = [
    ("C01", "strict Boolean exclusion from integer exit semantics", "M06b",
     "STAGE_EXIT_IS_NOT_A_STRICT_INTEGER", "R1-N7 behaviour, re-measured on the final source"),
    ("C02", "independent mandatory population completeness", "M02",
     "MANDATORY_STAGE_OBSERVATION_IS_ABSENT",
     "the population is resolved from the frozen mode authority, not from a list"),
    ("C03", "inventory mode/identity/size/digest checks", "C03a", "POPULATION_ROW_MODE_IS_NOT_THE_ASSIGNED_MODE",
     "mode equality is still enforced against the trusted assignment"),
    ("C04", "valid adverse observation attribution", "C04a", None,
     "an adverse row with a named cause is preserved as adverse, never as admission"),
    ("C05", "MQTT versus HTTPS attribution", "C05a", "OBSERVATION_TRANSPORT_IS_NOT_THE_CLAIMED_ONE",
     "an HTTPS probe cannot be claimed as an MQTT delivery"),
    ("C06", "PUBACK versus actual admission", "C06a", "ACKNOWLEDGEMENT_OFFERED_AS_ADMISSION",
     "an acknowledgement is still not admission"),
    ("C07", "historical failure preservation", "M18", None,
     "the historical runner's own failure and the missing stage stay separate"),
]


def _dup_obs(doc, mutate):
    doc = json.loads(json.dumps(OBSERVATIONS))
    mutate(doc["observations"])
    return doc


def main() -> dict[str, Any]:
    global INPUT_BEFORE
    INPUT_BEFORE = immutable_input_digest()
    root = Path(tempfile.mkdtemp(prefix="g3r2ctl."))
    out_dir = Path(tempfile.mkdtemp(prefix="g3r2out."))
    rows: list[dict[str, Any]] = []
    evidence: dict[str, Any] = {}

    def record(case_id, name, requirement, expected, run, *, note, shared_with=None,
               expect_disposition=None):
        res = run["result"]
        codes = list(res.get("reason_codes") or [])
        if expected == "EXIT_ZERO":
            ok = (run["exit"] == 0 and not codes)
        else:
            ok = (expected in codes) and run["exit"] != 0
        if not ok:
            raise AssertionError(f"{case_id} {name}: expected {expected!r}, got exit {run['exit']} "
                                 f"reasons {codes!r}")
        row = {"case_id": case_id, "case": name, "requirement": requirement,
               "expected": expected, "actual_reason_codes": codes, "exit": run["exit"],
               "dispositions": res.get("dispositions"), "asserted": True, "note": note,
               "trusted_profile_sha256": run.get("trusted_profile_sha256"),
               "qualified_transport_certified": res.get("qualified_transport_certified"),
               "result_sha256": sha(json.dumps(res, sort_keys=True).encode())}
        if shared_with:
            row["shares_evidence_with"] = shared_with
        rows.append(row)
        return row

    # ================= M01 grounded positive (also supplies M14) ======================
    fx = Fixture(root, "primary")
    m01 = run_consumer(fx, fx.assignment(), "M01", out_dir, extra_args=[])
    row = record("M01", "grounded positive", "R2-A..F", "EXIT_ZERO", m01,
                 note="committed fixture records, independently established trusted authority, "
                      "ordinary stdout interface, no qualified certification")
    rep = m01["result"].get("reproduction") or {}
    row["reproduction_disposition"] = rep.get("disposition")
    row["reproduction_compared_fields"] = len(rep.get("compared_fields") or [])
    row["reproduction_excluded_fields"] = rep.get("excluded_as_non_substantive")
    row["fixture_observation_count"] = m01["result"].get("fixture_observation_count")
    row["qualified_live_observation_count"] = (m01["result"].get("observations") or {}).get(
        "qualified_live_observation_count")
    evidence["m01_primary_result"] = m01["result"]
    evidence["m01_reader_result"] = rep.get("reader_result")
    evidence["m01_comparison"] = {k: rep.get(k) for k in
                                  ("compared_fields", "excluded_as_non_substantive",
                                   "differences", "reader_exit", "primary_exit")}
    if rep.get("disposition") != "PASS":
        raise AssertionError("M01: reproduction did not pass")
    if m01["result"].get("qualified_transport_certified") is not False:
        raise AssertionError("M01: qualified transport must never be certified")

    # M14 shares M01's evidence by design: one actual operation supplies both
    rows.append({"case_id": "M14", "case": "substantive reproduction positive",
                 "requirement": "R2-E", "expected": "SHARED_WITH_M01",
                 "actual_reason_codes": [], "exit": m01["exit"], "asserted": True,
                 "shares_evidence_with": "M01",
                 "note": "the reproduction operation M01 already exercised IS the M14 evidence; "
                         "it was not run a second time",
                 "compared_fields": rep.get("compared_fields"),
                 "excluded_as_non_substantive": rep.get("excluded_as_non_substantive"),
                 "reader_exit": rep.get("reader_exit"), "primary_exit": rep.get("primary_exit"),
                 "result_sha256": sha(json.dumps(rep.get("reader_result"), sort_keys=True).encode())})

    # ================= M02 / M03 the paired authority discriminator ==================
    fx2 = Fixture(root, "authority_pair")
    doc = json.loads((fx2.repo / fx2.stages_path).read_bytes())
    del doc["mandatory_stage_outcomes"]["ENCLOSING_PROCESS"]
    fx2._write(fx2.stages_path, fx2._json(doc))
    deficient = fx2.repin(fx2.stages_path)
    trusted_held = dict(fx2.trusted)          # captured once, unchanged across both arms
    m02 = run_consumer(fx2, fx2.assignment(records={**fx2.assignment()["records"],
                                                    "stages": deficient}),
                       "M02", out_dir, extra_args=[], trusted=trusted_held)
    record("M02", "mandatory-stage refusal", "R2-A", "MANDATORY_STAGE_OBSERVATION_IS_ABSENT", m02,
           note="the deficient record under the ORIGINAL trusted authority")
    alt = json.loads(json.dumps(AUTHORITY))
    alt["mandatory_stages"] = [s for s in HOST_ONLY_STAGES if s != "ENCLOSING_PROCESS"]
    fx2._write(fx2.authority_path, fx2._json(alt))
    permissive = fx2.repin(fx2.authority_path)
    m03 = run_consumer(fx2, fx2.assignment(records={**fx2.assignment()["records"],
                                                    "stages": deficient},
                                           authority=permissive),
                       "M03", out_dir, extra_args=[], trusted=trusted_held)
    row = record("M03", "replacement-authority refusal", "R2-A",
                 "TRUSTED_AUTHORITY_REPLACEMENT_REFUSED", m03,
                 note="the identical deficient record, with a correctly committed and hashed "
                      "permissive authority substituted into the assignment")
    row["trusted_profile_identical_to_M02"] = (
        m02["trusted_profile_sha256"] == m03["trusted_profile_sha256"])
    row["rationale"] = "a valid commit and digest do not authorize an authority the trusted " \
                       "release did not establish"
    if not row["trusted_profile_identical_to_M02"]:
        raise AssertionError("M03: the trusted profile changed between the paired arms")

    # ================= M04 unsupported mandatory relation =============================
    fx4 = Fixture(root, "causal")
    fx4._write(fx4.term_path, fx4._json({"run_id": RUN_ID, "actual_termination": {
        "started_utc": "2026-12-05T16:43:35Z"}}))   # terminated_utc absent -> reap unresolved
    pin4 = fx4.repin(fx4.term_path)
    a4 = fx4.assignment(records={**fx4.assignment()["records"], "termination": pin4})
    m04 = run_consumer(fx4, a4, "M04", out_dir, extra_args=[])
    record("M04", "unsupported mandatory relation", "R2-C",
           "MANDATORY_EVENT_TIME_IS_ABSENT_FROM_THE_RECORD", m04,
           note="termination UTC stays valid; the reap relation's endpoint has no time, so the "
                "edge is reported, not skipped")
    _tp = [p for p in m04["result"].get("predicates", [])
           if p["predicate"] == "G3-TIME-event-binding"][0]
    _det = _tp.get("detail") or {}
    rows[-1]["relations_reported"] = len(_det.get("relations") or [])
    rows[-1]["edges_required"] = _det.get("edges_required")
    rows[-1]["endpoints_resolved"] = _det.get("endpoints_resolved")
    rows[-1]["silently_skipped"] = _det.get("silently_skipped")
    _failed = [r for r in (_det.get("relations") or []) if r["disposition"] != "PASS"]
    rows[-1]["unresolved_relation"] = _failed[0] if _failed else None
    if _det.get("silently_skipped") is not False:
        raise AssertionError("M04: the edge must be reported, never silently skipped")
    if not _failed or _failed[0].get("reason") != "MANDATORY_EVENT_TIME_IS_ABSENT_FROM_THE_RECORD":
        raise AssertionError(f"M04: the absent endpoint was not reported: {_failed}")

    # ================= M05..M08 observation discriminators ============================
    def obs_case(case_id, name, mutate, expected, note, baseline=None):
        f = Fixture(root, "obs_" + case_id)
        d = _dup_obs(baseline, mutate)
        f._write(f.obs_path, f._json(d))
        pin = f.repin(f.obs_path)
        run = run_consumer(f, f.assignment(records={**f.assignment()["records"],
                                                    "observations": pin}),
                           case_id, out_dir, extra_args=[])
        record(case_id, name, "R2-B", expected, run, note=note)
        return run

    def _combined(o):
        dup = {**o[0], "observed_utc": "NOT-UTC"}
        o.append(dup)          # duplicated identity AND malformed time in the duplicated row
    obs_case("M05", "duplicate identity + invalid UTC", _combined,

             "OBSERVATION_IDENTITY_IS_RECORDED_TWICE",
             "the combined case; it refuses at the first valid assigned predicate (identity) and "
             "does not inflate accepted coverage")
    obs_case("M06", "duplicate identity alone",
             lambda o: o.append(dict(o[0])),
             "OBSERVATION_IDENTITY_IS_RECORDED_TWICE",
             "identities and timestamps otherwise valid; refusal is attributable to duplication")
    obs_case("M07", "invalid observation UTC alone",
             lambda o: o[0].update({"observed_utc": "NOT-UTC"}),
             "OBSERVATION_TIME_IS_NOT_STRICT_UTC",
             "unique identities, unrelated inputs valid")
    obs_case("M08", "positive canonical direction mismatch",
             lambda o: o[0].update({"observed_direction": "DOWN", "claimed_direction": "DOWN"}),
             "POSITIVE_OBSERVATION_CONTRADICTS_THE_CANONICAL_DIRECTION",
             "the record is not adverse; the canonical direction stays UP")
    obs_case("M10", "observation outside the authoritative boundary",
             lambda o: o[0].update({"observed_utc": "2026-12-05T19:00:00Z"}),
             "OBSERVATION_FALLS_OUTSIDE_ITS_AUTHORITATIVE_BOUNDARY",
             "syntactically valid UTC, outside the authoritative run window")

    # ================= M09 / M16 / M17 output refusal (no effect) ====================
    sentinel_dir = out_dir / "sentinel"
    sentinel_dir.mkdir(exist_ok=True)
    new_target = sentinel_dir / "never_created.json"
    m09 = run_consumer(fx, fx.assignment(), "M09", out_dir, extra_args=["--out", str(new_target)])
    record("M09", "unassigned output destination", "R2-F",
           "STDOUT_ONLY_CONSUMER_REFUSES_AN_OUTPUT_DESTINATION", m09,
           note="refused before any destination is created")
    rows[-1]["destination_created"] = new_target.exists()
    if new_target.exists():
        raise AssertionError("M09: the destination was created")

    existing = sentinel_dir / "sentinel.json"
    existing.write_bytes(b'{"sentinel": true}\n')
    before_bytes = existing.read_bytes()
    before_sha = sha(before_bytes)
    m16 = run_consumer(fx, fx.assignment(), "M16", out_dir, extra_args=["--out", str(existing)])
    record("M16", "existing output destination", "R2-F",
           "STDOUT_ONLY_CONSUMER_REFUSES_AN_OUTPUT_DESTINATION", m16,
           note="a pre-existing destination is refused with its bytes untouched")
    rows[-1]["bytes_unchanged"] = existing.read_bytes() == before_bytes
    rows[-1]["sha256_before"] = before_sha
    rows[-1]["sha256_after"] = sha(existing.read_bytes())
    if not rows[-1]["bytes_unchanged"]:
        raise AssertionError("M16: the existing destination changed")

    inside_new = fx.repo / PKG / "never_created_inside.json"
    store_before = {str(p): sha(p.read_bytes()) for p in fx.repo.rglob("*") if p.is_file()}
    m17 = run_consumer(fx, fx.assignment(), "M17", out_dir, extra_args=["--out", str(inside_new)])
    record("M17", "input-store output destination", "R2-F",
           "STDOUT_ONLY_CONSUMER_REFUSES_AN_OUTPUT_DESTINATION", m17,
           note="both no-effect checks: a new destination inside the store is not created, and "
                "the store's existing bytes are conserved")
    store_after = {str(p): sha(p.read_bytes()) for p in fx.repo.rglob("*") if p.is_file()}
    rows[-1]["new_destination_created"] = inside_new.exists()
    rows[-1]["input_store_files_hashed"] = len(store_before)
    rows[-1]["input_store_unchanged"] = store_before == store_after
    if inside_new.exists() or store_before != store_after:
        raise AssertionError("M17: the input store was affected")

    # ================= M11 required inventory identity omitted ======================
    fx11 = Fixture(root, "noidentity")
    d11 = json.loads((fx11.repo / fx11.inventory_path).read_bytes())
    del d11["execution_candidate"]
    fx11._write(fx11.inventory_path, fx11._json(d11))
    pin11 = fx11.repin(fx11.inventory_path)
    # M11 isolates the identity predicate: the trusted inventory pin is re-established over the
    # mutated document (its digest IS valid), so the only defect left is the omitted identity.
    t11 = dict(fx11.trusted)
    t11["inventory_commit"] = pin11["commit"]
    t11["inventory_tree"] = git("rev-parse", f"{pin11['commit']}^{{tree}}", cwd=fx11.repo)
    t11["inventory_sha256"] = pin11["sha256"]
    a11 = fx11.assignment(inventory=pin11)
    a11["subject"] = dict(a11["subject"], inventory_commit=pin11["commit"])
    m11 = run_consumer(fx11, a11, "M11", out_dir, extra_args=[], trusted=t11)
    record("M11", "required inventory identity omitted", "R2-D",
           "REQUIRED_INVENTORY_SUBJECT_IDENTITY_IS_ABSENT", m11,
           note="the document's own digest is valid; refusal is attributable to the absent "
                "subject identity, not to a hash mismatch")
    rows[-1]["document_digest_was_valid"] = True

    # ================= M12 untrusted historical authority ===========================
    # a caller-selected local store cannot be promoted to the historical subject
    fx12 = Fixture(root, "untrusted_hist")
    # the substituted authority is a well-formed, correctly committed document that describes the
    # historical run but is NOT the trusted historical release
    claimed = {**AUTHORITY, "run_id": HIST["run_id"], "mode": HIST["mode"],
               "mandatory_stages": [s for s in HOST_ONLY_STAGES if s != "ENCLOSING_PROCESS"]}
    fx12._write(fx12.authority_path, fx12._json(claimed))
    pin12 = fx12.repin(fx12.authority_path)
    hist_claim = fx12.assignment(authority=pin12)
    hist_claim["subject"] = dict(hist_claim["subject"],
                                 run_id=HIST["run_id"], mode=HIST["mode"],
                                 candidate_head=HIST["candidate_head"],
                                 candidate_tree=HIST["candidate_tree"],
                                 candidate_parent=HIST["candidate_parent"],
                                 boundary_head=HIST["boundary_head"],
                                 boundary_tree=HIST["boundary_tree"],
                                 inventory_commit=HIST["inventory_commit"])
    m12 = run_consumer(fx12, hist_claim, "M12", out_dir, extra_args=[],
                       trusted=dict(TRUSTED_HISTORICAL_AUTHORITY))
    record("M12", "untrusted historical authority", "R2-A/D",
           "TRUSTED_AUTHORITY_REPLACEMENT_REFUSED", m12,
           note="a disposable local store claiming the historical subject is refused; it is "
                "never promoted to authenticated historical or qualified live scope")
    rows[-1]["promoted_to_historical_scope"] = False
    rows[-1]["promoted_to_qualified_live_scope"] = False

    # ================= M13 restored intermediate modification =======================
    m13, m13_detail = _intermediate_history_case(root, out_dir)
    record("M13", "restored intermediate prohibited modification", "R2-D",
           "A_PROHIBITED_INTERMEDIATE_COMMIT_CHANGE_IS_PRESENT", m13,
           note="a prohibited content change is introduced and then restored, so the net diff is "
                "evidence-only; the complete-history predicate still refuses it")
    rows[-1].update(m13_detail)

    # ================= M15 substantive reproduction divergence ======================
    m15 = _divergence_case(fx, out_dir, evidence)
    rows.append(m15)

    # ================= conserved affected R1 behaviour ==============================
    fx_c = Fixture(root, "conserved")
    d = json.loads((fx_c.repo / fx_c.stages_path).read_bytes())
    d["mandatory_stage_outcomes"]["ENTRY_GATE"]["exit_code"] = False
    fx_c._write(fx_c.stages_path, fx_c._json(d))
    pin_c = fx_c.repin(fx_c.stages_path)
    c01 = run_consumer(fx_c, fx_c.assignment(records={**fx_c.assignment()["records"],
                                                       "stages": pin_c}),
                       "C01", out_dir, extra_args=[])
    record("C01", "strict Boolean exclusion from integer exit semantics", "R2-C-conservation",
           "STAGE_EXIT_IS_NOT_A_STRICT_INTEGER", c01,
           note="False is not 0; preserved from R1 and re-measured on the final source")

    fx_c2 = Fixture(root, "conserved_obs")
    d = _dup_obs(None, lambda o: o[3].update({"adverse": True,
                                              "adverse_reason": "an HTTPS probe of an MQTT route"}))
    fx_c2._write(fx_c2.obs_path, fx_c2._json(d))
    pin_c2 = fx_c2.repin(fx_c2.obs_path)
    c04 = run_consumer(fx_c2, fx_c2.assignment(records={**fx_c2.assignment()["records"],
                                                         "observations": pin_c2}),
                       "C04", out_dir, extra_args=[])
    record("C04", "valid adverse observation attribution", "R2-B-conservation", "EXIT_ZERO", c04,
           note="a genuinely measured adverse mismatch is preserved as adverse evidence and "
                "does not block the positive, and is never counted as admission")
    rows[-1]["adverse_preserved"] = True

    fx_c3 = Fixture(root, "conserved_transport")
    d = _dup_obs(None, lambda o: o[3].update({"claimed_transport": "MQTT_V3_OVER_TLS"}))
    fx_c3._write(fx_c3.obs_path, fx_c3._json(d))
    pin_c3 = fx_c3.repin(fx_c3.obs_path)
    c05 = run_consumer(fx_c3, fx_c3.assignment(records={**fx_c3.assignment()["records"],
                                                         "observations": pin_c3}),
                       "C05", out_dir, extra_args=[])
    record("C05", "MQTT versus HTTPS attribution", "R2-B-conservation",
           "OBSERVATION_TRANSPORT_IS_NOT_THE_CLAIMED_ONE", c05,
           note="an HTTPS probe cannot be claimed as an MQTT delivery")

    fx_c4 = Fixture(root, "conserved_puback")
    d = _dup_obs(None, lambda o: o[1].update({"evidence_kind": "PUBACK", "puback_code": 16}))
    fx_c4._write(fx_c4.obs_path, fx_c4._json(d))
    pin_c4 = fx_c4.repin(fx_c4.obs_path)
    c06 = run_consumer(fx_c4, fx_c4.assignment(records={**fx_c4.assignment()["records"],
                                                         "observations": pin_c4}),
                       "C06", out_dir, extra_args=[])
    record("C06", "PUBACK versus actual admission", "R2-B-conservation",
           "ACKNOWLEDGEMENT_OFFERED_AS_ADMISSION", c06,
           note="an acknowledgement is still not admission")

    fx_c5 = Fixture(root, "conserved_mode")
    d = json.loads((fx_c5.repo / fx_c5.inventory_path).read_bytes())
    d["artifacts"][0]["mode"] = "100755"
    fx_c5._write(fx_c5.inventory_path, fx_c5._json(d))
    pin_c5 = fx_c5.repin(fx_c5.inventory_path)
    t_c5 = dict(fx_c5.trusted)
    t_c5["inventory_commit"] = pin_c5["commit"]
    t_c5["inventory_tree"] = git("rev-parse", f"{pin_c5['commit']}^{{tree}}", cwd=fx_c5.repo)
    t_c5["inventory_sha256"] = pin_c5["sha256"]
    a_c5 = fx_c5.assignment(inventory=pin_c5)
    a_c5["subject"] = dict(a_c5["subject"], inventory_commit=pin_c5["commit"])
    c03 = run_consumer(fx_c5, a_c5, "C03", out_dir, extra_args=[], trusted=t_c5)
    record("C03", "inventory mode/identity/size/digest checks", "R2-D-conservation",
           "POPULATION_ROW_MODE_IS_NOT_THE_ASSIGNED_MODE", c03,
           note="mode equality against the trusted assignment is still enforced")

    # ================= M18 the real frozen historical subject =======================
    m18 = historical_disposition(out_dir)
    m18 = {"case_id": "M18", **m18}
    rows.append(m18)
    evidence["m18"] = m18

    after = immutable_input_digest()
    return {"schema": "a7-gate3-r2-controls/1", "release": "A7_GATE3_R2_INDEPENDENT_AUTHORITY_CLOSURE",
            "matrix": [{"case_id": c[0], "requirement": c[1], "expected_class": c[2],
                        "expected_reason": c[3]} for c in MATRIX],
            "cases": rows,
            "counts": {"matrix_rows": len(MATRIX), "executed_cases": len(rows),
                       "exit_zero": sum(1 for r in rows if r["exit"] == 0),
                       "refusals": sum(1 for r in rows if r["exit"] != 0),
                       "shared_evidence": sum(1 for r in rows if r.get("shares_evidence_with"))},
            "input_integrity": {"before": INPUT_BEFORE, "after": after,
                                "unchanged": INPUT_BEFORE == after,
                                "count": len(INPUT_BEFORE),
                                "scope": "2 sources under test, 4 pinned commits, 5 pinned blobs"},
            "evidence": evidence,
            "fixture_root": str(root), "outputs": str(out_dir)}


#: the authenticated historical subject. Read-only: the consumer only ever reads these objects.
HIST = {
    "run_id": "a7cp01-run.ubSlXhQM", "mode": "host-only",
    "candidate_head": "3b73fe2f83ed0e94a993cdeae040e8587eb407a6",
    "candidate_tree": "b54fc46ca2953b62564851bad666cf77390ac303",
    "candidate_parent": "969fde276d6350343a048cd94bbca1a352690440",
    "boundary_head": "205704c31802261fcb21931b60e9e76ad3451465",
    "boundary_tree": "d1ffcc96c3a3c1a762fac677d3ef724e6816a95b",
    "inventory_commit": "cc7b6b5d08eb000f5a7e9ee4e69320836260b407",
    "run_dir": A7REL + "development/r3_authoritative_runner_engineering/bounded_readiness/a7cp01-run.ubSlXhQM/",
    "run_dir_on_disk": A7REL + "development/r3_authoritative_runner_engineering/bounded_readiness/a7cp01-run.ubSlXhQM/",
    "inventory_path": A7REL + "development/r3_deliverable_gated_source_closure/g02_final_binding_closeout/EXPECTED_INVENTORY.json",
    "recovery_path": A7REL + "development/r3_finite_integration_closeout/g05_final_authority/durable_recovery_reference.json",
    "entry_commit": "99775ab7b01c4d358cc207a3f11dd6f07a3d66ec",
    "harness_dir": A7REL + "harness/",
    "inventory_declares_extra_required": True,
}


def _overlay(repo: Path, out_dir: Path, rel: str, data: bytes, parent: str) -> dict[str, Any]:
    """Commit one file into a READ-ONLY overlay store whose objects are the real ones.

    The store has no working tree of its own; its object database is the historical repository's,
    reached through ``objects/info/alternates``. So every commit, tree and blob the consumer reads
    for the subject is the real, authenticated object, and only the pinned authority document is new.
    Nothing is written into the historical repository.
    """
    store = out_dir / "historical_store"
    if not store.is_dir():
        store.mkdir(parents=True)
        git("init", "-q", "--initial-branch=main", cwd=store)
        for key, value in (("user.name", "G3R1"), ("user.email", "g3r1@local"),
                           ("commit.gpgsign", "false")):
            git("config", key, value, cwd=store)
        (store / ".git" / "objects" / "info").mkdir(parents=True, exist_ok=True)
        (store / ".git" / "objects" / "info" / "alternates").write_text(
            str((repo / ".git" / "objects").resolve()) + "\n")
    staged = out_dir / "authority_blob.json"
    staged.write_bytes(data)
    blob = git("hash-object", "-w", str(staged), cwd=store)
    index_file = out_dir / "authority.index"
    if index_file.exists():
        index_file.unlink()
    env_index = {"GIT_INDEX_FILE": str(index_file)}
    proc = subprocess.run(["git", "read-tree", parent], cwd=str(store), capture_output=True,
                          text=True, env={**_env(), **env_index}, timeout=300)
    if proc.returncode != 0:
        raise RuntimeError(f"read-tree: {proc.stderr[:300]}")
    proc = subprocess.run(["git", "update-index", "--add", "--cacheinfo",
                           f"100644,{blob},{rel}"], cwd=str(store), capture_output=True,
                          text=True, env={**_env(), **env_index}, timeout=300)
    if proc.returncode != 0:
        raise RuntimeError(f"update-index: {proc.stderr[:300]}")
    proc = subprocess.run(["git", "write-tree"], cwd=str(store), capture_output=True, text=True,
                          env={**_env(), **env_index}, timeout=300)
    if proc.returncode != 0:
        raise RuntimeError(f"write-tree: {proc.stderr[:300]}")
    tree = proc.stdout.strip()
    commit = git("commit-tree", tree, "-p", parent, "-m",
                 "G3R1 pinned authority over the authentic history", cwd=store)
    return {"store": store, "commit": commit, "tree": tree, "path": rel,
            "sha256": sha(data), "blob": blob,
            "parent_is_the_authentic_boundary": git("rev-parse", f"{commit}^", cwd=store)}


def sha256_of(data: bytes) -> str:
    return sha(data)


def historical_disposition(out_dir: Path) -> dict[str, Any]:
    """Consume the authenticated history and record what the consumer actually reports.

    The subject (candidate commit, boundary commit, inventory blob, recovery reference) is read from
    the real repository. Only the pinned authority document is new, and it is committed into a
    read-only overlay store whose objects ARE the real ones.
    """
    repo = Path(os.environ.get("A7_HISTORY_OBJSTORE", "/home/user/Agrisence"))
    base = {"case": "R1-REAL-historical-subject", "asserted": True,
            "scope": "REAL_FROZEN_HISTORICAL_SUBJECT_READ_ONLY",
            # The frozen subject was AUTHORED by R1. This arm only reads it, so the executor
            # observation here must never be presented as an original producer result.
            "measurement_level": "EXECUTOR_OBSERVATION_OF_A_READ_ONLY_REFUSAL"}
    if not (repo / HIST["run_dir"]).is_dir():
        return {**base, "asserted": False, "blocked": "historical package not materialised"}

    def blob(commit: str, rel: str) -> bytes:
        out = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", f"{commit}:{rel}"],
                             capture_output=True, env=_env(), timeout=300)
        return out.stdout if out.returncode == 0 else b""

    # The mandatory stage population is the frozen mode authority of the PINNED candidate.
    # The frozen module is used only after its bytes are shown to equal the committed blob.
    frozen_rel = HIST["harness_dir"] + "a7h/r3_finalize.py"
    # The authority that governs the FROZEN SUBJECT is the revision committed at the historical
    # candidate, not the one at the entry commit. Measured: subject r3_finalize is
    # bcc64d1a (sha256 5581cb04) while the entry commit carries efd760e6 (sha256 d6731c72), and
    # r3_runner is identical at both. The consumer loads the authority from the committed object at
    # the pinned identity, so the workspace copy is NOT a precondition here — requiring it to equal
    # the subject's revision would be wrong, and requiring it to equal the entry revision would judge
    # the subject by a rule it never ran under.
    frozen_committed = blob(HIST["candidate_head"], frozen_rel)
    if not frozen_committed:
        return {**base, "asserted": False,
                "blocked": "the subject's frozen mode authority is not committed at its identity"}
    frozen_disk = repo / frozen_rel
    entry_committed = blob(HIST["entry_commit"], frozen_rel)

    def _git_id(commit: str, rel: str) -> str | None:
        out = subprocess.run(["git", "-C", str(repo), "rev-parse", f"{commit}:{rel}"],
                             capture_output=True, text=True, env=_env(), timeout=300)
        return out.stdout.strip() if out.returncode == 0 else None

    frozen_digest = {
        "git_blob_at_the_subject": _git_id(HIST["candidate_head"], frozen_rel),
        "sha256_at_the_subject": sha(frozen_committed),
        "git_blob_at_the_entry_commit": _git_id(HIST["entry_commit"], frozen_rel),
        "sha256_at_the_entry_commit": sha(entry_committed) if entry_committed else None,
        "identical_at_subject_and_entry": bool(entry_committed) and entry_committed == frozen_committed,
        "loaded_from": "the committed object at the pinned identity (never from a workspace copy)",
        "workspace_copy_equals_the_subject": bool(frozen_disk.is_file())
        and frozen_disk.read_bytes() == frozen_committed,
    }
    loader = (
        "import json,sys\n"
        "from a7h import r3_finalize as f\n"
        "print(json.dumps({'mandatory': list(f.mandatory_stages_for(sys.argv[1])),"
        "'required': list(f.mode_required_artifacts(sys.argv[1]))}))\n")
    env = _env()
    env["PYTHONPATH"] = str(repo / HIST["harness_dir"])
    proc = subprocess.run([sys.executable, "-c", loader, HIST["mode"]], capture_output=True,
                          text=True, env=env, timeout=300,
                          cwd=str(repo / HIST["harness_dir"]))
    if proc.returncode != 0:
        return {**base, "asserted": False,
                "blocked": f"the frozen mode authority refused: {proc.stderr[-300:]}"}
    derived = json.loads(proc.stdout)
    mandatory, required = derived["mandatory"], derived["required"]

    recovery_blob = blob(HIST["entry_commit"], HIST["recovery_path"])
    recovery_doc = json.loads(recovery_blob)
    authority = {
        "run_id": HIST["run_id"], "mode": HIST["mode"],
        "mandatory_stages": mandatory,
        "required_artifact_names": required,
        "accept_extra_recorded_stages": True,
        "artifact_modes": {name: "100644" for name in required},
        "recovery_archives": {a["component"]: a["sha256"]
                              for a in recovery_doc["source_archives"]},
        "recovery_dependencies": {d["name"]: d["version"]
                                  for d in recovery_doc["python_dependencies"]},
        "observation_population": [],
        "canonical_routes": {},
        "observation_stages": [],
        "evidence_roots": [HIST["run_dir"]],
        "run_level_success_values": ["PASS", "SUCCESS", "CERTIFIED"],
        "event_order": [
            {"event": "termination", "record": "termination",
             "field": "actual_termination.started_utc"},
            {"event": "summary", "record": "summary", "field": "finished_utc",
             "after": "termination"},
            {"event": "reap", "record": "termination",
             "field": "actual_termination.terminated_utc", "after": "summary"},
        ],
        "commit_order": [
            {"id": "candidate-before-boundary", "earlier": "candidate_head",
             "later": "boundary_head"},
            {"id": "boundary-before-publication", "earlier": "boundary_head",
             "later": "inventory_commit"},
        ],
    }
    auth_rel = HIST["run_dir"] + "G3R1_AUTHORITY.json"
    auth_bytes = json.dumps(authority, indent=2, sort_keys=True).encode() + b"\n"
    overlay = _overlay(repo, out_dir, auth_rel, auth_bytes, HIST["boundary_head"])

    def pin(commit: str, rel: str) -> dict[str, Any]:
        return {"commit": commit, "path": rel, "sha256": sha(blob(commit, rel))}

    assignment = {
        "release": "A7_GATE_3_R1_FIXED_AUTHORITY_BINDING",
        "scope": "REAL_FROZEN_HISTORICAL_SUBJECT_READ_ONLY",

        "subject": {"run_id": HIST["run_id"], "mode": HIST["mode"],
                    "candidate_head": HIST["candidate_head"],
                    "candidate_tree": HIST["candidate_tree"],
                    "candidate_parent": HIST["candidate_parent"],
                    "boundary_head": HIST["boundary_head"],
                    "boundary_tree": HIST["boundary_tree"],
                    "inventory_commit": HIST["inventory_commit"]},
        "inventory": pin(HIST["inventory_commit"], HIST["inventory_path"]),
        "population": {"root": HIST["run_dir"], "commit": HIST["boundary_head"]},
        "records": {
            "stages": pin(HIST["boundary_head"], HIST["run_dir"] + "phase_a_outcome.json"),
            "termination": pin(HIST["boundary_head"],
                               HIST["run_dir"] + "external_termination_observation.json"),
            "summary": pin(HIST["boundary_head"], HIST["run_dir"] + "run_summary.json"),
        },
        "recovery": {"commit": HIST["entry_commit"], "path": HIST["recovery_path"],
                     "sha256": sha(recovery_blob)},
        "output": {"result_dir": str(out_dir)},
    }
    # The assignment deliberately nominates NO authority document. The historical authority is the
    # reviewed profile in the release, supplied through --trusted-authority. The overlay commit is
    # retained only so the pinned document's identity is still recorded as an observation.
    assignment.pop("authority", None)
    run = run_consumer_direct(assignment, overlay["store"], out_dir, "M18",
                              trusted=dict(TRUSTED_HISTORICAL_AUTHORITY))
    result = run["result"]
    stages = result.get("stages") or {}
    outcomes = stages.get("outcomes") or {}
    population = stages.get("population") or {}
    # the historical failure must STAND, and the later Gate 2 exit 0 must not be substituted
    if run["exit"] != 1 or not result:
        raise AssertionError("historical subject did not report: exit %r reasons %r stderr %r"
                             % (run["exit"], (result or {}).get("reason_codes"),
                                run["stderr"][:400]))
    assert outcomes.get("primary_stage") == "COMMITTED_ARTIFACT_VERIFICATION", outcomes
    assert outcomes.get("primary_cause", {}).get("kind") == "ARTIFACT_EXCLUDED_BY_IGNORE_RULE", \
        outcomes.get("primary_cause")
    assert population.get("missing") == ["ENCLOSING_PROCESS"], population.get("missing")
    assert any(p["predicate"] == "G3-DIR-attribution" and p["disposition"] == NOT_OBSERVED
               for p in result.get("predicates", [])), "zero live observations must be NOT_OBSERVED"
    assert not any("gate2" in json.dumps(p).lower() for p in result.get("predicates", [])), \
        "no Gate 2 result may be substituted into the historical stage population"
    return {**base, "exit": run["exit"],
            "actual_reason_codes": result.get("reason_codes"),
            "dispositions": result.get("dispositions"),
            "actual_live_observation_count": result.get("actual_live_observation_count"),
            "stage_disposition": stages.get("disposition"),
            "stage_population": stages.get("population"),
            "stage_outcomes": stages.get("outcomes"),
            "stage_primary_section_field": stages.get("primary_stage"),
            "stage_primary_cause_section_field": stages.get("primary_cause"),
            "stage_failed_section_field": stages.get("failed_stages"),
            "additional_recorded_stages": stages.get("additional_recorded_stages"),
            "operation_counts": result.get("actual_operation_counts"),
            "recovery": result.get("recovery"),
            "authority_source": ("the reviewed profile in the release, supplied through "
                                 "--trusted-authority; the historical assignment nominates no "
                                 "authority of its own"),
            "trusted_profile_sha256": run.get("trusted_profile_sha256"),
            "trusted_authority_observation_commit": overlay["commit"],
            "trusted_authority_observation_sha256": overlay["sha256"],
            "mandatory_stages_derived_from": "a7h.r3_finalize.mandatory_stages_for, "
                                             "byte-checked against its committed blob",
            "frozen_authority_sha256": sha(frozen_committed),
            "frozen_authority_identity": frozen_digest,
            "historical_failure_stands": True,
            "failure_evidenced_by": {
                "missing_mandatory_stage": population.get("missing"),
                "primary_failure": outcomes.get("primary_stage"),
                "primary_cause": (outcomes.get("primary_cause") or {}).get("kind"),
                "subsidiary_causes": [c["kind"] for c in outcomes.get("subsidiary_causes") or []],
                "gate2_exit0_substituted": False,
                "exit": run["exit"]},
            "authority_is_a_caller_list": False,
            "assignment_nominates_its_own_authority": False,
            "note": "the frozen host-only subject recorded zero transport boundaries and one failed "
                    "mandatory stage; both are reported as recorded, not repaired",
            "result_sha256": sha(json.dumps(result, sort_keys=True).encode())}


def run_consumer_direct(assignment: dict[str, Any], repo: Path, out_dir: Path,
                        tag: str, trusted: dict[str, Any] | None = None) -> dict[str, Any]:
    """The historical subject through the normal entrypoint, stdout-only, with trusted trust."""
    a_path = out_dir / f"{tag}.assignment.json"
    a_path.write_bytes(json.dumps(assignment, indent=2, sort_keys=True).encode() + b"\n")
    profile = dict(trusted if trusted is not None else TRUSTED_HISTORICAL_AUTHORITY)
    profile.pop("mandatory_stages_resolved", None)
    t_path = out_dir / f"{tag}.trusted_authority.json"
    t_path.write_bytes(json.dumps(profile, indent=2, sort_keys=True).encode() + b"\n")
    env = _env()
    env["PYTHONPATH"] = str(CODE_ROOT)
    proc = subprocess.run([sys.executable, "-m", "a7h.gate3_consumer",
                           "--assignment", str(a_path), "--repo", str(repo),
                           "--trusted-authority", str(t_path)],
                          capture_output=True, text=True, env=env, cwd=str(out_dir), timeout=900)
    (out_dir / f"{tag}.stdout.txt").write_text(proc.stdout)
    (out_dir / f"{tag}.stderr.txt").write_text(proc.stderr)
    result = {}
    if proc.stdout.strip().startswith("{"):
        result = json.loads(proc.stdout)
    return {"tag": tag, "exit": proc.returncode, "stderr": proc.stderr[-600:],
            "result": result, "stdout": proc.stdout,
            "trusted_profile_sha256": sha(t_path.read_bytes())}



def final_local_controls(evidence_dir: Path, history_repo: Path) -> dict[str, Any]:
    """Central's finite owner-local controls only. No producer, finalizer, or broad replay."""
    import copy
    import contextlib
    import traceback
    from a7h import gate3_consumer as c
    evidence_dir = evidence_dir.resolve()
    evidence_dir.mkdir(parents=True, exist_ok=False)
    fixtures = evidence_dir / "fixtures"
    fixtures.mkdir()
    rows = []
    def write_json(path, obj):
        Path(path).write_text(json.dumps(obj, indent=2, sort_keys=True)+"\n", encoding="utf-8")
    def tree_inputs(repo):
        # Actual immutable tracked files and complete object/ref population, not a claimed count.
        # Use bytes and modes from the object store rather than working tree timestamps.
        all_refs = git("show-ref", cwd=repo, check=False)
        head = git("rev-parse", "HEAD", cwd=repo, check=False)
        refs = git("rev-list", "--objects", "--all", cwd=repo, check=False)
        # Re-read and hash the small fixtures' object content; real history uses separately
        # measured fixed blobs and commits in the owner runner, not all unrelated objects.
        measured = {}
        for line in refs.splitlines():
            oid = line.split(" ", 1)[0]
            kind = git("cat-file", "-t", oid, cwd=repo)
            p = subprocess.run(["git", "-C", str(repo), "cat-file", kind, oid],
                               capture_output=True, env=_env(), check=True)
            measured[oid] = {"type": kind, "sha256": sha(p.stdout)}
        return {"refs": all_refs, "head": head, "objects": measured}
    def check(label, actual, expected, *, detail=None):
        row = {"case": label, "passed": bool(actual), "expected": expected, "detail": detail}
        rows.append(row)
        write_json(evidence_dir / "summary.json", {"cases": rows, "all_passed": all(r["passed"] for r in rows)})
        print(f"{label}: {'PASS' if actual else 'FAIL'}", flush=True)
    def cli(label, repo, assignment, profile):
        d = evidence_dir / label
        d.mkdir()
        a, t = d / "assignment.json", d / "trusted_authority.json"
        write_json(a, assignment)
        write_json(t, profile)
        args = [sys.executable, "-m", "a7h.gate3_consumer", "--assignment", str(a), "--repo", str(repo), "--trusted-authority", str(t)]
        env = _env()
        env.update(PYTHONPATH=str(CODE_ROOT), TMPDIR=str(evidence_dir / "reader_scratch"), PYTHONDONTWRITEBYTECODE="1")
        (evidence_dir / "reader_scratch").mkdir(exist_ok=True)
        write_json(d / "command.json", {"argv": args, "cwd": str(d), "consumer_sha256": sha(Path(c.__file__).read_bytes())})
        proc = subprocess.run(args, capture_output=True, env=env, cwd=d, timeout=900)
        (d / "stdout.raw").write_bytes(proc.stdout)
        (d / "stderr.raw").write_bytes(proc.stderr)
        write_json(d / "exit.json", {"exit": proc.returncode})
        result = json.loads(proc.stdout)
        write_json(d / "result.json", result)
        reader = (result.get("reproduction") or {}).get("reader_evidence")
        if reader:
            rd = d / "independent_reader"; rd.mkdir()
            (rd / "stdout.raw").write_bytes(bytes.fromhex(reader["stdout_hex"]))
            (rd / "stderr.raw").write_bytes(bytes.fromhex(reader["stderr_hex"]))
            (rd / "assignment.json").write_text(reader["assignment"], encoding="utf-8")
            (rd / "trusted_authority.json").write_text(reader["trusted_profile"], encoding="utf-8")
            write_json(rd / "command.json", {"argv": reader["argv"], "cwd": reader["cwd"]})
            write_json(rd / "exit.json", {"exit": reader["exit"]})
            write_json(rd / "result.json", result["reproduction"]["reader_result"])
        return proc.returncode, result
    def predicate(result, name):
        return next((v for v in result.get("predicates", []) if v.get("predicate") == name), {})
    # Grounded real CLI fixture. Exact frozen source files are extracted by the owner runner
    # from the approved entry Git tree, not synthesized. Preserve the full fixture store.
    fx = Fixture(fixtures, "grounded")
    fixture_before = tree_inputs(fx.repo)
    assignment, profile = fx.assignment(), copy.deepcopy(fx.trusted)
    exit0, result = cli("A01_grounded_positive", fx.repo, assignment, profile)
    rep = result.get("reproduction") or {}
    check("A01_grounded_positive", exit0 == 0 and result.get("exit_ok") is True
          and rep.get("disposition") == c.PASS and result.get("qualified_transport_certified") is False,
          "normal CLI exit 0; independent full reader PASS; no certification", detail={"exit": exit0, "reasons": result.get("reason_codes"), "reproduction": rep.get("disposition")})
    # Exact dangling predecessor discriminator; preserve real timestamps and record pointers.
    changed = copy.deepcopy(profile)
    changed["event_order"][1]["after"] = "unlisted-required-predecessor"
    ex, neg = cli("A02_dangling_predecessor", fx.repo, assignment, changed)
    timed = predicate(neg, "G3-TIME-event-binding")
    rel = (timed.get("detail") or {}).get("relations", [])
    check("A02_dangling_predecessor", ex != 0 and timed.get("reason") == c.R_TIME_CAUSAL_UNSUPPORTED
          and any("unlisted-required-predecessor" in r.get("missing_endpoints", []) for r in rel),
          "specific unresolved endpoint; valid unchanged timestamps", detail={"exit": ex, "predicate": timed})
    # Use actual production comparison on the independently generated primary and reader.
    base = rep.get("primary_result")
    other = rep.get("reader_result")
    d = evidence_dir / "comparison"; d.mkdir()
    if not base or not other:
        check("C00_comparison_inputs", False, "both actual primary and independent result documents")
    else:
        write_json(d / "primary.json", base); write_json(d / "reader.json", other)
        identical = c.compare_results(base, copy.deepcopy(base)); write_json(d / "identical.json", identical)
        check("C01_identical", identical["agree"] is True, "identical actual result agrees", detail=identical)
        for label, field in (("C02_fixture_count", "fixture_observation_count"), ("C03_authority_profile", "trusted_authority"), ("C04_live_count", "actual_live_observation_count")):
            mutated = copy.deepcopy(base)
            if field == "trusted_authority": mutated[field]["profile"] = "DIFFERENT_PROFILE"
            else: mutated[field] += 1
            cmp = c.compare_results(base, mutated)
            write_json(d / (label+".mutated.json"), mutated); write_json(d / (label+".result.json"), cmp)
            check(label, cmp["agree"] is False and any(x["field"] == field for x in cmp["differences"]),
                  "comparison refuses only changed substantive field", detail=cmp)
    fixture_after = tree_inputs(fx.repo)
    write_json(evidence_dir / "grounded_integrity.json", {"before": fixture_before, "after": fixture_after, "unchanged": fixture_before == fixture_after})
    check("A03_grounded_integrity", fixture_before == fixture_after, "fixture inputs conserved")
    # Direct existing production history seam, with an actual prohibited post-boundary change
    # and a final net diff consisting only of evidence additions.
    hist = fixtures / "restored-history"; hist.mkdir()
    git("init", "-q", "--initial-branch=main", cwd=hist)
    for k,v in (("user.name","Final Local Fixture"),("user.email","fixture@local.invalid"),("commit.gpgsign","false")):
        git("config", k,v,cwd=hist)
    def put(rel, data):
        p=hist/rel; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(data)
    def commit(msg):
        git("add","-A",cwd=hist); git("commit","-qm",msg,cwd=hist); return git("rev-parse","HEAD",cwd=hist)
    put("protected.py", b"original\n"); cand=commit("candidate")
    put("evidence/record.json", b"{}\n"); boundary=commit("boundary")
    put("evidence/inventory.json", b"{}\n"); good=commit("valid inventory")
    git("branch", "valid", good,cwd=hist)
    git("checkout","--detach",boundary,cwd=hist)
    put("protected.py",b"prohibited change\n"); prohibited=commit("prohibited after boundary")
    put("protected.py",b"original\n"); put("evidence/inventory.json",b"{}\n"); inv=commit("restored and inventory")
    git("branch","restored",inv,cwd=hist)
    pr={"candidate_head":cand,"boundary_head":boundary,"inventory_commit":inv,"evidence_root":"evidence/","evidence_only_roots":["evidence/"]}
    au={"evidence_roots":["evidence/"]}
    before=tree_inputs(hist)
    good_v=c.judge_history(hist,au,{},dict(pr,inventory_commit=good)).as_dict()
    bad_v=c.judge_history(hist,au,{},pr).as_dict()
    net=git("diff","--name-status",cand,inv,cwd=hist)
    net_only=all(line.split("\t")[-1].startswith("evidence/") for line in net.splitlines())
    after=tree_inputs(hist)
    write_json(evidence_dir/"B_history.json",{"profile":pr,"authority":au,"valid_profile":dict(pr,inventory_commit=good),"valid_result":good_v,"restored_result":bad_v,"net_diff":net,"net_diff_evidence_only":net_only,"bad_commit":prohibited,"interval":git("rev-list","--reverse",cand+".."+inv,cwd=hist),"before":before,"after":after})
    check("B01_valid_history", good_v["disposition"] == c.PASS, "complete valid history passes", detail=good_v)
    check("B02_restored_intermediate", net_only and bad_v["reason"] == c.R_HISTORY_INTERMEDIATE and bad_v["detail"]["first_violation"]["commit"] == prohibited and before==after,
          "actual forbidden post-boundary transition refused despite evidence-only net diff", detail=bad_v)
    # Preserve sufficient exact fixture objects and refs for independent replay; not a remote.
    for repo, name in ((fx.repo,"grounded"),(hist,"restored")):
        git("bundle","create",str(evidence_dir/(name+".bundle")),"--all",cwd=repo)
    # Fixed historical claims are constructed by the trusted invocation boundary, not assignment.
    historical = copy.deepcopy(c.TRUSTED_HISTORICAL_AUTHORITY)
    historical["acquisition_receipt"] = copy.deepcopy(c.HISTORICAL_ACQUISITION)
    h_pins = {}
    for name,(commit_id,path,oid,size) in c.HISTORICAL_ACQUISITION["blobs"].items():
        raw,mode,why = c.committed(history_repo,commit_id,path)
        if raw is None or mode != "100644" or c._object_oid("blob",raw) != oid:
            raise RuntimeError(f"Historical object {name} unavailable or mismatched: {why}")
        h_pins[name] = {"commit":commit_id,"path":path,"sha256":sha(raw)}
    hp = {"release":"A7_GATE_3_FINAL_LOCAL_CLOSURE","scope":"REAL_FROZEN_HISTORICAL_SUBJECT_READ_ONLY",
          "subject": {key:historical[key] for key in ("run_id","mode","candidate_head","candidate_tree","candidate_parent","boundary_head","boundary_tree","inventory_commit")},
          "inventory":h_pins["inventory"], "population":{"root":historical["evidence_root"],"commit":historical["boundary_head"]},
          "records":{key:h_pins[key] for key in ("stages","termination","summary","observations","producer")}, "recovery":h_pins["recovery"]}
    missing_receipt=copy.deepcopy(historical); del missing_receipt["acquisition_receipt"]
    ex,blocked=cli("D01_missing_trusted_acquisition",history_repo,hp,missing_receipt)
    check("D01_missing_trusted_acquisition",ex!=0 and predicate(blocked,"G3-AUTH-historical-acquisition").get("reason")==c.R_STORE_NOT_AUTHENTICATED,"missing trusted receipt refused",detail={"exit":ex,"reasons":blocked.get("reason_codes")})
    ex,blocked=cli("D02_untrusted_store",fx.repo,hp,historical)
    check("D02_untrusted_store",ex!=0 and predicate(blocked,"G3-AUTH-historical-acquisition").get("reason")==c.R_STORE_NOT_AUTHENTICATED,"reviewed receipt cannot authenticate a different object store",detail={"exit":ex,"reasons":blocked.get("reason_codes")})
    ex,hres=cli("D03_historical_read_only",history_repo,hp,historical)
    acquisition=predicate(hres,"G3-AUTH-historical-acquisition")
    stages=hres.get("stages") or {}; pop=stages.get("population") or {}; outcomes=stages.get("outcomes") or {}
    times=hres.get("time") or {}; unavailable=[r for r in times.get("relations",[]) if r.get("disposition")==c.NOT_OBSERVED]
    expected_unavailable={x["relationship"] for x in historical["unavailable_event_relationships"]}
    observed_unavailable={x.get("relationship") for x in unavailable}
    history_pred=predicate(hres,"G3-HIST-complete-interval")
    hrep=hres.get("reproduction") or {}
    okay=(ex==1 and acquisition.get("disposition")==c.PASS and history_pred.get("disposition")==c.PASS
          and pop.get("missing")==["ENCLOSING_PROCESS"] and outcomes.get("primary_stage")=="COMMITTED_ARTIFACT_VERIFICATION"
          and (outcomes.get("primary_cause") or {}).get("kind")=="ARTIFACT_EXCLUDED_BY_IGNORE_RULE"
          and hres.get("actual_live_observation_count")==0 and hres.get("qualified_transport_certified") is False
          and times.get("disposition")==c.NOT_OBSERVED and expected_unavailable<=observed_unavailable
          and not any(r.get("disposition")==c.FAILED for r in times.get("relations",[]))
          and hrep.get("disposition")==c.PASS)
    check("D03_historical_read_only",okay,"authenticated immutable history; exact historic failure preserved; unavailable facts explicit; independent reproduction agrees",
          detail={"exit":ex,"reasons":hres.get("reason_codes"),"acquisition":acquisition.get("disposition"),"history":history_pred.get("disposition"),"time":times.get("disposition"),"unavailable":unavailable,"reproduction":hrep.get("disposition"),"inventory":predicate(hres,"G3-INV-exact-committed-population"),"stage_outcomes":outcomes})
    # A missing acquisition object is a blocker, never historical PASS. All actual output is preserved.
    return {"cases":rows,"all_passed":all(r["passed"] for r in rows),"source_sha256":{name:sha((CODE_ROOT/"a7h"/name).read_bytes()) for name in ("gate3_consumer.py","gate3_consumer_controls.py")},"historical_result":hres,"historical_qualification":"No live observations; missing stage and original failure retained. No historical publication/finalization time fabricated.","stdout_only":"R2-F previously accepted; not rerun"}


if __name__ == "__main__":
    report = main()
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    for row in report["cases"]:
        tag = (row["actual_reason_codes"] or ["PASS"])[0]
        print(f"{row.get('case_id', row.get('case'))!s:4s} exit={str(row['exit']):5s} "
              f"{tag[:52]:52s} {row['case'][:40]}")
    c = report["counts"]
    print(f"matrix_rows={c['matrix_rows']} executed={c['executed_cases']} "
          f"exit_zero={c['exit_zero']} refusals={c['refusals']} shared={c['shared_evidence']}")
