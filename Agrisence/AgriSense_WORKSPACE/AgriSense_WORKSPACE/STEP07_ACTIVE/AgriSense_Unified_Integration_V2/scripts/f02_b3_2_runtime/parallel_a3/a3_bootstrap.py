"""A3 bootstrap: install the import tripwire, then run the fail-closed gate.

This module is the *earliest* boundary an A3 process can establish for itself: it
must be the first A3 code executed in an application-capable process.  Call
``enter_guarded_context()`` before importing anything from the backend.

The tripwire is a ``sys.meta_path`` finder that records — and does not block —
imports of application roots.  Recording rather than blocking is deliberate: the
gate decides, and a hit *before* the gate passes is a hard failure reported with
the actual module names, which is stronger evidence than a silent block.
"""
from __future__ import annotations

import json
import os
import sys
import time

APP_ROOTS = ('api', 'agrisense', 'services', 'component_registry',
             'controllers', 'rules', 'models', 'config', 'data_collection')

_state: dict = {'installed': False, 'gate_passed': False, 'hits': [], 'gate': None}


class _Tripwire:
    def find_spec(self, fullname, path=None, target=None):  # noqa: ANN001
        root = fullname.split('.')[0]
        if root in APP_ROOTS and not _state['gate_passed']:
            _state['hits'].append(fullname)
            path_file = os.environ.get('A3_TRIPWIRE_PATH')
            if path_file:
                try:
                    with open(path_file, 'a', encoding='utf-8') as fh:
                        fh.write(fullname + '\n')
                except OSError:
                    pass
        return None


def install_tripwire() -> None:
    if not _state['installed']:
        sys.meta_path.insert(0, _Tripwire())
        _state['installed'] = True


def _guard_module():
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import a3_db_guard  # noqa: PLC0415
    return a3_db_guard


def enter_guarded_context(*, exit_code: int | None = None) -> dict:
    """Run the gate and return its passing report.

    Raises ``SystemExit`` with the guard exit status when any prerequisite fails,
    *before* the caller imports application code.
    """
    install_tripwire()
    guard = _guard_module()
    # The tripwire is checked FIRST.  If an application root was already imported
    # before this point, the boundary has been violated regardless of how safe the
    # remaining configuration looks — that is precisely the failure mode where an
    # import tripwire installed "later" would be insufficient.
    early_hits = list(_state['hits'])
    if early_hits:
        guard._fail('PRE_GATE_IMPORT_DETECTED',
                    {'TRIPWIRE_HITS': early_hits,
                     'APPLICATION_IMPORT_REACHED': 'YES_BEFORE_GATE'},
                    exit_code=exit_code if exit_code is not None else guard.EXIT_GUARD)
    report = guard.preimport_gate(exit_code=exit_code if exit_code is not None else guard.EXIT_GUARD)
    hits = list(_state['hits'])
    if hits:
        report = dict(report, TRIPWIRE_HITS=hits)
        guard._fail('PRE_GATE_IMPORT_DETECTED', report, exit_code=exit_code or guard.EXIT_GUARD)
    _state['gate_passed'] = True
    _state['gate'] = report
    _state['started'] = time.time()
    return report


def guarded_main(fn, *, app_module: str = 'api.app', extra: dict | None = None) -> int:
    """Convenience: gate → run *fn* → attest → write post-state.

    ``fn`` receives the passing gate report and returns an exit status.
    """
    guard = _guard_module()
    report = enter_guarded_context()
    started = time.time()
    status = 0
    error = None
    attestation: dict = {}
    try:
        status = int(fn(report) or 0)
    except SystemExit as exc:
        status = int(exc.code or 0) if isinstance(exc.code, int) else 1
    except BaseException as exc:  # noqa: BLE001 - recorded, never swallowed silently
        error = f'{exc.__class__.__name__}: {exc}'
        status = 1
        raise
    finally:
        # R7: importing the application here to "attest" it would create an absent
        # database on the final certification path. The agreement is captured at the
        # initialization boundary instead (application_path_agreement); this record
        # only republishes it, or declares that it was never captured.
        attestation = (dict(_state.get('app_agreement') or {})
                       or guard.published_attestation(app_module)
                       or {'app_module': app_module, 'matches': False,
                           'application_imported': False,
                           'reason': 'NO_APPLICATION_ATTESTATION_AT_FINAL_CERTIFICATION'})
        guard.write_post_state(
            run_id=os.environ.get('A3_RUN_ID'),
            attestation=attestation,
            extra=post_state_extras(report, status=status, error=error, extra=extra))
    return status


def post_state_extras(report: dict, *, status: int | None = None,
                      error: str | None = None, extra: dict | None = None) -> dict:
    """The mandatory fields a guarded child must publish (R1/F02).

    The parent re-derives every predicate from these raw fields; it never trusts a
    child-provided verdict string.  ``mandatory_safety`` is therefore recorded as
    evidence of *what the child observed*, not as an authority.
    """
    payload = {
        'duration_seconds': round(time.time() - _state.get('started', time.time()), 3),
        'child_status': status,
        'child_error': error,
        'tripwire_hits': list(_state['hits']),
        'gate_pass': report.get('A3_DB_GUARD') == 'PASS',
        'gate_report_keys': sorted(k for k in report if k != 'startup'),
        'startup': report.get('startup', {}),
        'mandatory_safety': {
            'gate': 'PASS' if report.get('A3_DB_GUARD') == 'PASS' else 'FAIL',
            'tripwire': 'EMPTY' if not _state['hits'] else 'HITS',
            'startup': 'PASS' if not (report.get('startup') or {}).get('problems') else 'FAIL',
            'launch': (report.get('startup') or {}).get('launch', {}).get('verdict') or 'ABSENT',
        },
    }
    if extra:
        payload.update(extra)
    return payload


def json_dump(obj) -> str:
    return json.dumps(obj, sort_keys=True, default=str)
