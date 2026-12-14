#!/usr/bin/env python3
"""Execute the CP03 synthetic rehearsal controls and emit a JUnit report."""
from __future__ import annotations

import argparse
import sys
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--junit", type=Path, required=True)
    args = parser.parse_args(argv)
    project = args.project_root.resolve(strict=True)
    tests_path = project / "tests/parallel/p8_release_preparation"
    sys.path.insert(0, str(project))
    sys.path.insert(0, str(tests_path))
    suite = unittest.defaultTestLoader.discover(str(tests_path), pattern="test_cp03_synthetic.py",
                                               top_level_dir=str(tests_path))
    tests = list(flatten(suite))
    if not tests:
        print("ERROR: zero CP03 synthetic controls collected", file=sys.stderr)
        return 2
    print("COLLECTED_NODE_IDS_BEGIN")
    for test in tests:
        print(test.id())
    print("COLLECTED_NODE_IDS_END")
    started = time.monotonic()
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    elapsed = time.monotonic() - started
    failures = dict(result.failures)
    errors = dict(result.errors)
    skipped = dict(result.skipped)
    xml_root = ET.Element("testsuites")
    group = ET.SubElement(xml_root, "testsuite", {"name": "p8_cp03_synthetic_rehearsal",
        "tests": str(len(tests)), "failures": str(len(failures)), "errors": str(len(errors)),
        "skipped": str(len(skipped)), "time": f"{elapsed:.6f}"})
    for test in tests:
        case = ET.SubElement(group, "testcase", {"classname": test.__class__.__module__ + "." + test.__class__.__name__,
                                                   "name": test.id(), "time": "0"})
        if test in failures:
            ET.SubElement(case, "failure", {"message": "assertion failure"}).text = failures[test]
        elif test in errors:
            ET.SubElement(case, "error", {"message": "test error"}).text = errors[test]
        elif test in skipped:
            ET.SubElement(case, "skipped", {"message": skipped[test]})
    args.junit.parent.mkdir(parents=True, exist_ok=True)
    ET.indent(xml_root, space="  ")
    ET.ElementTree(xml_root).write(args.junit, encoding="utf-8", xml_declaration=True)
    passed = result.testsRun - len(failures) - len(errors) - len(skipped)
    print(f"JUNIT_XML={args.junit}")
    print(f"COLLECTED={len(tests)} PASSED={passed} FAILED={len(failures)+len(errors)} SKIPPED={len(skipped)}")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
