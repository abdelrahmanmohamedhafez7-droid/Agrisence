'''CP03 representative nonempty migration subjects (disposable /tmp only).

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` (isolated synthetic lane).
Every subject is a SYNTHETIC database inside a private 0700 root named
``p5-cp03-*`` directly under the OS temporary directory. No owner database,
no repository path, no default/application path and no credential material
is ever used.

Four source families (all real supported source mechanisms):

  * ``greenhouse_store`` - a disposable copy of the frozen synthetic
    GreenhouseStore fixture (``tests/fixtures/vent_legacy_v1_moving.sqlite3``
    or ``..._awaiting.sqlite3``, sha256-pinned), optionally converted to the
    historical pre-scope ``light_samples`` shape (2-column primary key) with
    synthetic light rows so the source-defined legacy transform is exercised.
  * ``f02_iot`` - a completed F02 simulation sandbox built through the
    accepted ``create_new`` / ``ManagedSimulation`` / ``Registry`` /
    ``Sessions`` primitives (two tenants, two plots, main + camera + revoked
    nodes, superseded binding, revoked credential, boot history, active
    session, immutable registry audit), then copied as a standalone file.
  * ``f03_command_ledger`` - an isolated F03 ledger provisioned through the
    accepted ``f03_schema.provision`` and populated through ``f03_authority``
    + ``f03_ledger.submit`` (two pump commands, one cancelled).
  * ``cp02_candidate_fixture`` - the corrected CP02 lane fixture
    (``cp02_fixture_db.create_fixture``: overlapping tenant ids, memberships
    including revoked/inactive/ambiguous/crop-limited, device grants,
    sessions, audit, records + immutable history).
'''
from __future__ import annotations

import hashlib
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path

from scripts.parallel.p5_storage_auth import cp03_interface as iface

PRIVATE_ROOT_PREFIX = 'p5-cp03-'

#: Frozen synthetic GreenhouseStore fixture pins (accepted source test fixtures).
GREENHOUSE_FIXTURES = {
    'moving': ('vent_legacy_v1_moving.sqlite3',
               'fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8'),
    'awaiting': ('vent_legacy_v1_awaiting.sqlite3',
                 '616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c'),
}

LEGACY_LIGHT_SAMPLES_DDL = (
    "CREATE TABLE light_samples (\n"
    "                kind TEXT NOT NULL CHECK(kind IN ('ppfd','lux')),\n"
    "                timestamp_utc TEXT NOT NULL,\n"
    "                payload TEXT NOT NULL,\n"
    "                created_at TEXT NOT NULL,\n"
    "                PRIMARY KEY(kind, timestamp_utc)\n"
    "            )"
)

SYNTHETIC_LIGHT_ROWS = (
    ('ppfd', '2026-01-01T00:00:00Z', '{"synthetic":true,"v":1}', '2026-01-01T00:00:01Z'),
    ('lux', '2026-01-01T00:05:00Z', '{"synthetic":true,"v":2}', '2026-01-01T00:05:01Z'),
)


def make_private_root(prefix: str = PRIVATE_ROOT_PREFIX) -> Path:
    '''Create a private 0700 root directly under the OS temp directory.'''
    root = Path(tempfile.mkdtemp(prefix=prefix))
    os.chmod(root, 0o700)
    return root


def assert_disposable_path(path: str | Path) -> Path:
    '''Refuse any database path that is not a p5-cp03 private /tmp subject.'''
    candidate = Path(path).resolve()
    parent = candidate.parent
    tmp = Path(tempfile.gettempdir()).resolve()
    try:
        st = parent.stat()
        parent_real = parent.resolve()
    except OSError as exc:
        raise iface.SubjectError('subject root is not accessible') from exc
    if parent_real.parent != tmp or not parent.name.startswith(PRIVATE_ROOT_PREFIX):
        raise iface.SubjectError(
            'only private p5-cp03-* /tmp subject roots are admissible')
    if parent_real != parent:
        raise iface.SubjectError('subject root must not be reached through a symlink')
    if not os.path.isdir(parent) or st.st_uid != os.geteuid() or (st.st_mode & 0o077):
        raise iface.SubjectError('subject root must be a private owned 0700 directory')
    if candidate.is_symlink() or not candidate.is_file():
        raise iface.SubjectError('subject database must be a regular file in the root')
    if candidate.stat().st_nlink != 1:
        raise iface.SubjectError('subject database must be singly linked')
    return candidate


