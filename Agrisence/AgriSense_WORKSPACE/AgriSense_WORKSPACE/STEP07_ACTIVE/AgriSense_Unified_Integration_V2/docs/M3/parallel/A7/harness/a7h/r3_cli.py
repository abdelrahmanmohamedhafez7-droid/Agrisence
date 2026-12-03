"""A7-CP01-R3-F: the connected command-line driver.

Every stage below is a real operation against real processes and real files. The ``Runner`` enforces
that a mandatory failure in any earlier stage prevents later success-only stages, and the enclosing
exit code comes from ``Runner.certify()`` rather than from whichever stage happened to run last.

Modes
-----
``host-only``
    Runs the gate, collection, the host-only control population, semantic verification and the
    evidence gates. No broker, no namespace, no runtime-dependent dispatch.

``readiness``
    Runs the full connected stage list: gate, runtime qualification, adapter build, namespace
    setup, collection, producer, wrapper, logger, post-run integrity, verifier, cleanup, evidence.
    The result is explicitly a bounded readiness result and never an acceptance claim.

``authoritative``
    Refused by ``run_a7_r3.sh`` before this module is reached unless a Central R4 authorization
    record binds this candidate. This module still refuses on its own, so the shell guard is not the
    only defence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from . import r3_evidence, r3_gate, r3_runner, r3_verify

HARNESS = Path(__file__).resolve().parent.parent
A7_ROOT = HARNESS.parent
EVIDENCE_ROOT = A7_ROOT / "development" / "r3_authoritative_runner_engineering"

#: The finite control population executed by the bounded readiness path.
#:
#: This is *not* the complete final authoritative population (that is R4's population, recorded in
#: the control manifest). It is the set of controls directly affected by the runner engineering plus
#: the accepted selected-transport controls the readiness path depends on.
#: Population that requires no broker, no namespace and no qualified runtime.
HOST_ONLY_POPULATION: tuple[str, ...] = (
    "tests/test_20_r3_runner_engineering.py",
    "tests/test_07_acl_preflight.py",
)

#: Population additionally executed when a qualified runtime is assigned. These controls start real
#: brokers and receivers inside a distinct network namespace, so they cannot run host-only.
RUNTIME_POPULATION: tuple[str, ...] = HOST_ONLY_POPULATION + (
    "tests/test_06_private_root.py",
    "tests/test_12_supported_profile.py",
    "tests/test_13_supported_tls.py",
)

#: Default readiness population. ``test_19`` is deliberately excluded: its assertions read the
#: preserved R2 published evidence, so it belongs to the final authoritative population where that
#: evidence is part of the verified package, not to a bounded readiness run.
READINESS_POPULATION: tuple[str, ...] = RUNTIME_POPULATION


def _utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def child_env() -> dict[str, str]:
    """Environment for child pytest/logger processes.

    The ambient ``PYTHONPATH`` is preserved rather than replaced, so a child sees exactly the same
    importable toolchain the parent does.
    """
    parts = [str(HARNESS)]
    for extra in (os.environ.get("PYTHONPATH"), os.environ.get("A7_PYLIB")):
        if extra:
            parts.extend(p for p in extra.split(os.pathsep) if p)
    deduped: list[str] = []
    for p in parts:
        if p not in deduped:
            deduped.append(p)
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(deduped)
    return env


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# runtime qualification probe (R3-A4)
# ---------------------------------------------------------------------------
def runtime_probe(toolchain_root: Path) -> dict[str, Any]:
    """Measure the qualified runtime instead of trusting a pointer file."""
    obs: dict[str, Any] = {"toolchain_root": str(toolchain_root), "qualified": False}
    mosq = toolchain_root / "toolchain" / "mosquitto" / "sbin" / "mosquitto"
    ossl = toolchain_root / "toolchain" / "openssl" / "bin" / "openssl"
    plugin = toolchain_root / "plugin" / "a7_identity_forward.so"
    pylib = toolchain_root / "pylib"
    for label, path in (("mosquitto", mosq), ("openssl", ossl), ("plugin", plugin)):
        obs[f"{label}_path"] = str(path)
        obs[f"{label}_present"] = path.is_file()
        if path.is_file():
            obs[f"{label}_sha256"] = _sha256(path)
    if mosq.is_file():
        proc = subprocess.run([str(mosq), "-h"], capture_output=True, text=True, timeout=60)
        m = re.search(r"mosquitto version (\d+\.\d+\.\d+)", proc.stdout + proc.stderr)
        obs["mosquitto"] = m.group(1) if m else None
    if ossl.is_file():
        proc = subprocess.run([str(ossl), "version"], capture_output=True, text=True, timeout=60)
        m = re.search(r"OpenSSL (\d+\.\d+\.\d+)", proc.stdout)
        obs["openssl"] = m.group(1) if m else None
    obs["python"] = ".".join(str(v) for v in sys.version_info[:3])
    imports: dict[str, str | None] = {}
    for mod in ("paho.mqtt.client", "jsonschema", "rfc8785", "pytest"):
        try:
            __import__(mod)
            imports[mod] = "importable"
        except Exception as exc:  # recorded, never hidden
            imports[mod] = f"{type(exc).__name__}"
    obs["imports"] = imports
    if pylib.is_dir():
        obs["pylib_entries"] = sorted(p.name for p in pylib.iterdir() if p.is_dir())[:40]
    obs["qualified"] = bool(
        obs.get("mosquitto_present") and obs.get("openssl_present")
        and all(v == "importable" for v in imports.values())
    )
    return obs


# ---------------------------------------------------------------------------
# stage builders
# ---------------------------------------------------------------------------
def _gate_stage(assignment: r3_gate.Assignment, *, repo: Path, toolchain_root: str | None,
                run_root: str | None, include_runtime: bool) -> r3_runner.Stage:
    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        gate = r3_gate.EntryGate(
            assignment, repo_root=repo, toolchain_root=toolchain_root, run_root=run_root,
            runtime_probe=(lambda: runtime_probe(Path(toolchain_root)))
            if toolchain_root else None,
        )
        try:
            result = gate.require(include_runtime=include_runtime)
        except r3_gate.GateRefused as exc:
            res = exc.result.as_dict()
            (runner.run_dir / "entry_gate.json").write_text(
                json.dumps(res, indent=2) + "\n", encoding="utf-8")
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_ENTRY_GATE, attempted=True, exit_code=1, ok=False,
                reason=res["reason_code"], detail=f"refused at {res['failed_check']}",
                observed={"failed_check": res["failed_check"], "reason_code": res["reason_code"]})
        res = result.as_dict()
        (runner.run_dir / "entry_gate.json").write_text(
            json.dumps(res, indent=2) + "\n", encoding="utf-8")
        runner.context["gate"] = res
        runner.context["source_inventory"] = next(
            (c["observed"] for c in res["checks"] if c["check_id"] == "source_inventory"), {})
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_ENTRY_GATE, attempted=True, exit_code=0, ok=True, reason="OK",
            observed={"checks_passed": len(res["checks"]),
                      "source_inventory": runner.context["source_inventory"]})
    return r3_runner.Stage(r3_runner.ST_ENTRY_GATE, action)


def _collect_stage(population: tuple[str, ...]) -> r3_runner.Stage:
    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        out = runner.run_dir / "collection.txt"
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", *population, "--collect-only", "-q",
             "-p", "no:cacheprovider"],
            cwd=str(HARNESS), capture_output=True, text=True, timeout=600,
            env=child_env(),
        )
        out.write_text(proc.stdout + proc.stderr, encoding="utf-8")
        node_count = sum(1 for l in proc.stdout.splitlines()
                         if l.strip().startswith("tests/") and "::" in l)
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_TEST_COLLECTION, attempted=True,
            exit_code=proc.returncode, ok=proc.returncode == 0,
            reason="OK" if proc.returncode == 0 else "COLLECTION_FAILED",
            observed={"collected_lines": node_count, "output": str(out.relative_to(runner.run_dir))})
    return r3_runner.Stage(r3_runner.ST_TEST_COLLECTION, action)


def _producer_stage(population: tuple[str, ...]) -> r3_runner.Stage:
    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", *population, "-p", "no:cacheprovider",
             "-q", "--tb=short", "-o", f"cache_dir={runner.run_dir}/pytest_cache"],
            cwd=str(HARNESS), capture_output=True, text=True, timeout=3600,
            env=child_env(),
        )
        log = runner.run_dir / "producer.log"
        log.write_text(proc.stdout + "\n--- stderr ---\n" + proc.stderr, encoding="utf-8")
        (runner.run_dir / "pytest_exit.txt").write_text(str(proc.returncode), encoding="utf-8")
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_TEST_PRODUCER, attempted=True, exit_code=proc.returncode,
            ok=proc.returncode == 0,
            reason="OK" if proc.returncode == 0 else "TEST_PRODUCER_NONZERO",
            child_exit=proc.returncode,
            observed={"output": str(log.relative_to(runner.run_dir)),
                      "tail": proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""})
    return r3_runner.Stage(r3_runner.ST_TEST_PRODUCER, action)


def _wrapper_stage(population: tuple[str, ...]) -> r3_runner.Stage:
    """A genuinely separate wrapper process around the producer.

    The wrapper is a distinct child (a real subprocess) so that its exit is independently observed
    and can be compared with both the producer exit and any child-written exit file. That comparison
    is what makes CONTRADICTORY_CHILD_AND_WRAPPER_RESULTS a real detection rather than a claim.
    """

    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        script = runner.run_dir / "producer_wrapper.py"
        script.write_text(
            "import subprocess, sys\n"
            "cmd = [sys.executable, '-m', 'pytest', *sys.argv[1:], '-p', 'no:cacheprovider', '-q']\n"
            "proc = subprocess.run(cmd, cwd=sys.argv[0] and None)\n"
            "sys.exit(proc.returncode)\n",
            encoding="utf-8",
        )
        proc = subprocess.run(
            [sys.executable, str(script), *population], cwd=str(HARNESS),
            capture_output=True, text=True, timeout=3600,
            env=child_env(),
        )
        wrapper_exit = proc.returncode
        child_written = None
        exit_file = runner.run_dir / "pytest_exit.txt"
        if exit_file.is_file():
            child_written = exit_file.read_text(encoding="utf-8").strip()
        (runner.run_dir / "wrapper_exit.txt").write_text(str(wrapper_exit), encoding="utf-8")
        obs = {"wrapper_exit": wrapper_exit, "child_written_exit": child_written}
        if child_written is not None and child_written != str(wrapper_exit):
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_PRODUCER_WRAPPER, attempted=True, exit_code=1, ok=False,
                reason="CONTRADICTORY_CHILD_AND_WRAPPER_RESULTS",
                detail="wrapper exit disagrees with the producer-written exit",
                child_exit=int(child_written) if child_written.isdigit() else None,
                wrapper_exit=wrapper_exit, observed=obs)
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_PRODUCER_WRAPPER, attempted=True, exit_code=wrapper_exit,
            ok=wrapper_exit == 0, reason="OK" if wrapper_exit == 0 else "WRAPPER_NONZERO",
            wrapper_exit=wrapper_exit, child_exit=wrapper_exit, observed=obs)
    return r3_runner.Stage(r3_runner.ST_PRODUCER_WRAPPER, action)


def _logger_stage() -> r3_runner.Stage:
    """An independent logger process whose own exit is mandatory."""

    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        script = runner.run_dir / "logger.py"
        script.write_text(
            "import json, pathlib, sys\n"
            "src = pathlib.Path(sys.argv[1]); dst = pathlib.Path(sys.argv[2])\n"
            "lines = src.read_text(errors='replace').splitlines() if src.is_file() else []\n"
            "dst.write_text(json.dumps({'logged_lines': len(lines)}, indent=2) + chr(10))\n"
            "sys.exit(0)\n", encoding="utf-8")
        src = runner.run_dir / "producer.log"
        dst = runner.run_dir / "logger_summary.json"
        proc = subprocess.run([sys.executable, str(script), str(src), str(dst)],
                              capture_output=True, text=True, timeout=300)
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_LOGGER, attempted=True, exit_code=proc.returncode,
            ok=proc.returncode == 0, reason="OK" if proc.returncode == 0 else "LOGGER_NONZERO",
            observed={"logger_exit": proc.returncode,
                      "summary": str(dst.relative_to(runner.run_dir)) if dst.is_file() else None})
    return r3_runner.Stage(r3_runner.ST_LOGGER, action)


def _verifier_stage(manifest_path: Path, population: tuple[str, ...]) -> r3_runner.Stage:
    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        if runner.fault_is("FAILED_OR_MISSING_VERIFIER_RESULT"):
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_SEMANTIC_VERIFIER, attempted=True, exit_code=3, ok=False,
                reason="MISSING_VERIFIER_RESULT", detail="controlled: verifier produced no result")
        manifest = r3_verify.load_manifest(manifest_path)
        declared_nodes = {c["pytest_node_id"] for c in manifest["controls"]}
        collected_path = runner.run_dir / "collection.txt"
        collected = collected_path.read_text(encoding="utf-8", errors="replace") \
            if collected_path.is_file() else ""
        verdict_collection, nodes = r3_verify.reconcile_collection(collected, manifest)

        # Only the nodes this run was asked to execute are required to be present; the complete final
        # population belongs to R4. Absence of an out-of-population node is not a failure here.
        expected_nodes = {n for n in declared_nodes
                          if any(n.startswith(p + "::") for p in population)}
        missing = sorted(expected_nodes - nodes)
        unexpected = sorted(nodes - declared_nodes)

        controls_path = runner.run_dir / "controls.json"
        if controls_path.is_file():
            controls_json = json.loads(controls_path.read_text(encoding="utf-8"))
        else:
            controls_json = []
        verdict_controls = r3_verify.verify_controls(
            manifest={"schema": "a7-r3-control-manifest/1",
                      "controls": [c for c in manifest["controls"]
                                   if c["pytest_node_id"] in expected_nodes]},
            controls_json=controls_json, run_dir=runner.run_dir,
            expected_candidate=runner.ledger.candidate,
        )
        producer_exit = _read_int(runner.run_dir / "pytest_exit.txt")
        final = r3_verify.overall(verdict_controls, verdict_controls,
                                  exit_code=producer_exit if producer_exit is not None else 1,
                                  exit_code_path=runner.run_dir / "pytest_exit.txt")
        if missing:
            final.fail(r3_verify.V_MISSING_REQUIRED_TEST, "collection", "required node missing",
                       missing=missing[:20])
        if unexpected:
            final.fail(r3_verify.V_UNEXPECTED_TEST, "collection", "unexpected node collected",
                       unexpected=unexpected[:20])
        payload = {
            "collection": verdict_collection.as_dict(),
            "controls": verdict_controls.as_dict(),
            "final": final.as_dict(),
            "expected_nodes": len(expected_nodes),
            "collected_nodes": len(nodes),
            "missing": missing,
            "unexpected": unexpected,
        }
        out = runner.run_dir / "semantic_verifier.json"
        out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        runner.context["verifier"] = payload
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_SEMANTIC_VERIFIER, attempted=True,
            exit_code=final.exit_code, ok=final.ok,
            reason="OK" if final.ok else ",".join(final.reasons[:4]) or "VERIFIER_FAILED",
            observed={"output": str(out.relative_to(runner.run_dir)),
                      "violations": len(final.violations),
                      "checked_controls": final.checked_controls})
    return r3_runner.Stage(r3_runner.ST_SEMANTIC_VERIFIER, action)


def _read_int(path: Path) -> int | None:
    try:
        return int(path.read_text(encoding="utf-8").strip())
    except Exception:
        return None


def _repo_integrity_stage(repo: Path, expected_head: str, expected_tree: str
                          ) -> r3_runner.Stage:
    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                              capture_output=True, text=True).stdout.strip()
        tree = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD^{tree}"],
                              capture_output=True, text=True).stdout.strip()
        status = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                                capture_output=True, text=True).stdout
        payload = {"head": head, "tree": tree, "expected_head": expected_head,
                   "expected_tree": expected_tree,
                   "dirty_lines": len([l for l in status.splitlines() if l.strip()])}
        (runner.run_dir / "repository_post.json").write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        ok = head == expected_head and tree == expected_tree
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_POST_REPO_INTEGRITY, attempted=True, exit_code=0 if ok else 1,
            ok=ok, reason="OK" if ok else "REPOSITORY_CHANGED_DURING_RUN", observed=payload)
    return r3_runner.Stage(r3_runner.ST_POST_REPO_INTEGRITY, action)


def _runtime_integrity_stage(toolchain_root: str, pre: dict[str, Any]) -> r3_runner.Stage:
    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        post = runtime_probe(Path(toolchain_root))
        keys = ("mosquitto_sha256", "openssl_sha256", "plugin_sha256", "mosquitto", "openssl")
        changed = {k: {"pre": pre.get(k), "post": post.get(k)}
                   for k in keys if pre.get(k) != post.get(k)}
        payload = {"pre": {k: pre.get(k) for k in keys},
                   "post": {k: post.get(k) for k in keys}, "changed": changed}
        (runner.run_dir / "runtime_post.json").write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        ok = not changed and post.get("qualified") is True
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_POST_RUNTIME_INTEGRITY, attempted=True, exit_code=0 if ok else 1,
            ok=ok, reason="OK" if ok else "RUNTIME_CHANGED_DURING_RUN", observed=payload)
    return r3_runner.Stage(r3_runner.ST_POST_RUNTIME_INTEGRITY, action)


def _cleanup_stage() -> r3_runner.Stage:
    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        procs = subprocess.run(["pgrep", "-a", "mosquitto"], capture_output=True, text=True)
        remaining = [l for l in procs.stdout.splitlines() if l.strip()]
        payload = {"mosquitto_processes_after": remaining}
        (runner.run_dir / "process_cleanup.json").write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        ok = not remaining
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_PROCESS_CLEANUP, attempted=True, exit_code=0 if ok else 1,
            ok=ok, reason="OK" if ok else "PROCESSES_REMAIN", observed=payload)
    return r3_runner.Stage(r3_runner.ST_PROCESS_CLEANUP, action)


def _listener_stage(port_base: int) -> r3_runner.Stage:
    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        ss = subprocess.run(["ss", "-ltn"], capture_output=True, text=True)
        offenders = []
        for line in ss.stdout.splitlines()[1:]:
            parts = line.split()
            if len(parts) < 4:
                continue
            port = parts[3].rsplit(":", 1)[-1]
            if port.isdigit() and port_base <= int(port) < port_base + 200:
                offenders.append(line.strip())
        payload = {"listeners_in_test_range": offenders, "port_base": port_base}
        (runner.run_dir / "listener_cleanup.json").write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        ok = not offenders
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_LISTENER_CLEANUP, attempted=True, exit_code=0 if ok else 1,
            ok=ok, reason="OK" if ok else "LISTENERS_REMAIN", observed=payload)
    return r3_runner.Stage(r3_runner.ST_LISTENER_CLEANUP, action)


def _screening_stage(target: Path) -> r3_runner.Stage:
    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        if runner.fault_is("FAILED_SCREENING"):
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_EVIDENCE_SCREENING, attempted=True, exit_code=1, ok=False,
                reason="INJECTED_FAILED_SCREENING", detail="controlled screening failure")
        result = r3_evidence.screen_tree(target)
        (runner.run_dir / "screening.json").write_text(
            json.dumps(result.as_dict(), indent=2) + "\n", encoding="utf-8")
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_EVIDENCE_SCREENING, attempted=True,
            exit_code=result.exit_code, ok=result.ok,
            reason="OK" if result.ok else ",".join(result.as_dict()["reason_codes"][:4]),
            observed={"files_screened": result.checks})
    return r3_runner.Stage(r3_runner.ST_EVIDENCE_SCREENING, action)


#: Artifacts that are working material rather than evidence. They stay in the run directory and are
#: never claimed as part of an evidence package. Listing them explicitly is the point: an evidence
#: package must be a positive inventory, so that anything reachable from the run directory cannot end
#: up in the package merely because it happened to exist there.
WORKING_ARTIFACTS = frozenset({
    "logger.py",            # helper process source
    "producer_wrapper.py",  # helper process source
})

#: Descriptive names for evidence that carries a machine-readable payload.
EVIDENCE_NAME_REWRITES = {
    "producer.log": "producer.log.txt",   # ".log" is excluded by ignore rules (R2 defect class)
}


def evidence_inventory(source: Path) -> list[tuple[Path, str]]:
    """Return ``(source_path, relative_destination_name)`` for every publishable artifact."""
    inventory: list[tuple[Path, str]] = []
    for path in sorted(source.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(source).as_posix()
        if rel in WORKING_ARTIFACTS:
            continue
        inventory.append((path, EVIDENCE_NAME_REWRITES.get(rel, rel)))
    return inventory


def _copy_stage(source: Path, target: Path) -> r3_runner.Stage:
    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        if runner.fault_is("FAILED_EVIDENCE_COPY"):
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_EVIDENCE_COPY, attempted=True, exit_code=1, ok=False,
                reason="INJECTED_FAILED_EVIDENCE_COPY", detail="controlled copy failure")
        target.mkdir(parents=True, exist_ok=True)
        inventory = evidence_inventory(source)
        copied: list[str] = []
        for path, name in inventory:
            dest = target / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(path.read_bytes())
            copied.append(name)
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_EVIDENCE_COPY, attempted=True, exit_code=0, ok=True, reason="OK",
            observed={"files_copied": len(copied),
                      "inventory": copied,
                      "excluded_working_artifacts": sorted(
                          p.name for p in source.rglob("*")
                          if p.is_file() and p.name in WORKING_ARTIFACTS),
                      "target": str(target)})
    return r3_runner.Stage(r3_runner.ST_EVIDENCE_COPY, action)


def _manifest_stage(target: Path) -> r3_runner.Stage:
    """Write the manifest and immediately verify it against the *staged* Git view."""

    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        manifest_path = target / r3_evidence.MANIFEST_SELF_NAME
        rows = []
        for path in sorted(target.rglob("*")):
            if not path.is_file() or path.name == r3_evidence.MANIFEST_SELF_NAME:
                continue
            rows.append(f"{_sha256(path)}  {path.stat().st_size}  "
                        f"{path.relative_to(target).as_posix()}")
        manifest_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
        entries, parsed = r3_evidence.parse_manifest(
            manifest_path.read_text(encoding="utf-8"))
        if runner.fault_is("MISSING_MANIFEST_LISTED_ARTIFACT"):
            entries.append({"path": "_controlled_absent_artifact.json",
                            "sha256": "0" * 64, "bytes": 1})
        result = r3_evidence.verify_manifest(
            repo=Path(os.environ.get("A7_REPO_ROOT", str(HARNESS))), evidence_root=target,
            entries=entries, require_staged=False, require_committed=False)
        (runner.run_dir / "manifest_gate.json").write_text(
            json.dumps(result.as_dict(), indent=2) + "\n", encoding="utf-8")
        ok = parsed.ok and result.ok
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_MANIFEST_COMPLETENESS, attempted=True,
            exit_code=0 if ok else 1, ok=ok,
            reason="OK" if ok else ",".join(result.as_dict()["reason_codes"][:4]),
            observed={"entries": len(entries), "checks": result.checks,
                      "manifest": str(manifest_path)})
    return r3_runner.Stage(r3_runner.ST_MANIFEST_COMPLETENESS, action)


def _committed_verification_stage(target: Path) -> r3_runner.Stage:
    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        manifest_path = target / r3_evidence.MANIFEST_SELF_NAME
        entries, parsed = r3_evidence.parse_manifest(
            manifest_path.read_text(encoding="utf-8"))
        repo = Path(os.environ.get("A7_REPO_ROOT", str(HARNESS)))
        result = r3_evidence.combine([
            r3_evidence.verify_manifest(repo=repo, evidence_root=target, entries=entries,
                                        require_staged=True, require_committed=True),
            r3_evidence.verify_committed_bytes(repo=repo, evidence_root=target, entries=entries),
        ], "committed_artifact_verification")
        (runner.run_dir / "committed_verification.json").write_text(
            json.dumps(result.as_dict(), indent=2) + "\n", encoding="utf-8")
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_COMMITTED_ARTIFACT_VERIFICATION, attempted=True,
            exit_code=result.exit_code, ok=result.ok,
            reason="OK" if result.ok else ",".join(result.as_dict()["reason_codes"][:4]),
            observed={"verified": result.checks,
                      "note": "staged and committed coverage are distinct conditions"})
    return r3_runner.Stage(r3_runner.ST_COMMITTED_ARTIFACT_VERIFICATION, action)


def _namespace_stage() -> r3_runner.Stage:
    """Actual namespace setup: a real unshare with real interface and route measurements."""

    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        if runner.fault_is("FAILED_NAMESPACE_SETUP"):
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_NAMESPACE_SETUP, attempted=True, exit_code=1, ok=False,
                reason="INJECTED_FAILED_NAMESPACE_SETUP", detail="controlled namespace failure")
        pre = subprocess.run(["/usr/bin/env", "readlink", "/proc/self/ns/net"],
                             capture_output=True, text=True).stdout.strip()
        script = (
            "set -eu\n"
            "ip link set lo up\n"
            "printf 'inner=%s\\n' \"$(readlink /proc/self/ns/net)\"\n"
            "ip -o link show\n"
            "ip route show\n"
            "ip -6 route show\n"
            "ss -ltn\n"
        )
        proc = subprocess.run(["unshare", "-Urn", "bash", "-c", script],
                              capture_output=True, text=True, timeout=300)
        (runner.run_dir / "namespace_setup.txt").write_text(
            f"HOST_NETNS={pre}\nEXIT={proc.returncode}\n{proc.stdout}\n--- stderr ---\n{proc.stderr}",
            encoding="utf-8")
        lines = proc.stdout.splitlines()
        inner = next((l.split("=", 1)[1] for l in lines if l.startswith("inner=")), None)
        links = [l for l in lines if re.match(r"^\d+:\s", l)]
        link_names = sorted(l.split(":")[1].strip().split("@")[0] for l in links)
        ok = (proc.returncode == 0 and inner is not None and inner != pre
              and link_names == ["lo"])
        payload = {"host_netns": pre, "inner_netns": inner,
                   "namespaces_distinct": inner != pre, "interfaces": link_names}
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_NAMESPACE_SETUP, attempted=True, exit_code=0 if ok else 1,
            ok=ok, reason="OK" if ok else "NAMESPACE_SETUP_FAILED", observed=payload)
    return r3_runner.Stage(r3_runner.ST_NAMESPACE_SETUP, action)


def _adapter_stage(toolchain_root: str | None) -> r3_runner.Stage:
    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        if runner.fault_is("FAILED_ADAPTER_BUILD"):
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_ADAPTER_BUILD, attempted=True, exit_code=1, ok=False,
                reason="INJECTED_FAILED_ADAPTER_BUILD", detail="controlled adapter build failure")
        if not toolchain_root:
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_ADAPTER_BUILD, attempted=True, exit_code=1, ok=False,
                reason="NO_TOOLCHAIN", detail="no toolchain assigned")
        src = Path(toolchain_root) / "src" / "mosquitto-2.0.23"
        out = runner.run_dir / "plugin" / "a7_identity_forward.so"
        out.parent.mkdir(parents=True, exist_ok=True)
        script = HARNESS / "plugin" / "build_plugin.sh"
        proc = subprocess.run(["bash", str(script), str(src), str(out)],
                              capture_output=True, text=True, timeout=900,
                              env={**os.environ, "A7_MOSQ_PREFIX":
                                   str(Path(toolchain_root) / "toolchain" / "mosquitto"),
                                   "A7_PYLIB": str(Path(toolchain_root) / "pylib")})
        (runner.run_dir / "adapter_build.log").write_text(
            f"EXIT={proc.returncode}\n{proc.stdout}\n{proc.stderr}", encoding="utf-8")
        ok = proc.returncode == 0 and out.is_file()
        payload = {"build_exit": proc.returncode,
                   "plugin_sha256": _sha256(out) if out.is_file() else None}
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_ADAPTER_BUILD, attempted=True, exit_code=0 if ok else 1,
            ok=ok, reason="OK" if ok else "ADAPTER_BUILD_FAILED", observed=payload)
    return r3_runner.Stage(r3_runner.ST_ADAPTER_BUILD, action)


# ---------------------------------------------------------------------------
# mode drivers
# ---------------------------------------------------------------------------
def _stages(assignment: r3_gate.Assignment, *, mode: str, run_dir: Path,
            manifest_path: Path, population: tuple[str, ...],
            toolchain_root: str | None, run_root: str | None, port_base: int
            ) -> list[r3_runner.Stage]:
    repo = Path(os.environ.get("A7_REPO_ROOT", str(HARNESS)))
    evidence_target = EVIDENCE_ROOT / "bounded_readiness" / run_dir.name
    stages: list[r3_runner.Stage] = [
        _gate_stage(assignment, repo=repo, toolchain_root=toolchain_root, run_root=run_root,
                    include_runtime=(mode == "readiness")),
    ]
    if mode == "readiness":
        stages += [
            _adapter_stage(toolchain_root),
            _namespace_stage(),
        ]
    stages += [
        _collect_stage(population),
        _producer_stage(population),
        _wrapper_stage(population),
        _logger_stage(),
    ]
    if mode == "readiness":
        pre_runtime = runtime_probe(Path(toolchain_root)) if toolchain_root else {}
        stages += [
            _repo_integrity_stage(repo, assignment.candidate_head, assignment.candidate_tree),
            _runtime_integrity_stage(toolchain_root or "", pre_runtime),
        ]
    stages += [
        _verifier_stage(manifest_path, population),
        _cleanup_stage(),
        _listener_stage(port_base),
        # The package is assembled first and then screened, so screening judges exactly the bytes
        # that would be published. Screening the working directory instead would reject the helper
        # scripts that never ship and would say nothing about the package itself.
        _copy_stage(run_dir, evidence_target),
        _screening_stage(evidence_target),
        _manifest_stage(evidence_target),
        _committed_verification_stage(evidence_target),
    ]
    return stages


def verify_committed(run_id: str) -> int:
    """Re-verify a finished run's evidence after it has been committed.

    This is deliberately a separate invocation rather than something the run does for itself. A
    runner that staged and committed its own evidence and then declared that evidence verified would
    be certifying itself: the whole R2 defect was artifacts that were present but never actually
    committed, and the only way that check has any force is if the committing is an act outside the
    run and the verification re-reads the committed blobs.
    """
    target = EVIDENCE_ROOT / "bounded_readiness" / run_id
    manifest_path = target / r3_evidence.MANIFEST_SELF_NAME
    if not manifest_path.is_file():
        print(f"REFUSED: no evidence package for run {run_id} at {target}", file=sys.stderr)
        return 66
    repo = Path(os.environ.get("A7_REPO_ROOT") or subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip())
    entries, parsed = r3_evidence.parse_manifest(manifest_path.read_text(encoding="utf-8"))
    result = r3_evidence.combine([
        parsed,
        r3_evidence.verify_manifest(repo=repo, evidence_root=target, entries=entries,
                                    require_staged=True, require_committed=True),
        r3_evidence.verify_committed_bytes(repo=repo, evidence_root=target, entries=entries),
    ], "committed_artifact_verification")

    payload = {"run_id": run_id, "evidence_root": str(target), **result.as_dict()}
    out = A7_ROOT / "development" / "r3_authoritative_runner_engineering" / \
        "bounded_readiness" / f"{run_id}.committed_verification.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"run_id": run_id, "ok": result.ok,
                      "reason_codes": result.as_dict()["reason_codes"],
                      "verified_artifacts": result.checks}, indent=2))
    return 0 if result.ok else 1


def commit_instructions(run_id: str) -> str:
    rel = (EVIDENCE_ROOT / "bounded_readiness" / run_id).relative_to(
        Path(os.environ.get("A7_REPO_ROOT") or HARNESS))
    return (
        f"\nEvidence for run {run_id} is complete and screened but is NOT yet verified as\n"
        f"committed. That is the intended end state of an uncommitted run.\n\n"
        f"To establish committed evidence, run these and then re-verify:\n"
        f"  git add {rel}\n"
        f"  git commit -m 'A7-CP01-R3: bounded readiness evidence {run_id}'\n"
        f"  bash run_a7_r3.sh --verify-committed {run_id}\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="a7h.r3_cli")
    parser.add_argument("--mode", choices=("host-only", "readiness", "authoritative"))
    parser.add_argument("--verify-committed", metavar="RUN_ID")
    parser.add_argument("--assignment")
    parser.add_argument("--fault", default=os.environ.get("A7_R3_FAULT", "NONE"))
    parser.add_argument("--run-dir")
    args = parser.parse_args(argv)

    if args.verify_committed:
        return verify_committed(args.verify_committed)
    if not args.mode:
        parser.error("--mode is required unless --verify-committed is given")
    if args.mode == "authoritative":
        print("REFUSED: authoritative execution requires explicit Central R4 authorization",
              file=sys.stderr)
        return 69
    if args.fault not in r3_runner.FAULTS:
        print(f"REFUSED: unknown finite fault {args.fault!r}", file=sys.stderr)
        return 64

    run_dir = Path(args.run_dir) if args.run_dir else Path(
        os.environ.get("A7_RUN_ROOT") or subprocess.run(
            ["mktemp", "-d", "/tmp/a7cp01-run.XXXXXXXX"], capture_output=True, text=True
        ).stdout.strip())
    run_dir.mkdir(parents=True, exist_ok=True)

    manifest_path = (EVIDENCE_ROOT / "requirements_and_control_manifest"
                     / "control_manifest.json")

    if args.assignment:
        raw = json.loads(Path(args.assignment).read_text(encoding="utf-8"))
    else:
        raw = _derive_assignment(mode=args.mode)
    raw.setdefault("mode", args.mode)
    raw["mode"] = args.mode
    try:
        assignment = r3_gate.Assignment.from_dict(raw)
    except ValueError as exc:
        # A malformed assignment is a refusal, not a crash. Reporting it as a traceback would make an
        # operator treat a precise precondition failure as a defect in the runner.
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 65

    toolchain_root = os.environ.get("A7_TOOLCHAIN_ROOT")
    if args.mode == "host-only":
        population = HOST_ONLY_POPULATION
    elif not toolchain_root:
        # A readiness run without a runtime is not a readiness run. Silently shrinking the population
        # to the host-only set would let an environment-blocked execution report itself as readiness,
        # which is exactly the class of false claim this work exists to prevent.
        blocked = {
            "mode": args.mode,
            "status": "ENVIRONMENT_BLOCKED",
            "reason_code": "NO_QUALIFIED_RUNTIME_ASSIGNED",
            "detail": ("readiness requires A7_TOOLCHAIN_ROOT naming a qualified toolchain; "
                       "no runtime was assigned, so no runtime-dependent control was executed "
                       "and no readiness result is claimed"),
            "executed_controls": [],
            "recorded_utc": _utc(),
            "run_id": run_dir.name,
        }
        out = (EVIDENCE_ROOT / "bounded_readiness" / f"{run_dir.name}.environment_blocked.json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(blocked, indent=2) + "\n", encoding="utf-8")
        (run_dir / "run_summary.json").write_text(json.dumps(blocked, indent=2) + "\n",
                                                   encoding="utf-8")
        print(json.dumps({k: blocked[k] for k in
                          ("mode", "status", "reason_code", "detail")}, indent=2))
        return 66
    else:
        population = RUNTIME_POPULATION
    run_root = os.environ.get("A7_RUN_ROOT")
    port_base = int(os.environ.get("A7_PORT_BASE", "18840"))

    runner = r3_runner.Runner(mode=args.mode, run_id=run_dir.name,
                              candidate=assignment.candidate_head, run_dir=run_dir,
                              fault=args.fault)
    stages = _stages(assignment, mode=args.mode, run_dir=run_dir,
                     manifest_path=manifest_path, population=population,
                     toolchain_root=toolchain_root, run_root=run_root, port_base=port_base)
    ledger = runner.run(stages)
    certified, reason = runner.certify()

    summary = {
        "mode": args.mode,
        "run_id": run_dir.name,
        "candidate": assignment.candidate_head,
        "candidate_tree": assignment.candidate_tree,
        "fault": args.fault,
        "certified": certified,
        "certification_reason": reason,
        "authoritative": False,
        "population": list(population),
        "ledger": ledger.as_dict(),
        "finished_utc": _utc(),
    }
    (run_dir / "run_summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                              encoding="utf-8")
    print(json.dumps({k: summary[k] for k in
                      ("mode", "certified", "certification_reason", "candidate", "fault")},
                     indent=2))
    if not certified and reason == "MANDATORY_STAGE_FAILED:COMMITTED_ARTIFACT_VERIFICATION":
        print(commit_instructions(run_dir.name), file=sys.stderr)
    return 0 if certified else 1


def _derive_assignment(*, mode: str) -> dict[str, Any]:
    """Build the assignment for the *approved* branch only.

    In production the assignment comes from the authorization record. For the bounded readiness
    path it is derived from the repository, which is acceptable precisely because readiness makes no
    acceptance claim. The authoritative path must never use this helper.
    """
    repo = Path(os.environ.get("A7_REPO_ROOT") or subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True
    ).stdout.strip())

    def git(*a: str) -> str:
        return subprocess.run(["git", "-C", str(repo), *a],
                              capture_output=True, text=True).stdout.strip()

    return {
        "repo_root": str(repo),
        "repository": str(repo),
        "origin": git("config", "--get", "remote.origin.url"),
        "branch": git("symbolic-ref", "--short", "HEAD"),
        "publication_target": f"refs/heads/{git('symbolic-ref', '--short', 'HEAD')}",
        "candidate_head": git("rev-parse", "HEAD"),
        "candidate_tree": git("rev-parse", "HEAD^{tree}"),
        "candidate_parent": git("rev-parse", "HEAD^"),
        "write_scope": ("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
                        "AgriSense_Unified_Integration_V2/docs/M3/parallel/A7"),
        "mode": mode,
        "protected_refs": {
            "parallel/a7-secure-transport": "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d",
        },
        "stray_ref": "refs/heads/arena/2992a1da-agrisense",
        "stray_ref_head": "1cabc3467dbad731953261027defbb72712413ab",
        "expected_runtime": {},
    }


if __name__ == "__main__":
    raise SystemExit(main())
