'''CP04 lane-local restored-authority activation gate (Directive 05 correction).

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` /
``NOT_PRODUCTION_AUTHENTICATION`` / ``NOT_SHARED_API_IMPLEMENTATION``.

Why this module exists
----------------------

The CP04 restore candidate classifies restored authority (PENDING /
VERIFIED_EQUALS_CURRENT / REFUSED_...), but before this correction the
classification was only a label in the restore record: the restored database
itself remained directly usable through the supported CP02 candidate operations
(``op_list`` / ``op_detail`` / ``op_download`` / ``op_export`` /
``op_nested_lookup`` / ``op_history`` / ``op_paginate`` / ``op_update`` /
``op_delete``).  A pending restored snapshot could therefore authorize
protected operations.

The correction binds a VERSIONED activation marker to the restored subject
itself and enforces it at the common actual CP02 enforcement boundary
(``cp02_authorization._authorize``).  This module owns the marker vocabulary
and the read/write/derive logic; ``cp04_restore`` writes the marker when a
restore is exposed, and ``cp02_authorization`` consults it on every decision.

Marker storage: ``PRAGMA application_id``
-----------------------------------------

SQLite's database header carries a 32-bit "application id" field (SQLite's
own documented file-format field, default 0).  It is chosen deliberately:

  * it is TRANSACTIONAL (a rollback restores the previous value);
  * it persists with the database file across close/reopen and across
    journal-mode changes (WAL / DELETE);
  * it is NOT a schema object (it does not appear in ``sqlite_master``), so
    the accepted CP03/CP04 exact object-set validation
    (``validate_source`` / ``validate_candidate_destination``) and the CP04
    snapshot digests (logical digest, schema identity, manifest) are
    unaffected by the marker;
  * it requires no second ledger, no alternate identity store and no
    schema weakening.

Encodings (version 1, 32-bit)::

    bits 31..16  magic 0x5035 ('P5')
    bits 15..8   marker version (1)
    bits  7..0   activation state
                 1 = PENDING_AUTHORITATIVE_RECONCILIATION            (quarantine)
                 2 = ACTIVE_RESTORED_AUTHORITY_EQUALS_CURRENT_FIXTURE
                 3 = STRUCTURAL_ONLY_NON_CP02_FAMILY_RESTORE

A value of 0 means "no lane-local restore marker": an ordinary, non-restored
subject (the accepted CP02 fixture default) keeps its supported behavior
unchanged.  Any other non-zero value - an unknown magic, an unknown version,
an unknown state, an out-of-range state, or a value that cannot be read - is
AMBIGUOUS and FAILS CLOSED at the gate.  A restored-layout subject
(``p5-cp04-restore-*/restored.sqlite3``) whose marker is absent (0) also
FAILS CLOSED: activation information is required for a restored subject.

Gate semantics (fail-closed)
----------------------------

The gate is evaluated at the common actual CP02 enforcement boundary on every
decision (it is never cached):

  * PENDING / STRUCTURAL_ONLY / AMBIGUOUS / ABSENT marker -> deny every
    protected CP02 operation with ``DENY_RESTORED_AUTHORITY_NOT_ACTIVATED``
    (public class ``forbidden``); no data and no protected mutation;
  * ACTIVE_EQUALS_CURRENT marker -> the ordinary CP02 authorization pipeline
    runs unchanged.  The marker NEVER grants authority: revoked memberships,
    revoked grants, inactive principals and cross-tenant scope still deny
    through the normal membership/grant/hierarchy resolution;
  * no marker (0) on a non-restored subject -> ordinary CP02 behavior,
    byte-identical to before.

Caller-supplied values cannot activate anything: the marker is read from the
actual subject database attached to the connection, not from any request
field; a caller-supplied Boolean or context field has no effect.

Offline integrity inspection of a quarantined snapshot remains available:
opening the restored file directly and running SQLite inspection
(integrity_check, foreign_key_check, read-only digests) does not go through
the CP02 authorization operations and is not blocked.

Bounded threat model: the marker is a lane-local fail-closed activation
control, NOT a cryptographic boundary.  An arbitrary trusted in-process
administrator with unrestricted SQLite access to the restored file can read or
rewrite the header field; no resistance to that is claimed.
'''
from __future__ import annotations