def dispose_root(root: str | Path) -> None:
    '''Remove a disposable p5-cp03-* root created by this module.'''
    path = Path(root)
    tmp = Path(tempfile.gettempdir()).resolve()
    if (path.name.startswith(PRIVATE_ROOT_PREFIX)
            and path.resolve().parent == tmp and not path.is_symlink()):
        shutil.rmtree(path, ignore_errors=True)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(65536), b''):
            digest.update(chunk)
    return digest.hexdigest()


def build_greenhouse_subject(which: str = 'moving', *,
                             legacy_light: bool = False) -> dict:
    '''Copy a pinned frozen GreenhouseStore fixture into a private subject.'''
    if which not in GREENHOUSE_FIXTURES:
        raise iface.SubjectError('unknown frozen greenhouse fixture')
    filename, expected = GREENHOUSE_FIXTURES[which]
    backend = Path(__file__).resolve().parents[3]
    source = backend / 'tests' / 'fixtures' / filename
    if not source.is_file():
        raise iface.SubjectError('frozen greenhouse fixture missing from the checkout')
    actual = _sha256_file(source)
    if actual != expected:
        raise iface.SubjectError('frozen greenhouse fixture sha256 pin mismatch')
    root = make_private_root()
    db_path = root / 'greenhouse.sqlite3'
    shutil.copyfile(source, db_path)
    os.chmod(db_path, 0o600)
    if legacy_light:
        conn = sqlite3.connect(str(db_path), isolation_level=None)
        try:
            conn.execute('PRAGMA foreign_keys=ON')
            conn.execute('BEGIN IMMEDIATE')
            conn.execute('DROP TABLE light_samples')
            conn.execute(LEGACY_LIGHT_SAMPLES_DDL)
            conn.executemany('INSERT INTO light_samples VALUES (?,?,?,?)',
                             SYNTHETIC_LIGHT_ROWS)
            conn.execute('PRAGMA user_version=0')
            conn.execute('COMMIT')
        finally:
            conn.close()
    return {
        'family': iface.SCHEMA_GREENHOUSE_STORE,
        'root': root,
        'db_path': db_path,
        'fixture': which,
        'legacy_light': legacy_light,
        'source_sha256': expected,
    }


def _greenhouse_domain_rows(conn) -> None:  # pragma: no cover - documentation helper
    raise NotImplementedError


def build_cp02_subject() -> dict:
    '''Create the corrected CP02 candidate fixture in a private subject root.'''
    from scripts.parallel.p5_storage_auth import cp02_fixture_db as fx
    root = make_private_root()
    fixture = fx.create_fixture(root=root)
    db_path = fixture['db_path']
    conn = fx.open_connection(db_path)
    try:
        conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    finally:
        conn.close()
    return {
        'family': iface.SCHEMA_CP02_FIXTURE,
        'root': root,
        'db_path': db_path,
        'now_tick': fixture['now_tick'],
    }


