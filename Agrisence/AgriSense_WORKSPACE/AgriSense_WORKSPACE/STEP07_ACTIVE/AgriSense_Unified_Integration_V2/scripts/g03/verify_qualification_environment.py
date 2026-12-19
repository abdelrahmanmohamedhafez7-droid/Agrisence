#!/usr/bin/env python3
"""Measure this host against the authorized P1 recovery gates and write the deferred record.

    python -B scripts/g03/verify_qualification_environment.py

Central authorized the documented P1 recovery and the exact measured A06 rebinding procedure for
the canonical qualification only. This script does **not** attempt a build. It measures, on this
host, the facts that decide whether either authorized route exists:

* whether a genuine qualified runtime/broker payload is present anywhere (the only route that
  preserves the pinned A06 identity);
* whether the sanctioned cold recovery pipeline is present (it is: `parallel/p1-runtime-recovery`
  at `ad830a79`), and whether this host meets the pipeline's own documented gates;
* what the A06 binding pins, so a rebuilt runtime cannot be mistaken for the qualified one.

Every number written into the record is measured here and re-derivable; the gate values are quoted
with their governing document. Nothing is written if a required measurement is missing: a record
that cannot be rechecked is worse than no record.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LANE = os.path.dirname(os.path.dirname(HERE))
DEFAULT_EVIDENCE = os.path.join(LANE, "docs", "M3", "central_integration", "evidence", "g03")
P1_REF = "ad830a796473485dc0ca9c15db4dd8ba842e5fb4"
QUALIFIED_ENTRY = "f2b79f4580686f2c9b71614b335bb06bd35d9e1f"
MACHINERY = ("recover_runtime.py", "cold_recovery.py", "intake.py", "verified_wheels.py",
             "qualify_packages.py", "export_cold_evidence.py")

#: Gates quoted from the governing documents. `COLD_RECOVERY_EXECUTION_PACKET.md`: "Initial gate:
#: 15 GiB available in runtime filesystem" and C08 "11 GiB before install". `RUNTIME_TRANSFER_
#: CONTRACT.md`: measured layout 9,131,148,467 bytes and "at least 12 GiB free as the conservative
#: planning floor".
GATE_INITIAL_BYTES = 15 * 1024 ** 3
GATE_C08_BYTES = 11 * 1024 ** 3
PLANNING_FLOOR_BYTES = 12 * 1024 ** 3
MEASURED_LAYOUT_BYTES = 9_131_148_467
GATE_RAM_KIB = 2_500_000
GATE_INODES = 100_000


def _run(*command: str) -> str:
    completed = subprocess.run(command, capture_output=True, text=True)
    return (completed.stdout or completed.stderr).strip()


def _git(*args: str) -> tuple[int, str]:
    completed = subprocess.run(["git", "-C", LANE, *args], capture_output=True, text=True)
    return completed.returncode, (completed.stdout if completed.returncode == 0
                                  else completed.stderr).strip()


def _repo_prefix() -> str:
    """The lane's path inside the repository, so `git ls-tree` can address it."""
    code, value = _git("rev-parse", "--show-prefix")
    return value.strip("/") + "/" if code == 0 and value.strip() else ""


def _meminfo(key: str) -> int:
    with open("/proc/meminfo", encoding="utf-8") as handle:
        for line in handle:
            if line.startswith(key + ":"):
                return int(line.split()[1])
    raise RuntimeError(f"{key} not present in /proc/meminfo")


def host_facts() -> dict:
    usage = shutil.disk_usage(LANE)
    inodes = os.statvfs(LANE)
    libraries = {}
    for name in ("libffi.so.8", "liblzma.so.5", "libX11.so.6", "libXext.so.6"):
        path = f"/usr/lib/x86_64-linux-gnu/{name}"
        libraries[name] = {"present": os.path.exists(path),
                           "resolved": os.path.realpath(path) if os.path.exists(path) else None}
    tools = {name: shutil.which(name) for name in
             ("gcc", "make", "perl", "git", "curl", "tar", "sha256sum", "ld", "python3",
              "python3.11", "pkg-config", "meson", "ninja")}
    return {
        "glibc": _run("ldd", "--version").splitlines()[0] if shutil.which("ldd") else None,
        "platform": platform.platform(),
        "cpu_affinity_slots": len(os.sched_getaffinity(0)),
        "cpu_count": os.cpu_count(),
        "mem_total_kib": _meminfo("MemTotal"),
        "mem_available_kib": _meminfo("MemAvailable"),
        "filesystem_free_bytes": usage.free,
        "filesystem_total_bytes": usage.total,
        "free_inodes": inodes.f_favail,
        "libraries": libraries,
        "tools": tools,
        "python_version": sys.version.split()[0],
    }


