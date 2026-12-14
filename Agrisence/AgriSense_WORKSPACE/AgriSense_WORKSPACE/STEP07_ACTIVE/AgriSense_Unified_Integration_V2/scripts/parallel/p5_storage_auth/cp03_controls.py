'''CP03 concurrency, competing-write and crash-rollback controls.

Every control is a REAL interaction between separate OS-level actors, not a
Python simulation:

  * a competing writer (background thread with its own SQLite connection)
    holds or takes the write lock while ``migrate()`` runs;
  * a competing migrator (two threads racing into ``migrate()`` on the same
    disposable subject) must produce exactly one ``migrated`` and one
    ``already_applied`` outcome with a single consistent destination;
  * a real process crash (``os._exit`` in a child process mid-transaction)
    must leave the database byte-identical to its pre-migration state and
    reopenable, because the migration is a single SQLite transaction.

All of this runs against disposable 0700 ``p5-cp03-*`` subjects in the OS
temp directory. No production database is ever opened.
'''
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import threading

from scripts.parallel.p5_storage_auth import cp03_digest as dg
from scripts.parallel.p5_storage_auth import cp03_interface as iface
from scripts.parallel.p5_storage_auth import cp03_migration as mig
from scripts.parallel.p5_storage_auth import cp03_subjects as subj


def _state_digest(conn) -> str:
    tables = dg.table_names(conn)
    return dg.logical_state(conn, tables=tables)['digest']


def _file_sha256(path) -> str:
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(65536), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _all_subject_files_sha(root) -> dict:
    result = {}
    for path in sorted(root.iterdir()):
        if path.is_file():
            result[path.name] = _file_sha256(path)
    return result


def _open(path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), isolation_level=None, timeout=30.0)
    conn.execute('PRAGMA foreign_keys=ON')
    conn.execute('PRAGMA busy_timeout=15000')
    return conn


# --------------------------------------------------------------------------- #
# 1. Competing writer holds the write lock; migrate must wait then succeed.
# --------------------------------------------------------------------------- #


def competing_writer_control() -> dict:
    '''A writer thread holds BEGIN IMMEDIATE while migrate() waits.

    The writer commits a real domain row before releasing the lock. migrate()
    must (a) NOT fail, (b) NOT include the writer's uncommitted write in its
    source validation, and (c) conserve the writer's committed row in the
    BEFORE snapshot taken under the lock, so the final logical state contains
    both the writer's row and the migration's candidate objects.
    '''
    raised = []

    def _run():
        subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
        try:
            path = subject['db_path']
            writer_started = threading.Event()
            writer_locked = threading.Event()
            release_writer = threading.Event()

            def writer():
                try:
                    w = _open(path)
                    try:
                        w.execute('BEGIN IMMEDIATE')
                        w.execute(
                            "INSERT INTO c02_record (record_uid, record_id, "
                            "tenant_id, farm_id, plot_id, crop_session_id, kind, "
                            "value, status, created_tick, updated_tick) VALUES "
                            "('ruid-cp03-competing','rec-cp03-competing','p5-ta',"
                            "'f1','p1','c1','soil','0.5','active',40,40)")
                        writer_locked.set()
                        release_writer.wait(timeout=20)
                        w.execute('COMMIT')
                    finally:
                        w.close()
                finally:
                    writer_started.set()
                    writer_locked.set()

            thread = threading.Thread(target=writer, daemon=True)
            thread.start()
            assert writer_locked.wait(timeout=20), 'writer never acquired the lock'

            outcome = {}

            def migrate_in_worker():
                try:
                    m = _open(path)
                    try:
                        record = mig.migrate(m)
                        outcome['record'] = record
                    finally:
                        m.close()
                except BaseException as exc:  # pragma: no cover - surfaced
                    outcome['error'] = f'{type(exc).__name__}: {exc}'

            migrator = threading.Thread(target=migrate_in_worker, daemon=True)
            migrator.start()
            # Give migrate() time to block on BEGIN IMMEDIATE, then release.
            migrator.join(timeout=0.4)
            was_waiting = migrator.is_alive()
            release_writer.set()
            migrator.join(timeout=30)
            thread.join(timeout=30)
            record = outcome.get('record')
            conn = _open(path)
            try:
                competing_present = conn.execute(
                    "SELECT COUNT(*) FROM c02_record WHERE record_id="
                    "'rec-cp03-competing'").fetchone()[0] == 1
                candidate_ok = any(
                    mig.candidate_objects(conn)[key]
                    for key in mig.candidate_objects(conn))
                state = {
                    'blocked_on_writer_lock': was_waiting,
                    'outcome': (record or {}).get('outcome'),
                    'error': outcome.get('error'),
                    'competing_row_conserved': competing_present,
                    'candidate_objects_present': candidate_ok,
                    'passed': (was_waiting
                               and (record or {}).get('outcome') == 'migrated'
                               and outcome.get('error') is None
                               and competing_present and candidate_ok),
                }
            finally:
                conn.close()
            return state
        finally:
            subj.dispose_subject(subject)

    try:
        return _run()
    except BaseException as exc:  # pragma: no cover - surfaced as failure
        raised.append(f'{type(exc).__name__}: {exc}')
        return {'passed': False, 'error': raised[0]}


