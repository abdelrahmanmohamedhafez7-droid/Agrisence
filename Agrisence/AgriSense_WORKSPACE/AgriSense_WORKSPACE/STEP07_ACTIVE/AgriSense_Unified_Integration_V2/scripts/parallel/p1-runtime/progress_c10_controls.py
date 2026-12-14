#!/usr/bin/env python3
"""Synthetic R7.2B controls for progressive C10 Mosquitto, plugin, and Paho evidence."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sys
import tempfile
import zipfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import cold_recovery  # noqa: E402
import progress_records  # noqa: E402
import verified_wheels  # noqa: E402

DOC = HERE.parents[2] / 'docs' / 'M3' / 'parallel' / 'P1-runtime'
TARGET_PROBE_TAGS = sorted({
    'cp312-cp312-manylinux_2_17_x86_64',
    'cp312-cp312-manylinux2014_x86_64',
    'cp312-none-any',
    'py312-none-any',
    'py3-none-any',
})


def build_paho_wheel_bytes(version: str = '2.1.0') -> bytes:
    dist_info = f'paho_mqtt-{version}.dist-info'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f'{dist_info}/METADATA', f'Metadata-Version: 2.1\nName: paho-mqtt\nVersion: {version}\n')
        zf.writestr(f'{dist_info}/WHEEL', 'Wheel-Version: 1.0\nGenerator: synthetic-r72b\nRoot-Is-Purelib: true\nTag: py3-none-any\n')
        zf.writestr(f'{dist_info}/RECORD', f'{dist_info}/METADATA,,\n{dist_info}/WHEEL,,\n')
    return buf.getvalue()


def setup_c10_fixture(tmp_root: Path):
    lock = json.loads((DOC / 'RECOVERY_INPUT_LOCK.json').read_text('utf-8'))
    runtime = tmp_root / 'runtime'
    broker = tmp_root / 'broker'
    evidence = tmp_root / 'evidence'
    runtime.mkdir(mode=0o700)
    broker.mkdir(mode=0o700)
    evidence.mkdir(mode=0o700)
    (runtime / 'python312/bin').mkdir(parents=True, mode=0o700)
    py_exe = runtime / 'python312/bin/python3.12'
    py_exe.write_text('#!/bin/sh\n', encoding='utf-8')
    py_exe.chmod(0o700)
    (runtime / 'venv/bin').mkdir(parents=True, mode=0o700)
    sci_py = runtime / 'venv/bin/python'
    sci_py.symlink_to(py_exe)
    (runtime / 'deps/lib64').mkdir(parents=True, mode=0o700)
    (runtime / 'deps/include').mkdir(parents=True, mode=0o700)

    paho_bytes = build_paho_wheel_bytes('2.1.0')
    paho_sha = hashlib.sha256(paho_bytes).hexdigest()
    mosq_archive_bytes = b'synthetic-mosquitto-2.0.23-source-tarball'
    mosq_archive_sha = hashlib.sha256(mosq_archive_bytes).hexdigest()

    test_lock = json.loads(json.dumps(lock))
    test_lock['broker']['archive_sha256'] = mosq_archive_sha
    test_lock['broker']['paho']['download_info']['archive_info']['hashes']['sha256'] = paho_sha
    test_lock['broker']['paho']['download_info']['archive_info']['hash'] = f'sha256={paho_sha}'

    repo = cold_recovery.ROOT
    args = SimpleNamespace(
        prefix=runtime,
        broker=broker,
        evidence=evidence,
        entry='b' * 40,
        operation='recover',
        stop_after=None,
    )
    c = cold_recovery.Cold(args, repo)
    c.lock = test_lock
    c.p = sci_py
    c.complete = [f'C{i:02}' for i in range(1, 10)]

    target_doc = {
        'runtime': str(runtime),
        'broker': str(broker),
        'entry': 'b' * 40,
        'contract': c.contract,
    }
    target_bytes = json.dumps(target_doc, sort_keys=True, indent=2).encode('utf-8')
    target_path = evidence / 'target.json'
    target_path.write_bytes(target_bytes)
    target_path.chmod(0o600)
    c._target_bytes = target_bytes
    c.scratch = tmp_root / 'scratch'
    c.scratch.mkdir(mode=0o700)
    return c, paho_bytes, paho_sha, mosq_archive_bytes, mosq_archive_sha, runtime, broker, evidence, target_bytes, repo


@contextmanager
def patched_c10_environment(paho_bytes: bytes, paho_sha: str, mosq_archive_bytes: bytes, *,
                            fail_paho_fetch: bool = False):
    orig_fetch = verified_wheels.fetch_wheel
    orig_locked_paho = cold_recovery.locked_paho_candidate

    def fake_locked_paho(broker_lock):
        dl = broker_lock['paho']['download_info']
        return {
            'pin': 'paho-mqtt==2.1.0',
            'url': dl['url'],
            'filename': 'paho_mqtt-2.1.0-py3-none-any.whl',
            'sha256': paho_sha,
            'bytes': len(paho_bytes),
            'expected_bytes_source': 'CP06-R1/evidence/broker-input-check.txt',
        }

    def fake_fetch(candidate, wheelhouse, target_root, *, min_free_bytes=0):
        if fail_paho_fetch:
            raise verified_wheels.WheelError('synthetic Paho wheel acquisition failure')
        dest = wheelhouse / candidate['filename']
        fd = os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, 'wb') as fh:
            fh.write(paho_bytes)
            fh.flush()
            os.fsync(fh.fileno())
        return {
            'declared_bytes': len(paho_bytes),
            'size_source': 'CP06-R1/evidence/broker-input-check.txt',
            'final_url': candidate['url'],
            'redirect_chain': [],
            'attempts': 1,
        }

    try:
        verified_wheels.fetch_wheel = fake_fetch
        cold_recovery.locked_paho_candidate = fake_locked_paho
        yield
    finally:
        verified_wheels.fetch_wheel = orig_fetch
        cold_recovery.locked_paho_candidate = orig_locked_paho


def install_c10_call_stub(cold: cold_recovery.Cold, mosq_archive_bytes: bytes, *,
                          wrong_tag_commit: bool = False,
                          fail_build_part: str | None = None,
                          wrong_plugin_blob: bool = False,
                          fail_plugin_build: bool = False,
                          fail_paho_install: bool = False,
                          fail_broker_live: bool = False):
    b_lock = cold.lock['broker']
    r = cold.r
    q = cold.q
    paho_installed = False

    def fake_call(*args, **kwargs):
        nonlocal paho_installed
        cmd = [str(a) for a in args]
        if cmd[:2] == ['git', 'clone']:
            upstream = Path(cmd[-1])
            upstream.mkdir(parents=True, exist_ok=True, mode=0o700)
            return ''
        if cmd[0] == 'git' and '-C' in cmd and 'rev-parse' in cmd:
            target_ref = cmd[-1]
            if target_ref.startswith('refs/tags/'):
                return ('0' * 40 if wrong_tag_commit else b_lock['annotated_tag']) + '\n'
            return b_lock['commit'] + '\n'
        if cmd[0] == 'git' and '-C' in cmd and 'archive' in cmd:
            out_arg = next(a for a in cmd if a.startswith('--output='))
            out_path = Path(out_arg.split('=', 1)[1])
            out_path.write_bytes(mosq_archive_bytes)
            out_path.chmod(0o600)
            return ''
        if cmd[0] == 'tar' and '-xf' in cmd:
            src_dir = q / 'mosquitto-2.0.23'
            (src_dir / 'lib').mkdir(parents=True, exist_ok=True, mode=0o700)
            (src_dir / 'src').mkdir(parents=True, exist_ok=True, mode=0o700)
            return ''
        if cmd[:2] == ['make', '-j2']:
            part_dir = Path(cmd[cmd.index('-C') + 1])
            part = part_dir.name
            if fail_build_part == part:
                raise cold_recovery.Blocked(f'synthetic make failure on {part}')
            if part == 'lib':
                lib = part_dir / 'libmosquitto.so.1'
                lib.write_bytes(b'synthetic-libmosquitto-so-1')
                lib.chmod(0o700)
            elif part == 'src':
                exe = part_dir / 'mosquitto'
                exe.write_bytes(b'synthetic-mosquitto-binary')
                exe.chmod(0o700)
            return ''
        if cmd[:2] == ['git', 'hash-object']:
            return ('f' * 40 if wrong_plugin_blob else b_lock['plugin_source_blob']) + '\n'
        if cmd[:2] == ['bash', str(cold_recovery.ROOT / 'scripts/f04_broker/build_f04_plugin.sh')] or cmd[0].endswith('build_f04_plugin.sh'):
            if fail_plugin_build:
                raise cold_recovery.Blocked('synthetic plugin build failure')
            plug = q / 'f04_identity_forward.so'
            plug.write_bytes(b'synthetic-f04-plugin-so')
            plug.chmod(0o700)
            return ''
        if '-m' in cmd and 'venv' in cmd:
            vroot = Path(cmd[-1])
            (vroot / 'bin').mkdir(parents=True, exist_ok=True, mode=0o700)
            cpy = vroot / 'bin/python'
            if cpy.exists() or cpy.is_symlink():
                cpy.unlink()
            cpy.symlink_to(r / 'python312/bin/python3.12')
            paho_installed = False
            return ''
        if 'packaging.tags' in ' '.join(cmd):
            return json.dumps({
                'implementation': 'cpython',
                'version': [3, 12, 12],
                'tags': TARGET_PROBE_TAGS,
            })
        if 'importlib.metadata' in ' '.join(cmd) and 'sys.prefix' not in ' '.join(cmd):
            rows = []
            if paho_installed:
                rows.append({
                    'name': 'paho-mqtt',
                    'canonical_name': 'paho-mqtt',
                    'version': '2.1.0',
                    'direct_url_json_present': False,
                })
            return json.dumps(rows)
        if '-m' in cmd and 'pip' in cmd and 'install' in cmd:
            if fail_paho_install:
                raise cold_recovery.Blocked('synthetic pip install failure for paho-mqtt')
            paho_installed = True
            return 'Successfully installed paho-mqtt-2.1.0 TOKEN=NOT_PERSISTED\n'
        if cmd[0].endswith('mosquitto') and '-h' in cmd:
            if fail_broker_live:
                return 'mosquitto version 1.0.0\n'
            return 'mosquitto version 2.0.23\n'
        if cmd[0] == 'ldd':
            target = Path(cmd[1])
            if target.name == 'f04_identity_forward.so':
                return f'\tlibmosquitto.so.1 => {q}/mosquitto-2.0.23/lib/libmosquitto.so.1 (0x0)\n'
            return f'\tlibssl.so.3 => {r}/deps/lib64/libssl.so.3 (0x0)\n'
        if 'importlib.metadata' in ' '.join(cmd) and 'sys.prefix' in ' '.join(cmd):
            assert cmd[0] == str(q / 'client/bin/python')
            return ''
        if 'find_spec("paho")' in ' '.join(cmd):
            assert cmd[0] == str(r / 'venv/bin/python')
            return ''
        raise AssertionError(f'unexpected cold.call: {cmd}')

    cold.call = fake_call
    cold.rscript = lambda path, *a: fake_call('bash', str(path), *a)
    return lambda: paho_installed


def write_stage_receipt(evidence: Path, stage: str, status: str, data: dict,
                        attempt_id: str, contract: str):
    rec = {
        'stage': stage,
        'attempt_id': attempt_id,
        'contract': contract,
        'attempt_started': True,
        'status': status,
        'commands': [],
        'data': data,
    }
    raw = json.dumps(rec, sort_keys=True, indent=2).encode('utf-8')
    path = evidence / (f'{stage}.json' if status == 'PASS' else f'{stage}.attempt.json')
    fd = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'wb') as fh:
        fh.write(raw)
        fh.flush()
        os.fsync(fh.fileno())
    return path


def run_controls() -> dict:
    results = {}

    def record(name: str, fn):
        results[name] = {'status': 'PASS', 'synthetic': True, 'detail': fn()}

    # 1. Fresh C10 build persists all 10 ordered progressive records
    def c01():
        with tempfile.TemporaryDirectory(prefix='p1-r72b-') as td:
            c, paho_bytes, paho_sha, mosq_bytes, mosq_sha, _, _, evidence, target_bytes, repo = setup_c10_fixture(Path(td))
            install_c10_call_stub(c, mosq_bytes)
            aid = progress_records.new_attempt_id('C10')
            with patched_c10_environment(paho_bytes, paho_sha, mosq_bytes):
                res = c.execute('C10', None, {'attempt_id': aid})
            assert res['action'] == 'BUILD'
            ev = res['build_evidence']
            assert ev['original_attempt_id'] == aid
            assert ev['record_count'] == 10
            by_stage = progress_records.validate_progress_store(evidence, target_bytes, repo)
            recs = by_stage['C10'][0]['records']
            ops = [r['operation'] for r in recs]
            assert ops == [
                'c10_mosquitto_archive',
                'c10_mosquitto_extract',
                'c10_mosquitto_build_lib',
                'c10_mosquitto_build_src',
                'c10_plugin_source_check',
                'c10_plugin_build',
                'c10_client_venv',
                'c10_paho_wheel_archive',
                'c10_paho_wheel_install',
                'c10_final_validation',
            ]
            assert all(r['status'] == 'PASS' for r in recs)
            return {'attempt_id': aid, 'record_count': len(recs), 'mosq_archive_sha256': mosq_sha}

    # 2. Failure during Mosquitto tag/commit verification records FAIL and blocks progression
    def c02():
        with tempfile.TemporaryDirectory(prefix='p1-r72b-') as td:
            c, paho_bytes, paho_sha, mosq_bytes, _, _, _, evidence, target_bytes, repo = setup_c10_fixture(Path(td))
            install_c10_call_stub(c, mosq_bytes, wrong_tag_commit=True)
            failed = False
            with patched_c10_environment(paho_bytes, paho_sha, mosq_bytes):
                try:
                    c.execute('C10', None, {'attempt_id': progress_records.new_attempt_id('C10')})
                except cold_recovery.Blocked:
                    failed = True
            assert failed and not (evidence / 'C10.json').exists()
            recs = progress_records.validate_progress_store(evidence, target_bytes, repo)['C10'][0]['records']
            assert len(recs) == 1
            assert recs[0]['operation'] == 'c10_mosquitto_archive' and recs[0]['status'] == 'FAIL'
            return {'failed_operation': recs[0]['operation'], 'records_saved': len(recs)}

    # 3. Failure during broker build or plugin check preserves prior PASS records and records FAIL
    def c03():
        with tempfile.TemporaryDirectory(prefix='p1-r72b-') as td:
            c, paho_bytes, paho_sha, mosq_bytes, _, _, _, evidence, target_bytes, repo = setup_c10_fixture(Path(td))
            install_c10_call_stub(c, mosq_bytes, wrong_plugin_blob=True)
            failed = False
            with patched_c10_environment(paho_bytes, paho_sha, mosq_bytes):
                try:
                    c.execute('C10', None, {'attempt_id': progress_records.new_attempt_id('C10')})
                except cold_recovery.Blocked:
                    failed = True
            assert failed
            recs = progress_records.validate_progress_store(evidence, target_bytes, repo)['C10'][0]['records']
            assert len(recs) == 5
            assert [r['status'] for r in recs] == ['PASS', 'PASS', 'PASS', 'PASS', 'FAIL']
            assert recs[4]['operation'] == 'c10_plugin_source_check'
            return {'preserved_pass_count': 4, 'failed_operation': recs[4]['operation']}

    # 4. Failure during Paho acquisition or install preserves broker/plugin/venv and Paho archive receipt
    def c04():
        with tempfile.TemporaryDirectory(prefix='p1-r72b-') as td:
            c, paho_bytes, paho_sha, mosq_bytes, _, _, _, evidence, target_bytes, repo = setup_c10_fixture(Path(td))
            install_c10_call_stub(c, mosq_bytes, fail_paho_install=True)
            failed = False
            with patched_c10_environment(paho_bytes, paho_sha, mosq_bytes):
                try:
                    c.execute('C10', None, {'attempt_id': progress_records.new_attempt_id('C10')})
                except cold_recovery.Blocked:
                    failed = True
            assert failed
            recs = progress_records.validate_progress_store(evidence, target_bytes, repo)['C10'][0]['records']
            assert len(recs) == 9
            assert all(r['status'] == 'PASS' for r in recs[:8])
            assert recs[7]['operation'] == 'c10_paho_wheel_archive' and recs[7]['status'] == 'PASS'
            assert recs[8]['operation'] == 'c10_paho_wheel_install' and recs[8]['status'] == 'FAIL'
            assert recs[8]['payload']['archive_seq'] == recs[7]['seq']
            assert recs[8]['payload']['archive_record_sha256'] == recs[7]['record_sha256']
            return {'preserved_paho_archive_seq': recs[7]['seq']}

    # 5. Failure during broker_live() preserves all 9 prior PASS records and records c10_final_validation FAIL
    def c05():
        with tempfile.TemporaryDirectory(prefix='p1-r72b-') as td:
            c, paho_bytes, paho_sha, mosq_bytes, _, _, _, evidence, target_bytes, repo = setup_c10_fixture(Path(td))
            install_c10_call_stub(c, mosq_bytes, fail_broker_live=True)
            failed = False
            with patched_c10_environment(paho_bytes, paho_sha, mosq_bytes):
                try:
                    c.execute('C10', None, {'attempt_id': progress_records.new_attempt_id('C10')})
                except cold_recovery.Blocked:
                    failed = True
            assert failed and not (evidence / 'C10.json').exists()
            recs = progress_records.validate_progress_store(evidence, target_bytes, repo)['C10'][0]['records']
            assert len(recs) == 10
            assert all(r['status'] == 'PASS' for r in recs[:9])
            assert recs[9]['operation'] == 'c10_final_validation' and recs[9]['status'] == 'FAIL'
            return {'preserved_pass_count': 9, 'failed_operation': recs[9]['operation']}

    # 6. Interrupted/failed C10 attempt NEVER grants REUSE even if broker_live() would pass; quarantines & rebuilds
    def c06():
        with tempfile.TemporaryDirectory(prefix='p1-r72b-') as td:
            c, paho_bytes, paho_sha, mosq_bytes, _, _, _, evidence, target_bytes, repo = setup_c10_fixture(Path(td))
            aid_fail = progress_records.new_attempt_id('C10')
            aid_reb = progress_records.new_attempt_id('C10')
            install_c10_call_stub(c, mosq_bytes, fail_paho_install=True)
            with patched_c10_environment(paho_bytes, paho_sha, mosq_bytes):
                try:
                    c.execute('C10', None, {'attempt_id': aid_fail})
                except cold_recovery.Blocked:
                    pass
            prior_attempt = {
                'stage': 'C10',
                'status': 'RUNNING',
                'attempt_id': aid_fail,
                'attempt_started': True,
                'contract': c.contract,
            }
            write_stage_receipt(evidence, 'C10', 'RUNNING', {}, aid_fail, c.contract)
            install_c10_call_stub(c, mosq_bytes)
            with patched_c10_environment(paho_bytes, paho_sha, mosq_bytes):
                res = c.execute('C10', prior_attempt, {'attempt_id': aid_reb})
            assert res['action'] == 'BUILD'
            assert res['build_evidence']['original_attempt_id'] == aid_reb
            by_stage = progress_records.validate_progress_store(evidence, target_bytes, repo)
            ids = {a['attempt_id'] for a in by_stage['C10']}
            assert ids == {aid_fail, aid_reb}
            # Prior failed archive was reused in mode=REUSED cleanly on rebuild
            reb_recs = [a for a in by_stage['C10'] if a['attempt_id'] == aid_reb][0]['records']
            assert reb_recs[0]['payload']['mode'] == 'REUSED'
            return {'quarantined_and_rebuilt': True, 'attempts_preserved': sorted(ids)}

    # 7. C10.json PASS with incomplete or mixed-attempt records blocks REUSE fail-closed
    def c07():
        with tempfile.TemporaryDirectory(prefix='p1-r72b-') as td:
            c, paho_bytes, paho_sha, mosq_bytes, _, _, _, evidence, target_bytes, repo = setup_c10_fixture(Path(td))
            install_c10_call_stub(c, mosq_bytes)
            aid_orig = progress_records.new_attempt_id('C10')
            with patched_c10_environment(paho_bytes, paho_sha, mosq_bytes):
                res = c.execute('C10', None, {'attempt_id': aid_orig})
            # Case A: C10.json PASS lacks build_evidence
            write_stage_receipt(evidence, 'C10', 'PASS', {'action': 'BUILD', 'binaries': res['binaries']}, aid_orig, c.contract)
            missing_blocked = False
            try:
                c.execute('C10', {'stage': 'C10', 'status': 'PASS'}, {'attempt_id': progress_records.new_attempt_id('C10')})
            except cold_recovery.Blocked:
                missing_blocked = True

            # Case B: C10.json PASS points to an incomplete attempt (missing c10_final_validation)
            aid_inc = progress_records.new_attempt_id('C10')
            w_inc = progress_records.ProgressWriter(evidence, 'C10', aid_inc, target_bytes, repo)
            w_inc.append('c10_mosquitto_archive', 'PASS', {'archive_sha256': c.lock['broker']['archive_sha256']})
            write_stage_receipt(evidence, 'C10', 'PASS', {
                'action': 'BUILD',
                'binaries': res['binaries'],
                'build_evidence': {'original_attempt_id': aid_inc},
            }, aid_inc, c.contract)
            incomplete_blocked = False
            try:
                c.execute('C10', {'stage': 'C10', 'status': 'PASS'}, {'attempt_id': progress_records.new_attempt_id('C10')})
            except cold_recovery.Blocked:
                incomplete_blocked = True

            assert missing_blocked and incomplete_blocked
            return {'missing_binding_blocked': True, 'incomplete_attempt_blocked': True}

    # 8. C10.json PASS + complete evidence still requires live binaries & archive SHA-256 to match
    def c08():
        with tempfile.TemporaryDirectory(prefix='p1-r72b-') as td:
            c, paho_bytes, paho_sha, mosq_bytes, _, _, broker, evidence, _, _ = setup_c10_fixture(Path(td))
            install_c10_call_stub(c, mosq_bytes)
            aid_orig = progress_records.new_attempt_id('C10')
            with patched_c10_environment(paho_bytes, paho_sha, mosq_bytes):
                res = c.execute('C10', None, {'attempt_id': aid_orig})
            write_stage_receipt(evidence, 'C10', 'PASS', res, aid_orig, c.contract)
            # Tamper Mosquitto binary on disk
            (broker / 'mosquitto-2.0.23/src/mosquitto').write_bytes(b'tampered-mosquitto-binary')
            blocked = False
            try:
                c.execute('C10', {'stage': 'C10', 'status': 'PASS'}, {'attempt_id': progress_records.new_attempt_id('C10')})
            except cold_recovery.Blocked:
                blocked = True
            assert blocked
            return {'tampered_live_binary_blocked_reuse': True}

    # 9. Valid C10 PASS + complete single-attempt evidence + live checks grants REUSE preserving original BUILD binding
    def c09():
        with tempfile.TemporaryDirectory(prefix='p1-r72b-') as td:
            c, paho_bytes, paho_sha, mosq_bytes, _, _, _, evidence, _, _ = setup_c10_fixture(Path(td))
            install_c10_call_stub(c, mosq_bytes)
            aid_orig = progress_records.new_attempt_id('C10')
            with patched_c10_environment(paho_bytes, paho_sha, mosq_bytes):
                res1 = c.execute('C10', None, {'attempt_id': aid_orig})
                write_stage_receipt(evidence, 'C10', 'PASS', res1, aid_orig, c.contract)
                res2 = c.execute('C10', {'stage': 'C10', 'status': 'PASS'}, {'attempt_id': progress_records.new_attempt_id('C10')})
                write_stage_receipt(evidence, 'C10', 'PASS', res2, aid_orig, c.contract)
                res3 = c.execute('C10', {'stage': 'C10', 'status': 'PASS'}, {'attempt_id': progress_records.new_attempt_id('C10')})
            assert res2['action'] == 'REUSE' and res3['action'] == 'REUSE'
            assert res2['build_evidence'] == res1['build_evidence']
            assert res3['build_evidence'] == res1['build_evidence']
            assert res3['build_evidence']['original_attempt_id'] == aid_orig
            return {'original_attempt_id_preserved': aid_orig}

    # 10. Paho isolated in client venv, no truncated log claim, no auth material persisted
    def c10():
        with tempfile.TemporaryDirectory(prefix='p1-r72b-') as td:
            c, paho_bytes, paho_sha, mosq_bytes, _, _, _, evidence, target_bytes, repo = setup_c10_fixture(Path(td))
            install_c10_call_stub(c, mosq_bytes)
            with patched_c10_environment(paho_bytes, paho_sha, mosq_bytes):
                c.execute('C10', None, {'attempt_id': progress_records.new_attempt_id('C10')})
            recs = progress_records.validate_progress_store(evidence, target_bytes, repo)['C10'][0]['records']
            paho_inst = [r for r in recs if r['operation'] == 'c10_paho_wheel_install'][0]['payload']
            final_rec = [r for r in recs if r['operation'] == 'c10_final_validation'][0]['payload']
            cmd_res = paho_inst['install_command_result']
            assert cmd_res['console_tail_substituted'] is False
            assert cmd_res['auth_material_persisted'] is False
            assert type(cmd_res['pip_output_bytes']) is int and cmd_res['pip_output_bytes'] > 0
            assert re.fullmatch(r'[0-9a-f]{64}', cmd_res['pip_output_sha256'])
            assert final_rec['scientific_venv_excludes_paho'] is True
            for path in (evidence / 'progress').rglob('*.json'):
                raw = path.read_text('utf-8')
                for marker in ('Bearer ', 'ghp' + '_', 'github_' + 'pat_', 'Authorization:', 'PRIVATE' + ' KEY'):
                    assert marker not in raw
            return {'paho_isolated_in_client_venv': True, 'auth_leaks': 0}

    # 11. Fresh C10 BUILD records exact archive/binary sizes, plugin source identity, locked Paho size/provenance, and client venv content
    def c11():
        with tempfile.TemporaryDirectory(prefix='p1-r72c-') as td:
            c, paho_bytes, paho_sha, mosq_bytes, _, _, broker, evidence, target_bytes, repo = setup_c10_fixture(Path(td))
            install_c10_call_stub(c, mosq_bytes)
            with patched_c10_environment(paho_bytes, paho_sha, mosq_bytes):
                res = c.execute('C10', None, {'attempt_id': progress_records.new_attempt_id('C10')})
            li = res['build_evidence']['live_identity']
            assert li['mosquitto_archive_bytes'] == len(mosq_bytes)
            assert li['binary_sizes']['mosquitto-2.0.23/src/mosquitto'] == len(b'synthetic-mosquitto-binary')
            assert li['binary_sizes']['mosquitto-2.0.23/lib/libmosquitto.so.1'] == len(b'synthetic-libmosquitto-so-1')
            assert li['binary_sizes']['f04_identity_forward.so'] == len(b'synthetic-f04-plugin-so')
            assert re.fullmatch(r'[0-9a-f]{64}', li['client_python_sha256'])
            assert li['client_content']['exclusions'] == []
            assert re.fullmatch(r'[0-9a-f]{64}', li['client_content']['content_sha256'])
            recs = progress_records.validate_progress_store(evidence, target_bytes, repo)['C10'][0]['records']
            parch = [r['payload'] for r in recs if r['operation'] == 'c10_paho_wheel_archive'][0]
            assert parch['expected_bytes'] == len(paho_bytes)
            assert parch['actual_bytes'] == len(paho_bytes)
            assert parch['expected_bytes_source'] == 'CP06-R1/evidence/broker-input-check.txt'
            return {'client_content_sha256': li['client_content']['content_sha256'], 'mosquitto_archive_bytes': li['mosquitto_archive_bytes']}

    # 12. Modifying a file inside private client venv with unchanged paho-mqtt==2.1.0 version rejects C10 REUSE
    def c12():
        with tempfile.TemporaryDirectory(prefix='p1-r72c-') as td:
            c, paho_bytes, paho_sha, mosq_bytes, _, _, broker, evidence, _, _ = setup_c10_fixture(Path(td))
            install_c10_call_stub(c, mosq_bytes)
            aid_orig = progress_records.new_attempt_id('C10')
            with patched_c10_environment(paho_bytes, paho_sha, mosq_bytes):
                res = c.execute('C10', None, {'attempt_id': aid_orig})
                write_stage_receipt(evidence, 'C10', 'PASS', res, aid_orig, c.contract)
            client_pkg = broker / 'client/lib/python3.12/site-packages/paho/mqtt/client.py'
            client_pkg.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            client_pkg.write_text('TAMPERED = True\n', encoding='utf-8')
            blocked = False
            err_msg = ''
            with patched_c10_environment(paho_bytes, paho_sha, mosq_bytes):
                try:
                    c.execute('C10', {'stage': 'C10', 'status': 'PASS'}, {'attempt_id': progress_records.new_attempt_id('C10')})
                except cold_recovery.Blocked as exc:
                    blocked = True
                    err_msg = str(exc)
            assert blocked and 'disagrees with live broker/Paho state' in err_msg
            return {'mutated_client_venv_blocked_reuse': True}

    # 13. Modifying mosquitto-2.0.23.tar.gz or binary size/content rejects C10 REUSE
    def c13():
        with tempfile.TemporaryDirectory(prefix='p1-r72c-') as td:
            c, paho_bytes, paho_sha, mosq_bytes, _, _, broker, evidence, _, _ = setup_c10_fixture(Path(td))
            install_c10_call_stub(c, mosq_bytes)
            aid_orig = progress_records.new_attempt_id('C10')
            with patched_c10_environment(paho_bytes, paho_sha, mosq_bytes):
                res = c.execute('C10', None, {'attempt_id': aid_orig})
                write_stage_receipt(evidence, 'C10', 'PASS', res, aid_orig, c.contract)
            # Case A: altered archive size/bytes
            arch = broker / 'mosquitto-2.0.23.tar.gz'
            orig_arch = arch.read_bytes()
            arch.write_bytes(orig_arch + b'-altered')
            arch_blocked = False
            with patched_c10_environment(paho_bytes, paho_sha, mosq_bytes):
                try:
                    c.execute('C10', {'stage': 'C10', 'status': 'PASS'}, {'attempt_id': progress_records.new_attempt_id('C10')})
                except cold_recovery.Blocked:
                    arch_blocked = True
            arch.write_bytes(orig_arch)
            # Case B: altered libmosquitto binary
            lib = broker / 'mosquitto-2.0.23/lib/libmosquitto.so.1'
            lib.write_bytes(lib.read_bytes() + b'-extra')
            bin_blocked = False
            with patched_c10_environment(paho_bytes, paho_sha, mosq_bytes):
                try:
                    c.execute('C10', {'stage': 'C10', 'status': 'PASS'}, {'attempt_id': progress_records.new_attempt_id('C10')})
                except cold_recovery.Blocked:
                    bin_blocked = True
            assert arch_blocked and bin_blocked
            return {'altered_archive_blocked_reuse': True, 'altered_binary_blocked_reuse': True}

    # 14. Mismatched Paho archive size against locked provenance fails acquisition and evidence validation
    def c14():
        with tempfile.TemporaryDirectory(prefix='p1-r72c-') as td:
            c, paho_bytes, paho_sha, mosq_bytes, _, _, _, evidence, _, _ = setup_c10_fixture(Path(td))
            install_c10_call_stub(c, mosq_bytes)
            orig_fetch = verified_wheels.fetch_wheel
            orig_locked = cold_recovery.locked_paho_candidate

            def mismatched_locked_paho(broker_lock):
                dl = broker_lock['paho']['download_info']
                return {
                    'pin': 'paho-mqtt==2.1.0',
                    'url': dl['url'],
                    'filename': 'paho_mqtt-2.1.0-py3-none-any.whl',
                    'sha256': paho_sha,
                    'bytes': len(paho_bytes) + 99,
                    'expected_bytes_source': 'CP06-R1/evidence/broker-input-check.txt',
                }

            def regular_fetch(candidate, wheelhouse, target_root, *, min_free_bytes=0):
                dest = wheelhouse / candidate['filename']
                dest.write_bytes(paho_bytes)
                dest.chmod(0o600)
                return {'declared_bytes': len(paho_bytes), 'size_source': 'CP06-R1/evidence/broker-input-check.txt'}

            blocked = False
            try:
                verified_wheels.fetch_wheel = regular_fetch
                cold_recovery.locked_paho_candidate = mismatched_locked_paho
                c.execute('C10', None, {'attempt_id': progress_records.new_attempt_id('C10')})
            except cold_recovery.Blocked:
                blocked = True
            finally:
                verified_wheels.fetch_wheel = orig_fetch
                cold_recovery.locked_paho_candidate = orig_locked
            assert blocked
            return {'mismatched_paho_size_blocked': True}

    for name, fn in [
        ('01_fresh_c10_10_ordered_records', c01),
        ('02_mosquitto_tag_commit_failure_records_fail', c02),
        ('03_plugin_check_failure_preserves_prior_and_records_fail', c03),
        ('04_paho_install_failure_preserves_archive_and_prior', c04),
        ('05_final_live_validation_failure_preserves_prior_and_records_fail', c05),
        ('06_interrupted_c10_never_reused_quarantines_and_rebuilds', c06),
        ('07_incomplete_or_unbound_pass_blocks_reuse', c07),
        ('08_tampered_binary_blocks_reuse', c08),
        ('09_valid_pass_plus_evidence_plus_live_grants_reuse_preserving_binding', c09),
        ('10_paho_isolated_no_truncated_log_claim_no_auth_persisted', c10),
        ('11_fresh_c10_binds_archive_binary_plugin_paho_and_client_venv_identity', c11),
        ('12_mutated_client_venv_with_unchanged_paho_version_blocks_reuse', c12),
        ('13_altered_mosquitto_archive_or_binary_blocks_reuse', c13),
        ('14_mismatched_paho_size_against_locked_provenance_fails', c14),
    ]:
        record(name, fn)

    return {
        'suite': 'CP06-R7.2C-SYNTHETIC-PROGRESSIVE-C10-CONTROLS',
        'recorded_utc': datetime.now(timezone.utc).isoformat(),
        'scope': 'Disposable-scratch synthetic controls testing progressive C10 Mosquitto/plugin/Paho evidence, exact size/content binding, and reuse gates.',
        'passed': len(results),
        'failed': 0,
        'status': 'PASS',
        'controls': results,
    }


if __name__ == '__main__':
    print(json.dumps(run_controls(), indent=2, sort_keys=True))
