"""Focused disposable controls for R7.1 cold stage-boundary orchestration (--stop-after)."""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest import mock

import cold_recovery
from cold_recovery import BASE, IDS, Cold, predecessor
import receipt_history
from recover_runtime import Blocked, ROOT as BACKEND_ROOT
import recover_runtime

REPO = BACKEND_ROOT.parents[4]
RECOVER_SCRIPT = BACKEND_ROOT / 'scripts/parallel/p1-runtime/recover_runtime.py'


def _mk_roots(tmp: Path) -> tuple[Path, Path, Path]:
    r = tmp / 'runtime'
    q = tmp / 'broker'
    e = tmp / 'evidence'
    for p in (r, q, e):
        p.mkdir(mode=0o700)
    return r, q, e


def _assert_unlocked(path: Path) -> None:
    flags = os.O_RDONLY | (os.O_DIRECTORY if path.is_dir() else 0) | getattr(os, 'O_NOFOLLOW', 0)
    fd = os.open(path, flags)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def _run_cli(args: list[str]) -> tuple[int, dict, str]:
    proc = subprocess.run(
        [sys.executable, '-B', str(RECOVER_SCRIPT), *args],
        cwd=BACKEND_ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    payload = json.loads(proc.stdout) if proc.stdout.strip().startswith('{') else {}
    return proc.returncode, payload, proc.stderr


def _run_driver_cli(argv: list[str], execute_fn) -> tuple[int, dict]:
    buf = io.StringIO()
    with (
        mock.patch.object(sys, 'argv', ['recover_runtime.py', *argv]),
        mock.patch.object(Cold, 'execute', side_effect=execute_fn, autospec=True),
        mock.patch.object(cold_recovery, 'require_storage', return_value=100 * 1024**3),
        contextlib.redirect_stdout(buf),
    ):
        rc = recover_runtime.main()
    return rc, json.loads(buf.getvalue())


def _run_one(name: str, fn) -> dict:
    with tempfile.TemporaryDirectory(prefix=f'p1-boundary-{name}-') as directory:
        os.chmod(directory, 0o700)
        try:
            detail = fn(Path(directory))
            return {'id': name, 'status': 'PASS', 'detail': detail}
        except Exception as exc:
            return {'id': name, 'status': 'FAIL', 'error': f'{type(exc).__name__}: {exc}'}


def control_valid_stage_selection(tmp: Path) -> dict:
    r, q, e = _mk_roots(tmp)
    accepted = []
    for op in ('recover', 'resume'):
        for stage in IDS:
            args = SimpleNamespace(
                prefix=r, broker=q, evidence=e, entry=BASE,
                input_cache=None, operation=op, stop_after=stage,
            )
            cold = Cold(args, REPO)
            assert cold.stop_after == stage
            if op == 'recover':
                accepted.append(stage)
    assert accepted == list(IDS)
    return {'accepted_stages': accepted, 'operations': ['recover', 'resume']}


def control_invalid_stage_rejected(tmp: Path) -> dict:
    r, q, e = _mk_roots(tmp)
    invalid_values = ['C00', 'C14', 'c03', 'C3', '', 'ALL', 'C03 ']
    driver_rejected = []
    cli_rejected = []
    for value in invalid_values:
        args = SimpleNamespace(
            prefix=r, broker=q, evidence=e, entry=BASE,
            input_cache=None, operation='recover', stop_after=value,
        )
        try:
            Cold(args, REPO)
            raise AssertionError(f'Cold accepted invalid stop_after={value!r}')
        except Blocked as exc:
            assert 'invalid --stop-after' in str(exc)
            driver_rejected.append(value)

        rc, payload, _ = _run_cli([
            'recover', str(r), '--cold', '--broker', str(q),
            '--evidence', str(e), '--entry', BASE, '--stop-after', value,
        ])
        assert rc == 20 and payload.get('disposition') == 'BLOCKED'
        assert 'invalid --stop-after' in payload.get('first_failure', '')
        cli_rejected.append({'value': value, 'exit': rc, 'disposition': payload['disposition']})
    return {'driver_rejected': driver_rejected, 'cli_rejected': cli_rejected}


def control_non_cold_and_inapplicable_rejected(tmp: Path) -> dict:
    r, q, e = _mk_roots(tmp)
    s = tmp / 'seed'
    s.mkdir(mode=0o700)
    invocations = [
        ('missing-cold', ['recover', str(r), '--stop-after', 'C03']),
        ('plan-with-cold', ['plan', str(r), '--cold', '--broker', str(q), '--evidence', str(e), '--entry', BASE, '--stop-after', 'C03']),
        ('qualify-with-cold', ['qualify', str(r), '--cold', '--broker', str(q), '--evidence', str(e), '--entry', BASE, '--stop-after', 'C03']),
        ('inventory-with-cold', ['inventory', str(r), '--cold', '--stop-after', 'C03']),
        ('verify-inputs-with-cold', ['verify-inputs', str(r), '--cold', '--stop-after', 'C03']),
        ('seed-from-with-cold', ['recover', str(r), '--cold', '--seed-from', str(s), '--broker', str(q), '--evidence', str(e), '--entry', BASE, '--stop-after', 'C03']),
        ('zlib-subset-with-cold', ['recover', str(r), '--cold', '--zlib-subset', '--broker', str(q), '--evidence', str(e), '--entry', BASE, '--stop-after', 'C03']),
        ('fail-build-with-cold', ['recover', str(r), '--cold', '--fail-build', '--broker', str(q), '--evidence', str(e), '--entry', BASE, '--stop-after', 'C03']),
    ]
    observed = []
    for label, cli_args in invocations:
        rc, payload, _ = _run_cli(cli_args)
        assert rc == 20, f'{label} returned {rc}'
        assert payload.get('disposition') == 'BLOCKED', f'{label} returned {payload}'
        observed.append({'case': label, 'exit': rc, 'disposition': payload['disposition']})
    try:
        Cold(SimpleNamespace(
            prefix=r, broker=q, evidence=e, entry=BASE,
            input_cache=None, operation='qualify', stop_after='C03',
        ), REPO)
        raise AssertionError('Cold accepted non-recover/resume operation with stop_after')
    except Blocked as exc:
        assert 'cold recover/resume' in str(exc)
    return {'rejected_cases': observed}


def control_pause_after_c03_and_cleanup(tmp: Path) -> dict:
    r, q, e = _mk_roots(tmp)
    executed = []

    def synth_exec(self, stage, prior, record):
        executed.append(stage)
        assert (e / f'{stage}.attempt.json').is_file()
        assert Path(self.scratch).is_dir()
        return {'synthetic': True, 'stage': stage, 'reused': prior is not None}

    rc, result = _run_driver_cli([
        'recover', str(r), '--cold', '--broker', str(q),
        '--evidence', str(e), '--entry', BASE, '--stop-after', 'C03',
    ], synth_exec)

    assert rc == 10
    assert executed == ['C01', 'C02', 'C03']
    assert 'C04' not in executed
    assert result['disposition'] == 'PARTIAL_STOPPED_AFTER_C03'
    assert result['disposition'] != 'COLD_RUNTIME_QUALIFIED'
    assert result['partial'] is True
    assert result['stopped_after'] == 'C03'
    assert result['next_stage'] == 'C04'
    assert result['stages'] == ['C01', 'C02', 'C03']
    assert result['scratch_removed'] is True
    for st in ('C01', 'C02', 'C03'):
        s_rec = json.loads((e / f'{st}.json').read_bytes())
        a_rec = json.loads((e / f'{st}.attempt.json').read_bytes())
        assert s_rec['status'] == 'PASS' and a_rec['status'] == 'PASS'
    assert not (e / 'C04.json').exists() and not (e / 'C04.attempt.json').exists()
    _assert_unlocked(e / 'lock')
    _assert_unlocked(r)
    _assert_unlocked(q)
    return {
        'exit_code': rc,
        'disposition': result['disposition'],
        'executed': executed,
        'locks_released': True,
        'scratch_removed': result['scratch_removed'],
    }


def control_same_target_continuation_preserves_history(tmp: Path) -> dict:
    r, q, e = _mk_roots(tmp)
    run1_exec = []

    def exec_run1(self, stage, prior, record):
        run1_exec.append(stage)
        return {'run': 1, 'stage': stage}

    rc1, res1 = _run_driver_cli([
        'recover', str(r), '--cold', '--broker', str(q),
        '--evidence', str(e), '--entry', BASE, '--stop-after', 'C03',
    ], exec_run1)
    assert rc1 == 10 and run1_exec == ['C01', 'C02', 'C03']

    run1_bytes = {
        f'{st}{suf}': (e / f'{st}{suf}').read_bytes()
        for st in ('C01', 'C02', 'C03')
        for suf in ('.json', '.attempt.json')
    }
    run1_sha = {k: hashlib.sha256(v).hexdigest() for k, v in run1_bytes.items()}

    run2_exec = []
    run2_priors = {}

    def exec_run2(self, stage, prior, record):
        run2_exec.append(stage)
        run2_priors[stage] = prior['status'] if prior else None
        return {'run': 2, 'stage': stage, 'revalidated': prior is not None}

    rc2, res2 = _run_driver_cli([
        'resume', str(r), '--cold', '--broker', str(q),
        '--evidence', str(e), '--entry', BASE, '--stop-after', 'C05',
    ], exec_run2)

    assert rc2 == 10
    assert run2_exec == ['C01', 'C02', 'C03', 'C04', 'C05']
    assert run2_priors == {'C01': 'PASS', 'C02': 'PASS', 'C03': 'PASS', 'C04': None, 'C05': None}
    assert res2['disposition'] == 'PARTIAL_STOPPED_AFTER_C05'
    assert res2['next_stage'] == 'C06'
    assert not (e / 'C06.json').exists()

    target_raw = (e / 'target.json').read_bytes()
    archived = receipt_history.validate_history(e, target_raw, REPO)
    assert len(archived) == 6
    preserved_shas = {
        rec['source_relative_path']: rec['receipt_sha256']
        for rec in archived
    }
    assert preserved_shas == run1_sha
    for st in ('C01', 'C02', 'C03'):
        versions = list((e / 'history' / st).iterdir())
        assert len(versions) == 2
        for v in versions:
            rec = json.loads((v / 'record.json').read_bytes())
            assert (v / 'receipt.raw').read_bytes() == run1_bytes[rec['source_relative_path']]
    _assert_unlocked(e / 'lock')
    _assert_unlocked(r)
    _assert_unlocked(q)
    return {
        'run1_stages': run1_exec,
        'run2_stages': run2_exec,
        'archived_records': len(archived),
        'exact_bytes_preserved': True,
    }


def control_prerequisites_cannot_be_skipped(tmp: Path) -> dict:
    try:
        predecessor('C04', ['C01', 'C02'])
        raise AssertionError('predecessor allowed skipping C03')
    except Blocked as exc:
        assert 'missing prerequisite' in str(exc)

    r, q, e = _mk_roots(tmp)
    rc1, _ = _run_driver_cli([
        'recover', str(r), '--cold', '--broker', str(q),
        '--evidence', str(e), '--entry', BASE, '--stop-after', 'C03',
    ], lambda self, stage, prior, record: {'run': 1, 'stage': stage})
    assert rc1 == 10
    c02_orig = (e / 'C02.json').read_bytes()

    attempted = []

    def fail_c02_revalidation(self, stage, prior, record):
        attempted.append(stage)
        if stage == 'C02':
            raise Blocked('synthetic C02 prerequisite revalidation failure')
        return {'run': 2, 'stage': stage}

    rc2, res2 = _run_driver_cli([
        'resume', str(r), '--cold', '--broker', str(q),
        '--evidence', str(e), '--entry', BASE, '--stop-after', 'C05',
    ], fail_c02_revalidation)
    assert rc2 == 20
    assert res2['disposition'] == 'BLOCKED'
    assert attempted == ['C01', 'C02']
    assert 'C03' not in attempted and 'C04' not in attempted
    assert json.loads((e / 'C02.attempt.json').read_bytes())['status'] == 'FAIL'
    target_raw = (e / 'target.json').read_bytes()
    archived = receipt_history.validate_history(e, target_raw, REPO)
    c02_stage_versions = [p for p in (e / 'history' / 'C02').iterdir() if p.name.startswith('stage.')]
    assert len(c02_stage_versions) == 1
    assert (c02_stage_versions[0] / 'receipt.raw').read_bytes() == c02_orig
    assert archived
    return {'attempted_before_stop': attempted, 'resume_exit': rc2, 'c02_history_intact': True}


def control_changed_source_or_target_binding_rejected(tmp: Path) -> dict:
    r, q, e = _mk_roots(tmp)
    rc1, _ = _run_driver_cli([
        'recover', str(r), '--cold', '--broker', str(q),
        '--evidence', str(e), '--entry', BASE, '--stop-after', 'C03',
    ], lambda self, stage, prior, record: {'stage': stage})
    assert rc1 == 10

    other_entry = '1' * 40
    called = []
    rc_entry, res_entry = _run_driver_cli([
        'resume', str(r), '--cold', '--broker', str(q),
        '--evidence', str(e), '--entry', other_entry, '--stop-after', 'C05',
    ], lambda self, stage, prior, record: called.append(stage) or {})
    assert rc_entry == 20 and res_entry['disposition'] == 'BLOCKED'
    assert 'target/contract mismatch' in res_entry['first_failure']
    assert called == []

    other_r = tmp / 'other-runtime'
    other_r.mkdir(mode=0o700)
    rc_rt, res_rt = _run_driver_cli([
        'resume', str(other_r), '--cold', '--broker', str(q),
        '--evidence', str(e), '--entry', BASE, '--stop-after', 'C05',
    ], lambda self, stage, prior, record: called.append(stage) or {})
    assert rc_rt == 20 and res_rt['disposition'] == 'BLOCKED'
    assert 'target/contract mismatch' in res_rt['first_failure']
    assert called == []

    rc_rec, res_rec = _run_driver_cli([
        'recover', str(r), '--cold', '--broker', str(q),
        '--evidence', str(e), '--entry', BASE, '--stop-after', 'C05',
    ], lambda self, stage, prior, record: called.append(stage) or {})
    assert rc_rec == 20 and res_rec['disposition'] == 'BLOCKED'
    assert 'initial recover requires three empty roots' in res_rec['first_failure']
    assert called == []

    orig_target = json.loads((e / 'target.json').read_bytes())
    bad_target = dict(orig_target, contract='f' * 64)
    (e / 'target.json').write_bytes((json.dumps(bad_target, indent=2) + '\n').encode())
    rc_contract, res_contract = _run_driver_cli([
        'resume', str(r), '--cold', '--broker', str(q),
        '--evidence', str(e), '--entry', BASE, '--stop-after', 'C05',
    ], lambda self, stage, prior, record: called.append(stage) or {})
    assert rc_contract == 20 and res_contract['disposition'] == 'BLOCKED'
    assert 'target/contract mismatch' in res_contract['first_failure']
    assert called == []

    return {
        'changed_entry_rejected': True,
        'changed_runtime_rejected': True,
        'recover_on_nonempty_rejected': True,
        'changed_contract_rejected': True,
    }


def control_stage_failure_not_converted_to_pause(tmp: Path) -> dict:
    r, q, e = _mk_roots(tmp)
    executed = []

    def fail_at_c03(self, stage, prior, record):
        executed.append(stage)
        if stage == 'C03':
            raise Blocked('synthetic C03 failure')
        return {'stage': stage}

    rc, res = _run_driver_cli([
        'recover', str(r), '--cold', '--broker', str(q),
        '--evidence', str(e), '--entry', BASE, '--stop-after', 'C04',
    ], fail_at_c03)

    assert rc == 20
    assert res['disposition'] == 'BLOCKED'
    assert 'PARTIAL' not in res['disposition']
    assert res['stage'] == 'C03'
    assert res['completed_stages'] == ['C01', 'C02']
    assert res['scratch_removed'] is True
    assert executed == ['C01', 'C02', 'C03']
    assert not (e / 'C03.json').exists()
    assert json.loads((e / 'C03.attempt.json').read_bytes())['status'] == 'FAIL'
    assert not (e / 'C04.json').exists()
    _assert_unlocked(e / 'lock')
    _assert_unlocked(r)
    _assert_unlocked(q)
    return {'exit_code': rc, 'disposition': res['disposition'], 'failed_stage': 'C03', 'locks_released': True}


def control_default_full_and_c13_preserved(tmp: Path) -> dict:
    r1, q1, e1 = (tmp / 'full-r'), (tmp / 'full-q'), (tmp / 'full-e')
    for p in (r1, q1, e1):
        p.mkdir(mode=0o700)
    full_exec = []

    def exec_full(self, stage, prior, record):
        full_exec.append(stage)
        if stage == 'C13':
            return {'disposition': 'COLD_RUNTIME_QUALIFIED', 'subject': self.a.entry, 'fingerprint': 'f' * 64}
        return {'stage': stage}

    rc_full, res_full = _run_driver_cli([
        'recover', str(r1), '--cold', '--broker', str(q1),
        '--evidence', str(e1), '--entry', BASE,
    ], exec_full)
    assert rc_full == 0
    assert res_full['disposition'] == 'COLD_RUNTIME_QUALIFIED'
    assert res_full['stages'] == list(IDS)
    assert 'partial' not in res_full
    assert full_exec == list(IDS)
    assert res_full['scratch_removed'] is True
    _assert_unlocked(e1 / 'lock')

    r2, q2, e2 = (tmp / 'c13-r'), (tmp / 'c13-q'), (tmp / 'c13-e')
    for p in (r2, q2, e2):
        p.mkdir(mode=0o700)
    c13_exec = []

    def exec_c13_fail(self, stage, prior, record):
        c13_exec.append(stage)
        if stage == 'C13':
            raise Blocked('final preservation mismatch')
        return {'stage': stage}

    rc_c13_fail, res_c13_fail = _run_driver_cli([
        'recover', str(r2), '--cold', '--broker', str(q2),
        '--evidence', str(e2), '--entry', BASE, '--stop-after', 'C13',
    ], exec_c13_fail)
    assert rc_c13_fail == 20 and res_c13_fail['disposition'] == 'BLOCKED'
    assert c13_exec == list(IDS)

    r3, q3, e3 = (tmp / 'c13p-r'), (tmp / 'c13p-q'), (tmp / 'c13p-e')
    for p in (r3, q3, e3):
        p.mkdir(mode=0o700)
    c13_pass_exec = []

    def exec_c13_pass(self, stage, prior, record):
        c13_pass_exec.append(stage)
        if stage == 'C13':
            return {'disposition': 'COLD_RUNTIME_QUALIFIED', 'subject': self.a.entry, 'fingerprint': 'f' * 64}
        return {'stage': stage}

    rc_c13_pass, res_c13_pass = _run_driver_cli([
        'recover', str(r3), '--cold', '--broker', str(q3),
        '--evidence', str(e3), '--entry', BASE, '--stop-after', 'C13',
    ], exec_c13_pass)
    assert rc_c13_pass == 0 and res_c13_pass['disposition'] == 'COLD_RUNTIME_QUALIFIED'
    assert res_c13_pass['stages'] == list(IDS) and res_c13_pass.get('stop_after') == 'C13'
    _assert_unlocked(e3 / 'lock')
    return {
        'default_full_stages': len(full_exec),
        'default_full_exit': rc_full,
        'c13_fail_exit': rc_c13_fail,
        'c13_pass_exit': rc_c13_pass,
    }


def control_durability_fsync_enforced(tmp: Path) -> dict:
    r, q, e = _mk_roots(tmp)
    fsync_calls = []
    real_fsync_dir = cold_recovery.fsync_dir

    def spy_fsync_dir(path):
        fsync_calls.append(Path(path))
        return real_fsync_dir(path)

    with mock.patch.object(cold_recovery, 'fsync_dir', side_effect=spy_fsync_dir):
        rc, res = _run_driver_cli([
            'recover', str(r), '--cold', '--broker', str(q),
            '--evidence', str(e), '--entry', BASE, '--stop-after', 'C01',
        ], lambda self, stage, prior, record: {'stage': stage})
    assert rc == 10 and res['disposition'] == 'PARTIAL_STOPPED_AFTER_C01'
    assert len(fsync_calls) >= 4
    assert all(p == e for p in fsync_calls)
    return {'fsync_dir_calls_on_evidence': len(fsync_calls)}


def main() -> int:
    cases = [
        _run_one('valid-stage-selection', control_valid_stage_selection),
        _run_one('invalid-stage-rejected', control_invalid_stage_rejected),
        _run_one('non-cold-and-inapplicable-rejected', control_non_cold_and_inapplicable_rejected),
        _run_one('pause-after-c03-and-cleanup', control_pause_after_c03_and_cleanup),
        _run_one('same-target-continuation-preserves-history', control_same_target_continuation_preserves_history),
        _run_one('prerequisites-cannot-be-skipped', control_prerequisites_cannot_be_skipped),
        _run_one('changed-source-or-target-binding-rejected', control_changed_source_or_target_binding_rejected),
        _run_one('stage-failure-not-converted-to-pause', control_stage_failure_not_converted_to_pause),
        _run_one('default-full-and-c13-preserved', control_default_full_and_c13_preserved),
        _run_one('durability-fsync-enforced', control_durability_fsync_enforced),
    ]
    failed = [c['id'] for c in cases if c['status'] != 'PASS']
    output = {
        'suite': 'CP06-R7.1-SYNTHETIC-STAGE-BOUNDARY-CONTROLS',
        'recorded_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'scope': 'Real driver orchestration (recover_runtime.py, cold_recovery.py, receipt_history.py) with explicitly synthetic stage implementations in disposable scratch roots; no actual C01-C13 runtime build, package install, broker start, or model inference.',
        'passed': len(cases) - len(failed),
        'failed': len(failed),
        'status': 'PASS' if not failed else 'FAIL',
        'cases': cases,
    }
    print(json.dumps(output, indent=2))
    return 0 if not failed else 1


if __name__ == '__main__':
    raise SystemExit(main())
