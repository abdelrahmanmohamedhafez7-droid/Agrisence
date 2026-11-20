"""M07 post-install static hashes and full Windows regression evidence."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILES = ('api/scoped_v2.py', 'services/scoped_coordination.py',
         'tests/test_gate04_scoped_coordination_m07.py')


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    project = args.project.expanduser().resolve()
    if project.name != 'AgriSense_Unified_Integration_V2' or project.parent.name != 'STEP07_ACTIVE':
        raise SystemExit('BLOCKED: only the Step07 active project may be verified')
    manifest = project / 'SHA256SUMS.txt'
    checks = {'release_manifest_exists': manifest.is_file()}
    entries = {}
    if manifest.is_file():
        for line in manifest.read_text(encoding='utf-8-sig').splitlines():
            if not line.strip():
                continue
            parts = line.split(None, 1)
            if len(parts) != 2 or parts[1].strip() in entries:
                checks['release_manifest_well_formed'] = False
                break
            entries[parts[1].strip()] = parts[0].lower()
    payload = json.loads((HERE / 'PAYLOAD_SHA256.json').read_text(encoding='utf-8'))
    for rel in FILES:
        path = project / rel
        checks['file:' + rel] = path.is_file() and digest(path) == payload.get(rel)
        checks['manifest:' + rel] = entries.get(rel) == payload.get(rel)
    previous = json.loads((HERE / 'PREVIOUS_M06_SHA256.json').read_text(encoding='utf-8'))
    for rel in previous:
        if rel in FILES:
            continue
        path = project / rel
        checks['preserved:' + rel] = path.is_file() and digest(path) == previous[rel] and entries.get(rel) == previous[rel]
    app = project / 'api/app.py'
    checks['physical_adapter_disabled'] = app.is_file() and 'iot_adapter = DisabledESP32Adapter()' in app.read_text(encoding='utf-8')
    route = project / 'api/scoped_v2.py'
    checks['scoped_api_opt_in'] = route.is_file() and "os.getenv('AGRISENSE_ENABLE_DEV_SCOPED_V2') != '1'" in route.read_text('utf-8')
    result = {
        'gate': 'GATE04_IMPLEMENTATION', 'slice': 'M07_SCOPED_RULE3_RULE4_COORDINATION_PREVIEW',
        'project_root': str(project), 'verified_at_utc': datetime.now(timezone.utc).isoformat(),
        'static_checks': checks, 'static_passed': all(checks.values()),
        'full_test_exit_code': None, 'full_test_summary': 'NOT_RUN',
        'pytest_passed': None, 'pytest_skipped': None,
        'rule3_scoped_advisory_implemented': True,
        'rule4_simulation_preview_implemented': True,
        'full_multi_rule_decision_engine_implemented': False,
        'agronomic_conflict_detection_implemented': False,
        'crop_catalog_implemented': False,
        'weather_suitability_scoring_implemented': False,
        'physical_actuation_enabled': False,
        'real_model_endpoint_smoke_checked': False,
    }
    if result['static_passed']:
        env = os.environ.copy()
        env['PYTHONDONTWRITEBYTECODE'] = '1'
        env['KERAS_BACKEND'] = 'tensorflow'
        env.pop('AGRISENSE_ENABLE_DEV_SCOPED_V2', None)
        print('RUNNING M07 FULL WINDOWS REGRESSION...', flush=True)
        p = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
                            'tests', 'tests_disease'], cwd=project, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        result['full_test_exit_code'] = p.returncode
        result['full_test_summary'] = p.stdout[-6500:]
        print(result['full_test_summary'], flush=True)
        match = re.search(r'(\d+) passed(?:, (\d+) skipped)?', p.stdout)
        if match:
            result['pytest_passed'] = int(match.group(1))
            result['pytest_skipped'] = int(match.group(2) or 0)
    else:
        print('BLOCKED: static integrity failure, full regression not started')
    result['result'] = 'PASS' if result['static_passed'] and result['full_test_exit_code'] == 0 else 'FAIL'
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('GATE04 M07 COORDINATION PREVIEW:', result['result'])
    print('EVIDENCE:', args.output)
    return 0 if result['result'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
