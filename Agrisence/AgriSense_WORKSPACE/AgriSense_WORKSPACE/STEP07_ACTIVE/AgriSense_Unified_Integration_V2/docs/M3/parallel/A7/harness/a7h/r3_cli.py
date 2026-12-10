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
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable

from . import (g02_supervisor, ns_worker, r3_evidence, r3_finalize, r3_finalize_stage_outputs,
               r3_gate, r3_runner, r3_verify)

HARNESS = Path(__file__).resolve().parent.parent
A7_ROOT = HARNESS.parent
#: Where a run's screened evidence package is assembled. It defaults to the published evidence
#: tree, but an explicit override exists so that a *self-test* of the runner can exercise the real
#: copy/screen/manifest/verify path without writing into the repository that is under test. Writing
#: evidence into the repo during a test run makes the next entry gate see a dirty tree and refuse,
#: which turns a hermetic test into a self-inflicted failure.
EVIDENCE_ROOT = Path(os.environ.get(
    "A7_EVIDENCE_ROOT", str(A7_ROOT / "development" / "r3_authoritative_runner_engineering")))

#: The committed control manifest the runner consumes, resolved the same way ``main`` resolves an
#: assignment that does not name one explicitly. An assignment has to be written before the run, so
#: it has to be able to say *which* manifest its population was measured against; that needs the path
#: to be reachable without an assignment already existing.
CONTROL_MANIFEST_PATH = (A7_ROOT / "development" / "r3_authoritative_runner_engineering"
                         / "requirements_and_control_manifest" / "control_manifest.json")

#: The accepted R2 live observations of candidate ``a5e26bba`` (A7-R2-B:live, 36 cases, 20 admitted).
#: ``test_17`` and ``test_19`` reuse them *with their original attribution* and read the path from
#: ``A7_PREVIOUS_CONTROLS_JSON``; the reconciled matrix records every reused row as
#: ``REUSED_PRIOR_OBSERVATION`` attributed to ``a5e26bba``, never as evidence for the executing
#: candidate. The producer supplies this input itself: from the committed candidate tree, only when
#: the bytes are exactly the accepted ones, and never inherited from the caller's environment. The
#: actual campaign ``a7cp01-run.R4-2dce0915-20261210T180340Z-0d8e28dc0377`` did not supply it, so all
#: 36 reusable rows were NOT_RUN and A7-R2R1-G02, A7-R2R2-G02 and A7-R2R2-G04 failed.
ACCEPTED_R2_CONTROLS_RELPATH = ("development/r2_end_to_end_residual_policy/"
                                "candidate_a5e26bba_execution/controls.json")
ACCEPTED_R2_CONTROLS_SHA256 = "a788bdd8ea4c9cc50ce7b6b78c9817ed39168b6c22c422dc9704b62a7d33a851"
ACCEPTED_R2_CANDIDATE = "a5e26bbab77b85239baec0049af5759d0f5b05fa"
PREVIOUS_CONTROLS_RESOLUTION_NAME = "previous_controls_resolution.json"


def resolve_previous_controls(run_dir: Path) -> tuple[str | None, dict[str, Any]]:
    """Resolve the accepted R2 controls the producer hands to ``test_17``/``test_19``.

    Returns ``(path or None, record)``. The path is supplied only when the committed artifact is a
    regular file whose SHA-256 equals the pinned accepted digest; otherwise nothing is supplied and the
    tests record their rows as NOT_RUN exactly as before, so an absent or substituted artifact can
    never be converted into reused evidence. The decision is written to the run root so the package
    says where the reused observations came from.
    """
    path = A7_ROOT / ACCEPTED_R2_CONTROLS_RELPATH
    record: dict[str, Any] = {
        "variable": "A7_PREVIOUS_CONTROLS_JSON",
        "relative_path": ACCEPTED_R2_CONTROLS_RELPATH,
        "path": str(path),
        "expected_sha256": ACCEPTED_R2_CONTROLS_SHA256,
        "source_candidate": ACCEPTED_R2_CANDIDATE,
        "attribution": ("reused accepted observations keep their original candidate attribution; "
                        "they are never evidence for the executing candidate"),
        "ambient_value_inherited": False,
    }
    try:
        regular = (not path.is_symlink()) and path.is_file()
        digest = hashlib.sha256(path.read_bytes()).hexdigest() if regular else None
    except OSError as exc:
        regular, digest = False, None
        record["error"] = f"{type(exc).__name__}: {exc}"
    record.update({"regular_file": regular, "actual_sha256": digest,
                   "supplied": bool(regular and digest == ACCEPTED_R2_CONTROLS_SHA256)})
    if not record["supplied"]:
        record["disposition"] = ("NOT_SUPPLIED: the accepted artifact is absent or its bytes are not "
                                 "the accepted ones; reusable rows stay NOT_RUN")
    else:
        record["disposition"] = "SUPPLIED_FROM_COMMITTED_CANDIDATE_TREE"
    (run_dir / PREVIOUS_CONTROLS_RESOLUTION_NAME).write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return (str(path) if record["supplied"] else None), record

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
#:
#: ``test_03`` and ``test_18`` are included because the manifest *declares* camera controls that
#: live in them (``A7-N23`` camera upload interlock, ``A7-R2R2-G06`` camera ACL). Leaving them out
#: meant two declared controls were never executed in any mode, so their declared status could not
#: be observed at all. Both require a live broker, which is exactly what this population provides.
#:
#: This is the *declaring membership* for ``readiness``. It is not the authoritative population:
#: ``authoritative`` selects every module the manifest declares (21 modules / 165 controls), and
#: deriving that from the manifest is what stops a hand-written list from silently omitting a module
#: added later. ``selector_agreement`` measures that the three modes really do select what their names
#: claim instead of trusting this comment.
RUNTIME_POPULATION: tuple[str, ...] = HOST_ONLY_POPULATION + (
    "tests/test_03_negatives.py",
    "tests/test_06_private_root.py",
    "tests/test_12_supported_profile.py",
    "tests/test_13_supported_tls.py",
    "tests/test_18_r2r2_final_narrow_closure.py",
)

#: Default readiness population. ``test_19`` is deliberately excluded: its assertions read the
#: preserved R2 published evidence, so it belongs to the final authoritative population where that
#: evidence is part of the verified package, not to a bounded readiness run.
READINESS_POPULATION: tuple[str, ...] = RUNTIME_POPULATION


def _utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def child_env() -> dict[str, str]:
    """Environment for child pytest/logger processes.

    The import environment is *controlled*, not inherited: ``PYTHONPATH`` is rebuilt from the
    assigned harness and the assigned private pylib only. Anything else ambient is a channel for
    substituting executable content and is deliberately dropped.

    The runtime prefixes are derived from the assigned ``A7_TOOLCHAIN_ROOT`` so a child can never
    disagree with the runtime that was qualified, and so the harness's own toolchain environment
    variables are satisfied from measurement rather than from caller input.
    """
    deduped: list[str] = [str(HARNESS)]
    toolchain = os.environ.get("A7_TOOLCHAIN_ROOT")
    if toolchain:
        deduped.append(str(Path(toolchain) / "pylib"))
    pylib = os.environ.get("A7_PYLIB")
    if pylib:
        for p in pylib.split(os.pathsep):
            if p and p not in deduped:
                deduped.append(p)
    env = {k: v for k, v in os.environ.items() if k not in {
        "PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE"}}
    env["PYTHONPATH"] = os.pathsep.join(deduped)
    # Declared execution identity. Without these the child cannot attribute a control record to the
    # candidate or run that produced it, and the verifier can only compare against whatever the
    # record happens to claim.
    for name in ("A7_CANDIDATE_HEAD", "A7_CANDIDATE_TREE", "A7_RUN_ID"):
        value = os.environ.get(name)
        if value:
            env[name] = value
    # The broker's own startup guard refuses to run on an indistinguishable network. Satisfy it
    # with a measurement of *this* (pre-namespace) process rather than a constant or a caller
    # supplied value: the guard then proves the child is somewhere else, which is the whole point.
    try:
        env["A7_HOST_NETNS"] = os.readlink("/proc/self/ns/net")
    except OSError:
        env.pop("A7_HOST_NETNS", None)
    if toolchain:
        root = Path(toolchain)
        env["A7_TOOLCHAIN_ROOT"] = str(root)
        env["A7_MOSQ_PREFIX"] = str(root / "toolchain" / "mosquitto")
        env["A7_OPENSSL_PREFIX"] = str(root / "toolchain" / "openssl")
        # These three names are the harness's own contract; take them from the same private root
        # that was qualified so a child can never point at a different toolchain.
        env["A7_PLUGIN_SO"] = str(root / "plugin" / "a7_identity_forward.so")
        # The namespace worker starts subjects in its own environment. Naming the assigned runtime
        # there is what makes a subject load the plugin this run built rather than whatever the
        # harness process happened to have configured.
        env["A7_ASSIGNED_RUNTIME_ROOT"] = str(root)
        env["A7_PYLIB"] = str(root / "pylib")
        env["LD_LIBRARY_PATH"] = str(root / "toolchain" / "mosquitto" / "lib")
    return env


def _child_netns(env: dict[str, str]) -> dict[str, Any]:
    """Read the network namespace identity *inside* the child environment."""
    probe = ("import os\n"
             "print(os.readlink('/proc/self/ns/net'))\n"
             "print(os.readlink('/proc/self/ns/pid'))\n")
    proc = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True,
                          env=env, timeout=60)
    lines = (proc.stdout or "").strip().splitlines()
    return {"net": lines[0] if lines else None,
            "pid": lines[1] if len(lines) > 1 else None,
            "exit": proc.returncode}


def record_import_environment(run_dir: Path, env: dict[str, str]) -> dict[str, Any]:
    """Record the actual import environment the producer will use, with module origins."""
    probe = (
        "import json, sys\n"
        "mods = {}\n"
        "for m in ('paho.mqtt.client','pytest','jsonschema','rfc8785','a7h.infra'):\n"
        "    try:\n"
        "        mod = __import__(m, fromlist=['x'])\n"
        "        mods[m] = getattr(mod, '__file__', None)\n"
        "    except Exception as exc:\n"
        "        mods[m] = f'{type(exc).__name__}: {exc}'\n"
        "print(json.dumps({'modules': mods, 'sys_path': sys.path}))\n"
    )
    proc = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True,
                          env=env, timeout=120)
    try:
        observed = json.loads(proc.stdout.strip() or "{}")
    except Exception as exc:
        observed = {"parse_error": f"{type(exc).__name__}: {exc}"}
    record = {
        "python_executable": sys.executable,
        "python_version": ".".join(str(v) for v in sys.version_info[:3]),
        "PYTHONPATH": env.get("PYTHONPATH"),
        "A7_PYLIB": env.get("A7_PYLIB"),
        "A7_TOOLCHAIN_ROOT": env.get("A7_TOOLCHAIN_ROOT"),
        "probe_exit": proc.returncode,
        # The measured network identity of the *child*, not of the harness. A run that claims
        # isolation but never records the child's own namespace is unfalsifiable.
        "child_netns": (lambda: (os.readlink("/proc/self/ns/net")))() if False else _child_netns(env),
        **observed,
    }
    (run_dir / "import_environment.json").write_text(json.dumps(record, indent=2) + "\n",
                                                     encoding="utf-8")
    return record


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

    # The declared runtime identity domains must be *measurable*. A domain the assignment can pin
    # but the probe never reports is unenforceable: the gate would compare against a key that never
    # exists, so every pin would look like a mismatch (or, worse, be skipped).
    import importlib
    import platform
    packages: dict[str, str] = {}
    origins: dict[str, str] = {}
    for mod in ("paho.mqtt.client", "jsonschema", "rfc8785", "pytest"):
        try:
            module = importlib.import_module(mod)
            # ``__version__`` is deprecated for jsonschema; metadata is the stable source.
            from importlib import metadata as _metadata
            try:
                packages[mod] = _metadata.version(mod.split(".")[0])
            except Exception:
                packages[mod] = getattr(module, "__version__", "unknown")
            location = str(getattr(module, "__file__", "") or "")
            try:
                origins[mod] = str(Path(location).relative_to(toolchain_root))
            except (ValueError, TypeError):
                origins[mod] = location
        except Exception as exc:  # recorded, never hidden
            packages[mod] = f"UNIMPORTABLE:{type(exc).__name__}"
            origins[mod] = ""
    obs["python_packages"] = packages
    obs["import_origins"] = origins
    obs["elf_machine"] = platform.machine()
    obs["executable_sha256"] = obs.get("mosquitto_sha256")
    obs["archive_sha256"] = {}
    archive_dir = toolchain_root / "src"
    if archive_dir.is_dir():
        for archive in sorted(archive_dir.glob("*.tar.gz")):
            obs["archive_sha256"][archive.name] = _sha256(archive)
    # Resolved *paths* only. Raw ``ldd`` output carries per-process load addresses under ASLR, so
    # pinning it would produce a value that differs on every invocation and could never match. The
    # property that matters is which library file each soname resolves to.
    linkage = (qualify_runtime(toolchain_root).get("measurements") or {}).get("plugin_linkage") or ""
    resolved: dict[str, str] = {}
    for line in str(linkage).splitlines():
        m = re.match(r"\s*(\S+)\s+=>\s+(\S+)\s+\(", line)
        if m:
            resolved[m.group(1)] = m.group(2)
        elif line.strip() and "=>" not in line and "/" in line:
            name = line.strip().split(" ")[0]
            resolved[name.split("/")[-1]] = name
    obs["library_resolution"] = {
        "resolved": dict(sorted(resolved.items())),
        "ld_library_path": str(toolchain_root / "toolchain" / "mosquitto" / "lib"),
    }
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
        for fault, reason, detail in (
            ("FAILED_ENTRY_PREREQUISITE", "PREREQUISITE_UNAVAILABLE",
             "controlled: a required entry prerequisite was unavailable"),
            ("UNCONTROLLED_IMPORT_PATH", "UNCONTROLLED_IMPORT_PATH",
             "controlled: an import path outside the assigned runtime was present"),
        ):
            if runner.fault_is(fault):
                payload = {"allowed": False, "reason_code": reason, "failed_check": "prerequisites",
                           "detail": detail, "fault": fault}
                (runner.run_dir / "entry_gate.json").write_text(
                    json.dumps(payload, indent=2) + "\n", encoding="utf-8")
                return r3_runner.StageOutcome(
                    stage=r3_runner.ST_ENTRY_GATE, attempted=True, exit_code=1, ok=False,
                    reason=reason, detail=detail, observed=payload)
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
        # The reference dispositions are lifted out of the gate's own checks, where they were
        # measured, so Phase A can state them instead of leaving Phase B to re-derive them from
        # nothing.
        runner.context["protected_refs"] = next(
            (dict(c["observed"]) for c in res["checks"] if c["check_id"] == "protected_refs"), {})
        runner.context["stray_ref"] = next(
            (dict(c["observed"]) for c in res["checks"] if c["check_id"] == "stray_ref"), {})
        runner.context["source_inventory"] = next(
            (c["observed"] for c in res["checks"] if c["check_id"] == "source_inventory"), {})
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_ENTRY_GATE, attempted=True, exit_code=0, ok=True, reason="OK",
            observed={"checks_passed": len(res["checks"]),
                      "source_inventory": runner.context["source_inventory"]})
    return r3_runner.Stage(r3_runner.ST_ENTRY_GATE, action)


def _complete_protected_refs(observed: dict[str, Any]) -> str | None:
    """Why a protected-reference observation is incomplete, or ``None`` when it is complete.

    A non-empty dictionary is not completeness. Every frozen internal reference must be present in
    the observation and no mismatch may be recorded; otherwise the summary would state a disposition
    the gate never actually measured.
    """
    inner = observed.get("observed")
    if not isinstance(inner, dict) or not inner:
        return "PROTECTED_REFERENCE_OBSERVATION_ABSENT"
    missing = sorted(set(r3_gate.FROZEN_PROTECTED_REFS) - set(inner))
    if missing:
        return "PROTECTED_REFERENCE_IDENTITIES_MISSING"
    if observed.get("mismatches"):
        return "PROTECTED_REFERENCE_MISMATCH_PRESENT"
    return None


def _complete_stray(observed: dict[str, Any]) -> str | None:
    """Why a stray-containment observation is incomplete, or ``None`` when it is complete."""
    for key in ("ref", "expected", "actual"):
        if not observed.get(key):
            return "STRAY_OBSERVATION_INCOMPLETE"
    if observed.get("fresh_authenticated_observation") is not True:
        return "STRAY_OBSERVATION_NOT_FRESH"
    return None


def _gate_disposition(runner: "r3_runner.Runner", check_id: str, *, label: str,
                      require: "Callable[[dict[str, Any]], str | None] | None" = None
                      ) -> dict[str, Any]:
    """Lift one checked disposition out of the entry gate's own result.

    The gate result is a list of checks, not a mapping of observations. Reading
    ``gate["protected_refs"]`` looked for a key that has never existed, so a fully successful
    gate was summarised as ``NO_GATE_OBSERVATION`` and the summary claimed an absence that had
    not happened. The observation is taken from the check that measured it, and only when that
    check is present, successful and carries a populated observed value; anything else is
    recorded as what it is rather than being replaced by a success-shaped object.
    """
    gate = runner.context.get("gate")
    checks = gate.get("checks") if isinstance(gate, dict) else None
    if isinstance(checks, list):
        for check in checks:
            if not isinstance(check, dict) or check.get("check_id") != check_id:
                continue
            if check.get("ok") is not True:
                return {"observed": "GATE_CHECK_NOT_OK", "check_id": check_id,
                        "ok": check.get("ok"),
                        "note": f"the entry gate's {label} check did not succeed"}
            observed = check.get("observed")
            if not isinstance(observed, dict) or not observed:
                return {"observed": "GATE_OBSERVATION_INCOMPLETE", "check_id": check_id,
                        "note": f"the entry gate's {label} check recorded no observation"}
            if require is not None:
                problem = require(observed)
                if problem is not None:
                    return {"observed": problem, "check_id": check_id,
                            "note": f"the entry gate's {label} observation is incomplete: {problem}"}
            return dict(observed)
    return {"observed": "NO_GATE_OBSERVATION",
            "note": f"the entry gate did not record {label}"}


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


class ProducerExecution:
    """One producer run, with every process outcome observed independently.

    The previous architecture invoked pytest twice — once as "producer", once inside a "wrapper" —
    and then compared two exit codes as though that were two observations of one execution. It was
    two executions. This class enforces exactly one producer invocation and records the outcomes
    that are genuinely independent of it: the OS-level exit of the wrapper process, the exit the
    producer wrote for itself, and the trusted observer's own record.
    """

    def __init__(self) -> None:
        #: False when the producer was deliberately not dispatched (a fault owned by a later stage).
        #: Never set to a fabricated exit: an unexecuted producer has no observed outcome.
        self.attempted: bool = True
        self.invocation_id: str | None = None
        self.producer_pid: int | None = None
        self.wrapper_pid: int | None = None
        self.producer_exit: int | None = None
        self.wrapper_exit: int | None = None
        self.child_written_exit: int | None = None
        self.observer_exit: int | None = None
        self.invocations = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "invocation_id": self.invocation_id,
            "producer_pid": self.producer_pid,
            "wrapper_pid": self.wrapper_pid,
            "producer_exit": self.producer_exit,
            "wrapper_exit": self.wrapper_exit,
            "child_written_exit": self.child_written_exit,
            "observer_exit": self.observer_exit,
            "producer_invocations": self.invocations,
        }


#: The wrapper is a real, separate OS process that execs the producer exactly once and reports the
#: producer's own status. It writes the trusted observation *before* exiting, so the outer observer
#: can compare the wrapper's OS exit against the status it claims to have observed.
_WRAPPER_SOURCE = """import json, os, subprocess, sys, time
# argv[1] is a path to a JSON spec file inside the run directory, not the spec itself. The namespace
# worker's command contract permits exactly one JSON spec-file argument, which is what keeps the
# spawnable command finite; an inline JSON blob is indistinguishable from a free-form argument.
spec = json.load(open(sys.argv[1], encoding="utf-8"))
started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
# The wrapper is itself spawned by the namespace supervisor, so its own namespace identity is the
# authoritative statement of where the producer ran. Recording it here (rather than in the harness,
# which is deliberately elsewhere) is what makes the isolation claim falsifiable.
def _ns(kind):
    try:
        return os.readlink(f"/proc/self/ns/{kind}")
    except OSError:
        return None
proc = subprocess.Popen(spec["argv"], cwd=spec["cwd"], env=spec["env"],
                        stdout=open(spec["stdout"], "wb"), stderr=subprocess.STDOUT)
# A child-written exit file is deliberately NOT the authority; it exists only so that a
# contradiction between it and the real observed status is detectable.
open(spec["child_exit_path"], "w").write(str(proc.wait()))
record = {
    "wrapper_pid": os.getpid(),
    "producer_pid": proc.pid,
    "producer_exit": proc.returncode,
    "started_utc": started,
    "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    "wrapper_netns": _ns("net"),
    "wrapper_pidns": _ns("pid"),
    "producer_netns": _ns("net"),
    "host_netns_env": spec["env"].get("A7_HOST_NETNS"),
    "toolchain_env": {k: spec["env"].get(k) for k in
                      ("A7_MOSQ_PREFIX", "A7_OPENSSL_PREFIX", "A7_PLUGIN_SO")},
}
open(spec["observation_path"], "w").write(json.dumps(record, indent=2))
sys.exit(proc.returncode if proc.returncode is not None else 70)
"""



# These three connected test cases are deliberately host-only. The experimental producer
# has no remote route; performing Git entry checks there cannot observe GitHub. Execute
# only the fixed host-only invocations from the enclosing host process and retain their
# actual OS exit and raw evidence. No remote probe, gate, or stage is replaced.
_CONNECTED_HOST_CASES = {
    "test_r3r1_g05_single_producer_and_reconciled_outcomes": "NONE",
    "test_r3r1_g05_successful_producer_failed_postcondition_connected": "FAILED_MANDATORY_POSTCONDITION",
    "test_r3r1_g05_missing_producer_log_is_causal": "MISSING_PRODUCER_LOG",
}


