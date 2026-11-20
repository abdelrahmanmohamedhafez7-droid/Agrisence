"""Verify M04 applied bytes and full real Windows regression; output evidence."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
FILES = ('api/unified_workflow.py','services/decision_fusion.py','tests/test_gate04_decision_m04.py')


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    project = args.project.expanduser().resolve()
    if project.name != 'AgriSense_Unified_Integration_V2' or project.parent.name != 'STEP07_ACTIVE':
        raise SystemExit('BLOCKED: only STEP07_ACTIVE may be verified')
    payload_hashes = json.loads((HERE/'PAYLOAD_SHA256.json').read_text(encoding='utf-8'))
    checks = {}
    manifest = project/'SHA256SUMS.txt'
    checks['release_manifest_exists'] = manifest.is_file()
    entries = {}
    if manifest.is_file():
        for line in manifest.read_text('utf-8').splitlines():
            if line.strip():
                fields = line.split(None, 1)
                if len(fields) != 2 or fields[1].strip() in entries:
                    checks['release_manifest_malformed'] = False
                    break
                entries[fields[1].strip()] = fields[0]
    for rel in FILES:
        file = project/rel
        checks['file:'+rel] = file.is_file() and digest(file) == payload_hashes.get(rel)
        checks['manifest:'+rel] = entries.get(rel) == payload_hashes.get(rel)
    app = project/'api/app.py'
    checks['physical_adapter_disabled'] = app.is_file() and 'iot_adapter = DisabledESP32Adapter()' in app.read_text('utf-8')
    checks['m03_weather_preserved'] = (project/'services/weather_context.py').is_file() and entries.get('services/weather_context.py') == digest(project/'services/weather_context.py')
    checks['m01_scoped_ingest_preserved'] = (project/'services/scoped_readings.py').is_file() and entries.get('services/scoped_readings.py') == digest(project/'services/scoped_readings.py')
    output = {
        'gate':'GATE04_IMPLEMENTATION','slice':'M04_READ_ONLY_DECISION_TRACE',
        'project_root':str(project),'verified_at_utc':datetime.now(timezone.utc).isoformat(),
        'static_checks':checks,'static_passed':all(checks.values()),
        'full_test_exit_code':None, 'full_test_summary':'NOT_RUN', 'pytest_passed':None,
        'pytest_skipped':None,'decision_trace_implemented':True,
        'agrarian_conflict_detection_implemented':False,
        'scoped_inference_implemented':False,'crop_catalog_implemented':False,
        'weather_suitability_scoring_implemented':False,
        'physical_actuation_enabled':False,
    }
    if output['static_passed']:
        env = os.environ.copy()
        env['PYTHONDONTWRITEBYTECODE'] = '1'
        env['KERAS_BACKEND'] = 'tensorflow'
        env.pop('AGRISENSE_ENABLE_DEV_SCOPED_V2', None)
        print('RUNNING COMPLETE WINDOWS REGRESSION...', flush=True)
        proc = subprocess.run(
            [sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', 'tests', 'tests_disease'],
            cwd=project,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,
        )
        output['full_test_exit_code'] = proc.returncode
        output['full_test_summary'] = proc.stdout[-5000:]
        print(output['full_test_summary'],flush=True)
        match = re.search(r'(\d+) passed(?:, (\d+) skipped)?',proc.stdout)
        if match:
            output['pytest_passed'] = int(match.group(1))
            output['pytest_skipped'] = int(match.group(2) or 0)
    else:
        print('BLOCKED: patch integrity failed; regression not executed')
    output['result'] = 'PASS' if output['static_passed'] and output['full_test_exit_code']==0 else 'FAIL'
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('GATE04 M04 DECISION TRACE:', output['result'])
    print('EVIDENCE:', args.output)
    return 0 if output['result']=='PASS' else 1


if __name__=='__main__':
    raise SystemExit(main())
