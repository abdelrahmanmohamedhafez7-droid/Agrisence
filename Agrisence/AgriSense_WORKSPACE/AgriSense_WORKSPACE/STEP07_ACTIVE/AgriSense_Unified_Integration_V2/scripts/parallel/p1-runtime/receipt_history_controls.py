"""Focused disposable controls for cold stage receipt-history retention."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
from unittest import mock

import receipt_history as history
from recover_runtime import Blocked, ROOT as BACKEND_ROOT

REPO = BACKEND_ROOT.parents[4]


def _bytes(value: dict) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2) + '\n').encode()


def _scratch(tmp: Path, label: str) -> tuple[Path, bytes, dict]:
    evidence = tmp / label
    evidence.mkdir(mode=0o700)
    target = {
        'runtime': f'/tmp/synthetic-{label}-runtime',
        'broker': f'/tmp/synthetic-{label}-broker',
        'entry': 'a' * 40,
        'contract': 'b' * 64,
    }
    target_raw = _bytes(target)
    target_file = evidence / 'target.json'
    target_file.write_bytes(target_raw)
    target_file.chmod(0o600)
    return evidence, target_raw, target


def _receipt(stage: str, contract: str, status: str, data: dict,
             *, first_failure: str | None = None) -> dict:
    record = {
        'stage': stage,
        'contract': contract,
        'attempt_started': True,
        'status': status,
        'data': data,
    }
    if first_failure is not None:
        record['first_failure'] = first_failure
    return record


def _write(path: Path, value: dict) -> bytes:
    raw = _bytes(value)
    path.write_bytes(raw)
    path.chmod(0o600)
    return raw


def _run_one(name, fn) -> dict:
    with tempfile.TemporaryDirectory(prefix=f'p1-receipt-{name}-') as directory:
        os.chmod(directory, 0o700)
        try:
            detail = fn(Path(directory))
            return {'id': name, 'status': 'PASS', 'detail': detail}
        except Exception as exc:
            return {'id': name, 'status': 'FAIL',
                    'error': f'{type(exc).__name__}: {exc}'}


def control_detailed_pass_survives_reuse(tmp: Path) -> dict:
    evidence, target_raw, target = _scratch(tmp, 'pass-reuse')
    detail = _receipt('C08', target['contract'], 'PASS', {
        'action': 'INSTALL', 'synthetic_install_detail': ['one', 'two', 'three']})
    original = _write(evidence / 'C08.json', detail)
    archives = history.preserve_stage_records(evidence, 'C08', target_raw, REPO)
    _write(evidence / 'C08.json', _receipt('C08', target['contract'], 'PASS',
                                           {'action': 'REUSE'}))
    validated = history.validate_history(evidence, target_raw, REPO)
    archived = [p for p in (evidence / 'history' / 'C08').iterdir()
                if p.name.startswith('stage.')]
    assert len(archives) == 1 and len(validated) == 1 and len(archived) == 1
    assert (archived[0] / 'receipt.raw').read_bytes() == original
    assert validated[0]['receipt_status'] == 'PASS'
    return {'archive_count': len(archives), 'original_bytes': len(original),
            'original_sha256': hashlib.sha256(original).hexdigest(),
            'current_action': json.loads((evidence / 'C08.json').read_bytes())['data']['action']}


def control_multiple_resumes_keep_first_detail(tmp: Path) -> dict:
    evidence, target_raw, target = _scratch(tmp, 'multi-resume')
    original_stage = _write(evidence / 'C09.json', _receipt(
        'C09', target['contract'], 'PASS', {'action': 'QUALIFY', 'detail': 'first'}))
    original_attempt = _write(evidence / 'C09.attempt.json', _receipt(
        'C09', target['contract'], 'PASS', {'action': 'QUALIFY', 'journal': 'first'}))
    for n in range(3):
        history.preserve_stage_records(evidence, 'C09', target_raw, REPO)
        _write(evidence / 'C09.json', _receipt(
            'C09', target['contract'], 'PASS', {'action': 'REUSE', 'resume': n + 1}))
        _write(evidence / 'C09.attempt.json', _receipt(
            'C09', target['contract'], 'PASS', {'action': 'REUSE', 'resume': n + 1}))
    records = history.validate_history(evidence, target_raw, REPO)
    raw_by_path = {}
    for version in (evidence / 'history' / 'C09').iterdir():
        record = json.loads((version / 'record.json').read_bytes())
        raw_by_path.setdefault(record['source_relative_path'], []).append(
            (version / 'receipt.raw').read_bytes())
    assert len(records) == 6
    assert original_stage in raw_by_path['C09.json']
    assert original_attempt in raw_by_path['C09.attempt.json']
    return {'resumes': 3, 'history_records': len(records),
            'first_stage_sha256': hashlib.sha256(original_stage).hexdigest(),
            'first_attempt_sha256': hashlib.sha256(original_attempt).hexdigest()}


def control_failed_attempt_retained(tmp: Path) -> dict:
    evidence, target_raw, target = _scratch(tmp, 'failed-attempt')
    original = _write(evidence / 'C11.attempt.json', _receipt(
        'C11', target['contract'], 'FAIL', {'action': 'EXECUTE'},
        first_failure='synthetic transport failure'))
    previous_path = evidence / 'C11.previous-synthetic.json'
    previous_raw = _write(previous_path, _receipt(
        'C11', target['contract'], 'FAIL', {'action': 'EXECUTE'},
        first_failure='older synthetic failure'))
    archived = history.preserve_stage_records(evidence, 'C11', target_raw, REPO)
    _write(evidence / 'C11.attempt.json', _receipt(
        'C11', target['contract'], 'RUNNING', {'action': 'RETRY'}))
    versions = [p for p in (evidence / 'history' / 'C11').iterdir()
                if p.name.startswith('attempt.')]
    assert len(archived) == 1 and len(versions) == 1
    assert (versions[0] / 'receipt.raw').read_bytes() == original
    assert previous_path.read_bytes() == previous_raw
    assert history.validate_history(evidence, target_raw, REPO)
    return {'attempt_status': 'FAIL', 'archived_sha256': hashlib.sha256(original).hexdigest(),
            'preexisting_failure_unchanged': True}


def control_archive_failure_preserves_current_receipt(tmp: Path) -> dict:
    evidence, target_raw, target = _scratch(tmp, 'archive-failure')
    original_stage = _write(evidence / 'C10.json', _receipt(
        'C10', target['contract'], 'PASS', {'action': 'BUILD', 'detail': 'synthetic'}))
    original_attempt = _write(evidence / 'C10.attempt.json', _receipt(
        'C10', target['contract'], 'PASS', {'action': 'BUILD', 'journal': 'synthetic'}))
    real_write = history._write_new
    calls = 0

    def fail_after_first_member(path: Path, raw: bytes) -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            real_write(path, raw)
        else:
            raise OSError('synthetic archive storage failure')

    try:
        with mock.patch.object(history, '_write_new', side_effect=fail_after_first_member):
            history.preserve_stage_records(evidence, 'C10', target_raw, REPO)
        raise AssertionError('synthetic archive failure was not raised')
    except OSError as exc:
        assert 'synthetic archive storage failure' in str(exc)
    assert (evidence / 'C10.json').read_bytes() == original_stage
    assert (evidence / 'C10.attempt.json').read_bytes() == original_attempt
    partial = list((evidence / 'history' / 'C10').iterdir())
    assert len(partial) == 1 and (partial[0] / 'receipt.raw').read_bytes() == original_stage
    try:
        history.validate_history(evidence, target_raw, REPO)
        raise AssertionError('incomplete archive was not rejected')
    except Blocked as exc:
        assert 'incomplete receipt history publication' in str(exc)
    return {'current_stage_unchanged': True, 'current_attempt_unchanged': True,
            'partial_archive_retained': True, 'subsequent_use_fails_closed': True}


def control_modified_target_binding_rejected(tmp: Path) -> dict:
    evidence, target_raw, target = _scratch(tmp, 'binding')
    _write(evidence / 'C12.json', _receipt(
        'C12', target['contract'], 'PASS', {'action': 'EXECUTE', 'synthetic': True}))
    history.preserve_stage_records(evidence, 'C12', target_raw, REPO)
    assert history.validate_history(evidence, target_raw, REPO)
    changed = dict(target)
    changed['entry'] = 'c' * 40
    changed_raw = _bytes(changed)
    (evidence / 'target.json').write_bytes(changed_raw)
    try:
        history.validate_history(evidence, target_raw, REPO)
        raise AssertionError('stale target bytes were accepted after target.json changed')
    except Blocked as exc:
        assert 'target mapping changed' in str(exc)
    try:
        history.validate_history(evidence, changed_raw, REPO)
        raise AssertionError('changed source/target binding was accepted')
    except Blocked as exc:
        assert 'target-binding' in str(exc) or 'byte-integrity' in str(exc)
    return {'original_entry': target['entry'], 'modified_entry': changed['entry'],
            'modified_binding_rejected': True}


def control_interrupted_publication_fails_closed(tmp: Path) -> dict:
    evidence, target_raw, _ = _scratch(tmp, 'interrupted')
    history_root = evidence / 'history'
    history_root.mkdir(mode=0o700)
    stage_dir = history_root / 'C13'
    stage_dir.mkdir(mode=0o700)
    partial = stage_dir / ('stage.00000000000000000001-' + '0' * 64)
    partial.mkdir(mode=0o700)
    (partial / 'receipt.raw').write_bytes(b'{"partial":')
    (partial / 'receipt.raw').chmod(0o600)
    try:
        history.validate_history(evidence, target_raw, REPO)
        raise AssertionError('interrupted receipt publication was accepted')
    except Blocked as exc:
        assert 'incomplete receipt history publication' in str(exc)
    return {'incomplete_version_detected': True, 'reuse_blocked': True}


def control_driver_archives_before_replace(tmp: Path) -> dict:
    del tmp
    source = (BACKEND_ROOT / 'scripts/parallel/p1-runtime/cold_recovery.py').read_text()
    run_source = source[source.index('    def run(self):'):]
    preflight = run_source.index('validate_history(self.e,target_bytes,self.repo)')
    stage_loop = run_source.index('for stage in IDS:')
    archive_call = run_source.index('preserve_stage_records(self.e,stage,target_bytes,self.repo)')
    journal_replace = run_source.index('atomic(journal,attempt)')
    stage_replace = run_source.index('atomic(out,attempt)')
    assert preflight < stage_loop
    assert archive_call < journal_replace < stage_replace
    assert 'previous-{time.time_ns()}' not in source
    return {'history_preflight_before_stage_loop': True,
            'archive_before_attempt_and_stage_replace': True,
            'legacy_non_exact_failure_rewrite_removed': True}


def control_version_collision_refuses_overwrite(tmp: Path) -> dict:
    evidence, target_raw, target = _scratch(tmp, 'collision')
    original = _write(evidence / 'C13.json', _receipt(
        'C13', target['contract'], 'PASS', {'action': 'FINAL', 'detail': 'synthetic'}))
    with mock.patch.object(history.time, 'time_ns', return_value=123456789):
        first = history.preserve_stage_records(evidence, 'C13', target_raw, REPO)
        try:
            history.preserve_stage_records(evidence, 'C13', target_raw, REPO)
            raise AssertionError('colliding version directory was overwritten')
        except Blocked as exc:
            assert 'collision' in str(exc)
    versions = [p for p in (evidence / 'history' / 'C13').iterdir()
                if p.name.startswith('stage.')]
    assert len(first) == 1 and len(versions) == 1
    assert (versions[0] / 'receipt.raw').read_bytes() == original
    assert (evidence / 'C13.json').read_bytes() == original
    assert history.validate_history(evidence, target_raw, REPO)
    return {'collision_rejected': True, 'existing_archive_unchanged': True,
            'current_receipt_unchanged': True}


def main() -> int:
    cases = [
        _run_one('detailed-pass-survives-reuse', control_detailed_pass_survives_reuse),
        _run_one('multiple-resumes-retain-first-detail', control_multiple_resumes_keep_first_detail),
        _run_one('failed-attempt-retained', control_failed_attempt_retained),
        _run_one('archive-failure-preserves-source', control_archive_failure_preserves_current_receipt),
        _run_one('modified-binding-rejected', control_modified_target_binding_rejected),
        _run_one('interrupted-publication-fails-closed', control_interrupted_publication_fails_closed),
        _run_one('driver-archives-before-replace', control_driver_archives_before_replace),
        _run_one('version-collision-refuses-overwrite', control_version_collision_refuses_overwrite),
    ]
    failed = [item['id'] for item in cases if item['status'] != 'PASS']
    output = {
        'suite': 'CP06-R6-SYNTHETIC-RECEIPT-HISTORY-CONTROLS',
        'recorded_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'scope': 'Disposable synthetic scratch receipts and static driver-wiring check only; no actual runtime, evidence root, model, package, or broker was opened.',
        'passed': len(cases) - len(failed),
        'failed': len(failed),
        'status': 'PASS' if not failed else 'FAIL',
        'cases': cases,
    }
    print(json.dumps(output, indent=2))
    return 0 if not failed else 1


if __name__ == '__main__':
    raise SystemExit(main())
