'''CP03 nonempty data conservation verification (snapshot-to-snapshot).

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` (isolated synthetic lane).

Conservation is verified from a canonical logical BEFORE snapshot and AFTER
snapshot of the same subject - never from row counts alone:

  * schema/version identity (object count, stored-DDL sha256, PRAGMA version);
  * table inventory, row counts, per-table storage-class-tagged logical
    digests (and raw logical rows for the transformation checks);
  * every unchanged table must be byte-identical in rows AND stored DDL;
  * a table whose CONSTRAINTS the candidate changes (c02_membership) must
    keep an identical column list and byte-identical rows, with the schema
    delta reported explicitly as an expected transformation;
  * a legacy ``light_samples`` rebuild must equal the documented deterministic
    projection of the old rows (every old value preserved, farm/plot set to
    the empty string);
  * new rows may appear ONLY in the documented ledger tables
    (vent_legacy_reconciliation) and only for the exact computed legacy
    operation set; the candidate marker row must be exactly the expected one;
  * ``PRAGMA foreign_key_check`` clean and ``PRAGMA integrity_check`` ok after.
'''
from __future__ import annotations

import json
import re
from uuid import UUID

from scripts.parallel.p5_storage_auth import cp03_interface as iface
from scripts.parallel.p5_storage_auth.cp03_migration import (
    LEGACY_LIGHT_COLUMNS, SCOPED_LIGHT_COLUMNS,
)

_UTC_RE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}'
                     r'(?:\.[0-9]{1,6})?Z\Z')


def _encode_value(value):
    if isinstance(value, (bytes, bytearray)):
        return {'__bytes_hex__': bytes(value).hex()}
    if isinstance(value, float):
        return {'__float_repr__': repr(value)}
    return value


def encode_row(row) -> list:
    return [_encode_value(v) for v in row]


def _column_names(schema_objects: list, table: str) -> list[str]:
    '''Column order is not stored in sqlite_master; derive from snapshot metadata.'''
    raise NotImplementedError  # pragma: no cover


def _raw_rows(snapshot: dict, table: str) -> list[list] | None:
    return snapshot.get('rows', {}).get(table)


def _same_rows(before: dict, after: dict, table: str) -> bool:
    return _raw_rows(before, table) == _raw_rows(after, table)


def _same_digest(before: dict, after: dict, table: str) -> bool:
    b = before['logical']['tables'].get(table, {}).get('sha256')
    a = after['logical']['tables'].get(table, {}).get('sha256')
    return b is not None and a is not None and b == a


def _row_digest_from_rows(rows: list[list]) -> str:
    import hashlib
    encoded = sorted(json.dumps(r, sort_keys=True, ensure_ascii=True,
                                separators=(',', ':')) for r in rows)
    return hashlib.sha256('\n'.join(encoded).encode('utf-8')).hexdigest()


def _columns(snapshot: dict, table: str) -> list[str]:
    return snapshot.get('columns', {}).get(table, [])


def _marker_expectation(source: dict, applied_at_utc: str | None) -> list:
    return [iface.CANDIDATE_COMPONENT, iface.CANDIDATE_VERSION, source['plan'],
            source['family'], source['version_label'],
            applied_at_utc if applied_at_utc is not None else '<applied_at_utc>']


def _expected_vent_reconciliation(before: dict) -> list[list]:
    from scripts.parallel.p5_storage_auth.cp03_migration import (
        is_windowed_vent_identity, GREENHOUSE_NON_TERMINAL_STATES,
    )
    cols = _columns(before, 'vent_simulation_operations')
    op_idx = cols.index('operation_id')
    key_idx = cols.index('resource_key')
    status_idx = cols.index('status')
    rows = _raw_rows(before, 'vent_simulation_operations') or []
    blocked = []
    for row in rows:
        if row[status_idx] in GREENHOUSE_NON_TERMINAL_STATES:
            if not is_windowed_vent_identity(row[key_idx]):
                blocked.append(row[op_idx])
    return sorted(blocked)


