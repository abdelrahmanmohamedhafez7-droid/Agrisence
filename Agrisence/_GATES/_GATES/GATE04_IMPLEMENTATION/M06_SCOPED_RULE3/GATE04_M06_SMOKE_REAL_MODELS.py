"""Windows local TestClient smoke: real climate models -> scoped Rule3 advisory.

Synthetic inputs, no external network or hardware. No persistent data writes.
"""
from __future__ import annotations
import argparse
from datetime import datetime,timedelta,timezone
import json,math,os
from pathlib import Path
import sys


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--cucumber-only',action='store_true',help='Developer machine without TensorFlow')
    args=ap.parse_args()
    project=args.project.expanduser().resolve()
    if project.name!='AgriSense_Unified_Integration_V2' or project.parent.name!='STEP07_ACTIVE':
        raise SystemExit('BLOCKED: only Step07 active project allowed')
    sys.path.insert(0,str(project))
    os.environ['AGRISENSE_ENABLE_DEV_SCOPED_V2']='1'
    os.environ['KERAS_BACKEND']='tensorflow'
    from fastapi.testclient import TestClient
    from api.app import app, buffer
    from api.scoped_v2 import scoped_store
    from config.settings import SELECTED_FEATURES
    client=TestClient(app)
    baseline=len(buffer)
    start=datetime.now(timezone.utc)-timedelta(minutes=25)
    rows_cucumber=[
        [20.1,82.4,438,0,1.2,17.7,87.8,3.2,0,0],
        [20.1,82.6,440,0,1.2,17.6,88.0,3.0,0,0],
        [20.0,83.0,441,0,1.2,17.5,88.1,3.1,0,0],
        [20.0,83.3,441,0,1.2,17.4,88.3,2.9,0,0],
        [19.9,83.5,442,0,1.2,17.4,88.5,2.8,0,0],
        [19.9,83.8,443,0,1.2,17.3,88.6,2.8,0,0],
    ]
    rows_tomato=[[25.0,65.0,500,0,0,20.0,60.0,2.0,0,100] for _ in range(6)]
    crops=['cucumber'] if args.cucumber_only else ['cucumber','tomato']
    results={}
    error=None
    try:
        for crop in crops:
            scope={'farm_id':'m06-smoke-farm','plot_id':'m06-'+crop,'crop_id':crop,
                   'device_id':'testclient','session_id':'m06-real-artifacts'}
            rows=rows_cucumber if crop=='cucumber' else rows_tomato
            for i,values in enumerate(rows):
                r=client.post('/api/v2/readings/scoped',json={
                    'scope':scope,'event_id':f'{crop}-{i}', 'sequence':i,
                    'timestamp':(start+timedelta(minutes=5*i)).isoformat(),
                    'source':'development','features':dict(zip(SELECTED_FEATURES,values)),
                })
                if r.status_code!=200:
                    raise RuntimeError(f'{crop}: ingest {i}: HTTP {r.status_code} {r.text[:200]}')
            r=client.post('/api/v2/readings/scoped/environment-review',json={
                'scope':scope, 'environment':'greenhouse', 'growth_stage':'vegetative',
                'local_datetime':datetime.now(timezone.utc).isoformat(),
            })
            if r.status_code!=200:
                raise RuntimeError(f'{crop}: review HTTP {r.status_code}: {r.text[:350]}')
            body=r.json();prediction=body['climate']['prediction'];rule3=body['rule3']
            for key in ('Predicted_Tair','Predicted_Rhair'):
                if not math.isfinite(float(prediction[key])):
                    raise RuntimeError(f'{crop}: non-finite {key}')
            if not (body['scope']==scope and body['readings_used']==6 and
                    body['rule3_evaluated'] is True and body['rule4_evaluated'] is False and
                    body['legacy_v1_cycle_used'] is False and
                    body['physical_command_sent'] is False and body['simulation_command_sent'] is False and
                    body['persistent_storage'] is False and
                    'commands' not in rule3['details'] and
                    rule3['mode']=='read_only_advisory' and
                    body['decision_summary']['physical_command_authorized'] is False):
                raise RuntimeError(f'{crop}: safety contract failed')
            results[crop]={
                'status':'PASS','scope':scope,'readings_used':body['readings_used'],
                'predicted_temperature':float(prediction['Predicted_Tair']),
                'predicted_humidity':float(prediction['Predicted_Rhair']),
                'rule3_status':rule3['status'], 'rule3_missing':rule3['missing'],
                'physical_command_sent':False,
            }
        if len(buffer)!=baseline:
            raise RuntimeError('Legacy v1 global buffer was modified')
    except Exception as exc:
        error=f'{type(exc).__name__}: {exc}'
    finally:
        scoped_store.clear_for_tests()
        os.environ.pop('AGRISENSE_ENABLE_DEV_SCOPED_V2',None)
    report={
        'gate':'GATE04_IMPLEMENTATION','slice':'M06_REAL_MODELS_SCOPED_RULE3',
        'synthetic_input':True,'real_model_artifacts':True,'hardware_used':False,
        'crops_attempted':crops,'results':results,
        'result':'FAIL' if error else 'PASS','error':error,
    }
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('GATE04 M06 REAL CLIMATE + RULE3:',report['result'])
    for crop,data in results.items():
        print(crop,data['status'],data['predicted_temperature'],data['predicted_humidity'],data['rule3_status'])
    if error:print(error)
    print('EVIDENCE:',args.output)
    return 0 if not error else 1

if __name__=='__main__':raise SystemExit(main())