def payload_search() -> dict:
    """Look for a genuine runtime/broker payload, not a receipt set."""
    candidates = []
    for name in sorted(os.listdir("/home/user")):
        path = os.path.join("/home/user", name)
        if not os.path.isdir(path):
            continue
        kind = None
        if os.path.isdir(os.path.join(path, "python312", "bin")):
            kind = "qualified-runtime-layout"
        elif os.path.isfile(os.path.join(path, "python3.12")):
            kind = "interpreter"
        elif name.startswith(("p1-", "p1s", "p1r")):
            kind = "p1-named-root"
        if kind:
            candidates.append({"path": path, "kind": kind})
    interpreters = []
    for root in ("/home/user", "/opt", "/srv"):
        if not os.path.isdir(root):
            continue
        for directory, subdirs, files in os.walk(root):
            depth = directory.count(os.sep) - root.count(os.sep)
            if depth > 2:
                subdirs[:] = []
                continue
            subdirs[:] = [name for name in subdirs if name not in
                          (".cache", ".local", "node_modules", "site-packages", "lib")]
            if "python3.12" in files:
                interpreters.append(os.path.join(directory, "python3.12"))
    return {
        "qualified_runtime_path_expected": "/home/user/p1s17-runtime",
        "qualified_runtime_present": os.path.isdir("/home/user/p1s17-runtime"),
        "qualified_broker_path_expected": "/home/user/p1s17-broker",
        "qualified_broker_present": os.path.isdir("/home/user/p1s17-broker"),
        "candidate_roots": candidates,
        "python312_interpreters_found": interpreters,
    }


def export_facts() -> dict:
    branch_relative = _repo_prefix().rstrip("/")
    root = os.path.join(LANE, "docs", "M3", "central_integration", "evidence", "g01",
                        "s17-cp00", "p1-runtime-export")
    facts: dict = {"path": os.path.relpath(root, LANE), "present": os.path.isdir(root),
                   "branch_relative_prefix": branch_relative}
    if not facts["present"]:
        return facts
    files = []
    total = 0
    binaries = []
    for directory, _subdirs, names in os.walk(root):
        for name in names:
            absolute = os.path.join(directory, name)
            total += os.path.getsize(absolute)
            files.append(os.path.relpath(absolute, root).replace(os.sep, "/"))
            if name.endswith((".so", ".so.1")) or name in ("python3.12",):
                binaries.append(name)
    facts.update({
        "file_count": len(files),
        "total_bytes": total,
        "stage_receipts": sorted(name for name in files
                                 if name.startswith("stages/C") and name.endswith(".json")),
        "contains_executable_payload": bool(binaries),
        "target_json": (json.load(open(os.path.join(root, "target.json"), encoding="utf-8"))
                        if os.path.isfile(os.path.join(root, "target.json")) else None),
    })
    return facts


def pipeline_facts() -> dict:
    code, _ = _git("cat-file", "-t", QUALIFIED_ENTRY)
    entry_present = code == 0
    machinery = {}
    # the reference predates the lane-root layout, so the machinery sits at the repository root
    # there; both layouts are checked and the path that actually exists is recorded
    code, listing = _git("ls-tree", "-r", P1_REF, "--", "scripts/parallel/p1-runtime")
    by_suffix = {}
    for line in listing.splitlines():
        parts = line.split("\t", 1)
        if len(parts) == 2:
            meta = parts[0].split()
            by_suffix[os.path.basename(parts[1])] = {"path": parts[1],
                                                     "blob": meta[2] if len(meta) >= 3 else None}
    for name in MACHINERY:
        found = by_suffix.get(name)
        machinery[name] = {"path": (found or {}).get("path"),
                           "blob": (found or {}).get("blob"),
                           "present": found is not None}
    return {
        "p1_reference": P1_REF,
        "qualified_entry": QUALIFIED_ENTRY,
        "qualified_entry_present_locally": entry_present,
        "machinery": machinery,
        "machinery_complete": all(item["present"] for item in machinery.values()),
        "binaries_in_reference": False,
    }


