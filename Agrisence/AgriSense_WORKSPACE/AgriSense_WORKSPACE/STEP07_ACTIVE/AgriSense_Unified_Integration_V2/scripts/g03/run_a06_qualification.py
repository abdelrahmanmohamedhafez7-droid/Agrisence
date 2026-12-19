#!/usr/bin/env python3
"""Run the G03 A06 native qualification and write its evidence record.

    python -B scripts/g03/run_a06_qualification.py [--evidence DIR] [--repo-root DIR]

The record is written to ``docs/M3/central_integration/evidence/g03`` by default, next to the
JUnit XML of every suite it ran, so a reader can re-derive each count from the same artifacts.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.dirname(os.path.dirname(HERE))
DEFAULT_EVIDENCE = os.path.join(DEFAULT_ROOT, "docs", "M3", "central_integration", "evidence",
                                "g03")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", default=DEFAULT_ROOT)
    parser.add_argument("--evidence", default=DEFAULT_EVIDENCE)
    parser.add_argument("--allow-findings", action="store_true",
                        help="write the record even when it does not qualify")
    args = parser.parse_args(argv)

    sys.path.insert(0, args.repo_root)
    from services.g03.qualification import qualify

    record = qualify(args.repo_root, args.evidence, strict=not args.allow_findings)
    print(json.dumps({"verdict": record["verdict"], "totals": record["totals"],
                      "findings": record["findings"],
                      "record_sha256": record["record_sha256"]}, indent=2))
    return 0 if record["verdict"] == "A06_NATIVE_QUALIFIED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
