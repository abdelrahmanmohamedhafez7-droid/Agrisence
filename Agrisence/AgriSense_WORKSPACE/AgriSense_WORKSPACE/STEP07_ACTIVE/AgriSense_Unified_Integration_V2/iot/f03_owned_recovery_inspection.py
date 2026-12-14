"""Offline inspection of an interrupted F03 assignment, not recovery authority.

This narrow supported read-only boundary takes the existing cooperating F03
ownership lock, captures the record and database/WAL/SHM, and inspects a private
copy. It never publishes an ownership baseline, modifies the source, consumes
permission, admits an owner, or declares cross-store provenance/accounting safe.
The returned observations MUST NOT be used alone to authorize a takeover.

Trust model: private owner-controlled directory and cooperating users of the
existing F03 flock; this is not a fence against arbitrary same-UID writers.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import tempfile

from iot import f03_schema as schema
from iot.f03_contracts import F03SchemaError


class RecoveryInspectionRefused(F03SchemaError):
    """An interrupted state could not be captured and inspected safely."""


@dataclass(frozen=True)
class InterruptedInspection:
    canonical_packet: bytes
    sha256: str


def _read_source(dirfd, name, *, required, destination=None, capture=False):
    try:
        fd = os.open(name, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) |
                     getattr(os, 'O_CLOEXEC', 0), dir_fd=dirfd)
    except FileNotFoundError:
        if required:
            raise RecoveryInspectionRefused(f'missing required inspection file: {name}') from None
        return None, None
    except OSError as exc:
        raise RecoveryInspectionRefused(f'cannot safely open inspection file: {name}') from exc
    try:
        before = os.fstat(fd)
        # F03 relies on the private 0700 directory; its own SQLite and record
        # files may legitimately be created with a less restrictive file mode.
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or
                before.st_uid != os.geteuid()):
            raise RecoveryInspectionRefused(f'inspection file is not owned and regular: {name}')
        digest = hashlib.sha256(); total = 0; chunks = []
        with os.fdopen(fd, 'rb', closefd=False) as source:
            target = open(destination, 'xb') if destination is not None else None
            try:
                while True:
                    data = source.read(1024 * 1024)
                    if not data:
                        break
                    total += len(data); digest.update(data)
                    if target is not None:
                        target.write(data)
                    if capture:
                        if total > 65536:
                            raise RecoveryInspectionRefused('ownership record exceeds inspection limit')
                        chunks.append(data)
            finally:
                if target is not None:
                    target.close()
        after = os.fstat(fd)
        identity = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
        if identity(before) != identity(after) or total != before.st_size:
            raise RecoveryInspectionRefused(f'inspection file changed during read: {name}')
        metadata = {'dev': before.st_dev, 'ino': before.st_ino, 'size': total,
                    'mode': stat.S_IMODE(before.st_mode),
                    'mtime_ns': before.st_mtime_ns, 'ctime_ns': before.st_ctime_ns,
                    'sha256': digest.hexdigest()}
        return metadata, b''.join(chunks) if capture else None
    finally:
        os.close(fd)


def _no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise RecoveryInspectionRefused('duplicate field in ownership record')
        result[key] = value
    return result


def inspect_interrupted(assignment: schema.LedgerAssignment) -> InterruptedInspection:
    """Produce canonical observations while refusing a live/cooperating owner.

    Callers must separately obtain sender quiescence, owner provenance,
    accounting review, independent authorization, replay defense and an
    authorized crash-safe application mechanism. None is provided here.
    """
    if not isinstance(assignment, schema.LedgerAssignment):
        raise RecoveryInspectionRefused('explicit F03 assignment required')
    root = schema._check_owned_directory(assignment.root)
    names = (schema.OWNERSHIP_RECORD, schema.LEDGER_FILENAME,
             schema.LEDGER_FILENAME + '-wal', schema.LEDGER_FILENAME + '-shm')
    with schema.ownership_lock(root):
        dirfd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0) |
                        getattr(os, 'O_CLOEXEC', 0))
        try:
            root_info = os.fstat(dirfd)
            with tempfile.TemporaryDirectory(prefix='f03-interrupted-inspection-') as tmp:
                files = {}; record_bytes = None
                for i, name in enumerate(names):
                    target = Path(tmp) / name if i > 0 else None
                    metadata, data = _read_source(dirfd, name, required=i < 2,
                                                   destination=target, capture=i == 0)
                    files[name] = metadata
                    if i == 0:
                        record_bytes = data
                db_id = files[schema.LEDGER_FILENAME]
                if f"{db_id['dev']}:{db_id['ino']}" != assignment.identity:
                    raise RecoveryInspectionRefused('assignment file identity mismatch')
                try:
                    record = json.loads(record_bytes, object_pairs_hook=_no_duplicate_keys)
                except (ValueError, UnicodeError) as exc:
                    raise RecoveryInspectionRefused('invalid ownership record') from exc
                if not isinstance(record, dict) or record.get('state') not in ('active', 'interrupted'):
                    raise RecoveryInspectionRefused('assignment is not marked interrupted or active')
                if record['state'] == 'active' and not isinstance(record.get('fingerprint'), str):
                    raise RecoveryInspectionRefused('active ownership baseline is missing')
                db = sqlite3.connect((Path(tmp) / schema.LEDGER_FILENAME).as_uri() + '?mode=ro', uri=True)
                try:
                    db.execute('PRAGMA query_only=ON')
                    schema.validate(db, expected_schema_version=assignment.schema_version)
                    integrity = [r[0] for r in db.execute('PRAGMA integrity_check')]
                    foreign = [list(r) for r in db.execute('PRAGMA foreign_key_check')]
                    if integrity != ['ok'] or foreign:
                        raise RecoveryInspectionRefused('SQLite integrity or foreign key check failed')
                    env = db.execute("SELECT environment FROM f03_ledger_meta WHERE component='f03_command_ledger'").fetchone()
                    if env != (assignment.environment,):
                        raise RecoveryInspectionRefused('assignment environment mismatch')
                    reserved = [list(r) for r in db.execute(
                        'SELECT command_id,attempt_no,state,reserved_at_utc,sent_at_utc '
                        'FROM f03_command_outbox WHERE reserved_at_utc IS NOT NULL ORDER BY command_id,attempt_no')]
                    tables = ('f03_command_ledger', 'f03_command_outbox', 'f03_operation_inbox')
                    counts = {n: db.execute('SELECT count(*) FROM "' + n + '"').fetchone()[0] for n in tables}
                    fingerprint = schema._ledger_fingerprint(db)
                    ddl = [list(r) for r in db.execute(
                        "SELECT type,name,tbl_name,sql FROM sqlite_schema WHERE sql IS NOT NULL ORDER BY type,name")]
                finally:
                    db.close()
                for i, name in enumerate(names):
                    current, _ = _read_source(dirfd, name, required=i < 2)
                    if current != files[name]:
                        raise RecoveryInspectionRefused(f'inspection source changed: {name}')
                root_now = root.lstat()
                if (root_now.st_dev, root_now.st_ino) != (root_info.st_dev, root_info.st_ino):
                    raise RecoveryInspectionRefused('assignment directory identity changed')
                packet = {'format': 'f03-interrupted-inspection/1',
                    'assignment': {'root': str(root), 'root_dev': root_info.st_dev, 'root_ino': root_info.st_ino,
                        'identity': assignment.identity, 'environment': assignment.environment,
                        'schema_version': assignment.schema_version},
                    'files': files, 'record_state': record['state'], 'integrity': integrity,
                    'foreign_key_errors': foreign, 'f03_content_sha256': fingerprint,
                    'schema_sha256': hashlib.sha256(json.dumps(ddl, sort_keys=True, separators=(',', ':'),
                                                                ensure_ascii=True).encode()).hexdigest(),
                    'counts': counts, 'reserved_attempts': reserved,
                    'sender_quiescence': 'UNREVIEWED', 'owner_provenance': 'UNREVIEWED',
                    'cross_store_accounting': 'UNREVIEWED', 'f04_artifacts': 'UNREVIEWED',
                    'authorized_to_recover': False}
                encoded = json.dumps(packet, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()
                return InterruptedInspection(encoded, hashlib.sha256(encoded).hexdigest())
        finally:
            os.close(dirfd)
