"""Isolated F02-B1.3 simulation provisioning; not a production DB service.

Only private POSIX sandboxes under /tmp are supported. No caller-selected
source path, live application startup, enrollment or ingestion. Cooperating
participants must hold the shared sandbox flock; older or hostile binaries are
outside this trust model. Published databases are quiescent-only in B1.3.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
import re
from pathlib import Path
import sqlite3
import stat
import tempfile
from typing import Callable
from urllib.parse import quote

from iot.f01_contracts import Deployment
from iot.f02_b1_preflight import (
    _file_identity, _hash, _private_sandbox, _reject_sidecars,
    _without_symlinks, inspect_quiescent_snapshot, sandbox_startup_lock,
)
from iot.f02_schema import SchemaError, _valid_utc_timestamp, install_schema, validate_schema
from services.persistence import GreenhouseStore


class ProvisioningError(RuntimeError):
    pass


DB_NAME = 'f02-simulation.sqlite3'
RECORD = '.f02-provision.json'
RECOVERY_GUARD = '.f02-recovery-guard.json'
SOURCE = 'synthetic-pre-f02.sqlite3'
SOURCE_RECORD = '.f02-synthetic-source.json'
FIXTURES = {
    'moving': ('vent_legacy_v1_moving.sqlite3', 'fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8'),
    'awaiting': ('vent_legacy_v1_awaiting.sqlite3', '616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c'),
}
_FIXTURE_DIR = Path(__file__).resolve().parents[1] / 'tests' / 'fixtures'


def _environment(environment: str) -> str:
    try:
        Deployment('simulation', environment)
    except (TypeError, ValueError) as exc:
        raise ProvisioningError('invalid simulation environment') from exc
    return environment


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='microseconds').replace('+00:00','Z')


def _private_file(path: Path) -> None:
    _without_symlinks(path)
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or s.st_uid != os.geteuid() or s.st_mode & 0o077:
        raise ProvisioningError('sandbox file must be private, owned and singly linked')


def _create_exclusive(path: Path) -> None:
    flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os,'O_NOFOLLOW',0) | getattr(os,'O_CLOEXEC',0)
    try:
        fd = os.open(path, flags, 0o600)
    except OSError as exc:
        raise ProvisioningError('destination already exists or cannot be created safely') from exc
    os.close(fd)


def _record_read(path: Path) -> dict:
    try:
        _private_file(path)
        if path.stat().st_size > 16384:
            raise ProvisioningError('provisioning record too large')
        flags = os.O_RDONLY | getattr(os,'O_NOFOLLOW',0) | getattr(os,'O_CLOEXEC',0)
        fd = os.open(path, flags)
        def unique_pairs(pairs):
            result={}
            for key,value in pairs:
                if key in result:raise ValueError('duplicate record field')
                result[key]=value
            return result
        with os.fdopen(fd, 'r', encoding='utf-8') as f:
            record = json.load(f, object_pairs_hook=unique_pairs)
        if not isinstance(record,dict):
            raise ProvisioningError('malformed provisioning record')
        return record
    except (OSError, ValueError) as exc:
        raise ProvisioningError('missing or malformed trusted provisioning record') from exc


def _record_write(root: Path, name: str, record: dict) -> None:
    # Atomic replace is coordinated under flock. Records are external to the
    # mutable IoT DB; they are not protected against malicious same-UID code.
    path = root / name
    if path.exists() or path.is_symlink():
        _private_file(path)
    fd, tmp = tempfile.mkstemp(prefix='.f02-record-', dir=root)
    try:
        os.fchmod(fd,0o600)
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(record,f,sort_keys=True,separators=(',',':'))
            f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
        dfd = os.open(root,os.O_RDONLY | os.O_DIRECTORY)
        try: os.fsync(dfd)
        finally: os.close(dfd)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def _readonly(path: Path) -> sqlite3.Connection:
    # Only for sandbox/fixture snapshots known quiescent by protocol, with no
    # sidecars. immutable never reads WAL: DO NOT use with live WAL databases.
    _reject_sidecars(path)
    c = sqlite3.connect('file:'+quote(str(path),safe='/')+'?mode=ro&immutable=1',uri=True,timeout=10)
    try:
        c.execute('PRAGMA foreign_keys=ON');c.execute('PRAGMA query_only=ON')
        return c
    except BaseException:
        c.close();raise


def _writer(path: Path) -> sqlite3.Connection:
    c = sqlite3.connect(str(path),timeout=10)
    try:
        c.execute('PRAGMA foreign_keys=ON');c.execute('PRAGMA busy_timeout=10000')
        c.execute('PRAGMA synchronous=FULL');c.execute('PRAGMA ignore_check_constraints=OFF')
        return c
    except BaseException:
        c.close();raise


class _ClosingConnection(sqlite3.Connection):
    def __exit__(self, typ, value, tb):
        try: return super().__exit__(typ,value,tb)
        finally: self.close()


class _ClosingGreenhouseStore(GreenhouseStore):
    """Same initializer/pragmas, but closes its connection on context exit."""
    def _connect(self):
        c = sqlite3.connect(str(self.db_path),timeout=10,factory=_ClosingConnection)
        try:
            c.row_factory = sqlite3.Row
            c.execute('PRAGMA foreign_keys=ON');c.execute('PRAGMA busy_timeout=10000');c.execute('PRAGMA synchronous=FULL');c.execute('PRAGMA ignore_check_constraints=OFF')
            return c
        except BaseException:
            c.close();raise


def _fingerprint(path: Path) -> dict:
    _private_file(path);_reject_sidecars(path)
    dev,ino,size,_,_ = _file_identity(path)
    return {'device':dev,'inode':ino,'size':size,'sha256':_hash(path)}


def _is_digest(value: object) -> bool:
    return isinstance(value,str) and re.fullmatch(r'[0-9a-f]{64}',value) is not None


def _verify_fingerprint(path: Path, fingerprint: object) -> None:
    if (not isinstance(fingerprint,dict) or set(fingerprint)!={'device','inode','size','sha256'} or
        any(type(fingerprint.get(k)) is not int or fingerprint[k]<0 for k in ('device','inode','size')) or
        not _is_digest(fingerprint.get('sha256')) or _fingerprint(path) != fingerprint):
        raise ProvisioningError('file identity or trusted fingerprint mismatch')


def _backup(source: Path, dest: Path) -> None:
    if os.path.samefile(source,dest):
        raise ProvisioningError('source and destination must differ')
    s = _readonly(source)
    try:
        d = _writer(dest)
        try: s.backup(d)
        finally: d.close()
    finally: s.close()


def _readonly_f02(path: Path, environment: str) -> str:
    before = _file_identity(path);before_hash = _hash(path)
    # Immutable SQLite reports DELETE journal mode even for a WAL header;
    # inspect the persistent read/write-version bytes before opening.
    with path.open('rb') as f:
        header=f.read(20)
    if len(header)!=20 or header[:16]!=b'SQLite format 3\x00' or header[18:20]!=b'\x02\x02':
        raise ProvisioningError('simulation database must retain WAL format')
    c = _readonly(path)
    try:
        c.execute('PRAGMA foreign_keys=ON');c.execute('PRAGMA query_only=ON')
        if c.execute('PRAGMA user_version').fetchone()[0] != 2:
            raise ProvisioningError('unsupported vent user_version')
        validate_schema(c,expected_environment=environment)
        from iot.f02_registry_extension import validate_extension
        validate_extension(c)
        from iot.f02_b23_validation import validate_boundary
        if validate_boundary(c):
            from iot.f02_sessions import validate_replay
            validate_replay(c,environment=environment)
    except (sqlite3.DatabaseError, SchemaError) as exc:
        raise ProvisioningError('invalid or incompatible IoT schema') from exc
    finally: c.close()
    _reject_sidecars(path)
    if _file_identity(path) != before or _hash(path) != before_hash:
        raise ProvisioningError('database changed during read-only validation')
    return before_hash


def _fixture(which: str) -> tuple[Path,str]:
    if not isinstance(which,str) or which not in FIXTURES:
        raise ProvisioningError('unknown frozen fixture')
    name,expected = FIXTURES[which]
    path = _without_symlinks(_FIXTURE_DIR / name)
    _file_identity(path);_reject_sidecars(path)
    if _hash(path)!=expected:
        raise ProvisioningError('frozen source hash mismatch')
    return path,expected


def _check_empty_destination(root: Path) -> None:
    for name in (DB_NAME, RECORD, RECOVERY_GUARD):
        p=root/name
        if p.exists() or p.is_symlink():
            raise ProvisioningError('destination already exists or is quarantined')
    _reject_sidecars(root/DB_NAME)


def _fault(actual: str, selected: str | None) -> None:
    if selected == actual:
        raise RuntimeError('synthetic provisioning failure: '+actual)


def _initialize(root: Path, environment: str, provenance: dict, *, fresh: bool, fail_at: str | None) -> Path:
    path=root/DB_NAME
    state={'format':1,'state':'initializing','environment':environment,'provenance':provenance,
           'lifecycle':[{'stage':'allocated','at_utc':_now()}]}
    def stage(name):
        state['lifecycle'].append({'stage':name,'at_utc':_now()})
        _record_write(root,RECORD,state)
    _record_write(root,RECORD,state)
    try:
        if not fresh:
            inspection=inspect_quiescent_snapshot(path,sandbox_root=root)
            state['pre_domain_snapshot_sha256']=inspection.sha256
            stage('preflighted')
        _fault('before_domain',fail_at)
        _ClosingGreenhouseStore(path)
        stage('domain_initialized')
        _fault('after_domain',fail_at)
        c=_writer(path)
        try:
            # install_schema owns BEGIN IMMEDIATE and rechecks vent version
            # and the IoT namespace inside the authoritative transaction.
            install_schema(c,migrated_at_utc=_now(),expected_user_version=2,
                _fail_at=fail_at if fail_at and (fail_at.startswith('ddl:') or fail_at in ('before_marker','after_marker')) else None)
            stage('schema_installed')
            _fault('after_schema',fail_at)
            c.execute('BEGIN IMMEDIATE')
            try:
                if c.execute('PRAGMA user_version').fetchone()[0] != 2:
                    raise ProvisioningError('vent user_version changed')
                validate_schema(c)
                c.execute("INSERT INTO iot_deployment(mode,environment,status,created_at_utc) VALUES ('simulation',?,'active',?)",(environment,_now()))
                validate_schema(c,expected_environment=environment)
                c.commit()
            except BaseException:
                if c.in_transaction:c.rollback()
                raise
        finally:c.close()
        stage('deployment_initialized')
        _fault('before_publish',fail_at)
        validated_hash=_readonly_f02(path,environment)
        stage('validated')
        published_fingerprint=_fingerprint(path)
        if published_fingerprint['sha256'] != validated_hash:
            raise ProvisioningError('database changed between validation and publication')
        state['state']='ready';state['published_fingerprint']=published_fingerprint
        stage('published')
        return path
    except BaseException:
        # A quarantined destination is never reopened or silently retried. An
        # operator starts over in a new sandbox, preserving forensic evidence.
        state['state']='quarantined';state['failure_stage']=fail_at or 'initialization_error'
        try:_record_write(root,RECORD,state)
        except Exception: pass  # an absent/incomplete record is also rejected
        raise


def create_new(directory: str | Path, *, environment: str, _fail_at: str | None = None) -> Path:
    root=_private_sandbox(directory);environment=_environment(environment)
    with sandbox_startup_lock(root):
        _check_empty_destination(root)
        # Publish a fail-closed provisioning intent before exposing the new
        # database filename. Direct domain openers must not initialize a
        # partially provisioned F02 between exclusive creation and schema install.
        provenance={'kind':'fresh_exclusive'}
        _record_write(root,RECORD,{'format':1,'state':'initializing',
                                   'environment':environment,'provenance':provenance})
        try:
            _create_exclusive(root/DB_NAME)
            return _initialize(root,environment,provenance,fresh=True,fail_at=_fail_at)
        except BaseException:
            try:
                current=_record_read(root/RECORD)
                if current.get('state')=='initializing':
                    current['state']='quarantined'
                    _record_write(root,RECORD,current)
            except Exception: pass  # incomplete or absent also refuses admission
            raise


def create_synthetic_source(directory: str | Path, *, builder: Callable[[sqlite3.Connection],None]) -> None:
    """Trusted synthetic harness only; construct and pin a consistent backup.

    The builder receives a *new disposable* domain SQLite connection, not a
    production path. Its callback must only create synthetic history.
    """
    root=_private_sandbox(directory)
    if not callable(builder):raise ProvisioningError('trusted synthetic builder required')
    with sandbox_startup_lock(root):
        work=root/'synthetic-working.sqlite3';snapshot=root/SOURCE;rec=root/SOURCE_RECORD
        for path in (work,snapshot,rec):
            if path.exists() or path.is_symlink():raise ProvisioningError('synthetic source already exists')
        _create_exclusive(work)
        _ClosingGreenhouseStore(work)
        source=_writer(work);target=None
        try:
            builder(source);source.commit()
            _create_exclusive(snapshot);target=_writer(snapshot)
            source.backup(target)
            # Quiesce the *copy*, not a live WAL main-file copy.
            target.execute('PRAGMA journal_mode=DELETE')
        finally:
            if target is not None:target.close()
            source.close()
        inspection=inspect_quiescent_snapshot(snapshot,sandbox_root=root)
        fingerprint=_fingerprint(snapshot)
        if fingerprint['sha256'] != inspection.sha256:
            raise ProvisioningError('synthetic source changed during publication')
        _record_write(root,SOURCE_RECORD,{'format':1,'state':'ready','kind':'synthetic_harness_backup',
            'fingerprint':fingerprint,'snapshot_sha256':inspection.sha256})


def migrate_copy(directory: str | Path, *, environment: str, source: str,
                 authorized: bool, _fail_at: str | None = None) -> Path:
    root=_private_sandbox(directory);environment=_environment(environment)
    if authorized is not True:raise ProvisioningError('explicit migration authorization required')
    with sandbox_startup_lock(root):
        _check_empty_destination(root)
        if source == 'synthetic':
            src=root/SOURCE;record=_record_read(root/SOURCE_RECORD)
            if type(record.get('format')) is not int or record['format']!=1 or record.get('state')!='ready' or record.get('kind')!='synthetic_harness_backup' or not _is_digest(record.get('snapshot_sha256')):
                raise ProvisioningError('synthetic provenance not ready')
            _verify_fingerprint(src,record.get('fingerprint'))
            src_inspection=inspect_quiescent_snapshot(src,sandbox_root=root)
            if src_inspection.sha256 != record.get('snapshot_sha256'):
                raise ProvisioningError('synthetic provenance hash mismatch')
            source_hash=src_inspection.sha256
        else:
            src,source_hash=_fixture(source)
        # As with fresh creation, make partial provisioning visible before
        # exposing the destination; no direct domain initializer may race the copy.
        _record_write(root,RECORD,{'format':1,'state':'initializing',
                                   'environment':environment,
                                   'provenance':{'kind':source,'source_sha256':source_hash}})
        dest=root/DB_NAME
        try:
            _create_exclusive(dest)
            _backup(src,dest)
            if _hash(src)!=source_hash:raise ProvisioningError('source changed during copy')
            return _initialize(root,environment,{'kind':source,'source_sha256':source_hash},fresh=False,fail_at=_fail_at)
        except BaseException:
            try:
                current=_record_read(root/RECORD)
                if current.get('state')=='initializing':
                    current['state']='quarantined'
                    _record_write(root,RECORD,current)
            except Exception: pass  # incomplete or absent also refuses admission
            raise


def _verify_f02_coupled_recovery(root: Path, record: dict) -> None:
    """Enforce fail-closed coupled F02/F03 recovery guard and authoritative completion."""
    import hashlib
    from iot import f03_schema

    def refuse(message: str) -> None:
        raise ProvisioningError('coupled recovery: ' + message)

    try:
        guard = f03_schema._read_private_json_file(
            root, RECOVERY_GUARD, max_bytes=65536, label='F02 recovery guard')
    except Exception as exc:
        raise ProvisioningError('coupled recovery: F02 recovery guard invalid') from exc
    if type(guard) is not dict or guard.get('format') != 'f02-coupled-recovery-guard/1':
        refuse('missing or malformed F02 recovery guard')
    if guard.get('phase') != 'baseline_published':
        refuse('recovery is incomplete; F02 admission refused')
    coupled = record.get('coupled_recovery')
    if (type(coupled) is not dict or coupled.get('format') != 'f02-coupled-recovery-binding/1' or
            coupled.get('f03_root') != guard.get('f03_root') or
            coupled.get('f03_identity') != guard.get('f03_identity') or
            coupled.get('journal_tail_sha256') != guard.get('entry_sha256') or
            coupled.get('latest_authorization_id') != guard.get('authorization_id') or
            coupled.get('baseline_sha256') != guard.get('baseline_sha256') or
            not isinstance(coupled.get('history'), list) or not coupled['history'] or
            coupled['history'][-1].get('entry_sha256') != guard.get('entry_sha256') or
            coupled['history'][-1].get('baseline_sha256') != guard.get('baseline_sha256')):
        refuse('F02 provisioning record missing or inconsistent coupled recovery binding')
    baseline = guard.get('baseline')
    if (type(baseline) is not dict or
            hashlib.sha256(f03_schema._canonical_json_bytes(baseline)).hexdigest() != guard.get('baseline_sha256')):
        refuse('F02 guard baseline digest mismatch')
    f02_id = list(_file_identity(root / DB_NAME)[:2])
    if (guard.get('f02_root') != str(root) or guard.get('f02_identity') != f02_id or
            baseline.get('f02_root') != str(root) or baseline.get('f02_identity') != f02_id):
        refuse('F02 database identity mismatch against coupled recovery guard')

    # Check the SINGLE AUTHORITATIVE COMPLETION DECISION in F03 read-only (no F03 lock).
    try:
        f03_root = f03_schema._check_owned_directory(guard.get('f03_root'))
        journal, journal_tail = f03_schema._read_recovery_journal(f03_root)
    except Exception as exc:
        raise ProvisioningError('coupled recovery: authoritative F03 journal incomplete or invalid') from exc
    if journal is None or journal_tail is None:
        refuse('authoritative F03 recovery journal missing')
    tail_entry = journal['entries'][-1]
    for field in ('authorization_id', 'authority_sha256', 'review_sha256', 'state_sha256',
                  'intent_sha256', 'baseline_sha256', 'entry_sha256'):
        if guard.get(field) != tail_entry.get(field):
            refuse(f'F02 guard disagrees with authoritative F03 journal on {field}')

    # Check peer F03 guard, ledger identity, and ownership record read-only.
    try:
        f03_guard = f03_schema._read_private_json_file(
            f03_root, f03_schema.RECOVERY_GUARD, max_bytes=65536, label='peer F03 recovery guard')
        f03_record = f03_schema._read_private_json_file(
            f03_root, f03_schema.OWNERSHIP_RECORD, max_bytes=65536, label='peer F03 ownership record')
    except Exception as exc:
        raise ProvisioningError('coupled recovery: peer F03 recovery records invalid') from exc
    if (type(f03_guard) is not dict or f03_guard.get('format') != 'f03-coupled-recovery-guard/1' or
            f03_guard.get('phase') != 'baseline_published'):
        refuse('missing or incomplete peer F03 recovery guard')
    for field in ('authorization_id', 'authority_sha256', 'review_sha256', 'state_sha256',
                  'intent_sha256', 'baseline_sha256', 'entry_sha256',
                  'f03_root', 'f03_identity', 'f02_root', 'f02_identity', 'baseline'):
        if f03_guard.get(field) != guard.get(field):
            refuse(f'peer F03 guard disagrees with F02 guard on {field}')
    try:
        f03_st = (f03_root / f03_schema.LEDGER_FILENAME).lstat()
    except OSError as exc:
        raise ProvisioningError('coupled recovery: peer F03 ledger missing') from exc
    if not stat.S_ISREG(f03_st.st_mode) or [f03_st.st_dev, f03_st.st_ino] != guard.get('f03_identity'):
        refuse('peer F03 ledger identity mismatch')
    if (type(f03_record) is not dict or
            f03_record.get('state') not in ('recovered', 'active', 'released') or
            f03_record.get('recovery_journal_tail') != journal_tail or
            not isinstance(f03_record.get('coupled_recovery'), dict) or
            f03_record['coupled_recovery'].get('journal_tail_sha256') != journal_tail or
            f03_record['coupled_recovery'].get('baseline_sha256') != guard['baseline_sha256'] or
            f03_record['coupled_recovery'].get('f02_root') != str(root) or
            f03_record['coupled_recovery'].get('f02_identity') != f02_id):
        refuse('peer F03 ownership record missing or inconsistent coupled recovery binding')
    if f03_record.get('state') == 'recovered' and f03_record.get('fingerprint') != baseline.get('f03_fingerprint'):
        refuse('peer F03 recovered baseline fingerprint contradicts guard')

    runtime = record.get('managed_runtime')
    rec_gen = baseline.get('f02_recovered_generation')
    if type(runtime) is not dict or type(rec_gen) is not int or type(runtime.get('generation')) is not int:
        refuse('F02 managed runtime metadata malformed')
    if runtime.get('state') == 'recovered':
        if (set(runtime) != {'state', 'generation', 'recovered_at_utc',
                             'recovery_entry_sha256', 'recovery_authorization_id'} or
                not 1 <= runtime['generation'] <= 9007199254740991 or
                not _valid_utc_timestamp(runtime.get('recovered_at_utc')) or
                runtime['generation'] != rec_gen or
                runtime.get('recovery_entry_sha256') != journal_tail or
                runtime.get('recovery_authorization_id') != guard['authorization_id'] or
                record.get('published_fingerprint') != baseline.get('f02_published_fingerprint')):
            refuse('F02 recovered baseline contradicts coupled recovery baseline')
    elif runtime.get('state') == 'clean':
        if (set(runtime) != {'state', 'generation', 'closed_at_utc'} or
                not 1 <= runtime['generation'] <= 9007199254740991 or
                not _valid_utc_timestamp(runtime.get('closed_at_utc')) or
                runtime['generation'] <= rec_gen):
            refuse('F02 post-recovery clean runtime metadata invalid')
    else:
        raise ProvisioningError('runtime ownership interrupted or malformed')


def _reopen_locked(root: Path, environment: str) -> Path:
    """Validate B1 provenance while caller owns the sandbox lock."""
    record=_record_read(root/RECORD)
    runtime=record.get('managed_runtime')
    guard_path=root/RECOVERY_GUARD
    coupled_mode=(guard_path.exists() or guard_path.is_symlink() or
                  'coupled_recovery' in record or
                  (isinstance(runtime,dict) and runtime.get('state')=='recovered'))
    if coupled_mode:
        _verify_f02_coupled_recovery(root, record)
    elif runtime is not None:
        if (not isinstance(runtime,dict) or set(runtime)!={'state','generation','closed_at_utc'} or
            runtime.get('state')!='clean' or type(runtime.get('generation')) is not int or
            not 1<=runtime['generation']<=9007199254740991 or not _valid_utc_timestamp(runtime.get('closed_at_utc'))):
            raise ProvisioningError('runtime ownership interrupted or malformed')
    if type(record.get('format')) is not int or record['format']!=1 or record.get('state')!='ready' or record.get('environment')!=environment:
        raise ProvisioningError('missing, incomplete, or mismatched provisioning history')
    provenance=record.get('provenance')
    if not isinstance(provenance,dict) or provenance.get('kind') not in ('fresh_exclusive','moving','awaiting','synthetic'):
        raise ProvisioningError('unknown provisioning provenance')
    kind=provenance['kind']
    expected_stages=['allocated']+([] if kind=='fresh_exclusive' else ['preflighted'])+['domain_initialized','schema_installed','deployment_initialized','validated','published']
    lifecycle=record.get('lifecycle')
    if (not isinstance(lifecycle,list) or len(lifecycle)!=len(expected_stages) or
        any(not isinstance(item,dict) or set(item)!={'stage','at_utc'} or item['stage']!=expected or not _valid_utc_timestamp(item['at_utc'])
            for item,expected in zip(lifecycle,expected_stages))):
        raise ProvisioningError('missing or malformed initialization lifecycle')
    if kind == 'fresh_exclusive':
        if set(provenance)!={'kind'} or 'pre_domain_snapshot_sha256' in record:
            raise ProvisioningError('malformed fresh provenance')
    else:
        if set(provenance)!={'kind','source_sha256'} or not _is_digest(provenance.get('source_sha256')) or not _is_digest(record.get('pre_domain_snapshot_sha256')):
            raise ProvisioningError('missing copy provenance history')
        if kind in FIXTURES and provenance['source_sha256'] != FIXTURES[kind][1]:
            raise ProvisioningError('fixture provenance mismatch')
        if kind == 'synthetic':
            source_record=_record_read(root/SOURCE_RECORD)
            if (type(source_record.get('format')) is not int or source_record['format']!=1 or
                source_record.get('state')!='ready' or source_record.get('kind')!='synthetic_harness_backup' or
                source_record.get('snapshot_sha256')!=provenance['source_sha256']):
                raise ProvisioningError('missing synthetic source history')
            _verify_fingerprint(root/SOURCE,source_record.get('fingerprint'))
    path=root/DB_NAME
    _verify_fingerprint(path,record.get('published_fingerprint'))
    validated_hash=_readonly_f02(path,environment)
    _verify_fingerprint(path,record.get('published_fingerprint'))
    if validated_hash != record['published_fingerprint']['sha256']:
        raise ProvisioningError('database changed after validation')
    return path


def reopen(directory: str | Path, *, environment: str) -> Path:
    root=_private_sandbox(directory);environment=_environment(environment)
    with sandbox_startup_lock(root):
        return _reopen_locked(root,environment)
