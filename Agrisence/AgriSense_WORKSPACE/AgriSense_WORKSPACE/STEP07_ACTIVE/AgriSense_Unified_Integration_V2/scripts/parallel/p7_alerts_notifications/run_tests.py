"""Standard-library isolated unittest runner with durable JUnit XML output."""
from __future__ import annotations

import argparse
import html
import os
from pathlib import Path
import sys
import time
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TEST_ROOT = ROOT / "tests/parallel/p7_alerts_notifications"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(TEST_ROOT) not in sys.path:
    sys.path.insert(0, str(TEST_ROOT))


class JUnitTextResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cases = []
        self.started = {}

    def startTest(self, test):
        self.started[test] = time.monotonic()
        super().startTest(test)

    def _record(self, test, outcome, detail="", error_type=""):
        started = self.started.pop(test, time.monotonic())
        self.cases.append({
            "id": test.id(),
            "name": getattr(test, "_testMethodName", test.id()),
            "classname": f"{test.__class__.__module__}.{test.__class__.__qualname__}",
            "outcome": outcome,
            "detail": detail,
            "error_type": error_type,
            "time": max(0.0, time.monotonic() - started),
        })

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, "success")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, "failure", self._exc_info_to_string(err, test),
                     err[0].__name__ if err and err[0] else "AssertionError")

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is None:
            return
        outcome = "failure" if issubclass(err[0], test.failureException) else "error"
        params = getattr(subtest, "params", {})
        label = ", ".join(f"{key}={value!r}" for key, value in params.items())
        elapsed = max(0.0, time.monotonic() - self.started.get(test, time.monotonic()))
        self.cases.append({
            "id": f"{test.id()}[{label}]",
            "name": f"{getattr(test, '_testMethodName', test.id())} [{label}]",
            "classname": f"{test.__class__.__module__}.{test.__class__.__qualname__}",
            "outcome": outcome,
            "detail": self._exc_info_to_string(err, subtest),
            "error_type": err[0].__name__ if err and err[0] else "Exception",
            "time": elapsed,
        })

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, "error", self._exc_info_to_string(err, test),
                     err[0].__name__ if err and err[0] else "Exception")

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._record(test, "skipped", str(reason), "SkipTest")

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._record(test, "expected_failure", self._exc_info_to_string(err, test),
                     err[0].__name__ if err and err[0] else "ExpectedFailure")

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._record(test, "unexpected_success", "unexpected success", "UnexpectedSuccess")


