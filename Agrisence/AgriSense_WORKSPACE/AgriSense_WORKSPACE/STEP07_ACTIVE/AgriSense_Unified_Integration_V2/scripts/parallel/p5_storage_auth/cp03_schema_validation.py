'''CP03 exact structural destination/source validation (Directive 04 correction).

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` / NOT a production migration /
NOT a shared API implementation.

This module exists because the original CP03 destination validation
(Directive 04 §5 C03-R2, §6 C03-R3) classified candidate and source objects by
object NAME and object-set membership alone. A destination whose candidate
index had been dropped and recreated under the SAME NAME with different
semantics (non-unique, different columns, no partial predicate), whose
candidate trigger had been recreated with a no-op body, or whose accepted
source history-protection trigger had been dropped, still validated as
``already_applied``.

The correction is structural, never name-only. Every stored schema object is
compared against a PRODUCER-DERIVED reference (pinned source DDL, accepted
exact validators, the corrected CP02 lane fixture, and the candidate's own
pinned DDL), using BOTH:

  * the normalized stored ``sqlite_master.sql`` text, and
  * SQLite structural introspection taken on EACH side's own connection
    (``PRAGMA table_info`` / ``table_xinfo`` / ``foreign_key_list`` /
    ``index_list`` / ``index_xinfo`` including indexed expressions,
    collations, partial-index predicates, FK actions and primary-key
    columns).

References are materialized in disposable in-memory (or private temp)
connections and captured as immutable entries; the actual database is
introspected on its own connection. Nothing here opens a repository fixture
for a reference: the frozen fixtures are only used as disposable subject
templates elsewhere.
'''

from __future__ import annotations

import os
import re
import shutil
import sqlite3
import tempfile
from functools import lru_cache
from pathlib import Path

from scripts.parallel.p5_storage_auth.cp03_interface import SchemaShapeError


_IDENT_QUOTE_RE = re.compile(r'"([A-Za-z_][A-Za-z0-9_]*)"')


def normalize_sql(sql: str | None) -> str:
    '''Canonicalize stored DDL text for semantic comparison.

    Collapses whitespace, drops ``IF NOT EXISTS`` / ``IF EXISTS``, removes
    whitespace adjacent to ``( ) ,`` and unquotes simple double-quoted
    identifiers (SQLite re-quotes a table name after ``ALTER TABLE ... RENAME``
    without changing meaning). String literals are single-quoted, so double
    quotes here are identifiers.
    '''
    if sql is None:
        return ''
    text = re.sub(r'\s+', ' ', str(sql).strip())
    text = text.replace('IF NOT EXISTS ', '').replace('IF EXISTS ', '')
    text = _IDENT_QUOTE_RE.sub(r'\1', text)
    text = re.sub(r'\s*([(),])\s*', r'\1', text)
    return text


def stored_objects(conn, schema: str = 'main') -> list[tuple]:
    '''Every stored schema object that carries DDL, deterministic order.'''
    if schema not in ('main', 'temp'):
        raise ValueError('invalid schema')
    return [tuple(r) for r in conn.execute(
        f"SELECT type, name, tbl_name, sql FROM {schema}.sqlite_master "
        "WHERE sql IS NOT NULL ORDER BY type, name").fetchall()]


def _table_info(conn, table: str) -> list[tuple]:
    # (name, type, notnull, dflt_value, pk) - cid is positional, not semantic.
    return [(r[1], r[2], r[3], r[4], r[5]) for r in conn.execute(
        f'PRAGMA table_info("{table}")').fetchall()]


def _table_xinfo(conn, table: str) -> list[tuple]:
    return [(r[1], r[2], r[3], r[4], r[5], r[6]) for r in conn.execute(
        f'PRAGMA table_xinfo("{table}")').fetchall()]


def _foreign_keys(conn, table: str) -> list[tuple]:
    # (id, seq, table, from, to, on_update, on_delete, match)
    return sorted(tuple(r) for r in conn.execute(
        f'PRAGMA foreign_key_list("{table}")').fetchall())


def _index_list(conn, table: str) -> list[tuple]:
    # (name, unique, origin, partial) - seq is creation order, not semantics.
    return sorted((r[1], r[2], r[3], r[4]) for r in conn.execute(
        f'PRAGMA index_list("{table}")').fetchall())


def _autoindex_list(conn, table: str) -> list[tuple]:
    '''Internal autoindexes (PK/UNIQUE) only.

    Named indexes are stored objects with their own ``sqlite_master`` row and
    are compared individually (see :func:`object_structure`); including them
    in their table's fingerprint would duplicate that comparison and make a
    legitimately optional named index (``idx_light_timestamp``) look like a
    table difference.
    '''
    return [row for row in _index_list(conn, table)
            if str(row[0]).startswith('sqlite_autoindex')]


def _index_xinfo(conn, index: str) -> list[tuple]:
    # (seqno, cid, name, desc, coll, key); cid=-2 expression, cid=-1 rowid
    return [tuple(r) for r in conn.execute(
        f'PRAGMA index_xinfo("{index}")').fetchall()]


