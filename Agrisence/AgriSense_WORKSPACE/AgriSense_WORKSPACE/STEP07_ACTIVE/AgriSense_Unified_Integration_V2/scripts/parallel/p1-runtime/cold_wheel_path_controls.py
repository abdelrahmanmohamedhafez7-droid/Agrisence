#!/usr/bin/env python3
"""Mock-only checks of the sequential C08 and isolated C10 call paths.

No C08/C10 stage is executed, no scientific wheel is fetched or installed, and
no broker compilation or Paho installation runs.  The tests drive the shared
stage helpers with a small sample and intercept the C10 build adapter before
its wheel installer; this is implementation-path validation only.
"""
import json
import os
from pathlib import Path
import tempfile
from datetime import datetime, timezone
from types import MethodType
from unittest.mock import patch

import cold_recovery
from cold_recovery import (Cold, install_scientific_sequential,
                           locked_paho_candidate, locked_scientific_candidates)
from recover_runtime import DOC
from verified_wheels import parse_candidate


class ControlFailure(RuntimeError):
    pass


def main():
    results = {}
    def passed(name, detail):
        results[name] = {'pass': True, 'synthetic': True, 'detail': detail}

    lock_bytes = (DOC / 'RECOVERY_INPUT_LOCK.json').read_bytes()
    lock = json.loads(lock_bytes)
    candidates = locked_scientific_candidates(
        lock, DOC / 'RECOVERY_WHEELS.requirements.txt')
    if len(candidates) != 122 or any(item['pin'] == 'pip==25.0.1' for item in candidates):
        raise ControlFailure('C08 candidate builder changed the locked external population')
    if any('bytes' in item for item in candidates):
        raise ControlFailure('test expected the published C08 package lock to remain size-less')
    if any(not item['url'].startswith('https://files.pythonhosted.org/packages/')
           or len(item['sha256']) != 64 for item in candidates):
        raise ControlFailure('C08 candidate builder returned unapproved provenance')
    normalized_c08 = [parse_candidate(item) for item in candidates]
    if len(normalized_c08) != 122 or any(item['expected_bytes'] is not None
                                          for item in normalized_c08):
        raise ControlFailure('C08 parser changed the published candidate identity or size model')
    passed('C08_locked_candidate_population', {
        'locked_external_candidates': len(candidates),
        'P1_bundled_pip_25_0_1_preserved': True,
        'requirements_report_cross_checked': True,
        'scientific_wheels_downloaded_or_installed': 0,
    })

    with tempfile.TemporaryDirectory(prefix='p1-c08-path-control-') as temp:
        root = Path(temp) / 'runtime'
        root.mkdir(mode=0o700)
        os.chmod(root, 0o700)
        class FakeCold:
            p = root / 'venv/bin/python'
            def __init__(self):
                self.calls = []
            def pip(self, python, batch, *, root, min_free_bytes):
                if len(batch) != 1:
                    raise ControlFailure('C08 did not submit a singleton candidate')
                self.calls.append({'python': str(python), 'batch': [batch[0]['pin']],
                                   'root': str(root), 'minimum_free_bytes': min_free_bytes})
                return {'sequence': len(self.calls), 'candidate': batch[0]['pin']}
        cold = FakeCold()
        sample = candidates[:3]
        receipts = install_scientific_sequential(cold, sample, root, min_free_bytes=0)
        if [item['candidate'] for item in receipts] != [item['pin'] for item in sample]:
            raise ControlFailure('C08 test adapter lost candidate order')
        if [len(item['batch']) for item in cold.calls] != [1, 1, 1]:
            raise ControlFailure('C08 path did not install candidates one at a time')
        if any(item['root'] != str(root) or item['python'] != str(cold.p) for item in cold.calls):
            raise ControlFailure('C08 path did not target the private scientific interpreter/root')
        passed('C08_sequential_install_adapter', {
            'sampled_candidates': [item['pin'] for item in sample],
            'pip_calls': cold.calls,
            'full_C08_executed': False,
            'wheel_downloads_or_installs': 0,
        })

    paho = locked_paho_candidate(lock['broker'])
    if paho['pin'] != 'paho-mqtt==2.1.0' or paho['bytes'] != 67219:
        raise ControlFailure('C10 Paho pin or historical exact byte count changed')
    if paho['expected_bytes_source'] != 'CP06-R1/evidence/broker-input-check.txt':
        raise ControlFailure('C10 Paho size receipt source is not distinguished from the lock')
    parsed_paho = parse_candidate(paho)
    if parsed_paho['expected_bytes'] != 67219 or parsed_paho['expected_bytes_source'] != paho['expected_bytes_source']:
        raise ControlFailure('C10 Paho candidate failed shared validation')
    passed('C10_paho_locked_candidate_and_historical_size', {
        'pin': paho['pin'], 'filename': paho['filename'],
        'sha256': paho['sha256'], 'expected_bytes': paho['bytes'],
        'size_source': paho['expected_bytes_source'],
        'canonical_scientific_venv_modified': False,
    })

    with tempfile.TemporaryDirectory(prefix='p1-c10-path-control-') as temp:
        base = Path(temp)
        runtime = base / 'runtime'
        broker_root = base / 'broker'
        runtime.mkdir(mode=0o700)
        broker_root.mkdir(mode=0o700)
        os.chmod(runtime, 0o700)
        os.chmod(broker_root, 0o700)
        (broker_root / 'mosquitto-2.0.23.tar.gz').write_bytes(b'synthetic preexisting archive')
        cold = object.__new__(Cold)
        cold.r = runtime
        cold.q = broker_root
        cold.lock = lock
        cold.p = runtime / 'venv/bin/python'
        call_log = []
        def mocked_call(*argv, **kwargs):
            call_log.append([str(arg) for arg in argv])
            if len(argv) >= 2 and str(argv[0]) == 'git' and str(argv[1]) == 'hash-object':
                return lock['broker']['plugin_source_blob']
            return 'SYNTHETIC_NOOP\n'
        cold.call = mocked_call
        cold.rscript = lambda *args, **kwargs: 'SYNTHETIC_NOOP\n'
        cold.quarantine = lambda *args, **kwargs: []
        pip_calls = []
        def mocked_pip(self, python, batch, *, root, min_free_bytes, reinstall=False):
            pip_calls.append({'python': str(python), 'batch': [dict(item) for item in batch],
                              'root': str(root), 'min_free_bytes': min_free_bytes,
                              'reinstall': reinstall})
            return {'status': 'MOCKED_NOT_INSTALLED'}
        cold.pip = MethodType(mocked_pip, cold)
        with patch.object(cold_recovery, 'verified', return_value=broker_root / 'mosquitto-2.0.23.tar.gz'):
            result = cold.build_broker(prior=None)
        if result != {'status': 'MOCKED_NOT_INSTALLED'} or len(pip_calls) != 1:
            raise ControlFailure('C10 build adapter did not reach exactly one mocked Paho install call')
        call = pip_calls[0]
        expected_python = broker_root / 'client/bin/python'
        if call['python'] != str(expected_python) or call['root'] != str(broker_root):
            raise ControlFailure('C10 Paho install is not isolated under the private broker client root')
        if call['python'] == str(cold.p) or call['batch'] != [paho]:
            raise ControlFailure('C10 path reused the scientific interpreter or changed the Paho candidate')
        if not any(argv[:2] == ['make', '-j2'] for argv in call_log):
            raise ControlFailure('mocked C10 adapter did not traverse the broker build code path')
        passed('C10_separate_paho_client_adapter', {
            'pip_calls': pip_calls,
            'broker_build_commands_intercepted': len(call_log),
            'Paho_install_executed': False,
            'broker_build_executed': False,
            'full_C10_executed': False,
            'scientific_venv_used_for_Paho': False,
        })

    record = {
        'classification': 'MOCKED_C08_C10_IMPLEMENTATION_PATH_VALIDATION_NOT_STAGE_EXECUTION_OR_QUALIFICATION',
        'recorded_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'PASS' if all(item['pass'] for item in results.values()) else 'FAIL',
        'controls': results,
        'passed': sum(bool(item['pass']) for item in results.values()),
        'failed': sum(not item['pass'] for item in results.values()),
        'control_count': len(results),
        'scientific_wheel_downloads': 0,
        'broker_builds': 0,
        'Paho_installs': 0,
    }
    print(json.dumps(record, indent=2, sort_keys=True))
    return 0 if record['failed'] == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