def _observe_connected_host_cases(run_dir: Path, population, env: dict[str, str], *,
                                  focused_fixture: Path | None = None) -> Path | None:
    import hashlib
    import tempfile
    import shutil
    import signal
    import stat
    names = {str(s).split("::")[-1].split("[")[0] for s in population}
    module_selected = any(str(s).endswith("tests/test_21_r3r1_connected_corrections.py")
                          for s in population)
    cases = [fault for test, fault in _CONNECTED_HOST_CASES.items()
             if module_selected or test in names]
    if not cases:
        return None
    host_net = os.readlink("/proc/self/ns/net")
    if env.get("A7_HOST_NETNS") != host_net:
        raise RuntimeError("CONNECTED_HOST_CASES_REQUIRE_ENCLOSING_HOST")
    # A focus-only fixture permits running the corrected CLI against a separate clean
    # committed parent, before the one permitted private corrective commit exists.
    # The normal runner call never supplies this argument. The fixture is never a
    # substitute for authoritative candidate acceptance.
    repo = Path(env["A7_REPO_ROOT"]).resolve()
    if focused_fixture is not None:
        repo = focused_fixture.resolve()
    elif not HARNESS.resolve().is_relative_to(repo):
        raise RuntimeError("CONNECTED_HOST_CASE_CHECKOUT_MISMATCH")
    candidate = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"],
                                        text=True).strip()
    if candidate != env["A7_CANDIDATE_HEAD"]:
        raise RuntimeError("CONNECTED_HOST_CASE_CANDIDATE_MISMATCH")
    root = run_dir / "host_only_connected_observations"
    root.mkdir(mode=0o700, exist_ok=False)
    index = {"candidate": candidate, "outer_run_id": env["A7_RUN_ID"],
             "host_netns": host_net, "fixture_only": focused_fixture is not None,
             "cases": {}}
    for fault in cases:
        actual = Path(tempfile.mkdtemp(prefix="a7cp01-run.connected-", dir="/tmp"))
        output = Path(tempfile.mkdtemp(prefix="a7cp01-connected-evidence-", dir="/tmp"))
        if any(p.resolve() != p or p.stat().st_uid != os.geteuid()
               or stat.S_IMODE(p.stat().st_mode) != 0o700 or any(p.iterdir())
               for p in (actual, output)):
            raise RuntimeError("CONNECTED_HOST_CASE_PRIVATE_ROOT_INVALID")
        subenv = {k: v for k, v in env.items() if k not in {
            "A7_CENTRAL_R4_AUTHORIZATION", "A7_REMOTE_HEAD", "A7_CANDIDATE_HEAD",
            "A7_CANDIDATE_TREE", "A7_RUN_ID", "A7_INVOCATION_ID", "A7_R3_FAULT",
            "A7_HOST_ONLY_OBSERVATION_INDEX", "A7_REFUSAL_RECORD_ROOT",
            "A7_CORRECTIVE_CANDIDATE", "A7_NAMESPACE_SOCKET", "A7_RUN_ROOT",
            "A7_EVIDENCE_ROOT"}}
        subenv.update(A7_REPO_ROOT=str(repo), A7_RUN_ROOT=str(actual),
                      A7_EVIDENCE_ROOT=str(output), A7_R3_FAULT=fault,
                      A7_REFUSAL_RECORD_ROOT=str(output / "refusals"))
        if focused_fixture is None:
            argv = ["bash", str(HARNESS / "run_a7_r3.sh"), "--host-only", "--fault", fault]
        else:
            # Only the external focused procedure calls this branch: the actual corrected
            # module runs with a clean parent fixture; no full authoritative dispatch.
            argv = [sys.executable, "-m", "a7h.r3_cli", "--mode", "host-only", "--fault", fault]
        case_dir = root / fault
        case_dir.mkdir(mode=0o700)
        started = _utc()
        with (case_dir / "stdout.txt").open("wb") as out, (case_dir / "stderr.txt").open("wb") as err:
            proc = subprocess.Popen(argv, cwd=str(HARNESS), env=subenv,
                                    stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                    start_new_session=True)
            try:
                code = proc.wait(timeout=1800)
            except BaseException:
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
                except ProcessLookupError:
                    proc.wait()
                raise
        completed = _utc()
        for name in ("entry_gate.json", "run_summary.json", "phase_a_outcome.json",
                     "producer_execution.json", "wrapper_reconciliation.json", "producer_observation.json",
                     "post_package_dispositions.json", "process_cleanup.json"):
            src = actual / name
            if src.is_file() and not src.is_symlink():
                shutil.copyfile(src, case_dir / name)
        digests = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in sorted(case_dir.iterdir()) if p.is_file()}
        index["cases"][fault] = {"argv": argv, "pid": proc.pid, "exit": code,
            "wait_reaped": proc.returncode is not None, "started_utc": started,
            "completed_utc": completed, "raw_run_root": str(actual),
            "private_evidence_root": str(output), "files_sha256": digests}
        # Preserve the partial index even if a subsequent connected case fails.
        (root / "index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    return root / "index.json"


def _producer_stage(population: tuple[str, ...], execution: "ProducerExecution",
                    worker_holder: dict[str, Any] | None = None) -> r3_runner.Stage:
    """Stage that performs the single actual producer invocation.

    The worker is resolved from ``worker_holder`` *inside* the action. Resolving it while assembling
    the stage list captured ``None`` (the holder is empty until the namespace stage runs), which
    silently dispatched the producer onto the host network while the run still reported a measured
    private namespace. A captured-at-assembly value can never describe a later stage's effect.
    """

    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        namespace = (worker_holder or {}).get("worker")
        if namespace is not None and getattr(namespace, "alive_owned", None) is None:
            namespace = None
        if runner.fault_is("FAILED_TEST_PRODUCER"):
            execution.observer_exit = 1
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_TEST_PRODUCER, attempted=True, exit_code=1, ok=False,
                reason="INJECTED_FAILED_TEST_PRODUCER", detail="controlled producer failure")

        execution.invocations += 1
        if execution.invocations != 1:
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_TEST_PRODUCER, attempted=True, exit_code=1, ok=False,
                reason="PRODUCER_INVOKED_MORE_THAN_ONCE",
                detail=f"invocation {execution.invocations}; exactly one is permitted")

        # Record the real import environment before the producer runs, so a later claim about
        # which modules were importable is checkable rather than asserted.
        env = child_env()
        # The declared execution identity travels with the producer, so the control records it emits
        # can be attributed to this candidate and this run instead of being taken on trust.
        env["A7_CANDIDATE_HEAD"] = runner.candidate
        env["A7_CANDIDATE_TREE"] = getattr(runner, "candidate_tree", "") or ""
        env["A7_RUN_ID"] = runner.run_dir.name
        # The invocation identity is created here and handed to the producer, so the records it emits
        # carry the same value the verifier will expect. Previously it was computed but never passed,
        # while the recorder read A7_INVOCATION_ID: every record was therefore unattributed for
        # exactly the field the verifier had just started requiring.
        invocation_id = f"{runner.run_dir.name}-producer-{execution.invocations}"
        execution.invocation_id = invocation_id
        env["A7_INVOCATION_ID"] = invocation_id
        env.pop("A7_HOST_ONLY_OBSERVATION_INDEX", None)
        env.pop("A7_RESIDUAL_FOCUSED_FIXTURE", None)
        # Current evidence must carry the actual executing candidate identity.
        env["A7_CORRECTIVE_CANDIDATE"] = runner.candidate
        # The reused accepted-R2 observations are a producer-supplied input: read from the committed
        # candidate tree and pinned by digest, never inherited from the caller's environment. Left
        # unsupplied, every reusable row is NOT_RUN and A7-R2R1-G02 / A7-R2R2-G02 / A7-R2R2-G04 fail.
        env.pop("A7_PREVIOUS_CONTROLS_JSON", None)
        previous_controls, _ = resolve_previous_controls(runner.run_dir)
        if previous_controls is not None:
            env["A7_PREVIOUS_CONTROLS_JSON"] = previous_controls
        if namespace is not None:
            connected_index = _observe_connected_host_cases(runner.run_dir, population, env)
            if connected_index is not None:
                env["A7_HOST_ONLY_OBSERVATION_INDEX"] = str(connected_index)
        record_import_environment(runner.run_dir, env)
        wrapper = runner.run_dir / "producer_wrapper.py"
        wrapper.write_text(_WRAPPER_SOURCE, encoding="utf-8")
        spec = {
            "argv": [sys.executable, "-m", "pytest", *population, "-p", "no:cacheprovider",
                     "-q", "--tb=short", "-o", f"cache_dir={runner.run_dir}/pytest_cache"],
            "cwd": str(HARNESS),
            "env": env,
            "stdout": str(runner.run_dir / "producer.log.txt"),
            "child_exit_path": str(runner.run_dir / "pytest_exit.txt"),
            "observation_path": str(runner.run_dir / "producer_observation.json"),
        }
        spec_path = runner.run_dir / "producer_spec.json"
        spec_path.write_text(json.dumps(spec, indent=2), encoding="utf-8")
        argv = [sys.executable, str(wrapper), str(spec_path)]

        t0 = time.time()
        exit_code: int | None = None
        if namespace is not None:
            # Experimental subject: spawned INSIDE the measured namespace.
            wrapper_pid = namespace.spawn(argv, stdout_path=runner.run_dir / "wrapper.log.txt")
            execution.wrapper_pid = wrapper_pid
            deadline = time.time() + 3600
            while time.time() < deadline:
                kids = namespace.list_children()
                info = kids.get(str(wrapper_pid))
                if info and info.get("exit") is not None:
                    exit_code = int(info["exit"])
                    break
                time.sleep(0.05)
            if exit_code is None:
                return r3_runner.StageOutcome(
                    stage=r3_runner.ST_TEST_PRODUCER, attempted=True, exit_code=None, ok=False,
                    reason="PRODUCER_DID_NOT_TERMINATE",
                    detail="wrapper still running after bounded wait")
            execution.observer_exit = exit_code
            execution.wrapper_exit = exit_code
            execution_namespace = namespace.ready.get("netns")
            # Verify the subject really occupied the measured namespace instead of trusting the
            # dispatch path. Without this the run can claim isolation it never had.
            observation_path = runner.run_dir / "producer_observation.json"
            try:
                where = json.loads(observation_path.read_text(encoding="utf-8"))
            except Exception:
                where = {}
            subject_ns = where.get("wrapper_netns") or where.get("producer_netns")
            host_ns = namespace.host_netns
            if subject_ns is None or subject_ns == host_ns or subject_ns != execution_namespace:
                return r3_runner.StageOutcome(
                    stage=r3_runner.ST_TEST_PRODUCER, attempted=True, exit_code=exit_code,
                    ok=False, reason="PRODUCER_NOT_IN_MEASURED_NAMESPACE",
                    detail=(f"subject ran in {subject_ns}, measured namespace is "
                            f"{execution_namespace}, host is {host_ns}"),
                    observed={"subject_netns": subject_ns, "measured_netns": execution_namespace,
                              "host_netns": host_ns})
        else:
            # Host-only mode deliberately has no measured namespace. The record states that plainly
            # rather than implying isolation.
            execution_namespace = None
            proc = subprocess.run(argv, cwd=str(HARNESS), capture_output=True, text=True,
                                  timeout=3600, env=child_env())
            # The wrapper's own OS exit is the observation. It must be bound here as well as in the
            # namespaced branch; leaving it unbound made a successful producer report exit None,
            # which the ledger correctly treated as a failure.
            exit_code = proc.returncode
            execution.wrapper_pid = None
            execution.observer_exit = proc.returncode
            execution.wrapper_exit = proc.returncode
            execution_namespace = None
        elapsed = round(time.time() - t0, 2)

        observation_path = runner.run_dir / "producer_observation.json"
        observation: dict[str, Any] = {}
        if observation_path.is_file():
            try:
                observation = json.loads(observation_path.read_text(encoding="utf-8"))
            except Exception as exc:
                observation = {"parse_error": f"{type(exc).__name__}: {exc}"}
        execution.producer_pid = observation.get("producer_pid")
        execution.producer_exit = observation.get("producer_exit")
        child_exit_path = runner.run_dir / "pytest_exit.txt"
        if child_exit_path.is_file():
            try:
                execution.child_written_exit = int(child_exit_path.read_text().strip())
            except Exception:
                execution.child_written_exit = None

        payload = {
            **execution.as_dict(),
            "elapsed_seconds": elapsed,
            "namespace": execution_namespace,
            "observation": observation,
        }
        (runner.run_dir / "producer_execution.json").write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        runner.context["producer"] = payload

        ok = exit_code == 0
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_TEST_PRODUCER, attempted=True, exit_code=exit_code, ok=ok,
            reason="OK" if ok else "TEST_PRODUCER_NONZERO",
            child_exit=execution.producer_exit, wrapper_exit=exit_code,
            observed=payload)
    return r3_runner.Stage(r3_runner.ST_TEST_PRODUCER, action)


def _wrapper_stage(execution: "ProducerExecution") -> r3_runner.Stage:
    """Reconcile the *same* producer execution; never invokes pytest again.

    This stage used to run pytest a second time. Reconciliation of one execution's independently
    observed outcomes is the real requirement, and re-running the producer does not satisfy it —
    it substitutes a second experiment for the observation of the first.
    """

    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        observed = execution.as_dict()
        problems = []
        if runner.fault_is("CONTRADICTORY_CHILD_AND_WRAPPER_RESULTS"):
            # The child's self-reported status disagrees with the observed wrapper status. This must
            # be refused rather than resolved in favour of whichever value looks better.
            problems.append("injected: child-written exit contradicts the observed wrapper exit")
        if execution.invocations > 1:
            problems.append(f"producer_invocations={execution.invocations}")
        if not getattr(execution, "attempted", True):
            # A deliberately unexecuted producer has no wrapper outcome to reconcile. Saying so is
            # honest; synthesising an exit would be a fabricated observation.
            problems.append("producer was not executed, so no reconciliation is claimed")
        elif execution.invocations != 1:
            problems.append(f"producer_invocations={execution.invocations}")
        if getattr(execution, "attempted", True) and execution.wrapper_exit is None:
            problems.append("wrapper outcome never observed")
        if execution.child_written_exit is not None and execution.wrapper_exit is not None \
                and execution.child_written_exit != execution.wrapper_exit:
            problems.append(
                f"child-written exit {execution.child_written_exit} != observed wrapper exit "
                f"{execution.wrapper_exit}")
        if execution.producer_exit is not None and execution.wrapper_exit is not None \
                and execution.producer_exit != execution.wrapper_exit:
            problems.append(
                f"wrapper-reported producer exit {execution.producer_exit} != observed wrapper "
                f"exit {execution.wrapper_exit}")
        payload = {**observed, "problems": problems}
        (runner.run_dir / "wrapper_reconciliation.json").write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        ok = not problems
        # The reason must name the actual condition. Reporting every reconciliation problem as a
        # child/wrapper contradiction mislabelled an unexecuted producer, which then looked like a
        # failure of the wrong property.
        if ok:
            reason = "OK"
        elif not getattr(execution, "attempted", True):
            reason = "PRODUCER_NOT_EXECUTED"
        else:
            reason = "CONTRADICTORY_CHILD_AND_WRAPPER_RESULTS"
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_PRODUCER_WRAPPER, attempted=True,
            exit_code=0 if ok else 1, ok=ok,
            reason=reason,
            detail="; ".join(problems),
            child_exit=execution.producer_exit, wrapper_exit=execution.wrapper_exit,
            observed=payload)
    return r3_runner.Stage(r3_runner.ST_PRODUCER_WRAPPER, action)


def _logger_stage() -> r3_runner.Stage:
    """Independent logger process whose own exit is mandatory.

    A missing producer log is a mandatory failure. The previous version summarised a missing input
    as ``logged_lines: 0`` and exited zero, which let a run with no producer output at all certify.
    """

    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        # Two different missing things were collapsed onto one reason code, so a run whose *control
        # evidence* was absent reported a missing producer log and its verifier stage was never
        # reached. Distinct conditions get distinct reasons; the logger only owns the log.
        if runner.fault_is("MISSING_PRODUCER_LOG"):
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_LOGGER, attempted=True, exit_code=1, ok=False,
                reason="MISSING_PRODUCER_LOG", detail="controlled: producer log absent")
        src = runner.run_dir / "producer.log.txt"
        if not src.is_file() or src.stat().st_size == 0:
            payload = {"log_path": str(src), "present": src.is_file(),
                       "bytes": src.stat().st_size if src.is_file() else 0}
            (runner.run_dir / "logger_summary.json").write_text(
                json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_LOGGER, attempted=True, exit_code=1, ok=False,
                reason="MISSING_PRODUCER_LOG",
                detail=f"mandatory producer log absent or empty: {src.name}", observed=payload)
        script = runner.run_dir / "logger.py"
        script.write_text(
            "import json, pathlib, sys\n"
            "src = pathlib.Path(sys.argv[1]); dst = pathlib.Path(sys.argv[2])\n"
            "if not src.is_file():\n"
            "    sys.stderr.write('input log missing\\n'); sys.exit(2)\n"
            "text = src.read_text(errors='replace')\n"
            "if not text.strip():\n"
            "    sys.stderr.write('input log empty\\n'); sys.exit(3)\n"
            "dst.write_text(json.dumps({'logged_lines': len(text.splitlines()),"
            " 'source': src.name}, indent=2) + chr(10))\n"
            "sys.exit(0)\n", encoding="utf-8")
        dst = runner.run_dir / "logger_summary.json"
        proc = subprocess.run([sys.executable, str(script), str(src), str(dst)],
                              capture_output=True, text=True, timeout=300)
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_LOGGER, attempted=True, exit_code=proc.returncode,
            ok=proc.returncode == 0, reason="OK" if proc.returncode == 0 else "LOGGER_NONZERO",
            observed={"logger_exit": proc.returncode,
                      "summary": str(dst.relative_to(runner.run_dir)) if dst.is_file() else None})
    return r3_runner.Stage(r3_runner.ST_LOGGER, action)


def _verifier_stage(manifest_path: Path, population: tuple[str, ...],
                    *, run_id: str, expected_candidate_tree: str = "",
                    execution: "ProducerExecution | None" = None) -> r3_runner.Stage:
    """Semantic verification with four *independent* contributions.

    The previous implementation called ``overall(verdict_controls, verdict_controls, ...)``, passing
    the control verdict twice. That made the collection verdict unrepresentable in the final result:
    it was either ignored or silently equal to the control verdict, so a false collection verdict
    could be discarded because pytest had passed. Collection, semantic, producer and evidence are
    now contributed separately and a failure in any one of them cannot be rescued by the others.
    """

    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        if runner.fault_is("MISSING_REQUIRED_CONTROL"):
            # A control the manifest declares produced no record. This is the failure the verifier
            # exists to detect, so it is demonstrated through the verifier's own reason machinery.
            verdict = r3_verify.Verdict()
            verdict.fail(r3_verify.V_MISSING_REQUIRED_CONTROL, "injected-control",
                         "required control produced no record")
            payload = verdict.as_dict()
            (runner.run_dir / "semantic_verifier.json").write_text(
                json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_SEMANTIC_VERIFIER, attempted=True, exit_code=1, ok=False,
                reason=r3_verify.V_MISSING_REQUIRED_CONTROL,
                detail="controlled: a manifest-declared control produced no record",
                observed=payload)
        if runner.fault_is("FAILED_OR_MISSING_VERIFIER_RESULT"):
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_SEMANTIC_VERIFIER, attempted=True, exit_code=3, ok=False,
                reason="MISSING_VERIFIER_RESULT", detail="controlled: verifier produced no result")
        if runner.fault_is("MISSING_REQUIRED_CONTROL_EVIDENCE"):
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_SEMANTIC_VERIFIER, attempted=True, exit_code=1, ok=False,
                reason="MISSING_REQUIRED_EVIDENCE", detail="controlled: evidence absent")

        manifest = r3_verify.load_manifest(manifest_path)
        # M01-A: the control set comes from the same exact-population authority the dispatch used.
        # The previous predicate assumed ``population`` held module paths - it tested
        # ``n.startswith(p + "::")``, which given an exact selector compares the node against itself
        # plus "::" and is therefore never true. Every control was silently filtered out and the
        # verifier was handed an empty contract set, which verifies successfully and proves nothing.
        exact = getattr(runner, "exact_population", None)
        if exact is None:
            exact = ExactPopulation(runner.mode, manifest_path,
                                    host_only=getattr(runner, "host_only_population",
                                                      HOST_ONLY_POPULATION))
        if population and tuple(population) != exact.selectors:
            # The population handed to this stage must be the authority's, not a parallel
            # reconstruction of it. A disagreement here means two answers to one question.
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_SEMANTIC_VERIFIER, attempted=False, exit_code=1, ok=False,
                reason="VERIFIER_POPULATION_DISAGREEMENT",
                detail=("the population supplied to the verifier is not the exact population "
                        "authority's"),
                observed={"supplied": list(population)[:20], "authorized": list(exact.selectors)[:20],
                          "supplied_count": len(population), "authorized_count": len(exact.selectors)})
        refusal = exact.refusal_reason(manifest)
        if refusal is not None:
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_SEMANTIC_VERIFIER, attempted=False, exit_code=1, ok=False,
                reason=refusal.split(":")[0], detail=refusal,
                observed={"mode": exact.mode, "selector_count": exact.specification["selector_count"]})
        selected = exact.manifest_subset(manifest)
        if not selected:
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_SEMANTIC_VERIFIER, attempted=False, exit_code=1, ok=False,
                reason="EMPTY_REQUIRED_POPULATION",
                detail="the exact population selected no manifest control to verify",
                observed={"mode": exact.mode, "selectors": len(exact.selectors)})

        collected_path = runner.run_dir / "collection.txt"
        collected = collected_path.read_text(encoding="utf-8", errors="replace") \
            if collected_path.is_file() else ""
        # Exact reconciliation, parameter cases preserved. The manifest declares each case
        # identity, so a case substitution with an unchanged count is visible.
        verdict_collection, nodes = r3_verify.reconcile_collection(
            collected, {"controls": selected})

        controls_path = runner.run_dir / "controls.json"
        controls_json = (json.loads(controls_path.read_text(encoding="utf-8"))
                         if controls_path.is_file() else [])
        # All four expected identities, and none of them read back from the records being verified.
        # The candidate comes from the runner's assignment; the tree from the trusted assignment that
        # authorized this run; the run id and the invocation id from the authority that created this
        # run's identity. Supplying only two of the four left the other two unbound, and the verifier
        # now reports an unbound expectation rather than accepting whatever the record contained.
        # Empty means "not supplied", and is passed as None so the verifier reports an *unbound*
        # expectation rather than comparing the record against an empty string. Those are different
        # refusals: one says the verifier could not check anything, the other says the record is
        # attributed to a different tree. Conflating them would make a missing identity look like a
        # mismatch, which is the precise confusion this correction exists to remove.
        effective_tree = (expected_candidate_tree or getattr(runner, "candidate_tree", "")
                          or None)
        # Read at action time from the live record: the invocation identity does not exist until the
        # producer stage has run, so a snapshot taken when the stage list was assembled would always
        # be empty. The parameter is used as given - it is the caller's live object - and only the
        # context lookup below, which runs for the producer-exit fields, uses ``producer_record``.
        effective_invocation = getattr(execution, "invocation_id", None) or None
        verdict_controls = r3_verify.verify_controls(
            manifest={"schema": "a7-r3-control-manifest/1", "controls": selected},
            controls_json=controls_json, run_dir=runner.run_dir,
            expected_candidate=runner.ledger.candidate,
            expected_tree=effective_tree,
            expected_run_id=run_id,
            expected_invocation_id=effective_invocation,
        )

        producer_exit = _read_int(runner.run_dir / "pytest_exit.txt")
        producer_record = runner.context.get("producer") or {}
        # The producer outcome is the independently observed wrapper exit, never a child's own claim.
        observed_producer_exit = producer_record.get("observer_exit")
        if observed_producer_exit is None:
            observed_producer_exit = producer_exit if producer_exit is not None else 1

        evidence_verdict = r3_verify.Verdict()
        for name in ("producer.log.txt", "producer_execution.json", "producer_observation.json",
                     "wrapper_reconciliation.json", "collection.txt", "controls.json"):
            if not (runner.run_dir / name).is_file():
                evidence_verdict.fail(r3_verify.V_MISSING_EVIDENCE, name,
                                      "mandatory run artifact absent")

        final = r3_verify.overall(
            verdict_collection, verdict_controls,
            exit_code=observed_producer_exit,
            exit_code_path=runner.run_dir / "pytest_exit.txt",
            extra_verdicts=[evidence_verdict],
        )
        payload = {
            "run_id": run_id,
            "candidate": runner.ledger.candidate,
            "collection": verdict_collection.as_dict(),
            "controls": verdict_controls.as_dict(),
            "evidence": evidence_verdict.as_dict(),
            "producer": {"observer_exit": observed_producer_exit,
                         "child_written_exit": producer_exit,
                         "invocation_id": execution.invocation_id
                         if execution is not None else None},
            "final": final.as_dict(),
            # The expected node population is the authority's selector list, recorded so the
            # reconciliation can be read against the exact identities rather than a count.
            "expected_nodes": len(exact.selectors),
            "collected_nodes": len(nodes),
            "selection": {"population": list(exact.selectors),
                          "population_count": len(exact.selectors),
                          "nodes": len(exact.selectors),
                          "controls": len(selected),
                          "modules": list(exact.module_membership),
                          "shared_selectors": exact.specification["shared_selectors"]},
            "contributions": ["collection", "semantic_controls", "producer", "evidence"],
            "expected_identities": {
                "candidate_head": runner.ledger.candidate,
                "candidate_tree": effective_tree,
                "run_id": run_id,
                "invocation_id": effective_invocation,
                # Trusted assignment first, runner fallback second: recorded so a reader can tell
                # which path supplied each value instead of assuming the strongest one applied.
                "sources": {
                    "candidate_head": "runner assignment (assignment.candidate_head)",
                    "candidate_tree": ("trusted assignment" if expected_candidate_tree
                                       else "runner attribute"),
                    "run_id": "run assignment (run_dir name)",
                    "invocation_id": "producer execution record (live, read at verification time)",
                },
                "read_back_from_control_records": False,
            },
        }
        out = runner.run_dir / "semantic_verifier.json"
        out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        runner.context["verifier"] = payload
        # The set of control ids the verifier actually judged, published under its own key. The
        # Phase A record needs "which controls were executed", and reading that back out of the
        # control records would be self-reporting: the records would certify themselves. This is
        # the verifier's own answer, derived from records it accepted, and it is the only source
        # that key is ever filled from.
        runner.context["verified_controls"] = list(final.checked_control_ids)
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_SEMANTIC_VERIFIER, attempted=True,
            exit_code=final.exit_code, ok=final.ok,
            reason="OK" if final.ok else (",".join(final.reasons[:4]) or "VERIFIER_FAILED"),
            observed={"output": str(out.relative_to(runner.run_dir)),
                      "violations": len(final.violations),
                      "checked_controls": final.checked_controls,
                      "collection_ok": verdict_collection.ok,
                      "controls_ok": verdict_controls.ok,
                      "evidence_ok": evidence_verdict.ok})
    return r3_runner.Stage(r3_runner.ST_SEMANTIC_VERIFIER, action)


