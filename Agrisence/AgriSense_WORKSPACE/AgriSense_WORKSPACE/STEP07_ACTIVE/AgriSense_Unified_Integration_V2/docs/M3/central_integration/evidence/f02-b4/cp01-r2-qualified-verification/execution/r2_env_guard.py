"""C04: establish the private disposable database assignment BEFORE any import.

Central established that `api/app.py` constructs `GreenhouseStore` at module
scope, so importing it creates the database named by `AGRISENSE_DB_PATH` — and if
that variable is unset, it creates the repository default instead. R1 proved this
the hard way.

This guard must be imported (or executed) before pytest collection and before any
application import. It:

  1. creates a fresh private 0o700 assignment directory,
  2. sets AGRISENSE_DB_PATH into it, so no import can touch the repository
     default path,
  3. records the resolved destination for the evidence record,
  4. asserts the repository default database is absent at start,
  5. refuses to continue if the assignment cannot be established.

It never deletes, renames or migrates anything, and never writes to the
repository default path.
"""
from __future__ import annotations

import json
import os
import secrets
import stat
import sys
import tempfile
from pathlib import Path


def establish(backend_root: Path, *, label: str = 'r2') -> dict:
    default_db = backend_root / 'data' / 'agrisense_state.sqlite3'
    record = {
        'default_database': str(default_db),
        'default_database_absent_at_start': not default_db.exists(),
        'default_database_sidecars_absent': not any(
            Path(str(default_db) + s).exists() for s in ('-wal', '-shm', '-journal')),
    }
    if not record['default_database_absent_at_start']:
        # Stop. Preserve. Report. Never delete.
        record['status'] = 'STOPPED_UNEXPECTED_DEFAULT_DATABASE'
        return record
    if not record['default_database_sidecars_absent']:
        record['status'] = 'STOPPED_UNEXPECTED_DEFAULT_SIDECAR'
        return record

    root = Path(tempfile.mkdtemp(prefix=f'{label}-assignment-', dir='/tmp'))
    os.chmod(root, 0o700)
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077:
        record['status'] = 'STOPPED_ASSIGNMENT_NOT_PRIVATE'
        return record

    db = root / 'state.sqlite3'
    token = secrets.token_hex(16)
    os.environ['AGRISENSE_DB_PATH'] = str(db)
    record.update({
        'status': 'ESTABLISHED',
        'assignment_root': str(root),
        'assignment_mode': oct(info.st_mode & 0o777),
        'assignment_uid': info.st_uid,
        'below_tmp': str(root).startswith('/tmp/'),
        'resolved_database': str(Path(os.environ['AGRISENSE_DB_PATH'])),
        'run_token_sha256': __import__('hashlib').sha256(
            token.encode()).hexdigest(),
        'assigned_distinct_from_default': str(db) != str(default_db),
    })
    return record


def main() -> int:
    backend = Path(sys.argv[1]).resolve()
    out = Path(sys.argv[2])
    rec = establish(backend)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, indent=2) + '\n')
    print(json.dumps({k: rec[k] for k in ('status', 'resolved_database')}))
    return 0 if rec['status'] == 'ESTABLISHED' else 3


if __name__ == '__main__':
    sys.exit(main())
