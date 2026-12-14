#!/usr/bin/env python3
"""Synthetic R7.2C controls for exact command output measurement and classification."""

from __future__ import annotations

import hashlib
import io
import json
import os
import sys
import tempfile
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import cold_recovery  # noqa: E402
import verified_wheels  # noqa: E402


def _make_cold(tmp_root: Path):
    runtime = tmp_root / 'runtime'
    broker = tmp_root / 'broker'
    evidence = tmp_root / 'evidence'
    runtime.mkdir(mode=0o700)
    broker.mkdir(mode=0o700)
    evidence.mkdir(mode=0o700)
    args = SimpleNamespace(
        prefix=runtime,
        broker=broker,
        evidence=evidence,
        entry='c' * 40,
        operation='recover',
        stop_after=None,
    )
    c = cold_recovery.Cold(args, cold_recovery.ROOT)
    c.stage = 'C08'
    c.logs = []
    c.env = {'PATH': '/usr/bin:/bin', 'HOME': str(tmp_root), 'PYTHONDONTWRITEBYTECODE': '1'}
    c.deadline = time.monotonic() + 30
    return c, runtime


def _build_wheel_bytes() -> bytes:
    dist_info = 'demo_out-1.0.0.dist-info'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f'{dist_info}/METADATA', 'Metadata-Version: 2.1\nName: demo-out\nVersion: 1.0.0\n')
        zf.writestr(f'{dist_info}/WHEEL', 'Wheel-Version: 1.0\nGenerator: synthetic-r72c\nRoot-Is-Purelib: true\nTag: py3-none-any\n')
        zf.writestr(f'{dist_info}/RECORD', f'{dist_info}/METADATA,,\n{dist_info}/WHEEL,,\n')
    return buf.getvalue()