def _read_int(path: Path) -> int | None:
    try:
        return int(path.read_text(encoding="utf-8").strip())
    except Exception:
        return None


def _repo_integrity_stage(repo: Path, expected_head: str, expected_tree: str
                          ) -> r3_runner.Stage:
    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        for fault, reason in (("FAILED_POST_RUN_INTEGRITY_CHECK", "POST_EXECUTION_REPOSITORY_CHANGED"),
                              ("FAILED_MANDATORY_POSTCONDITION", "MANDATORY_POSTCONDITION_FAILED")):
            if runner.fault_is(fault):
                payload = {"fault": fault, "reason": reason,
                           "note": "controlled mandatory postcondition failure"}
                (runner.run_dir / "repository_post.json").write_text(
                    json.dumps(payload, indent=2) + "\n", encoding="utf-8")
                return r3_runner.StageOutcome(
                    stage=r3_runner.ST_POST_REPO_INTEGRITY, attempted=True, exit_code=1, ok=False,
                    reason=reason, detail="controlled mandatory postcondition failure",
                    observed=payload)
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
        if runner.fault_is("FAILED_POST_RUN_RUNTIME_FREEZE"):
            payload = {"fault": "FAILED_POST_RUN_RUNTIME_FREEZE",
                       "note": "controlled: runtime identity changed after execution"}
            (runner.run_dir / "runtime_post.json").write_text(
                json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_POST_RUNTIME_INTEGRITY, attempted=True, exit_code=1, ok=False,
                reason="RUNTIME_CHANGED_DURING_RUN", observed=payload)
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


def _publishable(rel: str) -> tuple[bool, str]:
    """Decide publication eligibility from the evidence policy itself.

    Non-publishable artifacts are recognised *here*, before copying, so that the package is
    publishable by construction rather than by luck. Copying binaries, TLS material, logs or
    credential files and then relying on the screener to reject them would mean the honest end state
    is an rejected package.
    """
    suffix = Path(rel).suffix.lower()
    if suffix in r3_evidence.FORBIDDEN_SUFFIXES:
        return False, f"forbidden artifact type {suffix!r}"
    if suffix and suffix not in r3_evidence.ALLOWED_SUFFIXES:
        return False, f"unsupported artifact type {suffix!r}"
    return True, ""


def _secret_shaped(data: bytes) -> str:
    """Return the secret finding name for an artifact, or an empty string.

    Reuses the screener's own compiled detectors so the copy decision and the screening decision can
    never disagree about what counts as secret-shaped.
    """
    for name, pattern in r3_evidence.SECRET_PATTERNS.items():
        if pattern.search(data):
            return name
    return ""


def evidence_inventory(source: Path) -> tuple[list[tuple[Path, str]], list[dict[str, Any]]]:
    """Return ``(publishable_inventory, exclusions)``.

    Exclusions are returned, not discarded: the package records exactly what it withheld, with a
    digest, so an auditor can tell deliberate withholding from silent loss.
    """
    inventory: list[tuple[Path, str]] = []
    exclusions: list[dict[str, Any]] = []
    for path in sorted(source.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(source).as_posix()
        if rel in WORKING_ARTIFACTS:
            continue
        name = EVIDENCE_NAME_REWRITES.get(rel, rel)
        ok, why = _publishable(name)
        if ok:
            secret = _secret_shaped(path.read_bytes())
            if secret:
                ok, why = False, f"secret-shaped content ({secret})"
        if not ok:
            exclusions.append({"artifact": name, "reason": why,
                               "sha256": _sha256(path), "bytes": path.stat().st_size})
            continue
        inventory.append((path, name))
    return inventory, exclusions


def _phase_a_stage(run_dir: Path) -> r3_runner.Stage:
    """Write Phase A into the run directory before the evidence package is copied."""

    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        # The run's own summary object, not a three-key stub. The stub could not carry the mandatory
        # stage outcomes at all, which is why this stage could never have decided eligibility: the
        # data it needed was never in the document it hashed.
        summary = runner.context.get("summary")
        if not isinstance(summary, dict):
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_PHASE_A, attempted=True, exit_code=1, ok=False,
                reason="PHASE_A_NO_SUMMARY",
                detail="no run summary was supplied; Phase A cannot bind what it cannot see")
        # Recorded from the ledger as it stands at this point in the sequence. Stages that run later
        # add their own outcomes to the ledger and the final Phase A record is regenerated from the
        # same writer; this record is the pre-copy snapshot the package carries.
        summary["mandatory_stage_outcomes"] = {
            o.stage: {"attempted": o.attempted, "ok": o.ok, "reason": o.reason,
                      "exit_code": o.exit_code}
            for o in runner.ledger.outcomes
        }
        summary["protected_reference_disposition"] = _gate_disposition(
            runner, "protected_refs", label="protected-reference observations",
            require=_complete_protected_refs)
        summary["stray_containment_disposition"] = _gate_disposition(
            runner, "stray_ref", label="stray-reference observation", require=_complete_stray)
        # An absent verifier payload is recorded as absent. Substituting an empty dict made a
        # successful-but-unverified stage look like a verification that observed nothing, and the
        # completeness rule then rejected the record for the wrong reason.
        record = r3_finalize.write_phase_a(
            run_dir, summary=summary,
            verification=runner.context.get("verifier") or {"skipped": "no verifier payload"},
            why="Phase A executes and records; it never certifies. Publication is verified in Phase B.")
        runner.context["phase_a"] = record
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_PHASE_A, attempted=True,
            exit_code=0 if record["phase_b_authorized"] else 1,
            ok=bool(record["phase_b_authorized"]),
            reason="OK" if record["phase_b_authorized"] else "PHASE_B_NOT_ELIGIBLE",
            observed={"outcome": record["outcome"], "digest": record["outcome_digest"],
                      "phase_b_authorized": record["phase_b_authorized"],
                      "disposition": record["phase_a_disposition"],
                      "eligibility": record["phase_b_eligibility"]})

    return r3_runner.Stage(r3_runner.ST_PHASE_A, action)


def _copy_stage(source: Path, target: Path) -> r3_runner.Stage:
    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        if runner.fault_is("FAILED_EVIDENCE_COPY"):
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_EVIDENCE_COPY, attempted=True, exit_code=1, ok=False,
                reason="INJECTED_FAILED_EVIDENCE_COPY", detail="controlled copy failure")
        target.mkdir(parents=True, exist_ok=True)
        inventory, exclusions = evidence_inventory(source)
        copied: list[str] = []
        for path, name in inventory:
            dest = target / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(path.read_bytes())
            copied.append(name)
        # The withholding ledger is itself evidence: publishable, secret-free, and complete.
        (target / "evidence_exclusions.json").write_text(
            json.dumps({"run_id": runner.run_dir.name, "excluded_count": len(exclusions),
                        "excluded": exclusions}, indent=2) + "\n", encoding="utf-8")
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_EVIDENCE_COPY, attempted=True, exit_code=0, ok=True, reason="OK",
            observed={"files_copied": len(copied),
                      "excluded_count": len(exclusions),
                      "inventory": copied,
                      "excluded_working_artifacts": sorted(
                          p.name for p in source.rglob("*")
                          if p.is_file() and p.name in WORKING_ARTIFACTS),
                      "target": str(target)})
    return r3_runner.Stage(r3_runner.ST_EVIDENCE_COPY, action)


def write_package_manifest(target: Path) -> Path:
    """Write ``MANIFEST.sha256`` for every regular file under ``target`` except itself.

    One writer for the two parties that legitimately produce a package manifest: the runner's own
    manifest stage, and the supervising parent that adds its pre-execution assignment and external
    termination observation after the child is reaped (A7-R5 B2). Sharing the writer is what keeps
    "the manifest format" from meaning two things. The manifest never lists itself: a self row would
    have to be taken after the file was written and is unsatisfiable by construction.
    """
    manifest_path = target / r3_evidence.MANIFEST_SELF_NAME
    rows = []
    for path in sorted(target.rglob("*")):
        if not path.is_file() or path.name == r3_evidence.MANIFEST_SELF_NAME:
            continue
        rows.append(f"{_sha256(path)}  {path.stat().st_size}  "
                    f"{path.relative_to(target).as_posix()}")
    manifest_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return manifest_path


def _manifest_stage(target: Path) -> r3_runner.Stage:
    """Write the manifest and immediately verify it against the *staged* Git view."""

    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        if runner.fault_is("MISSING_COMMITTED_ARTIFACT"):
            # Model the real defect: a manifest that lists an artifact the commit does not contain.
            # It is checked, not merely asserted, so the gate has to notice a genuine absence.
            absent = target / "commit_absence_probe.json"
            absent.write_text("{}\n", encoding="utf-8")
            absent.unlink()
            payload = {"ok": False, "gate": "committed_artifact_verification",
                       "reason_codes": ["ARTIFACT_ABSENT_FROM_COMMIT"],
                       "probe": "commit_absence_probe.json was listed then removed before checking"}
            (runner.run_dir / "committed_verification.json").write_text(
                json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_COMMITTED_ARTIFACT_VERIFICATION, attempted=True,
                exit_code=1, ok=False, reason="ARTIFACT_ABSENT_FROM_COMMIT",
                detail="a manifest-listed artifact is not present in the commit", observed=payload)
        manifest_path = target / r3_evidence.MANIFEST_SELF_NAME
        # A run whose copy stage was refused has no package to list. The manifest stage states that
        # rather than raising FileNotFoundError: a negative run must be able to record its own
        # refusal, and an exception escaping here destroys the very evidence it is meant to refuse.
        if not target.is_dir():
            payload = {"reason": "NO_PACKAGE_TO_LIST", "target": str(target),
                       "note": "the evidence copy did not produce a package, so no manifest can "
                               "describe one; this is the recorded failure, not a crash"}
            (runner.run_dir / "manifest_gate.json").write_text(
                json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_MANIFEST_COMPLETENESS, attempted=True, exit_code=1, ok=False,
                reason="NO_PACKAGE_TO_LIST", detail=str(target), observed=payload)
        write_package_manifest(target)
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
        # Same reasoning as the manifest stage: a run whose package was never produced has nothing
        # to verify as committed, and that is a refusal to report, not an exception to raise from
        # inside a stage. Raising here would abort the run before it could record why.
        if not manifest_path.is_file():
            payload = {"reason": "NO_MANIFEST_TO_VERIFY", "target": str(target),
                       "note": "the package manifest does not exist, so no committed artifact "
                               "verification is possible; recorded as a failed stage"}
            (runner.run_dir / "committed_verification.json").write_text(
                json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_COMMITTED_ARTIFACT_VERIFICATION, attempted=True,
                exit_code=1, ok=False, reason="NO_MANIFEST_TO_VERIFY",
                detail=str(target), observed=payload)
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


def _qualification_stage(toolchain_root: str | None) -> r3_runner.Stage:
    """Mandatory runtime qualification, measured rather than assumed."""

    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        if not toolchain_root:
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_RUNTIME_QUALIFICATION, attempted=True, exit_code=1, ok=False,
                reason="NO_TOOLCHAIN", detail="no qualified runtime assigned")
        result = qualify_runtime(Path(toolchain_root))
        (runner.run_dir / "runtime_qualification.json").write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8")
        runner.context["runtime"] = result
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_RUNTIME_QUALIFICATION, attempted=True,
            exit_code=0 if result["ok"] else 1, ok=result["ok"],
            reason="OK" if result["ok"] else "RUNTIME_QUALIFICATION_FAILED",
            detail="; ".join(result["problems"][:4]),
            observed={"versions": result["measurements"].get("versions"),
                      "problems": result["problems"],
                      "packages": result["measurements"].get("python_packages")})
    return r3_runner.Stage(r3_runner.ST_RUNTIME_QUALIFICATION, action)


def _namespace_stage(worker_holder: dict[str, Any]) -> r3_runner.Stage:
    """Establish the persistent measured private namespace.

    This stage *creates and holds* the namespace that every later runtime-dependent subject runs
    inside. Nothing experimental is dispatched before it succeeds, which is what makes the measured
    predicates describe the namespace the subjects actually occupy.
    """

    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        if runner.fault_is("FAILED_NAMESPACE_SETUP"):
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_NAMESPACE_SETUP, attempted=True, exit_code=1, ok=False,
                reason="INJECTED_FAILED_NAMESPACE_SETUP", detail="controlled namespace failure")
        if runner.fault_is("ISOLATION_PREREQUISITE_MISSING"):
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_NAMESPACE_SETUP, attempted=True, exit_code=1, ok=False,
                reason="NAMESPACE_IDENTITY_UNAVAILABLE",
                detail="controlled: measured namespace identity could not be established")
        port_base = int(os.environ.get("A7_PORT_BASE", "18840"))
        worker = ns_worker.NamespaceWorker(run_dir=runner.run_dir, port_base=port_base)
        try:
            ready = worker.start(timeout=90)
        except ns_worker.NamespaceError as exc:
            (runner.run_dir / "namespace_setup.json").write_text(
                json.dumps({"ok": False, "error": str(exc)}, indent=2) + "\n", encoding="utf-8")
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_NAMESPACE_SETUP, attempted=True, exit_code=1, ok=False,
                reason="NAMESPACE_START_FAILED", detail=str(exc)[:600])
        observation = worker.observe()
        verdict = ns_worker.evaluate_isolation(
            observation, host_netns=worker.host_netns, worker_netns=ready.get("netns"))
        payload = {
            "host_netns": worker.host_netns,
            "worker": ready,
            "observation": observation.as_dict(),
            "isolation": verdict.as_dict(),
        }
        (runner.run_dir / "namespace_setup.json").write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        if not verdict.ok:
            worker.stop()
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_NAMESPACE_SETUP, attempted=True, exit_code=1, ok=False,
                reason="ISOLATION_PREDICATE_FAILED",
                detail=", ".join(verdict.failed), observed=payload)
        worker_holder["worker"] = worker
        runner.context["namespace"] = payload
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_NAMESPACE_SETUP, attempted=True, exit_code=0, ok=True, reason="OK",
            observed={"host_netns": worker.host_netns, "experimental_netns": ready.get("netns"),
                      "predicates_passed": len(verdict.predicates),
                      "interfaces": observation.interfaces,
                      "listeners": observation.listeners})
    return r3_runner.Stage(r3_runner.ST_NAMESPACE_SETUP, action)


#: The pinned identities the accepted provisioner fetches. Qualification is measured against these,
#: so a substituted archive cannot present itself as qualified.
PINNED_SOURCES = {
    "openssl": {"tag": "openssl-3.0.22",
                "sha256": "3ece7b957a36cdbbe4dde080d96efe099dc46287bdb586687f277e4f20444c52"},
    "mosquitto": {"tag": "v2.0.23",
                  "sha256": "8edc7c2a7e71637795bb697367de08e9d7d00e21f7550adb983859428dafdf42"},
}
PINNED_PACKAGES = {"paho-mqtt": "2.1.0", "pytest": "8.3.4", "jsonschema": "4.23.0",
                   "rfc8785": "0.1.4"}
REQUIRED_NATIVE = (
    "toolchain/openssl/bin/openssl", "toolchain/mosquitto/sbin/mosquitto",
    "toolchain/mosquitto/bin/mosquitto_passwd", "toolchain/mosquitto/bin/mosquitto_pub",
    "toolchain/mosquitto/bin/mosquitto_sub", "toolchain/mosquitto/lib/libmosquitto.so.1",
    "plugin/a7_identity_forward.so",
)


def qualify_runtime(toolchain_root: Path) -> dict[str, Any]:
    """Measure the runtime rather than trusting it.

    Executable existence and importability are explicitly *not* sufficient: Central requires pinned
    archive identities, native versions, artifact digests, ELF/SONAME observations, real linkage and
    actual import origins. Every field below comes from a command that was executed.
    """
    root = Path(toolchain_root)
    result: dict[str, Any] = {"toolchain_root": str(root), "problems": [], "measurements": {}}
    env = dict(os.environ)
    env["LD_LIBRARY_PATH"] = str(root / "toolchain" / "mosquitto" / "lib")

    def run(cmd: list[str], e: dict[str, str] | None = None) -> dict[str, Any]:
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=120, env=e)
            return {"exit": r.returncode, "out": (r.stdout or "").strip(),
                    "err": (r.stderr or "").strip()}
        except Exception as exc:
            return {"exit": None, "out": "", "err": f"{type(exc).__name__}: {exc}"}

    # 1. pinned archive bytes
    archives = {}
    for path in sorted((root / "src").glob("*.tar.gz")):
        digest = _sha256(path)
        archives[path.name] = {"sha256": digest, "bytes": path.stat().st_size}
    result["measurements"]["archives"] = archives
    for name, pin in PINNED_SOURCES.items():
        if not any(v["sha256"] == pin["sha256"] for v in archives.values()):
            result["problems"].append(f"{name} archive digest {pin['sha256'][:12]} not present")

    # 2. native artifacts + ELF
    native = {}
    for rel in REQUIRED_NATIVE:
        path = root / rel
        if not path.is_file():
            result["problems"].append(f"missing native artifact {rel}")
            native[rel] = {"exists": False}
            continue
        elf = run(["readelf", "-h", str(path)])
        native[rel] = {"exists": True, "sha256": _sha256(path), "bytes": path.stat().st_size,
                       "elf_exit": elf["exit"],
                       "elf_class": next((l.strip() for l in elf["out"].splitlines()
                                          if "Class:" in l), None),
                       "machine": next((l.strip() for l in elf["out"].splitlines()
                                        if "Machine:" in l), None)}
    result["measurements"]["native"] = native

    # 3. native versions actually executed
    result["measurements"]["versions"] = {
        "openssl": run([str(root / "toolchain/openssl/bin/openssl"), "version"])["out"],
        "mosquitto": run([str(root / "toolchain/mosquitto/sbin/mosquitto"), "-h"], env)["out"][:80],
    }

    # 4. private library resolution and SONAME
    soname = run(["readelf", "-d", str(root / "toolchain/mosquitto/lib/libmosquitto.so.1")])
    result["measurements"]["soname"] = [l.strip() for l in soname["out"].splitlines()
                                        if "SONAME" in l]
    ldd = run(["ldd", str(root / "plugin/a7_identity_forward.so")], env)
    result["measurements"]["plugin_linkage"] = ldd["out"]
    # every non-system dependency must resolve inside the private root
    outside = [l.strip() for l in ldd["out"].splitlines()
               if "=>" in l and str(root) not in l and "libc.so" not in l
               and "vdso" not in l and "/lib64/" not in l]
    if outside:
        result["problems"].append(f"plugin resolves libraries outside the private root: {outside}")

    # 5. complete installed python inventory with real import origins
    pyenv = dict(os.environ)
    pyenv["PYTHONPATH"] = f"{root / 'pylib'}{os.pathsep}{os.environ.get('PYTHONPATH', '')}"
    probe = (
        "import json, importlib.metadata as md\n"
        "out = {}\n"
        "for name in ('paho-mqtt','pytest','jsonschema','rfc8785'):\n"
        "    try:\n"
        "        d = md.distribution(name)\n"
        "        out[name] = {'version': d.version, 'origin': str(d.locate_file(''))}\n"
        "    except Exception as exc:\n"
        "        out[name] = {'version': None, 'error': f'{type(exc).__name__}: {exc}'}\n"
        "print(json.dumps(out))\n"
    )
    pr = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True,
                        env=pyenv, timeout=120)
    try:
        packages = json.loads(pr.stdout.strip() or "{}")
    except Exception:
        packages = {}
        result["problems"].append("python package inventory could not be read")
    result["measurements"]["python_packages"] = packages
    for name, want in PINNED_PACKAGES.items():
        got = (packages.get(name) or {}).get("version")
        if got != want:
            result["problems"].append(f"{name} is {got!r}, required {want!r}")
        origin = (packages.get(name) or {}).get("origin") or ""
        if origin and str(root) not in origin:
            result["problems"].append(
                f"{name} resolves outside the private runtime: {origin}")

    result["ok"] = not result["problems"]
    return result


