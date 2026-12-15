'''CP04 WAL-consistent backup candidate (isolated synthetic lane).

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` /
``NOT_PRODUCTION_BACKUP_RESTORE_POLICY`` / ``NOT_SHARED_API_IMPLEMENTATION``.

Provides an isolated, reusable backup candidate over the four representative
CP03 families (pre-migration and validated post-migration destinations):

  * ``create_backup_root`` / ``dispose_backup_root`` - private 0700 ``/tmp``
    roots named ``p5-cp04-backup-*`` (never an owner database or a repo path).
  * ``assert_admissible_backup_source`` - refuses anything that is not a
    private disposable ``p5-*`` ``/tmp`` subject file.
  * ``backup_snapshot`` - SQLite supported online backup (``Connection.backup``)
    taken from a PINNED read snapshot on a dedicated reader connection. The
    reader transaction's first read defines the snapshot linearization point:
    rows committed before it are included; rows committed after it and
    uncommitted transactions are NOT included. WAL behavior is real (no
    checkpoint is forced and no copy of the live main DB file is made).
  * the versioned backup manifest contract (``p5-cp04-backup-manifest/v1``):
    backup id, source family, exact source schema identity, candidate state,
    snapshot instant, table inventory + row counts, canonical logical digests,
    immutable history/audit digests, authority state, artifact byte count and
    sha256, runtime compatibility and trust assumptions.

The manifest boundary is a CHECKSUM-verified integrity record against a trusted
expected value - it is NOT owner authorization and NOT production authenticity
evidence. Nothing is written outside a private disposable root; no production
record is read or modified.
'''
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import sqlite3
import stat
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

from scripts.parallel.p5_storage_auth import cp03_digest as dg
from scripts.parallel.p5_storage_auth import cp03_interface as cp03_iface
from scripts.parallel.p5_storage_auth import cp03_migration as mig
from scripts.parallel.p5_storage_auth import cp04_interface as iface

_UTC_RE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}'
                     r'(?:\.[0-9]{1,6})?Z')
SQLITE_HEADER = b'SQLite format 3\x00'

#: Authority-relevant tables per family: table -> status/state column (None
#: records a plain row-count + digest inventory for that table).
AUTHORITY_SPEC = {
    'greenhouse_store': {},
    'f02_iot': {
        'iot_credential_ref': 'status',
        'iot_node_grant': 'status',
        'iot_session': 'state',
        'iot_resource_binding': 'status',
        'iot_node': 'lifecycle',
    },
    'f03_command_ledger': {
        'f03_current_authority': None,
    },
    'cp02_candidate_fixture': {
        'c02_membership': 'status',
        'c02_device_grant': 'status',
        'c02_auth_session': 'status',
    },
}

TRUST_ASSUMPTIONS = (
    'Checksum verification proves integrity against a trusted expected value, '
    'not owner authorization or production authenticity.',
    'The backup manifest is self-declared by this bounded lane candidate; it is '
    'NOT unsigned production authenticity evidence.',
    'Bounded synthetic disposable /tmp subjects only; no owner database, no '
    'production retention/RPO/RTO policy and no production restore is claimed.',
    'A6-D09 (backup strategy / RPO / RTO) and A6-D10 (production migration '
    'maintenance) remain pending owner/Central decisions.',
)


def _tmp_root() -> Path:
    return Path(tempfile.gettempdir()).resolve()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(65536), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical_json(payload) -> str:
    return json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(',', ':'))


def _assert_private_root(root: str | Path) -> Path:
    '''Require a private owned 0700 ``p5-*`` root directly under the temp dir.'''
    candidate = Path(root)
    try:
        st = candidate.lstat()
    except OSError as exc:
        raise iface.BackupSourceError('root is not accessible') from exc
    if stat.S_ISLNK(st.st_mode):
        raise iface.BackupSourceError('root must not be a symlink')
    if not stat.S_ISDIR(st.st_mode):
        raise iface.BackupSourceError('root must be a directory')
    resolved = candidate.resolve()
    if resolved.parent != _tmp_root():
        raise iface.BackupSourceError(
            'only disposable /tmp roots are admissible (no repo or owner path)')
    if not resolved.name.startswith(iface.ADMISSIBLE_TMP_ROOT_PREFIX):
        raise iface.BackupSourceError(
            f'root name must start with {iface.ADMISSIBLE_TMP_ROOT_PREFIX!r}')
    if st.st_uid != os.geteuid() or (st.st_mode & 0o077):
        raise iface.BackupSourceError('root must be owned and private (0700)')
    return resolved