def run_controls():
    results = {}

    def record(name, fn):
        out = fn()
        results[name] = {'pass': True, 'detail': out}

    # 1. Exact short output records matching raw byte count, raw SHA-256, and non-truncated classification
    def c01():
        with tempfile.TemporaryDirectory(prefix='p1-r72c-out-') as td:
            c, _ = _make_cold(Path(td))
            expected = b'short-clean-output-123\n'
            text = c.call(sys.executable, '-c', 'import sys; sys.stdout.buffer.write(b"short-clean-output-123\\n")')
            meta = c.logs[-1]
            assert text == 'short-clean-output-123\n'
            assert meta['exit'] == 0
            assert meta['raw_output_bytes'] == len(expected)
            assert meta['raw_output_sha256'] == hashlib.sha256(expected).hexdigest()
            assert meta['tail_truncated'] is False
            assert meta['preview_truncated_8mib'] is False
            assert meta['decoded_with_replacement'] is False
            assert meta['redacted'] is False
            assert meta['classification'] == 'EXACT_COMPLETE_TEXT_MATCHING_RAW_BYTES'
            return {'raw_output_bytes': meta['raw_output_bytes'], 'classification': meta['classification']}

    # 2. Large output (>5000 bytes and >8 MiB) records exact full byte count and raw SHA-256 and marks preview truncated
    def c02():
        with tempfile.TemporaryDirectory(prefix='p1-r72c-out-') as td:
            c, _ = _make_cold(Path(td))
            large_bytes = b'A' * 12000
            text = c.call(sys.executable, '-c', 'import sys; sys.stdout.buffer.write(b"A" * 12000)')
            meta = c.logs[-1]
            assert len(text) == 12000
            assert meta['raw_output_bytes'] == 12000
            assert meta['raw_output_sha256'] == hashlib.sha256(large_bytes).hexdigest()
            assert meta['tail_truncated'] is True
            assert meta['preview_truncated_8mib'] is False
            assert len(meta['tail']) == 5000
            assert meta['classification'] == 'TRUNCATED_OR_TRANSFORMED_PREVIEW_NOT_RAW_COMPLETE'

            huge_len = 8 * 1024 * 1024 + 257
            huge_bytes = b'Z' * huge_len
            text2 = c.call(sys.executable, '-c', f'import sys; sys.stdout.buffer.write(b"Z" * {huge_len})')
            meta2 = c.logs[-1]
            assert len(text2) == 8 * 1024 * 1024
            assert meta2['raw_output_bytes'] == huge_len
            assert meta2['raw_output_sha256'] == hashlib.sha256(huge_bytes).hexdigest()
            assert meta2['preview_truncated_8mib'] is True
            assert meta2['tail_truncated'] is True
            assert meta2['classification'] == 'TRUNCATED_OR_TRANSFORMED_PREVIEW_NOT_RAW_COMPLETE'
            return {'12k_bytes': meta['raw_output_bytes'], '8mib_plus_bytes': meta2['raw_output_bytes']}

    # 3. Non-UTF-8 subprocess output hashes exact original bytes (not replacement text) in both Cold.call and Cold.pip
    def c03():
        with tempfile.TemporaryDirectory(prefix='p1-r72c-out-') as td:
            td_path = Path(td)
            c, rt = _make_cold(td_path)
            raw_payload = b'\xff\xfe\x80nonutf8-' + (b'B' * 6000) + b'\n'
            replacement_sha = hashlib.sha256(raw_payload.decode('utf-8', errors='replace').encode('utf-8')).hexdigest()
            exact_sha = hashlib.sha256(raw_payload).hexdigest()
            assert replacement_sha != exact_sha

            c.call(sys.executable, '-c', 'import sys; sys.stdout.buffer.write(b"\\xff\\xfe\\x80nonutf8-" + b"B" * 6000 + b"\\n")')
            meta = c.logs[-1]
            assert meta['raw_output_bytes'] == len(raw_payload)
            assert meta['raw_output_sha256'] == exact_sha
            assert meta['raw_output_sha256'] != replacement_sha
            assert meta['decoded_with_replacement'] is True
            assert meta['tail_truncated'] is True
            assert meta['classification'] == 'TRUNCATED_OR_TRANSFORMED_PREVIEW_NOT_RAW_COMPLETE'

            # Also verify Cold.pip end-to-end via real subprocess (unpatched Cold.call)
            fake_py = rt / 'fake-py'
            fake_py.write_text(
                f'#!{sys.executable}\n'
                'import json, sys\n'
                'args = sys.argv[1:]\n'
                'if len(args) >= 3 and args[1] == "-c" and "packaging.tags" in args[2]:\n'
                '    print(json.dumps({"implementation":"cpython","version":[3,12,12],"tags":["py3-none-any"]}))\n'
                'elif len(args) >= 3 and args[1] == "-c" and "importlib.metadata" in args[2]:\n'
                '    print(json.dumps([{"name":"demo-out","canonical_name":"demo-out","version":"1.0.0","direct_url_json_present":False}]))\n'
                'elif "-m" in args and "pip" in args and "install" in args:\n'
                '    sys.stdout.buffer.write(b"\\xff\\xfe\\x80nonutf8-" + b"B" * 6000 + b"\\n")\n'
                'else:\n'
                '    sys.exit(2)\n',
                encoding='utf-8',
            )
            fake_py.chmod(0o700)
            wheel_bytes = _build_wheel_bytes()
            wheel_sha = hashlib.sha256(wheel_bytes).hexdigest()
            cand = {
                'pin': 'demo-out==1.0.0',
                'url': 'https://files.pythonhosted.org/packages/00/demo_out-1.0.0-py3-none-any.whl',
                'filename': 'demo_out-1.0.0-py3-none-any.whl',
                'sha256': wheel_sha,
                'bytes': len(wheel_bytes),
                'expected_bytes_source': 'candidate_record',
            }
            orig_fetch = verified_wheels.fetch_wheel

            def fake_fetch(candidate, wheelhouse, target_root, *, min_free_bytes=0):
                dest = wheelhouse / candidate['filename']
                dest.write_bytes(wheel_bytes)
                dest.chmod(0o600)
                return {'declared_bytes': len(wheel_bytes), 'size_source': 'candidate_record'}

            try:
                verified_wheels.fetch_wheel = fake_fetch
                res = c.pip(fake_py, [cand], root=rt, min_free_bytes=0)
            finally:
                verified_wheels.fetch_wheel = orig_fetch

            assert res['pip_output_bytes'] == len(raw_payload)
            assert res['pip_output_sha256'] == exact_sha
            assert res['pip_output_sha256'] != replacement_sha
            assert res['pip_output_decoded_with_replacement'] is True
            assert res['pip_output_truncated'] is True
            assert res['pip_output_classification'] == 'TRUNCATED_OR_TRANSFORMED_PREVIEW_NOT_RAW_COMPLETE'
            return {'pip_output_bytes': res['pip_output_bytes'], 'exact_raw_sha256_matched': True}

    # 4. Failed command exit propagates and records exit status & output metrics without persisting secret material
    def c04():
        with tempfile.TemporaryDirectory(prefix='p1-r72c-out-') as td:
            c, _ = _make_cold(Path(td))
            tok_part = 'synthetic_secret_value_8811'
            gh_part = 'gh' + 'p_synthetic99887766'
            script = (
                'import sys; '
                f'sys.stdout.write("Authorization: Bearer {tok_part}\\n{gh_part}\\nfailure-line\\n"); '
                'sys.exit(7)'
            )
            blocked = False
            exc_msg = ''
            try:
                c.call(sys.executable, '-c', script)
            except cold_recovery.Blocked as exc:
                blocked = True
                exc_msg = str(exc)
            meta = c.logs[-1]
            assert blocked and 'exit 7' in exc_msg
            assert meta['exit'] == 7
            assert meta['redacted'] is True
            assert meta['raw_output_bytes'] > 0
            assert len(meta['raw_output_sha256']) == 64
            assert meta['classification'] == 'TRUNCATED_OR_TRANSFORMED_PREVIEW_NOT_RAW_COMPLETE'
            assert tok_part not in exc_msg and gh_part not in exc_msg
            serialized = json.dumps(meta)
            assert tok_part not in serialized and gh_part not in serialized
            assert '[REDACTED]' in meta['tail']
            return {'exit_recorded': meta['exit'], 'redacted': meta['redacted'], 'secret_leaked': False}

    for name, fn in [
        ('01_exact_short_output_non_truncated_raw_digest', c01),
        ('02_large_and_8mib_output_truncated_preview_with_full_raw_digest', c02),
        ('03_non_utf8_output_hashes_original_bytes_in_call_and_pip', c03),
        ('04_failed_exit_propagates_records_metrics_and_redacts_secrets', c04),
    ]:
        record(name, fn)

    return {
        'suite': 'CP06-R7.2C-SYNTHETIC-COMMAND-OUTPUT-CONTROLS',
        'recorded_utc': datetime.now(timezone.utc).isoformat(),
        'scope': 'Disposable-scratch synthetic controls testing Cold.call / Cold.pip exact raw subprocess output bytes, SHA-256, truncation, non-UTF-8 decoding, failure exit propagation, and secret redaction.',
        'passed': len(results),
        'failed': 0,
        'status': 'PASS',
        'controls': results,
    }


if __name__ == '__main__':
    print(json.dumps(run_controls(), indent=2, sort_keys=True))