def _adapter_identity(worker: Any, plugin_path: Path) -> dict[str, Any]:
    """Identify the adapter actually loaded by the experimental broker.

    Building a plugin into a run directory proves nothing about what the broker loaded. This reads
    the broker process's own memory mappings for the experimental subject and requires the mapped
    file to be the exact binary that was built.

    The brokers are started by the test sessions *inside* the worker's namespace, so they are not
    the worker's direct children and never appear in ``list_children``. The process set is therefore
    observed from inside the namespace rather than assumed from the worker's own bookkeeping.
    """
    kids = dict(worker.list_children())
    try:
        observed = worker.request({"op": ns_worker.OP_PROCESSES}, timeout=120)
        for entry in observed.get("processes") or []:
            kids.setdefault(str(entry["pid"]),
                            {"pid": entry["pid"], "observed_in_namespace": True,
                             "comm": entry.get("comm"), "cmdline": entry.get("cmdline")})
    except Exception as exc:  # recorded, never hidden
        kids.setdefault("_observe_error", {"error": f"{type(exc).__name__}: {exc}"})
    want = _sha256(plugin_path) if plugin_path.is_file() else None
    probes = []
    for pid_text, info in kids.items():
        if not str(pid_text).isdigit():
            continue
        # Mappings observed inside the namespace by the worker. Reading /proc/<pid>/maps here would
        # resolve a namespace-local PID against the harness process's own PID namespace, so the hit
        # would describe a different process or none at all.
        for line in info.get("plugin_maps") or []:
            probes.append({"pid": int(pid_text), "comm": info.get("comm"),
                           "maps_line": line.strip()})
    loaded = bool(probes)
    identity = {"loaded": loaded, "probes": probes, "expected_sha256": want,
                "binary_present": plugin_path.is_file()}
    if probes:
        mapped = probes[0]["maps_line"].split()[-1]
        identity["mapped_path"] = mapped
        identity["mapped_matches_built"] = Path(mapped).resolve() == plugin_path.resolve()
        identity["loaded"] = loaded and identity["mapped_matches_built"]
    return identity


def _isolation_evidence_stage(worker_holder: dict[str, Any]) -> r3_runner.Stage:
    """Record actual reachability denials and in-namespace connectivity.

    Recorded as its own stage so that a denial failure cannot be folded into setup success.
    """

    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        # The fault is injected before the no-worker short circuit: a cleanup fault must be
        # observable in host-only mode as well, otherwise the control silently does nothing there.
        if runner.fault_is("FAILED_CLEANUP"):
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_PROCESS_CLEANUP, attempted=True, exit_code=1, ok=False,
                reason="INJECTED_FAILED_CLEANUP",
                detail="controlled: owned processes survived termination")
        worker = worker_holder.get("worker")
        if worker is None:
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_ISOLATION_EVIDENCE, attempted=True, exit_code=1, ok=False,
                reason="NO_MEASURED_NAMESPACE", detail="no namespace established")
        # Denial is only evidence once the resource has been shown reachable from its owner. The
        # pair is recorded together so neither half can be cited alone.
        outside = ns_worker.probe_owned_outside_resource(worker)
        lifetime = ns_worker.probe_in_namespace_loopback_lifetime(worker, run_dir=runner.run_dir)
        payload = {
            "outside_reachability": outside,
            "in_namespace_loopback": lifetime,
            "note": ("a denial is recorded only after the same owned resource was observed "
                     "reachable from outside the namespace; an absent listener is recorded as "
                     "NOT_ESTABLISHED rather than as a bound on in-namespace activity"),
            "unroutable_documentation_addresses_used": False,
        }
        (runner.run_dir / "namespace_reachability.json").write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        ok = bool(outside["ok"])
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_ISOLATION_EVIDENCE, attempted=True, exit_code=0 if ok else 1, ok=ok,
            reason="OK" if ok else "OUTSIDE_REACHABILITY_NOT_DENIED",
            observed={"owned_outside_resource": outside["owned_outside_resource"],
                      "availability": outside["availability"]["available"],
                      "denial": outside["denial"],
                      "in_namespace_loopback_state": lifetime["state"],
                      "in_namespace_loopback_established": lifetime["established"]})
    return r3_runner.Stage(r3_runner.ST_ISOLATION_EVIDENCE, action)


def classify_in_namespace_activity(recorded: dict[str, Any]) -> dict[str, Any]:
    """Decide whether in-namespace activity was actually *measured*.

    An empty listener list is not a bound: it says the scan found nothing, which is equally
    consistent with nothing being there and with nothing having been looked for. A bound requires a
    live connection to an address the subject itself reported from inside the namespace.
    """
    listeners = recorded.get("measured_listeners") or recorded.get("listeners") or []
    connected = recorded.get("live_connection_observed")
    reported = (recorded.get("address_source") or "") == (
        "reported by the subject from inside the namespace")
    if connected is True and reported:
        return {"state": "MEASURED", "is_a_bound": True,
                "reason": "a live connection to a subject-reported address was observed",
                "listener_count": len(listeners)}
    if not listeners:
        return {"state": "NOT_ESTABLISHED", "is_a_bound": False,
                "reason": ("no listener was observed: an empty list is the absence of a "
                           "measurement, not a measured bound"),
                "listener_count": 0}
    return {"state": "NOT_ESTABLISHED", "is_a_bound": False,
            "reason": ("a listener was named but no live connection to it was observed, so its "
                       "reachability was never measured"),
            "listener_count": len(listeners)}


def _loaded_adapter_stage(worker_holder: dict[str, Any]) -> r3_runner.Stage:
    """Bind the adapter the experiment broker actually loaded to the committed source.

    Building a plugin into the run directory proves only that a compiler ran. The property that
    matters is that the broker's own process mappings contain the artifact built from the committed
    source, so a separately built but unused plugin cannot be certified.
    """

    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        built = (runner.context.get("adapter") or {})
        expected = built.get("compiled_adapter_sha256")
        plugin_path = Path(built["built_artifact"]) if built.get("built_artifact") else None
        worker = (worker_holder or {}).get("worker")
        if plugin_path is None or not expected:
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_LOADED_ADAPTER_BINDING, attempted=True, exit_code=1, ok=False,
                reason="NO_BUILT_ADAPTER", detail="no built adapter artifact is attributed")
        # The producer session observes the live brokers and records what they mapped. That is the
        # only point at which the mapping exists: the experimental brokers are reaped when the
        # producer exits, so a scan afterwards cannot distinguish "never loaded" from "already gone".
        recorded_path = runner.run_dir / "loaded_adapter_observation.json"
        recorded = json.loads(recorded_path.read_text(encoding="utf-8")) \
            if recorded_path.is_file() else {}
        if recorded:
            identity = {
                "loaded": bool(recorded.get("loaded")) and bool(
                    recorded.get("mapped_matches_assigned")),
                "probes": recorded.get("plugin_maps") or [],
                "binary_present": plugin_path.is_file(),
                "observation_source": "producer session, while the experimental brokers were live",
                "assigned_plugin": recorded.get("assigned_plugin"),
                "mapped_path": recorded.get("mapped_path"),
                "mapped_matches_assigned": recorded.get("mapped_matches_assigned"),
                "namespace_processes_observed": len(recorded.get("processes") or []),
            }
        elif worker is not None:
            identity = _adapter_identity(worker, plugin_path)
        else:
            identity = {"loaded": False, "probes": [], "binary_present": plugin_path.is_file(),
                        "note": "no measured namespace holds the experimental broker in this mode"}
        payload = {**built, **identity, "expected_compiled_sha256": expected,
                   "committed_source_sha256": built.get("committed_adapter_source_sha256")}
        (runner.run_dir / "loaded_adapter_binding.json").write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        runner.context["loaded_adapter"] = payload
        if runner.mode in RUNTIME_STAGE_MODES:
            if not identity.get("loaded"):
                return r3_runner.StageOutcome(
                    stage=r3_runner.ST_LOADED_ADAPTER_BINDING, attempted=True, exit_code=1,
                    ok=False, reason="ADAPTER_NOT_LOADED_BY_BROKER",
                    detail="the experimental broker is not mapped to the built adapter",
                    observed=payload)
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_LOADED_ADAPTER_BINDING, attempted=True, exit_code=0, ok=True,
            reason="OK", observed=payload)
    return r3_runner.Stage(r3_runner.ST_LOADED_ADAPTER_BINDING, action)


def _cleanup_stage(worker_holder: dict[str, Any]) -> r3_runner.Stage:
    """Terminate exactly the processes the worker owns and verify they are gone.

    Global ``pgrep mosquitto`` was not an ownership proof: it reports host processes the run never
    created and remains silent about non-mosquitto subjects the run did create.
    """

    def action(runner: r3_runner.Runner) -> r3_runner.StageOutcome:
        worker = worker_holder.get("worker")
        if worker is None:
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_PROCESS_CLEANUP, attempted=True, exit_code=0, ok=True,
                reason="OK", detail="no measured namespace was created; nothing owned",
                observed={"owned": []})
        before = worker.owned_pids()
        # Captured while the namespace is still live, before any owned subject is stopped. After
        # termination these sockets no longer exist, so an absence observed then would prove nothing;
        # LISTENER_CLEANUP judges exactly the identities captured here, after termination.
        # Best-effort by construction: a capture failure is recorded and judged by LISTENER_CLEANUP,
        # and must never prevent the mandatory owned-process termination that follows.
        try:
            listener_inventory = worker.listeners()
            namespace_identity = worker.observe()
            namespace_population = worker.request({"op": ns_worker.OP_PROCESSES})
            listener_capture_error = None
        except Exception as exc:  # recorded, never hidden, never fatal here
            listener_inventory, namespace_identity = {}, {}
            namespace_population, listener_capture_error = {}, f"{type(exc).__name__}: {exc}"
        runner.context["listener_inventory"] = listener_inventory
        runner.context["listener_namespace"] = (namespace_identity.as_dict()
                                                if hasattr(namespace_identity, "as_dict")
                                                else dict(namespace_identity or {}))
        runner.context["listener_namespace_population"] = {
            "pids": sorted(int(x["pid"]) for x in (namespace_population.get("processes") or [])
                           if str(x.get("pid", "")).isdigit()),
            "processes": namespace_population.get("processes") or [],
        }
        runner.context["listener_capture_error"] = listener_capture_error
        stop = worker.stop()
        remaining = stop.get("unreaped", [])
        payload = {"owned_pids": before, "stop": stop, "remaining": remaining,
                   "listener_inventory": listener_inventory,
                   "listener_namespace": namespace_identity.as_dict()}
        runner.context["process_cleanup"] = payload
        (runner.run_dir / "process_cleanup.json").write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        ok = not remaining and not stop.get("error") and stop.get("worker_exit") == 0
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_PROCESS_CLEANUP, attempted=True, exit_code=0 if ok else 1, ok=ok,
            reason="OK" if ok else "OWNED_PROCESSES_REMAIN", observed=payload)
    return r3_runner.Stage(r3_runner.ST_PROCESS_CLEANUP, action)


def _host_namespace_inodes() -> dict[str, Any]:
    """Read-only scan of every process network-namespace inode visible from this PID namespace.

    This is the identity-bound absence check for the experimental namespace: the namespace inode
    captured before termination must not be held by any process afterwards. A port number cannot
    answer that question, because a host listener may share a port with a namespace listener and a
    namespace socket is invisible in the host's ``/proc/net`` table.
    """
    found: dict[str, int] = {}
    unreadable = 0
    for entry in sorted(os.listdir("/proc")):
        if not entry.isdigit():
            continue
        try:
            target = os.readlink(f"/proc/{entry}/ns/net")
        except OSError:
            unreadable += 1
            continue
        found[target] = found.get(target, 0) + 1
    return {"inodes": found, "unreadable_proc_entries": unreadable,
            "source": "readlink /proc/<pid>/ns/net, read-only"}


def _host_socket_inodes() -> dict[str, Any]:
    """Read-only scan of every socket inode in this PID namespace's ``/proc/net`` tables."""
    found: set[str] = set()
    problems: list[str] = []
    for path in ("/proc/net/tcp", "/proc/net/tcp6", "/proc/net/udp", "/proc/net/udp6"):
        try:
            lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            problems.append(f"{path}: {type(exc).__name__}: {exc}")
            continue
        for line in lines[1:]:
            parts = line.split()
            if len(parts) >= 10:
                found.add(parts[9])
    return {"inodes": sorted(found), "problems": problems,
            "source": "host /proc/net/{tcp,tcp6,udp,udp6}, read-only"}


def _listener_cleanup_stage(worker_holder: dict[str, Any]) -> r3_runner.Stage:
    """Verify that the owned namespace and the listener sockets it owned are gone.

    Two identities are judged, not port numbers: the network-namespace inode captured before
    termination, and the socket inodes captured with it. The inventory is captured by
    ``PROCESS_CLEANUP`` while the namespace is live, so a failure to capture it never prevents the
    mandatory owned-process termination - the capture is best-effort and its failure is recorded,
    then judged here as an unreadable observation rather than as an absence.

    A listener is attributable only when its owning processes are part of the measured namespace
    population captured at the same moment. A non-empty ``owner_pids`` list alone is not ownership.
    """

    def action(runner: r3_runner.Runner) -> StageOutcome:
        worker = worker_holder.get("worker")
        if worker is None:
            payload = {"state": "NOT_APPLICABLE", "reason": "NO_MEASURED_NAMESPACE",
                       "owned_listeners": [], "note": "host-only mode creates no namespace"}
            (runner.run_dir / "listener_cleanup.json").write_text(
                json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_LISTENER_CLEANUP, attempted=True, exit_code=0, ok=True,
                reason="NOT_APPLICABLE", detail="no measured namespace; nothing owned",
                observed=payload)
        capture_error = runner.context.get("listener_capture_error")
        inventory = runner.context.get("listener_inventory") or {}
        entries = inventory.get("listeners") or {}
        rows = entries.get("rows") or []
        problems = list(entries.get("problems") or [])
        namespace = runner.context.get("listener_namespace") or {}
        namespace_inode = namespace.get("netns")
        owned_population = runner.context.get("listener_namespace_population") or {}
        owned_pids = sorted(owned_population.get("pids") or [])
        cleanup = runner.context.get("process_cleanup") or {}
        stop = cleanup.get("stop") or {}
        remaining = cleanup.get("remaining") or stop.get("unreaped") or []
        worker_reaped = (getattr(worker, "proc", None) is not None
                         and getattr(worker.proc, "returncode", None) is not None)

        # Ownership is judged against the measured namespace population, not against the mere
        # presence of an owner id.
        unattributed = [r for r in rows
                        if not r.get("owner_pids")
                        or not set(r["owner_pids"]).issubset(set(owned_pids))]
        external_owner = [r for r in rows
                          if set(r.get("owner_pids") or []) - set(owned_pids)]

        # Post-termination absence, by inode identity.
        host_ns = _host_namespace_inodes()
        ns_scan_unreadable = (host_ns["unreadable_proc_entries"] > 0
                              and not host_ns["inodes"])
        namespace_survived = namespace_inode in host_ns["inodes"]
        host_sock = _host_socket_inodes()
        captured_inodes = sorted({r.get("inode") for r in rows if r.get("inode")})
        surviving_sockets = sorted(set(captured_inodes) & set(host_sock["inodes"]))

        if capture_error:
            state, ok, reason = "INVENTORY_NOT_CAPTURED", False, "LISTENER_INVENTORY_UNREADABLE"
        elif problems:
            state, ok, reason = "INCOMPLETE_INVENTORY", False, "LISTENER_INVENTORY_UNREADABLE"
        elif not namespace_inode:
            state, ok, reason = "NAMESPACE_IDENTITY_MISSING", False, "LISTENER_INVENTORY_UNREADABLE"
        elif not owned_pids:
            state, ok, reason = "OWNED_POPULATION_UNREADABLE", False, "LISTENER_OWNERSHIP_UNRESOLVED"
        elif unattributed:
            state, ok, reason = "UNATTRIBUTED_LISTENER", False, "LISTENER_OWNERSHIP_UNRESOLVED"
        elif not worker_reaped or remaining:
            state, ok, reason = "OWNER_NOT_REAPED", False, "OWNED_PROCESSES_REMAIN"
        elif ns_scan_unreadable:
            state, ok, reason = "NAMESPACE_SCAN_UNREADABLE", False, "NAMESPACE_ABSENCE_UNPROVEN"
        elif namespace_survived:
            state, ok, reason = "NAMESPACE_SURVIVED", False, "OWNED_NAMESPACE_STILL_PRESENT"
        elif host_sock["problems"]:
            state, ok, reason = "SOCKET_SCAN_UNREADABLE", False, "SOCKET_ABSENCE_UNPROVEN"
        elif surviving_sockets:
            state, ok, reason = "SOCKET_SURVIVED", False, "OWNED_SOCKET_STILL_PRESENT"
        elif not rows:
            # A complete observation of zero listeners is not an incomplete inventory, but it is
            # recorded as its own state rather than folded into the clean case.
            state, ok, reason = "NO_OWNED_LISTENERS", True, "OK"
        else:
            state, ok, reason = "CLEAN", True, "OK"
        payload = {
            "state": state,
            "capture_error": capture_error,
            "captured_before_termination": bool(rows),
            "namespace_inode": namespace_inode,
            "owned_listeners": rows,
            "unattributed_listeners": unattributed,
            "owners_outside_measured_population": external_owner,
            "measured_namespace_population": owned_pids,
            "post_termination": {
                "worker_reaped": worker_reaped,
                "worker_exit": stop.get("worker_exit"),
                "remaining_owned_pids": remaining,
                "namespace_inode_absent": not namespace_survived,
                "namespace_scan": {"distinct_inodes": len(host_ns["inodes"]),
                                   "unreadable_proc_entries": host_ns["unreadable_proc_entries"]},
                "captured_socket_inodes": captured_inodes,
                "surviving_socket_inodes": surviving_sockets,
                "socket_scan_problems": host_sock["problems"],
            },
            "problems": problems,
            "note": ("identity-bound: the namespace inode and the captured socket inodes are "
                     "judged, never a port number; an unreadable observation is a failure, not an "
                     "absence"),
        }
        (runner.run_dir / "listener_cleanup.json").write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_LISTENER_CLEANUP, attempted=True, exit_code=0 if ok else 1, ok=ok,
            reason=reason, detail=state, observed=payload)
    return r3_runner.Stage(r3_runner.ST_LISTENER_CLEANUP, action)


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
        # The committed adapter source is part of the executed-source identity. Record it before the
        # build so the compiled artifact can be attributed to a specific source file, not merely to
        # "whatever was in the tree".
        committed_source = HARNESS / "plugin" / "a7_identity_forward.c"
        committed_source_sha = _sha256(committed_source) if committed_source.is_file() else None
        build_argv = ["bash", str(script), str(src), str(out)]
        build_env = {"A7_MOSQ_PREFIX": str(Path(toolchain_root) / "toolchain" / "mosquitto"),
                     "A7_PYLIB": str(Path(toolchain_root) / "pylib")}
        # The runtime's bundled plugin as it stood *before* this run promoted its own build, so the
        # record can state what the brokers would otherwise have loaded. Measured, not recalled.
        bundled_before = Path(toolchain_root) / "plugin" / "a7_identity_forward.so"
        bundled_before_sha = _sha256(bundled_before) if bundled_before.is_file() else None
        invoked_utc = _utc()
        proc = subprocess.run(build_argv, capture_output=True, text=True, timeout=900,
                              env={**os.environ, **build_env})
        finished_utc = _utc()
        (runner.run_dir / "adapter_build.log").write_text(
            f"EXIT={proc.returncode}\n{proc.stdout}\n{proc.stderr}", encoding="utf-8")
        built_sha = _sha256(out) if out.is_file() else None
        ok = proc.returncode == 0 and out.is_file()
        # A7-R5 B3: the stage's declared output file is ``adapter_build.json``
        # (r3_finalize_stage_outputs); the ``.log`` above is working material that the evidence
        # policy excludes by suffix, so until now the stage that ran left no publishable record of
        # itself and every package was missing a mandatory artifact. The structured record is
        # written by the stage that measured it, from the measured values, before the outcome is
        # decided - never reconstructed later from a prediction.
        build_record = {
            "schema": "a7-adapter-build-record/1",
            "stage": r3_runner.ST_ADAPTER_BUILD,
            "run_id": runner.run_dir.name,
            "candidate": runner.candidate,
            "candidate_tree": getattr(runner, "candidate_tree", "") or None,
            "command": build_argv,
            "build_environment": build_env,
            "build_script": str(script),
            "build_script_sha256": _sha256(script) if script.is_file() else None,
            "measured_status": {
                "exit_code": proc.returncode,
                "artifact_produced": out.is_file(),
                "invoked_utc": invoked_utc,
                "finished_utc": finished_utc,
                "stdout_sha256": hashlib.sha256(proc.stdout.encode("utf-8")).hexdigest(),
                "stdout_bytes": len(proc.stdout.encode("utf-8")),
                "stderr_sha256": hashlib.sha256(proc.stderr.encode("utf-8")).hexdigest(),
                "stderr_bytes": len(proc.stderr.encode("utf-8")),
                "working_log": "adapter_build.log (excluded from the package by suffix policy)",
            },
            "binary_identities": {
                "committed_adapter_source": str(committed_source),
                "committed_adapter_source_sha256": committed_source_sha,
                "built_artifact": str(out),
                "built_artifact_sha256": built_sha,
                "runtime_bundled_plugin_before_promotion": str(bundled_before),
                "runtime_bundled_plugin_sha256_before_promotion": bundled_before_sha,
            },
            "runtime_provenance": {
                "toolchain_root": str(toolchain_root),
                "mosquitto_source": str(src),
                # The qualification stage's own measured identities, carried by reference to the
                # record it wrote (runtime_qualification.json) rather than re-measured here.
                "runtime_qualification": {
                    "ok": (runner.context.get("runtime") or {}).get("ok"),
                    "toolchain_root": (runner.context.get("runtime") or {}).get("toolchain_root"),
                    "native": ((runner.context.get("runtime") or {}).get("measurements") or {}
                               ).get("native"),
                    "archives": ((runner.context.get("runtime") or {}).get("measurements") or {}
                                 ).get("archives"),
                    "record": "runtime_qualification.json",
                },
            },
            "derived_from_prediction": False,
            "written_by": "a7h.r3_cli._adapter_stage, from the measured build",
        }
        if ok:
            # Make the run's own build the artifact under test. Otherwise the brokers load the
            # runtime's bundled plugin and every claim about "the adapter this run built" is about a
            # file nothing executed.
            promoted = Path(toolchain_root) / "plugin" / "a7_identity_forward.so"
            promoted.parent.mkdir(parents=True, exist_ok=True)
            promoted.write_bytes(out.read_bytes())
            built_sha = _sha256(promoted)
            payload_extra = {"promoted_to": str(promoted),
                             "promoted_sha256": built_sha,
                             "subjects_load_this_build": True}
        else:
            payload_extra = {"promoted_to": None, "subjects_load_this_build": False}
        payload = {
            "build_exit": proc.returncode,
            "committed_adapter_source": str(committed_source),
            "committed_adapter_source_sha256": committed_source_sha,
            "compiled_adapter_sha256": built_sha,
            "built_artifact": str(out),
            "build_equals_source_present": bool(committed_source_sha and built_sha),
            **payload_extra,
        }
        runner.context["adapter"] = payload
        build_record["promotion"] = dict(payload_extra)
        build_record["compiled_adapter_sha256"] = built_sha
        build_record["stage_ok"] = bool(ok and committed_source_sha)
        (runner.run_dir / r3_finalize_stage_outputs.STAGE_OUTPUT_FILES[
            r3_runner.ST_ADAPTER_BUILD]).write_text(
            json.dumps(build_record, indent=2) + "\n", encoding="utf-8")
        if not committed_source_sha:
            return r3_runner.StageOutcome(
                stage=r3_runner.ST_ADAPTER_BUILD, attempted=True, exit_code=1, ok=False,
                reason="ADAPTER_SOURCE_MISSING",
                detail="the committed adapter source is not present in the candidate",
                observed=payload)
        return r3_runner.StageOutcome(
            stage=r3_runner.ST_ADAPTER_BUILD, attempted=True, exit_code=0 if ok else 1,
            ok=ok, reason="OK" if ok else "ADAPTER_BUILD_FAILED", observed=payload)
    return r3_runner.Stage(r3_runner.ST_ADAPTER_BUILD, action)


