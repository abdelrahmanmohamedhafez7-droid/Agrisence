"""Optional real-artifact TestClient smoke for scoped climate path, Windows local only.

Uses synthetic in-memory sensor frames. No network, IoT, or actuator connection.
Does not alter production database or v1 global readings.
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
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', required=True, type=Path)
    ap.add_argument('--output', required=True, type=Path)
    ap.add_argument('--cucumber-only', action='store_true', help='Local development where TensorFlow is unavailable')
    args = ap.parse_args()
    project = args.project.expanduser().resolve()
    if project.name != 'AgriSense_Unified_Integration_V2' or project.parent.name != 'STEP07_ACTIVE':
        raise SystemExit('BLOCKED: use STEP07_ACTIVE project')
    sys.path.insert(0, str(project))
    os.environ['AGRISENSE_ENABLE_DEV_SCOPED_V2'] = '1'
    os.environ['KERAS_BACKEND'] = 'tensorflow'
    from fastapi.testclient import TestClient
    from api.app import app, buffer
    from api.scoped_v2 import scoped_store
    from config.settings import SELECTED_FEATURES
    client = TestClient(app)
    before = len(buffer)
    start = datetime.now(timezone.utc) - timedelta(minutes=25)
    rows_cucumber = [
        [20.1, 82.4, 438, 0, 1.2, 17.7, 87.8, 3.2, 0, 0],
        [20.1, 82.6, 440, 0, 1.2, 17.6, 88.0, 3.0, 0, 0],
        [20.0, 83.0, 441, 0, 1.2, 17.5, 88.1, 3.1, 0, 0],
        [20.0, 83.3, 441, 0, 1.2, 17.4, 88.3, 2.9, 0, 0],
        [19.9, 83.5, 442, 0, 1.2, 17.4, 88.5, 2.8, 0, 0],
        [19.9, 83.8, 443, 0, 1.2, 17.3, 88.6, 2.8, 0, 0],
    ]
    rows_tomato = [[25.0,65.0,500,0,0,20.0,60.0,2.0,0,100] for _ in range(6)]
    results = {}
    crops = ['cucumber'] if args.cucumber_only else ['cucumber', 'tomato']
    try:
        for crop in crops:
            scope = dict(farm_id='smoke-farm', plot_id='smoke-'+crop, crop_id=crop,
                         device_id='testclient', session_id='m05-real-artifacts')
            rows = rows_cucumber if crop == 'cucumber' else rows_tomato
            for i, values in enumerate(rows):
                frame = {
                    'scope':scope,'event_id':f'{crop}-{i}','sequence':i,
                    'timestamp':(start+timedelta(minutes=5*i)).isoformat(),
                    'source':'development','features':dict(zip(SELECTED_FEATURES, values)),
                }
                response = client.post('/api/v2/readings/scoped', json=frame)
                if response.status_code != 200:
                    raise RuntimeError(f'{crop}: ingest {i} failed: {response.status_code} {response.text[:350]}')
            response = client.post('/api/v2/readings/scoped/inference',json={'scope':scope,'environment':'greenhouse'})
            if response.status_code != 200:
                raise RuntimeError(f'{crop}: scoped inference failed: {response.status_code} {response.text[:350]}')
            body = response.json()
            pred = body['prediction']
            for key in ('Predicted_Tair','Predicted_Rhair'):
                if not math.isfinite(float(pred[key])):
                    raise RuntimeError(f'{crop}: non-finite {key}')
            if not (body['readings_used']==6 and body['scope']==scope and
                    body['rule3_evaluated'] is False and body['rule4_evaluated'] is False and
                    body['physical_command_sent'] is False and body['simulation_command_sent'] is False):
                raise RuntimeError(f'{crop}: scoped inference safety contract failed')
            results[crop] = {'status':'PASS','prediction_temperature':float(pred['Predicted_Tair']),
                             'prediction_humidity':float(pred['Predicted_Rhair']),
                             'readings_used':body['readings_used'],'scope':scope}
        if len(buffer)!=before:
            raise RuntimeError('Legacy v1 buffer unexpectedly modified')
        passed = True
        error = None
    except Exception as exc:
        passed = False
        error = f'{type(exc).__name__}: {exc}'
    finally:
        scoped_store.clear_for_tests()
        os.environ.pop('AGRISENSE_ENABLE_DEV_SCOPED_V2',None)
    report = {
        'gate':'GATE04_IMPLEMENTATION','slice':'M05_REAL_CLIMATE_SCOPED_SMOKE',
        'synthetic_input':True,'scope_only':True,'hardware_used':False,
        'crops_attempted':crops,'results':results,'result':'PASS' if passed else 'FAIL',
        'error':error,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('GATE04 M05 REAL MODEL SCOPED SMOKE:',report['result'])
    for crop,data in results.items():print(crop, data['status'],data['prediction_temperature'],data['prediction_humidity'])
    if error:print(error)
    print('EVIDENCE:',args.output)
    return 0 if passed else 1


if __name__=='__main__':raise SystemExit(main())
