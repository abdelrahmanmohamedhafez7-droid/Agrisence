"""Experimental exclusive simulation lease, not a service or recovery tool.

The lease admits only B1-provisioned quiescent databases and leaves interrupted
ownership fail-closed. There is no general-purpose SQL or repin interface.
It does not establish anti-rollback or physical authentication.
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path
import copy
import threading

from iot.f02_b1_preflight import _private_sandbox, sandbox_startup_lock
from iot.f02_database import (
    DB_NAME, RECORD, ProvisioningError, _environment, _fingerprint, _now,
    _readonly_f02, _readonly, _record_read, _record_write, _reopen_locked, _writer,
)
from iot.f02_schema import MAX_SAFE, validate_schema


def _commit_connection(connection):
    connection.commit()


def _rollback_connection(connection):
    connection.rollback()


class ManagedSimulation:
    """Exclusive cooperating lease; context exit publishes only on clean close.

    The held lock spans admission through publication; its SQLite connection
    belongs exclusively to the entering process and thread. No generic SQL, repin,
    or recovery API is exposed. Incomplete runtime ownership requires separate
    reviewed recovery. An exception inside the context intentionally leaves an
    active/uncertain marker, even if a transaction has rolled back.
    """
    def __init__(self, directory: str | Path, *, environment: str, require_b23: bool = False):
        if type(require_b23) is not bool:raise ProvisioningError('invalid runtime profile')
        self._require_b23 = require_b23
        self._root = _private_sandbox(directory)
        self._environment = _environment(environment)
        self._lock = None
        self._conn = None
        self._pid = None
        self._entered = False
        self._active_record = None
        self._thread = None
        self._uncertain = False

    def __enter__(self):
        if self._entered:
            raise ProvisioningError('lease cannot be entered twice')
        self._entered = True
        self._pid = os.getpid()
        self._thread = threading.get_ident()
        self._lock = sandbox_startup_lock(self._root, blocking=False)
        self._lock.__enter__()
        try:
            _reopen_locked(self._root, self._environment)
            if self._require_b23:
                c = _readonly(self._root / DB_NAME)
                try:
                    from iot.f02_b23_validation import validate_boundary
                    from iot.f02_sessions import validate_replay
                    validate_boundary(c,required=True)
                    validate_replay(c,environment=self._environment)
                    if c.execute("SELECT status FROM iot_deployment WHERE mode='simulation' AND environment=?",(self._environment,)).fetchone()!=('active',):
                        raise ProvisioningError('deployment inactive')
                finally:c.close()
            record = _record_read(self._root / RECORD)
            prior = record.get('managed_runtime')
            generation = 1 if prior is None else prior['generation'] + 1
            if generation > MAX_SAFE:
                raise ProvisioningError('managed generation exhausted')
            # This record precedes opening a writer and any authorized mutation.
            # It intentionally invalidates B1 reopen until clean publication.
            record['managed_runtime'] = {'state': 'active', 'generation': generation,
                                         'opened_at_utc': _now()}
            _record_write(self._root, RECORD, record)
            self._active_record = copy.deepcopy(record)
            self._conn = _writer(self._root / DB_NAME)
            if self._conn.execute('PRAGMA journal_mode').fetchone()[0].lower() != 'wal':
                raise ProvisioningError('managed database is not WAL')
            if self._conn.execute('PRAGMA user_version').fetchone()[0] != 2:
                raise ProvisioningError('unsupported vent schema version')
            validate_schema(self._conn, expected_environment=self._environment)
            from iot.f02_registry_extension import validate_extension
            validate_extension(self._conn)
            from iot.f02_b23_validation import validate_boundary
            if validate_boundary(self._conn):
                from iot.f02_sessions import validate_replay
                validate_replay(self._conn,environment=self._environment)
            return self
        except BaseException:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
            self._lock.__exit__(None, None, None)
            self._lock = None
            raise

    def _owned_connection(self, *, allow_uncertain=False):
        """Centralized runtime profile, liveness, thread and uncertainty gate."""
        if (not self._entered or self._conn is None or self._lock is None or
            not isinstance(self._active_record,dict) or self._active_record.get('state')!='ready' or
            self._active_record.get('environment')!=self._environment or
            not isinstance(self._active_record.get('managed_runtime'),dict) or
            self._active_record['managed_runtime'].get('state')!='active' or
            self._pid != os.getpid() or self._thread != threading.get_ident() or type(self._require_b23) is not bool):
            raise ProvisioningError('managed simulation lease required')
        if self._uncertain and not allow_uncertain:
            raise ProvisioningError('uncertain runtime ownership')
        try:
            self._conn.in_transaction  # closed connections raise before any operation
        except sqlite3.ProgrammingError as exc:
            self._uncertain=True
            raise ProvisioningError('managed connection is closed') from exc
        if not allow_uncertain:
            try:
                profile = (self._conn.execute('PRAGMA foreign_keys').fetchone(),
                           self._conn.execute('PRAGMA ignore_check_constraints').fetchone(),
                           self._conn.execute('PRAGMA query_only').fetchone(),
                           self._conn.execute('PRAGMA synchronous').fetchone(),
                           self._conn.execute('PRAGMA journal_mode').fetchone(),
                           self._conn.execute('PRAGMA user_version').fetchone())
                if profile[:4] != ((1,), (0,), (0,), (2,)) or profile[4][0].lower() != 'wal' or profile[5] != (2,):
                    raise ProvisioningError('invalid managed SQLite runtime profile')
            except BaseException:
                self._uncertain=True
                raise
        return self._conn

    def extension_connection(self, *, require_extension=True):
        """Owned connection gated on exact F02-C admission.

        C05: validation must precede workload mutation, not only follow it. The
        existing ``_owned_connection`` gate still applies (runtime profile, thread,
        process, uncertainty); this adds the extension admission on top.

        ``require_extension=False`` is reserved for the installation path, where the
        extension legitimately does not exist yet.
        """
        c = self._owned_connection()
        import iot.f02c_schema as f02c_schema
        if require_extension:
            # A wholly-absent extension is not distinguishable from a legitimate
            # never-installed database by inspection alone, so the F02-C workload
            # boundary states the requirement explicitly instead of inferring it.
            if not f02c_schema.extension_present(c):
                raise ProvisioningError(
                    'F02-C extension required but absent at a required boundary')
            f02c_schema.validate_extension(c, required=True)
        return c

    def _commit(self):
        """Commit error leaves ownership uncertain even if rollback succeeds."""
        c=self._owned_connection()
        try:
            _commit_connection(c)
        except BaseException:
            self._uncertain=True
            raise

    def _rollback(self):
        c=self._owned_connection(allow_uncertain=True)
        try:
            _rollback_connection(c)
        except BaseException:
            self._uncertain=True
            raise

    def install_registry_extension(self, *, _fail_at=None):
        """Explicitly add the reviewed simulation registry extension once."""
        c=self._owned_connection()
        from iot.f02_registry_extension import _install_extension
        _install_extension(c, expected_environment=self._environment, commit=self._commit, rollback=self._rollback, fail_at=_fail_at)

    def install_b23_from_verified_v1(self, *, _fail_at=None):
        """Atomically classify existing v1 history before either extension exists."""
        c=self._owned_connection()
        from iot.f02_b23_validation import _install_from_verified_v1
        _install_from_verified_v1(c, environment=self._environment, commit=self._commit, rollback=self._rollback, fail_at=_fail_at)

    def install_f02c_extension(self, *, _fail_at=None):
        """Explicitly add the reviewed F02-C projection extension once.

        Additive only. The extension lives in its own ``f02c_*`` namespace, which
        every accepted validator is blind to by construction (they are all
        prefix-filtered), so nothing here relaxes a prior admission predicate.
        """
        c = self.extension_connection(require_extension=False)
        import iot.f02c_schema as ext
        ext.install_extension(c, installed_at_utc=_now(),
                              commit=self._commit, rollback=self._rollback,
                              _fail_at=_fail_at)

    def install_b23_boundary(self, *, _fail_at=None):
        """Explicitly establish the B2.3 history-validation boundary."""
        c=self._owned_connection()
        from iot.f02_b23_validation import _install_boundary
        _install_boundary(c, environment=self._environment, commit=self._commit, rollback=self._rollback, fail_at=_fail_at)

    def __exit__(self, typ, value, tb):
        if self._pid != os.getpid() or self._thread != threading.get_ident():
            raise ProvisioningError('lease must close on its owner process and thread')
        try:
            if self._uncertain:
                raise ProvisioningError('uncertain commit; runtime cannot publish')
            if self._conn is not None:
                self._owned_connection()
                if self._conn.in_transaction:
                    self._rollback()
                    if typ is None:
                        raise ProvisioningError('unowned transaction at shutdown')
                if typ is None:
                    validate_schema(self._conn, expected_environment=self._environment)
                    from iot.f02_registry_extension import validate_extension
                    validate_extension(self._conn)
                    # Conditional by design: a database that never adopted the F02-C
                    # extension is unaffected, while one that adopted it and lost or
                    # altered part of it must not publish silently.
                    import iot.f02c_schema as f02c_schema
                    if f02c_schema.extension_present(self._conn):
                        f02c_schema.validate_extension(self._conn)
                    from iot.f02_b23_validation import validate_boundary
                    if validate_boundary(self._conn):
                        from iot.f02_sessions import validate_replay
                        validate_replay(self._conn,environment=self._environment)
                    result = self._conn.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()
                    if result is None or result[0] != 0 or result[1] != result[2]:
                        raise ProvisioningError('WAL checkpoint incomplete')
                self._conn.close()
                self._conn = None
            if typ is None:
                path = self._root / DB_NAME
                digest = _readonly_f02(path, self._environment)
                fingerprint = _fingerprint(path)
                if fingerprint['sha256'] != digest:
                    raise ProvisioningError('database changed while closing')
                record = _record_read(self._root / RECORD)
                active = record.get('managed_runtime')
                if (record != self._active_record or not isinstance(active, dict) or
                    active.get('state') != 'active' or type(active.get('generation')) is not int):
                    raise ProvisioningError('runtime record changed during ownership')
                record['published_fingerprint'] = fingerprint
                record['managed_runtime'] = {'state': 'clean', 'generation': active['generation'],
                                             'closed_at_utc': _now()}
                _record_write(self._root, RECORD, record)
        finally:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
            if self._lock is not None:
                self._lock.__exit__(None, None, None)
                self._lock = None
        return False