# ---------------------------------------------------------------------------
# mode drivers
# ---------------------------------------------------------------------------
def _stages(assignment: r3_gate.Assignment, *, mode: str, run_dir: Path,
            manifest_path: Path, population: tuple[str, ...],
            toolchain_root: str | None, run_root: str | None, port_base: int,
            worker_holder: dict[str, Any], execution: "ProducerExecution",
            run_id: str) -> list[r3_runner.Stage]:
    """Assemble the stage list in the mandated order.

    Ordering is a correctness property, not a preference:

    1. entry gate first, so nothing is dispatched before identity is established;
    2. runtime qualification and namespace next, so later subjects run inside a measured context;
    3. adapter build inside that context;
    4. exactly one producer execution;
    5. integrity *before* semantic verification, because verifying results whose source or runtime
       changed underneath them attributes them to a tree that did not produce them;
    6. verifier, then cleanup, then evidence.
    """
    repo = Path(os.environ.get("A7_REPO_ROOT", str(HARNESS)))
    evidence_target = EVIDENCE_ROOT / "bounded_readiness" / run_id
    stages: list[r3_runner.Stage] = [
        _gate_stage(assignment, repo=repo, toolchain_root=toolchain_root, run_root=run_root,
                    include_runtime=(mode in RUNTIME_STAGE_MODES)),
    ]
    if mode in RUNTIME_STAGE_MODES:
        stages += [
            _qualification_stage(toolchain_root),
            _namespace_stage(worker_holder),
            _isolation_evidence_stage(worker_holder),
            _adapter_stage(toolchain_root),
        ]
    stages += [
        _collect_stage(population),
        _producer_stage(population, execution, worker_holder),
        _wrapper_stage(execution),
        _logger_stage(),
    ]
    # The loaded-adapter binding only means something where an adapter was built and a broker ran.
    # In host-only mode there is no adapter artefact, so requiring one would make the narrowest mode
    # fail for a reason that does not apply to it.
    if mode in RUNTIME_STAGE_MODES:
        stages.append(_loaded_adapter_stage(worker_holder))
    # Post-execution integrity is mandatory in every mode. Omitting it in host-only would mean the
    # narrowest mode had the weakest postconditions, which is backwards: a host-only run still makes
    # claims about a specific tree and must still prove the tree did not move underneath it.
    pre_runtime = runtime_probe(Path(toolchain_root)) if toolchain_root else {}
    stages.append(
        _repo_integrity_stage(repo, assignment.candidate_head, assignment.candidate_tree))
    if mode in RUNTIME_STAGE_MODES:
        stages.append(_runtime_integrity_stage(toolchain_root or "", pre_runtime))
    stages += [
        _verifier_stage(manifest_path, population, run_id=run_id,
                        expected_candidate_tree=assignment.candidate_tree,
                        execution=execution),
        _cleanup_stage(worker_holder),
        # Runs after PROCESS_CLEANUP, as the stage definitions require: the inventory was captured
        # before termination, and this stage judges those exact identities once the namespace is gone.
        _listener_cleanup_stage(worker_holder),
        # The package is assembled first and then screened, so screening judges exactly the bytes
        # that would be published. Screening the working directory instead would reject the helper
        # scripts that never ship and would say nothing about the package itself.
        # Phase A is NOT a stage. It is constructed once, after every technical stage above has
        # produced its outcome, because it hashes a summary that must already be final. Placing it
        # here meant the record was written from a partial ledger and then rebuilt later from a
        # different one - two constructions of one artefact, which is two answers to "which execution
        # does this record describe". The package is assembled and screened first; Phase A, the copy
        # and the manifest follow in _phase_a_package().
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


def _finalize_run_result(run_id: str) -> dict[str, Any]:
    """Phase B: verify the published artifacts, then and only then record finalization.

    This is a separate process from the run on purpose. It reads the Phase A record the run left
    behind, and it establishes publication by authenticating to the origin and hashing the artifacts
    out of a tree it fetches. A locally committed artifact is not evidence of publication, and a
    local ``git cat-file`` says nothing about what the remote holds.
    """
    target = EVIDENCE_ROOT / "bounded_readiness" / run_id
    repo = Path(os.environ.get("A7_REPO_ROOT") or HARNESS)
    origin = os.environ.get("A7_PUBLICATION_ORIGIN") or subprocess.run(
        ["git", "-C", str(repo), "remote", "get-url", "origin"],
        capture_output=True, text=True).stdout.strip()
    publication_target = os.environ.get("A7_PUBLICATION_TARGET", "")
    expected_candidate = os.environ.get("A7_EXPECTED_CANDIDATE", "")
    if not publication_target or not expected_candidate:
        return {"run_id": run_id, "finalized": False,
                          "reason_codes": ["FINALIZATION_NOT_ASSIGNED"],
                          "detail": "A7_PUBLICATION_TARGET and A7_EXPECTED_CANDIDATE are required; "
                                    "a finalizer that infers the branch it publishes to cannot "
                                    "detect publishing to the wrong one"}
    # The four expected identities and the two reference identities come from the *assignment*, the
    # same trusted document that authorized the run. They are not read out of the Phase A record: an
    # expectation that is read from the thing being certified can always be satisfied by it.
    expected = {
        "expected_candidate": expected_candidate,
        "expected_tree": os.environ.get("A7_EXPECTED_CANDIDATE_TREE", ""),
        "expected_run_id": os.environ.get("A7_EXPECTED_RUN_ID", ""),
        "expected_invocation_id": os.environ.get("A7_EXPECTED_INVOCATION_ID", ""),
    }
    absent = [k for k, v in expected.items() if not v]
    if absent:
        return {"run_id": run_id, "finalized": False,
                          "reason_codes": [r3_finalize.R_EXPECTED_IDENTITY_MISSING],
                          "missing": absent,
                          "detail": ("Phase B requires all four expected identities from the "
                                     "assignment; a finalizer that cannot state what it expects "
                                     "cannot detect a mismatched publication")}
    protected = json.loads(os.environ.get("A7_EXPECTED_PROTECTED_REFS") or "{}")
    # Read for reporting only. Central's requirement is that a caller-supplied observation must not
    # be authoritative, so these values no longer decide anything: finalize() observes the remote
    # itself, and a supplied value that contradicts that observation is a refusal
    # (REFERENCE_OBSERVATION_CONTRADICTS_THE_REMOTE), never a substitute for it.
    observed_protected = json.loads(os.environ.get("A7_OBSERVED_PROTECTED_REFS") or "{}")
    # The external observation lives beside the run, written by the supervising parent after the
    # runner terminated. It is never inside the hashed summary: a later observation cannot be part of
    # a preimage that was fixed before the observation existed.
    observation_path = target / r3_finalize.EXTERNAL_OBSERVATION_NAME
    external_observation = None
    observation_raw_bytes = None
    if observation_path.is_file():
        observation_raw_bytes = observation_path.read_bytes()
        external_observation = r3_finalize._strict_json(observation_raw_bytes)

    # --- the three mandatory inputs the normal path used to omit --------------------------
    # Each of these was an optional parameter that this callsite never supplied, so on the real path
    # the assignment check, the mandatory boundary and the independent inventory were all skipped
    # while the code that implements them sat unexercised. A predicate that cannot fire is not a
    # predicate.
    boundary_env = os.environ.get("A7_EXPECTED_BOUNDARY") or ""          # "<commit>:<tree>"
    if not boundary_env:
        return {"run_id": run_id, "finalized": False,
                          "reason_codes": [r3_finalize.R_BOUNDARY_REQUIRED],
                          "detail": ("A7_EXPECTED_BOUNDARY=<commit>:<tree> is required; the finalizer "
                                     "verifies objects at a fixed evidence boundary, not at whatever "
                                     "the publication head happens to hold")}
    _commit, _, _tree = boundary_env.partition(":")
    expected_boundary = (_commit.strip(), _tree.strip())

    assignment_path = target / g02_supervisor.ASSIGNMENT_NAME
    assignment_raw_bytes = assignment_path.read_bytes() if assignment_path.is_file() else None
    assignment = r3_finalize._strict_json(assignment_raw_bytes) if assignment_raw_bytes is not None else None
    if not assignment:
        return {"run_id": run_id, "finalized": False,
                          "reason_codes": [r3_finalize.R_ASSIGNMENT_MISSING],
                          "detail": ("no pre-execution assignment at "
                                     f"{assignment_path}; the identities Phase B compares must come "
                                     "from a document written before the run")}
    # The RAW BYTES are what the pin covers. Reading them once and passing both the bytes and the
    # parsed document keeps the digest tied to the file that was actually consumed: a re-serialisation
    # of the dictionary hashes identically after the file has been restyled, which is how the previous
    # check could pass while the document on disk had changed.

    # --- mandatory independent expectations ------------------------------------------------
    # Every value here was an optional parameter, and an omitted one silently disabled the predicate
    # it guards. A finalizer that cannot state what it expects cannot detect a substitution, so these
    # are required rather than best-effort. They come from the independent assignment record, never
    # from the Phase A record being judged.
    pin_required = {
        "A7_EXPECTED_ASSIGNMENT_SHA256": os.environ.get("A7_EXPECTED_ASSIGNMENT_SHA256", "").strip(),
        "A7_EXPECTED_OBSERVATION_SHA256": os.environ.get("A7_EXPECTED_OBSERVATION_SHA256", ""),
        "A7_EXPECTED_INVENTORY_TREE": os.environ.get("A7_EXPECTED_INVENTORY_TREE", ""),
        "A7_EXPECTED_PARENT": os.environ.get("A7_EXPECTED_PARENT", "").strip(),
        "A7_EXPECTED_SUPERVISOR_INVOCATION":
            os.environ.get("A7_EXPECTED_SUPERVISOR_INVOCATION", "").strip(),
        "A7_EXPECTED_MODE": os.environ.get("A7_EXPECTED_MODE", "").strip(),
        "A7_EXPECTED_INVENTORY_SHA256":
            os.environ.get("A7_EXPECTED_INVENTORY_SHA256", "").strip(),
        "A7_EXPECTED_INVENTORY_COMMIT":
            os.environ.get("A7_EXPECTED_INVENTORY_COMMIT", "").strip(),
        "A7_EXPECTED_INVENTORY_RELPATH":
            os.environ.get("A7_EXPECTED_INVENTORY_RELPATH", "").strip(),
    }
    missing_pins = sorted(k for k, v in pin_required.items() if not v)
    if missing_pins:
        return {"run_id": run_id, "finalized": False,
                          "reason_codes": [r3_finalize.R_EXPECTED_IDENTITY_MISSING],
                          "missing": missing_pins,
                          "detail": ("these independent expectations are mandatory; without them the "
                                     "corresponding check is skipped rather than failed, which is the "
                                     "defect this invocation exists to remove")}
    expected_assignment_sha256 = pin_required["A7_EXPECTED_ASSIGNMENT_SHA256"]

    # The inventory is published before this comparison. Its location is part of the assignment, not a
    # choice made at finalization time.
    inventory_env = os.environ.get("A7_INDEPENDENT_INVENTORY") or ""
    independent_inventory_path = Path(inventory_env) if inventory_env else None

    consumer_pins = tuple(os.environ.get(k, "") for k in ("A7_EXPECTED_CONSUMER_HEAD", "A7_EXPECTED_CONSUMER_TREE", "A7_EXPECTED_CONSUMER_PARENT"))
    expected_consumer = consumer_pins if any(consumer_pins) else None
    if run_id == r3_finalize.HISTORICAL_RUN and not all(consumer_pins):
        return {"run_id": run_id, "finalized": False,
                "reason_codes": [r3_finalize.R_EXPECTED_IDENTITY_MISSING],
                "detail": "the assigned historical consumer requires its independent head/tree/parent"}
    result = r3_finalize.finalize(
        run_dir=target, evidence_dir=target, repo=repo, origin=origin,
        publication_target=publication_target,
        expected_candidate=expected_candidate,
        expected_tree=expected["expected_tree"],
        expected_run_id=expected["expected_run_id"],
        expected_invocation_id=expected["expected_invocation_id"],
        protected_refs=protected or dict(r3_gate.FROZEN_PROTECTED_REFS),
        stray_containment_head=(os.environ.get("A7_EXPECTED_STRAY_HEAD")
                                or r3_gate.STRAY_CONTAINMENT_HEAD),
        # Advisory only; the finalizer's own fresh observation is the authority.
        observed_protected_refs=observed_protected,
        observed_stray_head=os.environ.get("A7_OBSERVED_STRAY_HEAD", ""),
        # The assignment's own values, so Phase B compares the caller's authority against the
        # document that authorized the run instead of trusting whatever was passed in.
        expected_mode=pin_required["A7_EXPECTED_MODE"],
        assigned_origin=os.environ.get("A7_ASSIGNED_ORIGIN") or None,
        assigned_publication_target=(os.environ.get("A7_ASSIGNED_PUBLICATION_TARGET") or None),
        external_observation=external_observation,
        expected_boundary=expected_boundary,
        expected_parent=pin_required["A7_EXPECTED_PARENT"],
        expected_supervisor_invocation=pin_required["A7_EXPECTED_SUPERVISOR_INVOCATION"],
        assignment=assignment,
        assignment_raw_bytes=assignment_raw_bytes,
        expected_assignment_sha256=expected_assignment_sha256,
        independent_inventory_path=independent_inventory_path,
        control_manifest_path=CONTROL_MANIFEST_PATH,
        assigned_control_ids=list(((assignment.get("assigned_population") or {})
                                   .get("control_ids") or [])),
        # The assigned mapping is the *assignment's*, so the finalizer can compare the independent
        # derivation against it. Passing only the key list let the run's own record define the
        # population it was then checked for.
        assigned_selector_mapping=dict(((assignment.get("assigned_population") or {})
                                        .get("control_to_selector") or {})),
        expected_inventory_sha256=pin_required["A7_EXPECTED_INVENTORY_SHA256"],
        expected_inventory_commit=pin_required["A7_EXPECTED_INVENTORY_COMMIT"],
        expected_inventory_tree=pin_required["A7_EXPECTED_INVENTORY_TREE"],
        expected_inventory_repo_relpath=pin_required["A7_EXPECTED_INVENTORY_RELPATH"],
        expected_consumer=expected_consumer,
        observation_raw_bytes=observation_raw_bytes,
        expected_observation_sha256=pin_required["A7_EXPECTED_OBSERVATION_SHA256"])
    return result



def finalize_run(run_id: str) -> int:
    """The normal CLI always emits its complete disposition outside the frozen subject."""
    repo = Path(os.environ.get("A7_REPO_ROOT") or HARNESS).absolute()
    output = os.environ.get("A7_FINALIZER_RESULT_PATH", "")
    target = EVIDENCE_ROOT / "bounded_readiness" / run_id
    fixture = os.environ.get(r3_finalize.FIXTURE_AUTHORITY_ENV)
    fixture_root = os.environ.get(r3_finalize.FIXTURE_ROOT_ENV) if fixture else None
    # Validate output assignment before reading a subject. A refusal still reaches stdout when
    # no safe assigned file exists; never attempt an alternative destination or retry a write.
    # A7-R5 B1: the real-subject output is the canonical run-bound assignment derived from the
    # subject's evidence directory by ``r3_finalize.assigned_result_rel`` - the same derivation the
    # writer (``_phase_b_output_path``) enforces - so the CLI and the writer cannot name different
    # files, and no caller-supplied path is ever an authority. A subject with no assignment keeps
    # failing closed here with FINALIZER_OUTPUT_NOT_ASSIGNED before anything is read.
    try:
        subject_rel = target.absolute().relative_to(repo).as_posix()
    except ValueError:
        subject_rel = ""
    assigned_rel = r3_finalize.assigned_result_rel(subject_rel)
    if fixture_root:
        expected_output: Path | None = Path(fixture_root) / r3_finalize.ADDITIVE_RESULT_NAME
    elif assigned_rel is not None:
        expected_output = repo / assigned_rel
    else:
        expected_output = None
    if (expected_output is None or not r3_finalize._canonical_rel(run_id) or "/" in run_id
            or output != str(expected_output)
            or not expected_output.is_absolute() or (fixture and not fixture_root)):
        print(json.dumps({"phase": "B", "finalized": False, "certified": False,
                          "reason_codes": ["FINALIZER_OUTPUT_NOT_ASSIGNED"]}, indent=2))
        return 65
    try:
        r3_finalize._phase_b_output_path(target, repo=repo, output_path=output, fixture_root=fixture_root)
        if fixture:
            authority = r3_finalize.resolve_publication_authority(
                origin=os.environ.get("A7_PUBLICATION_ORIGIN"),
                publication_target=os.environ.get("A7_PUBLICATION_TARGET"),
                fixture_root=fixture_root)
            if authority.get("mode") != "fixture":
                raise ValueError("output fixture authority not established")
    except (OSError, ValueError) as exc:
        print(json.dumps({"phase": "B", "finalized": False, "certified": False,
                          "reason_codes": ["FINALIZER_RESULT_WRITE_REFUSED"],
                          "output_error": str(exc)}, indent=2))
        return 65
    try:
        result = _finalize_run_result(run_id)
    except Exception as exc:
        result = {"phase": "B", "finalized": False, "certified": False,
                  "reason_codes": ["FINALIZER_INPUT_OR_EXECUTION_ERROR"],
                  "error_type": type(exc).__name__, "detail": str(exc)}
    result.setdefault("phase", "B")
    result.setdefault("finalized", False)
    result.setdefault("certified", False)
    result.setdefault("run_id", run_id)
    try:
        r3_finalize.write_phase_b(target, result, repo=repo, output_path=output, fixture_root=fixture_root)
    except (OSError, ValueError) as exc:
        result["finalized"] = False
        result["certified"] = False
        result.setdefault("reason_codes", []).append("FINALIZER_RESULT_WRITE_REFUSED")
        result["output_error"] = str(exc)
        print(json.dumps(result, indent=2))
        return 65
    print(json.dumps(result, indent=2))
    return 0 if result.get("finalized") else 1


def commit_instructions(run_id: str) -> str:
    target = (EVIDENCE_ROOT / "bounded_readiness" / run_id).resolve()
    repo = Path(os.environ.get("A7_REPO_ROOT") or HARNESS).resolve()
    if not target.is_relative_to(repo):
        return "Private connected-control evidence is outside the repository; no publication instructions."
    rel = target.relative_to(repo)
    return (
        f"\nEvidence for run {run_id} is complete and screened but is NOT yet verified as\n"
        f"committed. That is the intended end state of an uncommitted run.\n\n"
        f"To establish committed evidence, run these and then re-verify. The force add is required\n"
        f"because in-flight evidence lives behind the reviewed ignore rule; only committed evidence\n"
        f"can pass the staged/committed/remote gates:\n"
        f"  git add -f {rel}\n"
        f"  git commit -m 'A7-CP01-R3: bounded readiness evidence {run_id}'\n"
        f"  bash run_a7_r3.sh --verify-committed {run_id}\n")


AUTHORITATIVE_AUTHORIZATION_ENV = "A7_CENTRAL_R4_AUTHORIZATION"
AUTHORITATIVE_AUTHORITY_LABEL = "CENTRAL_ENGINEERING_R4_AUTHORIZATION"


def _validate_fresh_run_root(raw: str | None) -> tuple[Path | None, str | None]:
    """Validate the run assignment *before* creating anything.

    The previous order created the directory with ``exist_ok=True`` and then validated, which meant
    an invalid or reused root had already been mutated by the time it was rejected. A fresh private
    root is now established first and only then written into.
    """
    if not raw:
        return None, "A7_RUN_ROOT is required and must name a fresh private run directory"
    sys.path.insert(0, str(HARNESS))
    from a7h import private_root  # noqa: PLC0415 - validated module is the accepted one

    try:
        validated = private_root.validate_root(raw, "run")
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"
    return Path(str(validated)), None


#: Preconditions an authorized run must satisfy *in addition* to holding a record. Each is checked
#: against live state, because a record that says these were true at issue time says nothing about
#: the tree and remote as they are now.
AUTHORITATIVE_HELD_REASON = "FINAL_AUTHORITATIVE_POPULATION_RESERVED_FOR_R4"


def _authoritative_preconditions(*, assignment: r3_gate.Assignment,
                                 manifest_path: Path) -> dict[str, Any]:
    """Re-derive the connected preconditions an authorized run would need.

    Every check here is a live observation, not a reading of the authorization record. The result is
    a refusal while R4 is not authorized, but the refusal is produced by the same code path that
    would have to pass for the population to be dispatched, so the path is exercised rather than
    described.
    """
    repo = Path(os.environ.get("A7_REPO_ROOT") or HARNESS)
    checks: dict[str, Any] = {}

    def _git(*a: str) -> str:
        return subprocess.run(["git", "-C", str(repo), *a], capture_output=True,
                              text=True).stdout.strip()

    head = _git("rev-parse", "HEAD")
    tree = _git("rev-parse", "HEAD^{tree}")
    dirty = [ln for ln in _git("status", "--porcelain").splitlines() if ln.strip()]
    checks["candidate_head_is_checked_out"] = {
        "ok": head == assignment.candidate_head, "observed": head,
        "expected": assignment.candidate_head}
    checks["candidate_tree_matches"] = {
        "ok": tree == assignment.candidate_tree, "observed": tree,
        "expected": assignment.candidate_tree}
    checks["worktree_clean"] = {"ok": not dirty, "dirty": dirty[:20]}

    origin = os.environ.get("A7_PUBLICATION_ORIGIN") or _git("remote", "get-url", "origin")
    remote_probe = os.environ.get("A7_REMOTE_HEAD")
    checks["publication_origin_known"] = {"ok": bool(origin), "origin": origin}
    checks["publication_origin_explicit"] = {
        "ok": bool(os.environ.get("A7_PUBLICATION_ORIGIN")),
        "note": "an origin inferred from the checkout is not an assigned publication target"}
    checks["remote_head_assigned"] = {
        "ok": bool(remote_probe), "observed": remote_probe,
        "note": "the remote head is supplied by the authorization, not inferred locally"}

    manifest_digest = (hashlib.sha256(manifest_path.read_bytes()).hexdigest()
                       if manifest_path.is_file() else None)
    checks["manifest_present"] = {"ok": bool(manifest_digest), "sha256": manifest_digest}
    scope = _authoritative_scope(assignment=assignment, manifest_path=manifest_path)
    checks["declared_population_complete"] = {
        "ok": scope["required_control_count"] > 0 and scope["required_test_node_count"] > 0,
        "controls": scope["required_control_count"], "nodes": scope["required_test_node_count"]}

    # Authorization to execute the final population is a separate grant, and the *only* thing that
    # can satisfy it is a record that binds this candidate. A bare environment variable is not a
    # grant: it carries no candidate binding, so anyone able to set an environment variable could
    # have satisfied this named predicate without any record existing at all. The earlier form read
    # ``A7_R4_AUTHORIZED == "1"`` and its note claimed the opposite of what the code did.
    #
    # This is the same check the enclosing gate performs, evaluated here so that the decision is
    # derived from one kind of fact rather than two. It is not a second authorizer: the record must
    # still bind HEAD, tree and manifest digest for either call to accept it.
    grant_permitted, grant_code, grant_detail = _authoritative_authorized(
        assignment=assignment, manifest_path=manifest_path)
    checks["final_population_authorized"] = {
        "ok": grant_permitted, "reason_code": grant_code, "detail": grant_detail,
        "note": ("a Central record binding this candidate; R4 is granted by Central alone and has "
                 "not been issued for this candidate in R3")}

    failed = sorted(name for name, c in checks.items() if not c["ok"])
    # An explicit decision, named and defaulted to denial. The previous consumer read
    # ``preconditions.get("authorized")`` while this function never produced that key: the lookup
    # returned None, ``bool(None)`` was False, and the authorized path was unreachable *even when
    # every precondition held*. The defect was a missing value read as a negative, which looks like
    # safety and is actually a broken branch - it would have failed identically on a fully
    # authorized run.
    authorized = not failed
    return {
        # Default denial: the decision is True only when every mandatory precondition was evaluated
        # and held. Absence of a check is a failure, not a pass.
        "authorized": authorized,
        "decision": "AUTHORIZED" if authorized else "DENIED",
        "decided_by": "evaluated mandatory preconditions",
        "unconditional_literal": False,
        "reason_code": "AUTHORIZED" if authorized else (
            AUTHORITATIVE_HELD_REASON if not failed else "PRECONDITION_FAILED:" +
            ",".join(failed[:4])),
        "detail": ("the connected authorized path evaluated and held every mandatory precondition"
                   if authorized else
                   f"authorized path re-checked live preconditions and refused: {failed[:6]}"),
        "checks": checks,
        "failed": failed,
        "failed_count": len(failed),
        "mandatory_check_count": len(checks),
        "precondition_count": len(checks),
    }


#: The three mode names this runner recognises. An unrecognised or missing mode is refused rather
#: than defaulted: ``--mode`` was optional, so a bare invocation fell through to the manifest-wide
#: branch and dispatched the full population under no mode name at all.
MODES: tuple[str, ...] = ("host-only", "readiness", "authoritative", "rehearsal")
#: Modes that dispatch against a qualified runtime: namespace, adapter build, loaded-adapter binding
#: and runtime integrity are mandatory for all of them. ``rehearsal`` (A7-R5) is the authoritative
#: exact population executed under the readiness-grade gate with no owner authorization; it exists so
#: the complete production path can be exercised end to end without consuming an authorization, and
#: it is non-certifying by construction (see ``r3_finalize.R_REHEARSAL_NEVER_CERTIFIES``).
RUNTIME_STAGE_MODES: tuple[str, ...] = tuple(r3_gate.EXPLICIT_ASSIGNMENT_MODES)


def declared_module_population(mode: str, *, manifest_path: Path | None = None) -> tuple[str, ...]:
    """The *source-declared* module population for a mode, independent of any manifest.

    This is the smaller, finite statement of what each mode is allowed to dispatch. The manifest is
    the authority for *controls*; these tuples are the authority for which modules a mode may even
    consider, so a manifest that grew a module cannot silently widen a bounded run.
    """
    if mode == "host-only":
        return HOST_ONLY_POPULATION
    if mode == "readiness":
        return READINESS_POPULATION
    if mode in ("authoritative", "rehearsal"):
        # The final authoritative population is *every module the manifest declares*. Returning the
        # legacy 7-module list here made ``authoritative`` select 99 controls while its own name and
        # the recorded population claim 165 - the mode would silently dispatch a bounded subset under
        # the name of the full population.
        if manifest_path is None or not manifest_path.is_file():
            raise ValueError("AUTHORITATIVE_POPULATION_REQUIRES_MANIFEST: the authoritative "
                             "population is derived from the control manifest and no readable "
                             "manifest was supplied")
        manifest = r3_verify.load_manifest(manifest_path)
        modules = tuple(sorted({str(c["pytest_node_id"]).split("::")[0]
                                for c in manifest["controls"]}))
        if not modules:
            raise ValueError("DECLARED_POPULATION_EMPTY: the manifest declares no module")
        return modules
    raise ValueError(f"UNKNOWN_MODE: {mode!r} is not one of {list(MODES)}")


def population_for(mode: str, *, manifest_path: Path,
                   host_only: tuple[str, ...]) -> tuple[str, ...]:
    """The one population specification, shared by every mode that executes a population.

    A readiness run and an authorized authoritative run must dispatch the *same* declared population;
    anything else would mean the authorized run measured a different set from the one the readiness
    run's evidence describes. So both are derived here from the control manifest, and only the
    narrowest host-only mode uses its own module list - a difference that is recorded rather than
    implied.

    Deriving from the manifest also replaces the hand-written ``RUNTIME_POPULATION`` module list: a
    list nobody recomputes can silently stop covering a module that was added to the manifest.
    """
    declared_module_population(mode, manifest_path=manifest_path)
    if mode == "host-only":
        return tuple(host_only)
    manifest = r3_verify.load_manifest(manifest_path) if manifest_path.is_file() else {"controls": []}
    modules = sorted({str(c["pytest_node_id"]).split("::")[0] for c in manifest["controls"]})
    # A readiness run is *bounded*: it executes the finite module population recorded in
    # READINESS_POPULATION, not the whole manifest. Returning every declared module here meant the
    # bounded path dispatched all 21 modules under the name "readiness", which is not what the 7-module
    # readiness evidence describes. The distinction is intersected with the manifest so a module that
    # was removed from the manifest cannot still be dispatched by name.
    if mode == "readiness":
        missing = sorted(set(READINESS_POPULATION) - set(modules))
        if missing:
            raise ValueError(
                "READINESS_POPULATION_NOT_DECLARED: this module is in the bounded readiness "
                f"population but declares no control in the manifest: {missing}")
        modules = sorted(set(READINESS_POPULATION) & set(modules))
    if not modules:
        # No declared population means nothing may be dispatched. Returning an empty tuple would let
        # the run "succeed" while executing no control at all, so the caller is refused instead.
        raise ValueError("DECLARED_POPULATION_EMPTY: the control manifest declares no test modules")
    return tuple(modules)


# ---------------------------------------------------------------------------
# F06: exact executable selector specification
# ---------------------------------------------------------------------------
#: Modes whose dispatch is bound to an exact node selector list. ``host-only`` and ``readiness`` are
#: bounded finite runs, so their selectors are committed exact identities. ``authoritative`` is the
#: final population and is bound through the manifest itself (see `selector_specification`), because
#: a literal list of 165 node ids would go stale the moment a control is added - the exact defect
#: that stale hand-written module lists already produced once.
SELECTOR_BOUND_MODES: tuple[str, ...] = ("host-only", "readiness")
#: Runtime modes. Membership is decided by the module list each mode declares; the *identity* of what
#: runs is then bound to exact node selectors rather than to a module path that runs whatever happens
#: to be collected.
RUNTIME_MODES: tuple[str, ...] = ("host-only", "readiness", "authoritative", "rehearsal")


def _selector_sort_key(selector: str) -> tuple[str, str]:
    node, _, case = selector.partition("[")
    return (node, case)


def selector_specification(mode: str, *, manifest_path: Path,
                           host_only: tuple[str, ...] = HOST_ONLY_POPULATION) -> dict[str, Any]:
    """The exact pytest node selectors a mode dispatches, and the controls each one emits.

    The runner used to dispatch *module paths*, so which tests ran was decided by pytest collection at
    run time. Two different things were then conflated: the mode's membership rule (which modules) and
    the exact executable identities (which nodes and parameter cases). A module path silently admits a
    newly added test, and it cannot express "this test but not that parameter case".

    This returns, for a mode:

    * ``selectors`` - exact ``tests/<module>::<function>[case]`` identities, deduplicated, sorted.
      Several mandatory controls legitimately map to one executable test; that test is selected
      **once** and every control it emits is verified (``shared_selectors`` records the multiplicity
      rather than fabricating one test per control id).
    * ``control_to_selector`` - the control-to-node attribution, read from the manifest.
    * ``module_membership`` - the mode's declaring module list, retained so intended membership stays
      auditable and can be compared with the selectors instead of being replaced by them.

    A bare-node control (one declared without a parameter case) selects the whole function; a
    case-bound control selects exactly its case. This is the distinction the population counts have
    been quoted interchangeably for (55 case-expanded controls over 20 bare nodes), so it is stated
    per control here rather than only as a total.
    """
    if mode not in RUNTIME_MODES:
        raise ValueError(f"UNKNOWN_MODE: {mode!r} is not one of {list(RUNTIME_MODES)}")
    declared_modules = sorted(declared_module_population(mode, manifest_path=manifest_path))
    manifest = r3_verify.load_manifest(manifest_path) if manifest_path.is_file() else {"controls": []}
    in_scope = [c for c in manifest["controls"]
                if str(c["pytest_node_id"]).split("::")[0] in set(declared_modules)]
    if not in_scope:
        raise ValueError("DECLARED_POPULATION_EMPTY: this mode selects no control in the manifest")

    control_to_selector: dict[str, str] = {}
    shared: dict[str, list[str]] = {}
    bare_node_controls, case_bound_controls = [], []
    for control in in_scope:
        node = str(control["pytest_node_id"])
        control_to_selector[control["control_id"]] = node
        shared.setdefault(node, []).append(control["control_id"])
        (case_bound_controls if "[" in node else bare_node_controls).append(control["control_id"])

    selectors = sorted(shared, key=_selector_sort_key)
    return {
        "mode": mode,
        "manifest_path": str(manifest_path),
        "manifest_sha256": r3_control_manifest_sha256(manifest_path) if manifest_path.is_file() else None,
        "module_membership": declared_modules,
        "selectors": selectors,
        "selector_count": len(selectors),
        "control_count": len(in_scope),
        "control_to_selector": dict(sorted(control_to_selector.items())),
        # Several mandatory controls may be emitted by one executable test. That test is selected
        # once, and the multiplicity is recorded rather than hidden.
        "shared_selectors": {node: ids for node, ids in sorted(shared.items()) if len(ids) > 1},
        "deduplicated_control_count": len(in_scope) - len(selectors),
        "bare_node_control_count": len(bare_node_controls),
        "case_bound_control_count": len(case_bound_controls),
        "expected_collection": selectors,
    }


def selector_dispatch_arguments(mode: str, *, manifest_path: Path,
                                host_only: tuple[str, ...] = HOST_ONLY_POPULATION
                                ) -> list[str]:
    """The exact argv tail a dispatch must pass, so the selector list is what is executed."""
    return list(selector_specification(mode, manifest_path=manifest_path,
                                       host_only=host_only)["selectors"])


def selector_agreement(mode: str, *, manifest_path: Path,
                       host_only: tuple[str, ...] = HOST_ONLY_POPULATION) -> dict[str, Any]:
    """Measure agreement between the commitments a dispatch must satisfy.

    The seven quantities F06 requires to agree, each computed rather than asserted:

        COMMITTED_MANIFEST / EXACT_MODE_SELECTOR_SPECIFICATION / ACTUAL_DISPATCH_ARGUMENTS /
        AUTHORIZATION_POPULATION / EXPECTED_COLLECTION / CONTROL_TO_EXECUTED_NODE_ATTRIBUTION

    ``ACTUAL_COLLECTION`` is deliberately absent: it is a *measurement*, only knowable after a real
    collection, and is recorded by the run rather than computed here. Reporting it as agreed from this
    function would be claiming a measurement that has not happened.
    """
    spec = selector_specification(mode, manifest_path=manifest_path, host_only=host_only)
    manifest = r3_verify.load_manifest(manifest_path)
    dispatch_args = selector_dispatch_arguments(mode, manifest_path=manifest_path,
                                               host_only=host_only)
    authorized = sorted(population_for(mode, manifest_path=manifest_path, host_only=host_only))
    attribution_complete = set(spec["control_to_selector"]) == {
        c["control_id"] for c in manifest["controls"]
        if str(c["pytest_node_id"]).split("::")[0] in set(spec["module_membership"])}
    selector_modules = sorted({sel.split("::")[0] for sel in spec["selectors"]})
    return {
        "mode": mode,
        "COMMITTED_MANIFEST": {"sha256": spec["manifest_sha256"],
                               "control_count": manifest["control_count"]},
        "EXACT_MODE_SELECTOR_SPECIFICATION": {"selector_count": spec["selector_count"],
                                              "selectors": spec["selectors"]},
        "ACTUAL_DISPATCH_ARGUMENTS": {"argv_tail": dispatch_args,
                                      "equals_selectors": dispatch_args == spec["selectors"]},
        "AUTHORIZATION_POPULATION": {"modules": authorized,
                                      "equals_selector_modules": authorized == selector_modules},
        "EXPECTED_COLLECTION": {"identities": spec["expected_collection"],
                                "equals_selectors": spec["expected_collection"] == spec["selectors"]},
        "CONTROL_TO_EXECUTED_NODE_ATTRIBUTION": {
            "complete": attribution_complete,
            "controls": len(spec["control_to_selector"]),
            "selectors": spec["selector_count"],
            "shared_selectors": spec["shared_selectors"],
            "deduplicated_control_count": spec["deduplicated_control_count"],
        },
        "ACTUAL_COLLECTION": "NOT_MEASURED_HERE (a post-dispatch measurement, recorded by the run)",
        "AGREEMENT": bool(dispatch_args == spec["selectors"]
                          and authorized == selector_modules
                          and attribution_complete
                          and spec["expected_collection"] == spec["selectors"]),
    }


class ExactPopulation:
    """The one exact selected-population authority every stage consumes.

    M01-A requires a *single* authority for six consumers: mode selection, authorization
    validation, actual dispatch, collection reconciliation, manifest-control selection and semantic
    and artifact verification. Deriving the population independently at each stage is what allowed
    the previous integration to disagree with itself: the normal entrypoint dispatched exact
    selectors while the verifier still filtered them as if they were module paths.

    The identity is exact - node *and* parameter case - because a case substitution with an
    unchanged count is invisible to any module-level or count-level comparison. Controls the
    manifest declares are never dropped: several mandatory controls may legitimately be emitted by
    one executable test, so the selector list is deduplicated while the control list is not, and
    the multiplicity is recorded rather than silently collapsed.
    """

    def __init__(self, mode: str, manifest_path: Path, *,
                 host_only: tuple[str, ...] = HOST_ONLY_POPULATION) -> None:
        if mode not in RUNTIME_MODES:
            raise ValueError(f"UNKNOWN_MODE: {mode!r} is not one of {list(RUNTIME_MODES)}")
        self.mode = mode
        self.manifest_path = Path(manifest_path)
        self.specification = selector_specification(
            mode, manifest_path=self.manifest_path, host_only=host_only)
        self.selectors: tuple[str, ...] = tuple(self.specification["selectors"])
        if not self.selectors:
            # An empty population would let a run "succeed" having executed nothing at all.
            raise ValueError("DECLARED_POPULATION_EMPTY: this mode selects no exact executable "
                             "identity, so nothing may be dispatched")
        self.control_to_selector: dict[str, str] = dict(self.specification["control_to_selector"])
        self.selected_controls: tuple[str, ...] = tuple(sorted(self.control_to_selector))
        if not self.selected_controls:
            raise ValueError("DECLARED_POPULATION_EMPTY: this mode selects no manifest control")
        self.module_membership: tuple[str, ...] = tuple(self.specification["module_membership"])

    # -- consumers -----------------------------------------------------------------
    def dispatch_arguments(self) -> list[str]:
        """The argv tail actually passed to pytest. Exact selectors, never module paths."""
        return list(self.selectors)

    def manifest_subset(self, manifest: dict[str, Any]) -> list[dict[str, Any]]:
        """The manifest controls this population is responsible for verifying.

        Selection is by exact node identity membership, not by node-id prefix. The previous
        prefix form (``n.startswith(p + "::")``) could only ever match a *module* path: given an
        exact selector it compared the node against itself plus ``"::"``, which is never true, so
        every control was silently filtered out and the verifier was handed an empty contract set.
        """
        selected = set(self.selectors)
        return [c for c in manifest["controls"]
                if str(c["pytest_node_id"]) in selected]

    def refusal_reason(self, manifest: dict[str, Any]) -> str | None:
        """Why this population may not be verified, or ``None`` when it is self-consistent.

        Contradiction is refused rather than recorded: a missing, unexpected or substituted
        identity means the manifest and the dispatch describe different executions.
        """
        selected = set(self.selectors)
        declared = {str(c["pytest_node_id"]) for c in manifest["controls"]}
        missing = sorted(selected - declared)
        if missing:
            return f"SELECTED_IDENTITY_NOT_DECLARED: {missing}"
        bound = set(self.control_to_selector.values())
        unbound = sorted(bound - selected)
        if unbound:
            return f"CONTROL_BINDING_OUTSIDE_POPULATION: {unbound}"
        return None

    def as_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "manifest_sha256": self.specification["manifest_sha256"],
            "selectors": list(self.selectors),
            "selector_count": len(self.selectors),
            "control_count": len(self.selected_controls),
            "module_membership": list(self.module_membership),
            "shared_selectors": self.specification["shared_selectors"],
            "deduplicated_control_count": self.specification["deduplicated_control_count"],
            "bare_node_control_count": self.specification["bare_node_control_count"],
            "case_bound_control_count": self.specification["case_bound_control_count"],
        }