import sqlite3
from pathlib import Path

from scripts.parallel.p5_storage_auth import cp04_interface as iface

#: Marker encodings derived from the versioned vocabulary in ``cp04_interface``.
_STATE_TO_MARKER = {
    'pending': iface.RESTORE_MARKER_PENDING,
    'active_equals_current': iface.RESTORE_MARKER_ACTIVE_EQUALS_CURRENT,
    'structural_only': iface.RESTORE_MARKER_STRUCTURAL_ONLY,
}
_MARKER_TO_STATE = {value: state for state, value in _STATE_TO_MARKER.items()}


def make_marker(state: str) -> int:
    '''Encode a marker value for a v1 activation state name.'''
    try:
        return _STATE_TO_MARKER[state]
    except KeyError:
        raise ValueError(f'unknown restore marker state {state!r}') from None


def read_marker(conn) -> int:
    '''Read the raw ``PRAGMA application_id`` value (an int in 0..2**32-1).'''
    row = conn.execute('PRAGMA application_id').fetchone()
    if row is None:
        raise RuntimeError('application_id pragma returned no row')
    value = row[0]
    if type(value) is not int:
        # A driver returning a non-integer is treated as an ambiguous marker.
        raise ValueError('application_id pragma returned a non-integer value')
    return value & 0xFFFFFFFF


def write_marker(conn, state: str) -> int:
    '''Persist the v1 activation marker value; transactional and verified.

    The marker write runs in its own ``BEGIN IMMEDIATE`` transaction on an
    idle connection and is read back before returning, so a failed write can
    never be reported as a persisted activation decision.
    '''
    value = make_marker(state)
    if not isinstance(conn, sqlite3.Connection):
        raise TypeError('a SQLite connection is required to write the marker')
    if conn.in_transaction:
        raise RuntimeError('marker write requires an idle connection')
    previous_query_only = conn.execute('PRAGMA query_only').fetchone()[0]
    if previous_query_only:
        conn.execute('PRAGMA query_only=OFF')
    try:
        conn.execute('BEGIN IMMEDIATE')
        try:
            conn.execute(f'PRAGMA application_id = {int(value)}')
            conn.execute('COMMIT')
        except BaseException:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise
    finally:
        if previous_query_only:
            conn.execute('PRAGMA query_only=ON')
    if read_marker(conn) != value:
        raise RuntimeError('restore activation marker did not persist')
    return value


def classify_marker(value: int) -> str:
    '''Map a raw marker value to a bounded gate disposition.

    Returns one of:
      * ``'NONE'`` - 0, an ordinary non-restored subject;
      * ``'PENDING'`` / ``'STRUCTURAL_ONLY'`` - blocked by the gate;
      * ``'ACTIVE_EQUALS_CURRENT'`` - pass through to ordinary authorization;
      * ``'AMBIGUOUS'`` - any non-zero value that is not a recognized v1
        encoding (unknown magic/version/state).  Fails closed.
    '''
    if type(value) is not int or value < 0 or value > 0xFFFFFFFF:
        return 'AMBIGUOUS'
    if value == 0:
        return 'NONE'
    mapped = _MARKER_TO_STATE.get(value)
    if mapped is None:
        return 'AMBIGUOUS'
    return {'pending': 'PENDING', 'structural_only': 'STRUCTURAL_ONLY',
            'active_equals_current': 'ACTIVE_EQUALS_CURRENT'}[mapped]


def _main_database_path(conn) -> str | None:
    '''Filesystem path of the connection's main database (None for :memory:).'''
    rows = conn.execute('PRAGMA database_list').fetchall()
    for row in rows:
        if row[1] == 'main':
            return row[2] or None
    raise RuntimeError('main database is absent')


def _is_lane_restore_layout(conn) -> bool:
    '''True when the main file is a lane restore artifact at its restore path.'''
    path = _main_database_path(conn)
    if not path:
        return False
    candidate = Path(path)
    return (candidate.name == iface.RESTORE_ARTIFACT_FILENAME
            and candidate.parent.name.startswith(iface.RESTORE_ROOT_PREFIX))


