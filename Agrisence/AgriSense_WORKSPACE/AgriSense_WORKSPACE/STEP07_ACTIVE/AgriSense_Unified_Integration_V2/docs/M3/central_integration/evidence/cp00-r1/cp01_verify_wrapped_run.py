#!/usr/bin/env python3
"""PROPOSED CP01 helper: validate A3 wrapper final state and JUnit counts.

Parses evidence only.  No application import, inference, SQLite open, test
collection, or database mutation.  Not executed during CP00.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET


EXPECTED_SAFETY = {
    "gate": "PASS",
    "tripwire": "EMPTY",
    "startup": "PASS",
    "launch": "SUPPRESSED_OK",
}
EXPECTED_PTH = "2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--central-root", required=True, type=Path)
    parser.add_argument("--label", required=True)
    parser.add_argument("--mode", choices=("pytest", "script"), required=True)
    parser.add_argument("--junit", type=Path)
    parser.add_argument("--expected-collected", type=int)
    parser.add_argument("--expected-passed", type=int)
    parser.add_argument("--expected-failed", type=int, default=0)
    parser.add_argument("--expected-errors", type=int, default=0)
    parser.add_argument("--expected-skipped", type=int, default=0)
    parser.add_argument("--allow-known-ultralytics-skip", action="store_true")
    args = parser.parse_args()

    failures: list[str] = []
    wrapper = None
    for line in reversed(args.log.read_text(encoding="utf-8", errors="replace").splitlines()):
        try:
            candidate = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(candidate, dict) and "A3_WRAPPER_FINAL" in candidate:
            wrapper = candidate
            break
    if wrapper is None:
        failures.append("A3_WRAPPER_FINAL record missing")
        wrapper = {}

    if wrapper.get("A3_WRAPPER_FINAL") != "PASS":
        failures.append("wrapper final verdict is not PASS")
    if wrapper.get("child_status") != 0 or wrapper.get("overall_status") != 0:
        failures.append("child or enclosing exit is nonzero")
    if wrapper.get("post_state_status") != "PASS":
        failures.append("mandatory post-state is not PASS")
    if wrapper.get("label") != args.label or wrapper.get("mode") != args.mode:
        failures.append("wrapper label/mode mismatch")
    detail = wrapper.get("post_state_detail") or {}
    if detail.get("gate_pass") is not True:
        failures.append("pre-import database gate did not pass")
    if detail.get("tripwire_hits") != []:
        failures.append("pre-gate application import tripwire is nonempty")
    if detail.get("mandatory_safety") != EXPECTED_SAFETY:
        failures.append("pytest/script mandatory safety block mismatch")
    if args.mode == "pytest" and detail.get("pytest_exitstatus") != 0:
        failures.append("pytest exitstatus in post-state is nonzero")

    central_root = args.central_root.resolve()
    assigned = Path(wrapper.get("assigned_dir", "/missing"))
    db_path = Path(wrapper.get("db_path", "/missing"))
    if assigned.parent != central_root / "db-assignments" or assigned.name.startswith("controls"):
        failures.append("assignment is not a direct central private-root child")
    if db_path != assigned / "state.sqlite3":
        failures.append("database path is not the assigned state.sqlite3")
    attestation = detail.get("attestation") or {}
    expected_db = str(db_path)
    if attestation.get("matches") is not True:
        failures.append("actual child attestation does not agree")
    for field in ("env_db_path", "app_db_path", "store_db_path", "pragma_main"):
        if attestation.get(field) != expected_db:
            failures.append(f"child {field} differs from assigned database")
    rows = attestation.get("pragma_database_list")
    if rows != [[0, "main", expected_db]]:
        failures.append("PRAGMA database_list is not exactly the assigned main database")

    startup = detail.get("startup") or {}
    if startup.get("version") != "3.12.12":
        failures.append("child interpreter is not CPython 3.12.12")
    if startup.get("app_modules_imported_before_gate") != []:
        failures.append("application modules imported before the gate")
    if startup.get("user_site_enabled") is not False:
        failures.append("user site is not disabled")
    if startup.get("sitecustomize_loaded") is not False or startup.get("usercustomize_loaded") is not False:
        failures.append("startup customization was loaded")
    if startup.get("pth_verified", {}).get("distutils-precedence.pth") != EXPECTED_PTH:
        failures.append("pinned .pth byte identity mismatch")

    counts = None
    skip_identities: list[dict] = []
    if args.junit is not None:
        cases = list(ET.parse(args.junit).getroot().iter("testcase"))
        failed = [case for case in cases if case.find("failure") is not None]
        errors = [case for case in cases if case.find("error") is not None]
        skipped = [case for case in cases if case.find("skipped") is not None]
        counts = {
            "collected": len(cases),
            "passed": len(cases) - len(failed) - len(errors) - len(skipped),
            "failed": len(failed),
            "errors": len(errors),
            "skipped": len(skipped),
        }
        expected = {
            "collected": args.expected_collected,
            "passed": args.expected_passed,
            "failed": args.expected_failed,
            "errors": args.expected_errors,
            "skipped": args.expected_skipped,
        }
        if counts != expected:
            failures.append("JUnit count mismatch: " + json.dumps({"actual": counts, "expected": expected}, sort_keys=True))
        for case in skipped:
            node = case.find("skipped")
            skip_identities.append({
                "classname": case.get("classname"),
                "name": case.get("name"),
                "message": node.get("message") if node is not None else None,
            })
        if args.allow_known_ultralytics_skip:
            expected_skip = [{
                "classname": "tests_disease.test_integration_contracts",
                "name": "test_missing_ultralytics_never_silent_classifier_fallback",
                "message": "Ultralytics installed; test the full cucumber model separately",
            }]
            if skip_identities != expected_skip:
                failures.append("skip is not the sole known conditional Ultralytics skip")
        elif skipped:
            failures.append("unexpected skipped proof/test cases")

    result = {
        "CP01_WRAPPED_RUN": "PASS" if not failures else "FAIL",
        "label": args.label,
        "mode": args.mode,
        "run_id": wrapper.get("run_id"),
        "assigned_dir": wrapper.get("assigned_dir"),
        "db_path": wrapper.get("db_path"),
        "child_status": wrapper.get("child_status"),
        "overall_status": wrapper.get("overall_status"),
        "post_state_status": wrapper.get("post_state_status"),
        "mandatory_safety": detail.get("mandatory_safety"),
        "attestation": attestation,
        "junit_counts": counts,
        "skip_identities": skip_identities,
        "failures": failures,
    }
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