def create_backup_root(root: str | Path | None = None) -> Path:
    '''Allocate a brand-new private 0700 ``p5-cp04-backup-*`` root.'''
    if root is not None:
        path = Path(root)
        if path.exists() or path.is_symlink():
            raise iface.BackupSourceError(
                'backup root must be newly allocated, not an existing path')
        path.mkdir(mode=0o700)
        os.chmod(path, 0o700)
        return _assert_private_root(path)
    created = Path(tempfile.mkdtemp(prefix=iface.BACKUP_ROOT_PREFIX))
    os.chmod(created, 0o700)
    return created


def dispose_root(root: str | Path) -> None:
    '''Remove a disposable ``p5-cp04-*`` /tmp root created by this module.'''
    path = Path(root)
    try:
        resolved = path.resolve()
    except OSError:
        return
    if (resolved.parent == _tmp_root()
            and resolved.name.startswith(('p5-cp04-backup-', 'p5-cp04-restore-'))
            and not path.is_symlink()):
        shutil.rmtree(path, ignore_errors=True)


def assert_admissible_backup_source(path: str | Path) -> Path:
    '''Refuse any backup source that is not a private disposable subject file.'''
    source = Path(path)
    try:
        st = source.lstat()
    except OSError as exc:
        raise iface.BackupSourceError('backup source is not accessible') from exc
    if stat.S_ISLNK(st.st_mode):
        raise iface.BackupSourceError('backup source must not be a symlink')
    if not stat.S_ISREG(st.st_mode):
        raise iface.BackupSourceError('backup source must be a regular file')
    if st.st_nlink != 1:
        raise iface.BackupSourceError('backup source must be singly linked')
    if st.st_uid != os.geteuid():
        raise iface.BackupSourceError('backup source must be owned')
    parent = source.parent
    try:
        parent_st = parent.lstat()
    except OSError as exc:
        raise iface.BackupSourceError('backup source root is not accessible') from exc
    if parent.is_symlink() or not stat.S_ISDIR(parent_st.st_mode):
        raise iface.BackupSourceError('backup source root must be a real directory')
    resolved_parent = parent.resolve()
    if resolved_parent != parent:
        raise iface.BackupSourceError('backup source root must not traverse symlinks')
    if resolved_parent.parent != _tmp_root():
        raise iface.BackupSourceError(
            'backup source must live directly under the OS temp directory')
    if not resolved_parent.name.startswith(iface.ADMISSIBLE_TMP_ROOT_PREFIX):
        raise iface.BackupSourceError(
            f'backup source root must start with {iface.ADMISSIBLE_TMP_ROOT_PREFIX!r}')
    if parent_st.st_uid != os.geteuid() or (parent_st.st_mode & 0o077):
        raise iface.BackupSourceError('backup source root must be private (0700)')
    if source.resolve() != source:
        raise iface.BackupSourceError('backup source must not traverse symlinks')
    # Respect the accepted F02 managed-sandbox ownership boundary: a sandbox
    # provisioned under the accepted lease carries ``.f02-provision.json``; a
    # bounded lane backup never bypasses that lease or opens a second
    # participating connection. Live-backup of a managed sandbox is unsupported
    # by the accepted source boundary; use an independent disposable copy.
    if (parent / '.f02-provision.json').exists():
        raise iface.BackupSourceError(
            'managed F02 sandbox is owned by the accepted lease boundary; '
            'live-backup of a managed sandbox is unsupported - use an '
            'independent disposable copy fixture')
    return source


