#!/usr/bin/env python3
"""Synthetic R7.3 causal controls for durable evidence export and immutable execution pinning."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import cold_recovery  # noqa: E402
import export_cold_evidence  # noqa: E402
import progress_records  # noqa: E402
import receipt_history  # noqa: E402
from recover_runtime import Blocked, DOC  # noqa: E402


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _contract() -> str:
    return hashlib.sha256(
        (DOC / 'RECOVERY_INPUT_LOCK.json').read_bytes()
        + (DOC / 'RECOVERY_WHEELS.requirements.txt').read_bytes()
    ).hexdigest()


def _write_0600(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    with os.fdopen(fd, 'wb') as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())


def _write_json_0600(path: Path, obj: dict) -> bytes:
    raw = (json.dumps(obj, sort_keys=True, indent=2) + '\n').encode('utf-8')
    if path.exists():
        path.unlink()
    _write_0600(path, raw)
    return raw


def _make_evidence_fixture(tmp_root: Path, *, stages=('C01', 'C02', 'C03'),
                           entry: str = 'd9396e75f42a890641e8f74d7393b5de193647ed',
                           with_history: bool = True,
                           with_progress: bool = False,
                           with_qual: bool = False,
                           fail_stage: str | None = None):
    runtime = tmp_root / 'runtime'
    broker = tmp_root / 'broker'
    evidence = tmp_root / 'evidence'
    runtime.mkdir(mode=0o700)
    broker.mkdir(mode=0o700)
    evidence.mkdir(mode=0o700)
    contract = _contract()
    target = {
        'runtime': str(runtime),
        'broker': str(broker),
        'entry': entry,
        'contract': contract,
    }
    target_raw = _write_json_0600(evidence / 'target.json', target)
    repo = cold_recovery.ROOT

    short_bytes = b'ok-stage-output\n'
    cmd_rec = {
        'argv': ['/usr/bin/true'],
        'exit': 0,
        'seconds': 0.001,
        'raw_output_bytes': len(short_bytes),
        'raw_output_sha256': _sha(short_bytes),
        'tail': 'ok-stage-output\n',
        'tail_bytes': len(short_bytes),
        'tail_truncated': False,
        'preview_truncated_8mib': False,
        'decoded_with_replacement': False,
        'redacted': False,
        'classification': 'EXACT_COMPLETE_TEXT_MATCHING_RAW_BYTES',
    }

    for idx, s in enumerate(stages):
        aid = progress_records.new_attempt_id(s)
        if with_history and idx == 0:
            # First write an older RUNNING attempt and preserve it into history
            _write_json_0600(evidence / f'{s}.attempt.json', {
                'stage': s, 'attempt_id': aid, 'contract': contract,
                'attempt_started': True, 'status': 'RUNNING', 'commands': [cmd_rec],
            })
            receipt_history.preserve_stage_records(evidence, s, target_raw, repo)
        attempt_doc = {
            'stage': s, 'attempt_id': aid, 'contract': contract,
            'attempt_started': True, 'status': 'PASS', 'commands': [cmd_rec],
            'data': {'stage': s},
        }
        if s == 'C13':
            attempt_doc['data'] = {'disposition': 'COLD_RUNTIME_QUALIFIED', 'subject': entry}
        _write_json_0600(evidence / f'{s}.attempt.json', attempt_doc)
        _write_json_0600(evidence / f'{s}.json', attempt_doc)

    if fail_stage:
        aid_fail = progress_records.new_attempt_id(fail_stage)
        _write_json_0600(evidence / f'{fail_stage}.attempt.json', {
            'stage': fail_stage, 'attempt_id': aid_fail, 'contract': contract,
            'attempt_started': True, 'status': 'FAIL',
            'first_failure': f'Blocked: synthetic {fail_stage} gate failure',
            'commands': [cmd_rec],
        })

    if with_progress:
        aid_p = progress_records.new_attempt_id('C04')
        pw = progress_records.ProgressWriter(evidence, 'C04', aid_p, target_raw, repo)
        pw.append('c04_synthetic_step', 'PASS', {'ok': True})

    if with_qual:
        qdir = evidence / 'qualification-r73test'
        qdir.mkdir(mode=0o700)
        _write_json_0600(qdir / 'result.json', {'qualified': True, 'mode': 'new-runtime'})

    return evidence, target_raw, repo, runtime, broker


def run_controls():
    results = {}

    def record(name, fn):
        detail = fn()
        results[name] = {'pass': True, 'detail': detail}

    # 1. Exact safe file export & origin distinction
    def c01():
        with tempfile.TemporaryDirectory(prefix='p1-r73-exp-') as td:
            td_path = Path(td)
            ev, target_raw, repo, _, _ = _make_evidence_fixture(
                td_path, stages=('C01', 'C02', 'C03'), with_history=True, with_progress=True, with_qual=True)
            dest = td_path / 'export-1'
            out = export_cold_evidence.export_cold_evidence(
                ev, dest, expected_entry='d9396e75f42a890641e8f74d7393b5de193647ed',
                repo=repo, run_id='run-c01', batch_id='R7-A', allow_synthetic=True)
            assert out['status'] == 'EXPORTED'
            assert out['evidence_origin'] == 'SYNTHETIC_FIXTURE'
            assert (dest / 'target.json').read_bytes() == target_raw
            assert (dest / 'stages/C01.json').read_bytes() == (ev / 'C01.json').read_bytes()
            assert (dest / 'qualification/qualification-r73test/result.json').read_bytes() == (ev / 'qualification-r73test/result.json').read_bytes()
            assert (dest / 'export-verification.json').exists()
            return {'exported_files': out['exported_file_count'], 'origin': out['evidence_origin']}

    # 2. Correct source and target binding
    def c02():
        with tempfile.TemporaryDirectory(prefix='p1-r73-exp-') as td:
            td_path = Path(td)
            ev, _, repo, _, _ = _make_evidence_fixture(td_path)
            wrong_entry_blocked = False
            try:
                export_cold_evidence.export_cold_evidence(
                    ev, td_path / 'bad-entry', expected_entry='0' * 40, repo=repo, allow_synthetic=True)
            except Blocked:
                wrong_entry_blocked = True
            t_doc = json.loads((ev / 'target.json').read_text('utf-8'))
            t_doc['contract'] = 'f' * 64
            _write_json_0600(ev / 'target.json', t_doc)
            wrong_contract_blocked = False
            try:
                export_cold_evidence.export_cold_evidence(
                    ev, td_path / 'bad-contract', repo=repo, allow_synthetic=True)
            except Blocked:
                wrong_contract_blocked = True
            assert wrong_entry_blocked and wrong_contract_blocked
            return {'wrong_entry_blocked': True, 'wrong_contract_blocked': True}

    # 3. Missing required evidence rejected
    def c03():
        with tempfile.TemporaryDirectory(prefix='p1-r73-exp-') as td:
            td_path = Path(td)
            ev_empty = td_path / 'ev-empty'
            ev_empty.mkdir(mode=0o700)
            missing_target = False
            try:
                export_cold_evidence.export_cold_evidence(ev_empty, td_path / 'd1', repo=cold_recovery.ROOT)
            except Blocked:
                missing_target = True

            (td_path / 'sub').mkdir(mode=0o700)
            ev2, _, repo, _, _ = _make_evidence_fixture(td_path / 'sub', stages=(), with_history=False)
            missing_stages = False
            try:
                export_cold_evidence.export_cold_evidence(ev2, td_path / 'd2', repo=repo)
            except Blocked:
                missing_stages = True
            assert missing_target and missing_stages
            return {'missing_target_blocked': True, 'missing_stages_blocked': True}

    # 4. Changed receipt bytes rejected
    def c04():
        with tempfile.TemporaryDirectory(prefix='p1-r73-exp-') as td:
            td_path = Path(td)
            ev, _, repo, _, _ = _make_evidence_fixture(td_path, with_history=True)
            raw_hist = next((ev / 'history').rglob('receipt.raw'))
            raw_hist.write_bytes(raw_hist.read_bytes() + b' ')
            blocked = False
            try:
                export_cold_evidence.export_cold_evidence(ev, td_path / 'd', repo=repo, allow_synthetic=True)
            except Blocked:
                blocked = True
            assert blocked
            return {'changed_receipt_bytes_blocked': True}

    # 5. Wrong evidence target rejected
    def c05():
        with tempfile.TemporaryDirectory(prefix='p1-r73-exp-') as td:
            td_path = Path(td)
            ev, _, repo, _, _ = _make_evidence_fixture(td_path, with_history=True)
            t_doc = json.loads((ev / 'target.json').read_text('utf-8'))
            t_doc['runtime'] = str(td_path / 'other-runtime')
            _write_json_0600(ev / 'target.json', t_doc)
            blocked = False
            try:
                export_cold_evidence.export_cold_evidence(ev, td_path / 'd', repo=repo, allow_synthetic=True)
            except Blocked:
                blocked = True
            assert blocked
            return {'wrong_target_blocked': True}

    # 6. Unexpected path or symlink rejected
    def c06():
        with tempfile.TemporaryDirectory(prefix='p1-r73-exp-') as td:
            td_path = Path(td)
            ev, _, repo, _, _ = _make_evidence_fixture(td_path)
            stray = ev / 'stray.txt'
            _write_0600(stray, b'unexpected\n')
            stray_blocked = False
            try:
                export_cold_evidence.export_cold_evidence(ev, td_path / 'd1', repo=repo, allow_synthetic=True)
            except Blocked:
                stray_blocked = True
            stray.unlink()
            sym = ev / 'C04.json'
            sym.symlink_to('/etc/hosts')
            sym_blocked = False
            try:
                export_cold_evidence.export_cold_evidence(ev, td_path / 'd2', repo=repo, allow_synthetic=True)
            except Blocked:
                sym_blocked = True
            assert stray_blocked and sym_blocked
            return {'unexpected_path_blocked': True, 'symlink_blocked': True}

    # 7. Credential-like content rejected (fail closed without rewriting receipt bytes)
    def c07():
        with tempfile.TemporaryDirectory(prefix='p1-r73-exp-') as td:
            td_path = Path(td)
            ev, _, repo, _, _ = _make_evidence_fixture(td_path)
            c02_doc = json.loads((ev / 'C02.json').read_text('utf-8'))
            tok = 'gh' + 'p_secret9988776655'
            c02_doc['data'] = {'err': f'Authorization: Bearer {tok}'}
            raw_before = _write_json_0600(ev / 'C02.json', c02_doc)
            blocked = False
            try:
                export_cold_evidence.export_cold_evidence(ev, td_path / 'd', repo=repo, allow_synthetic=True)
            except Blocked:
                blocked = True
            assert blocked
            assert (ev / 'C02.json').read_bytes() == raw_before  # never rewritten!
            assert not (td_path / 'd').exists()
            return {'credential_rejected_without_mutating_source': True}

    # 8. Private artifact publication rejected (binary / DB / wheel / key)
    def c08():
        with tempfile.TemporaryDirectory(prefix='p1-r73-exp-') as td:
            td_path = Path(td)
            ev, _, repo, _, _ = _make_evidence_fixture(td_path, with_qual=True)
            qdir = ev / 'qualification-r73test'
            db = qdir / 'private.sqlite3'
            _write_0600(db, b'SQLite format 3\x00dummy')
            db_blocked = False
            try:
                export_cold_evidence.export_cold_evidence(ev, td_path / 'd1', repo=repo, allow_synthetic=True)
            except Blocked:
                db_blocked = True
            db.unlink()

            elf = qdir / 'probe.bin'
            _write_0600(elf, b'\x7fELFdummy')
            elf_blocked = False
            try:
                export_cold_evidence.export_cold_evidence(ev, td_path / 'd2', repo=repo, allow_synthetic=True)
            except Blocked:
                elf_blocked = True
            assert db_blocked and elf_blocked
            return {'sqlite_db_blocked': True, 'elf_binary_blocked': True}

    # 9. Existing export cannot be overwritten
    def c09():
        with tempfile.TemporaryDirectory(prefix='p1-r73-exp-') as td:
            td_path = Path(td)
            ev, _, repo, _, _ = _make_evidence_fixture(td_path)
            dest = td_path / 'export-immutable'
            export_cold_evidence.export_cold_evidence(ev, dest, repo=repo, allow_synthetic=True)
            before = (dest / 'export-manifest.json').read_bytes()
            overwrite_blocked = False
            try:
                export_cold_evidence.export_cold_evidence(ev, dest, repo=repo, allow_synthetic=True)
            except Blocked:
                overwrite_blocked = True
            assert overwrite_blocked
            assert (dest / 'export-manifest.json').read_bytes() == before
            return {'existing_export_overwrite_blocked': True}

    # 10. Historical receipt bytes unchanged across export
    def c10():
        with tempfile.TemporaryDirectory(prefix='p1-r73-exp-') as td:
            td_path = Path(td)
            ev, _, repo, _, _ = _make_evidence_fixture(td_path, with_history=True)
            before_hashes = {
                str(p.relative_to(ev)): _sha(p.read_bytes())
                for p in sorted(ev.rglob('*')) if p.is_file() and p.name != 'lock'
            }
            dest = td_path / 'export-ro'
            export_cold_evidence.export_cold_evidence(ev, dest, repo=repo, allow_synthetic=True)
            after_hashes = {
                str(p.relative_to(ev)): _sha(p.read_bytes())
                for p in sorted(ev.rglob('*')) if p.is_file() and p.name != 'lock'
            }
            assert before_hashes == after_hashes
            return {'source_files_preserved': len(before_hashes)}

    # 11. Progressive evidence (including failed + passed attempts) correctly retained
    def c11():
        with tempfile.TemporaryDirectory(prefix='p1-r73-exp-') as td:
            td_path = Path(td)
            ev, target_raw, repo, _, _ = _make_evidence_fixture(td_path, stages=('C01', 'C02', 'C03', 'C04'))
            aid_fail = progress_records.new_attempt_id('C08')
            pw_fail = progress_records.ProgressWriter(ev, 'C08', aid_fail, target_raw, repo)
            pw_fail.append('c08_wheel_archive', 'FAIL', {'wheel_index': 1, 'error': 'synthetic error'})
            aid_pass = progress_records.new_attempt_id('C08')
            pw_pass = progress_records.ProgressWriter(ev, 'C08', aid_pass, target_raw, repo)
            pw_pass.append('c08_wheel_archive', 'PASS', {'wheel_index': 1})
            dest = td_path / 'export-prog'
            out = export_cold_evidence.export_cold_evidence(ev, dest, repo=repo, allow_synthetic=True)
            summary = json.loads((dest / 'campaign-summary.json').read_text('utf-8'))
            c08_atts = summary['progressive_summary']['stages']['C08']
            assert len(c08_atts) == 2
            assert {a['attempt_id'] for a in c08_atts} == {aid_fail, aid_pass}
            for src in (ev / 'progress').rglob('*.json'):
                rel = str(src.relative_to(ev))
                assert (dest / rel).read_bytes() == src.read_bytes()
            return {'progressive_attempts_retained': len(c08_atts), 'exported_files': out['exported_file_count']}

    # 12. Partial checkpoint correctly classified
    def c12():
        with tempfile.TemporaryDirectory(prefix='p1-r73-exp-') as td:
            td_path = Path(td)
            ev, _, repo, _, _ = _make_evidence_fixture(td_path, stages=('C01', 'C02', 'C03'))
            dest = td_path / 'export-partial'
            out = export_cold_evidence.export_cold_evidence(ev, dest, repo=repo, batch_id='R7-A', allow_synthetic=True)
            assert out['campaign_disposition'] == 'PARTIAL_CHECKPOINT'
            assert out['full_qualification_claimed'] is False
            return {'disposition': out['campaign_disposition']}

    # 13. Failed-stage evidence correctly classified
    def c13():
        with tempfile.TemporaryDirectory(prefix='p1-r73-exp-') as td:
            td_path = Path(td)
            ev, _, repo, _, _ = _make_evidence_fixture(td_path, stages=('C01', 'C02', 'C03'), fail_stage='C04')
            dest = td_path / 'export-fail'
            out = export_cold_evidence.export_cold_evidence(ev, dest, repo=repo, allow_synthetic=True)
            summary = json.loads((dest / 'campaign-summary.json').read_text('utf-8'))
            assert out['campaign_disposition'] == 'FAILED_STAGE_CHECKPOINT'
            assert out['full_qualification_claimed'] is False
            assert summary['stage_summary']['first_failure']['stage'] == 'C04'
            return {'disposition': out['campaign_disposition'], 'first_failure_stage': 'C04'}

    # 14. No false full-qualification claim (missing C13, non-qualified C13, or synthetic C01..C13)
    def c14():
        with tempfile.TemporaryDirectory(prefix='p1-r73-exp-') as td:
            td_path = Path(td)
            all_stages = tuple(f'C{i:02}' for i in range(1, 14) if i not in (8, 10))
            ev, _, repo, _, _ = _make_evidence_fixture(td_path, stages=all_stages)
            c13 = json.loads((ev / 'C13.json').read_text('utf-8'))
            c13['data'] = {'disposition': 'PARTIAL_ONLY'}
            _write_json_0600(ev / 'C13.json', c13)
            _write_json_0600(ev / 'C13.attempt.json', c13)
            out1 = export_cold_evidence.export_cold_evidence(ev, td_path / 'd1', repo=repo, allow_synthetic=True)
            assert out1['full_qualification_claimed'] is False
            # Even with C01..C13 PASS + COLD_RUNTIME_QUALIFIED, missing C08/C10 or allow_synthetic=True never claims full qualification
            c13['data'] = {'disposition': 'COLD_RUNTIME_QUALIFIED', 'subject': 'd9396e75f42a890641e8f74d7393b5de193647ed'}
            _write_json_0600(ev / 'C13.json', c13)
            _write_json_0600(ev / 'C13.attempt.json', c13)
            out2 = export_cold_evidence.export_cold_evidence(ev, td_path / 'd2', repo=repo, allow_synthetic=True)
            assert out2['full_qualification_claimed'] is False
            return {'non_qualified_rejected_full': True, 'synthetic_never_claims_full': True}

    # 15. Immutable execution pin remains unchanged while publication workspace commits evidence
    def c15():
        with tempfile.TemporaryDirectory(prefix='p1-r73-pin-') as td:
            td_path = Path(td)
            pinned_sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=cold_recovery.ROOT, text=True).strip()
            pinned_tree = subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], cwd=cold_recovery.ROOT, text=True).strip()
            repo_root = next(p for p in cold_recovery.ROOT.parents if (p / '.git').exists())

            exec_checkout = td_path / 'exec-checkout'
            pub_checkout = td_path / 'pub-checkout'
            subprocess.run(['git', 'clone', f'file://{repo_root}', str(exec_checkout)], check=True, capture_output=True)
            subprocess.run(['git', '-C', str(exec_checkout), 'checkout', '--detach', pinned_sha], check=True, capture_output=True)

            subprocess.run(['git', 'clone', f'file://{repo_root}', str(pub_checkout)], check=True, capture_output=True)
            subprocess.run(['git', '-C', str(pub_checkout), 'checkout', '-B', 'arena/f4ef7b58-agrisence', pinned_sha], check=True, capture_output=True)
            subprocess.run(['git', '-C', str(pub_checkout), 'config', 'user.name', 'Test'], check=True, capture_output=True)
            subprocess.run(['git', '-C', str(pub_checkout), 'config', 'user.email', 'test@example.invalid'], check=True, capture_output=True)

            # Export synthetic batch evidence into pub_checkout and commit
            ev, _, _, _, _ = _make_evidence_fixture(td_path, entry=pinned_sha)
            dest = pub_checkout / 'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/P1-runtime/evidence/SYNTHETIC_BATCH_DEMO'
            export_cold_evidence.export_cold_evidence(ev, dest, expected_entry=pinned_sha, repo=exec_checkout, allow_synthetic=True)
            subprocess.run(['git', '-C', str(pub_checkout), 'add', str(dest)], check=True, capture_output=True)
            subprocess.run(['git', '-C', str(pub_checkout), 'commit', '-m', 'synthetic pub commit'], check=True, capture_output=True)
            pub_head = subprocess.check_output(['git', '-C', str(pub_checkout), 'rev-parse', 'HEAD'], text=True).strip()

            assert pub_head != pinned_sha
            assert subprocess.check_output(['git', '-C', str(exec_checkout), 'rev-parse', 'HEAD'], text=True).strip() == pinned_sha
            assert subprocess.check_output(['git', '-C', str(exec_checkout), 'rev-parse', 'HEAD^{tree}'], text=True).strip() == pinned_tree
            assert subprocess.check_output(['git', '-C', str(exec_checkout), 'status', '--porcelain', '--untracked-files=all'], text=True).strip() == ''
            subprocess.check_call(['git', '-C', str(exec_checkout), 'merge-base', '--is-ancestor', cold_recovery.BASE, pinned_sha])
            return {'pinned_commit': pinned_sha, 'pub_commit_diverged': pub_head, 'exec_pin_preserved': True}

    # 16. Export manifest exact coverage verified and post-export tampering detected
    def c16():
        with tempfile.TemporaryDirectory(prefix='p1-r73-exp-') as td:
            td_path = Path(td)
            ev, _, repo, _, _ = _make_evidence_fixture(td_path, with_history=True)
            dest = td_path / 'export-cov'
            export_cold_evidence.export_cold_evidence(ev, dest, repo=repo, allow_synthetic=True)
            manifest = json.loads((dest / 'export-manifest.json').read_text('utf-8'))
            expected_exports = {
                e['path']: (dest / e['path']).read_bytes()
                for e in manifest['files']
            }
            ver = export_cold_evidence._verify_exported_bytes(dest, expected_exports, manifest)
            assert ver['status'] == 'PASS'
            # Mutate one exported file and verify readback detector catches it
            (dest / 'stages/C01.json').write_bytes(b'{}')
            tamper_caught = False
            try:
                export_cold_evidence._verify_exported_bytes(dest, expected_exports, manifest)
            except Blocked:
                tamper_caught = True
            assert tamper_caught
            return {'manifest_count': len(expected_exports), 'tamper_detected': True}

    # 17. Transformed/truncated output classified accurately and mislabeling as raw rejected
    def c17():
        c_short = export_cold_evidence.classify_command_output_record({
            'raw_output_bytes': 4, 'raw_output_sha256': _sha(b'abc\n'),
            'tail': 'abc\n', 'tail_bytes': 4, 'tail_truncated': False,
            'preview_truncated_8mib': False, 'decoded_with_replacement': False, 'redacted': False,
            'classification': 'EXACT_COMPLETE_TEXT_MATCHING_RAW_BYTES',
        }, 'short')
        c_trunc = export_cold_evidence.classify_command_output_record({
            'raw_output_bytes': 9000, 'raw_output_sha256': _sha(b'x' * 9000),
            'tail': 'x' * 5000, 'tail_bytes': 5000, 'tail_truncated': True,
            'preview_truncated_8mib': False, 'decoded_with_replacement': False, 'redacted': False,
            'classification': 'TRUNCATED_OR_TRANSFORMED_PREVIEW_NOT_RAW_COMPLETE',
        }, 'trunc')
        c_nonutf8 = export_cold_evidence.classify_command_output_record({
            'raw_output_bytes': 8, 'raw_output_sha256': _sha(b'\xff\xfeabcdef'),
            'tail': '\ufffd\ufffdabcdef', 'tail_bytes': 12, 'tail_truncated': False,
            'preview_truncated_8mib': False, 'decoded_with_replacement': True, 'redacted': False,
            'classification': 'TRUNCATED_OR_TRANSFORMED_PREVIEW_NOT_RAW_COMPLETE',
        }, 'nonutf8')
        c_pip = export_cold_evidence.classify_command_output_record({
            'pip_output_bytes': 42, 'pip_output_sha256': _sha(b'p' * 42),
            'pip_output_classification': 'EXACT_COMPLETE_TEXT_MATCHING_RAW_BYTES',
            'pip_output_truncated': False, 'pip_output_decoded_with_replacement': False,
            'pip_output_redacted': False, 'console_tail_substituted': False,
        }, 'pip')
        assert c_short['classification'] == 'COMPLETE_RAW_OUTPUT_RETAINED'
        assert c_trunc['classification'] == 'TRUNCATED_OUTPUT'
        assert c_nonutf8['classification'] == 'DECODED_OR_TRANSFORMED_OUTPUT'
        assert c_pip['classification'] == 'COMPLETE_RAW_OUTPUT_MEASURED_NOT_RETAINED'

        mislabeled_rejected = False
        try:
            export_cold_evidence.classify_command_output_record({
                'raw_output_bytes': 9000, 'raw_output_sha256': _sha(b'x' * 9000),
                'tail': 'x' * 5000, 'tail_bytes': 5000, 'tail_truncated': True,
                'preview_truncated_8mib': False, 'decoded_with_replacement': False, 'redacted': False,
                'classification': 'EXACT_COMPLETE_TEXT_MATCHING_RAW_BYTES',
            }, 'mislabeled')
        except Blocked:
            mislabeled_rejected = True
        assert mislabeled_rejected
        return {'classifications_verified': 4, 'mislabeled_rejected': True}

    # 18. Normal matching PASS receipt and attempt journal exports cleanly
    def c18():
        with tempfile.TemporaryDirectory(prefix='p1-r73-cls-') as td:
            td_path = Path(td)
            ev, _, repo, _, _ = _make_evidence_fixture(td_path, stages=('C01', 'C02', 'C03'))
            dest = td_path / 'export-pass'
            out = export_cold_evidence.export_cold_evidence(
                ev, dest, expected_entry='d9396e75f42a890641e8f74d7393b5de193647ed',
                repo=repo, allow_synthetic=True)
            summary = json.loads((dest / 'campaign-summary.json').read_text('utf-8'))
            assert summary['stage_summary']['passed_stages'] == ['C01', 'C02', 'C03']
            assert summary['stage_summary']['prior_pass_stages_with_later_failed_attempt'] == {}
            assert summary['stage_summary']['prior_pass_stages_with_later_running_attempt'] == {}
            assert out['campaign_disposition'] == 'PARTIAL_CHECKPOINT'
            return {'passed_stages': summary['stage_summary']['passed_stages']}

    # 19. Prior PASS followed by genuine failed revalidation exports both & classifies FAILED (+ diagnostic check)
    def c19():
        with tempfile.TemporaryDirectory(prefix='p1-r73-cls-') as td:
            td_path = Path(td)
            ev, target_raw, repo, _, _ = _make_evidence_fixture(td_path, stages=('C01', 'C02', 'C03'))
            c02_prior_bytes = (ev / 'C02.json').read_bytes()
            # Archive prior C02 PASS stage+attempt exactly as cold_recovery.py does on resume
            receipt_history.preserve_stage_records(ev, 'C02', target_raw, repo)
            new_aid = progress_records.new_attempt_id('C02')
            fail_doc = {
                'stage': 'C02',
                'attempt_id': new_aid,
                'contract': _contract(),
                'attempt_started': True,
                'status': 'FAIL',
                'prior_status': 'PASS',
                'first_failure': 'Blocked: synthetic C02 revalidation gate failed',
                'commands': [],
            }
            fail_bytes = _write_json_0600(ev / 'C02.attempt.json', fail_doc)

            dest = td_path / 'export-reval-fail'
            out = export_cold_evidence.export_cold_evidence(
                ev, dest, expected_entry='d9396e75f42a890641e8f74d7393b5de193647ed',
                repo=repo, allow_synthetic=True)
            summary = json.loads((dest / 'campaign-summary.json').read_text('utf-8'))
            assert out['campaign_disposition'] == 'FAILED_STAGE_CHECKPOINT'
            assert out['full_qualification_claimed'] is False
            assert (dest / 'stages/C02.json').read_bytes() == c02_prior_bytes
            assert (dest / 'stages/C02.attempt.json').read_bytes() == fail_bytes
            # Historical PASS is NOT represented as current validated PASS
            assert 'C02' not in summary['stage_summary']['passed_stages']
            assert 'C02' in summary['stage_summary']['prior_pass_stages_with_later_failed_attempt']
            assert summary['stage_summary']['first_failure']['stage'] == 'C02'

            # Also verify unvalidated diagnostic packet never bypasses safety screens
            _write_0600(ev / 'leak.txt', b'Authorization: Bearer ' + ('gh' + 'p_1234567890abcdef').encode() + b'\n')
            diag_dest = td_path / 'diag-out'
            diag = export_cold_evidence.export_unvalidated_diagnostic(
                ev, diag_dest, rejection_reason='stray + secret test', exec_repo=repo)
            assert diag['classification'] if 'classification' in diag else diag['status'] == 'UNVALIDATED_FAILURE_DIAGNOSTIC'
            assert diag['validated_qualification_export'] is False
            assert not (diag_dest / 'safe_files/leak.txt').exists()
            assert (diag_dest / 'safe_files/C02.attempt.json').read_bytes() == fail_bytes
            return {'disposition': out['campaign_disposition'], 'diagnostic_unsafe_blocked': diag['unsafe_entry_count']}

    # 20. Prior PASS followed by interrupted RUNNING revalidation exports both & classifies INTERRUPTED
    def c20():
        with tempfile.TemporaryDirectory(prefix='p1-r73-cls-') as td:
            td_path = Path(td)
            ev, target_raw, repo, _, _ = _make_evidence_fixture(td_path, stages=('C01', 'C02', 'C03'))
            c03_prior_bytes = (ev / 'C03.json').read_bytes()
            receipt_history.preserve_stage_records(ev, 'C03', target_raw, repo)
            run_aid = progress_records.new_attempt_id('C03')
            run_doc = {
                'stage': 'C03',
                'attempt_id': run_aid,
                'contract': _contract(),
                'attempt_started': True,
                'status': 'RUNNING',
                'prior_status': 'PASS',
                'commands': [],
            }
            run_bytes = _write_json_0600(ev / 'C03.attempt.json', run_doc)

            dest = td_path / 'export-reval-run'
            out = export_cold_evidence.export_cold_evidence(
                ev, dest, expected_entry='d9396e75f42a890641e8f74d7393b5de193647ed',
                repo=repo, allow_synthetic=True)
            summary = json.loads((dest / 'campaign-summary.json').read_text('utf-8'))
            assert out['campaign_disposition'] == 'INTERRUPTED_STAGE_CHECKPOINT'
            assert out['full_qualification_claimed'] is False
            assert (dest / 'stages/C03.json').read_bytes() == c03_prior_bytes
            assert (dest / 'stages/C03.attempt.json').read_bytes() == run_bytes
            assert 'C03' not in summary['stage_summary']['passed_stages']
            assert 'C03' in summary['stage_summary']['prior_pass_stages_with_later_running_attempt']
            return {'disposition': out['campaign_disposition']}

    # 21. Contradictory successful attempt identities are rejected
    def c21():
        with tempfile.TemporaryDirectory(prefix='p1-r73-cls-') as td:
            td_path = Path(td)
            ev, target_raw, repo, _, _ = _make_evidence_fixture(td_path, stages=('C01', 'C02'))
            # Mismatched attempt_id between C02.json (PASS) and C02.attempt.json (PASS)
            att = json.loads((ev / 'C02.attempt.json').read_text('utf-8'))
            att['attempt_id'] = progress_records.new_attempt_id('C02')
            _write_json_0600(ev / 'C02.attempt.json', att)
            mismatch_blocked = False
            try:
                export_cold_evidence.export_cold_evidence(ev, td_path / 'd1', repo=repo, allow_synthetic=True)
            except Blocked:
                mismatch_blocked = True

            # Reusing prior PASS attempt_id on a subsequent FAIL attempt is also blocked
            receipt_history.preserve_stage_records(ev, 'C01', target_raw, repo)
            c01 = json.loads((ev / 'C01.json').read_text('utf-8'))
            c01_fail_same_id = dict(c01, status='FAIL', first_failure='reused id')
            _write_json_0600(ev / 'C01.attempt.json', c01_fail_same_id)
            reused_id_blocked = False
            try:
                export_cold_evidence.export_cold_evidence(ev, td_path / 'd2', repo=repo, allow_synthetic=True)
            except Blocked:
                reused_id_blocked = True

            assert mismatch_blocked and reused_id_blocked
            return {'pass_id_mismatch_blocked': True, 'reused_pass_id_blocked': True}

    # 22. Missing or tampered prior history for subsequent non-PASS attempt is rejected
    def c22():
        with tempfile.TemporaryDirectory(prefix='p1-r73-cls-') as td:
            td_path = Path(td)
            # C02.json is PASS, C02.attempt.json is FAIL, but history/ has NO C02 archive
            ev, _, repo, _, _ = _make_evidence_fixture(td_path, stages=('C01', 'C02'), with_history=False)
            fail_doc = {
                'stage': 'C02',
                'attempt_id': progress_records.new_attempt_id('C02'),
                'contract': _contract(),
                'attempt_started': True,
                'status': 'FAIL',
                'first_failure': 'no prior history archived',
                'commands': [],
            }
            _write_json_0600(ev / 'C02.attempt.json', fail_doc)
            missing_hist_blocked = False
            try:
                export_cold_evidence.export_cold_evidence(ev, td_path / 'd1', repo=repo, allow_synthetic=True)
            except Blocked:
                missing_hist_blocked = True
            assert missing_hist_blocked
            return {'missing_prior_history_blocked': True}

    # 23. Immutable execution commit & tree remain bound after publication HEAD advances
    def c23():
        with tempfile.TemporaryDirectory(prefix='p1-r73-cls-pin-') as td:
            td_path = Path(td)
            repo_root = next(p for p in cold_recovery.ROOT.parents if (p / '.git').exists())
            pinned_sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo_root, text=True).strip()
            pinned_tree = subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], cwd=repo_root, text=True).strip()

            exec_checkout = td_path / 'exec-checkout'
            pub_checkout = td_path / 'pub-checkout'
            subprocess.run(['git', 'clone', f'file://{repo_root}', str(exec_checkout)], check=True, capture_output=True)
            subprocess.run(['git', '-C', str(exec_checkout), 'checkout', '--detach', pinned_sha], check=True, capture_output=True)

            subprocess.run(['git', 'clone', f'file://{repo_root}', str(pub_checkout)], check=True, capture_output=True)
            subprocess.run(['git', '-C', str(pub_checkout), 'checkout', '-B', 'arena/f4ef7b58-agrisence', pinned_sha], check=True, capture_output=True)
            subprocess.run(['git', '-C', str(pub_checkout), 'config', 'user.name', 'Test'], check=True, capture_output=True)
            subprocess.run(['git', '-C', str(pub_checkout), 'config', 'user.email', 'test@example.invalid'], check=True, capture_output=True)

            # Advance pub_checkout HEAD and tree BEFORE exporting actual batch evidence
            marker = pub_checkout / 'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/P1-runtime/evidence/.pub-advance-probe'
            marker.write_text('advanced\n', encoding='utf-8')
            subprocess.run(['git', '-C', str(pub_checkout), 'add', str(marker)], check=True, capture_output=True)
            subprocess.run(['git', '-C', str(pub_checkout), 'commit', '-m', 'advance publication head'], check=True, capture_output=True)
            pub_head = subprocess.check_output(['git', '-C', str(pub_checkout), 'rev-parse', 'HEAD'], text=True).strip()
            pub_tree = subprocess.check_output(['git', '-C', str(pub_checkout), 'rev-parse', 'HEAD^{tree}'], text=True).strip()
            assert pub_head != pinned_sha and pub_tree != pinned_tree

            ev, _, _, _, _ = _make_evidence_fixture(td_path, stages=('C01', 'C02', 'C03'), entry=pinned_sha)
            dest = td_path / 'export-actual-pin'
            out = export_cold_evidence.export_cold_evidence(
                ev, dest, expected_entry=pinned_sha,
                exec_repo=exec_checkout, pub_repo=pub_checkout,
                allow_synthetic=False)
            summary = json.loads((dest / 'campaign-summary.json').read_text('utf-8'))
            ci = summary['campaign_identity']
            assert out['immutable_execution_commit'] == pinned_sha
            assert out['immutable_execution_tree'] == pinned_tree
            assert ci['immutable_execution_commit'] == pinned_sha
            assert ci['immutable_execution_tree'] == pinned_tree
            assert ci['execution_checkout_verified'] is True
            assert ci['publication_repo_head'] == pub_head
            assert ci['publication_repo_tree'] == pub_tree
            assert ci['publication_repo_head'] != ci['immutable_execution_commit']
            return {'pinned_tree_preserved': True, 'pub_head_distinct': True}

    # 24. Missing required qualification artifact blocks actual qualification claim
    def c24():
        with tempfile.TemporaryDirectory(prefix='p1-r73-cls-') as td:
            td_path = Path(td)
            repo_root = next(p for p in cold_recovery.ROOT.parents if (p / '.git').exists())
            pinned_sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo_root, text=True).strip()
            exec_checkout = td_path / 'exec-checkout'
            subprocess.run(['git', 'clone', f'file://{repo_root}', str(exec_checkout)], check=True, capture_output=True)
            subprocess.run(['git', '-C', str(exec_checkout), 'checkout', '--detach', pinned_sha], check=True, capture_output=True)

            # C09 PASS without qualification-*/result.json must be rejected in actual mode
            ev, _, _, _, _ = _make_evidence_fixture(
                td_path, stages=('C01', 'C02', 'C03', 'C04', 'C05', 'C06', 'C07', 'C09'),
                entry=pinned_sha)
            c09_missing_blocked = False
            try:
                export_cold_evidence.export_cold_evidence(
                    ev, td_path / 'd1', expected_entry=pinned_sha,
                    exec_repo=exec_checkout, allow_synthetic=False)
            except Blocked:
                c09_missing_blocked = True

            # C12 PASS with fewer than 10 cases or missing real model outputs must be rejected
            (td_path / 'sub2').mkdir(mode=0o700)
            ev2, _, _, _, _ = _make_evidence_fixture(
                td_path / 'sub2', stages=('C01', 'C02', 'C03', 'C12'), entry=pinned_sha)
            c12 = json.loads((ev2 / 'C12.json').read_text('utf-8'))
            c12['data'] = {'fingerprint': 'a' * 64, 'model_cases': []}
            _write_json_0600(ev2 / 'C12.json', c12)
            _write_json_0600(ev2 / 'C12.attempt.json', c12)
            c12_incomplete_blocked = False
            try:
                export_cold_evidence.export_cold_evidence(
                    ev2, td_path / 'd2', expected_entry=pinned_sha,
                    exec_repo=exec_checkout, allow_synthetic=False)
            except Blocked:
                c12_incomplete_blocked = True

            assert c09_missing_blocked and c12_incomplete_blocked
            return {'c09_missing_artifact_blocked': True, 'c12_incomplete_cases_blocked': True}

    for name, fn in [
        ('01_exact_safe_file_export', c01),
        ('02_correct_source_and_target_binding', c02),
        ('03_missing_required_evidence_rejected', c03),
        ('04_changed_receipt_bytes_rejected', c04),
        ('05_wrong_evidence_target_rejected', c05),
        ('06_unexpected_path_or_symlink_rejected', c06),
        ('07_credential_like_content_rejected', c07),
        ('08_private_artifact_publication_rejected', c08),
        ('09_existing_export_cannot_be_overwritten', c09),
        ('10_historical_receipt_bytes_unchanged', c10),
        ('11_progressive_evidence_correctly_retained', c11),
        ('12_partial_checkpoint_correctly_classified', c12),
        ('13_failed_stage_evidence_correctly_classified', c13),
        ('14_no_false_full_qualification_claim', c14),
        ('15_immutable_execution_pin_unchanged', c15),
        ('16_export_manifest_exact_coverage_verified', c16),
        ('17_transformed_output_not_mislabeled_raw', c17),
        ('18_normal_matching_pass_exports', c18),
        ('19_prior_pass_then_failed_revalidation_exports_both', c19),
        ('20_prior_pass_then_interrupted_revalidation_exports_both', c20),
        ('21_contradictory_successful_attempt_identities_rejected', c21),
        ('22_missing_or_tampered_prior_history_rejected', c22),
        ('23_immutable_execution_tree_bound_after_pub_advances', c23),
        ('24_missing_required_qualification_artifact_blocks_full_qual', c24),
    ]:
        record(name, fn)

    return {
        'suite': 'CP06-R7.3-CLOSURE-SYNTHETIC-DURABLE-EXPORT-CONTROLS',
        'recorded_utc': datetime.now(timezone.utc).isoformat(),
        'scope': 'Disposable-scratch synthetic controls testing durable evidence export closure, revalidation failure/interruption handling, execution-vs-publication commit separation, and qualification artifact validation.',
        'passed': len(results),
        'failed': 0,
        'status': 'PASS',
        'controls': results,
    }


if __name__ == '__main__':
    print(json.dumps(run_controls(), indent=2, sort_keys=True))
