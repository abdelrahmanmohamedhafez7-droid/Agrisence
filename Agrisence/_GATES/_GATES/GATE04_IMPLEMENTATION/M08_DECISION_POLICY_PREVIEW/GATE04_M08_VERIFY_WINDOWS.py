"""M08 post-install SHA256 verification and full Windows regression."""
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
FILES = ('api/scoped_v2.py', 'services/decision_fusion.py',
         'services/decision_policy_m08.py', 'tests/test_gate04_decision_policy_m08.py')


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    project = args.project.expanduser().resolve()
    if project.name != 'AgriSense_Unified_Integration_V2' or project.parent.name != 'STEP07_ACTIVE':
        raise SystemExit('BLOCKED: M08 verification only allowed for STEP07_ACTIVE project')
    manifest = project / 'SHA256SUMS.txt'
    checks = {'release_manifest_exists': manifest.is_file()}
    try:
        from importlib.util import spec_from_file_location, module_from_spec
        spec = spec_from_file_location('m08_installer', HERE / 'GATE04_M08_INSTALL.py')
        mod = module_from_spec(spec)
        spec.loader.exec_module(mod)
        entries = mod.read_hashlist(manifest)
        checks['release_manifest_well_formed'] = True
    except Exception:
        entries = {}
        checks['release_manifest_well_formed'] = False
    payload = json.loads((HERE / 'PAYLOAD_SHA256.json').read_text(encoding='utf-8'))
    previous = json.loads((HERE / 'PREVIOUS_M07_SHA256.json').read_text(encoding='utf-8'))
    for rel in FILES:
        path = project / rel
        checks['file:' + rel] = path.is_file() and digest(path) == payload[rel]
        checks['manifest:' + rel] = entries.get(rel) == payload[rel]
    for rel in previous:
        if rel in FILES:
            continue
        path = project / rel
        checks['preserved:' + rel] = path.is_file() and digest(path) == previous[rel] and entries.get(rel) == previous[rel]
    app = project / 'api/app.py'
    checks['physical_adapter_disabled'] = app.is_file() and 'iot_adapter = DisabledESP32Adapter()' in app.read_text('utf-8')
    v2 = project / 'api/scoped_v2.py'
    checks['dev_v2_default_off'] = v2.is_file() and "os.getenv('AGRISENSE_ENABLE_DEV_SCOPED_V2') != '1'" in v2.read_text('utf-8')
    checks['m08_separate_default_off'] = v2.is_file() and "os.getenv('AGRISENSE_ENABLE_M08_DECISION_PREVIEW') != '1'" in v2.read_text('utf-8')
    out = {
        'gate': 'GATE04_IMPLEMENTATION', 'slice': 'M08_READ_ONLY_DECISION_POLICY_PREVIEW',
        'project_root': str(project), 'verified_at_utc': datetime.now(timezone.utc).isoformat(),
        'static_checks': checks, 'static_passed': all(checks.values()),
        'full_test_exit_code': None, 'full_test_summary': 'NOT_RUN',
        'pytest_passed': None, 'pytest_skipped': None,
        'decision_policy_preview_implemented': True,
        'old_v1_workflow_preserved_by_default': True,
        'scoped_policy_opt_in': True,
        'agronomic_conflict_detection_implemented': False,
        'full_multi_rule_decision_engine_implemented': False,
        'crop_catalog_implemented': False, 'weather_suitability_scoring_implemented': False,
        'physical_actuation_enabled': False, 'real_model_smoke_checked': False,
    }
    if out['static_passed']:
        env = os.environ.copy()
        env['PYTHONDONTWRITEBYTECODE'] = '1'
        env['KERAS_BACKEND'] = 'tensorflow'
        env.pop('AGRISENSE_ENABLE_DEV_SCOPED_V2', None)
        env.pop('AGRISENSE_ENABLE_M08_DECISION_PREVIEW', None)
        print('RUNNING M08 FULL WINDOWS REGRESSION...', flush=True)
        p = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
                            'tests', 'tests_disease'], cwd=project, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                           encoding='utf-8', errors='replace')
        out['full_test_exit_code'] = p.returncode
        out['full_test_summary'] = p.stdout[-8000:]
        print(out['full_test_summary'], flush=True)
        match = re.search(r'(\d+) passed(?:, (\d+) skipped)?', p.stdout)
        if match:
            out['pytest_passed'] = int(match.group(1))
            out['pytest_skipped'] = int(match.group(2) or 0)
    else:
        print('BLOCKED: static integrity failure, Windows regression NOT started', flush=True)
    # Only accept Windows test count greater than or equal to M07 baseline, and
    # require all tests to exit 0. No invented evidence if those tests cannot run.
    out['result'] = 'PASS' if (out['static_passed'] and out['full_test_exit_code'] == 0 and
                               out['pytest_passed'] is not None and out['pytest_passed'] >= 489) else 'FAIL'
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('GATE04 M08 WINDOWS POLICY PREVIEW:', out['result'])
    print('EVIDENCE:', args.output)
    return 0 if out['result'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