def build_f02_subject() -> dict:
    '''Build a representative nonempty F02 simulation database via source APIs.'''
    from iot.f02_managed_database import ManagedSimulation
    from iot.f02_registry import (
        Binding, ChannelBinding, Registry, SyntheticAdministrator,
    )
    from iot.f02_sessions import Sessions
    from scripts.parallel.p5_storage_auth import cp01_fixture as fx

    sandbox = fx.make_private_sandbox()
    try:
        fx.provision_empty_f02(sandbox)
        with ManagedSimulation(sandbox, environment=fx.ENVIRONMENT) as lease:
            registry = fx.enroll_synthetic_device(lease)
            registry.create_tenant('p5-tenant-b')
            registry.register_plot('p5-tenant-b', 'p5-farm-b', 'p5-plot-b')
            registry.enroll_node('p5-tenant', 'p5-node-cam', 'camera')
            registry.register_credential('p5-node-cam', 'p5-principal-cam')
            registry.transition_credential('p5-node-cam', 1, 'active')
            registry.activate_binding(
                'p5-node-cam', Binding(heartbeat=True, camera_capture=True))
            registry.transition_node('p5-node-cam', 'active')
            # A retired-authority node: binding revoked, credential revoked,
            # node suspended; includes an older boot/session in history.
            registry.enroll_node('p5-tenant', 'p5-node-old', 'main')
            registry.register_credential('p5-node-old', 'p5-principal-old')
            registry.transition_credential('p5-node-old', 1, 'active')
            registry.activate_binding('p5-node-old', Binding(heartbeat=True))
            registry.transition_node('p5-node-old', 'active')
            registry.revoke_binding('p5-node-old')
            sessions = Sessions(registry)
            principal = fx.synthetic_principal()
            sessions.start_boot(principal, 'p5-boot-old', 'p5-session-old',
                                authorization=SyntheticAdministrator())
            sessions.revoke_session(principal, 'p5-session-old')
            registry.transition_node('p5-node-old', 'suspended')
            registry.transition_credential('p5-node-old', 1, 'revoked')
            # A second credential version on the primary node, then a final
            # active boot/session for the primary synthetic principal.
            version = registry.register_credential(fx.NODE_ID, 'p5-principal-v2')
            registry.transition_credential(fx.NODE_ID, version, 'active')
            sessions.start_boot(principal, fx.BOOT_ID, fx.SESSION_ID,
                                authorization=SyntheticAdministrator(), new_boot=True)
            authority = sessions.authorize_session(principal, fx.SESSION_ID)
            assert authority.session_id == fx.SESSION_ID
        source_db = sandbox / 'f02-simulation.sqlite3'
        root = make_private_root()
        db_path = root / 'f02.sqlite3'
        shutil.copyfile(source_db, db_path)
        os.chmod(db_path, 0o600)
        return {
            'family': iface.SCHEMA_F02_IOT,
            'root': root,
            'db_path': db_path,
            'environment': fx.ENVIRONMENT,
            'source_sha256': _sha256_file(db_path),
        }
    finally:
        fx.dispose_sandbox(sandbox)


def build_f03_subject() -> dict:
    '''Provision and populate an isolated F03 command ledger via source APIs.'''
    from iot.f03_authority import admit
    from iot.f03_ledger import cancel_command, submit
    from scripts.parallel.p5_storage_auth import cp01_f03_admission as f3

    root = make_private_root()
    lock = root / '.f02-b1-startup.lock'
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    try:
        conn = f3.provision_f03_ledger(root)
        try:
            scope = f3.resolved_scope()
            admit(scope=scope, authorization=f3.fixture_authorization())
            first = submit(conn, f3.pump_submission(request_id='p5-req-1',
                                                    operation_id='p5-op-1'),
                           now_utc=f3.NOW_UTC)
            second = submit(conn, f3.pump_submission(request_id='p5-req-2',
                                                     operation_id='p5-op-2'),
                            now_utc=f3.NOW_UTC)
            cancelled = cancel_command(conn, second.command.command_id,
                                       now_utc=f3.NOW_UTC,
                                       reason='SYNTHETIC_CANCELLED')
            if first.outcome != 'recorded' or second.outcome != 'recorded' or not cancelled:
                raise iface.SubjectError('F03 subject population did not record as expected')
            conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        finally:
            conn.close()
        return {
            'family': iface.SCHEMA_F03_LEDGER,
            'root': root,
            'db_path': root / 'f03_ledger.sqlite3',
            'environment': 'fixture',
        }
    except BaseException:
        dispose_root(root)
        raise


def build_subject(family: str, **options) -> dict:
    if family == iface.SCHEMA_GREENHOUSE_STORE:
        return build_greenhouse_subject(options.get('which', 'moving'),
                                        legacy_light=bool(options.get('legacy_light')))
    if family == iface.SCHEMA_F02_IOT:
        return build_f02_subject()
    if family == iface.SCHEMA_F03_LEDGER:
        return build_f03_subject()
    if family == iface.SCHEMA_CP02_FIXTURE:
        return build_cp02_subject()
    raise iface.UnknownSchemaError(f'unsupported subject family: {family!r}')


def dispose_subject(subject: dict) -> None:
    root = subject.get('root')
    if root is not None:
        dispose_root(root)


__all__ = [
    'PRIVATE_ROOT_PREFIX', 'GREENHOUSE_FIXTURES', 'LEGACY_LIGHT_SAMPLES_DDL',
    'SYNTHETIC_LIGHT_ROWS', 'make_private_root', 'assert_disposable_path',
    'dispose_root', 'build_greenhouse_subject', 'build_cp02_subject',
    'build_f02_subject', 'build_f03_subject', 'build_subject', 'dispose_subject',
]
