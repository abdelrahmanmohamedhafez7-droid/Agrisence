"""Tests for the decision log. Run: python3 tests/test_decision_log.py"""
import os, sys, tempfile, unittest
from datetime import datetime, timezone
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from common import Result, OK                      # noqa: E402
from decision_log import DecisionLog               # noqa: E402

T = datetime(2026, 10, 31, 12, 0, tzinfo=timezone.utc)


def res(src=("simulation",)):
    return Result(rule="rule3", status=OK, reasons=["temp in range"],
                  references=["HS788"], data_sources=list(src))


class Log(unittest.TestCase):
    def test_records_reason_and_source(self):
        e = DecisionLog().record(res(), now=T, command="fan_on")
        self.assertEqual(e["reasons"], ["temp in range"])
        self.assertEqual(e["data_sources"], ["simulation"])
        self.assertEqual(e["command"], "fan_on")

    def test_missing_source_refused(self):
        with self.assertRaises(ValueError):
            DecisionLog().record(res(()), now=T)

    def test_unknown_source_refused(self):
        with self.assertRaises(ValueError):
            DecisionLog().record(res(("guess",)), now=T)

    def test_naive_time_refused(self):
        with self.assertRaises(ValueError):
            DecisionLog().record(res(), now=datetime(2026, 10, 31))

    def test_file_roundtrip(self):
        p = os.path.join(tempfile.mkdtemp(), "log.jsonl")
        lg = DecisionLog(p)
        lg.record(res(), now=T)
        lg.record(res(("sensor",)), now=T)
        self.assertEqual(len(DecisionLog.load(p)), 2)


if __name__ == "__main__":
    unittest.main()