def marker_gate_disposition(conn) -> str:
    '''Read the actual subject's marker and return its gate disposition.

    Any failure while reading the marker is reported as ``'AMBIGUOUS'`` so the
    caller fails closed; the gate never treats an unreadable marker as
    permissive.  A restored-layout subject with NO marker (0) is reported as
    ``'ABSENT'``: activation information is required for restored authority.
    '''
    try:
        value = read_marker(conn)
    except Exception:
        return 'AMBIGUOUS'
    try:
        if value == 0 and _is_lane_restore_layout(conn):
            return 'ABSENT'
    except Exception:
        return 'AMBIGUOUS'
    return classify_marker(value)


def quarantine_marker(conn) -> int:
    '''Leave/put a CP02 restored subject in the quarantined PENDING state.

    A refusal or quarantined classification must leave the subject unable to
    authorize protected operations.  A STRUCTURAL_ONLY marker (non-CP02
    family) is preserved; every other state is rewritten to PENDING.
    '''
    current = read_marker(conn)
    if classify_marker(current) == 'STRUCTURAL_ONLY':
        return current
    return write_marker(conn, 'pending')


def marker_state_for_activation(classification: dict) -> str:
    '''Map a restore activation classification to the marker state to persist.

    The marker mirrors the classification's activation decision: it is bound
    to the ACTUAL restored subject by ``restore_backup`` /
    ``activate_restored_authority``.  Under the corrected classification ONLY
    restored authority verified EQUAL to the coherent current authority
    snapshot yields ``authority_activated`` True; everything else stays
    quarantined (PENDING).  Non-CP02 families carry STRUCTURAL_ONLY: their
    structural restore is exposed but never authorizes device/command
    authority use.
    '''
    if classification.get('activation_state') == iface.ACTIVATION_NOT_APPLICABLE:
        return 'structural_only'
    if classification.get('authority_activated') is True:
        return 'active_equals_current'
    return 'pending'


def persist_activation_marker(conn, classification: dict) -> int:
    '''Persist the marker matching a restore activation classification.'''
    return write_marker(conn, marker_state_for_activation(classification))


#: Dispositions that block protected CP02 operations at the gate.
BLOCKED_DISPOSITIONS = frozenset({'PENDING', 'STRUCTURAL_ONLY', 'AMBIGUOUS', 'ABSENT'})


__all__ = [
    'make_marker', 'read_marker', 'write_marker', 'classify_marker',
    'marker_gate_disposition', 'quarantine_marker',
    'marker_state_for_activation', 'persist_activation_marker',
    'BLOCKED_DISPOSITIONS',
]

# Trusted fixture lifecycle registry is deliberately process-local. Nothing in a
# request, a database header, or a persisted path can populate this registry.
import functools
import hashlib
import json
import os
import threading
from scripts.parallel.p5_storage_auth import cp03_interface as cp03_iface

_registry_lock = threading.RLock()
_registry_pid = os.getpid()
_fixture_sources = {}
_bindings = {}
_operation = threading.local()
_AUTHORITY_TABLES = ('c02_tenant', 'c02_farm', 'c02_plot', 'c02_crop_session',
                     'c02_device', 'c02_user', 'c02_auth_session',
                     'c02_membership', 'c02_device_grant', 'c02_record')


def _check_pid():
    global _registry_pid
    if _registry_pid != os.getpid():
        _fixture_sources.clear()
        _bindings.clear()
        _registry_pid = os.getpid()


def _identity(path):
    import stat
    p = Path(os.path.abspath(path))
    st = p.lstat()
    if (p.resolve(strict=True) != p or not stat.S_ISREG(st.st_mode)
            or st.st_nlink != 1 or st.st_uid != os.geteuid()):
        raise ValueError('fixture database must be a private singly linked regular file')
    return str(p), st.st_dev, st.st_ino