def _history_digests(conn, family: str, tables: list[str]) -> dict:
    present = set(tables)
    digests = {}
    for table in iface.FAMILY_HISTORY_TABLES.get(family, ()):
        if table in present:
            digests[table] = dg.table_digest(conn, table)
    return digests


def authority_state(conn, family: str) -> dict:
    '''Authority-relevant state summary (status counts + digests) per family.'''
    spec = AUTHORITY_SPEC.get(family, {})
    tables = set(dg.table_names(conn))
    per_table = {}
    for table, status_col in sorted(spec.items()):
        if table not in tables:
            raise iface.BackupIntegrityError(
                f'authority table {table!r} missing from {family} subject')
        digest = dg.table_digest(conn, table)
        counts = {}
        if status_col is not None:
            for value, count in conn.execute(
                    f'SELECT "{status_col}", COUNT(*) FROM "{table}" '
                    'GROUP BY 1 ORDER BY 1').fetchall():
                counts[str(value)] = int(count)
        per_table[table] = {
            'status_column': status_col,
            'status_counts': counts,
            'row_count': digest['row_count'],
            'sha256': digest['sha256'],
        }
    authority_digest = None
    if per_table:
        authority_digest = hashlib.sha256(
            _canonical_json(per_table).encode('utf-8')).hexdigest()
    return {'family': family, 'tables': per_table,
            'authority_digest': authority_digest}


def authority_digest_from_connection(conn) -> dict:
    '''Authority state for whatever family the connection identifies as.'''
    source = mig.identify_source(conn)
    return authority_state(conn, source['family'])


def snapshot_view(conn) -> dict:
    '''Read the full snapshot identity of ``conn`` (no writes).'''
    description = mig.describe(conn)
    source = description['source']
    family = source['family']
    tables = dg.table_names(conn)
    state = description['candidate_state']
    logical = dg.logical_state(conn, tables=tables)
    row_counts = {name: logical['tables'][name]['row_count'] for name in tables}
    return {
        'source': source,
        'candidate_state': {
            'state': state.get('state'),
            'migration_needed': description.get('migration_needed'),
        },
        'tables': [{'name': name, 'rows': row_counts[name]} for name in tables],
        'logical_digest': logical,
        'history_digests': _history_digests(conn, family, tables),
        'authority_state': authority_state(conn, family),
        'schema_identity': dg.schema_identity(conn),
        'user_version': dg.user_version(conn),
    }


def runtime_identity() -> dict:
    return {
        'python': sys.version.split()[0],
        'python_implementation': platform.python_implementation(),
        'sqlite': sqlite3.sqlite_version,
        'platform': platform.platform(),
        'machine': platform.machine(),
    }


def _open_reader(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), isolation_level=None, timeout=10.0)
    conn.execute('PRAGMA busy_timeout=10000')
    # The accepted F02/F03 source validators require FK enforcement enabled;
    # ``query_only`` still guarantees the reader performs no write.
    conn.execute('PRAGMA foreign_keys=ON')
    conn.execute('PRAGMA query_only=ON')
    return conn


def _normalize_artifact(artifact: Path) -> str:
    '''Convert the backup artifact to a self-contained DELETE-journal file.'''
    conn = sqlite3.connect(str(artifact), isolation_level=None)
    try:
        mode = conn.execute('PRAGMA journal_mode=DELETE').fetchone()[0]
    finally:
        conn.close()
    for sidecar in (Path(str(artifact) + '-wal'), Path(str(artifact) + '-shm')):
        if sidecar.exists():
            sidecar.unlink()
    return str(mode).lower()


def verify_artifact_files(artifact: Path) -> dict:
    '''Integrity + foreign-key outcome of a self-contained artifact file.'''
    conn = sqlite3.connect(str(artifact), isolation_level=None)
    try:
        conn.execute('PRAGMA foreign_keys=ON')
        integrity = dg.integrity_report(conn)
        fk = dg.foreign_key_report(conn)
    finally:
        conn.close()
    return {'integrity': {'ok': bool(integrity['ok']), 'rows': integrity['rows']},
            'foreign_keys': {'clean': bool(fk['clean']),
                             'violations': fk['violations']}}