def _write_junit(path: Path, result: JUnitTextResult, suite_name: str) -> None:
    failures = sum(case["outcome"] == "failure" for case in result.cases)
    errors = sum(case["outcome"] == "error" for case in result.cases)
    skipped = sum(case["outcome"] == "skipped" for case in result.cases)
    elapsed = sum(case["time"] for case in result.cases)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (f'<testsuite name="{html.escape(suite_name, quote=True)}" tests="{len(result.cases)}" '
         f'failures="{failures}" errors="{errors}" skipped="{skipped}" '
         f'time="{elapsed:.6f}">'),
    ]
    for case in result.cases:
        name = html.escape(str(case["name"]), quote=True)
        classname = html.escape(str(case["classname"]), quote=True)
        lines.append(
            f'  <testcase classname="{classname}" name="{name}" time="{case["time"]:.6f}">'
        )
        outcome = case["outcome"]
        if outcome in ("failure", "error", "unexpected_success"):
            tag = "failure" if outcome != "error" else "error"
            error_type = html.escape(str(case["error_type"]), quote=True)
            message = html.escape(str(case["detail"] or outcome), quote=True)
            body = html.escape(str(case["detail"] or outcome))
            lines.append(f'    <{tag} type="{error_type}" message="{message}">{body}</{tag}>')
        elif outcome == "skipped":
            reason = html.escape(str(case["detail"]), quote=True)
            lines.append(f'    <skipped message="{reason}"/>')
        lines.append("  </testcase>")
    lines.append("</testsuite>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--junit", required=True, help="write a JUnit XML report at this path")
    parser.add_argument("--junit-suite", default="p7_alerts_notifications.dedicated",
                        help="JUnit testsuite name (default: %(default)s)")
    parser.add_argument(
        "--group",
        choices=("cp01_regression", "cp02_controls", "cp02_r1_corrections", "cp03_controls", "cp03_r1_controls", "dedicated", "cp01_cp02_preserved", "complete"),
        default="dedicated",
        help="bounded selection; dedicated stays at historical 65 nodes, cp01_cp02_preserved is 72, and complete discovers all CP01/CP02/CP03/R1 controls",
    )
    parser.add_argument("--test", help="optional unittest load name for one exact node")
    args = parser.parse_args(argv)

    if args.test and args.group != "dedicated":
        parser.error("--test cannot be combined with a named --group")
    if args.test:
        suite = unittest.defaultTestLoader.loadTestsFromName(args.test)
        mode = f"single-node:{args.test}"
    elif args.group == "cp01_regression":
        suite = unittest.TestSuite((
            unittest.defaultTestLoader.loadTestsFromName("test_adapter"),
            unittest.defaultTestLoader.loadTestsFromName("test_r1_seams"),
        ))
        mode = "cp01-preserved-45-node-regression"
    elif args.group == "cp02_controls":
        suite = unittest.defaultTestLoader.loadTestsFromName("test_cp02_lifecycle")
        mode = "cp02-c01-c20-controls"
    elif args.group == "cp02_r1_corrections":
        suite = unittest.defaultTestLoader.loadTestsFromName("test_cp02_r1")
        mode = "cp02-r1-finite-correction-controls"
    elif args.group == "cp03_controls":
        suite = unittest.defaultTestLoader.loadTestsFromName("test_cp03_outbox")
        mode = "cp03-c01-c32-outbox-controls"
    elif args.group == "cp03_r1_controls":
        suite = unittest.defaultTestLoader.loadTestsFromName("test_cp03_r1")
        mode = "cp03-r1-finite-correction-controls"
    elif args.group == "dedicated":
        suite = unittest.TestSuite((
            unittest.defaultTestLoader.loadTestsFromName("test_adapter"),
            unittest.defaultTestLoader.loadTestsFromName("test_r1_seams"),
            unittest.defaultTestLoader.loadTestsFromName("test_cp02_lifecycle"),
        ))
        mode = "historical-dedicated-65-node-regression"
    elif args.group == "cp01_cp02_preserved":
        suite = unittest.TestSuite((
            unittest.defaultTestLoader.loadTestsFromName("test_adapter"),
            unittest.defaultTestLoader.loadTestsFromName("test_r1_seams"),
            unittest.defaultTestLoader.loadTestsFromName("test_cp02_lifecycle"),
            unittest.defaultTestLoader.loadTestsFromName("test_cp02_r1"),
        ))
        mode = "preserved-72-node-cp01-cp02-regression"
    else:
        suite = unittest.defaultTestLoader.discover(
            start_dir=str(TEST_ROOT), pattern="test_*.py", top_level_dir=str(TEST_ROOT)
        )
        mode = "complete-discovery-including-cp02-r1-and-cp03"

    junit_path = Path(args.junit).resolve()
    print(f"P7_TEST_MODE={mode}")
    print(f"PYTHON={sys.executable}")
    print(f"PYTHON_VERSION={sys.version.split()[0]}")
    print(f"TEST_ROOT={TEST_ROOT}")
    print(f"JUNIT={junit_path}")
    runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=2, resultclass=JUnitTextResult)
    result = runner.run(suite)
    _write_junit(junit_path, result, args.junit_suite)
    print(f"NODE_COUNT={len(result.cases)}")
    print(f"FAILURES={len(result.failures)}")
    print(f"ERRORS={len(result.errors)}")
    print(f"SKIPPED={len(result.skipped)}")
    print(f"EXIT_CODE={0 if result.wasSuccessful() else 1}")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