def verify_migration(before: dict, after: dict, *, source: dict,
                     plan_result: dict,
                     applied_at_utc: str | None = None) -> dict:
    '''Compare canonical before/after snapshots; return a structured record.'''
    problems: list[str] = []
    family = source['family']
    before_tables = list(before['tables'])
    after_tables = list(after['tables'])
    introduced_tables = sorted(set(after_tables) - set(before_tables))
    removed_tables = sorted(set(before_tables) - set(after_tables))
    unchanged = [t for t in before_tables if t in after_tables]

    before_obj = {(o[0], o[1]) for o in before['schema_objects']}
    after_obj = {(o[0], o[1]) for o in after['schema_objects']}
    introduced_objects = sorted([list(x) for x in (after_obj - before_obj)])
    removed_objects = sorted([list(x) for x in (before_obj - after_obj)])

    if removed_tables:
        problems.append(f'removed tables: {removed_tables}')
    if removed_objects:
        problems.append(f'removed schema objects: {removed_objects}')

    # ---- Version identity ---------------------------------------------- #
    version_before = before['user_version']
    version_after = after['user_version']
    if family == iface.SCHEMA_GREENHOUSE_STORE:
        if version_before not in iface.GREENHOUSE_LEGACY_VERSIONS:
            problems.append(
                f'greenhouse migration started from unexpected version {version_before}')
        if version_after != iface.GREENHOUSE_VENT_SCHEMA_VERSION:
            problems.append(
                f'greenhouse version after migration is {version_after}, expected '
                f'{iface.GREENHOUSE_VENT_SCHEMA_VERSION}')
    else:
        if version_after != version_before:
            problems.append(
                f'source-owned PRAGMA user_version changed: {version_before} -> {version_after}')

    # ---- Per-table conservation --------------------------------------- #
    transformed: dict = {}
    unchanged_verified: list[str] = []
    reintroduced_ok: set[str] = set()
    if family == iface.SCHEMA_GREENHOUSE_STORE:
        reconciled = 'vent_legacy_reconciliation'
        # The source's own additive delta: light_samples may be rebuilt to the
        # scoped shape; every other pre-existing table must be byte-identical.
        for table in unchanged:
            if table == 'light_samples':
                continue
            if table == reconciled:
                continue  # absent before; present after (introduced)
            if _same_rows(before, after, table) and _same_digest(before, after, table):
                unchanged_verified.append(table)
            else:
                problems.append(f'table {table} changed across migration')
        # light_samples: old rows preserve every value; farm/plot become ''.
        old_cols = _columns(before, 'light_samples')
        new_cols = _columns(after, 'light_samples')
        old_rows = _raw_rows(before, 'light_samples') or []
        new_rows = _raw_rows(after, 'light_samples') or []
        if len(old_rows) != len(new_rows):
            problems.append(
                f'light_samples row count changed: {len(old_rows)} -> {len(new_rows)}')
        if tuple(old_cols) == tuple(LEGACY_LIGHT_COLUMNS):
            expected_rows = []
            for row in old_rows:
                kind, ts, payload, created = row
                expected_rows.append([kind, ts, '', '', payload, created])
            if sorted(new_rows, key=str) != sorted(expected_rows, key=str):
                problems.append('legacy light_samples projection mismatch')
            if tuple(new_cols) != tuple(SCOPED_LIGHT_COLUMNS):
                problems.append(f'unexpected scoped light_samples columns {new_cols}')
            transformed['light_samples'] = {
                'kind': 'legacy_unscoped_to_scoped_rebuild',
                'expected_transformed_fields': {
                    'farm': "''", 'plot': "''",
                },
                'preserved_fields': ['kind', 'timestamp_utc', 'payload',
                                     'created_at'],
                'identity_mapping': '(kind, timestamp_utc) -> (kind, timestamp_utc, \'\', \'\')',
                'rows_before': len(old_rows), 'rows_after': len(new_rows),
            }
        else:
            if new_cols != old_cols:
                problems.append('scoped light_samples column set changed')
            if not (_same_rows(before, after, 'light_samples')
                    and _same_digest(before, after, 'light_samples')):
                problems.append('scoped light_samples rows/DDL changed')
            else:
                unchanged_verified.append('light_samples')
        # vent_legacy_reconciliation: introduced, exact expected seed set.
        if reconciled not in after_tables:
            problems.append('vent_legacy_reconciliation table missing after migration')
        else:
            expected_ops = _expected_vent_reconciliation(before)
            rec_rows = _raw_rows(after, reconciled) or []
            rec_cols = _columns(after, reconciled)
            if rec_cols != ['operation_id', 'blocked_at', 'reason']:
                problems.append(f'unexpected reconciliation columns {rec_cols}')
            found_ops = sorted(r[0] for r in rec_rows)
            if found_ops != expected_ops:
                problems.append(
                    f'reconciliation rows {found_ops} != expected {expected_ops}')
            if plan_result.get('reconciliation_seeded') != len(expected_ops):
                problems.append(
                    'reconciliation_seeded count disagrees with the computed legacy set')
            from scripts.parallel.p5_storage_auth.cp03_migration import (
                GREENHOUSE_RECONCILIATION_REASON,
            )
            for row in rec_rows:
                if row[2] != GREENHOUSE_RECONCILIATION_REASON:
                    problems.append('reconciliation reason differs from the pinned text')
                if not isinstance(row[1], str) or not _UTC_RE.fullmatch(row[1]):
                    problems.append('reconciliation blocked_at is not a UTC instant')
            transformed['vent_legacy_reconciliation'] = {
                'kind': 'introduced_additive_ledger',
                'blocked_operation_ids': found_ops,
                'non_terminal_legacy_only': True,
            }
        # Every other introduced table must be an EMPTY additive source table.
        for table in introduced_tables:
            if table == reconciled:
                continue
            count = after['row_counts'].get(table)
            if count != 0:
                problems.append(
                    f'introduced source table {table} has {count} unexpected rows')
    else:
        for table in unchanged:
            if _same_rows(before, after, table) and _same_digest(before, after, table):
                unchanged_verified.append(table)
                continue
            if family == iface.SCHEMA_CP02_FIXTURE and table == 'c02_membership':
                if _columns(before, table) != _columns(after, table):
                    problems.append('rebuilt c02_membership column list changed')
                if not _same_rows(before, after, table):
                    problems.append('rebuilt c02_membership rows changed')
                if before['row_counts'][table] != after['row_counts'][table]:
                    problems.append('rebuilt c02_membership row count changed')
                transformed['c02_membership'] = {
                    'kind': 'constraint_rebuild_preserving_identity',
                    'rows_before': before['row_counts'][table],
                    'rows_after': after['row_counts'][table],
                    'rows_identical': _same_rows(before, after, table),
                    'columns_identical': True,
                    'schema_delta': 'composite crop foreign key added '
                                    '(tenant_id,farm_id,plot_id,crop_session_id)',
                }
                continue
            problems.append(f'table {table} changed across migration')
        # Introduced table must be exactly the candidate marker with exactly
        # one well-formed row.
        for table in introduced_tables:
            if table == 'c03_schema_meta':
                rows = _raw_rows(after, table) or []
                if len(rows) != 1:
                    problems.append('candidate marker table must have exactly one row')
                else:
                    row = rows[0]
                    expected_prefix = [iface.CANDIDATE_COMPONENT,
                                       iface.CANDIDATE_VERSION, source['plan'],
                                       source['family'], source['version_label']]
                    if row[:5] != expected_prefix:
                        problems.append(
                            f'candidate marker row mismatch: {row[:5]!r}')
                    if not isinstance(row[5], str) or not _UTC_RE.fullmatch(row[5]):
                        problems.append('candidate marker applied_at_utc invalid')
                    if applied_at_utc is not None and row[5] != applied_at_utc:
                        problems.append('candidate marker applied_at_utc mismatch')
                    transformed['c03_schema_meta'] = {
                        'kind': 'candidate_marker_introduced',
                        'row': row,
                    }
            else:
                problems.append(f'unexpected introduced table {table}')

    # ---- Identity / history tables explicitly enumerated ---------------- #
    protected_by_family = {
        iface.SCHEMA_GREENHOUSE_STORE: [
            'irrigation_states', 'irrigation_events', 'pump_simulation_cycles',
            'pump_simulation_events', 'pump_simulation_operations',
            'pump_simulation_policies', 'vent_simulation_states',
            'vent_simulation_events', 'vent_simulation_operations',
        ],
        iface.SCHEMA_F02_IOT: [
            'iot_tenant', 'iot_plot', 'iot_node', 'iot_credential_ref',
            'iot_binding_revision', 'iot_session', 'iot_boot',
            'iot_stream_cursor', 'iot_registry_audit',
            'f02_registry_ext_meta', 'f02_b23_meta',
        ],
        iface.SCHEMA_F03_LEDGER: [
            'f03_ledger_meta', 'f03_command_ledger', 'f03_command_outbox',
            'f03_dispatch_attempt', 'f03_operation_inbox',
        ],
        iface.SCHEMA_CP02_FIXTURE: [
            'c02_tenant', 'c02_farm', 'c02_plot', 'c02_crop_session',
            'c02_device', 'c02_user', 'c02_auth_session', 'c02_membership',
            'c02_device_grant', 'c02_record', 'c02_record_history',
            'c02_auth_audit',
        ],
    }[family]
    history_conserved = {}
    for table in protected_by_family:
        if table not in before_tables or table not in after_tables:
            continue
        rows_same = _same_rows(before, after, table)
        if not rows_same:
            problems.append(f'protected table {table} rows changed')
        history_conserved[table] = {
            'rows_before': before['row_counts'][table],
            'rows_after': after['row_counts'][table],
            'rows_identical': rows_same,
            'columns_identical': _columns(before, table) == _columns(after, table),
        }
        if family == iface.SCHEMA_CP02_FIXTURE and table == 'c02_membership':
            # Row content must be identical even though the DDL changed.
            history_conserved[table]['schema_changed_by_design'] = True
        elif not _same_digest(before, after, table) and family != iface.SCHEMA_GREENHOUSE_STORE:
            problems.append(f'protected table {table} stored DDL changed')

    # ---- Required post-state invariants --------------------------------- #
    fk_after = after.get('foreign_keys', {})
    integrity_after = after.get('integrity', {})
    if not fk_after.get('clean'):
        problems.append(f'foreign key violations after migration: {fk_after}')
    if not integrity_after.get('ok'):
        problems.append(f'integrity check failed after migration: {integrity_after}')

    # ---- Introduced / removed candidate objects ------------------------- #
    candidate_introduced = [o for o in introduced_objects if o[1].startswith('c03_')]
    unexpected_introduced = [
        o for o in introduced_objects
        if not o[1].startswith('c03_')
        and not (family == iface.SCHEMA_GREENHOUSE_STORE
                 and o[1] in ('vent_legacy_reconciliation',))]
    if unexpected_introduced:
        problems.append(f'unexpected introduced objects: {unexpected_introduced}')

    return {
        'family': family,
        'problems': problems,
        'passed': not problems,
        'version_identity': {'before': version_before, 'after': version_after},
        'schema_identity': {
            'before': before['schema_identity'],
            'after': after['schema_identity'],
        },
        'table_inventory': {
            'before': before_tables, 'after': after_tables,
            'introduced_tables': introduced_tables,
            'removed_tables': removed_tables,
        },
        'row_counts': {
            'before': before['row_counts'], 'after': after['row_counts'],
            'total_before': sum(before['row_counts'].values()),
            'total_after': sum(after['row_counts'].values()),
        },
        'canonical_logical_digests': {
            'before': before['logical']['digest'],
            'after': after['logical']['digest'],
            'note': ('whole-database logical digests differ by design (additive '
                     'objects/rows); per-table conservation is enforced below'),
        },
        'unchanged_tables_verified_identical': sorted(unchanged_verified),
        'transformed_tables': transformed,
        'protected_history_audit_conservation': history_conserved,
        'introduced_schema_objects': introduced_objects,
        'candidate_introduced_objects': candidate_introduced,
        'removed_schema_objects': removed_objects,
        'foreign_key_check': fk_after,
        'integrity_check': integrity_after,
        'deprecated_fields': [],
    }


__all__ = ['verify_migration', 'encode_row']