def build_manifest(snapshot: dict, *, artifact_meta: dict,
                   snapshot_at_utc: str) -> dict:
    '''Assemble the strict ``p5-cp04-backup-manifest/v1`` record.'''
    source = snapshot['source']
    core = {
        'manifest_schema': iface.MANIFEST_SCHEMA,
        'source_family': source['family'],
        'source_schema_identity': {
            'family': source['family'],
            'plan': source['plan'],
            'version_label': source['version_label'],
            'user_version': snapshot['user_version'],
            'schema_identity': snapshot['schema_identity'],
        },
        'candidate_state': snapshot['candidate_state'],
        'snapshot_at_utc': snapshot_at_utc,
        'tables': snapshot['tables'],
        'logical_digest': snapshot['logical_digest'],
        'history_digests': snapshot['history_digests'],
        'authority_state': snapshot['authority_state'],
    }
    backup_id = hashlib.sha256(_canonical_json(core).encode('utf-8')).hexdigest()
    manifest = {
        'manifest_schema': iface.MANIFEST_SCHEMA,
        'classification': iface.CLASSIFICATION,
        'not_production_backup_policy': True,
        'backup_id': backup_id,
        'source_family': core['source_family'],
        'source_schema_identity': core['source_schema_identity'],
        'candidate_state': core['candidate_state'],
        'snapshot_at_utc': snapshot_at_utc,
        'snapshot_linearization': {
            'policy': iface.SNAPSHOT_LINEARIZATION_POLICY,
            'pinned_before_backup': True,
        },
        'tables': core['tables'],
        'logical_digest': core['logical_digest'],
        'history_digests': core['history_digests'],
        'authority_state': core['authority_state'],
        'artifact': artifact_meta,
        'runtime': runtime_identity(),
        'integrity': {'ok': True},
        'foreign_keys': {'clean': True, 'violations': []},
        'trust_assumptions': list(TRUST_ASSUMPTIONS),
    }
    return manifest


def _manifest_core(manifest: dict) -> dict:
    return {
        'manifest_schema': manifest.get('manifest_schema'),
        'source_family': manifest.get('source_family'),
        'source_schema_identity': manifest.get('source_schema_identity'),
        'candidate_state': manifest.get('candidate_state'),
        'snapshot_at_utc': manifest.get('snapshot_at_utc'),
        'tables': manifest.get('tables'),
        'logical_digest': manifest.get('logical_digest'),
        'history_digests': manifest.get('history_digests'),
        'authority_state': manifest.get('authority_state'),
    }