def object_structure(conn, obj: tuple) -> dict:
    '''Structural fingerprint of one stored object (type,name,tbl_name,sql).

    All PRAGMA introspection is performed on ``conn`` for the object that
    exists in ``conn``; the fingerprint is a plain comparable dictionary.
    '''
    typ, name, tbl, sql = obj
    struct = {'type': typ, 'name': name, 'tbl_name': tbl,
              'normalized_sql': normalize_sql(sql)}
    if typ == 'table':
        struct['columns'] = _table_info(conn, name)
        struct['xcolumns'] = _table_xinfo(conn, name)
        struct['foreign_keys'] = _foreign_keys(conn, name)
        struct['autoindexes'] = _autoindex_list(conn, name)
    elif typ == 'index':
        struct['index_xinfo'] = _index_xinfo(conn, name)
    elif typ == 'view':
        try:
            struct['columns'] = _table_info(conn, name)
        except sqlite3.DatabaseError:
            struct['columns'] = None
    return struct


def _capture_reference(conn) -> dict:
    '''Immutable entries { (type,name): {'object': tuple, 'structure': dict} }.'''
    entries = {}
    for obj in stored_objects(conn):
        key = (obj[0], obj[1])
        entries[key] = {'object': obj, 'structure': object_structure(conn, obj)}
    return entries


def _reference_from_connection(conn) -> dict:
    try:
        return _capture_reference(conn)
    finally:
        conn.close()


def compare_objects(conn, actual_objects: list[tuple], reference: dict, *,
                    label: str, allow_missing: set | None = None,
                    allow_extra: set | None = None,
                    sql_aliases: dict | None = None) -> dict:
    '''Compare actual objects on ``conn`` to captured reference entries.

    Raises :class:`SchemaShapeError` on any missing object, unexpected extra
    object, normalized stored-DDL difference, or structural introspection
    difference. ``sql_aliases`` maps a (type,name) key to additional accepted
    normalized DDL texts (used only for a documented legitimate variant, e.g.
    the legacy unscoped ``light_samples`` shape allowed as a LEGACY source).
    '''
    allow_missing = allow_missing or set()
    allow_extra = allow_extra or set()
    sql_aliases = sql_aliases or {}
    act = {(o[0], o[1]): o for o in actual_objects}
    missing = sorted(k for k in reference if k not in act and k not in allow_missing)
    extra = sorted(k for k in act if k not in reference and k not in allow_extra)
    structural_diffs: list[str] = []
    sql_diffs: list[str] = []
    compared = 0
    for key in sorted(set(act) & set(reference)):
        compared += 1
        ref = reference[key]
        refn = normalize_sql(ref['object'][3])
        actn = normalize_sql(act[key][3])
        if actn != refn and actn not in sql_aliases.get(key, ()):
            sql_diffs.append(
                f'{key[0]} {key[1]} stored DDL differs from producer reference')
        act_struct = object_structure(conn, act[key])
        if act_struct != ref['structure']:
            changed = sorted(
                k for k in set(act_struct) | set(ref['structure'])
                if act_struct.get(k) != ref['structure'].get(k))
            structural_diffs.append(
                f'{key[0]} {key[1]} structural fields differ: {changed}')
    if missing or extra or sql_diffs or structural_diffs:
        raise SchemaShapeError(
            f'{label} does not match producer reference: '
            f'missing={missing} extra={extra} sql_diffs={sql_diffs[:5]} '
            f'structural_diffs={structural_diffs[:5]}')
    return {'label': label, 'objects_compared': compared,
            'missing': missing, 'extra': extra,
            'sql_diffs': sql_diffs, 'structural_diffs': structural_diffs}


# --------------------------------------------------------------------------- #
# Producer-derived references (computed once, from the pinned producers)
# --------------------------------------------------------------------------- #


@lru_cache(maxsize=1)
def fresh_greenhouse_reference() -> dict:
    '''Producer reference: the exact object set a fresh GreenhouseStore creates.

    Derived by initializing the pinned, unchanged ``services.persistence``
    ``GreenhouseStore`` into a disposable private temp file (never a
    repository fixture) and capturing its stored schema.
    '''
    from services.persistence import GreenhouseStore
    root = tempfile.mkdtemp(prefix='p5-cp03-ref-')
    os.chmod(root, 0o700)
    try:
        path = Path(root) / 'reference.sqlite3'
        GreenhouseStore(path)
        conn = sqlite3.connect(str(path))
        return _reference_from_connection(conn)
    finally:
        shutil.rmtree(root, ignore_errors=True)


@lru_cache(maxsize=1)
def legacy_light_reference() -> dict:
    '''Reference entry for the LEGACY 4-column unscoped light_samples shape.'''
    from scripts.parallel.p5_storage_auth.cp03_subjects import (
        LEGACY_LIGHT_SAMPLES_DDL,
    )
    conn = sqlite3.connect(':memory:')
    try:
        conn.execute(LEGACY_LIGHT_SAMPLES_DDL)
        return _capture_reference(conn)
    finally:
        conn.close()