# --------------------------------------------------------------------------- #
# 2. Two competing migrators race on one subject.
# --------------------------------------------------------------------------- #


def competing_migrators_control() -> dict:
    '''Two threads call migrate() simultaneously on the same subject.

    Exactly one must report ``migrated`` with wrote=True; the other must
    report ``already_applied`` with wrote=False. The resulting database must
    be a single valid destination with exactly one marker row and a clean
    conservation pass.
    '''
    subject = subj.build_subject(iface.SCHEMA_GREENHOUSE_STORE, which='moving',
                                 legacy_light=True)
    try:
        path = subject['db_path']
        barrier = threading.Barrier(2)
        results = [None, None]

        def racer(index):
            try:
                conn = _open(path)
                try:
                    barrier.wait(timeout=20)
                    results[index] = mig.migrate(conn)
                finally:
                    conn.close()
            except BaseException as exc:  # pragma: no cover - surfaced
                results[index] = {'error': f'{type(exc).__name__}: {exc}'}

        threads = [threading.Thread(target=racer, args=(i,), daemon=True)
                   for i in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        outcomes = sorted((r or {}).get('outcome', 'ERROR') for r in results)
        wrote_flags = sorted((r or {}).get('wrote') for r in results)
        errors = [r.get('error') for r in results if isinstance(r, dict) and r.get('error')]
        conn = _open(path)
        try:
            version = dg.user_version(conn)
            recon = conn.execute(
                'SELECT COUNT(*) FROM vent_legacy_reconciliation').fetchone()[0]
            description = mig.describe(conn)
        finally:
            conn.close()
        passed = (outcomes == ['already_applied', 'migrated']
                  and wrote_flags == [False, True]
                  and not errors
                  and version == iface.GREENHOUSE_VENT_SCHEMA_VERSION
                  and recon == 1
                  and description.get('migration_needed') is False)
        return {
            'outcomes': outcomes,
            'wrote_flags': wrote_flags,
            'errors': errors,
            'user_version': version,
            'reconciliation_rows': recon,
            'migration_needed': description.get('migration_needed'),
            'passed': bool(passed),
        }
    finally:
        subj.dispose_subject(subject)


# --------------------------------------------------------------------------- #
# 3. Competing writer that is rolled back must not leak into the migration.
# --------------------------------------------------------------------------- #


def competing_writer_rollback_control() -> dict:
    '''A competing writer's ROLLED BACK write must not appear anywhere.'''
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        path = subject['db_path']
        writer_already_rolled_back = threading.Event()
        release = threading.Event()

        def writer():
            w = _open(path)
            try:
                w.execute('BEGIN IMMEDIATE')
                w.execute(
                    "INSERT INTO c02_record (record_uid, record_id, tenant_id, "
                    "farm_id, plot_id, crop_session_id, kind, value, status, "
                    "created_tick, updated_tick) VALUES "
                    "('ruid-cp03-ghost','rec-cp03-ghost','p5-ta','f1','p1','c1',"
                    "'soil','9.9','active',41,41)")
                writer_already_rolled_back.set()
                release.wait(timeout=20)
                w.execute('ROLLBACK')
            finally:
                w.close()

        thread = threading.Thread(target=writer, daemon=True)
        thread.start()
        assert writer_already_rolled_back.wait(timeout=20)
        outcome = {}
        migrator = threading.Thread(
            target=lambda: outcome.setdefault('record', None) or outcome.update(
                record=_migrate_once(path)), daemon=True)
        migrator.start()
        migrator.join(timeout=0.4)
        release.set()
        migrator.join(timeout=30)
        thread.join(timeout=30)
        record = outcome.get('record') or {}
        conn = _open(path)
        try:
            ghost = conn.execute(
                "SELECT COUNT(*) FROM c02_record WHERE record_id="
                "'rec-cp03-ghost'").fetchone()[0]
        finally:
            conn.close()
        return {
            'outcome': record.get('outcome'),
            'rolled_back_row_absent': ghost == 0,
            'passed': record.get('outcome') == 'migrated' and ghost == 0,
        }
    finally:
        subj.dispose_subject(subject)


def _migrate_once(path):
    conn = _open(path)
    try:
        return mig.migrate(conn)
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# 3b. Two competing identity insertions (deterministic barrier, no sleep).
# --------------------------------------------------------------------------- #


def competing_identity_insertions_control() -> dict:
    '''Two threads race to insert the SAME active identity at the same scope
    level. The partial unique index must let exactly one commit and refuse the
    other with IntegrityError; the final state has exactly one such row.'''
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        path = subject['db_path']
        setup = _open(path)
        try:
            mig.migrate(setup)
        finally:
            setup.close()
        barrier = threading.Barrier(2)
        results = [None, None]

        def inserter(index, membership_id):
            conn = _open(path)
            try:
                barrier.wait(timeout=20)
                conn.execute('BEGIN IMMEDIATE')
                try:
                    conn.execute(
                        "INSERT INTO c02_membership (membership_id, user_id, tenant_id, "
                        "farm_id, plot_id, crop_session_id, role, status, updated_tick) "
                        "VALUES (?, 'ivan', 'p5-ta', 'f1', 'p1', NULL, 'viewer', "
                        "'active', 90)", (membership_id,))
                    conn.execute('COMMIT')
                    results[index] = 'committed'
                except sqlite3.DatabaseError as exc:
                    if conn.in_transaction:
                        conn.execute('ROLLBACK')
                    results[index] = f'refused:{type(exc).__name__}:'
            finally:
                conn.close()

        threads = [
            threading.Thread(target=inserter, args=(0, 'm-cp03-race-a'), daemon=True),
            threading.Thread(target=inserter, args=(1, 'm-cp03-race-b'), daemon=True),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        conn = _open(path)
        try:
            rows = conn.execute(
                "SELECT membership_id FROM c02_membership WHERE user_id='ivan' "
                "AND tenant_id='p5-ta' AND farm_id='f1' AND plot_id='p1' "
                "AND crop_session_id IS NULL AND status='active'").fetchall()
        finally:
            conn.close()
        outcomes = sorted(results)
        committed = sum(1 for r in results if r == 'committed')
        refused = sum(1 for r in results if r and r.startswith('refused:IntegrityError'))
        return {
            'outcomes': outcomes,
            'committed_count': committed,
            'integrity_refused_count': refused,
            'final_active_rows': [r[0] for r in rows],
            'passed': (committed == 1 and refused == 1 and len(rows) == 1
                       and rows[0][0] in ('m-cp03-race-a', 'm-cp03-race-b')),
        }
    finally:
        subj.dispose_subject(subject)


# --------------------------------------------------------------------------- #
# 3c. Concurrent conflicting updates: no lost update under BEGIN IMMEDIATE.
# --------------------------------------------------------------------------- #


def concurrent_conflicting_updates_control() -> dict:
    '''Two threads each perform READ-modify-WRITE on the same row inside their
    own BEGIN IMMEDIATE transaction (increment updated_tick). Because writers
    serialize, both increments must land: final = initial + 2 (no lost
    update), and exactly one writer observes the other's committed value.'''
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        path = subject['db_path']
        setup = _open(path)
        try:
            mig.migrate(setup)
            initial = setup.execute(
                "SELECT updated_tick FROM c02_membership "
                "WHERE membership_id='m-alice'").fetchone()[0]
        finally:
            setup.close()
        barrier = threading.Barrier(2)
        observed = [None, None]
        errors = []

        def updater(index):
            conn = _open(path)
            try:
                barrier.wait(timeout=20)
                conn.execute('BEGIN IMMEDIATE')
                try:
                    current = conn.execute(
                        "SELECT updated_tick FROM c02_membership "
                        "WHERE membership_id='m-alice'").fetchone()[0]
                    observed[index] = current
                    conn.execute(
                        "UPDATE c02_membership SET updated_tick=? "
                        "WHERE membership_id='m-alice'", (current + 1,))
                    conn.execute('COMMIT')
                except BaseException as exc:  # pragma: no cover - surfaced
                    if conn.in_transaction:
                        conn.execute('ROLLBACK')
                    errors.append(f'{type(exc).__name__}: {exc}')
            finally:
                conn.close()

        threads = [threading.Thread(target=updater, args=(i,), daemon=True)
                   for i in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        conn = _open(path)
        try:
            final = conn.execute(
                "SELECT updated_tick FROM c02_membership "
                "WHERE membership_id='m-alice'").fetchone()[0]
        finally:
            conn.close()
        return {
            'initial': initial,
            'observed_values': sorted(v for v in observed if v is not None),
            'final': final,
            'errors': errors,
            'lost_update': final != initial + 2,
            'passed': (not errors and final == initial + 2
                       and sorted(v for v in observed if v is not None)
                       == [initial, initial + 1]),
        }
    finally:
        subj.dispose_subject(subject)


# --------------------------------------------------------------------------- #
# 3d. Rollback after an injected CONSTRAINT failure inside a transaction.
# --------------------------------------------------------------------------- #


def constraint_failure_rollback_control() -> dict:
    '''A multi-statement transaction that performs valid writes and then hits
    a real constraint violation (foreign-key failure) must roll back every
    earlier write in the transaction: no partial domain state survives.'''
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        path = subject['db_path']
        conn = _open(path)
        try:
            mig.migrate(conn)
            before = _state_digest(conn)
            conn.execute('BEGIN IMMEDIATE')
            conn.execute(
                "INSERT INTO c02_record (record_uid, record_id, tenant_id, farm_id, "
                "plot_id, crop_session_id, kind, value, status, created_tick, "
                "updated_tick) VALUES ('ruid-cp03-tx','rec-cp03-tx','p5-ta','f1',"
                "'p1','c1','soil','0.7','active',50,50)")
            conn.execute(
                "INSERT INTO c02_record_history (record_uid, record_id, tenant_id, "
                "farm_id, plot_id, crop_session_id, event, value, tick, actor, "
                "actor_domain, correlation_id) VALUES ('ruid-cp03-tx','rec-cp03-tx',"
                "'p5-ta','f1','p1','c1','created','0.7',50,'ivan','human_fixture',"
                "'cp03-tx')")
            error = None
            try:
                # Real FK violation: crop_session c3 is not in plot p1.
                conn.execute(
                    "INSERT INTO c02_record (record_uid, record_id, tenant_id, farm_id, "
                    "plot_id, crop_session_id, kind, value, status, created_tick, "
                    "updated_tick) VALUES ('ruid-cp03-tx2','rec-cp03-tx2','p5-ta',"
                    "'f1','p1','c3','soil','0.8','active',50,50)")
            except sqlite3.IntegrityError as exc:
                error = str(exc)
                conn.execute('ROLLBACK')
            after = _state_digest(conn)
            lingering = conn.execute(
                "SELECT COUNT(*) FROM c02_record WHERE record_id='rec-cp03-tx'"
            ).fetchone()[0]
            return {
                'constraint_error': error,
                'state_unchanged': before == after,
                'earlier_valid_write_rolled_back': lingering == 0,
                'passed': bool(error) and 'FOREIGN KEY' in error
                          and before == after and lingering == 0,
            }
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


# --------------------------------------------------------------------------- #
# 4. Real process crash mid-transaction leaves a byte-identical pre-state.
# --------------------------------------------------------------------------- #

_CRASH_CHILD = '''
import sqlite3, sys, os
sys.path.insert(0, sys.argv[1])
from scripts.parallel.p5_storage_auth import cp03_migration as mig
path = sys.argv[2]
fail_at = sys.argv[3]
conn = sqlite3.connect(path, isolation_level=None)
conn.execute('PRAGMA foreign_keys=ON')
conn.execute('PRAGMA busy_timeout=15000')
# Run the migration with an injected fault that raises INSIDE the open
# transaction, then mimic an abrupt process death: os._exit skips every
# Python cleanup and every sqlite3 destructor/rollback path.
try:
    mig.migrate(conn, fail_at=fail_at)
except BaseException:
    os._exit(77)
os._exit(0)
'''


def crash_rollback_control(family: str = iface.SCHEMA_GREENHOUSE_STORE,
                           fail_at: str = 'after_reconciliation_copy',
                           **subject_options) -> dict:
    '''Fork a child that os._exit()s mid-transaction; prove rollback.

    The child raises inside the migration transaction and exits WITHOUT
    closing the connection. SQLite's hot journal must roll the uncommitted
    writes back on the next open: the database file's sha256 must be
    byte-identical to its pre-migration sha256 after the rollback, and the
    database must still classify/migrate cleanly afterwards.
    '''
    subject = subj.build_subject(family, **subject_options)
    try:
        path = subject['db_path']
        backend = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.dirname(os.path.dirname(os.path.dirname(
                os.path.abspath(__file__)))))))
        # Pre-migration logical state and main-database bytes. The fixture
        # subjects are checkpointed; WAL/journal sidecars are transient.
        pre_conn = _open(path)
        try:
            pre_state = mig.snapshot_state(pre_conn)
            pre_conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        finally:
            pre_conn.close()
        before_main = _file_sha256(path)
        child = subprocess.run(
            [sys.executable, '-B', '-c', _CRASH_CHILD, backend, str(path), fail_at],
            capture_output=True, text=True, timeout=90)
        post_crash_files = sorted(p.name for p in subject['root'].iterdir())
        # First open after the crash: SQLite recovers (hot journal rollback or
        # WAL recovery) BEFORE any statement runs.
        conn = _open(path)
        try:
            journal_mode = conn.execute('PRAGMA journal_mode').fetchone()[0]
            integrity = dg.integrity_report(conn)['ok']
            post_state = mig.snapshot_state(conn)
            describe = mig.describe(conn)
            conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        finally:
            conn.close()
        after_main = _file_sha256(path)
        bytes_identical = before_main == after_main
        conn = _open(path)
        try:
            record = mig.migrate(conn)
        finally:
            conn.close()
        state_identical = pre_state == post_state
        failed_as_injected = child.returncode == 77
        return {
            'family': family,
            'fail_at': fail_at,
            'child_returncode': child.returncode,
            'injected_fault_observed': failed_as_injected,
            'journal_mode': journal_mode,
            'pre_migration_db_sha256': before_main[:16],
            'post_recovery_db_sha256': after_main[:16],
            'files_after_crash': post_crash_files,
            'bytes_identical_after_recovery': bytes_identical,
            'logical_state_identical': state_identical,
            'integrity_ok_after_crash': integrity,
            'stayed_unmigrated': describe.get('migration_needed') is True,
            'post_crash_migrate_outcome': record.get('outcome'),
            'passed': bool(failed_as_injected and bytes_identical
                           and state_identical and integrity
                           and describe.get('migration_needed') is True
                           and record.get('outcome') == 'migrated'),
        }
    finally:
        subj.dispose_subject(subject)


