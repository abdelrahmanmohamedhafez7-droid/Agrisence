"""A producer that PASSES while its mandatory postcondition genuinely fails.

The test body succeeds, but it installs a process-wide SQLite audit hook that
refuses every connection.  The harness postcondition -- which must re-measure
the live application store through PRAGMA -- therefore cannot be satisfied.
Nothing about the guard, the auditing or the postcondition is mocked; the
failure is a real, measured consequence of state the producer left behind.
"""
import sqlite3
import sys


def test_producer_passes_but_breaks_the_postcondition():
    def block(event, args):
        if event == 'sqlite3.connect':
            raise PermissionError('postcondition store measurement blocked')

    sys.addaudithook(block)
    assert True
