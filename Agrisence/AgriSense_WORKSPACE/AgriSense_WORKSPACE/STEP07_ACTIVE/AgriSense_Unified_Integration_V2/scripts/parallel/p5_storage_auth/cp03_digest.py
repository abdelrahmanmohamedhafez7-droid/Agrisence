'''CP03 canonical logical digests and schema-object identity.

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` (isolated synthetic lane).

Digests are content-exact and storage-class tagged, so two states that differ
only in a value's SQLite storage class (text ``'1'`` vs integer ``1``) or in
stored DDL are distinguishable. Row order never matters; identity does.
'''
from __future__ import annotations

import hashlib
import json


def _tagged(value) -> str:
    '''Unambiguous, storage-class tagged encoding of one SQLite value.'''
    if value is None:
        return 'N'
    if isinstance(value, bool):
        return 'B1' if value else 'B0'
    if isinstance(value, int):
        return 'I' + str(value)
    if isinstance(value, float):
        return 'F' + repr(value)
    if isinstance(value, bytes):
        return 'X' + value.hex()
    return 'S' + str(value)


def table_names(conn) -> list[str]:
    return [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()]


def schema_objects(conn, *, name_prefix: str | None = None) -> list[list[str]]:
    '''Every stored schema object (type, name, table, sql), order-independent.'''
    rows = conn.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master WHERE sql IS NOT NULL "
        "ORDER BY type, name").fetchall()
    objects = []
    for typ, name, tbl, sql in rows:
        if name_prefix is not None and not (
                str(name).lower().startswith(name_prefix)
                or str(tbl).lower().startswith(name_prefix)):
            continue
        objects.append([typ, name, tbl, sql])
    return objects


def schema_identity(conn, *, name_prefix: str | None = None) -> dict:
    objects = schema_objects(conn, name_prefix=name_prefix)
    encoded = json.dumps(objects, sort_keys=True, ensure_ascii=True,
                         separators=(',', ':'))
    return {
        'object_count': len(objects),
        'table_count': sum(1 for o in objects if o[0] == 'table'),
        'index_count': sum(1 for o in objects if o[0] == 'index'),
        'trigger_count': sum(1 for o in objects if o[0] == 'trigger'),
        'sha256': hashlib.sha256(encoded.encode('utf-8')).hexdigest(),
    }


def columns_of(conn, table: str) -> list[str]:
    return [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")').fetchall()]


def table_digest(conn, table: str, *, columns: list[str] | None = None) -> dict:
    cols = columns if columns is not None else columns_of(conn, table)
    sql_row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    collist = ', '.join(f'"{c}"' for c in cols)
    rows = conn.execute(f'SELECT {collist} FROM "{table}"').fetchall()
    encoded = sorted('\x00'.join(_tagged(v) for v in row) for row in rows)
    payload = {'columns': cols, 'sql': sql_row[0] if sql_row else None,
               'rows': encoded}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=True,
                                       separators=(',', ':')).encode('utf-8')).hexdigest()
    return {'table': table, 'row_count': len(encoded), 'sha256': digest}


def row_digest(conn, table: str, *, columns: list[str] | None = None) -> dict:
    '''Row-content digest for one table, excluding its stored DDL.

    Used for conservation of a table whose CONSTRAINTS are transformed by the
    migration while every stored row must remain byte-identical (same column
    list, same storage-class-tagged values).
    '''
    cols = columns if columns is not None else columns_of(conn, table)
    collist = ', '.join(f'"{c}"' for c in cols)
    rows = conn.execute(f'SELECT {collist} FROM "{table}"').fetchall()
    encoded = sorted('\x00'.join(_tagged(v) for v in row) for row in rows)
    payload = {'columns': cols, 'rows': encoded}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=True,
                                       separators=(',', ':')).encode('utf-8')).hexdigest()
    return {'table': table, 'row_count': len(encoded), 'sha256': digest}


def logical_state(conn, *, tables: list[str] | None = None) -> dict:
    '''Per-table digests for the named tables (or every user table).'''
    names = tables if tables is not None else table_names(conn)
    per_table = {name: table_digest(conn, name) for name in names}
    combined = hashlib.sha256(
        json.dumps(per_table, sort_keys=True, ensure_ascii=True,
                   separators=(',', ':')).encode('utf-8')).hexdigest()
    return {'digest': combined, 'tables': per_table}


def row_count(conn, table: str) -> int:
    return int(conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0])


def row_counts(conn, *, tables: list[str] | None = None) -> dict:
    names = tables if tables is not None else table_names(conn)
    return {name: row_count(conn, name) for name in names}


def foreign_key_report(conn) -> dict:
    violations = [list(r) for r in conn.execute('PRAGMA foreign_key_check').fetchall()]
    return {'violations': violations, 'clean': not violations}


def integrity_report(conn) -> dict:
    rows = [r[0] for r in conn.execute('PRAGMA integrity_check').fetchall()]
    return {'rows': rows, 'ok': rows == ['ok']}


def user_version(conn) -> int:
    return int(conn.execute('PRAGMA user_version').fetchone()[0])


def query_plan(conn, sql: str, params: tuple = ()) -> list[str]:
    return [str(r[-1]) for r in conn.execute('EXPLAIN QUERY PLAN ' + sql, params).fetchall()]


__all__ = [
    'table_names', 'schema_objects', 'schema_identity', 'columns_of',
    'table_digest', 'row_digest', 'logical_state', 'row_count', 'row_counts',
    'foreign_key_report', 'integrity_report', 'user_version', 'query_plan',
]
