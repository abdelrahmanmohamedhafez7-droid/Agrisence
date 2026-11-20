"""Independent verification of the Gate04 scoped-readings patch on user's Step07."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from hashlib import sha256
import subprocess
import sys
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
CHANGED = ('api/app.py', 'api/scoped_v2.py', 'services/scoped_readings.py', 'tests/test_gate04_scoped_v2.py')


def digest(p: Path) -> str:
    h = sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument('--project', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    args = p.parse_args()
    project = args.project.expanduser().resolve()
    checks = {}
    manifest = json.loads((HERE / 'PATCH_PAYLOAD_SHA256.json').read_text('utf-8'))
    for rel in CHANGED:
        path = project / rel
        checks['file:' + rel] = path.is_file() and digest(path) == manifest[rel]
    sums = project / 'SHA256SUMS.txt'
    checks['manifest_exists'] = sums.is_file()
    if sums.is_file():
        entries = {}
        for line in sums.read_text(encoding='utf-8').splitlines():
            if line.strip():
                expected, name = line.split(None, 1)
                entries[name.strip().lstrip('*')] = expected
        for rel in CHANGED:
            checks['manifest:' + rel] = entries.get(rel) == manifest[rel]
    checks['default_off'] = 'AGRISENSE_ENABLE_DEV_SCOPED_V2' in (project / 'api/scoped_v2.py').read_text('utf-8') if (project / 'api/scoped_v2.py').is_file() else False
    checks['disabled_physical_adapter'] = 'DisabledESP32Adapter()' in (project / 'api/app.py').read_text('utf-8') if (project / 'api/app.py').is_file() else False
    output = {'gate':'GATE04_IMPLEMENTATION', 'slice':'M01_M02_SCOPED_INGEST_V2',
              'project_root':str(project),'verified_at_utc':datetime.now(timezone.utc).isoformat(),
              'static_checks':checks, 'static_passed':all(checks.values()),
              'full_test_exit_code':None,'full_test_summary':'NOT_RUN',
              'new_weather_implemented':False,'new_crop_catalog_implemented':False,
              'scoped_v2_inference_implemented':False, 'real_hardware_enabled':False}
    if all(checks.values()):
        env = os.environ.copy()
        env['PYTHONDONTWRITEBYTECODE'] = '1'
        env['KERAS_BACKEND'] = 'tensorflow'
        env.pop('AGRISENSE_ENABLE_DEV_SCOPED_V2', None)
        cmd = [sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', 'tests', 'tests_disease']
        print('RUNNING COMPLETE REGRESSION (model files must exist)...', flush=True)
        proc = subprocess.run(cmd, cwd=project, env=env, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output['full_test_exit_code'] = proc.returncode
        output['full_test_summary'] = proc.stdout[-3500:]
        output['regression_passed'] = proc.returncode == 0
        print(output['full_test_summary'], flush=True)
    else:
        output['regression_passed'] = False
        print('BLOCKED: patch files or manifest do not match, skipping pytest')
    output['result'] = 'PASS' if output['static_passed'] and output['regression_passed'] else 'FAIL'
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('GATE04 SCOPED SLICE:', output['result'])
    print('EVIDENCE:', args.output)
    return 0 if output['result'] == 'PASS' else 1

if __name__ == '__main__':
    raise SystemExit(main())