def backup_snapshot(source_path: str | Path, *,
                    snapshot_at_utc: str = iface.DEFAULT_SNAPSHOT_UTC,
                    backup_root: str | Path | None = None,
                    progress_hook=None) -> dict:
    '''Create a WAL-consistent backup + manifest of a disposable subject.

    The reader connection opens a read transaction and performs its first read
    BEFORE the backup starts; that first read is the snapshot linearization
    point. The manifest snapshot identity and the artifact bytes both derive
    from that same pinned snapshot, so committed-after rows and uncommitted
    transactions are excluded from both and cannot disagree.
    '''
    if not isinstance(snapshot_at_utc, str) or not _UTC_RE.fullmatch(snapshot_at_utc):
        raise iface.BackupSourceError(
            'snapshot_at_utc must be an explicit UTC instant')
    source = assert_admissible_backup_source(source_path)
    root = (create_backup_root(backup_root) if backup_root is not None
            else create_backup_root())
    artifact = root / iface.ARTIFACT_FILENAME
    manifest_path = root / iface.MANIFEST_FILENAME
    if artifact.exists() or manifest_path.exists():
        raise iface.BackupSourceError('backup root already contains an artifact')

    source_before = {'bytes': source.stat().st_size, 'sha256': _sha256_file(source)}
    reader = _open_reader(source)
    dest = None
    try:
        # ---- Pin the snapshot linearization point (first read). ----------- #
        reader.execute('BEGIN')
        reader.execute('SELECT COUNT(*) FROM sqlite_master').fetchone()
        snapshot = snapshot_view(reader)
        # ---- Online backup from the pinned reader snapshot. --------------- #
        dest = sqlite3.connect(str(artifact), isolation_level=None)
        dest.execute('PRAGMA synchronous=FULL')
        hook_state = {'fired': False}
        if progress_hook is None:
            reader.backup(dest)
        else:
            def _progress(status, remaining, total):
                if not hook_state['fired']:
                    hook_state['fired'] = True
                    progress_hook()
                return None
            reader.backup(dest, pages=1, progress=_progress)
        dest.close()
        dest = None
        reader.execute('COMMIT')
    except BaseException:
        if dest is not None:
            dest.close()
        if reader.in_transaction:
            reader.execute('ROLLBACK')
        raise
    finally:
        reader.close()

    if not artifact.exists():
        raise iface.BackupIntegrityError('backup did not produce an artifact')
    journal_mode = _normalize_artifact(artifact)
    raw = artifact.read_bytes()
    if len(raw) < 100 or raw[:16] != SQLITE_HEADER:
        raise iface.BackupIntegrityError('artifact lacks a valid SQLite header')
    artifact_meta = {
        'filename': iface.ARTIFACT_FILENAME,
        'bytes': len(raw),
        'sha256': hashlib.sha256(raw).hexdigest(),
        'header': 'sqlite_format_3',
        'sqlite_journal_mode': journal_mode,
    }
    checks = verify_artifact_files(artifact)
    if not checks['integrity']['ok'] or not checks['foreign_keys']['clean']:
        raise iface.BackupIntegrityError(
            f'backup artifact failed integrity/foreign-key verification: {checks}')
    # ---- The artifact must agree EXACTLY with the pinned snapshot. --------- #
    conn = sqlite3.connect(str(artifact), isolation_level=None)
    try:
        conn.execute('PRAGMA foreign_keys=ON')
        artifact_view = snapshot_view(conn)
    finally:
        conn.close()
    for key in ('source', 'candidate_state', 'tables', 'logical_digest',
                'history_digests', 'authority_state', 'schema_identity',
                'user_version'):
        if artifact_view[key] != snapshot[key]:
            raise iface.BackupIntegrityError(
                f'backup artifact diverges from pinned snapshot field {key!r}')

    manifest = build_manifest(
        snapshot, artifact_meta=artifact_meta, snapshot_at_utc=snapshot_at_utc)
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode('utf-8')
    manifest_path.write_bytes(manifest_bytes)
    os.chmod(manifest_path, 0o600)

    source_after = {'bytes': source.stat().st_size, 'sha256': _sha256_file(source)}
    return {
        'backup_root': root,
        'artifact_path': artifact,
        'manifest_path': manifest_path,
        'manifest': manifest,
        'manifest_sha256': hashlib.sha256(manifest_bytes).hexdigest(),
        'snapshot': snapshot,
        'artifact_checks': checks,
        'source_unchanged_by_backup': source_before == source_after,
        'snapshot_linearization': manifest['snapshot_linearization'],
        'snapshot_at_utc': snapshot_at_utc,
        'progress_hook_fired': hook_state['fired'] if progress_hook is not None else None,
        'classification': iface.CLASSIFICATION,
        'not_production_backup_policy': True,
    }


def read_artifact_bytes(path: str | Path) -> bytes:
    return Path(path).read_bytes()


__all__ = [
    'SQLITE_HEADER', 'AUTHORITY_SPEC', 'TRUST_ASSUMPTIONS', 'create_backup_root',
    'dispose_root', 'assert_admissible_backup_source', 'authority_state',
    'authority_digest_from_connection', 'snapshot_view', 'runtime_identity',
    'verify_artifact_files', 'build_manifest', 'backup_snapshot',
    'read_artifact_bytes',
]
