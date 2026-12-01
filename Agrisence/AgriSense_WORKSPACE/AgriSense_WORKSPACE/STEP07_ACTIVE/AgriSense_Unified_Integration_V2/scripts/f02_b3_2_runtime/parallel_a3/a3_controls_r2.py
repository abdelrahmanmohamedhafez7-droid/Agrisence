"""A3-CP01-R2 finite causal controls for the serving-process attestation (R2-B).

Six failure partitions plus one positive case, all on **synthetic stand-ins**: no
control starts a server, opens the repository default database, or touches a
historical protected database.  The subject under test is the parent-side
validator ``a3_serve.validate_server_attestation`` — the thing that decides whether
a serving process's evidence may be accepted.

Partitions required by the assignment:
  1. missing mandatory server attestation
  2. malformed or incomplete mandatory record
  3. incorrect server PID, run or assignment identity
  4. app/store/PRAGMA disagreement
  5. explicit failed safety outcome
  6. valid actual serving process (positive; the real processes are exercised by
     the R2-C scenario, this control proves the validator accepts a complete,
     self-consistent record of the same shape)
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import a3_serve  # noqa: E402

SCHEMA = 'a3-server-db-attestation-v1'


def _stand_in(tmp: Path) -> tuple[Path, dict]:
    """A synthetic but complete, self-consistent record for a throw-away file."""
    db = tmp / 'state.sqlite3'
    db.write_bytes(b'')  # exists so the file-identity check has something to stat
    st = db.stat()
    startup = {
        'interpreter': sys.executable,
        'version': '%d.%d.%d' % sys.version_info[:3],
        'flags': {'E': True, 's': True, 'S': True, 'B': True},
        'user_site_enabled': False,
        'sitecustomize_loaded': False,
        'usercustomize_loaded': False,
        'pythonstartup_set': False,
        'pythonhome_set': False,
        'pth_files': [],
        'pth_verified': {},
        'app_modules_imported_before_gate': [],
        'problems': [],
        'launch': {'present': True, 'verdict': 'SUPPRESSED_OK', 'suppressed': True,
                   'site_ran': False, 'gate_passed': True},
    }
    record = {
        'schema': SCHEMA,
        'SERVER_PHASE': 'INITIAL',
        'SERVER_PID': os.getpid(),
        'RUN_ID': 'r2-controls-run',
        'ASSIGNMENT_ID': 'r2-controls-assignment',
        'ASSIGNED_DIR': str(tmp),
        'INTERPRETER': sys.executable,
        'PYTHON_VERSION': '%d.%d.%d' % sys.version_info[:3],
        'STARTUP_SUPPRESSION': {'verdict': 'SUPPRESSED_OK', 'flags': startup['flags'],
                                'site_activation': {'pth_verified': []}},
        'STARTUP_GATE': {'A3_DB_GUARD': 'PASS', 'REASON': None, 'startup_problems': []},
        'DB_ENV_NAME': 'AGRISENSE_DB_PATH',
        'DB_ENV_VALUE': str(db),
        'FORBIDDEN_DB_VARIABLE_ABSENT': True,
        'APP_DB_PATH': str(db),
        'STORE_DB_PATH': str(db),
        'SQLITE_PRAGMA_DATABASE_LIST': [[0, 'main', str(db)], [2, 'temp', '']],
        'SQLITE_PRAGMA_MAIN': [0, 'main', str(db)],
        'EXPECTED_DISPOSABLE_DB': str(db),
        'DATABASE_FILE_IDENTITY': {'dev': st.st_dev, 'ino': st.st_ino, 'size': st.st_size,
                                   'mtime_ns': st.st_mtime_ns, 'path': str(db)},
        'MANDATORY_SERVER_SAFETY': {'gate': 'PASS', 'tripwire': 'EMPTY', 'startup': 'PASS',
                                    'launch': 'SUPPRESSED_OK', 'db_agreement': 'PASS',
                                    'forbidden_variable': 'ABSENT', 'verdict': 'PASS'},
        'tripwire_hits': [],
        'gate_pass': True,
        'startup': startup,
    }
    return db, record


def controls() -> list[tuple[str, callable]]:
    """Each control runs isolated; a control passes when the validator behaves."""

    def _check(name, mutate, expect_ok, expect_reason, *, delete=False, raw=None):
        tmp = Path(tempfile.mkdtemp(prefix='a3-r2-ctl-', dir=os.environ.get('TMPDIR') or None))
        try:
            db, record = _stand_in(tmp)
            path = tmp / 'attestation.json'
            if raw is not None:
                path.write_text(raw, encoding='utf-8')
            elif not delete:
                payload = copy.deepcopy(record)
                if mutate:
                    mutate(payload, db)
                path.write_text(json.dumps(payload), encoding='utf-8')
            result = a3_serve.validate_server_attestation(
                path, expected_pid=os.getpid(), expected_phase='INITIAL',
                run_id='r2-controls-run', assignment_id='r2-controls-assignment',
                assigned_dir=str(tmp), db_path=db, interpreter=sys.executable,
                python_version='%d.%d.%d' % sys.version_info[:3])
            if expect_ok:
                ok = result['ok'] is True
            else:
                # a control may accept a set of equivalent controlled reasons (a more
                # precise member-level predicate supersedes the aggregate one under A1)
                wanted = expect_reason if isinstance(expect_reason, tuple) else (expect_reason,)
                ok = result['ok'] is False and result['reason'] in wanted
            detail = f"ok={result['ok']} reason={result['reason']}"
            return bool(ok), detail
        finally:
            for p in sorted(tmp.rglob('*'), reverse=True):
                p.unlink() if p.is_file() else p.rmdir()
            tmp.rmdir()

    def c_missing():
        return _check('missing', None, False, 'SERVER_ATTESTATION_MISSING', delete=True)

    def c_malformed():
        return _check('malformed', None, False, 'SERVER_ATTESTATION_MALFORMED',
                      raw='{"SERVER_PHASE": "INITIAL", ')

    def c_incomplete():
        def mutate(rec, db):
            rec.pop('STARTUP_GATE')
        return _check('incomplete', mutate, False, 'SERVER_ATTESTATION_INCOMPLETE')

    def c_incomplete_startup():
        def mutate(rec, db):
            rec.pop('startup')
        return _check('incomplete_startup', mutate, False, 'SERVER_ATTESTATION_STARTUP_INCOMPLETE')

    def c_pid():
        def mutate(rec, db):
            rec['SERVER_PID'] = os.getpid() + 1
        return _check('pid', mutate, False, 'SERVER_ATTESTATION_PID_MISMATCH')

    def c_run():
        def mutate(rec, db):
            rec['RUN_ID'] = 'some-other-run'
        return _check('run', mutate, False, 'SERVER_ATTESTATION_RUN_MISMATCH')

    def c_assignment():
        def mutate(rec, db):
            rec['ASSIGNMENT_ID'] = 'other-assignment'
        return _check('assignment', mutate, False, 'SERVER_ATTESTATION_ASSIGNMENT_MISMATCH')

    def c_phase():
        def mutate(rec, db):
            rec['SERVER_PHASE'] = 'CONTROLLED_RESTART'
        return _check('phase', mutate, False, 'SERVER_ATTESTATION_PHASE_MISMATCH')

    def c_app_db():
        def mutate(rec, db):
            rec['APP_DB_PATH'] = str(db.parent / 'other.sqlite3')
        return _check('app_db', mutate, False, 'SERVER_ATTESTATION_DB_DISAGREEMENT')

    def c_store_db():
        def mutate(rec, db):
            rec['STORE_DB_PATH'] = str(db.parent / 'elsewhere.sqlite3')
        return _check('store_db', mutate, False, 'SERVER_ATTESTATION_DB_DISAGREEMENT')

    def c_pragma():
        def mutate(rec, db):
            other = str(db.parent / 'pragma-elsewhere.sqlite3')
            rec['SQLITE_PRAGMA_DATABASE_LIST'] = [[0, 'main', other]]
            rec['SQLITE_PRAGMA_MAIN'] = [0, 'main', other]
        return _check('pragma', mutate, False, 'SERVER_ATTESTATION_PRAGMA_DISAGREEMENT')

    def c_forbidden_var():
        def mutate(rec, db):
            rec['FORBIDDEN_DB_VARIABLE_ABSENT'] = False
        return _check('forbidden_var', mutate, False,
                      'SERVER_ATTESTATION_FORBIDDEN_VARIABLE_PRESENT')

    def c_safety():
        def mutate(rec, db):
            rec['MANDATORY_SERVER_SAFETY'] = dict(rec['MANDATORY_SERVER_SAFETY'],
                                                  db_agreement='FAIL', verdict='FAIL')
        # retained control: the record must still be rejected.  Under closeout A1 the
        # member-level predicate reports first; the aggregate predicate remains as a
        # defence-in-depth check, so either controlled reason satisfies this control.
        return _check('safety', mutate, False,
                      ('SERVER_ATTESTATION_SAFETY_MEMBER_WRONG',
                       'SERVER_ATTESTATION_SAFETY_NOT_SATISFIED'))

    def c_gate():
        def mutate(rec, db):
            rec['STARTUP_GATE'] = {'A3_DB_GUARD': 'FAIL', 'REASON': 'A3_ROOT_UNSAFE',
                                   'startup_problems': []}
        return _check('gate', mutate, False, 'SERVER_ATTESTATION_GATE_NOT_PASSED')

    def c_tripwire():
        def mutate(rec, db):
            rec['tripwire_hits'] = ['api']
        return _check('tripwire', mutate, False, 'SERVER_ATTESTATION_TRIPWIRE_NONEMPTY')

    def c_identity():
        def mutate(rec, db):
            rec['DATABASE_FILE_IDENTITY'] = dict(rec['DATABASE_FILE_IDENTITY'],
                                                 ino=rec['DATABASE_FILE_IDENTITY']['ino'] + 1)
        return _check('identity', mutate, False, 'SERVER_ATTESTATION_DB_IDENTITY_MISMATCH')

    def c_positive():
        return _check('positive', None, True, None)

    # ---------------- closeout A1: every mandatory safety member --------------
    # For each required member: missing, wrong/failing, malformed.  Parameterized from
    # the validator's own table so the controls cannot drift from the requirement.
    def member_case(member, kind):
        def mutate(rec, db):
            block = dict(rec['MANDATORY_SERVER_SAFETY'])
            if kind == 'missing':
                block.pop(member)
            elif kind == 'wrong':
                block[member] = 'FAIL'
            else:  # malformed: right word, wrong type
                block[member] = ['PASS'] if block.get(member) == 'PASS' else True
            rec['MANDATORY_SERVER_SAFETY'] = block
        reason = {'missing': 'SERVER_ATTESTATION_SAFETY_MEMBER_MISSING',
                  'wrong': 'SERVER_ATTESTATION_SAFETY_MEMBER_WRONG',
                  'malformed': 'SERVER_ATTESTATION_SAFETY_MEMBER_MALFORMED'}[kind]
        return lambda: _check(f'safety-{member}-{kind}', mutate, False, reason)

    def c_safety_not_object():
        def mutate(rec, db):
            rec['MANDATORY_SERVER_SAFETY'] = 'PASS'
        return _check('safety-not-object', mutate, False, 'SERVER_ATTESTATION_SAFETY_MALFORMED')

    def c_safety_verdict_only():
        """A block carrying ONLY the aggregate verdict must not be accepted."""
        def mutate(rec, db):
            rec['MANDATORY_SERVER_SAFETY'] = {'verdict': 'PASS'}
        return _check('safety-verdict-only', mutate, False,
                      'SERVER_ATTESTATION_SAFETY_MEMBER_MISSING')

    def c_safety_contradiction():
        """verdict=PASS while an individual member fails must still reject."""
        def mutate(rec, db):
            block = dict(rec['MANDATORY_SERVER_SAFETY'])
            block['db_agreement'] = 'FAIL'
            rec['MANDATORY_SERVER_SAFETY'] = block   # verdict deliberately left as PASS
        return _check('safety-contradiction', mutate, False,
                      'SERVER_ATTESTATION_SAFETY_MEMBER_WRONG')

    # ---------------- closeout A2: PRAGMA main-row consistency ----------------
    def c_main_row_missing():
        def mutate(rec, db):
            rec['SQLITE_PRAGMA_DATABASE_LIST'] = [[2, 'temp', '']]
        return _check('main-row-missing', mutate, False,
                      'SERVER_ATTESTATION_PRAGMA_MAIN_ROW_MISSING')

    def c_main_row_duplicate():
        def mutate(rec, db):
            rec['SQLITE_PRAGMA_DATABASE_LIST'] = [[0, 'main', str(db)], [1, 'main', str(db)]]
        return _check('main-row-duplicate', mutate, False,
                      'SERVER_ATTESTATION_PRAGMA_MAIN_ROW_DUPLICATE')

    def c_main_row_malformed():
        def mutate(rec, db):
            rec['SQLITE_PRAGMA_DATABASE_LIST'] = [[0, 'main'], [2, 'temp', '']]
        return _check('main-row-malformed', mutate, False,
                      'SERVER_ATTESTATION_PRAGMA_MAIN_ROW_MALFORMED')

    def c_main_row_not_main():
        def mutate(rec, db):
            rec['SQLITE_PRAGMA_DATABASE_LIST'] = [[0, 'mainx', str(db)]]
        return _check('main-row-not-main', mutate, False,
                      'SERVER_ATTESTATION_PRAGMA_MAIN_ROW_MISSING')

    def c_main_row_identity():
        def mutate(rec, db):
            rec['SQLITE_PRAGMA_DATABASE_LIST'] = [[9, 'main', str(db)]]
        return _check('main-row-identity', mutate, False,
                      'SERVER_ATTESTATION_PRAGMA_MAIN_ROW_IDENTITY_MISMATCH')

    def c_main_row_path():
        def mutate(rec, db):
            rec['SQLITE_PRAGMA_DATABASE_LIST'] = [[0, 'main', str(db.parent / 'other.sqlite3')],
                                                  [2, 'temp', '']]
        return _check('main-row-path', mutate, False,
                      'SERVER_ATTESTATION_PRAGMA_MAIN_ROW_DISAGREEMENT')

    def c_main_row_foreign_db():
        """The list row AND pragma_main agree with each other but not with the expected DB."""
        def mutate(rec, db):
            other = str(db.parent / 'foreign.sqlite3')
            rec['SQLITE_PRAGMA_DATABASE_LIST'] = [[0, 'main', other]]
            rec['SQLITE_PRAGMA_MAIN'] = [0, 'main', other]
        return _check('main-row-foreign-db', mutate, False,
                      'SERVER_ATTESTATION_PRAGMA_DISAGREEMENT')

    def c_list_not_rows():
        def mutate(rec, db):
            rec['SQLITE_PRAGMA_DATABASE_LIST'] = ['main']
        return _check('list-not-rows', mutate, False,
                      'SERVER_ATTESTATION_PRAGMA_ROW_MALFORMED')

    closeout_controls = [
        ('R2-08 mandatory safety is not an object', c_safety_not_object),
        ('R2-08b safety block carries only the aggregate verdict', c_safety_verdict_only),
        ('R2-08c safety contradiction (verdict PASS, member FAIL)', c_safety_contradiction),
    ]
    for member in a3_serve.REQUIRED_SAFETY:
        for kind in ('missing', 'wrong', 'malformed'):
            closeout_controls.append(
                (f'R2-09 mandatory safety member {member!r} {kind}', member_case(member, kind)))
    closeout_controls += [
        ('R2-10 PRAGMA main row missing', c_main_row_missing),
        ('R2-10b PRAGMA main row duplicated', c_main_row_duplicate),
        ('R2-10c PRAGMA main row malformed (short row)', c_main_row_malformed),
        ('R2-10d PRAGMA list has no row named main', c_main_row_not_main),
        ('R2-10e PRAGMA main-row identity disagrees with SQLITE_PRAGMA_MAIN', c_main_row_identity),
        ('R2-10f PRAGMA main-row path disagrees with SQLITE_PRAGMA_MAIN', c_main_row_path),
        ('R2-10g main row and pragma_main agree but target a foreign database', c_main_row_foreign_db),
        ('R2-10h PRAGMA database_list is not a list of rows', c_list_not_rows),
    ]

    return [
        ('R2-01 mandatory server attestation missing (no file)', c_missing),
        ('R2-02 malformed mandatory record (truncated JSON)', c_malformed),
        ('R2-03 incomplete mandatory record (STARTUP_GATE removed)', c_incomplete),
        ('R2-03b incomplete startup block', c_incomplete_startup),
        ('R2-04 incorrect server PID', c_pid),
        ('R2-04b incorrect run identity', c_run),
        ('R2-04c incorrect assignment identity', c_assignment),
        ('R2-04d incorrect phase', c_phase),
        ('R2-05 app/store/PRAGMA disagreement (app path)', c_app_db),
        ('R2-05b app/store/PRAGMA disagreement (store path)', c_store_db),
        ('R2-05c app/store/PRAGMA disagreement (PRAGMA main)', c_pragma),
        ('R2-05d forbidden AGRISENCE_DB_PATH reported present', c_forbidden_var),
        ('R2-06 explicit failed safety outcome', c_safety),
        ('R2-06b gate not passed', c_gate),
        ('R2-06c tripwire nonempty', c_tripwire),
        ('R2-06d database file identity mismatch', c_identity),
        ('R2-07 valid complete serving-process record accepted', c_positive),
        *closeout_controls,
    ]


def run_all() -> dict:
    results = []
    failures = []
    for name, fn in controls():
        try:
            ok, detail = fn()
        except BaseException as exc:  # noqa: BLE001 - a crash is a failed control
            ok, detail = False, f'{exc.__class__.__name__}: {exc}'
        results.append({'control': name, 'passed': bool(ok), 'detail': detail})
        if not ok:
            failures.append(name)
    return {'suite': 'A3-CP01-R2 server attestation controls', 'controls': len(results),
            'passed': len(results) - len(failures), 'failed': len(failures),
            'failures': failures, 'results': results}


if __name__ == '__main__':
    import json as _json
    outcome = run_all()
    print(_json.dumps(outcome, indent=2))
    raise SystemExit(0 if outcome['failed'] == 0 else 1)
