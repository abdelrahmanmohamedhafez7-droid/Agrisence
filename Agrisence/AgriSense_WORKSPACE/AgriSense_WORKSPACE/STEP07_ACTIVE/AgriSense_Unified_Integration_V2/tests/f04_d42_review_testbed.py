"""TEST-ONLY offline review packet prototype: NEVER admits or recovers an owner.

No authority, signature, replay protection, write-back, or production access is
implemented. The caller must supply a disposable test assignment. This is not a
safe standalone recovery utility and is not installed in the F03 runtime.
"""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
from iot import f03_schema as schema


def _capture_file(path, *, required):
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_CLOEXEC', 0))
    except FileNotFoundError:
        if required: raise
        return None, None
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_uid != os.geteuid():
            raise ValueError('review file must be a singly linked owned regular file')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            content = stream.read()
        after = os.fstat(fd)
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError('file changed during capture')
        return content, {'dev': before.st_dev, 'ino': before.st_ino, 'size': len(content),
                         'sha256': hashlib.sha256(content).hexdigest()}
    finally:
        os.close(fd)


def review_disposable_assignment(assignment, *, test_parent):
    """Capture under the existing cooperating flock, inspect only a private copy.

    A packet is just observations; owner provenance, cross-store accounting and
    permission to resume remain UNREVIEWED. No marker, journal, or baseline is
    modified. Not a fence against malicious same-UID writers.
    """
    root = schema._check_owned_directory(assignment.root)
    base = Path(test_parent).resolve(strict=True)
    if root.resolve(strict=True).parent != base:
        raise ValueError('test assignment must be an immediate child of test parent')
    names = [schema.OWNERSHIP_RECORD, schema.LEDGER_FILENAME,
             schema.LEDGER_FILENAME + '-wal', schema.LEDGER_FILENAME + '-shm']
    with schema.ownership_lock(root):
        blobs = {}; info = {}
        for n in names:
            blobs[n], info[n] = _capture_file(root / n, required=n in names[:2])
        identity = info[schema.LEDGER_FILENAME]
        if f"{identity['dev']}:{identity['ino']}" != assignment.identity:
            raise ValueError('assignment identity changed')
        record = json.loads(blobs[schema.OWNERSHIP_RECORD])
        if record.get('state') not in ('active', 'interrupted'):
            raise ValueError('not an interrupted assignment')
        with tempfile.TemporaryDirectory(prefix='f04-review-test-', dir=base) as tmp:
            for n in names[1:]:
                if blobs[n] is not None: (Path(tmp) / n).write_bytes(blobs[n])
            db = sqlite3.connect((Path(tmp) / schema.LEDGER_FILENAME).as_uri() + '?mode=ro', uri=True)
            try:
                db.execute('PRAGMA query_only=ON')
                schema.validate(db, expected_schema_version=assignment.schema_version)
                integrity = [r[0] for r in db.execute('PRAGMA integrity_check')]
                foreign = db.execute('PRAGMA foreign_key_check').fetchall()
                if integrity != ['ok'] or foreign:
                    raise ValueError('integrity or foreign key failure')
                env = db.execute("SELECT environment FROM f03_ledger_meta WHERE component='f03_command_ledger'").fetchone()
                if env != (assignment.environment,): raise ValueError('assignment environment mismatch')
                pending = [list(r) for r in db.execute(
                    'SELECT command_id,attempt_no,state,reserved_at_utc,sent_at_utc '
                    'FROM f03_command_outbox WHERE reserved_at_utc IS NOT NULL ORDER BY command_id,attempt_no')]
                counts = {n: db.execute('SELECT count(*) FROM "' + n + '"').fetchone()[0]
                          for n in ('f03_command_ledger','f03_command_outbox','f03_operation_inbox')}
                ledger_fingerprint = schema._ledger_fingerprint(db)
            finally:
                db.close()
        for n in names:
            _, after = _capture_file(root / n, required=n in names[:2])
            if after != info[n]: raise ValueError('source changed while reviewing')
        packet = {'format': 'f04-disposable-review-test/1', 'assignment': {
            'root': str(root), 'identity': assignment.identity, 'environment': assignment.environment,
            'schema_version': assignment.schema_version}, 'files': info,
            'record_state': record['state'], 'integrity': integrity, 'foreign_key_errors': foreign,
            'f03_content_fingerprint': ledger_fingerprint, 'counts': counts,
            'reserved_attempts': pending, 'owner_provenance': 'UNREVIEWED',
            'cross_store_accounting': 'UNREVIEWED', 'resume_authority': False}
        encoded = json.dumps(packet, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()
        return packet, encoded, hashlib.sha256(encoded).hexdigest()
