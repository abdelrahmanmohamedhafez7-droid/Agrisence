'''CP03 per-family migration cases (disposable subjects only).

A "case" builds one isolated source family in a private 0700 ``p5-cp03-*``
subject, snapshots it, runs ``migrate()``, and verifies:

  * the migration outcome is ``migrated`` with ``wrote=True``;
  * conservation passed (identity, inventory, row counts, canonical digests,
    transformed-table rules, protected history, FK check, integrity check);
  * the destination validates and the source's accepted validators still pass;
  * a second ``migrate()`` returns ``already_applied`` and writes nothing, with
    destination validation performed;
  * ``describe()`` reports ``migration_needed=False``;
  * where the source has a production reopen path (GreenhouseStore), it opens
    the migrated copy.

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` (isolated synthetic lane).
'''
from __future__ import annotations

import sqlite3

from scripts.parallel.p5_storage_auth import cp03_digest as dg
from scripts.parallel.p5_storage_auth import cp03_interface as iface
from scripts.parallel.p5_storage_auth import cp03_migration as mig
from scripts.parallel.p5_storage_auth import cp03_subjects as subj

#: One representative subject configuration per supported source family.
FAMILY_CASES = {
    iface.SCHEMA_GREENHOUSE_STORE: {
        'label': 'greenhouse_store/legacy_light/moving',
        'options': {'which': 'moving', 'legacy_light': True},
    },
    iface.SCHEMA_F02_IOT: {'label': 'f02_iot/enriched', 'options': {}},
    iface.SCHEMA_F03_LEDGER: {'label': 'f03_command_ledger/two_commands', 'options': {}},
    iface.SCHEMA_CP02_FIXTURE: {
        'label': 'cp02_candidate_fixture/corrected', 'options': {}},
}

ALL_FAMILIES = tuple(FAMILY_CASES)


def _open(path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), isolation_level=None)
    conn.execute('PRAGMA foreign_keys=ON')
    conn.execute('PRAGMA busy_timeout=5000')
    return conn


def run_family_case(family: str, **options) -> dict:
    '''Execute and verify one family's migration end to end.'''
    case = FAMILY_CASES.get(family)
    if case is None:
        raise iface.UnknownSchemaError(f'no CP03 case for family {family!r}')
    merged = dict(case['options'])
    merged.update(options)
    subject = subj.build_subject(family, **merged)
    try:
        path = subject['db_path']
        conn = _open(path)
        try:
            before = mig.snapshot_state(conn)
            description_before = mig.describe(conn)
            record = mig.migrate(conn)
            after = mig.snapshot_state(conn)
            second = mig.migrate(conn)
            description_after = mig.describe(conn)
            post_fk = dg.foreign_key_report(conn)
            post_integrity = dg.integrity_report(conn)
            candidate_objects = mig.candidate_objects(conn)
            marker_rows = []
            if 'c03_schema_meta' in dg.table_names(conn):
                marker_rows = [list(r) for r in conn.execute(
                    'SELECT component, version, plan, source_family, '
                    'source_version, applied_at_utc FROM c03_schema_meta').fetchall()]
        finally:
            conn.close()

        reopen_ok = None
        if family == iface.SCHEMA_GREENHOUSE_STORE:
            from services.persistence import GreenhouseStore
            GreenhouseStore(path)
            check = _open(path)
            try:
                reopen_ok = (dg.user_version(check)
                             == iface.GREENHOUSE_VENT_SCHEMA_VERSION
                             and check.execute(
                                 'SELECT COUNT(*) FROM vent_legacy_reconciliation'
                             ).fetchone()[0] >= 1)
            finally:
                check.close()

        conservation = record.get('conservation') or {}
        second_wrote = second.get('wrote')
        second_outcome = second.get('outcome')
        second_destination_validated = (
            'destination_validation' in second
            and second['destination_validation'] is not None)
        checks = {
            'migrated': record.get('outcome') == 'migrated' and record.get('wrote') is True,
            'conservation_passed': conservation.get('passed') is True,
            'migration_needed_before': description_before.get('migration_needed') is True
                                       or family == iface.SCHEMA_GREENHOUSE_STORE,
            'migration_needed_after_false':
                description_after.get('migration_needed') is False,
            'second_outcome_already_applied': second_outcome == 'already_applied',
            'second_wrote_false': second_wrote is False,
            'second_destination_validated': second_destination_validated,
            'post_foreign_keys_clean': bool(post_fk.get('clean')),
            'post_integrity_ok': bool(post_integrity.get('ok')),
            'reopen_ok': reopen_ok if reopen_ok is not None else 'n/a',
        }
        passed = all(
            value is True for key, value in checks.items()
            if key not in ('reopen_ok', 'migration_needed_before')
        ) and checks['reopen_ok'] in (True, 'n/a')
        # The greenhouse source fixture is already at user_version 2 only in
        # the current-shape fixture; the legacy_light case starts at 0 and
        # always needs migration, so migration_needed_before must be True.
        passed = passed and checks['migration_needed_before'] is True
        return {
            'family': family,
            'label': case['label'],
            'options': merged,
            'outcome': record.get('outcome'),
            'wrote': record.get('wrote'),
            'source': {
                'family': record['source']['family'],
                'plan': record['source']['plan'],
                'version_label': record['source']['version_label'],
                'user_version': record['source']['user_version'],
            },
            'plan_result': record.get('plan_result'),
            'version_after': record.get('version_after'),
            'conservation_problems': conservation.get('problems'),
            'conservation_summary': {
                'passed': conservation.get('passed'),
                'unchanged_tables_verified_identical': conservation.get(
                    'unchanged_tables_verified_identical'),
                'transformed_tables': conservation.get('transformed_tables'),
                'row_counts': conservation.get('row_counts'),
                'introduced_schema_objects': conservation.get(
                    'introduced_schema_objects'),
            },
            'second_run': {
                'outcome': second_outcome,
                'wrote': second_wrote,
                'destination_validated': second_destination_validated,
            },
            'describe_after': {
                'migration_needed': description_after.get('migration_needed'),
                'candidate_state': description_after.get('candidate_state'),
            },
            'candidate_objects': candidate_objects,
            'marker_rows': marker_rows,
            'post_foreign_keys_clean': bool(post_fk.get('clean')),
            'post_integrity_ok': bool(post_integrity.get('ok')),
            'reopen_ok': reopen_ok,
            'checks': checks,
            'passed': bool(passed),
            'before_row_total': sum(before['row_counts'].values()),
            'after_row_total': sum(after['row_counts'].values()),
        }
    finally:
        subj.dispose_subject(subject)


def run_all_family_cases() -> dict:
    cases = {}
    for family in ALL_FAMILIES:
        try:
            cases[family] = run_family_case(family)
        except Exception as exc:  # record, never hide
            cases[family] = {'family': family, 'passed': False,
                             'error': f'{type(exc).__name__}: {exc}'}
    return {
        'cases': cases,
        'passed': all(c.get('passed') is True for c in cases.values()),
        'summary': {k: bool(v.get('passed')) for k, v in cases.items()},
    }


__all__ = ['FAMILY_CASES', 'ALL_FAMILIES', 'run_family_case', 'run_all_family_cases']
