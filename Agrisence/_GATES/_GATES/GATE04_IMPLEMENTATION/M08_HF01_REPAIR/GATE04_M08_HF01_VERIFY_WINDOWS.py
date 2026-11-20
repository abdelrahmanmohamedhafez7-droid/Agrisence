"""Verify M08 hotfix SHA256, preserved M07/M08 and full Windows regression."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from GATE04_M08_HF01_INSTALL import digest, hashes, read_manifest

HERE = Path(__file__).resolve().parent

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', required=True, type=Path)
    ap.add_argument('--output', required=True, type=Path)
    args = ap.parse_args()
    project = args.project.expanduser().resolve()
    if project.name != 'AgriSense_Unified_Integration_V2' or project.parent.name != 'STEP07_ACTIVE':
        raise SystemExit('BLOCKED: only Step07 active project allowed')
    checks = {}
    try:
        observed = read_manifest(project / 'SHA256SUMS.txt')
        checks['manifest_well_formed'] = True
    except Exception:
        observed = {}
        checks['manifest_well_formed'] = False
    expected = hashes('EXPECTED_INSTALLED_M08_SHA256.json')
    expected.update(hashes('HOTFIX_PAYLOAD_SHA256.json'))
    previous = hashes('PRESERVED_M07_SHA256.json')
    for rel, h in previous.items():
        expected.setdefault(rel, h)
    for rel, h in expected.items():
        target = project / rel
        checks['file:'+rel] = target.is_file() and digest(target) == h
        checks['manifest:'+rel] = observed.get(rel) == h
    checks['physical_adapter_disabled'] = 'iot_adapter = DisabledESP32Adapter()' in (project/'api/app.py').read_text(encoding='utf-8')
    v2 = (project/'api/scoped_v2.py').read_text(encoding='utf-8')
    checks['scoped_v2_default_off'] = "os.getenv('AGRISENSE_ENABLE_DEV_SCOPED_V2') != '1'" in v2
    checks['m08_default_off'] = "os.getenv('AGRISENSE_ENABLE_M08_DECISION_PREVIEW') != '1'" in v2
    report = {
      'gate': 'GATE04_IMPLEMENTATION', 'slice': 'M08_HF01_READ_ONLY_DECISION_POLICY_PREVIEW',
      'project_root': str(project), 'verified_at_utc': datetime.now(timezone.utc).isoformat(),
      'static_checks': checks, 'static_passed': all(checks.values()),
      'full_test_exit_code': None, 'full_test_summary': 'NOT_RUN',
      'pytest_passed': None, 'pytest_skipped': None,
      'preview_only': True, 'full_multi_rule_decision_engine_implemented': False,
      'agronomic_conflict_detection_implemented': False,
      'physical_actuation_enabled': False,
      'real_models_smoke_checked': False,
    }
    if report['static_passed']:
        env = os.environ.copy()
        env.pop('AGRISENSE_ENABLE_M08_DECISION_PREVIEW', None)
        env.pop('AGRISENSE_ENABLE_DEV_SCOPED_V2', None)
        env['PYTHONDONTWRITEBYTECODE'] = '1'
        env['KERAS_BACKEND'] = 'tensorflow'
        print('RUNNING M08 HF01 FULL WINDOWS REGRESSION...', flush=True)
        process = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
                                  'tests', 'tests_disease'], cwd=project, env=env,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, encoding='utf-8', errors='replace')
        report['full_test_exit_code'] = process.returncode
        report['full_test_summary'] = process.stdout[-12000:]
        print(report['full_test_summary'], flush=True)
        found = re.search(r'(\d+) passed(?:, (\d+) skipped)?', process.stdout)
        if found:
            report['pytest_passed'] = int(found.group(1))
            report['pytest_skipped'] = int(found.group(2) or 0)
    else:
        print('BLOCKED: static checks failed; regression NOT started', flush=True)
    report['result'] = ('PASS' if report['static_passed'] and report['full_test_exit_code'] == 0
                        and isinstance(report['pytest_passed'], int)
                        and report['pytest_passed'] >= 489 else 'FAIL')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('M08 HF01 WINDOWS REGRESSION:', report['result'])
    print('EVIDENCE:', args.output)
    return 0 if report['result'] == 'PASS' else 1

if __name__ == '__main__':
    raise SystemExit(main())
