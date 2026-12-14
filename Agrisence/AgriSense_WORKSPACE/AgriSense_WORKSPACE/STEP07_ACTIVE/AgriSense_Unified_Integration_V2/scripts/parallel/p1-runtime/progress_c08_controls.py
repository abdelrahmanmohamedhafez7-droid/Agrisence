#!/usr/bin/env python3
"""Synthetic R7.2A controls for private progressive records and C08 wheel evidence."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import stat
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
_PLATS = (
    'any',
    'linux_x86_64',
    'manylinux1_x86_64',
    'manylinux2010_x86_64',
    'manylinux2014_x86_64',
    *(f'manylinux_2_{minor}_x86_64' for minor in range(5, 40)),
)
TARGET_PROBE_TAGS = {
    f'{py}-{abi}-{plat}'
    for py, abi in (
        ('cp312', 'cp312'),
        *((f'cp3{m}', 'abi3') for m in range(2, 13)),
        ('cp312', 'none'),
        ('py312', 'none'),
        ('py3', 'none'),
    )
    for plat in _PLATS
}


def canonical_dist_name(name: str) -> str:
    return re.sub(r'[-_.]+', '-', name).lower()


def build_wheel_bytes(dist_name: str, version: str, filename: str, *,
                      wheel_tags: list[str] | None = None) -> bytes:
    stem = filename[:-4]
    parts = stem.split('-')
    dist_info = f'{parts[0]}-{parts[1]}.dist-info'
    if wheel_tags is None:
        wheel_tags = ['-'.join(parts[2:])]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f'{dist_info}/METADATA', f'Metadata-Version: 2.1\nName: {dist_name}\nVersion: {version}\n')
        wheel_text = 'Wheel-Version: 1.0\nGenerator: synthetic-r72a\nRoot-Is-Purelib: true\n'
        for tag in wheel_tags:
            wheel_text += f'Tag: {tag}\n'
        zf.writestr(f'{dist_info}/WHEEL', wheel_text)
        zf.writestr(f'{dist_info}/RECORD', f'{dist_info}/METADATA,,\n{dist_info}/WHEEL,,\n')
    return buf.getvalue()


def make_candidate(dist_name: str, version: str, tag: str = 'py3-none-any') -> tuple[dict, bytes]:
    norm = dist_name.replace('-', '_')
    filename = f'{norm}-{version}-{tag}.whl'
    data = build_wheel_bytes(dist_name, version, filename)
    digest = hashlib.sha256(data).hexdigest()
    cand = {
        'pin': f'{dist_name}=={version}',
        'canonical_name': canonical_dist_name(dist_name),
        'version': version,
        'url': f'https://files.pythonhosted.org/packages/test/{filename}',
        'filename': filename,
        'sha256': digest,
        'bytes': len(data),
        'expected_bytes_source': 'candidate_record',
    }
    return cand, data


def make_probe_and_pip_runner(installed_map: dict[str, str], *,
                              fail_install_on_pin: str | None = None,
                              pip_output: bytes = b'Successfully installed\n'):
    def runner(argv, timeout):
        joined = ' '.join(str(x) for x in argv)
        if 'packaging.tags' in joined:
            return json.dumps({
                'implementation': 'cpython',
                'version': [3, 12, 11],
                'tags': sorted(TARGET_PROBE_TAGS),
            }).encode('utf-8')
        if 'importlib.metadata' in joined:
            rows = [
                {
                    'name': k,
                    'canonical_name': canonical_dist_name(k),
                    'version': v,
                    'direct_url_json_present': False,
                }
                for k, v in sorted(installed_map.items())
            ]
            return json.dumps(rows).encode('utf-8')
        if '-m' in argv and 'pip' in argv and 'install' in argv:
            req_idx = argv.index('-r') + 1
            req_lines = Path(argv[req_idx]).read_text('utf-8').splitlines()
            pin = req_lines[0].split(' ', 1)[0]
            if fail_install_on_pin and pin == fail_install_on_pin:
                raise verified_wheels.WheelError(f'synthetic pip failure on {pin}')
            name, ver = pin.split('==', 1)
            installed_map[name] = ver
            return pip_output
        raise AssertionError(f'unexpected runner argv: {argv}')
    return runner


def sample_target_bytes(runtime_str: str = '/tmp/r', broker_str: str = '/tmp/b', entry: str = 'a' * 40, contract: str = 'b' * 64) -> bytes:
    return json.dumps({
        'runtime': runtime_str,
        'broker': broker_str,
        'entry': entry,
        'contract': contract,
    }, sort_keys=True, indent=2).encode('utf-8')


def setup_cold_fixture(tmp_root: Path):
    lock = json.loads((DOC / 'RECOVERY_INPUT_LOCK.json').read_text('utf-8'))
    cand_list = cold_recovery.locked_scientific_candidates(lock, DOC / 'RECOVERY_WHEELS.requirements.txt')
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
    venv_bin = runtime / 'venv/bin'
    venv_bin.mkdir(parents=True, mode=0o700)
    venv_py = venv_bin / 'python'
    venv_py.write_text('#!/bin/sh\n', encoding='utf-8')
    venv_py.chmod(0o700)
    site_pkg = runtime / 'venv/lib/python3.12/site-packages'
    site_pkg.mkdir(parents=True, mode=0o700)
    pth = site_pkg / 'distutils-precedence.pth'
    pth_bytes = b'synthetic-pth-fixture\n'
    pth.write_bytes(pth_bytes)
    bundled_rel = lock['bundled_pip']['archive_member'].split('/Lib/', 1)[1]
    bundled_path = runtime / 'python312/lib/python3.12' / bundled_rel
    bundled_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    bundled_bytes = b'synthetic-bundled-pip-25.0.1'
    bundled_path.write_bytes(bundled_bytes)

    test_lock = json.loads(json.dumps(lock))
    test_lock['canonical']['pth_sha256'] = hashlib.sha256(pth_bytes).hexdigest()
    test_lock['bundled_pip']['sha256'] = hashlib.sha256(bundled_bytes).hexdigest()
    test_lock['bundled_pip']['bytes'] = len(bundled_bytes)

    freeze_lines = sorted(['pip==25.0.1'] + [c['pin'] for c in cand_list])
    freeze_text = '\n'.join(freeze_lines) + '\n'
    test_lock['freeze'] = freeze_text
    test_lock['canonical']['package_freeze_sha256'] = hashlib.sha256(freeze_text.encode('utf-8')).hexdigest()

    repo = cold_recovery.ROOT
    args = SimpleNamespace(
        prefix=runtime,
        broker=broker,
        evidence=evidence,
        entry='a' * 40,
        operation='recover',
        stop_after=None,
    )
    c = cold_recovery.Cold(args, repo)
    c.lock = test_lock
    c._target_bytes = None
    c.p = venv_py
    c.complete = ['C01', 'C02', 'C03', 'C04', 'C05', 'C06', 'C07']

    target_doc = {
        'runtime': str(runtime),
        'broker': str(broker),
        'entry': 'a' * 40,
        'contract': c.contract,
    }
    target_bytes = json.dumps(target_doc, sort_keys=True, indent=2).encode('utf-8')
    target_path = evidence / 'target.json'
    target_path.write_bytes(target_bytes)
    target_path.chmod(0o600)
    c._target_bytes = target_bytes
    return c, cand_list, runtime, evidence, target_bytes, repo


@contextmanager
def patched_122_wheels(cand_list: list[dict], *,
                       fail_fetch_at_index: int | None = None,
                       fail_install_at_index: int | None = None,
                       interrupt_after_index: int | None = None):
    orig_fetch = verified_wheels.fetch_wheel
    orig_verify_bytes = verified_wheels.verify_wheel_bytes
    orig_inspect = verified_wheels.inspect_wheel
    orig_exec = cold_recovery.executable
    cand_by_fn = {c['filename']: (idx, c) for idx, c in enumerate(cand_list, start=1)}

    def fake_fetch(candidate, wheelhouse, target_root, *, min_free_bytes=0):
        idx, _ = cand_by_fn[candidate['filename']]
        if fail_fetch_at_index is not None and idx == fail_fetch_at_index:
            raise verified_wheels.WheelError(f'synthetic fetch failure at wheel {idx}')
        name_part, ver_part = candidate['pin'].split('==', 1)
        data = build_wheel_bytes(name_part, ver_part, candidate['filename'])
        dest = wheelhouse / candidate['filename']
        fd = os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, 'wb') as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        declared = candidate['bytes'] if candidate.get('bytes') is not None else len(data)
        return {
            'declared_bytes': declared,
            'size_source': candidate.get('expected_bytes_source') or 'synthetic_122_fixture',
            'final_url': candidate['url'],
            'redirect_chain': [],
            'attempts': 1,
        }

    def fake_verify_bytes(path, candidate, *, wheelhouse=None):
        st = Path(path).lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_size <= 0:
            raise verified_wheels.WheelError('missing staged wheel')
        return {'bytes': candidate['expected_bytes'], 'sha256': candidate['sha256']}

    def fake_inspect(path, candidate):
        name_part, ver_part = candidate['pin'].split('==', 1)
        stem = candidate['filename'][:-4]
        parts = stem.split('-')
        if candidate['pin'] == verified_wheels._LIGHTGBM_TAG_MISMATCH_EXCEPTION['pin']:
            spec = verified_wheels._LIGHTGBM_TAG_MISMATCH_EXCEPTION
            return {
                'metadata_name': name_part,
                'metadata_version': ver_part,
                'dist_info': f'{parts[0]}-{parts[1]}.dist-info',
                'filename_tags': sorted(spec['filename_tags']),
                'wheel_tags': sorted(spec['wheel_tags']),
                'unpacked_bytes': 4096,
                'tag_mismatch_exception': {
                    'id': spec['id'],
                    'scope': 'one exact lock-derived LightGBM wheel; no other candidate is eligible',
                    'pin': spec['pin'],
                    'canonical_name': spec['canonical_name'],
                    'version': spec['version'],
                    'url': spec['url'],
                    'filename': spec['filename'],
                    'archive_sha256': spec['archive_sha256'],
                    'archive_bytes': spec['archive_bytes'],
                    'wheel_metadata_bytes': spec['wheel_metadata_bytes'],
                    'wheel_metadata_sha256': spec['wheel_metadata_sha256'],
                    'filename_tags': sorted(spec['filename_tags']),
                    'wheel_metadata_tags': sorted(spec['wheel_tags']),
                },
            }
        tags = sorted(verified_wheels._filename_tags(candidate['filename']))
        return {
            'metadata_name': name_part,
            'metadata_version': ver_part,
            'dist_info': f'{parts[0]}-{parts[1]}.dist-info',
            'filename_tags': tags,
            'wheel_tags': tags,
            'unpacked_bytes': 1024,
            'tag_mismatch_exception': None,
        }

    try:
        verified_wheels.fetch_wheel = fake_fetch
        verified_wheels.verify_wheel_bytes = fake_verify_bytes
        verified_wheels.inspect_wheel = fake_inspect
        cold_recovery.executable = lambda prefix: Path(prefix) / 'venv/bin/python'
        yield
    finally:
        verified_wheels.fetch_wheel = orig_fetch
        verified_wheels.verify_wheel_bytes = orig_verify_bytes
        verified_wheels.inspect_wheel = orig_inspect
        cold_recovery.executable = orig_exec


def install_cold_call_stub(cold: cold_recovery.Cold, cand_list: list[dict], *,
                           fail_install_at_index: int | None = None,
                           interrupt_after_index: int | None = None):
    installed_map: dict[str, str] = {}
    pin_to_idx = {c['pin']: idx for idx, c in enumerate(cand_list, start=1)}

    def fake_call(*args, **kwargs):
        cmd = [str(a) for a in args]
        if '-m' in cmd and 'venv' in cmd:
            target = Path(cmd[-1])
            (target / 'bin').mkdir(parents=True, exist_ok=True, mode=0o700)
            (target / 'bin/python').write_text('#!/bin/sh\n', encoding='utf-8')
            (target / 'bin/python').chmod(0o700)
            site_pkg = target / 'lib/python3.12/site-packages'
            site_pkg.mkdir(parents=True, exist_ok=True, mode=0o700)
            (site_pkg / 'distutils-precedence.pth').write_bytes(b'synthetic-pth-fixture\n')
            installed_map.clear()
            return ''
        if '-m' in cmd and 'pip' in cmd and 'freeze' in cmd:
            if not installed_map:
                return 'pip==25.0.1\n'
            lines = sorted(['pip==25.0.1'] + [f'{k}=={v}' for k, v in installed_map.items()])
            return '\n'.join(lines) + '\n'
        if '-m' in cmd and 'pip' in cmd and 'check' in cmd:
            return 'No broken requirements found.\n'
        if 'packaging.tags' in ' '.join(cmd):
            return json.dumps({
                'implementation': 'cpython',
                'version': [3, 12, 11],
                'tags': sorted(TARGET_PROBE_TAGS),
            })
        if 'importlib.metadata' in ' '.join(cmd):
            rows = [
                {
                    'name': k,
                    'canonical_name': canonical_dist_name(k),
                    'version': v,
                    'direct_url_json_present': False,
                }
                for k, v in sorted(installed_map.items())
            ]
            return json.dumps(rows)
        if '-m' in cmd and 'pip' in cmd and 'install' in cmd:
            req_idx = cmd.index('-r') + 1
            pin = Path(cmd[req_idx]).read_text('utf-8').splitlines()[0].split(' ', 1)[0]
            idx = pin_to_idx[pin]
            if fail_install_at_index is not None and idx == fail_install_at_index:
                raise cold_recovery.Blocked(f'synthetic pip install failure at wheel {idx}')
            if interrupt_after_index is not None and idx > interrupt_after_index:
                raise KeyboardInterrupt(f'synthetic interruption before wheel {idx}')
            name, ver = pin.split('==', 1)
            installed_map[name] = ver
            return f'Successfully installed {pin} TOKEN=NOT_PERSISTED\n'
        raise AssertionError(f'unexpected cold.call: {cmd}')

    cold.call = fake_call
    return installed_map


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
        detail = fn()
        results[name] = {'status': 'PASS', 'synthetic': True, 'detail': detail}

    # 1. Fresh C08 creates durable progressive records for all 122 external wheels in exact order
    def c01():
        with tempfile.TemporaryDirectory(prefix='p1-r72a-') as td:
            c, cand_list, _, evidence, target_bytes, repo = setup_cold_fixture(Path(td))
            install_cold_call_stub(c, cand_list)
            aid = progress_records.new_attempt_id('C08')
            with patched_122_wheels(cand_list):
                res = c.execute('C08', None, {'attempt_id': aid})
            assert res['action'] == 'INSTALL'
            assert res['external_wheels'] == 122
            ev = res['install_evidence']
            assert ev['original_attempt_id'] == aid
            assert ev['wheel_count'] == 122
            assert ev['record_count'] == 245
            by_stage = progress_records.validate_progress_store(evidence, target_bytes, repo)
            recs = by_stage['C08'][0]['records']
            assert len(recs) == 245
            for idx in range(1, 123):
                arch = recs[2 * (idx - 1)]
                inst = recs[2 * (idx - 1) + 1]
                assert arch['operation'] == 'c08_wheel_archive' and arch['status'] == 'PASS'
                assert inst['operation'] == 'c08_wheel_install' and inst['status'] == 'PASS'
                assert arch['payload']['wheel_index'] == idx
                assert inst['payload']['wheel_index'] == idx
                assert inst['payload']['archive_seq'] == arch['seq']
                assert inst['payload']['archive_record_sha256'] == arch['record_sha256']
            assert recs[-1]['operation'] == 'c08_environment_identity' and recs[-1]['status'] == 'PASS'
            return {'wheel_count': 122, 'record_count': 245, 'attempt_id': ev['original_attempt_id']}

    # 2. Interrupting C08 after wheel K preserves wheels 1..K and K+1 archive before interrupt
    def c02():
        with tempfile.TemporaryDirectory(prefix='p1-r72a-') as td:
            c, cand_list, _, evidence, target_bytes, repo = setup_cold_fixture(Path(td))
            install_cold_call_stub(c, cand_list, interrupt_after_index=5)
            interrupted = False
            with patched_122_wheels(cand_list):
                try:
                    c.execute('C08', None, {'attempt_id': progress_records.new_attempt_id('C08')})
                except KeyboardInterrupt:
                    interrupted = True
            assert interrupted
            assert not (evidence / 'C08.json').exists()
            by_stage = progress_records.validate_progress_store(evidence, target_bytes, repo)
            recs = by_stage['C08'][0]['records']
            # Wheels 1..5 have 10 PASS records, wheel 6 has archive PASS + install FAIL = 12 records
            assert len(recs) == 12
            for idx in range(1, 6):
                assert recs[2 * (idx - 1)]['status'] == 'PASS'
                assert recs[2 * (idx - 1) + 1]['status'] == 'PASS'
            assert recs[10]['operation'] == 'c08_wheel_archive' and recs[10]['status'] == 'PASS'
            assert recs[11]['operation'] == 'c08_wheel_install' and recs[11]['status'] == 'FAIL'
            return {'preserved_completed_wheels': 5, 'total_records_preserved': len(recs)}

    # 3. Failure during wheel acquisition preserves prior completed wheels and records FAIL event
    def c03():
        with tempfile.TemporaryDirectory(prefix='p1-r72a-') as td:
            c, cand_list, _, evidence, target_bytes, repo = setup_cold_fixture(Path(td))
            install_cold_call_stub(c, cand_list)
            failed = False
            with patched_122_wheels(cand_list, fail_fetch_at_index=4):
                try:
                    c.execute('C08', None, {'attempt_id': progress_records.new_attempt_id('C08')})
                except cold_recovery.Blocked:
                    failed = True
            assert failed
            recs = progress_records.validate_progress_store(evidence, target_bytes, repo)['C08'][0]['records']
            assert len(recs) == 7  # 3 complete pairs + 1 archive FAIL
            assert all(r['status'] == 'PASS' for r in recs[:6])
            assert recs[6]['operation'] == 'c08_wheel_archive' and recs[6]['status'] == 'FAIL'
            assert recs[6]['payload']['wheel_index'] == 4
            return {'completed_wheels_before_failure': 3, 'failed_event': recs[6]['operation']}

    # 4. Failure during pip install preserves wheel's archive receipt AND earlier wheels + FAIL install record
    def c04():
        with tempfile.TemporaryDirectory(prefix='p1-r72a-') as td:
            c, cand_list, _, evidence, target_bytes, repo = setup_cold_fixture(Path(td))
            install_cold_call_stub(c, cand_list, fail_install_at_index=3)
            failed = False
            with patched_122_wheels(cand_list):
                try:
                    c.execute('C08', None, {'attempt_id': progress_records.new_attempt_id('C08')})
                except cold_recovery.Blocked:
                    failed = True
            assert failed
            recs = progress_records.validate_progress_store(evidence, target_bytes, repo)['C08'][0]['records']
            assert len(recs) == 6
            assert recs[4]['operation'] == 'c08_wheel_archive' and recs[4]['status'] == 'PASS'
            assert recs[5]['operation'] == 'c08_wheel_install' and recs[5]['status'] == 'FAIL'
            assert recs[5]['payload']['archive_seq'] == recs[4]['seq']
            assert recs[5]['payload']['archive_record_sha256'] == recs[4]['record_sha256']
            return {'retained_archive_seq_for_failed_install': recs[4]['seq']}

    # 5. Failure to persist progress receipt stops immediately BEFORE next wheel or install step
    def c05():
        with tempfile.TemporaryDirectory(prefix='p1-r72a-') as td:
            root = Path(td)
            ev = root / 'evidence'
            rt = root / 'runtime'
            ev.mkdir(mode=0o700)
            rt.mkdir(mode=0o700)
            tbytes = sample_target_bytes()
            (ev / 'target.json').write_bytes(tbytes)
            (ev / 'target.json').chmod(0o600)
            c1, d1 = make_candidate('alpha', '1.0')
            c2, d2 = make_candidate('beta', '2.0')
            blobs = {c1['filename']: d1, c2['filename']: d2}
            installed = {}
            install_calls = []

            def fetcher(cand, wh, *_):
                data = blobs[cand['filename']]
                (wh / cand['filename']).write_bytes(data)
                (wh / cand['filename']).chmod(0o600)
                return {'declared_bytes': len(data), 'size_source': 'test'}

            base_runner = make_probe_and_pip_runner(installed)

            def runner(argv, timeout):
                if '-m' in argv and 'pip' in argv and 'install' in argv:
                    install_calls.append(argv)
                return base_runner(argv, timeout)

            # Case A: archive persistence failure blocks pip install for c1
            def fail_arch_obs(event, payload):
                if event == 'wheel_archive':
                    raise progress_records.Blocked('simulated archive persistence failure')

            arch_stopped = False
            try:
                verified_wheels.install_named_wheels('python3', [c1], rt, runner, fetcher=fetcher, observer=fail_arch_obs)
            except progress_records.Blocked:
                arch_stopped = True
            assert arch_stopped and len(install_calls) == 0

            # Case B: install persistence failure after wheel 1 blocks wheel 2 acquisition/install
            writer = progress_records.ProgressWriter(ev, 'C08', progress_records.new_attempt_id('C08'), tbytes, cold_recovery.ROOT)
            orig_append = writer.append
            calls = []

            def fail_on_install_append(op, status, payload):
                calls.append((op, status))
                if op == 'c08_wheel_install':
                    raise progress_records.Blocked('simulated install persistence failure')
                return orig_append(op, status, payload)

            writer.append = fail_on_install_append

            class MiniCold:
                p = Path('python3')
                def pip(self, p, cands, *, root, observer=None, **_):
                    return verified_wheels.install_named_wheels(p, cands, root, runner, fetcher=fetcher, observer=observer)

            mini_stopped = False
            try:
                cold_recovery.install_scientific_sequential(MiniCold(), [c1, c2], rt, min_free_bytes=0, progress=writer)
            except progress_records.Blocked:
                mini_stopped = True
            assert mini_stopped
            assert len(install_calls) == 1  # never reached wheel 2!
            return {'archive_persist_blocked_install': True, 'install_persist_blocked_next_wheel': True}

    # 6. O_CREAT | O_EXCL refuses to overwrite an existing record or attempt
    def c06():
        with tempfile.TemporaryDirectory(prefix='p1-r72a-') as td:
            ev = Path(td) / 'evidence'
            ev.mkdir(mode=0o700)
            tbytes = sample_target_bytes()
            (ev / 'target.json').write_bytes(tbytes)
            (ev / 'target.json').chmod(0o600)
            aid_excl = progress_records.new_attempt_id('C08')
            w = progress_records.ProgressWriter(ev, 'C08', aid_excl, tbytes, cold_recovery.ROOT)
            rec = w.append('c08_wheel_archive', 'PASS', {'wheel_index': 1})
            rec_path = w.attempt_dir / f"{rec['seq']:04d}-{rec['operation']}" / 'record.json'
            before_bytes = rec_path.read_bytes()

            duplicate_attempt_blocked = False
            try:
                progress_records.ProgressWriter(ev, 'C08', aid_excl, tbytes, cold_recovery.ROOT)
            except progress_records.Blocked:
                duplicate_attempt_blocked = True

            seq_collision_blocked = False
            w._seq = 0
            try:
                w.append('c08_wheel_archive', 'PASS', {'wheel_index': 99})
            except progress_records.Blocked:
                seq_collision_blocked = True

            assert duplicate_attempt_blocked and seq_collision_blocked
            assert rec_path.read_bytes() == before_bytes
            return {'duplicate_attempt_blocked': True, 'seq_collision_blocked': True}

    # 7. Directory and file fsync calls occur for each created progress record and dir
    def c07():
        with tempfile.TemporaryDirectory(prefix='p1-r72a-') as td:
            ev = Path(td) / 'evidence'
            ev.mkdir(mode=0o700)
            tbytes = sample_target_bytes()
            (ev / 'target.json').write_bytes(tbytes)
            (ev / 'target.json').chmod(0o600)
            dir_fsyncs = []
            file_fsyncs = []
            orig_fsync_dir = progress_records._fsync_dir
            orig_os_fsync = progress_records.os.fsync
            try:
                def spy_dir(path):
                    dir_fsyncs.append(str(path))
                    return orig_fsync_dir(path)

                def spy_file(fd):
                    file_fsyncs.append(fd)
                    return orig_os_fsync(fd)

                progress_records._fsync_dir = spy_dir
                progress_records.os.fsync = spy_file
                w = progress_records.ProgressWriter(ev, 'C08', progress_records.new_attempt_id('C08'), tbytes, cold_recovery.ROOT)
                w.append('c08_wheel_archive', 'PASS', {'wheel_index': 1})
                w.append('c08_wheel_install', 'PASS', {'wheel_index': 1})
            finally:
                progress_records._fsync_dir = orig_fsync_dir
                progress_records.os.fsync = orig_os_fsync
            assert len(dir_fsyncs) >= 8
            assert len(file_fsyncs) >= 8
            return {'dir_fsync_calls': len(dir_fsyncs), 'file_fsync_calls': len(file_fsyncs)}

    # 8. Symlinks, world/group-writable perms, or wrong-target bindings fail closed
    def c08():
        with tempfile.TemporaryDirectory(prefix='p1-r72a-') as td:
            root = Path(td)
            tbytes = sample_target_bytes()
            outside = root / 'outside.json'
            outside.write_text('{}', encoding='utf-8')

            # Subcase A: symlink inside attempt dir
            ev_a = root / 'ev_a'
            ev_a.mkdir(mode=0o700)
            (ev_a / 'target.json').write_bytes(tbytes)
            (ev_a / 'target.json').chmod(0o600)
            w_a = progress_records.ProgressWriter(ev_a, 'C08', progress_records.new_attempt_id('C08'), tbytes, cold_recovery.ROOT)
            (w_a.attempt_dir / 'badlink').symlink_to(outside)
            sym_rejected = False
            try:
                progress_records.validate_progress_store(ev_a, tbytes, cold_recovery.ROOT)
            except progress_records.Blocked:
                sym_rejected = True

            # Subcase B: group/world writable file inside record dir
            ev_b = root / 'ev_b'
            ev_b.mkdir(mode=0o700)
            (ev_b / 'target.json').write_bytes(tbytes)
            (ev_b / 'target.json').chmod(0o600)
            w_b = progress_records.ProgressWriter(ev_b, 'C08', progress_records.new_attempt_id('C08'), tbytes, cold_recovery.ROOT)
            r_b = w_b.append('c08_wheel_archive', 'PASS', {'wheel_index': 1})
            (w_b.attempt_dir / f"{r_b['seq']:04d}-{r_b['operation']}" / 'payload.json').chmod(0o644)
            perm_rejected = False
            try:
                progress_records.validate_progress_store(ev_b, tbytes, cold_recovery.ROOT)
            except progress_records.Blocked:
                perm_rejected = True

            # Subcase C: wrong target binding
            ev_c = root / 'ev_c'
            ev_c.mkdir(mode=0o700)
            (ev_c / 'target.json').write_bytes(tbytes)
            (ev_c / 'target.json').chmod(0o600)
            progress_records.ProgressWriter(ev_c, 'C08', progress_records.new_attempt_id('C08'), tbytes, cold_recovery.ROOT)
            target_rejected = False
            try:
                progress_records.validate_progress_store(ev_c, sample_target_bytes(runtime_str='/tmp/other'), cold_recovery.ROOT)
            except progress_records.Blocked:
                target_rejected = True

            assert sym_rejected and perm_rejected and target_rejected
            return {'symlink_rejected': True, 'bad_perm_rejected': True, 'wrong_target_rejected': True}

    # 9. Interrupted/failed C08 attempt does NOT return REUSE even if packages_live() would pass; quarantines & rebuilds
    def c09():
        with tempfile.TemporaryDirectory(prefix='p1-r72a-') as td:
            c, cand_list, runtime, evidence, target_bytes, repo = setup_cold_fixture(Path(td))
            aid_int = progress_records.new_attempt_id('C08')
            aid_reb = progress_records.new_attempt_id('C08')
            installed_map = install_cold_call_stub(c, cand_list, interrupt_after_index=2)
            with patched_122_wheels(cand_list):
                try:
                    c.execute('C08', None, {'attempt_id': aid_int})
                except KeyboardInterrupt:
                    pass
            # Populate installed_map as if all 122 packages looked live on disk!
            for cand in cand_list:
                n, v = cand['pin'].split('==', 1)
                installed_map[n] = v
            prior_attempt = {
                'stage': 'C08',
                'status': 'RUNNING',
                'attempt_id': aid_int,
                'attempt_started': True,
                'contract': c.contract,
            }
            write_stage_receipt(evidence, 'C08', 'RUNNING', {}, aid_int, c.contract)
            install_cold_call_stub(c, cand_list)
            record_out = {'attempt_id': aid_reb}
            with patched_122_wheels(cand_list):
                res = c.execute('C08', prior_attempt, record_out)
            assert res['action'] == 'INSTALL'
            assert res['install_evidence']['original_attempt_id'] == aid_reb
            assert len(record_out['quarantine']) == 1 and Path(record_out['quarantine'][0]).exists()
            by_stage = progress_records.validate_progress_store(evidence, target_bytes, repo)
            ids = {a['attempt_id'] for a in by_stage['C08']}
            assert ids == {aid_int, aid_reb}
            return {'quarantined_and_rebuilt': True, 'preserved_attempts': sorted(ids)}

    # 10. C08.json PASS with incomplete wheel records blocks REUSE fail-closed
    def c10():
        with tempfile.TemporaryDirectory(prefix='p1-r72a-') as td:
            c, cand_list, _, evidence, target_bytes, repo = setup_cold_fixture(Path(td))
            installed_map = install_cold_call_stub(c, cand_list)
            for cand in cand_list:
                n, v = cand['pin'].split('==', 1)
                installed_map[n] = v
            aid_inc = progress_records.new_attempt_id('C08')
            w = progress_records.ProgressWriter(evidence, 'C08', aid_inc, target_bytes, repo)
            for idx, cand in enumerate(cand_list[:121], start=1):
                arch = w.append('c08_wheel_archive', 'PASS', {
                    'wheel_index': idx, 'pin': cand['pin'], 'filename': cand['filename'],
                    'source_url': cand['url'], 'expected_sha256': cand['sha256'],
                    'actual_sha256': cand['sha256'], 'actual_bytes': cand.get('bytes') or 100,
                    'archive_status': 'HASH_AND_SIZE_VERIFIED', 'compatible_tags': ['py3-none-any'],
                    'metadata_name': cand['pin'].split('==')[0], 'metadata_version': cand['pin'].split('==')[1],
                })
                w.append('c08_wheel_install', 'PASS', {
                    'wheel_index': idx, 'pin': cand['pin'], 'filename': cand['filename'],
                    'archive_seq': arch['seq'], 'archive_record_sha256': arch['record_sha256'],
                    'archive_payload_sha256': arch['payload_sha256'], 'archive_sha256': cand['sha256'],
                    'archive_bytes': arch['payload']['actual_bytes'],
                    'install_verification': {'installed_pins': [{'pin': cand['pin'], 'direct_url_json_present': False}]},
                })
            write_stage_receipt(evidence, 'C08', 'PASS', {
                'action': 'INSTALL',
                'install_evidence': {'original_attempt_id': aid_inc},
            }, aid_inc, c.contract)
            blocked = False
            try:
                c.execute('C08', {'stage': 'C08', 'status': 'PASS'}, {'attempt_id': progress_records.new_attempt_id('C08')})
            except cold_recovery.Blocked:
                blocked = True
            assert blocked
            return {'incomplete_pass_blocked_reuse': True}

    # 11. C08.json PASS cannot assemble 122 wheels by mixing across two attempts
    def c11():
        with tempfile.TemporaryDirectory(prefix='p1-r72a-') as td:
            c, cand_list, _, evidence, target_bytes, repo = setup_cold_fixture(Path(td))
            installed_map = install_cold_call_stub(c, cand_list)
            for cand in cand_list:
                n, v = cand['pin'].split('==', 1)
                installed_map[n] = v
            aid_a = progress_records.new_attempt_id('C08')
            aid_b = progress_records.new_attempt_id('C08')
            w1 = progress_records.ProgressWriter(evidence, 'C08', aid_a, target_bytes, repo)
            w2 = progress_records.ProgressWriter(evidence, 'C08', aid_b, target_bytes, repo)
            for idx, cand in enumerate(cand_list, start=1):
                w = w1 if idx <= 60 else w2
                arch = w.append('c08_wheel_archive', 'PASS', {
                    'wheel_index': idx, 'pin': cand['pin'], 'filename': cand['filename'],
                    'source_url': cand['url'], 'expected_sha256': cand['sha256'],
                    'actual_sha256': cand['sha256'], 'actual_bytes': cand.get('bytes') or 100,
                    'archive_status': 'HASH_AND_SIZE_VERIFIED', 'compatible_tags': ['py3-none-any'],
                    'metadata_name': cand['pin'].split('==')[0], 'metadata_version': cand['pin'].split('==')[1],
                })
                w.append('c08_wheel_install', 'PASS', {
                    'wheel_index': idx, 'pin': cand['pin'], 'filename': cand['filename'],
                    'archive_seq': arch['seq'], 'archive_record_sha256': arch['record_sha256'],
                    'archive_payload_sha256': arch['payload_sha256'], 'archive_sha256': cand['sha256'],
                    'archive_bytes': arch['payload']['actual_bytes'],
                    'install_verification': {'installed_pins': [{'pin': cand['pin'], 'direct_url_json_present': False}]},
                })
            write_stage_receipt(evidence, 'C08', 'PASS', {
                'action': 'INSTALL',
                'install_evidence': {'original_attempt_id': aid_a},
            }, aid_a, c.contract)
            blocked = False
            try:
                c.execute('C08', {'stage': 'C08', 'status': 'PASS'}, {'attempt_id': progress_records.new_attempt_id('C08')})
            except cold_recovery.Blocked:
                blocked = True
            assert blocked
            return {'cross_attempt_mixing_blocked': True}

    # 12. C08.json PASS + complete 122-wheel records still requires packages_live() to pass
    def c12():
        with tempfile.TemporaryDirectory(prefix='p1-r72a-') as td:
            c, cand_list, runtime, evidence, target_bytes, repo = setup_cold_fixture(Path(td))
            installed_map = install_cold_call_stub(c, cand_list)
            aid_orig = progress_records.new_attempt_id('C08')
            with patched_122_wheels(cand_list):
                res = c.execute('C08', None, {'attempt_id': aid_orig})
            write_stage_receipt(evidence, 'C08', 'PASS', res, aid_orig, c.contract)
            # Corrupt live environment by removing one installed package
            installed_map.pop('absl-py')
            blocked = False
            with patched_122_wheels(cand_list):
                try:
                    c.execute('C08', {'stage': 'C08', 'status': 'PASS'}, {'attempt_id': progress_records.new_attempt_id('C08')})
                except cold_recovery.Blocked:
                    blocked = True
            assert blocked
            return {'live_check_failure_blocked_reuse': True}

    # 13. Valid PASS + complete 122-wheel single-attempt evidence + packages_live() grants REUSE preserving original binding
    def c13():
        with tempfile.TemporaryDirectory(prefix='p1-r72a-') as td:
            c, cand_list, _, evidence, target_bytes, repo = setup_cold_fixture(Path(td))
            install_cold_call_stub(c, cand_list)
            aid_orig = progress_records.new_attempt_id('C08')
            with patched_122_wheels(cand_list):
                res1 = c.execute('C08', None, {'attempt_id': aid_orig})
                write_stage_receipt(evidence, 'C08', 'PASS', res1, aid_orig, c.contract)
                res2 = c.execute('C08', {'stage': 'C08', 'status': 'PASS'}, {'attempt_id': progress_records.new_attempt_id('C08')})
                write_stage_receipt(evidence, 'C08', 'PASS', res2, aid_orig, c.contract)
                res3 = c.execute('C08', {'stage': 'C08', 'status': 'PASS'}, {'attempt_id': progress_records.new_attempt_id('C08')})
            assert res2['action'] == 'REUSE' and res3['action'] == 'REUSE'
            assert res2['install_evidence'] == res1['install_evidence']
            assert res3['install_evidence'] == res1['install_evidence']
            assert res3['install_evidence']['original_attempt_id'] == aid_orig
            return {'original_attempt_id_preserved': res3['install_evidence']['original_attempt_id']}

    # 14. All 122 wheel identities, URLs, SHA-256s, bundled pip==25.0.1 separation, and LightGBM exception preserved
    def c14():
        with tempfile.TemporaryDirectory(prefix='p1-r72a-') as td:
            c, cand_list, _, evidence, target_bytes, repo = setup_cold_fixture(Path(td))
            install_cold_call_stub(c, cand_list)
            with patched_122_wheels(cand_list):
                res = c.execute('C08', None, {'attempt_id': progress_records.new_attempt_id('C08')})
            by_stage = progress_records.validate_progress_store(evidence, target_bytes, repo)
            recs = by_stage['C08'][0]['records']
            arch_recs = [r for r in recs if r['operation'] == 'c08_wheel_archive']
            assert len(arch_recs) == 122
            recorded_pins = [r['payload']['pin'] for r in arch_recs]
            assert recorded_pins == [x['pin'] for x in cand_list]
            assert all(not p.startswith('pip==') for p in recorded_pins)
            assert [r['payload']['source_url'] for r in arch_recs] == [x['url'] for x in cand_list]
            assert [r['payload']['actual_sha256'] for r in arch_recs] == [x['sha256'] for x in cand_list]
            lgbm = [r['payload'] for r in arch_recs if r['payload']['pin'] == 'lightgbm==4.6.0']
            assert len(lgbm) == 1 and lgbm[0]['tag_mismatch_exception']['id'] == verified_wheels._LIGHTGBM_TAG_MISMATCH_EXCEPTION['id']
            # Also confirm real _exact_lightgbm_tag_mismatch_receipt rejects any altered wheel bytes
            spec = verified_wheels._LIGHTGBM_TAG_MISMATCH_EXCEPTION
            fake_path = Path(td) / spec['filename']
            fake_path.write_bytes(b'altered')
            assert verified_wheels._exact_lightgbm_tag_mismatch_receipt(
                {'pin': spec['pin'], 'canonical_name': spec['canonical_name'],
                 'version': spec['version'], 'url': spec['url'],
                 'filename': spec['filename'], 'sha256': spec['archive_sha256']},
                fake_path, spec['filename_tags'], spec['wheel_tags'], b'wrong'
            ) is None
            return {'locked_wheels_verified': 122, 'bundled_pip_separate': True, 'lightgbm_policy_preserved': True}

    # 15. No raw output truncation claimed as complete, and no authentication material persisted
    def c15():
        with tempfile.TemporaryDirectory(prefix='p1-r72a-') as td:
            c, cand_list, _, evidence, target_bytes, repo = setup_cold_fixture(Path(td))
            install_cold_call_stub(c, cand_list)
            with patched_122_wheels(cand_list):
                c.execute('C08', None, {'attempt_id': progress_records.new_attempt_id('C08')})
            by_stage = progress_records.validate_progress_store(evidence, target_bytes, repo)
            recs = by_stage['C08'][0]['records']
            inst_recs = [r for r in recs if r['operation'] == 'c08_wheel_install']
            for r in inst_recs:
                cmd_res = r['payload']['install_command_result']
                assert cmd_res['console_tail_substituted'] is False
                assert cmd_res['auth_material_persisted'] is False
                assert type(cmd_res['pip_output_bytes']) is int and cmd_res['pip_output_bytes'] > 0
                assert re.fullmatch(r'[0-9a-f]{64}', cmd_res['pip_output_sha256'])
            for path in (evidence / 'progress').rglob('*.json'):
                raw = path.read_text('utf-8')
                for marker in ('Bearer ', 'ghp' + '_', 'github_' + 'pat_', 'Authorization:', 'PRIVATE' + ' KEY'):
                    assert marker not in raw
            return {'install_records_checked': len(inst_recs), 'auth_leaks': 0}

    # 16. C08 fresh INSTALL binds interpreter + venv content SHA-256 before returning
    def c16():
        with tempfile.TemporaryDirectory(prefix='p1-r72c-') as td:
            c, cand_list, runtime, evidence, _, _ = setup_cold_fixture(Path(td))
            pkg_file = runtime / 'venv/lib/python3.12/site-packages/demo_pkg/__init__.py'
            pkg_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            pkg_file.write_text('VERSION = "1.0"\n', encoding='utf-8')
            install_cold_call_stub(c, cand_list)
            with patched_122_wheels(cand_list):
                res = c.execute('C08', None, {'attempt_id': progress_records.new_attempt_id('C08')})
            vi = res['venv_identity']
            assert vi['venv_content']['exclusions'] == []
            assert re.fullmatch(r'[0-9a-f]{64}', vi['python_sha256'])
            assert type(vi['python_bytes']) is int and vi['python_bytes'] > 0
            assert re.fullmatch(r'[0-9a-f]{64}', vi['venv_content']['content_sha256'])
            assert vi['venv_content']['file_count'] >= 2
            return {'content_sha256': vi['venv_content']['content_sha256'], 'file_count': vi['venv_content']['file_count']}

    # 17. Modifying an installed package file inside venv with unchanged freeze/PTH/version rejects C08 REUSE
    def c17():
        with tempfile.TemporaryDirectory(prefix='p1-r72c-') as td:
            c, cand_list, runtime, evidence, _, _ = setup_cold_fixture(Path(td))
            pkg_file = runtime / 'venv/lib/python3.12/site-packages/demo_pkg/__init__.py'
            pkg_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            pkg_file.write_text('def f(): return 1\n', encoding='utf-8')
            install_cold_call_stub(c, cand_list)
            aid_orig = progress_records.new_attempt_id('C08')
            with patched_122_wheels(cand_list):
                res1 = c.execute('C08', None, {'attempt_id': aid_orig})
                write_stage_receipt(evidence, 'C08', 'PASS', res1, aid_orig, c.contract)
                # Mutate package file contents without changing freeze, prefix, PTH, or version metadata
                pkg_file.write_text('def f(): return 2\n', encoding='utf-8')
                blocked = False
                err_msg = ''
                try:
                    c.execute('C08', {'stage': 'C08', 'status': 'PASS'}, {'attempt_id': progress_records.new_attempt_id('C08')})
                except cold_recovery.Blocked as exc:
                    blocked = True
                    err_msg = str(exc)
            assert blocked and 'disagrees with recorded installation evidence' in err_msg
            return {'mutated_package_file_blocked_reuse': True}

    # 18. Symlink escaping permitted target roots inside venv rejects C08 validation/REUSE
    def c18():
        with tempfile.TemporaryDirectory(prefix='p1-r72c-') as td:
            c, cand_list, runtime, evidence, _, _ = setup_cold_fixture(Path(td))
            install_cold_call_stub(c, cand_list)
            aid_orig = progress_records.new_attempt_id('C08')
            with patched_122_wheels(cand_list):
                res1 = c.execute('C08', None, {'attempt_id': aid_orig})
                write_stage_receipt(evidence, 'C08', 'PASS', res1, aid_orig, c.contract)
                escape = runtime / 'venv/lib/python3.12/site-packages/escape.py'
                escape.symlink_to('/etc/hosts')
                blocked = False
                err_msg = ''
                try:
                    c.execute('C08', {'stage': 'C08', 'status': 'PASS'}, {'attempt_id': progress_records.new_attempt_id('C08')})
                except cold_recovery.Blocked as exc:
                    blocked = True
                    err_msg = str(exc)
            assert blocked and 'escapes permitted roots' in err_msg
            return {'escaping_venv_symlink_blocked': True}

    for name, fn in [
        ('01_fresh_c08_122_ordered_records', c01),
        ('02_interrupt_after_k_preserves_1_to_k', c02),
        ('03_acquisition_failure_preserves_prior_and_records_fail', c03),
        ('04_install_failure_preserves_archive_and_prior', c04),
        ('05_persistence_failure_stops_before_next_step', c05),
        ('06_exclusive_creation_refuses_overwrite', c06),
        ('07_fsync_dir_and_file_enforced', c07),
        ('08_symlinks_permissions_and_target_mismatch_fail_closed', c08),
        ('09_interrupted_attempt_never_reused_quarantines_and_rebuilds', c09),
        ('10_pass_with_incomplete_records_blocks_reuse', c10),
        ('11_pass_cannot_mix_across_attempts', c11),
        ('12_pass_with_complete_records_still_requires_packages_live', c12),
        ('13_valid_pass_plus_evidence_plus_live_grants_reuse_preserving_binding', c13),
        ('14_122_identities_urls_digests_pip_separation_and_lightgbm_preserved', c14),
        ('15_no_truncated_log_claim_and_no_auth_material_persisted', c15),
        ('16_fresh_c08_binds_interpreter_and_venv_content_identity', c16),
        ('17_mutated_package_file_with_unchanged_freeze_blocks_reuse', c17),
        ('18_escaping_venv_symlink_blocks_validation_and_reuse', c18),
    ]:
        record(name, fn)

    return {
        'suite': 'CP06-R7.2C-SYNTHETIC-PROGRESSIVE-C08-CONTROLS',
        'recorded_utc': datetime.now(timezone.utc).isoformat(),
        'scope': 'Disposable-scratch synthetic controls testing progress_records.py, verified_wheels.py observer seam, and cold_recovery.py C08 progressive/reuse/content-identity gates.',
        'passed': len(results),
        'failed': 0,
        'status': 'PASS',
        'controls': results,
    }


if __name__ == '__main__':
    print(json.dumps(run_controls(), indent=2, sort_keys=True))
