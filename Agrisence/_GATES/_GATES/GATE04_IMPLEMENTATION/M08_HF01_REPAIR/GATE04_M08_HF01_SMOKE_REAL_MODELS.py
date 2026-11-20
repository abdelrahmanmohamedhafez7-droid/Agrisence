"""M08 Windows smoke: actual climate artifacts -> M07 -> M08 policy.

Inputs are synthetic development/model-ready readings and separately tagged
SIMULATION irrigation observations. This does not send commands or persist.
Real model inference must run on the user's Step07 Windows environment.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import sys


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    project = args.project.expanduser().resolve()
    if project.name != 'AgriSense_Unified_Integration_V2' or project.parent.name != 'STEP07_ACTIVE':
        raise SystemExit('BLOCKED: only Step07 active project allowed')
    sys.path.insert(0, str(project))
    os.environ['AGRISENSE_ENABLE_DEV_SCOPED_V2'] = '1'
    os.environ['AGRISENSE_ENABLE_M08_DECISION_PREVIEW'] = '1'
    os.environ['KERAS_BACKEND'] = 'tensorflow'
    from fastapi.testclient import TestClient
    from api.app import app, buffer
    from api.scoped_v2 import scoped_store
    from config.settings import SELECTED_FEATURES
    client = TestClient(app)
    baseline = len(buffer)
    start = datetime.now(timezone.utc) - timedelta(minutes=25)
    rows_cucumber = [
        [20.1, 82.4, 438, 0, 1.2, 17.7, 87.8, 3.2, 0, 0],
        [20.1, 82.6, 440, 0, 1.2, 17.6, 88.0, 3.0, 0, 0],
        [20.0, 83.0, 441, 0, 1.2, 17.5, 88.1, 3.1, 0, 0],
        [20.0, 83.3, 441, 0, 1.2, 17.4, 88.3, 2.9, 0, 0],
        [19.9, 83.5, 442, 0, 1.2, 17.4, 88.5, 2.8, 0, 0],
        [19.9, 83.8, 443, 0, 1.2, 17.3, 88.6, 2.8, 0, 0],
    ]
    rows_tomato = [[25.0, 65.0, 500, 0, 0, 20.0, 60.0, 2.0, 0, 100] for _ in range(6)]
    results = {}
    error = None
    try:
        for crop, rows in [('cucumber', rows_cucumber), ('tomato', rows_tomato)]:
            scope = dict(farm_id='m08-smoke-farm', plot_id='m08-' + crop,
                         crop_id=crop, device_id='testclient', session_id='m08-real-artifacts')
            for index, values in enumerate(rows):
                reply = client.post('/api/v2/readings/scoped', json={
                    'scope': scope, 'event_id': f'{crop}-{index}', 'sequence': index,
                    'timestamp': (start + timedelta(minutes=5*index)).isoformat(),
                    'source': 'development', 'features': dict(zip(SELECTED_FEATURES, values)),
                })
                if reply.status_code != 200:
                    raise RuntimeError(f'{crop} ingest HTTP {reply.status_code}: {reply.text[:200]}')
            now = datetime.now(timezone.utc).isoformat()
            reply = client.post('/api/v2/readings/scoped/decision-policy-preview', json={
                'scope': scope, 'environment': 'greenhouse',
                'growth_stage': 'vegetative', 'local_datetime': now,
                'irrigation': {
                    'scope': scope, 'source': 'simulation',
                    'medium': 'peat_perlite', 'method': 'capacitive_calibrated',
                    'moisture': {'value': 24.0, 'timestamp': now},
                    'tank': {'value': 85.0, 'timestamp': now},
                    'dose': {}, 'state': {},
                },
            })
            if reply.status_code != 200:
                raise RuntimeError(f'{crop} M08 HTTP {reply.status_code}: {reply.text[:350]}')
            body = reply.json()
            source = body['source_coordination']
            policy = body['decision_bundle_m08_preview']
            prediction = source['climate']['prediction']
            for key in ('Predicted_Tair', 'Predicted_Rhair'):
                if not math.isfinite(float(prediction[key])):
                    raise RuntimeError(f'{crop}: nonfinite {key}')
            r3, r4 = source['rule3'], source['rule4']
            if not (body['scope'] == scope and policy['scope'] == scope and
                    policy['scope_snapshot_sequence'] == source['scope_snapshot_sequence'] and
                    policy['readings_used'] == 6 and source['readings_used'] == 6 and
                    source['rule3_evaluated'] is True and source['rule4_evaluated'] is True and
                    r4['status'] == 'insufficient_data' and
                    r4['details'].get('decision') == 'blocked_unverified_threshold' and
                    'verified_moisture_threshold' in r4['missing'] and
                    'light' in policy['missing'] and
                    'verified_moisture_threshold' in policy['missing'] and
                    policy['summary_status'] == body['status'] == 'blocked' and
                    'rule4_hard_guard' in {x['code'] for x in policy['issues']} and
                    policy['agronomic_conflicts_evaluated'] is False and
                    source['legacy_v1_cycle_used'] is False and
                    source['physical_command_sent'] is False and
                    source['simulation_command_sent'] is False and
                    policy['safety']['physical_command_authorized'] is False and
                    policy['safety']['simulation_command_authorized'] is False and
                    policy['safety']['automatic_actuation'] is False and
                    body['physical_command_sent'] is False and
                    body['simulation_command_sent'] is False and
                    body['decision_persisted'] is False and
                    'commands' not in r3.get('details', {}) and
                    'pump_on' not in r4.get('details', {}) and
                    'irrigating_next' not in r4.get('details', {})):
                raise RuntimeError(f'{crop}: M08 safety/scope/evidence policy contract failed')
            results[crop] = {
                'status': 'PASS', 'scope': scope, 'readings_used': 6,
                'predicted_temperature': float(prediction['Predicted_Tair']),
                'predicted_humidity': float(prediction['Predicted_Rhair']),
                'rule3_status': r3['status'], 'rule3_missing': r3['missing'],
                'rule4_status': r4['status'], 'rule4_decision': r4['details']['decision'],
                'm08_status': policy['summary_status'],
                'm08_missing': policy['missing'],
                'physical_command_sent': False,
                'simulation_command_sent': False,
            }
        if len(buffer) != baseline:
            raise RuntimeError('Legacy V1 climate buffer changed during M08 smoke')
    except Exception as exc:
        error = f'{type(exc).__name__}: {exc}'
    finally:
        scoped_store.clear_for_tests()
        os.environ.pop('AGRISENSE_ENABLE_DEV_SCOPED_V2', None)
        os.environ.pop('AGRISENSE_ENABLE_M08_DECISION_PREVIEW', None)
    report = {
        'gate': 'GATE04_IMPLEMENTATION',
        'slice': 'M08_HF01_REAL_MODELS_SCOPED_POLICY_PREVIEW',
        'synthetic_input': True, 'real_model_artifacts': True, 'hardware_used': False,
        'crops_attempted': ['cucumber', 'tomato'], 'results': results,
        'result': 'PASS' if error is None and len(results) == 2 else 'FAIL', 'error': error,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('GATE04 M08 HF01 REAL CLIMATE + READ-ONLY POLICY:', report['result'])
    for crop, data in results.items():
        print(crop, data['status'], data['rule3_status'], data['rule4_decision'], data['m08_status'])
    if error:
        print(error)
    print('EVIDENCE:', args.output)
    return 0 if report['result'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
