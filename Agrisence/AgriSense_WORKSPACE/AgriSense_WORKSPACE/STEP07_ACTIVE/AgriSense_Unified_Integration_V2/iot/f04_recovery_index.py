"""Authoritative, SQLite-maintained receipt selection keys for F04 recovery.

The index is an additive F04 object, not an F03 receipt or owner. Its functions
are versioned: never change their semantics under these names. Source receipts
remain immutable and are re-read by primary key before consumption. SQLite
maintains the index in the same transaction as each F03 receipt insertion.
"""
import json

from iot.f03_contracts import instant_sort_key


def _payload(value):
    from iot.f04_recovery_work import payload_decode
    payload_decode()
    try:
        data = json.loads(value) if isinstance(value, (str, bytes)) else {}
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _semantic(kind, payload):
    if kind == 'result' and _payload(payload).get('evidence_kind') == 'operation_evidence':
        return 'operation_evidence'
    return kind


def _rank(payload):
    body = _payload(payload)
    return 0 if body.get('delivered_ml') is not None and body.get('execution_duration_s') is not None else 1


def _instant(payload, received):
    body = _payload(payload)
    observed = body.get('observed_at_utc') or received
    try:
        return instant_sort_key(observed)
    except Exception:  # same fallback as the established F04 selector
        return instant_sort_key(received)


def _body(payload, received):
    return _instant(payload, received)[0]


def _fraction(payload, received):
    return _instant(payload, received)[1]


def register(conn):
    """Register stable functions on each supported F03 SQLite connection."""
    conn.create_function('f04_semantic_v1', 2, _semantic, deterministic=True)
    conn.create_function('f04_measuring_rank_v1', 1, _rank, deterministic=True)
    conn.create_function('f04_instant_body_v1', 2, _body, deterministic=True)
    conn.create_function('f04_instant_fraction_v1', 2, _fraction, deterministic=True)


INDEX_DDL = (
    'CREATE INDEX f04_receipt_selection_v1 ON f03_operation_inbox('
    'command_id,f04_semantic_v1(kind,payload_json),applied,'
    'f04_measuring_rank_v1(payload_json),f04_instant_body_v1(payload_json,received_at_utc),'
    'f04_instant_fraction_v1(payload_json,received_at_utc),receipt_id)'
)

RUN_INDEX_DDL = (
    'CREATE INDEX f04_recovery_run_lookup_v1 ON f03_command_ledger(operation_id,intent,command_id)'
)


# SQLite application user_version is reserved for this F04 marker. The marker
# and all objects are installed in the same transaction. This detects accidental
# deletion of every F04 object as long as the database header remains intact; it
# is not an authentication mechanism against a writer able to tamper with both.
INSTALL_VERSION = 0x46303401
META_DDL = ('CREATE TABLE f04_recovery_meta '
            '(singleton INTEGER PRIMARY KEY CHECK(singleton=1), version INTEGER NOT NULL CHECK(version=1))')
CURSOR_DDL = ('CREATE TABLE f04_recovery_cursor '
              '(singleton INTEGER PRIMARY KEY CHECK(singleton=1), command_id TEXT NOT NULL)')
PHASE_DDL = ('CREATE TABLE f04_recovery_phase '
             '(command_id TEXT PRIMARY KEY, phase INTEGER NOT NULL CHECK(phase BETWEEN 0 AND 2))')
LOOKUP_DDL = ('CREATE INDEX f04_recovery_inbox_lookup '
              'ON f03_operation_inbox(command_id,kind,applied)')
OBJECTS = {
    'f04_recovery_meta': ('table', META_DDL),
    'f04_receipt_selection_v1': ('index', INDEX_DDL),
    'f04_recovery_run_lookup_v1': ('index', RUN_INDEX_DDL),
    'f04_recovery_cursor': ('table', CURSOR_DDL),
    'f04_recovery_phase': ('table', PHASE_DDL),
    'f04_recovery_inbox_lookup': ('index', LOOKUP_DDL),
}


def install_owned(handle):
    """Install or validate all recovery artifacts under F03's live owned lease.

    A legacy database may contain the two previously shipped scheduling objects;
    those must be exact. Everything new is installed in one transaction. Index
    construction is a one-time setup scan, not recurring budgeted work.
    """
    from iot import f03_schema
    holder = f03_schema.require_live_owned_handle(handle, consumer='F04 recovery index installation')
    conn = holder.conn
    if conn.in_transaction:
        raise RuntimeError('recovery index installation requires its own transaction boundary')
    register(conn)
    conn.execute('BEGIN IMMEDIATE')
    try:
        version = conn.execute('PRAGMA user_version').fetchone()[0]
        found = {name: conn.execute('SELECT type,sql FROM sqlite_master WHERE name=?', (name,)).fetchone()
                 for name in OBJECTS}
        for name, value in found.items():
            if value is not None and tuple(value) != OBJECTS[name]:
                raise RuntimeError('incompatible recovery index or scheduling schema: ' + name)
        if version == INSTALL_VERSION:
            for name, value in found.items():
                if value is None:
                    raise RuntimeError('missing recovery installation object: ' + name)
            rows = conn.execute('SELECT singleton,version FROM f04_recovery_meta').fetchall()
            if len(rows) != 1 or tuple(rows[0]) != (1, 1):
                raise RuntimeError('missing or incompatible recovery installation metadata')
            created = False
        elif version == 0:
            # Only the old cursor and lookup can exist on a genuine legacy ledger.
            unexpected = [name for name, value in found.items() if value is not None and
                          name not in ('f04_recovery_cursor', 'f04_recovery_inbox_lookup')]
            if unexpected:
                raise RuntimeError('incomplete recovery index installation: ' + ','.join(unexpected))
            for name, (_, ddl) in OBJECTS.items():
                if found[name] is None:
                    conn.execute(ddl)
            conn.execute('INSERT INTO f04_recovery_meta VALUES (1,1)')
            conn.execute('PRAGMA user_version=%d' % INSTALL_VERSION)
            created = True
        else:
            raise RuntimeError('incompatible recovery installation version')
        conn.commit()
        return created
    except BaseException:
        conn.rollback()
        raise