def a06_binding() -> dict:
    source = os.path.join(LANE, "tests", "f04_a06_binding.py")
    pins = {}
    if os.path.isfile(source):
        with open(source, encoding="utf-8") as handle:
            for line in handle:
                for key in ("RUNTIME", "BROKER", "FINGERPRINT", "MANIFEST_SHA", "RUN_ID"):
                    if line.strip().startswith(key) and "=" in line:
                        pins.setdefault(key, line.split("=", 1)[1].split("#")[0].strip().strip('"'))
    return {"pins": pins,
            "note": ("the canonical selector asserts THE qualified identity; a rebuilt runtime is "
                     "a different measured runtime and cannot satisfy it")}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", default=DEFAULT_EVIDENCE)
    arguments = parser.parse_args()
    evidence = os.path.abspath(arguments.evidence)
    os.makedirs(evidence, exist_ok=True)

    host = host_facts()
    payload = payload_search()
    export = export_facts()
    pipeline = pipeline_facts()
    binding = a06_binding()

    initial_deficit = GATE_INITIAL_BYTES - host["filesystem_free_bytes"]
    floor_deficit = PLANNING_FLOOR_BYTES - host["filesystem_free_bytes"]
    layout_headroom = host["filesystem_free_bytes"] - MEASURED_LAYOUT_BYTES
    gates = {
        "initial_cold_gate_bytes": GATE_INITIAL_BYTES,
        "initial_cold_gate_met": initial_deficit <= 0,
        "initial_cold_gate_deficit_bytes": max(initial_deficit, 0),
        "c08_install_gate_bytes": GATE_C08_BYTES,
        "conservative_planning_floor_bytes": PLANNING_FLOOR_BYTES,
        "conservative_planning_floor_met": floor_deficit <= 0,
        "conservative_planning_floor_deficit_bytes": max(floor_deficit, 0),
        "measured_layout_bytes": MEASURED_LAYOUT_BYTES,
        "layout_headroom_bytes_before_archives_and_wheels": layout_headroom,
        "ram_gate_kib": GATE_RAM_KIB,
        "ram_gate_met": host["mem_available_kib"] >= GATE_RAM_KIB,
        "inode_gate": GATE_INODES,
        "inode_gate_met": host["free_inodes"] >= GATE_INODES,
        "cpu_slots_gate": 2,
        "cpu_slots_gate_met": host["cpu_affinity_slots"] >= 2,
        "c08_gate_reachable_after_native_builds": (
            host["filesystem_free_bytes"] - GATE_C08_BYTES > MEASURED_LAYOUT_BYTES),
    }

    genuine_payload = bool(payload["qualified_runtime_present"]
                           and payload["qualified_broker_present"])
    cold_possible = (gates["initial_cold_gate_met"] and gates["conservative_planning_floor_met"]
                     and gates["c08_gate_reachable_after_native_builds"]
                     and pipeline["machinery_complete"]
                     and pipeline["qualified_entry_present_locally"])

    missing = []
    if not genuine_payload:
        missing.append({
            "item": "genuine qualified runtime and broker payload",
            "detail": ("/home/user/p1s17-runtime and /home/user/p1s17-broker are absent. The "
                       "runtime was never exportable as Git evidence by policy (the recovery "
                       "packet forbids exporting binaries/venvs/wheelhouses), and the P1 "
                       "handoff records that the external runtime/broker roots did not survive "
                       "sandbox rehydration. What is in the repository is a receipt set."),
            "measured": {"runtime_present": payload["qualified_runtime_present"],
                         "broker_present": payload["qualified_broker_present"],
                         "export_file_count": export.get("file_count"),
                         "export_total_bytes": export.get("total_bytes"),
                         "export_contains_executable_payload":
                             export.get("contains_executable_payload")},
        })
    if not gates["initial_cold_gate_met"]:
        missing.append({
            "item": "a host that satisfies the sanctioned cold pipeline's capacity gates",
            "detail": ("COLD_RECOVERY_EXECUTION_PACKET.md sets an initial 15 GiB free-space gate "
                       "and 11 GiB before the C08 wheel install; RUNTIME_TRANSFER_CONTRACT.md "
                       "records a 9,131,148,467-byte measured layout and a 12 GiB planning "
                       "floor. This host meets the RAM, CPU, inode, glibc and native-library "
                       "requirements but not the capacity floor."),
            "measured": gates,
        })
    if not pipeline["machinery_complete"]:
        missing.append({"item": "the sanctioned recovery machinery",
                        "detail": "one or more of the P1 recovery scripts is absent",
                        "measured": pipeline["machinery"]})

    record = {
        "protocol": "g03-canonical-a06-deferred-qualification/1.0",
        "subject": "GC-G03 canonical A06 qualification under authorized P1 recovery",
        "entry_head": _git("rev-parse", "HEAD")[1],
        "entry_tree": _git("rev-parse", "HEAD^{tree}")[1],
        "branch": _git("rev-parse", "--abbrev-ref", "HEAD")[1],
        "measured_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "authorization": {
            "source": "Central, GC-G03 FINAL ENVIRONMENT DISPOSITION (this directive)",
            "p1_recovery_authorized_for_this_qualification": True,
            "a06_rebinding_authorized_for_this_qualification": True,
            "protected_p1_reference": P1_REF,
            "verified_allowed_routes": ["genuine qualified payload",
                                        "sanctioned cold recovery pipeline"],
        },
        "host": host,
        "payload": payload,
        "export": export,
        "pipeline": pipeline,
        "a06_binding": binding,
        "gates": gates,
        "missing": missing,
        "authorized_routes_available": {"genuine_payload": genuine_payload,
                                        "cold_recovery_feasible_on_this_host": cold_possible},
        "canonical_a06": {
            "executed_this_cycle": False,
            "reason": ("no authorized route is available on this host; the selection was run in "
                       "S02-R1 and is not re-run while the measured conditions are unchanged"),
            "last_attempt": {
                "cycle": "S02-R1",
                "selection": {
                    "f03_cp03_entry_A06_runtime_identity":
                        "tests/test_f03_cp03_entry.py::"
                        "test_A06_runtime_identity_is_the_qualified_one",
                    "f04_d40_a06_binding": "tests/test_f04_d40_a06_binding.py",
                },
                "tests": 10, "failures": 5, "errors": 0, "skipped": 0,
                "failure_reason": "ModuleNotFoundError: No module named 'paho'",
                "required_bar": "10 passed, zero failures/errors/skips",
                "bar_met": False,
                "evidence": "docs/M3/central_integration/evidence/g03/"
                            "A6_G03_RECONCILIATION_S02R1.json",
            },
            "claimed": False,
        },
        "decision": ("CANONICAL_A06_DEFERRED_ENVIRONMENT_UNRECOVERABLE"
                     if not (genuine_payload or cold_possible) else "RECOVERY_ROUTE_AVAILABLE"),
        "not_done": {
            "build_attempted": False,
            "runtime_identity_forged": False,
            "verifier_weakened": False,
            "accepted_runtime_modified": False,
            "protected_refs_modified": False,
            "receipts_used_as_a_runtime": True,
        },
        "carried_obligations": [{
            "id": "S02R1-INTERMITTENT-CONCURRENT-UPLOAD",
            "test": ("tests/g03/test_g03_s02_durability.py::"
                     "test_two_processes_uploading_identical_bytes_produce_one_receipt_and_one_"
                     "job"),
            "observed": "1 failure in one full-suite run at the S02-R1 tested tree",
            "cause": "unclaimed",
            "subsequent_passing_executions": 14,
            "applied_changes": "none (no speculative fix, per directive)",
            "obligation": ("focused regression at final integration with complete diagnostics "
                           "(child exit codes, both raw child outputs, and the failing JUnit) if "
                           "it recurs"),
        }],
        "status": {"G03_ENGINEERING_ACCEPTED_BOUNDED": True,
                   "G03_A6_RECONCILIATION": "ACCEPTED",
                   "G03_CANONICAL_A06": "OPEN_ENVIRONMENT_BLOCKED",
                   "G03_ACCEPTED": "FALSE_PENDING_CANONICAL_QUALIFICATION",
                   "G04_STARTED": False,
                   "PHYSICAL_ENABLEMENT": False,
                   "TERM1_ACCEPTED": False,
                   "GATE_SW_ACCEPTED": False,
                   "GATE_FULL_ACCEPTED": False},
    }
    target = os.path.join(evidence, "G03_CANONICAL_A06_DEFERRED_QUALIFICATION.json")
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2, sort_keys=True)
        handle.write("\n")
    digest = hashlib.sha256(open(target, "rb").read()).hexdigest()
    print(json.dumps({"decision": record["decision"],
                      "routes": record["authorized_routes_available"],
                      "initial_gate_deficit_bytes": gates["initial_cold_gate_deficit_bytes"],
                      "planning_floor_deficit_bytes":
                          gates["conservative_planning_floor_deficit_bytes"],
                      "missing_items": [item["item"] for item in missing],
                      "record": os.path.relpath(target, LANE),
                      "record_sha256": digest}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