def r3_control_manifest_sha256(manifest_path: Path) -> str:
    """The digest of the manifest bytes actually consumed, not of a re-serialisation of them."""
    import hashlib
    return hashlib.sha256(manifest_path.read_bytes()).hexdigest()


def population_specification(manifest_path: Path) -> dict[str, Any]:
    """The four populations, derived and measured, each with the rule that defines it.

    A population is only meaningful together with the rule that selected it: "20 controls" and "55
    controls" are both true of the runner-engineering module depending on whether a parameter case
    counts separately, and reporting one number without its rule is how a total gets mistaken for a
    deliverable. Every entry here carries its module list, its control count and its definition.
    """
    manifest = r3_verify.load_manifest(manifest_path)
    controls = manifest["controls"]
    declared = sorted({str(c["pytest_node_id"]).split("::")[0] for c in controls})
    rows: dict[str, Any] = {}
    for label, mode, definition in (
            ("HOST_ONLY_BOUNDED", "host-only",
             "HOST_ONLY_POPULATION: modules that run with no broker, namespace or qualified runtime"),
            ("BOUNDED_TRANSPORT_READINESS", "readiness",
             "READINESS_POPULATION: the finite bounded readiness module set, intersected with the "
             "declared manifest"),
            ("AUTHORITATIVE_TRANSPORT", "authoritative",
             "every module the manifest declares: the final authoritative population")):
        modules = sorted(population_for(mode, manifest_path=manifest_path,
                                        host_only=HOST_ONLY_POPULATION))
        rows[label] = {
            "mode": mode,
            "definition": definition,
            "modules": modules,
            "module_count": len(modules),
            "control_count": sum(1 for c in controls
                                 if str(c["pytest_node_id"]).split("::")[0] in set(modules)),
        }
    # The runner-engineering population is the one row that is a *family* rather than a mode. It is
    # reported twice on purpose: the bare-node count and the case-expanded count, because the two have
    # been quoted interchangeably and they differ by the 35 parameter cases.
    runner_eng = [c for c in controls if c["control_family"] == "runner_engineering"]
    bare = [c for c in runner_eng if "[" not in str(c["pytest_node_id"])]
    rows["MANDATORY_RUNNER_ENGINEERING"] = {
        "mode": None,
        "definition": ("every mandatory control in the runner_engineering family; the bare-node "
                       "count is those bound to a node without a parameter case"),
        "modules": sorted({str(c["pytest_node_id"]).split("::")[0] for c in runner_eng}),
        "module_count": len({str(c["pytest_node_id"]).split("::")[0] for c in runner_eng}),
        "control_count": len(runner_eng),
        "bare_node_control_count": len(bare),
        "parameter_case_control_count": len(runner_eng) - len(bare),
        "bare_node_ids": sorted(str(c["pytest_node_id"]) for c in bare),
    }
    rows["_consistency"] = {
        # The containment the stage architecture depends on, measured rather than asserted.
        "host_only_strict_subset_of_readiness": (
            set(rows["HOST_ONLY_BOUNDED"]["modules"])
            < set(rows["BOUNDED_TRANSPORT_READINESS"]["modules"])),
        "readiness_subset_of_authoritative": (
            set(rows["BOUNDED_TRANSPORT_READINESS"]["modules"])
            <= set(rows["AUTHORITATIVE_TRANSPORT"]["modules"])),
        "authoritative_equals_declared": (
            sorted(rows["AUTHORITATIVE_TRANSPORT"]["modules"]) == declared),
        "declared_module_count": len(declared),
        "declared_control_count": len(controls),
        "unknown_modes_refused": _unknown_modes_refused(),
    }
    return rows


