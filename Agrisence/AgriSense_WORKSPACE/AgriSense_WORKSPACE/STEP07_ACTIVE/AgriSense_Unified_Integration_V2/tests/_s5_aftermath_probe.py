"""Empirical proof that the scratch controls leave no hook in the interpreter.

Runs LAST in the same pytest process: if a synthetic audit hook had survived,
this arbitrary /tmp SQLite connection would be refused.
"""
import os
import sqlite3


def test_no_synthetic_hook_survives_the_scratch_controls():
    probe = f'/tmp/a3-aftermath-{os.getpid()}.sqlite3'
    try:
        sqlite3.connect(probe).close()
        opened = True
    except Exception:  # noqa: BLE001 - refusal is the failure we are detecting
        opened = False
    finally:
        try:
            os.unlink(probe)
        except OSError:
            pass
    assert opened, 'an arbitrary /tmp SQLite was refused: a hook leaked'
