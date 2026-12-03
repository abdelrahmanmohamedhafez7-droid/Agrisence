#!/usr/bin/env python3
"""Execute every declared causal failure control as a real bounded run and record the observation.

Every row here is produced by actually running the runner with an injected fault and reading the
resulting ledger. Nothing is synthesised: if a fault does not produce a distinct, causally correct
failure, that is reported as a defect rather than smoothed over.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

A7 = Path(__file__).resolve()
HARNESS = A7.parent
A7_ROOT = HARNESS.parent
EVIDENCE = A7_ROOT / "development" / "r3_r1_connected_runner_correction" / "causal_failure_controls"
TOOLCHAIN = Path(os.environ["A7_TOOLCHAIN_ROOT"])
#: Explicit, candidate-bound assignment. Required: a readiness run may not authorize itself.
ASSIGNMENT = Path(os.environ.get("A7_R3_ASSIGNMENT", ""))

sys.path.insert(0, str(HARNESS))
from a7h import r3_runner  # noqa: E402


def run_fault(fault: str, *, mode: str = "readiness") -> dict:
    """Run one injected fault and return the observed outcome."""
    run_root = Path(tempfile.mkdtemp(prefix="a7cp01-run.", dir="/tmp"))
    run_root.chmod(0o700)
    # Readiness may not be driven by an assignment derived from the checkout under evaluation, so
    # the driver passes the explicit candidate-bound assignment it is itself running under. The
    # candidate fields stay pinned to that candidate; only the run root and the injected fault move.
    #
    # The copy lives in its own directory outside the run root: the runner requires the run root to
    # be empty and never overwrites existing data.
    if not ASSIGNMENT.is_file():
        raise SystemExit(
            "REFUSED: A7_R3_ASSIGNMENT must name the explicit candidate-bound assignment; a "
            "readiness run may not authorize itself")
    spec_dir = Path(tempfile.mkdtemp(prefix="a7cp01-assignment.", dir="/tmp"))
    spec = spec_dir / "assignment.json"
    assignment = json.loads(ASSIGNMENT.read_text(encoding="utf-8"))
    assignment["mode"] = mode
    spec.write_text(json.dumps(assignment, indent=2) + "\n", encoding="utf-8")
    env = dict(os.environ)
    env.update({
        "A7_RUN_ROOT": str(run_root),
        "A7_TOOLCHAIN_ROOT": str(TOOLCHAIN),
        "A7_PYLIB": str(TOOLCHAIN / "pylib"),
        "A7_PORT_BASE": "19950",
        "PYTHONPATH": f"{HARNESS}{os.pathsep}{TOOLCHAIN / 'pylib'}",
        "A7_R3_FAULT": fault,
    })
    proc = subprocess.run(["bash", str(HARNESS / "run_a7_r3.sh"), f"--{mode}", str(spec)],
                          capture_output=True, text=True, env=env, timeout=1800)
    record = {"fault": fault, "mode": mode, "enclosing_exit": proc.returncode,
              "run_root": run_root.name, "stderr": (proc.stderr or "").strip()[:400]}
    summary = run_root / "run_summary.json"
    if summary.is_file():
        data = json.loads(summary.read_text())
        record["certified"] = data.get("certified")
        record["certification_reason"] = data.get("certification_reason")
        record["stages"] = {o["stage"]: {"exit": o["exit_code"], "ok": o["ok"],
                                         "reason": o["reason"]}
                            for o in data["ledger"]["outcomes"]}
        record["failed_stages"] = [o["stage"] for o in data["ledger"]["outcomes"]
                                   if not o["ok"]]
        record["producer_invocations"] = (data.get("summary") or {}).get("producer_execution")
    else:
        record["certified"] = None
        record["note"] = "run produced no summary"
    codes = sorted({s["reason"] for s in record.get("stages", {}).values()
                    if not s["ok"]})
    record["observed_reason_codes"] = codes
    record["refused"] = proc.returncode != 0
    return record


def main() -> int:
    faults = [f for f in sorted(r3_runner.FAULTS) if f != "NONE"]
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    results = []
    for fault in faults:
        rec = run_fault(fault)
        results.append(rec)
        print(f"ran {fault:44s} exit={rec['enclosing_exit']} "
              f"{rec['observed_reason_codes']}", flush=True)
    # The baseline: no fault, must certify-clean apart from the uncommitted-artifact end state.
    baseline = run_fault("NONE")
    # Causality is judged *against the baseline*, not against "did it exit nonzero". Every bounded
    # run ends nonzero at the committed-artifact gate simply because its evidence is not committed
    # yet, so "nonzero exit" alone would mark an ineffective fault as causal. A fault counts only
    # if the ledger it produces differs from the no-fault ledger.
    # A row that never produced a ledger cannot be judged. Reporting "causal" from a missing ledger
    # would be inventing the observation, so it is recorded as a defect in its own right.
    unproduced = [r["fault"] for r in results if "failed_stages" not in r]
    for rec in results:
        if "failed_stages" not in rec:
            rec["defect"] = ("no ledger was produced, so this fault was never judged: "
                             f"{rec.get('note') or rec.get('stderr') or 'no summary'}")
    if "failed_stages" not in baseline:
        # A baseline that produced no ledger cannot judge causality at all. Crashing with a KeyError
        # would report the driver's own defect instead of refusing the matrix.
        print(json.dumps({"baseline": baseline}, indent=2)[:4000], file=sys.stderr)
        print("CAUSAL_CONTROL_BASELINE_MISSING: the no-fault baseline produced no ledger, so no "
              "fault can be judged causal against it", file=sys.stderr)
        return 1
    base_stages = baseline["failed_stages"]
    base_codes = baseline["observed_reason_codes"]
    #: Unhandled exceptions are not controls. A fault that surfaces as a raw exception means the
    #: injection point is broken, and reporting it as "causal" would launder a defect into evidence.
    CRASH_MARKERS = {"TypeError", "KeyError", "AttributeError", "ValueError", "NameError",
                     "UnboundLocalError", "IndexError", "RuntimeError", "ZeroDivisionError"}
    for rec in results:
        differs = (rec["failed_stages"] != base_stages
                   or rec["observed_reason_codes"] != base_codes)
        rec["differs_from_baseline"] = differs
        crashes = [c for c in rec["observed_reason_codes"] if c in CRASH_MARKERS]
        rec["unhandled_exception"] = crashes
        # The failure must land on the stage that declares ownership of the property, otherwise the
        # control is exercising something other than what it claims to control.
        declared = r3_runner.DOWNSTREAM_OF.get(rec["fault"], ())
        rec["declared_stage"] = list(declared)
        rec["failed_on_declared_stage"] = bool(declared) and set(declared) & set(rec["failed_stages"]) != set()
        if declared and not rec["failed_on_declared_stage"]:
            rec["defect"] = (f"failed on {rec['failed_stages']}, but the fault declares ownership of "
                             f"{list(declared)}")
        rec["causal"] = bool(rec["refused"] and rec.get("certified") is False and differs
                             and not crashes and rec["failed_on_declared_stage"])
        if not differs:
            rec["defect"] = ("injected fault produced the same ledger as no fault: the injection "
                             "point does not exist or is not consulted")
        elif crashes:
            rec["defect"] = f"fault surfaced as an unhandled exception: {crashes}"
    (EVIDENCE / "causal_failure_controls.json").write_text(
        json.dumps({
            "mode": "readiness",
            "fault_count": len(faults),
            "causal_count": sum(1 for r in results if r["causal"]),
            "faults": results,
            "baseline_no_fault": baseline,
            "note": (
                "Each row is one real bounded run with one injected fault. The baseline row "
                "establishes that the same pipeline, without an injected fault, reaches the "
                "committed-artifact gate instead of failing earlier."
            ),
        }, indent=2) + "\n", encoding="utf-8")
    causal_count = sum(1 for r in results if r["causal"])
    print(f"\ncausal {causal_count}/{len(faults)}; "
          f"baseline failed stages={baseline['failed_stages']}")

    # The driver's own process must fail when a mandatory causal control fails. Returning 0 while
    # printing a partial count made a failed causal matrix indistinguishable from a clean run to
    # every caller that only reads the exit status, including the enclosing readiness process.
    missing = [r["fault"] for r in results if not r["causal"]]
    defects = {r["fault"]: r["defect"] for r in results if r.get("defect")}
    baseline_ok = bool(baseline.get("differs_from_faults", True))
    summary = {
        "causal_count": causal_count,
        "fault_count": len(faults),
        "non_causal_faults": missing,
        "unjudged_faults": unproduced,
        "defects": defects,
        "baseline_failed_stages": baseline["failed_stages"],
        "enclosing_exit": 0 if (causal_count == len(faults) and not defects) else 1,
    }
    (EVIDENCE / "causal_driver_exit.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    if causal_count != len(faults) or defects or unproduced:
        print(json.dumps(summary, indent=2))
        print("CAUSAL_CONTROL_MATRIX_INCOMPLETE: a mandatory causal control did not behave "
              "causally", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