def run_causal_controls() -> dict:
    '''Run every CP03 concurrency / crash control.'''
    controls = {
        'competing_writer_holds_lock': competing_writer_control(),
        'competing_migrators_race': competing_migrators_control(),
        'competing_writer_rollback': competing_writer_rollback_control(),
        'competing_identity_insertions': competing_identity_insertions_control(),
        'concurrent_conflicting_updates': concurrent_conflicting_updates_control(),
        'constraint_failure_rollback': constraint_failure_rollback_control(),
        'crash_rollback_greenhouse': crash_rollback_control(
            iface.SCHEMA_GREENHOUSE_STORE, 'after_reconciliation_copy',
            which='moving', legacy_light=True),
        'crash_rollback_f02': crash_rollback_control(
            iface.SCHEMA_F02_IOT, 'after_marker'),
        'crash_rollback_f03': crash_rollback_control(
            iface.SCHEMA_F03_LEDGER, 'after_views'),
        'crash_rollback_cp02': crash_rollback_control(
            iface.SCHEMA_CP02_FIXTURE, 'after_unique_indexes'),
    }
    return {
        'controls': controls,
        'passed': all(c.get('passed') for c in controls.values()),
        'summary': {k: bool(v.get('passed')) for k, v in controls.items()},
    }


__all__ = [
    'competing_writer_control', 'competing_migrators_control',
    'competing_writer_rollback_control', 'competing_identity_insertions_control',
    'concurrent_conflicting_updates_control', 'constraint_failure_rollback_control',
    'crash_rollback_control', 'run_causal_controls',
]