def register_created_fixture(path):
    '''Called only by trusted fixture creation, never by a protected request.'''
    identity = _identity(path)
    with _registry_lock:
        _check_pid()
        _fixture_sources[identity[0]] = identity


def bind_restored_fixture(restored_path, current_path):
    '''Bind only to a source created by this process's trusted fixture lifecycle.

    This is a same-process test harness boundary, not protection against an
    unrestricted in-process administrator. Bindings disappear on restart/fork.
    '''
    if current_path is None:
        return False
    try:
        target = _identity(restored_path)
        source = _identity(current_path)
        with _registry_lock:
            _check_pid()
            if source == target or _fixture_sources.get(source[0]) != source:
                return False
            _bindings[target[0]] = (target, source)
        return True
    except (OSError, ValueError):
        return False


def _authority_snapshot(conn):
    # Schema is validated against the accepted CP03 producer reference, and the
    # full relevant principal, grant, membership, scope and resource inventory
    # is compared. A target update may conservatively make later operations deny.
    from scripts.parallel.p5_storage_auth import cp03_migration as mig
    old = conn.row_factory
    conn.row_factory = None
    try:
        desc = mig.describe(conn)
        if desc['source']['family'] != 'cp02_candidate_fixture':
            raise ValueError('unsupported authority family')
        state = []
        for table in _AUTHORITY_TABLES:
            rows = conn.execute(f'SELECT * FROM "{table}"').fetchall()
            encoded = sorted(json.dumps(list(row), separators=(',', ':'),
                                        ensure_ascii=True, default=str) for row in rows)
            state.append((table, encoded))
        return hashlib.sha256(json.dumps(state, separators=(',', ':')).encode()).digest()
    finally:
        conn.row_factory = old


def protected_operation(fn):
    '''Source BEGIN IMMEDIATE precedes target transactions; release after return.

    In WAL mode a read lock alone does not prevent source revocations. An
    IMMEDIATE transaction reserves SQLite's writer slot throughout precheck,
    final target selection/mutation and target commit. No cross-database write
    atomicity is claimed. Lock failure and missing binding fail closed.
    '''
    @functools.wraps(fn)
    def guarded(conn, *args, **kwargs):
        previous = getattr(_operation, 'guard', None)
        source_conn = None
        _operation.guard = None
        try:
            try:
                marker = classify_marker(read_marker(conn))
                if marker == 'ACTIVE_EQUALS_CURRENT':
                    target = _identity(_main_database_path(conn))
                    with _registry_lock:
                        _check_pid()
                        binding = _bindings.get(target[0])
                        if binding is None or binding[0] != target:
                            raise ValueError('trusted binding missing')
                        source = binding[1]
                        if _fixture_sources.get(source[0]) != source or _identity(source[0]) != source:
                            raise ValueError('current authority unavailable')
                    source_conn = sqlite3.connect('file:' + source[0] + '?mode=rw', uri=True,
                                                  isolation_level=None, timeout=0.2)
                    source_conn.execute('PRAGMA foreign_keys=ON')
                    source_conn.execute('BEGIN IMMEDIATE')
                    if _identity(source[0]) != source or read_marker(source_conn) != 0 or _is_lane_restore_layout(source_conn):
                        raise ValueError('current authority is not an ordinary fixture')
                    _operation.guard = (conn, _authority_snapshot(source_conn), source)
            except (OSError, ValueError, TypeError, sqlite3.Error, cp03_iface.Cp03StorageError):
                # Leave guard absent; the normal pipeline records a typed denial.
                _operation.guard = None
            return fn(conn, *args, **kwargs)
        finally:
            _operation.guard = previous
            if source_conn is not None:
                try:
                    if source_conn.in_transaction:
                        source_conn.execute('ROLLBACK')
                finally:
                    source_conn.close()
    return guarded


def freshness_verified(conn):
    try:
        guard = getattr(_operation, 'guard', None)
        return bool(guard and guard[0] is conn and _identity(guard[2][0]) == guard[2]
                    and _authority_snapshot(conn) == guard[1])
    except (OSError, ValueError, TypeError, sqlite3.Error, cp03_iface.Cp03StorageError):
        return False