@lru_cache(maxsize=1)
def reconciliation_reference() -> dict:
    '''Reference entry for the additive vent_legacy_reconciliation ledger.'''
    from scripts.parallel.p5_storage_auth.cp03_migration import (
        VENT_RECONCILIATION_DDL,
    )
    conn = sqlite3.connect(':memory:')
    try:
        conn.execute(VENT_RECONCILIATION_DDL)
        return _capture_reference(conn)
    finally:
        conn.close()


@lru_cache(maxsize=1)
def legacy_greenhouse_reference() -> dict:
    '''Reference for the LEGACY (pre-dual-window) GreenhouseStore base schema.

    The legacy 10 tables + 6 indexes of the frozen synthetic fixtures are
    structurally identical to the fresh producer schema; the fresh producer is
    authoritative. ``light_samples`` is kept in its fresh SCOPED shape here;
    the legacy 4-column variant is accepted explicitly through
    :func:`legacy_light_reference`.
    '''
    from scripts.parallel.p5_storage_auth.cp03_migration import (
        GREENHOUSE_LEGACY_TABLES, GREENHOUSE_EXPECTED_INDEXES,
    )
    fresh = fresh_greenhouse_reference()
    legacy_indexes = {
        'idx_light_timestamp', 'idx_pump_ops_created', 'idx_pump_ops_resource',
        'idx_vent_events_op', 'idx_vent_ops_created', 'idx_vent_ops_resource',
    } & set(GREENHOUSE_EXPECTED_INDEXES)
    keep = []
    for key in fresh:
        typ, name = key
        if typ == 'table' and name in GREENHOUSE_LEGACY_TABLES:
            keep.append(key)
        if typ == 'index' and name in legacy_indexes:
            keep.append(key)
    return {key: fresh[key] for key in sorted(keep)}


@lru_cache(maxsize=1)
def cp02_source_reference() -> dict:
    '''Producer reference: the corrected CP02 lane fixture source object set.'''
    from scripts.parallel.p5_storage_auth import cp02_fixture_db as fx
    conn = sqlite3.connect(':memory:')
    try:
        for statement in fx.SCHEMA_STATEMENTS:
            conn.execute(statement)
        return _capture_reference(conn)
    finally:
        conn.close()


@lru_cache(maxsize=1)
def cp02_destination_reference() -> dict:
    '''Producer reference: the exact CP02 corrected destination object set.

    The lane fixture source with ``c02_membership`` rebuilt to the candidate
    DDL, the five candidate indexes, the candidate marker table and its two
    immutability triggers.
    '''
    from scripts.parallel.p5_storage_auth import cp03_migration as mig
    from scripts.parallel.p5_storage_auth import cp02_fixture_db as fx
    conn = sqlite3.connect(':memory:')
    try:
        for statement in fx.SCHEMA_STATEMENTS:
            conn.execute(statement)
        conn.execute('DROP TABLE c02_membership')
        conn.execute(mig.CP02_MEMBERSHIP_REBUILD_DDL)
        for index_sql in mig.CP02_CANDIDATE_INDEXES:
            conn.execute(index_sql)
        conn.execute(mig.META_TABLE_SQL)
        for trigger_sql in mig.META_TRIGGERS:
            conn.execute(trigger_sql)
        return _capture_reference(conn)
    finally:
        conn.close()


@lru_cache(maxsize=1)
def candidate_marker_reference() -> dict:
    '''Reference for the candidate marker table and its immutability triggers.'''
    from scripts.parallel.p5_storage_auth import cp03_migration as mig
    conn = sqlite3.connect(':memory:')
    try:
        conn.execute(mig.META_TABLE_SQL)
        for trigger_sql in mig.META_TRIGGERS:
            conn.execute(trigger_sql)
        return _capture_reference(conn)
    finally:
        conn.close()


def assert_view_exact(conn, name: str, expected_sql: str, *, label: str) -> dict:
    '''A candidate view must be stored with exactly the expected SELECT body.'''
    rows = conn.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master "
        "WHERE name=? AND type IN ('view','table','index','trigger')",
        (name,)).fetchall()
    if len(rows) != 1:
        raise SchemaShapeError(f'{label}: candidate view {name} missing or ambiguous')
    typ, _, tbl_name, sql = tuple(rows[0])
    if typ != 'view' or tbl_name != name:
        raise SchemaShapeError(
            f'{label}: candidate object {name} is a {typ}, expected a view')
    if normalize_sql(sql) != normalize_sql(expected_sql):
        raise SchemaShapeError(
            f'{label}: candidate view {name} definition differs from the '
            f'pinned candidate DDL')
    return {'view': name, 'normalized_sql': normalize_sql(sql)}


__all__ = [
    'normalize_sql', 'stored_objects', 'object_structure', 'compare_objects',
    'assert_view_exact', 'fresh_greenhouse_reference', 'legacy_light_reference',
    'reconciliation_reference', 'legacy_greenhouse_reference',
    'cp02_source_reference', 'cp02_destination_reference',
    'candidate_marker_reference',
]
