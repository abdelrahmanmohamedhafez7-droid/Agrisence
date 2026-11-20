"""Integrity + full Windows regression after the test-only M10D HF01 repair."""
from __future__ import annotations
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from GATE04_M10D_HF01_INSTALL import check_project, digest, read_json, read_manifest

HERE = Path(__file__).resolve().parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    a = ap.parse_args()
    project = a.project.resolve()
    check_project(project)
    if a.output.exists():
        raise ValueError('BLOCKED: HF01 evidence already exists')
    expected = read_json(HERE / 'EXPECTED_M10D_BASELINE_SHA256.json')
    expected.update(read_json(HERE / 'M10D_HF01_PAYLOAD_SHA256.json'))
    manifest = read_manifest(project / 'SHA256SUMS.txt')
    checks = {}
    for rel, sha in expected.items():
        target = project / rel
        checks['file:' + rel] = target.is_file() and not target.is_symlink() and digest(target) == sha
        checks['manifest:' + rel] = manifest.get(rel) == sha
    app = (project / 'api/app.py').read_text(encoding='utf-8')
    api = (project / 'api/scoped_lifecycle_m10d.py').read_text(encoding='utf-8')
    service = (project / 'services/lifecycle_projection_m10d.py').read_text(encoding='utf-8')
    test = (project / 'tests/test_gate04_lifecycle_m10d.py').read_text(encoding='utf-8')
    checks.update({
        'test_cadence_rejects_incomplete_window': "def test_out_of_cadence_reading_requires_six_fresh_frames" in test and "m10d_six_readings_required" in test,
        'test_valid_replacement_snapshot_supersedes_old_ack': 'def test_local_ack_cannot_authorize_new_snapshot' in test and 'replacement_snapshot' in test,
        'm10d_api_registered': 'app.include_router(scoped_lifecycle_m10d_router)' in app,
        'hardware_disabled': 'iot_adapter = DisabledESP32Adapter()' in app,
        'local_only': '_only_when_explicitly_enabled(request)' in api,
        'default_off': "os.getenv(key) != '1'" in api and 'AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW' in api,
        'production_lifecycle_still_read_only': "'irrigation_authorized': False" in service and "'decision_history_status': 'not_recorded'" in service,
        'no_actuation': "'real_simulator_executed': False" in service,
        'no_persistence': all(x not in service + api for x in ('sqlite3', 'subprocess', 'requests')),
    })
    report = {
        'gate': 'GATE04_IMPLEMENTATION', 'slice': 'M10D_HF01_SNAPSHOT_CADENCE_TEST_REPAIR',
        'verified_at_utc': datetime.now(timezone.utc).isoformat(),
        'project_root': str(project), 'static_checks': checks, 'static_passed': all(checks.values()),
        'full_test_exit_code': None, 'pytest_passed': None, 'pytest_skipped': None,
        'full_test_summary': 'NOT_RUN', 'production_code_changed': False,
        'real_simulator_execution_implemented': False, 'hardware_actuation_enabled': False,
        'database_writes_enabled': False, 'result': 'FAIL'
    }
    if report['static_passed']:
        env = os.environ.copy()
        for key in ('AGRISENSE_ENABLE_DEV_SCOPED_V2', 'AGRISENSE_ENABLE_M08_DECISION_PREVIEW',
                    'AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW', 'AGRISENSE_ENABLE_M10A_SCOPED_HISTORY',
                    'AGRISENSE_M10A_HISTORY_DB', 'AGRISENSE_ENABLE_M10B_SIM_ACK',
                    'AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE', 'AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW'):
            env.pop(key, None)
        env['PYTHONDONTWRITEBYTECODE'] = '1'
        print('RUNNING M10D HF01 FULL WINDOWS REGRESSION...', flush=True)
        proc = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
                               'tests', 'tests_disease'], cwd=project, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              encoding='utf-8', errors='replace', text=True)
        print(proc.stdout[-20000:], flush=True)
        report['full_test_exit_code'] = proc.returncode
        report['full_test_summary'] = proc.stdout[-20000:]
        m = re.search(r'(\d+) passed(?:, (\d+) skipped)?', proc.stdout)
        if m:
            report['pytest_passed'] = int(m.group(1))
            report['pytest_skipped'] = int(m.group(2) or 0)
    report['result'] = ('PASS' if report['static_passed'] and report['full_test_exit_code'] == 0
                        and isinstance(report['pytest_passed'], int) and report['pytest_passed'] >= 719 else 'FAIL')
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('M10D HF01 WINDOWS REGRESSION: ' + report['result'], flush=True)
    print('EVIDENCE: ' + str(a.output), flush=True)
    return 0 if report['result'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