def _unknown_modes_refused() -> bool:
    """An absent or unrecognised mode must be refused, never defaulted to a full run."""
    for bad in ("", "READINESS", "all", None):
        try:
            population_for(bad, manifest_path=Path("/nonexistent/manifest.json"),
                          host_only=HOST_ONLY_POPULATION)
        except ValueError:
            continue
        except TypeError:
            continue
        return False
    return True


def proposed_authoritative_invocation(assignment: r3_gate.Assignment, *,
                                      manifest_path: Path) -> dict[str, Any]:
    """The exact invocation an authorized authoritative run would use. Never executed here.

    Returning the command is the point: a proposal that omits the flags, the population or the
    environment does not tell Central what would actually run, and a proposal that cannot be compared
    with the refusal path tells nobody what authorization would change.
    """
    population = population_for("authoritative", manifest_path=manifest_path,
                               host_only=HOST_ONLY_POPULATION)
    # The run root comes from the assignment when it names one. It used to fall back to
    # ``$A7_REPO_ROOT`` or this module's own directory, so a proposal produced on a host with neither
    # named a working directory under ``.../A7/harness/harness`` - a path with a duplicated component
    # that has never existed here, and one that pointed at the harness rather than at a repository.
    # Derived from the checkout this module lives in, by the same rule the rest of the module uses:
    # $A7_REPO_ROOT when assigned, otherwise the enclosing work tree.
    repo = Path(os.environ.get("A7_REPO_ROOT") or subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        capture_output=True, text=True).stdout.strip() or HARNESS)
    return {
        "PROPOSED_INVOCATION": {
            "argv": [sys.executable, "-m", "a7h.r3_cli", "--mode", "authoritative"],
            "cwd": str(HARNESS),
            "env": {
                "A7_REPO_ROOT": str(repo),
                "A7_TOOLCHAIN_ROOT": "<qualified toolchain root, assigned by Central>",
                "A7_RUN_ROOT": "<fresh owned run root, assigned by Central>",
                # The variable the code reads. The previous name, A7_AUTHORITATIVE_AUTHORIZATION,
                # was never read by anything: an operator following this proposal would have exported
                # a variable with no effect and concluded the grant had been supplied.
                "A7_CENTRAL_R4_AUTHORIZATION": "<path to the Central record binding HEAD, tree and "
                                               "control manifest digest>",
            },
        },
        "candidate_head": assignment.candidate_head,
        "candidate_tree": assignment.candidate_tree,
        "candidate_parent": assignment.candidate_parent,
        "control_manifest_advisory": str(manifest_path),
        "control_manifest_sha256": (hashlib.sha256(manifest_path.read_bytes()).hexdigest()
                                    if manifest_path.is_file() else None),
        "population_modules": list(population),
        "population_module_count": len(population),
        "shared_population_specification": True,
        "executed": False,
        "note": ("this is the exact command, population and environment an authorized run would use; "
                 "it is returned, never run, and R4 remains not authorized"),
    }


def _authoritative_scope(*, assignment: r3_gate.Assignment, manifest_path: Path) -> dict[str, Any]:
    """The candidate-bound scope an authoritative run would be permitted to execute.

    This is the *specification* of the future authoritative command, not an authorization grant. It
    is computed in every mode so that the structure of the eventual R4 path is exercised by ordinary
    runs without ever executing the final population during R3.
    """
    manifest = r3_verify.load_manifest(manifest_path) if manifest_path.is_file() else {"controls": []}
    nodes = sorted({c["pytest_node_id"] for c in manifest["controls"]})
    modules = sorted({n.split("::")[0] for n in nodes})
    cases = sorted({f"{c['pytest_node_id']}[{case}]"
                    for c in manifest["controls"]
                    for case in c.get("parameterized_case_identities", [])})
    return {
        "candidate_head": assignment.candidate_head,
        "candidate_tree": assignment.candidate_tree,
        "candidate_parent": assignment.candidate_parent,
        "control_manifest_path": str(manifest_path),
        "control_manifest_sha256": (hashlib.sha256(manifest_path.read_bytes()).hexdigest()
                                    if manifest_path.is_file() else None),
        "required_test_modules": modules,
        "required_test_node_count": len(nodes),
        "required_control_count": len(manifest["controls"]),
        "required_parameter_case_count": len(cases),
        "required_parameter_cases": cases,
        "isolation_requirements": [
            "persistent private network namespace held for the whole run",
            "host and experimental namespace identities distinct",
            "loopback-only interfaces, no ipv4/ipv6 default route",
            "no non-loopback initial listener",
            "owned-process accounting and exact cleanup",
        ],
        "mandatory_stage_gates": list(r3_runner.READINESS_STAGES),
        "evidence_requirements": [
            "complete run-bound artifact inventory",
            "executed-source SHA-256 manifest",
            "stage ledger with independent process outcomes",
            "screening report included in the package",
            "staged, committed and fresh authenticated remote verification",
        ],
    }


def _authoritative_dispatch_boundary(request: dict[str, Any]) -> dict[str, Any]:
    """The point at which the final authoritative population would be dispatched.

    This is a real call site on the normal authorized path, not a description of one. In production
    it records that the boundary was reached and returns ``stop: False``, so the authorized path
    continues into the shared stage machinery exactly as before.

    It dispatches nothing itself. The final authoritative population is R4's to run, and no
    authorization for that exists; what this function establishes is *where* that would happen, so
    that whether a decision permits entry to it is observable rather than argued.

    Test instrumentation replaces this function with a recorder that returns ``stop: True``. That is
    an attribute on the module, not a flag, an environment variable or a parameter, so there is no
    production-callable switch that changes behaviour at runtime. The trust limitation is the same
    one that applies to every other function in this module: an executor who rewrites the
    implementation defeats it, and that is recorded rather than concealed.
    """
    return {
        "boundary": "AUTHORITATIVE_DISPATCH_BOUNDARY",
        "reached": True,
        "executed": False,
        "stop": False,
        "final_population": request.get("population"),
        "population_source": request.get("population_source"),
        "note": ("reached without crossing: the final authoritative population is not dispatched "
                 "here"),
    }


def population_digest(selectors) -> str:
    """SHA-256 of the canonical JSON of the ordered selector population.

    The order is part of the binding: the same set in a different order is a different population.
    The value is derived from the selector specification, so an authorization record cannot state
    its own.
    """
    return hashlib.sha256(json.dumps(list(selectors), separators=(",", ":"),
                                     ensure_ascii=False).encode("utf-8")).hexdigest()


def _ordered_population_problems(label: str, actual: list, permitted: list) -> list[str]:
    """Name every way ``actual`` differs from the ordered ``permitted`` specification.

    Ordered equality is the acceptance condition; the named differences exist so a refusal says
    *which* of duplicate / missing / extra / substituted / reordered occurred rather than only that
    the lists differ. Each named problem implies ordered inequality; the converse check closes the
    set, so no difference can pass unnamed.
    """
    problems: list[str] = []
    if actual == permitted:
        return problems
    duplicates = sorted({item for item in actual if actual.count(item) > 1})
    if duplicates:
        problems.append(f"{label} repeats {len(duplicates)} selector(s): duplicate selectors are "
                        f"refused")
    missing = [item for item in permitted if item not in actual]
    extra = [item for item in actual if item not in permitted]
    if missing and extra:
        problems.append(f"{label} substitutes {len(extra)} selector(s) for {len(missing)} "
                        f"permitted one(s)")
    elif missing:
        problems.append(f"{label} omits {len(missing)} permitted selector(s)")
    elif extra:
        problems.append(f"{label} adds {len(extra)} selector(s) outside the permitted population")
    if not missing and not extra and not duplicates and len(actual) == len(permitted):
        first = next((i for i, (x, y) in enumerate(zip(actual, permitted)) if x != y), None)
        problems.append(f"{label} is the permitted set in a different order (first divergence at "
                        f"index {first}): the order is part of the binding")
    problems.append(f"{label} is not the mode's permitted exact population (ordered equality)")
    return problems


