#!/usr/bin/env python3
"""Execute the GC-G03-S02 native qualification and write its record beside CP01's.

    python -B scripts/g03/run_s02_qualification.py [--evidence DIR]

This runs the eight required suites in *this* interpreter, executes the approved package in a
throwaway allocation with a full operation census, reconciles declared/observed/delegated
operations against CP01's observed set, and writes
``A06_NATIVE_QUALIFICATION_CP02.json`` plus per-suite JUnit under ``junit_s02/``.

It never touches ``A06_NATIVE_QUALIFICATION.json``; it *reads* it, records its digest, and fails
the qualification if that digest is not the published one.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)

from services.g03.qualification_cp02 import qualify_cp02  # noqa: E402

DEFAULT_EVIDENCE = os.path.join(ROOT, "docs", "M3", "central_integration", "evidence", "g03")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", default=DEFAULT_EVIDENCE)
    parser.add_argument("--allow-findings", action="store_true",
                        help="write the record even when the qualification does not hold")
    arguments = parser.parse_args()
    record = qualify_cp02(ROOT, arguments.evidence, strict=not arguments.allow_findings)
    summary = {
        "verdict": record["verdict"],
        "findings": record["findings"],
        "approved_model_executed": record["approved_model_executed"],
        "execution_class": record["execution_class"],
        "required_tests": record["totals"]["required_tests"],
        "compatibility_tests": record["totals"]["compatibility_tests"],
        "record": os.path.relpath(record["record_path"], ROOT),
        "record_sha256": record["record_sha256"],
    }
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if record["verdict"] == "A06_NATIVE_QUALIFIED_CP02" else 1


if __name__ == "__main__":
    raise SystemExit(main())