# Queries force the exact validated index. A bounded LIMIT then bounds returned
# keys and the query plan must not sort or walk unrelated receipt populations.
SELECT_ADMITTED = (
    'SELECT receipt_id,kind,command_sha256,payload_json,received_at_utc,applied '
    'FROM f03_operation_inbox INDEXED BY f04_receipt_selection_v1 '
    'WHERE command_id=? AND f04_semantic_v1(kind,payload_json)=? AND applied=1 '
    'ORDER BY f04_measuring_rank_v1(payload_json),'
    'f04_instant_body_v1(payload_json,received_at_utc),'
    'f04_instant_fraction_v1(payload_json,received_at_utc),receipt_id LIMIT 1'
)
SELECT_STOP_STATES = (
    'SELECT receipt_id,kind,command_sha256,payload_json,received_at_utc,applied '
    'FROM f03_operation_inbox INDEXED BY f04_receipt_selection_v1 '
    "WHERE command_id=? AND f04_semantic_v1(kind,payload_json)='result' AND applied=1 LIMIT 2"
)


def admitted(conn, command_id, kind):
    from iot.f04_recovery_work import CURRENT
    work = CURRENT.get()
    row = (work.one(conn, SELECT_ADMITTED, (command_id, kind)) if work else
           conn.execute(SELECT_ADMITTED, (command_id, kind)).fetchone())
    return tuple(row) if row is not None else None


def stop_states(conn, command_id):
    from iot.f04_recovery_work import CURRENT
    work = CURRENT.get()
    rows = (work.two(conn, SELECT_STOP_STATES, (command_id,)) if work else
            conn.execute(SELECT_STOP_STATES, (command_id,)).fetchall())
    return [tuple(row) for row in rows]


def available(conn):
    """Use only a fully present, exact-version index pair; never repair here."""
    expected = {'f04_receipt_selection_v1': INDEX_DDL,
                'f04_recovery_run_lookup_v1': RUN_INDEX_DDL}
    found = {name: conn.execute('SELECT type,sql FROM sqlite_master WHERE name=?', (name,)).fetchone()
             for name in expected}
    version = conn.execute('PRAGMA user_version').fetchone()[0]
    if version == INSTALL_VERSION:
        for name, definition in OBJECTS.items():
            row = conn.execute('SELECT type,sql FROM sqlite_master WHERE name=?', (name,)).fetchone()
            if row is None or tuple(row) != definition:
                raise RuntimeError('missing or incompatible recovery installation object: ' + name)
        rows = conn.execute('SELECT singleton,version FROM f04_recovery_meta').fetchall()
        if len(rows) != 1 or tuple(rows[0]) != (1, 1):
            raise RuntimeError('missing or incompatible recovery installation metadata')
    elif version != 0:
        raise RuntimeError('incompatible recovery installation version')
    if all(value is None for value in found.values()):
        return False
    for name, value in found.items():
        if value is None or tuple(value) != ('index', expected[name]):
            raise RuntimeError('missing or incompatible recovery index: ' + name)
    return True


SELECT_HISTORICAL_MEASUREMENT = (
    'SELECT receipt_id,kind,command_sha256,payload_json,received_at_utc,applied '
    'FROM f03_operation_inbox INDEXED BY f04_receipt_selection_v1 '
    "WHERE command_id=? AND f04_semantic_v1(kind,payload_json)='operation_evidence' "
    'ORDER BY applied,f04_measuring_rank_v1(payload_json),'
    'f04_instant_body_v1(payload_json,received_at_utc),'
    'f04_instant_fraction_v1(payload_json,received_at_utc),receipt_id LIMIT 1'
)


def candidate(conn, command_id, kind):
    if kind != 'operation_evidence':
        return admitted(conn, command_id, kind)
    from iot.f04_recovery_work import CURRENT
    work = CURRENT.get()
    row = (work.one(conn, SELECT_HISTORICAL_MEASUREMENT, (command_id,)) if work else
           conn.execute(SELECT_HISTORICAL_MEASUREMENT, (command_id,)).fetchone())
    return tuple(row) if row is not None else None