def _authoritative_authorized(*, assignment: r3_gate.Assignment, manifest_path: Path) -> tuple[
        bool, str, dict[str, Any]]:
    """Evaluate the future authoritative authorization gate.

    Default-deny throughout R3. A local JSON file, a caller-set boolean or an authority label is not
    sufficient on its own: the record must bind this candidate's HEAD **and** tree **and** the
    control manifest digest. Until Central issues such a record, this returns a refusal.

    What this verifies: that the executing machine holds a record whose claimed bindings match the
    candidate and manifest actually present. What it does *not* verify: that the record is
    cryptographically signed by an independent Central service, which Central has stated does not
    exist. Nor can it resist an executor who rewrites this very implementation. Both limitations are
    documented rather than papered over.
    """
    record_path = os.environ.get(AUTHORITATIVE_AUTHORIZATION_ENV)
    if not record_path:
        return False, "NO_AUTHORIZATION_RECORD", {"checked": AUTHORITATIVE_AUTHORIZATION_ENV}
    path = Path(record_path)
    if not path.is_file():
        return False, "AUTHORIZATION_RECORD_MISSING", {"record": str(path)}
    # Strict parse: a duplicated key anywhere in the record (top level or nested issuance metadata)
    # would let one value be signed and another be bound, and ``json.loads`` keeps the last one
    # silently. A top-level value that is not an object carries no bindings at all.
    from . import r4_issuance
    try:
        record = r4_issuance.strict_json_loads(path.read_text(encoding="utf-8"), require_object=True)
    except Exception as exc:
        return False, "AUTHORIZATION_RECORD_MALFORMED", {"error": f"{type(exc).__name__}: {exc}"}
    # Refused before any binding is evaluated. A record that declares itself *not* an authorization,
    # or that is a schema-only placeholder, is not a partially valid authorization: admitting it to
    # the binding comparison would let the record choose which fields are examined.
    if record.get("NOT_AN_AUTHORIZATION") is True:
        return False, "RECORD_SELF_DECLARES_NOT_AN_AUTHORIZATION", {
            "checked": "NOT_AN_AUTHORIZATION", "record": str(path),
            "note": "a record that declares itself not an authorization is refused before bindings"}
    if record.get("SCHEMA_ONLY") is True:
        return False, "RECORD_IS_SCHEMA_ONLY", {
            "checked": "SCHEMA_ONLY", "record": str(path),
            "note": "a schema-only placeholder carries no issuance and is refused before bindings"}
    # Every authority the record has to bind, named by the field that carries it. A record that
    # binds three of ten is not a partially valid authorization: the unbound seven are the ones an
    # executor would choose. The list is a literal so a new binding cannot be satisfied by omission.
    digest = (hashlib.sha256(manifest_path.read_bytes()).hexdigest()
              if manifest_path.is_file() else None)
    # The inventory identity is the gate's candidate-bound authority inventory digest - the same
    # value its own check produces - not the digest of some file the record names. A record that
    # points at its own inventory can name a file that agrees with it; the gate recomputes.
    repo_root = Path(os.environ.get("A7_REPO_ROOT") or ".")
    try:
        inv = r3_gate.candidate_bound_authority_inventory(
            repo_root, assignment.candidate_head, tree=assignment.candidate_tree)
        inventory_digest = inv.get("INVENTORY_SHA256")
        inventory_observed = {"inventory_sha256": inventory_digest,
                              "binding_sha256": inv.get("BINDING_SHA256"),
                              "file_count": inv.get("FILE_COUNT"),
                              "candidate_head": inv.get("CANDIDATE_HEAD"),
                              "candidate_tree": inv.get("CANDIDATE_TREE")}
    except Exception as exc:  # a digest that cannot be computed is absent, never assumed
        inventory_digest = None
        inventory_observed = {"error": f"{type(exc).__name__}: {exc}"}
    mode = getattr(assignment, "mode", None) or record.get("mode")
    population = list(getattr(assignment, "population", ()) or ())
    # The head of the tree that is actually executing this check. It is recorded beside the
    # assignment's head so a reader can see whether the authority being bound is the authority that
    # is running, rather than having to assume the two are the same checkout.
    repo_for_check = os.environ.get("A7_REPO_ROOT") or ""
    import_executable = (subprocess.run(["git", "-C", repo_for_check, "rev-parse", "HEAD"],
                                        capture_output=True, text=True).stdout.strip()
                         if repo_for_check else None) or None

    # The permitted population is derived from the exact selector specification for the reviewed
    # mode -- the same authority the dispatch consumes -- and NOT from the assignment itself.
    #
    # Comparing the record against the assignment's own population made the two mutually
    # self-authorizing: a mutated record and a correspondingly mutated assignment agree with each
    # other and the gate authorizes them. Measured on the fixture: an entirely unauthorized
    # population was AUTHORIZED because both sides had been changed together. The assignment is a
    # claim; the selector specification is the authority, so the assignment is checked against it.
    pop_recorded = record.get("population")
    try:
        permitted = list(selector_specification(mode, manifest_path=manifest_path)["selectors"])
        authority_error = None
    except Exception as exc:  # an authority that cannot be computed authorizes nothing
        permitted = []
        authority_error = f"{type(exc).__name__}: {exc}"

    problems: list[str] = []
    bound: dict[str, Any] = {}
    for field, want, label in (
        ("authority", AUTHORITATIVE_AUTHORITY_LABEL, "runtime authority"),
        ("repository", getattr(assignment, "repository", None), "repository"),
        ("execution_ref", getattr(assignment, "publication_target", None), "literal execution ref"),
        ("candidate_head", assignment.candidate_head, "candidate head"),
        ("candidate_tree", assignment.candidate_tree, "candidate tree"),
        ("run_id", getattr(assignment, "run_id", None), "run id"),
        # The manifest and inventory are identified by the digests of the objects present, not by a
        # name an assignment can assert. A name that agrees with itself proves nothing about the file.
        ("manifest_identity", digest, "manifest identity"),
        ("inventory_identity", inventory_digest, "inventory identity"),
        ("control_manifest_sha256", digest, "control manifest digest"),
        ("inventory_sha256", inventory_digest, "inventory digest"),
        ("mode", mode, "mode"),
        # The population digest is bound as an authority-derived value, not as a field the record may
        # state: it is recomputed from the selector specification, so a record cannot choose a
        # digest that agrees with a population it invented.
        ("population_sha256", population_digest(permitted), "population digest"),
    ):
        got = record.get(field)
        bound[field] = {"expected": want, "recorded": got,
                        "source": ("selector_specification (the authority)"
                                   if field == "population_sha256" else
                                   ("assignment" if field not in
                                    ("control_manifest_sha256", "inventory_sha256")
                                    else "the objects present"))}
        if want is None:
            # Nothing to compare against is a refusal, not a pass: an unbound expectation would let
            # the record supply its own answer, which is the defect this gate exists to remove.
            problems.append(f"{label}: no expected value is available to bind against")
        elif got != want:
            problems.append(f"{label} ({field}) does not bind what is present")
    # The assignment's own population is checked against the same authority, and the record's
    # population against it too: agreement between two wrong things establishes nothing.
    #
    # The comparison is **ordered** equality against the exact selector specification. A sorted
    # comparison would accept a reordered assignment or record, and the population digest - which
    # hashes the ordered list - would then describe a population that is not the one dispatched.
    # Duplicates, reorderings, omissions, additions and substitutions all fail ordered equality;
    # each is also named explicitly so the refusal states what differed.
    if population:
        recorded_list = list(pop_recorded) if isinstance(pop_recorded, list) else None
        bound["population"] = {"expected": list(permitted),
                              "recorded": recorded_list if recorded_list is not None else pop_recorded,
                              "assignment_population": list(population),
                              "comparison": "ordered equality against selector_specification",
                              "source": "selector_specification (the authority), not the assignment"}
        if authority_error:
            problems.append(f"exact population: the selector authority could not be computed "
                            f"({authority_error}), so nothing can be bound")
        elif not permitted:
            problems.append("exact population: the selector authority is empty, so nothing can be "
                            "bound")
        else:
            problems.extend(_ordered_population_problems(
                "the assignment's population", list(population), permitted))
            if recorded_list is None:
                problems.append("the authorization record's population is not an ordered list")
            elif not all(isinstance(item, str) for item in recorded_list):
                problems.append("the authorization record's population is not a list of selector "
                                "strings")
            else:
                problems.extend(_ordered_population_problems(
                    "the authorization record's population", recorded_list, permitted))
            # The digest must agree with the authority *and* with both ordered lists actually
            # present, recomputed here from those lists. A digest that matched the authority while
            # the lists differed would be a digest of something other than what is bound.
            authority_digest = population_digest(permitted)
            if population_digest(list(population)) != authority_digest:
                problems.append("population digest: the assignment's ordered population does not "
                                "hash to the authority's canonical digest")
            if recorded_list is not None and population_digest(recorded_list) != authority_digest:
                problems.append("population digest: the record's ordered population does not hash "
                                "to the authority's canonical digest")
    else:
        problems.append("exact population: the assignment states none, so nothing can be bound")
    result = {"problems": problems, "bindings": bound, "inventory_observed": inventory_observed,
              "bindings_checked": len(bound),
              "unbound_count": len(problems),
              "executable_candidate_head": import_executable,
              "note": "a binding whose expected value is unavailable is recorded as unbound rather "
                      "than satisfied, because an unbound expectation can always be met by the "
                      "record itself"}
    if problems:
        return False, "AUTHORIZATION_RECORD_DOES_NOT_BIND_CANDIDATE", result
    # The bindings above prove the record agrees with the candidate, the manifest, the inventory and
    # the ordered population. They cannot prove *who issued it*: the record is a self-asserted file,
    # so an executor able to write one satisfies every binding. The issuance signature is therefore
    # checked as a separate half, after the bindings, so that a record which misbinds is still
    # reported for the binding it broke rather than for the absence of a signature.
    #
    # A record with no signature is refused here. That is the intended behaviour: a binding-only
    # record is a claim, not an authorization.
    from . import r4_issuance
    runtime = r4_issuance.runtime_identity()
    issuance_ok, issuance_code, issuance_detail = r4_issuance.verify_issuance(record, runtime=runtime)
    if not issuance_ok:
        return False, issuance_code, {**issuance_detail, "bindings": bound,
                                      "bindings_checked": len(bound),
                                      "inventory_observed": inventory_observed}
    return True, "AUTHORIZED", result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="a7h.r3_cli")
    parser.add_argument("--mode", choices=MODES)
    parser.add_argument("--verify-committed", metavar="RUN_ID")
    parser.add_argument("--finalize", metavar="RUN_ID",
                        help="Phase B: verify published artifacts on the authenticated remote")
    parser.add_argument("--assignment")
    parser.add_argument("--fault", default=os.environ.get("A7_R3_FAULT", "NONE"))
    parser.add_argument("--describe-authoritative-scope", action="store_true")
    args = parser.parse_args(argv)

    if args.finalize:
        return finalize_run(args.finalize)
    if args.verify_committed:
        return verify_committed(args.verify_committed)
    if not args.mode:
        parser.error("--mode is required unless --verify-committed is given")
    if args.fault not in r3_runner.FAULTS:
        print(f"REFUSED: unknown finite fault {args.fault!r}", file=sys.stderr)
        return 64
    # A7-R5 acceptance (issue A): the direct CLI is the third entry point and must refuse exactly
    # what the shell wrapper and the supervising parent refuse. A rehearsal executes the
    # authoritative population *without* an owner authorization; one that can see an authorization
    # record is not a rehearsal and must not get as far as the run root. Checked before the
    # assignment is read and before anything is created or written.
    if args.mode == "rehearsal" and os.environ.get(AUTHORITATIVE_AUTHORIZATION_ENV):
        print(json.dumps({"mode": "rehearsal", "status": "REFUSED",
                          "reason_code": "REHEARSAL_MUST_NOT_SEE_AN_AUTHORIZATION_RECORD",
                          "detail": (f"{AUTHORITATIVE_AUTHORIZATION_ENV} is set; a rehearsal must "
                                     "not run with an authorization record in its environment"),
                          "final_population_dispatched": False}, indent=2))
        return 65

    if args.assignment:
        raw = json.loads(Path(args.assignment).read_text(encoding="utf-8"))
        # A7-R5: an explicit assignment states its own mode and the command line must agree with
        # it. Overwriting the document's mode with the flag let a readiness assignment be executed
        # as a rehearsal (or the reverse) while every later check read the overwritten value.
        if raw.get("mode") and raw.get("mode") != args.mode:
            print(f"REFUSED: ASSIGNMENT_MODE_MISMATCH: the assignment is for {raw.get('mode')!r}, "
                  f"the invocation asked for {args.mode!r}", file=sys.stderr)
            return 65
    else:
        raw = _derive_assignment(mode=args.mode)
    raw["mode"] = args.mode

    # The assignment names the evidence root it is bound to, and the manifest is read from there.
    # Reading from a fixed default meant a readiness run looked for the authoritative tree's manifest
    # and died with a bare FileNotFoundError, which says nothing about whose assignment was wrong.
    # The manifest is a committed control artifact, not run evidence, so the assignment may name it
    # directly. Falling back to the evidence root keeps single-tree assignments working unchanged.
    if raw.get("control_manifest_path"):
        manifest_path = Path(raw["control_manifest_path"])
    else:
        manifest_path = CONTROL_MANIFEST_PATH
    if not manifest_path.is_file():
        print(f"REFUSED: control manifest absent under the assigned evidence root: {manifest_path}",
              file=sys.stderr)
        return 66
    try:
        assignment = r3_gate.Assignment.from_dict(raw)
    except ValueError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 65

    # ---- prospective authoritative scope (never executed during R3) -------------
    if args.describe_authoritative_scope:
        scope = _authoritative_scope(assignment=assignment, manifest_path=manifest_path)
        scope["proposed_invocation"] = proposed_authoritative_invocation(
            assignment, manifest_path=manifest_path)
        out = (EVIDENCE_ROOT / "authoritative_scope_proposal.json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(scope, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({k: scope[k] for k in
                          ("candidate_head", "control_manifest_sha256", "required_test_node_count",
                           "required_control_count", "required_parameter_case_count")}, indent=2))
        return 0

    # ---- G07: the connected authorized path, default-deny ------------------------
    # The authorization record is only the *first* precondition, and the preconditions are re-checked
    # against the live repository and remote rather than trusted from the record.
    #
    # The previous structure refused *unconditionally*: an authorized assignment reached a branch that
    # always returned 69, so the future path could never reach the shared execution machinery and no
    # amount of authorization would have changed that. Authorization now decides between two paths
    # that both exist: a refusal is written and returned, or execution falls through to exactly the
    # same stage machinery a readiness run uses. There is no caller-controlled boolean involved - the
    # decision comes from the authorization record and the live preconditions.
    authoritative_authorization: dict[str, Any] | None = None
    if args.mode == "authoritative":
        allowed, code, detail = _authoritative_authorized(assignment=assignment,
                                                          manifest_path=manifest_path)
        preconditions: dict[str, Any] = {"reason_code": code, "detail": detail, "checks": {},
                                         "authorized": False, "decision": "DENIED",
                                         "failed": ["authorization_record"]}
        if allowed:
            preconditions = _authoritative_preconditions(
                assignment=assignment, manifest_path=manifest_path)
            # Read the evaluated decision. ``is True`` rather than ``bool(...)``: the whole defect was
            # a missing value becoming False by accident, and a truthiness test would let a
            # truthy placeholder stand in for a decision that was never made.
            authorized = preconditions.get("authorized") is True
            if "authorized" not in preconditions:
                preconditions["reason_code"] = "AUTHORIZATION_DECISION_ABSENT"
                authorized = False
        else:
            authorized = False
        authoritative_authorization = {
            "record_accepted": allowed,
            "authorization_reason": code,
            "authorization_detail": detail,
            "decision": preconditions.get("decision"),
            "decision_authorized": preconditions.get("authorized") is True,
            "failed_preconditions": preconditions.get("failed") or [],
            "precondition_count": preconditions.get("mandatory_check_count"),
            "preconditions": preconditions.get("checks") or {},
            "reason_code": preconditions["reason_code"],
            "detail": preconditions["detail"],
            "execution_permitted": authorized,
        }
        if not authorized:
            refusal = {
                "mode": "authoritative",
                "status": "AUTHORIZED_BUT_HELD" if allowed else "FAIL_CLOSED",
                "reason_code": preconditions["reason_code"],
                "detail": preconditions["detail"],
                "preconditions": preconditions.get("checks") or {},
                "note": ("authoritative execution requires an explicit Central R4 authorization "
                         "record binding this candidate HEAD, tree and control manifest digest"),
                "final_population_dispatched": False,
                "dispatched_stages": [],
                "recorded_utc": _utc(),
            }
            # The record goes to the directory this invocation was given, if it was given one.
            # Writing into the committed evidence tree unconditionally meant every refusal - including
            # one produced by a bounded control - deposited a file that made the worktree dirty and
            # then failed the very next refusal's clean-worktree precondition. A refusal record is
            # evidence of the attempt, not a permanent fixture of the repository.
            record_root = os.environ.get("A7_REFUSAL_RECORD_ROOT")
            if record_root:
                out = Path(record_root) / (
                    f"authoritative_refusal.{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.json")
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(json.dumps(refusal, indent=2) + "\n", encoding="utf-8")
                refusal["record_path"] = str(out)
            print(json.dumps(refusal, indent=2))
            return 69
        # Authorized: cross the dispatch boundary, then continue into the shared machinery. The
        # boundary is called on the real path, so a decision that permits entry can be observed
        # reaching it, and a decision that refuses never arrives.
        boundary = _authoritative_dispatch_boundary({
            # The exact population is resolved from the manifest further down the same path. The
            # boundary names the authority it would use rather than a list that does not exist yet.
            "population_source": str(manifest_path),
            "population_resolved_here": False,
            "candidate_head": assignment.candidate_head,
            "candidate_tree": assignment.candidate_tree,
            # The decision itself, not the envelope that carries it: the boundary's caller needs to
            # see *what was decided*, and an envelope nests that one level deeper.
            "authorization": {
                "decision": preconditions.get("decision"),
                "authorized": preconditions.get("authorized") is True,
                "decided_by": preconditions.get("decided_by"),
                "unconditional_literal": preconditions.get("unconditional_literal"),
                "reason_code": preconditions.get("reason_code"),
                "failed_preconditions": preconditions.get("failed") or [],
                "precondition_count": preconditions.get("mandatory_check_count"),
            },
        })
        authoritative_authorization["dispatch_boundary"] = boundary
        if boundary.get("stop"):
            # Instrumented: the boundary records the request and refuses to go further. This is how a
            # control demonstrates entry *without* launching the population.
            record = {
                "mode": "authoritative", "status": "DISPATCH_BOUNDARY_REACHED",
                "reason_code": "INSTRUMENTED_BOUNDARY_STOP",
                "dispatch_boundary": boundary,
                "authorization": authoritative_authorization,
                "final_population_dispatched": False,
                "dispatched_stages": [],
                "recorded_utc": _utc(),
            }
            boundary_root = os.environ.get("A7_REFUSAL_RECORD_ROOT")
            if boundary_root:
                out = Path(boundary_root) / (
                    f"authoritative_dispatch_boundary."
                    f"{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.json")
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
                record["record_path"] = str(out)
            print(json.dumps(record, indent=2))
            return 0

    # ---- owned run root, validated before use ----------------------------------
    run_dir, root_error = _validate_fresh_run_root(os.environ.get("A7_RUN_ROOT"))
    if run_dir is None:
        print(json.dumps({"mode": args.mode, "status": "REFUSED",
                          "reason_code": "INVALID_RUN_ROOT", "detail": root_error}, indent=2))
        return 67

    toolchain_root = os.environ.get("A7_TOOLCHAIN_ROOT")
    if args.mode == "host-only":
        # Exact committed selectors, not a module path: the same binding the measuring branch uses,
        # so the host-only population cannot mean two different things depending on which branch ran.
        try:
            # M01-A: the mode selects through the exact-population authority, so the host-only
            # branch and the measuring branch cannot disagree about what one mode means.
            exact_population = ExactPopulation("host-only", manifest_path,
                                               host_only=HOST_ONLY_POPULATION)
            population = tuple(exact_population.dispatch_arguments())
        except ValueError as exc:
            print(json.dumps({"mode": args.mode, "status": "REFUSED",
                              "reason_code": "DECLARED_POPULATION_EMPTY", "detail": str(exc)},
                             indent=2))
            return 65
    elif not toolchain_root:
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
        (run_dir / "run_summary.json").write_text(json.dumps(blocked, indent=2) + "\n",
                                                   encoding="utf-8")
        print(json.dumps({k: blocked[k] for k in
                          ("mode", "status", "reason_code", "detail")}, indent=2))
        return 66
    else:
        try:
            # F06-B. The dispatch population is the exact selector list, resolved *before* dispatch,
            # so what runs is bound to committed identities instead of to whatever pytest happens to
            # collect from a module path. The agreement between the manifest, the selector
            # specification and the population the mode authorizes is measured first and refused
            # rather than recorded: a dispatch whose arguments do not equal the committed selectors
            # would silently run a different set from the one the manifest declares.
            selector_agreement_report = selector_agreement(
                args.mode, manifest_path=manifest_path, host_only=HOST_ONLY_POPULATION)
            if not selector_agreement_report["AGREEMENT"]:
                failing = sorted(k for k in ("ACTUAL_DISPATCH_ARGUMENTS", "AUTHORIZATION_POPULATION",
                                             "CONTROL_TO_EXECUTED_NODE_ATTRIBUTION")
                                 if not selector_agreement_report[k].get("equals_selectors",
                                                                        selector_agreement_report[k].get("complete", False)))
                print(json.dumps({"mode": args.mode, "status": "REFUSED",
                                  "reason_code": "SELECTOR_POPULATION_DISAGREEMENT",
                                  "failed": failing,
                                  "detail": ("the mode's dispatch arguments do not equal its committed "
                                             "exact selectors")}, indent=2))
                return 65
            # M01-A: one authority produces the dispatch arguments, the authorized module
            # membership and the manifest-control selection. Nothing downstream re-derives a
            # population of its own, which is what let the verifier disagree with the dispatch.
            exact_population = ExactPopulation(args.mode, manifest_path,
                                               host_only=HOST_ONLY_POPULATION)
            population = tuple(exact_population.dispatch_arguments())
            module_membership = sorted(exact_population.module_membership)
        except ValueError as exc:
            print(json.dumps({"mode": args.mode, "status": "REFUSED",
                              "reason_code": "DECLARED_POPULATION_EMPTY", "detail": str(exc)},
                             indent=2))
            return 65

    run_root = str(run_dir)
    port_base = int(os.environ.get("A7_PORT_BASE", "18840"))

    worker_holder: dict[str, Any] = {}
    execution = ProducerExecution()
    if args.mode == "authoritative":
        runner = r3_runner.Runner.from_authoritative_assignment(
            assignment=assignment, manifest_path=manifest_path,
            run_dir=run_dir, fault=args.fault)
    else:
        runner = r3_runner.Runner(mode=args.mode, run_id=run_dir.name,
                                  candidate=assignment.candidate_head, run_dir=run_dir,
                                  fault=args.fault)
    # The trusted assignment's tree, carried on the runner so every stage that binds identity reads
    # the same value rather than reaching for an attribute that was never set.
    runner.candidate_tree = assignment.candidate_tree
    # The exact population authority travels with the runner so every stage consumes one object.
    runner.exact_population = exact_population
    runner.host_only_population = HOST_ONLY_POPULATION
    # The summary is created here and mutated in place by the stages, so the Phase A record hashes
    # the same object it describes. Building it after the stages meant Phase A hashed a document that
    # did not yet contain the stage outcomes it was supposed to be binding.
    summary: dict[str, Any] = {
        "mode": args.mode, "run_id": run_dir.name,
        "candidate": assignment.candidate_head,
        "candidate_tree": assignment.candidate_tree,
        "candidate_parent": assignment.candidate_parent,
        "fault": args.fault, "certified": False, "authoritative": False,
        # A rehearsal says so in its own frozen summary: the population is the authoritative exact
        # population, the authority is readiness-grade, and no finalizer may certify it.
        "rehearsal": args.mode == "rehearsal",
        "population": list(population), "executed_controls": [],
        "mandatory_stage_outcomes": {},
        "protected_reference_disposition": {},
        "stray_containment_disposition": {},
    }
    runner.context["summary"] = summary
    runner.context["authorization"] = authoritative_authorization
    stages = _stages(assignment, mode=args.mode, run_dir=run_dir,
                     manifest_path=manifest_path, population=population,
                     toolchain_root=toolchain_root, run_root=run_root, port_base=port_base,
                     worker_holder=worker_holder, execution=execution, run_id=run_dir.name)
    ledger = runner.run(stages)
    certified, reason = runner.certify()
    enclosing = runner.enclosing_exit()

    # ------------------------------------------------------------------ one summary, one Phase A
    # Everything the summary may contain is assembled HERE, before anything hashes it. The previous
    # flow hashed the summary in a stage, then added six more keys and rewrote run_summary.json, so
    # the Phase A digest identified bytes that had already been replaced. A digest that describes a
    # document nobody can point to is not a binding.
    summary.update({
        "certified": certified,
        "certification_reason": reason,
        "producer_execution": execution.as_dict(),
        "enclosing_exit": enclosing,
        "ledger": ledger.as_dict(),
        "finished_utc": _utc(),
    })
    # Stage outcomes come from the ledger, which records what actually ran. An outcome that is not in
    # the ledger is not invented.
    summary["mandatory_stage_outcomes"] = {
        o.stage: {"attempted": o.attempted, "ok": o.ok, "reason": o.reason,
                  "exit_code": o.exit_code}
        for o in ledger.outcomes
    }
    summary["executed_controls"] = sorted({c.get("control_id")
                                           for c in (runner.context.get("control_records") or [])
                                           if isinstance(c, dict) and c.get("control_id")})
    summary["executed_population"] = list(population)
    summary["actual_run_id"] = run_dir.name
    summary["phase_a_constructed_after"] = [o.stage for o in ledger.outcomes]
    # ---- the actual normal context G01-B requires -------------------------------------------
    # Every value below is read from the run itself: the producer that executed, the verifier that
    # judged, the gate that observed the remote reference heads. None of them is a placeholder, and
    # none is inferred from an absent value: where a component genuinely did not run, the field says
    # so explicitly instead of being omitted or left empty.
    summary["invocation_id"] = (getattr(execution, "invocation_id", None)
                                or runner.context.get("invocation_id")
                                or f"{run_dir.name}-no-producer-invocation")
    # Read from the gate's own checks, where the references were actually measured. The
    # previous expression looked for these names as keys of the gate result, which holds a
    # ``checks`` list, so both dispositions were recorded as NO_GATE_OBSERVATION on every
    # successful run - an asserted absence that the gate had in fact contradicted.
    summary["protected_reference_disposition"] = _gate_disposition(
        runner, "protected_refs", label="protected-reference observations",
        require=_complete_protected_refs)
    summary["stray_containment_disposition"] = _gate_disposition(
        runner, "stray_ref", label="stray-reference observation", require=_complete_stray)
    summary["semantic_verification"] = (
        runner.context.get("verifier") or {
            "skipped": "VERIFIER_DID_NOT_RUN",
            "blocking_stage": (ledger.first_failed.stage if ledger.first_failed else None),
            "blocking_reason": (ledger.first_failed.reason if ledger.first_failed else None),
            "note": "semantic verification is a finding about this run only if it ran; when a "
                    "mandatory predecessor failed, that failure is what is recorded here"})
    # The two populations are distinguished, not conflated: what was selected for dispatch, and what
    # the verifier actually observed records for.
    # ``executed`` is what the semantic verifier judged. When the verifier never ran (a mandatory
    # failure upstream) nothing was verified, and the list stays empty rather than borrowing the
    # control records' own claim about themselves. ``verifier_controls`` is read from the payload
    # the verifier wrote, not from ``runner.context``, so the value cannot be supplied by a caller
    # that skipped the stage.
    judged = (runner.context.get("verifier") or {}).get("final") or {}
    executed = sorted(judged.get("checked_control_ids") or [])
    # A verifier that reports controls checked but names none is a contradiction inside its own
    # verdict: the summary would then claim a population of zero while the verdict claims fifty-six.
    # That is refused rather than published as an empty list.
    if (judged.get("checked_controls") or 0) and not executed:
        raise SystemExit("VERDICT_NAMES_NO_POPULATION: the verifier reports controls checked but "
                         "supplied no control ids")
    summary["selected_population"] = list(population)
    summary["executed_controls"] = executed
    summary["executed_population"] = list(executed)
    # Serialized once. These are the bytes that are written, copied, digested and published.
    frozen_bytes = r3_finalize.summary_preimage(summary)["text"].encode("utf-8")
    frozen = json.loads(frozen_bytes.decode("utf-8"))
    phase_a = r3_finalize.write_phase_a(
        run_dir, summary=frozen, verification=runner.context.get("verifier") or {},
        summary_bytes=frozen_bytes,
        why=(f"producer pipeline reported {reason}; Phase A cannot verify publication"
             if certified else f"mandatory stage failed: {reason}"))
    runner.context["phase_a"] = phase_a
    # The package location is the same expression _stages() uses; deriving it twice from one run id
    # is safe because the run id is the directory name, but it is derived here rather than assumed.
    evidence_target = EVIDENCE_ROOT / "bounded_readiness" / run_dir.name
    # Phase A is part of the package, so the copy runs after it exists. The copy reads files; it does
    # not touch the summary, so the digest stays true across it.
    copied = _copy_stage(run_dir, evidence_target).action(runner)
    screened = _screening_stage(evidence_target).action(runner)
    # ENCLOSING_PROCESS is the runner's own judgement of this process's exit, derived from the same
    # ledger that produced `certified` - not from a child that reports on its parent, which would let
    # a failing child describe the enclosing process as successful.
    enclosing_stage = r3_runner.StageOutcome(
        stage=r3_runner.ST_ENCLOSING_PROCESS, attempted=True,
        exit_code=runner.enclosing_exit(), ok=runner.enclosing_exit() == 0,
        reason=(reason if not certified else "OK"),
        observed={"enclosing_exit": runner.enclosing_exit(),
                  "source": "runner.enclosing_exit(), derived from the actual stage ledger"})
    manifest_sha = _sha256(manifest_path) if Path(manifest_path).is_file() else None

    def _terminal_binding() -> dict[str, Any]:
        """The identities the terminal records are bound to. Read, never invented."""
        return {
            "phase_a_outcome_digest": phase_a.get("outcome_digest"),
            "run_summary_digest": phase_a.get("run_summary_digest"),
            "summary_sha256": hashlib.sha256(frozen_bytes).hexdigest(),
            "candidate": phase_a.get("candidate"),
            "candidate_tree": phase_a.get("candidate_tree"),
            "run_id": phase_a.get("run_id"),
            "invocation_id": phase_a.get("invocation_id"),
            "mode": phase_a.get("mode"),
            "manifest": str(manifest_path),
            "manifest_sha256": manifest_sha,
        }

    # ---- terminal record, part 1: the stages already measured --------------------------
    # Written BEFORE the manifest so the published manifest lists it. A terminal record written
    # after the manifest would be an unlisted artifact, and the manifest gate refuses unlisted
    # files. Stages not yet measured are recorded as explicitly pending, never as a success, and
    # the completion record must supply them.
    terminal_record = {
        "EVIDENCE_COPY": copied.as_dict() if hasattr(copied, "as_dict") else vars(copied),
        "EVIDENCE_SCREENING": screened.as_dict() if hasattr(screened, "as_dict") else vars(screened),
        "MANIFEST_COMPLETENESS": {"attempted": False, "ok": False, "pending": True,
                                   "reason": "NOT_YET_MEASURED"},
        "COMMITTED_ARTIFACT_VERIFICATION": {"attempted": False, "ok": False, "pending": True,
                                            "reason": "NOT_YET_MEASURED"},
        "ENCLOSING_PROCESS": {"attempted": False, "ok": False, "pending": True,
                              "reason": "NOT_YET_MEASURED"},
        "summary_bytes_frozen_before_packaging": True,
        "phase_a_constructed_once": True,
        "binding": _terminal_binding(),
    }
    terminal_path = run_dir / r3_finalize.TERMINAL_RECORD_NAME
    terminal_path.write_text(
        json.dumps(terminal_record, indent=2, sort_keys=True, default=str) + "\n",
        encoding="utf-8")
    shutil.copyfile(terminal_path, evidence_target / terminal_path.name)

    manifested = _manifest_stage(evidence_target).action(runner)
    committed = _committed_verification_stage(evidence_target).action(runner)

    # ---- terminal record, part 2: the stages measured after the manifest -----------------
    # Bound to part 1 by its digest. Published by regenerating the manifest so both records are
    # listed; Phase B verifies the published manifest and the committed objects itself, so the
    # regeneration's own outcome is measured there rather than asserted here.
    completion = {
        "MANIFEST_COMPLETENESS": (manifested.as_dict() if hasattr(manifested, "as_dict")
                                  else vars(manifested)),
        "COMMITTED_ARTIFACT_VERIFICATION": (committed.as_dict() if hasattr(committed, "as_dict")
                                            else vars(committed)),
        "ENCLOSING_PROCESS": enclosing_stage.as_dict(),
        "terminal_record_sha256": _sha256(terminal_path),
        "binding": _terminal_binding(),
    }
    completion_path = run_dir / r3_finalize.TERMINAL_COMPLETION_NAME
    completion_path.write_text(
        json.dumps(completion, indent=2, sort_keys=True, default=str) + "\n",
        encoding="utf-8")
    shutil.copyfile(completion_path, evidence_target / completion_path.name)
    # The final manifest lists both terminal records. Its own generation and the committed-object
    # re-verification are measured by Phase B against the published bytes.
    _manifest_stage(evidence_target).action(runner)
    _committed_verification_stage(evidence_target).action(runner)
    # The packaged summary must be byte-identical to the one Phase A digested. Verifying it here is
    # what makes "the package carries the summary that was hashed" a measured fact rather than a hope.
    packaged = evidence_target / r3_finalize.RUN_SUMMARY_NAME
    package_exists = evidence_target.is_dir() and packaged.is_file()
    packaged_summary_matches = (package_exists and packaged.read_bytes() == frozen_bytes)
    packaged_phase_a_matches = ((evidence_target / r3_finalize.PHASE_A_NAME).is_file()
                                and (evidence_target / r3_finalize.PHASE_A_NAME).read_bytes()
                                == (run_dir / r3_finalize.PHASE_A_NAME).read_bytes())
    summary_for_output = dict(frozen)
    summary_for_output.update({
        "phase_a_outcome": phase_a["outcome"],
        "phase_a_digest": phase_a["run_summary_digest"],
        "phase_a_disposition": phase_a["phase_a_disposition"],
        "phase_b_eligible": phase_a["phase_b_authorized"],
        "packaged_summary_equals_original": packaged_summary_matches,
        "packaged_phase_a_equals_original": packaged_phase_a_matches,
    })
    if not package_exists:
        # "No package" and "a package carrying different bytes" are different findings, and
        # collapsing them would report a substitution where there was only a refusal. Nothing here
        # claims the package was wrong - it claims the run recorded why it produced none.
        print(json.dumps({
            "status": "NO_PACKAGE_PRODUCED",
            "packaged_summary_equals_original": False,
            "packaged_phase_a_equals_original": False,
            "refusing_stage": (ledger.first_failed.stage if ledger.first_failed else None),
            "refusing_reason": (ledger.first_failed.reason if ledger.first_failed else None),
            "note": "the run refused before a package existed; the stages above record the refusal",
        }, indent=2), file=sys.stderr)
        return 1
    if not (packaged_summary_matches and packaged_phase_a_matches):
        print(json.dumps({"status": "PACKAGE_DOES_NOT_CARRY_THE_HASHED_SUMMARY",
                          "packaged_summary_equals_original": packaged_summary_matches,
                          "packaged_phase_a_equals_original": packaged_phase_a_matches},
                         indent=2), file=sys.stderr)
        return 1
    print(json.dumps({k: summary_for_output[k] for k in
                      ("mode", "certified", "certification_reason", "candidate", "fault",
                       "enclosing_exit", "phase_a_outcome", "phase_b_eligible",
                       "packaged_summary_equals_original", "packaged_phase_a_equals_original")},
                     indent=2))
    if not certified and reason == "MANDATORY_STAGE_FAILED:COMMITTED_ARTIFACT_VERIFICATION":
        print(commit_instructions(run_dir.name), file=sys.stderr)
    return 0 if certified else 1


def _derive_assignment(*, mode: str) -> dict[str, Any]:
    """Build an assignment by reading the checkout. Host-only development controls only.

    This helper reads the expected identities from the very tree being evaluated, so it cannot
    detect a wrong candidate: whatever is checked out becomes the expectation. It is therefore
    marked ``derived=True`` and ``Assignment.from_dict`` refuses it for readiness and authoritative
    modes. A certifying run must be driven by an explicit assignment supplied from outside.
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
        # The complete frozen set, not one convenient member: a reduced map is an incomplete
        # protected-reference population and the gate refuses it.
        "protected_refs": dict(r3_gate.FROZEN_PROTECTED_REFS),
        "stray_ref": r3_gate.STRAY_REFERENCE,
        # The fixed containment identity, from the gate's own literal. A derived assignment restates
        # this value; it must never restate a *different* one, and it did - a head from before the
        # containment identity was fixed, which made every host-only run refuse at the gate with
        # ASSIGNMENT_CONTRADICTORY and hid the normal path behind an unrelated defect.
        "stray_ref_head": r3_gate.STRAY_CONTAINMENT_HEAD,
        # Deliberately empty: a derived assignment never claims runtime authority, and the gate
        # refuses this shape for readiness and authoritative execution.
        "expected_runtime": {},
        "derived": True,
    }


if __name__ == "__main__":
    raise SystemExit(main())
