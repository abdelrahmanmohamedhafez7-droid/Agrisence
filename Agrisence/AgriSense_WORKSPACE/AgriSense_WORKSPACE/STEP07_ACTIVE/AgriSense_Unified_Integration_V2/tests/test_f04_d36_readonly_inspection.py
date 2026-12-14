"""Disposable unclean-owner inspection: read-only evidence, never takeover authority."""
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

import pytest

import f04_lifecycle_support as lifecycle
from iot import f03_schema


def test_unclean_assignment_can_be_copied_for_readonly_inspection_without_takeover(tmp_path):
    holder = lifecycle.admitted_ledger(tmp_path)
    assignment = holder.assignment
    holder.close()
    child = subprocess.run([sys.executable, '-B', '-c', '''
import os, sys
from iot import f03_schema
assignment=f03_schema.assign(sys.argv[1],environment=sys.argv[2])
owned=f03_schema.admit_owned(assignment)
os._exit(0)
''', str(assignment.root), assignment.environment], capture_output=True, text=True, timeout=20)
    assert child.returncode == 0, child.stderr
    root = Path(assignment.root)
    original = root / f03_schema.LEDGER_FILENAME
    record = root / f03_schema.OWNERSHIP_RECORD
    assert json.loads(record.read_text())['state'] == 'active'

    def hashes():
        paths = [record, original, Path(str(original) + '-wal'), Path(str(original) + '-shm')]
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None for p in paths}

    # The existing cooperating lock is used only to copy evidence. The clone is
    # inspected in read-only SQLite mode; the original is never opened as a
    # connected consumer or modified. WAL/SHM presence is retained explicitly.
    with f03_schema.ownership_lock(root):
        before = hashes()
        clone = tmp_path / 'readonly-evidence'
        clone.mkdir(mode=0o700)
        for path in (original, Path(str(original) + '-wal'), Path(str(original) + '-shm')):
            if path.exists():
                shutil.copyfile(path, clone / path.name)
        db = sqlite3.connect((clone / original.name).as_uri() + '?mode=ro', uri=True)
        try:
            db.execute('PRAGMA query_only=ON')
            assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
            assert db.execute('PRAGMA foreign_key_check').fetchall() == []
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            assert {'f03_command_ledger', 'f03_command_outbox', 'f03_operation_inbox'} <= tables
            for name in ('f03_command_ledger', 'f03_command_outbox', 'f03_operation_inbox'):
                assert db.execute('SELECT COUNT(*) FROM ' + name).fetchone()[0] == 0
            with pytest.raises(sqlite3.OperationalError, match='readonly'):
                db.execute('DELETE FROM f03_operation_inbox')
        finally:
            db.close()
        assert hashes() == before
    # An inspection, even a clean one, is not reviewed approval or a new owner.
    assert json.loads(record.read_text())['state'] == 'active'
    with pytest.raises(f03_schema.OwnershipRecordError, match='ACTIVE|active|previous holder'):
        f03_schema.admit_owned(assignment)
